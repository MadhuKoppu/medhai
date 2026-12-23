"""Paths, defaults, prompts and loading/saving of the MedhAI settings file."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import shutil
import threading
from pathlib import Path

from medhai_app.files import write_safely
from medhai_app.linkedin import (
    DEFAULT_COMMENT_SIGNOFF,
    DEFAULT_COMMENT_SIGNOFF_SHORT,
    DEFAULT_LINKEDIN_INSTRUCTION,
    DM_MAX_DEFAULT,
    NOTE_MAX_DEFAULT,
    OLD_DEFAULT_LINKEDIN_HASHES,
)
from medhai_app.providers import AI_PROVIDERS

INITIAL_CWD = Path.cwd().resolve()
try:
    # Repository root (one level above this package), so history and tailored
    # resumes stay where earlier single-file releases wrote them.
    SCRIPT_DIR = Path(__file__).resolve().parent.parent
except NameError:
    SCRIPT_DIR = INITIAL_CWD

CONFIG_PATH = Path.home() / ".medhai_config.json"
_SAVE_LOCK = threading.Lock()
LEGACY_CONFIG_PATH = Path.home() / ".jd_mailer_config.json"
PRIMARY_HISTORY_CSV_PATH = SCRIPT_DIR / "sent_applications.csv"
BACKUP_HISTORY_CSV_PATH = Path.home() / ".medhai_sent_applications.csv"
LEGACY_HISTORY_CSV_PATH = Path.home() / ".jd_mailer_sent_applications.csv"


DEFAULT_C2C_SIGNATURE = (
    "Best regards,\n"
    "Your Full Name\n"
    "your.c2c.email@example.com\n"
    "000-000-0000"
)

DEFAULT_W2_SIGNATURE = (
    "Best regards,\n"
    "Your Full Name\n"
    "your.w2.email@example.com\n"
    "000-000-0000"
)

DEFAULT_FOLLOWUP_TEMPLATE = (
    "Hi,\n\n"
    "I hope you are doing well.\n\n"
    "I wanted to quickly follow up on my application for the {subject} role I sent on {date}. "
    "I remain very interested and available immediately to support your team.\n\n"
    "Please let me know if you need any additional details or if we can schedule a quick call.\n\n"
    "{signature}"
)

DEFAULT_GEM_INSTRUCTION = (
    "You are writing a direct job-application email on behalf of a senior software engineer "
    "(using the candidate's full name from their resume or signature) to a technical recruiter or hiring manager.\n"
    "Your goal is to write a formal, natural, human-sounding email that immediately catches a busy "
    "recruiter's eye in the first 3 seconds—and NEVER sounds like generic AI-generated text.\n\n"
    "STRICT ANTI-HALLUCINATION & FORMATTING RULES:\n"
    "1. NEVER ALTER YEARS OF EXPERIENCE OR JOB ROLES:\n"
    "   - Always use the candidate's EXACT years of experience as written in their resume "
    "(e.g., if the resume states 9+ years and the JD asks for 12+ years, NEVER claim 12+ years—use "
    "the resume's true years or write 'With extensive hands-on experience...').\n"
    "2. ZERO MARKDOWN ASTERISKS:\n"
    "   - NEVER output `**` or `*` anywhere in the email subject or body.\n"
    "   - Format bullet points as plain hyphen lines with a short category title and colon: "
    "`- Category Name: Specific proof...`\n"
    "3. BANNED AI CLICHÉS:\n"
    "   - Never use robotic AI words like 'thrilled', 'delighted', 'testament', 'delve', 'beacon', "
    "'unparalleled', 'spearheaded', 'synergy', 'dynamic', 'passionate about', or 'seamlessly'.\n"
    "   - Write the way a seasoned, confident senior engineer actually writes: direct, formal, "
    "factual, and anchored to real production systems, named enterprise clients, and measurable outcomes.\n\n"
    "EXACT EMAIL STRUCTURE TO FOLLOW:\n"
    "1. SUBJECT LINE:\n"
    "   - Extract the exact Job Title, Location/Remote status, and Job ID (if present) from the JD.\n"
    "   - Format: 'Application: <Job Title> (<Location/Remote> - <C2C or W2/Full-Time>) - <Candidate Name>'\n"
    "2. GREETING & POLITE OPENER:\n"
    "   - Greet the recruiter by first name if their name appears in the JD or email address "
    "(e.g., 'Hi Alex,'); otherwise write 'Hi,'.\n"
    "   - On the very next line, write: 'I hope you are doing well.'\n"
    "3. EYE-CATCHING OPENING PARAGRAPH (2 SENTENCES):\n"
    "   - Write a smooth 2-sentence paragraph:\n"
    "     'I am writing to express my strong interest in the <Exact Job Title> position. With extensive "
    "hands-on experience designing and modernizing scalable enterprise applications across <Top 3 Core "
    "Technologies from JD>—specifically within the <Target Industry/Domain from JD & Resume> sector—I am "
    "eager to contribute to your team's initiatives on a <Corp-to-Corp (C2C) OR Full-Time or W2> basis.'\n"
    "4. 4 TARGETED QUALIFICATION BULLETS:\n"
    "   - Start with the transition line: 'Key qualifications aligned with your requirements include:'\n"
    "   - Write 4 crisp, factual bullets matching the JD's top requirements to real achievements, "
    "client/company names from the candidate's resume, and metrics from the resume (NO `**` asterisks):\n"
    "     - <Core Architecture & Primary Stack>: <True experience from resume + exact frameworks + production scale>.\n"
    "     - <Domain Expertise & Recent Client Impact>: <Recent client project from resume + tools + concrete result>.\n"
    "     - <APIs, State Management, or Microservices>: <Specific integration, messaging, or service layer expertise>.\n"
    "     - <Quality, Performance & CI/CD>: <Testing frameworks, performance optimization, and CI/CD pipelines>.\n"
    "5. CLOSING & CALL TO ACTION:\n"
    "   - If C2C: 'I am available immediately on Corp-to-Corp (C2C) terms. My resume is attached for your review.\n"
    "I look forward to discussing how my engineering background can support your client's technical roadmap.'\n"
    "   - If W2 / Full-Time: 'I am open to both Full-Time / Permanent and W2 contract arrangements. "
    "My resume is attached for your review.\nI look forward to discussing how my engineering background "
    "can support your client's technical roadmap.'\n"
    "6. CLEAN SIGN-OFF:\n"
    "   - Append the provided Candidate Signature block cleanly at the bottom without duplicating lines.\n"
    "7. EMAIL EXTRACTION:\n"
    "   - Extract the primary recruiter or hiring contact email address from the JD text."
)

DEFAULT_RESUME_TAILOR_INSTRUCTION = (
    "You are a surgical technical resume optimizer operating under a STRICT ZERO-FORMAT-CHANGE "
    "and ZERO-EXPERIENCE-INFLATION lock.\n"
    "Your goal is to align the candidate's Technical Skills and technical project bullet points so "
    "the resume matches 80%+ of the technical skills, tools, frameworks, and responsibilities in the "
    "Job Description (JD)—WITHOUT EVER altering the candidate's years of experience, job roles/titles, "
    "client names, or employment dates.\n\n"
    "ABSOLUTE PROHIBITIONS (NEVER VIOLATE):\n"
    "1. NEVER CHANGE YEARS OF EXPERIENCE:\n"
    "   - If the resume says '9+ years' (or '8 years', etc.) and the JD asks for '12+ years', "
    "DO NOT change '9+ years' to '12+ years'! Never alter any number of years of experience.\n"
    "2. NEVER TOUCH JOB ROLES, TITLES, CLIENTS, DATES, OR HEADERS:\n"
    "   - NEVER modify job titles/roles, client/company names, project dates, education, or section headers.\n"
    "3. UPDATE & ADD ONLY TECHNICAL SKILLS AND TECHNICAL PROJECT POINTS (8 TO 14 EDITS):\n"
    "   - `\"action\": \"add_bullet_after\"` (4 to 6 new technical points): Pick an existing technical "
    "bullet line (`line_number` and `original_text`) inside the candidate's recent Client Experience "
    "projects or Summary, and write a new technical responsibility bullet (`replacement_text`) showing "
    "how the candidate used the JD's required tools/frameworks/architectures within that project.\n"
    "   - `\"action\": \"replace\"` (4 to 8 technical updates): Update existing Technical Skills rows "
    "(`line_number` and `original_text`) to add missing JD tools, frameworks, cloud services, testing "
    "libraries, and CI/CD tools (keeping bold category prefixes like 'Cloud & DevOps: ' untouched), "
    "and refine existing technical experience bullets to incorporate exact JD technical skills.\n"
    "4. NATURAL HUMAN ENGINEERING TONE:\n"
    "   - Write in crisp, authentic senior-engineer language—zero robotic AI clichés."
)

# Job Discovery sources that need no key (kept in step with discovery/engine.py DEFAULT_SOURCES).
_DISCOVERY_FREE_SOURCES = ["directory", "hackernews", "weworkremotely", "remotive", "remoteok", "himalayas",
                           "jobicy", "workingnomads", "arbeitnow"]

DEFAULT_CONFIG = {
    "ai_provider": "Anthropic (Claude)",
    "gemini_api_key": os.environ.get("GEMINI_API_KEY", ""),
    "gemini_model": "gemini-3.8-flash",
    # Per-provider saved API keys and preferred models so switching providers never loses keys
    "provider_api_keys": {
        "Google Gemini": os.environ.get("GEMINI_API_KEY", ""),
        "OpenAI (ChatGPT)": os.environ.get("OPENAI_API_KEY", ""),
        "Anthropic (Claude)": os.environ.get("ANTHROPIC_API_KEY", ""),
        "Groq (Ultra-Fast Llama / DeepSeek)": os.environ.get("GROQ_API_KEY", ""),
        "DeepSeek (V3 & R1)": os.environ.get("DEEPSEEK_API_KEY", ""),
        "xAI (Grok)": os.environ.get("XAI_API_KEY", ""),
        "OpenRouter (200+ Models)": os.environ.get("OPENROUTER_API_KEY", ""),
        "Mistral AI": os.environ.get("MISTRAL_API_KEY", ""),
        "Perplexity AI (Sonar)": os.environ.get("PERPLEXITY_API_KEY", ""),
        "Cohere (Command R)": os.environ.get("COHERE_API_KEY", ""),
        "Ollama (Local Free Offline AI)": "ollama-local",
        "Custom OpenAI-Compatible API": "",
    },
    "provider_models": {
        prov: info["default_model"] for prov, info in AI_PROVIDERS.items()
    },
    "custom_ai_base_url": "https://api.together.xyz/v1/chat/completions",
    "cross_provider_fallback": True,
    # SMTP Settings
    "smtp_server": "smtp.gmail.com",
    "smtp_port": 587,
    "batch_delay_seconds": 2,
    "custom_csv_path": "",
    # Dedicated C2C Gmail Account
    "c2c_sender_email": "",
    "c2c_sender_app_password": "",
    # Dedicated W2 / Full-Time Gmail Account
    "w2_sender_email": "",
    "w2_sender_app_password": "",
    # Optional Additional Accounts [{"email": "...", "app_password": "..."}]
    "extra_gmail_accounts": [],
    # Default Resumes & Per-Panel Toggles
    "c2c_resume_path": "",
    "w2_resume_path": "",
    "tailor_c2c_resume": False,
    "tailor_w2_resume": False,
    "convert_c2c_pdf": False,
    "convert_w2_pdf": False,
    "append_c2c_sig": True,
    "append_w2_sig": True,
    # Signatures & Prompts
    "c2c_signature": DEFAULT_C2C_SIGNATURE,
    "w2_signature": DEFAULT_W2_SIGNATURE,
    "followup_template": DEFAULT_FOLLOWUP_TEMPLATE,
    "gem_instructions": DEFAULT_GEM_INSTRUCTION,
    "resume_tailor_instructions": DEFAULT_RESUME_TAILOR_INSTRUCTION,
    # LinkedIn writer: one style guide used for every comment, DM and connection note
    "linkedin_instructions": DEFAULT_LINKEDIN_INSTRUCTION,
    "linkedin_note_max_chars": NOTE_MAX_DEFAULT,  # 200 on free accounts, 300 with Premium
    "linkedin_dm_max_chars": DM_MAX_DEFAULT,
    # Contact details (email, phone, website links) from the C2C / W2 signature
    "linkedin_contact_in_dm": True,  # name, email, phone and links under every DM
    "linkedin_contact_in_comment": True,  # email and links (never phone) on hiring-post comments
    "linkedin_contact_in_note": True,  # email in a connection note when it still fits
    # Facts about you that are not on a resume: location / time zone, availability, relocation, visa
    "linkedin_about_me": "",
    "linkedin_comment_signoff": DEFAULT_COMMENT_SIGNOFF,  # when the post has an email for the resume
    "linkedin_comment_signoff_short": DEFAULT_COMMENT_SIGNOFF_SHORT,  # when it doesn't
    "prompt_version": 5,
    "claude_default_applied": True,
    # Workflow Toggles
    "dry_run": False,
    "review_before_send": False,
    "duplicate_guard": True,
    # Security: only retry SMTP without TLS certificate verification when explicitly enabled
    "allow_insecure_smtp_tls": False,
    # Job discovery: search criteria
    "discovery_keywords": "",
    "discovery_exclude": "",
    "discovery_locations": "",
    "discovery_max_age_days": 7,
    "discovery_job_type": "Any",
    "discovery_remote_only": False,
    "discovery_search_description": False,
    "discovery_only_with_email": False,
    "discovery_hide_applied": True,
    "discovery_hide_dismissed": True,
    # Job discovery: checks read from each JD
    "discovery_work_mode": "Any",
    "discovery_sponsorship": "Any",
    "discovery_clearance": "Any",
    "discovery_level": "Any",
    "discovery_max_years": "",
    "discovery_min_pay": "",
    "discovery_pay_required": False,
    "discovery_jd_must": "",
    "discovery_jd_exclude": "",
    "discovery_min_match": "",
    "discovery_only_new": True,
    "discovery_hide_undated": True,
    "discovery_work_auth": "Any",
    "discovery_exclude_no_c2c": False,
    "discovery_everify_only": False,
    "discovery_hide_no_jd": True,
    # Job discovery: spam, scams and ghost jobs
    "discovery_skip_scam": True,
    "discovery_skip_spam": True,
    "discovery_skip_ghost": True,
    "discovery_skip_repost": True,
    "discovery_skip_no_company": True,
    "discovery_skip_free_email": True,
    "discovery_skip_aggregator": True,
    "discovery_skip_off_target": True,
    "discovery_skip_contacted": False,
    "discovery_blocked": "",
    "discovery_view": "all",
    # Job discovery: sources
    "discovery_sources": ["companies", *_DISCOVERY_FREE_SOURCES],
    "discovery_sources_rev": 2,
    "discovery_companies": "",
    "discovery_country": "us",
    "discovery_inbox_days": 7,
    "discovery_inbox_max": 200,
    # Job discovery: optional API keys (free tiers)
    "adzuna_app_id": "",
    "adzuna_app_key": "",
    "jsearch_api_key": "",
    "usajobs_api_key": "",
    "usajobs_email": "",
    "jooble_api_key": "",
    "serpapi_api_key": "",
}


def _normalize_app_password(raw_pw: str, is_gmail: bool = True) -> str:
    """
    Clean an App Password string without ever corrupting it:
    - Strips spaces, non-breaking spaces, zero-width chars, and quotes.
    - If a 4x4 spaced Google App Password pattern (`xxxx xxxx xxxx xxxx`) was pasted onto
      an existing password string, extracts that exact 16-character block.
    - If `is_gmail` is True and the stripped string is a 32-character concatenation
      (from pasting a new 16-char password onto an old 16-char password in a masked field),
      returns the newly pasted 16-character half (`[-16:]`).
    """
    if not raw_pw:
        return ""
    s = (
        str(raw_pw)
        .replace("\xa0", " ")
        .replace("\u200b", "")
        .replace("\ufeff", "")
        .strip()
        .strip("\"'")
    )
    # Check if there is an explicit 4x4 spaced Google App Password block inside the string
    spaced_blocks = re.findall(
        r"([a-zA-Z]{4})\s+([a-zA-Z]{4})\s+([a-zA-Z]{4})\s+([a-zA-Z]{4})", s
    )
    if spaced_blocks:
        return "".join(spaced_blocks[-1])

    compact = re.sub(r"\s+", "", s)
    if is_gmail and len(compact) == 32:
        # A 16-char password was pasted directly onto an existing 16-char password
        return compact[-16:]
    return compact


def load_config() -> dict:
    """Load saved configuration from disk or return defaults (migrating legacy keys & prompts)."""
    config = copy.deepcopy(DEFAULT_CONFIG)
    source_path = CONFIG_PATH if CONFIG_PATH.exists() else LEGACY_CONFIG_PATH
    if source_path.exists():
        try:
            with open(source_path, "r", encoding="utf-8") as f:
                saved = json.load(f)
                saved_keys = saved.pop("provider_api_keys", {})
                saved_models = saved.pop("provider_models", {})
                config.update(saved)
                if isinstance(saved_keys, dict):
                    config["provider_api_keys"].update(saved_keys)
                if isinstance(saved_models, dict):
                    config["provider_models"].update(saved_models)

                if config.get("gemini_api_key") and not config["provider_api_keys"].get("Google Gemini"):
                    config["provider_api_keys"]["Google Gemini"] = config["gemini_api_key"]
                if config.get("gemini_model") == "gemini-2.5-flash":
                    config["gemini_model"] = "gemini-3.8-flash"
                    config["provider_models"]["Google Gemini"] = "gemini-3.8-flash"
                # Prefer Claude for existing users who already configured an Anthropic key. Only once:
                # repeating it on every start would undo choosing Gemini in Settings.
                if (
                    not saved.get("claude_default_applied")
                    and saved.get("ai_provider") == "Google Gemini"
                    and config["provider_api_keys"].get("Anthropic (Claude)")
                ):
                    config["ai_provider"] = "Anthropic (Claude)"
                config["claude_default_applied"] = True
                if str(config["provider_models"].get("Anthropic (Claude)", "")).startswith("claude-3"):
                    config["provider_models"]["Anthropic (Claude)"] = "claude-sonnet-4-5"
                if "discovery_hide_no_jd" not in saved:
                    config["discovery_hide_no_jd"] = True

                if saved.get("sender_email") and not config.get("c2c_sender_email"):
                    config["c2c_sender_email"] = saved["sender_email"]
                    config["c2c_sender_app_password"] = saved.get("sender_app_password", "")
                if saved.get("sender_email") and not config.get("w2_sender_email"):
                    config["w2_sender_email"] = saved["sender_email"]
                    config["w2_sender_app_password"] = saved.get("sender_app_password", "")
                if int(saved.get("discovery_sources_rev") or 1) < 2 and isinstance(saved.get("discovery_sources"), list):
                    # New free sources (built-in employers and more boards) are switched on once.
                    config["discovery_sources"] = list(dict.fromkeys(saved["discovery_sources"] + _DISCOVERY_FREE_SOURCES))
                    config["discovery_sources_rev"] = 2
                if saved.get("discovery_remote_only") and "discovery_work_mode" not in saved:
                    config["discovery_work_mode"] = "Remote"  # "Remote only" became the Work mode filter
                saved_style = str(saved.get("linkedin_instructions") or "")
                if saved_style and hashlib.sha256(saved_style.encode()).hexdigest()[:16] in OLD_DEFAULT_LINKEDIN_HASHES:
                    config["linkedin_instructions"] = DEFAULT_LINKEDIN_INSTRUCTION  # untouched old default: upgrade
                if int(config.get("smtp_port") or 587) == 465:
                    config["smtp_port"] = 587
                if int(saved.get("prompt_version") or 1) < 5:
                    config["gem_instructions"] = DEFAULT_GEM_INSTRUCTION
                    config["resume_tailor_instructions"] = DEFAULT_RESUME_TAILOR_INSTRUCTION
                    config["prompt_version"] = 5
                    save_config(config)
        except Exception as exc:
            # Unreadable settings: keep the file, because the next save would replace every key,
            # password and signature in it with the defaults.
            backup = source_path.with_name(source_path.name + ".broken")
            try:
                shutil.copy2(source_path, backup)
                print(f"Warning: could not read {source_path} ({exc}). A copy was kept at {backup}.")
            except OSError:
                pass
    # Copy settings from older releases to the MedhAI path without deleting the original.
    if source_path == LEGACY_CONFIG_PATH and not CONFIG_PATH.exists():
        save_config(config)
    return config


def save_config(config: dict) -> None:
    """Save configuration to disk."""
    try:
        with _SAVE_LOCK:
            write_safely(CONFIG_PATH, json.dumps(config, indent=2))
    except Exception as exc:
        print(f"Warning: Could not save config: {exc}")
