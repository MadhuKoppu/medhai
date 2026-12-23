"""Multi-provider AI engine: REST adapters, model discovery and failover."""

from __future__ import annotations

import json
import queue
import re
import threading
import time
import urllib.error
import urllib.request

from medhai_app.config import DEFAULT_GEM_INSTRUCTION, DEFAULT_RESUME_TAILOR_INSTRUCTION
from medhai_app.emailer import clean_email_body_no_asterisks
from medhai_app.providers import AI_PROVIDERS
from medhai_app.resume import (
    detect_resume_true_years,
    enforce_years_of_experience_lock,
    get_cached_resume_data,
)

_DISCOVERED_MODELS_CACHE: dict[str, list[str]] = {}
_WORKING_PROVIDER_MODEL: dict[str, str] = {}
# (provider, model) -> perf_counter() time until which the model is skipped (overloaded / retired)
_MODEL_COOLDOWN_UNTIL: dict[tuple[str, str], float] = {}
_MODEL_COOLDOWN_LOCK = threading.Lock()


# ================= Universal Multi-Provider AI Engine (Gemini, OpenAI, Claude, Groq, DeepSeek, Grok, Ollama, etc.) =================

_HTTP_USER_AGENT = "MedhAI/7.0 (+desktop)"


def parse_ai_json_response(raw_text: str) -> dict:
    """
    Resiliently parse a JSON object from any AI model response:
    - Strips `<think>...</think>` blocks (used by DeepSeek-R1 / Qwen-QwQ).
    - Strips Markdown ` ```json ... ``` ` code fences.
    - Extracts the outermost `{ ... }` JSON object if surrounded by extra text.
    """
    text = (raw_text or "").strip()
    # Strip <think>...</think> blocks
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE).strip()

    def _load(raw: str) -> dict:
        # strict=False: models often put real line breaks inside the "body" string.
        data = json.loads(raw, strict=False)
        if isinstance(data, list) and data and isinstance(data[0], dict):
            data = data[0]
        if not isinstance(data, dict):
            raise ValueError("Model did not return a JSON object")
        return data

    try:
        return _load(text)
    except ValueError:  # includes JSONDecodeError
        pass

    # Strip markdown fences
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.MULTILINE).strip()
    try:
        return _load(cleaned)
    except ValueError:
        pass

    # Extract outermost {...}
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return _load(text[start : end + 1])

    raise ValueError(f"Model did not return valid JSON: {text[:240]}")


def discover_provider_models_live(
    provider_label: str, api_key: str, custom_base_url: str = ""
) -> list[str]:
    """
    Query the selected AI provider's live `/models` API (with a fast 6s timeout)
    to discover all models enabled on the user's account, merged with our curated list.
    """
    if provider_label in _DISCOVERED_MODELS_CACHE:
        return _DISCOVERED_MODELS_CACHE[provider_label]

    p_info = AI_PROVIDERS.get(provider_label, AI_PROVIDERS["Google Gemini"])
    p_id = p_info["id"]
    curated = list(p_info.get("models", []))
    clean_key = (api_key or "").strip()

    discovered = []
    try:
        if p_id == "gemini" and clean_key:
            url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200"
            req = urllib.request.Request(
                url,
                headers={"User-Agent": _HTTP_USER_AGENT, "x-goog-api-key": clean_key},
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            skip_kw = (
                "embedding", "imagen", "veo", "tts", "audio", "vision",
                "aqa", "bisect", "learnlm", "robotics", "computer-use", "image",
            )
            for item in data.get("models", []):
                if "generateContent" not in item.get("supportedGenerationMethods", []):
                    continue
                name = item.get("name", "").replace("models/", "")
                if name.startswith("gemini-") and not any(k in name.lower() for k in skip_kw):
                    discovered.append(name)

        elif p_id == "ollama":
            url = "http://localhost:11434/api/tags"
            req = urllib.request.Request(url, headers={"User-Agent": _HTTP_USER_AGENT}, method="GET")
            with urllib.request.urlopen(req, timeout=4) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for item in data.get("models", []):
                name = item.get("name", "")
                if name:
                    discovered.append(name)

        elif p_info.get("models_url") and clean_key:
            url = p_info["models_url"]
            headers = {"User-Agent": _HTTP_USER_AGENT}
            if p_id == "anthropic":
                headers["x-api-key"] = clean_key
                headers["anthropic-version"] = "2023-06-01"
            else:
                headers["Authorization"] = f"Bearer {clean_key}"
            req = urllib.request.Request(url, headers=headers, method="GET")
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            skip_kw = ("embed", "whisper", "tts", "dall-e", "moderation", "audio", "realtime", "Guard")
            for item in data.get("data", []):
                m_id = item.get("id", "")
                if m_id and not any(k.lower() in m_id.lower() for k in skip_kw):
                    discovered.append(m_id)
    except Exception:
        pass

    merged = []
    for m in curated + discovered:
        if m and m not in merged:
            merged.append(m)

    if discovered:
        _DISCOVERED_MODELS_CACHE[provider_label] = merged
    return merged


def _call_single_model_rest(
    provider_label: str,
    model_id: str,
    api_key: str,
    contents: str,
    system_instruction: str,
    temperature: float = 0.3,
    custom_base_url: str = "",
    timeout: float = 45,
) -> str:
    """
    Execute a single direct REST call to `model_id` on `provider_label` and return raw JSON text.
    Supports Gemini, OpenAI, Anthropic Claude, Groq, DeepSeek, xAI Grok, OpenRouter,
    Mistral, Perplexity, Cohere, Ollama, and Custom OpenAI-Compatible APIs.
    """
    p_info = AI_PROVIDERS.get(provider_label, AI_PROVIDERS["Google Gemini"])
    p_id = p_info["id"]
    clean_key = (api_key or "").strip()

    if p_id != "ollama" and not clean_key:
        raise ValueError(f"API Key for [{provider_label}] is missing — add it under AI & Settings.")

    # 1. Google Gemini Native REST API
    if p_id == "gemini":
        m_clean = model_id.strip().replace("models/", "")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{m_clean}:generateContent"
        )
        base_gen_cfg = {
            "temperature": temperature,
            "responseMimeType": "application/json",
        }
        gen_cfgs = [base_gen_cfg]
        # Gemini 3 models "think" at full depth by default (measured ~12s vs ~2s at "low"
        # for an email). The email + edit plan does not need deep reasoning, so cap it.
        if m_clean.startswith("gemini-3") or m_clean.startswith("gemini-flash"):
            gen_cfgs.insert(0, {**base_gen_cfg, "thinkingConfig": {"thinkingLevel": "low"}})
        resp_json = None
        for gen_cfg in gen_cfgs:
            payload = {
                "systemInstruction": {"parts": [{"text": system_instruction}]},
                "contents": [{"role": "user", "parts": [{"text": contents}]}],
                "generationConfig": gen_cfg,
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": _HTTP_USER_AGENT,
                    # Send the key as a header so it never appears in URLs, logs, or error text.
                    "x-goog-api-key": clean_key,
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    resp_json = json.loads(resp.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as he:
                if he.code == 400 and "thinkingConfig" in gen_cfg:
                    continue  # this model rejects the thinking setting: retry with defaults
                raise
        candidates = resp_json.get("candidates", [])
        if not candidates:
            raise ValueError(f"Empty candidates from {m_clean}")
        parts = candidates[0].get("content", {}).get("parts", [])
        chunks = [p.get("text", "") for p in parts if not p.get("thought") and "text" in p]
        if not chunks:
            chunks = [p.get("text", "") for p in parts if "text" in p]
        return "\n".join(chunks).strip()

    # 2. Anthropic Claude Native Messages REST API
    if p_id == "anthropic":
        url = p_info["base_url"]
        sys_with_json = (
            f"{system_instruction}\n\n"
            "CRITICAL: Respond ONLY with a raw, valid JSON object (no markdown fences or commentary)."
        )
        payload = {
            "model": model_id.strip(),
            "max_tokens": 4096,
            "temperature": temperature,
            "system": sys_with_json,
            "messages": [{"role": "user", "content": contents}],
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-api-key": clean_key,
                "anthropic-version": "2023-06-01",
                "User-Agent": _HTTP_USER_AGENT,
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp_json = json.loads(resp.read().decode("utf-8"))
        content_blocks = resp_json.get("content", [])
        chunks = [b.get("text", "") for b in content_blocks if b.get("type") == "text"]
        return "\n".join(chunks).strip()

    # 3. OpenAI-Compatible Chat Completions REST API
    # (OpenAI, Groq, DeepSeek, xAI Grok, OpenRouter, Mistral, Perplexity, Cohere, Ollama, Custom)
    url = (
        custom_base_url.strip()
        if p_id == "custom" and custom_base_url.strip()
        else p_info["base_url"]
    )
    sys_with_json = (
        f"{system_instruction}\n\n"
        "IMPORTANT: You must respond ONLY with a valid JSON object."
    )
    headers = {
        "Content-Type": "application/json",
        "User-Agent": _HTTP_USER_AGENT,
    }
    if clean_key and p_id != "ollama":
        headers["Authorization"] = f"Bearer {clean_key}"
    if p_id == "openrouter":
        headers["HTTP-Referer"] = "https://localhost"
        headers["X-Title"] = "MedhAI"

    # Try with response_format={"type": "json_object"} first; if a reasoning model (o3-mini,
    # deepseek-reasoner, sonar-reasoning) rejects response_format or temperature with HTTP 400,
    # automatically retry with plain messages!
    is_reasoning_model = any(
        tag in model_id.lower()
        for tag in ("o1", "o3", "o4", "reasoner", "r1", "qwq", "sonar-reasoning")
    )

    attempts = []
    if not is_reasoning_model:
        attempts.append(
            {
                "model": model_id.strip(),
                "messages": [
                    {"role": "system", "content": sys_with_json},
                    {"role": "user", "content": contents},
                ],
                "temperature": temperature,
                "response_format": {"type": "json_object"},
            }
        )
    attempts.append(
        {
            "model": model_id.strip(),
            "messages": [
                {"role": "system", "content": sys_with_json},
                {"role": "user", "content": contents},
            ],
        }
    )

    last_err = None
    for payload in attempts:
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                resp_json = json.loads(resp.read().decode("utf-8"))
            choices = resp_json.get("choices", [])
            if not choices:
                raise ValueError(f"Empty choices from {model_id}")
            return (choices[0].get("message", {}).get("content") or "").strip()
        except urllib.error.HTTPError as he:
            last_err = he
            # If HTTP 400 due to unsupported response_format/temperature, try the plain payload
            if he.code == 400 and len(attempts) > 1 and payload is attempts[0]:
                continue
            raise

    raise last_err


# Per-attempt network timeout. Hedging (below) means a slow model no longer blocks the run.
AI_ATTEMPT_TIMEOUT_SECONDS = 45
# If the current model has not answered after this long, start the next model in parallel.
AI_HEDGE_AFTER_SECONDS = 12
AI_MAX_PARALLEL_ATTEMPTS = 2
# How long to skip a model after it fails: overloaded/timeouts briefly, retired models for the session.
_COOLDOWN_BUSY_SECONDS = 300
_COOLDOWN_GONE_SECONDS = 6 * 3600


def _set_model_cooldown(prov_name: str, model_id: str, seconds: float) -> None:
    with _MODEL_COOLDOWN_LOCK:
        _MODEL_COOLDOWN_UNTIL[(prov_name, model_id)] = time.perf_counter() + seconds


def _model_in_cooldown(prov_name: str, model_id: str) -> bool:
    with _MODEL_COOLDOWN_LOCK:
        return _MODEL_COOLDOWN_UNTIL.get((prov_name, model_id), 0) > time.perf_counter()


def _build_ai_candidates(config: dict) -> list[dict]:
    """Ordered (provider, model, key) attempts: selected provider first, then other keyed providers."""
    primary_provider = config.get("ai_provider") or "Google Gemini"
    if primary_provider not in AI_PROVIDERS:
        primary_provider = "Google Gemini"

    provider_order = [primary_provider]
    if config.get("cross_provider_fallback", True):
        for prov_name in AI_PROVIDERS:
            if prov_name not in provider_order:
                key_val = (config.get("provider_api_keys", {}).get(prov_name) or "").strip()
                if key_val and prov_name != "Ollama (Local Free Offline AI)":
                    provider_order.append(prov_name)

    candidates = []
    for prov_name in provider_order:
        p_info = AI_PROVIDERS[prov_name]
        api_key = (config.get("provider_api_keys", {}).get(prov_name) or "").strip()
        if prov_name == "Google Gemini" and not api_key:
            api_key = (config.get("gemini_api_key") or "").strip()
        if p_info["id"] != "ollama" and not api_key:
            continue

        preferred_model = (
            config.get("provider_models", {}).get(prov_name)
            or (config.get("gemini_model") if prov_name == "Google Gemini" else "")
            or p_info["default_model"]
        ).strip()

        models = []
        cached_m = _WORKING_PROVIDER_MODEL.get(prov_name)
        if cached_m:
            models.append(cached_m)
        if preferred_model and preferred_model not in models:
            models.append(preferred_model)
        for m in p_info.get("models", []):
            if m not in models:
                models.append(m)
        for m in models:
            candidates.append({"provider": prov_name, "model": m, "key": api_key})

    # Skip models that recently failed, but keep them at the end as a last resort.
    fresh = [c for c in candidates if not _model_in_cooldown(c["provider"], c["model"])]
    cooling = [c for c in candidates if _model_in_cooldown(c["provider"], c["model"])]
    return fresh + cooling


def call_universal_ai_with_failover(
    config: dict,
    contents: str,
    system_instruction: str,
    temperature: float = 0.3,
    log_fn=None,
) -> tuple[dict, str, str]:
    """
    Call the selected AI provider/model with hedged multi-model failover:
    - a model that errors (503 overloaded, 404 retired, 429 quota, timeout) is skipped immediately
      and put on a cooldown so later JDs in the batch do not wait on it again;
    - a model that is simply slow gets a parallel backup request after AI_HEDGE_AFTER_SECONDS,
      and the first valid answer wins.
    Returns `(parsed_json_dict, provider_used, model_used)`.
    """
    candidates = _build_ai_candidates(config)
    if not candidates:
        raise RuntimeError("No AI provider has an API key — add one under AI & Settings.")

    results: "queue.Queue[tuple[dict, object, BaseException | None, float]]" = queue.Queue()
    custom_base_url = config.get("custom_ai_base_url", "")
    errors: list[str] = []
    dead_providers: set[str] = set()
    next_idx = 0
    in_flight = 0

    def _attempt(cand: dict) -> None:
        t0 = time.perf_counter()
        try:
            raw_text = _call_single_model_rest(
                provider_label=cand["provider"],
                model_id=cand["model"],
                api_key=cand["key"],
                contents=contents,
                system_instruction=system_instruction,
                temperature=temperature,
                custom_base_url=custom_base_url,
                timeout=AI_ATTEMPT_TIMEOUT_SECONDS,
            )
            results.put((cand, parse_ai_json_response(raw_text), None, time.perf_counter() - t0))
        except BaseException as exc:  # reported back to the coordinating thread
            results.put((cand, None, exc, time.perf_counter() - t0))

    def _launch_next() -> bool:
        nonlocal next_idx, in_flight
        while next_idx < len(candidates):
            cand = candidates[next_idx]
            next_idx += 1
            if cand["provider"] in dead_providers:
                continue
            in_flight += 1
            threading.Thread(target=_attempt, args=(cand,), daemon=True).start()
            return True
        return False

    _launch_next()
    hedge_at = time.perf_counter() + AI_HEDGE_AFTER_SECONDS

    while in_flight > 0:
        can_hedge = in_flight < AI_MAX_PARALLEL_ATTEMPTS and next_idx < len(candidates)
        wait_for = max(0.0, hedge_at - time.perf_counter()) if can_hedge else None
        try:
            cand, parsed, exc, dt = results.get(timeout=wait_for)
        except queue.Empty:
            if _launch_next() and log_fn:
                log_fn(
                    f"  • AI is slow (>{AI_HEDGE_AFTER_SECONDS}s) — also trying backup model "
                    f"[{candidates[next_idx - 1]['model']}] in parallel..."
                )
            hedge_at = time.perf_counter() + AI_HEDGE_AFTER_SECONDS
            continue

        in_flight -= 1
        prov_name, model_id = cand["provider"], cand["model"]

        if exc is None:
            _WORKING_PROVIDER_MODEL[prov_name] = model_id
            return parsed, prov_name, model_id

        if _WORKING_PROVIDER_MODEL.get(prov_name) == model_id:
            _WORKING_PROVIDER_MODEL.pop(prov_name, None)

        if isinstance(exc, urllib.error.HTTPError):
            code = exc.code
            try:
                err_body = exc.read().decode("utf-8", errors="ignore")
            except Exception:
                err_body = str(exc)

            if AI_PROVIDERS[prov_name]["id"] == "gemini":
                # Gemini 404s name a replacement model: try it next.
                for sug in re.findall(r"models/([a-zA-Z0-9.\-_]+)", err_body):
                    if sug != model_id and not any(
                        c["provider"] == prov_name and c["model"] == sug for c in candidates
                    ):
                        candidates.insert(next_idx, {"provider": prov_name, "model": sug, "key": cand["key"]})

            if code in (401, 403):
                dead_providers.add(prov_name)  # bad key: skip this provider's other models
                errors.append(f"{prov_name} ({model_id}) -> HTTP {code}: {err_body[:160]}")
            else:
                _set_model_cooldown(
                    prov_name, model_id, _COOLDOWN_GONE_SECONDS if code == 404 else _COOLDOWN_BUSY_SECONDS
                )
                errors.append(f"{prov_name} ({model_id}) -> HTTP {code}")
            reason = "busy (503)" if code == 503 else f"HTTP {code}"
        else:
            _set_model_cooldown(prov_name, model_id, _COOLDOWN_BUSY_SECONDS)
            errors.append(f"{prov_name} ({model_id}) -> {exc}")
            reason = str(exc) or type(exc).__name__

        if log_fn:
            log_fn(f"  ⚠️ [{prov_name} -> {model_id}] {reason} after {dt:.1f}s — switching to next model...")

        # A failed slot is refilled at once (no waiting on a model we know has failed).
        if in_flight < AI_MAX_PARALLEL_ATTEMPTS and _launch_next():
            hedge_at = time.perf_counter() + AI_HEDGE_AFTER_SECONDS

    raise RuntimeError(
        "All configured AI models failed or are unreachable:\n  - "
        + "\n  - ".join(errors[:8])
    )


def process_jd_single_shot_ai(
    config: dict,
    employment_type: str,
    jd_text: str,
    resume_path: str,
    should_tailor: bool,
    custom_note: str,
    signature_block: str,
    log_fn=None,
) -> dict:
    """
    Universal single-shot AI call across any selected provider/model with instant failover
    and hard Python guardrails locking years of experience and job roles.
    """
    plain_resume, numbered_resume = get_cached_resume_data(resume_path)
    true_resume_years = detect_resume_true_years(plain_resume)

    gem_instructions = config.get("gem_instructions", DEFAULT_GEM_INSTRUCTION)
    tailor_instructions = config.get(
        "resume_tailor_instructions", DEFAULT_RESUME_TAILOR_INSTRUCTION
    )

    sig_instruction = (
        f"\n=== CANDIDATE SIGNATURE / SUBMISSION BLOCK (APPEND AT END OF EMAIL BODY) ===\n{signature_block.strip()}\n"
        if signature_block.strip()
        else ""
    )
    years_lock_note = (
        f"\nCRITICAL FACT LOCK: The candidate's true experience in their resume is {true_resume_years} years. "
        f"NEVER claim more than {true_resume_years} years in the email or resume, even if the JD asks for more!\n"
        if true_resume_years
        else "\nCRITICAL FACT LOCK: Never alter or inflate the candidate's years of experience or job roles!\n"
    )

    if should_tailor or custom_note.strip():
        combined_system = (
            f"{gem_instructions.strip()}\n\n"
            f"=== ADDITIONAL TASK: 80%+ JD SKILL & TECHNICAL POINT UPDATES (LOCK EXPERIENCE & ROLES) ===\n"
            f"{tailor_instructions.strip()}\n"
            f"{years_lock_note}\n"
            "Return STRICTLY a single JSON object with keys:\n"
            "{\n"
            '  "recipient_email": "extracted email from JD",\n'
            '  "subject": "tailored email subject",\n'
            '  "body": "tailored email body (NO ** asterisks)",\n'
            '  "edits": [\n'
            "    {\n"
            '      "action": "add_bullet_after" or "replace",\n'
            '      "line_number": 12,\n'
            '      "original_text": "exact substring from [Line 12] (or anchor line text)",\n'
            '      "replacement_text": "new technical bullet point OR updated skill/bullet text",\n'
            '      "reason": "JD technical skill covered"\n'
            "    }\n"
            "  ]\n"
            "}"
        )
        note_section = (
            f"\n=== USER SPECIFIC RESUME TWEAK NOTE ===\n{custom_note.strip()}\n"
            if custom_note.strip()
            else ""
        )
        prompt = (
            f"=== EMPLOYMENT MODEL ===\n{employment_type}\n\n"
            f"=== JOB DESCRIPTION (JD) & INFO ===\n{jd_text}\n"
            f"{note_section}"
            f"{sig_instruction}"
            f"{years_lock_note}\n"
            f"=== CANDIDATE RESUME LINES (UPDATE ONLY TECHNICAL SKILLS & TECHNICAL POINTS) ===\n{numbered_resume}\n\n"
            "IMPORTANT: Generate 8 to 14 technical edits combining `\"action\": \"add_bullet_after\"` "
            "(to add 4-6 new technical project bullet points matching the JD's tools/responsibilities) "
            "AND `\"action\": \"replace\"` (to update Technical Skills rows and technical bullet points). "
            "STRICTLY DO NOT change years of experience, job roles/titles, client names, or dates!"
        )
    else:
        combined_system = (
            f"{gem_instructions.strip()}\n"
            f"{years_lock_note}\n"
            "Return STRICTLY a single JSON object with keys:\n"
            '{"recipient_email": "...", "subject": "...", "body": "..."}'
        )
        concise_resume = plain_resume[:6000]
        prompt = (
            f"=== EMPLOYMENT MODEL ===\n{employment_type}\n\n"
            f"=== JOB DESCRIPTION (JD) & INFO ===\n{jd_text}\n"
            f"{sig_instruction}"
            f"{years_lock_note}\n"
            f"=== CANDIDATE RESUME ===\n{concise_resume}\n"
        )

    data, used_provider, used_model = call_universal_ai_with_failover(
        config=config,
        contents=prompt,
        system_instruction=combined_system,
        temperature=0.3,
        log_fn=log_fn,
    )

    body_text = clean_email_body_no_asterisks(data.get("body") or "")
    body_text = enforce_years_of_experience_lock("", body_text, true_resume_years)

    if signature_block.strip():
        first_sig_line = signature_block.strip().splitlines()[0].strip()
        if first_sig_line and first_sig_line not in body_text:
            body_text = f"{body_text}\n\n{signature_block.strip()}"

    return {
        "recipient_email": (data.get("recipient_email") or "").strip(),
        "subject": clean_email_body_no_asterisks(
            data.get("subject") or f"Application for {employment_type} Role"
        ),
        "body": body_text,
        "edits": [e for e in data["edits"] if isinstance(e, dict)] if isinstance(data.get("edits"), list) else [],
        "provider_used": used_provider,
        "model_used": used_model,
    }
