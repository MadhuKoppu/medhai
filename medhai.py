#!/usr/bin/env python3
"""
MedhAI — Intelligent Career Automation.
Multi-provider AI resume tailoring, personalized recruiter outreach,
batch application workflows, and follow-up tracking (C2C & W2/Full-Time).

Supported AI Providers & Models (Zero Extra SDK Packages Required):
1. Google Gemini:
   gemini-3.8-flash, gemini-3.5-flash-lite, gemini-3.1-flash-lite, gemini-flash-lite-latest,
   gemini-3-flash-preview, gemini-3.5-flash, gemini-flash-latest
2. OpenAI (ChatGPT):
   gpt-4.1-mini, gpt-4.1, gpt-4.1-nano, gpt-4o-mini, gpt-4o, o4-mini, o3-mini, gpt-4-turbo
3. Anthropic (Claude):
   claude-sonnet-4-20250514, claude-3-7-sonnet-latest, claude-3-5-sonnet-latest,
   claude-3-5-haiku-latest, claude-3-opus-latest
4. Groq (Ultra-Fast LPU - Llama / DeepSeek / Qwen):
   llama-3.3-70b-versatile, llama-3.1-8b-instant, deepseek-r1-distill-llama-70b,
   qwen-qwq-32b, gemma2-9b-it, mixtral-8x7b-32768
5. DeepSeek:
   deepseek-chat (DeepSeek-V3), deepseek-reasoner (DeepSeek-R1)
6. xAI (Grok):
   grok-3-mini-beta, grok-3-beta, grok-2-latest
7. OpenRouter (200+ Models with 1 Key):
   google/gemini-2.5-flash, openai/gpt-4o-mini, anthropic/claude-3.5-sonnet,
   meta-llama/llama-3.3-70b-instruct, deepseek/deepseek-chat, qwen/qwen-2.5-72b-instruct
8. Mistral AI:
   mistral-small-latest, mistral-large-latest, codestral-latest, ministral-8b-latest
9. Perplexity AI (Sonar):
   sonar, sonar-pro, sonar-reasoning
10. Cohere (Command):
    command-a-03-2025, command-r-plus-08-2024, command-r-08-2024
11. Ollama (100% Free Local Offline Models):
    llama3.2, llama3.1, qwen2.5, deepseek-r1, mistral, gemma2
12. Custom OpenAI-Compatible Endpoint (Together AI, Fireworks, Azure, LM Studio, vLLM)

All Core Features Preserved:
- Hard Lock on Years of Experience, Job Roles, Clients & Dates (Zero Hallucination)
- 80%+ JD Skill & Technical Point Tailoring with OpenXML Format-Cloned Bullet Insertion
- Multi-Gmail / Multi-SMTP Support (Gmail, Outlook/Office365, Yahoo, iCloud, Zoho, Custom)
- Multi-Folder Local CSV Discovery, Sync & 1-Click Threaded Follow-Ups

Setup Requirements (run in your terminal):
    pip install pypdf python-docx
"""

import copy
import csv
from datetime import datetime
from email.message import EmailMessage
from email.utils import make_msgid
import html
import io
import json
import mimetypes
import os
from pathlib import Path
import queue
from concurrent.futures import ThreadPoolExecutor
import re
import shutil
import smtplib
import ssl
import subprocess
import tempfile
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import urllib.error
import urllib.request

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

try:
    import docx
    from docx.oxml.ns import qn
    from docx.text.paragraph import Paragraph
except ImportError:
    docx = None
    qn = None
    Paragraph = None

try:
    import docx2pdf
except ImportError:
    docx2pdf = None

INITIAL_CWD = Path.cwd().resolve()
try:
    SCRIPT_DIR = Path(__file__).resolve().parent
except NameError:
    SCRIPT_DIR = INITIAL_CWD

CONFIG_PATH = Path.home() / ".medhai_config.json"
LEGACY_CONFIG_PATH = Path.home() / ".jd_mailer_config.json"
PRIMARY_HISTORY_CSV_PATH = SCRIPT_DIR / "sent_applications.csv"
BACKUP_HISTORY_CSV_PATH = Path.home() / ".medhai_sent_applications.csv"
LEGACY_HISTORY_CSV_PATH = Path.home() / ".jd_mailer_sent_applications.csv"

# ================= Universal AI Providers & Popular Models Registry =================

AI_PROVIDERS = {
    "Google Gemini": {
        "id": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "default_model": "gemini-3.8-flash",
        "models": [
            # Fast, reliable "lite" models come right after the default so failover is quick.
            # (gemini-2.x models are retired for new keys and only ever returned 404.)
            "gemini-3.8-flash",
            "gemini-3.5-flash-lite",
            "gemini-3.1-flash-lite",
            "gemini-flash-lite-latest",
            "gemini-3-flash-preview",
            "gemini-3.5-flash",
            "gemini-flash-latest",
        ],
    },
    "OpenAI (ChatGPT)": {
        "id": "openai",
        "base_url": "https://api.openai.com/v1/chat/completions",
        "models_url": "https://api.openai.com/v1/models",
        "default_model": "gpt-4o-mini",
        "models": [
            "gpt-4o-mini",
            "gpt-4o",
            "gpt-4.1-mini",
            "gpt-4.1",
            "gpt-4.1-nano",
            "o4-mini",
            "o3-mini",
            "gpt-4-turbo",
        ],
    },
    "Anthropic (Claude)": {
        "id": "anthropic",
        "base_url": "https://api.anthropic.com/v1/messages",
        "models_url": "https://api.anthropic.com/v1/models",
        "default_model": "claude-3-7-sonnet-latest",
        "models": [
            "claude-sonnet-4-20250514",
            "claude-3-7-sonnet-latest",
            "claude-3-5-sonnet-latest",
            "claude-3-5-haiku-latest",
            "claude-3-opus-latest",
        ],
    },
    "Groq (Ultra-Fast Llama / DeepSeek)": {
        "id": "groq",
        "base_url": "https://api.groq.com/openai/v1/chat/completions",
        "models_url": "https://api.groq.com/openai/v1/models",
        "default_model": "llama-3.3-70b-versatile",
        "models": [
            "llama-3.3-70b-versatile",
            "llama-3.1-8b-instant",
            "deepseek-r1-distill-llama-70b",
            "qwen-qwq-32b",
            "gemma2-9b-it",
            "mixtral-8x7b-32768",
        ],
    },
    "DeepSeek (V3 & R1)": {
        "id": "deepseek",
        "base_url": "https://api.deepseek.com/chat/completions",
        "models_url": "https://api.deepseek.com/models",
        "default_model": "deepseek-chat",
        "models": [
            "deepseek-chat",
            "deepseek-reasoner",
        ],
    },
    "xAI (Grok)": {
        "id": "xai",
        "base_url": "https://api.x.ai/v1/chat/completions",
        "models_url": "https://api.x.ai/v1/models",
        "default_model": "grok-3-mini-beta",
        "models": [
            "grok-3-mini-beta",
            "grok-3-beta",
            "grok-2-latest",
        ],
    },
    "OpenRouter (200+ Models)": {
        "id": "openrouter",
        "base_url": "https://openrouter.ai/api/v1/chat/completions",
        "models_url": "https://openrouter.ai/api/v1/models",
        "default_model": "google/gemini-2.5-flash",
        "models": [
            "google/gemini-2.5-flash",
            "openai/gpt-4o-mini",
            "openai/gpt-4o",
            "anthropic/claude-3.7-sonnet",
            "anthropic/claude-3.5-sonnet",
            "meta-llama/llama-3.3-70b-instruct",
            "deepseek/deepseek-chat",
            "qwen/qwen-2.5-72b-instruct",
        ],
    },
    "Mistral AI": {
        "id": "mistral",
        "base_url": "https://api.mistral.ai/v1/chat/completions",
        "models_url": "https://api.mistral.ai/v1/models",
        "default_model": "mistral-small-latest",
        "models": [
            "mistral-small-latest",
            "mistral-large-latest",
            "codestral-latest",
            "ministral-8b-latest",
        ],
    },
    "Perplexity AI (Sonar)": {
        "id": "perplexity",
        "base_url": "https://api.perplexity.ai/chat/completions",
        "default_model": "sonar",
        "models": [
            "sonar",
            "sonar-pro",
            "sonar-reasoning",
        ],
    },
    "Cohere (Command R)": {
        "id": "cohere",
        "base_url": "https://api.cohere.ai/compatibility/v1/chat/completions",
        "default_model": "command-a-03-2025",
        "models": [
            "command-a-03-2025",
            "command-r-plus-08-2024",
            "command-r-08-2024",
        ],
    },
    "Ollama (Local Free Offline AI)": {
        "id": "ollama",
        "base_url": "http://localhost:11434/v1/chat/completions",
        "models_url": "http://localhost:11434/api/tags",
        "default_model": "llama3.2",
        "models": [
            "llama3.2",
            "llama3.1",
            "qwen2.5",
            "deepseek-r1",
            "mistral",
            "gemma2",
        ],
    },
    "Custom OpenAI-Compatible API": {
        "id": "custom",
        "base_url": "https://api.together.xyz/v1/chat/completions",
        "default_model": "meta-llama/Llama-3.3-70B-Instruct-Turbo",
        "models": [
            "meta-llama/Llama-3.3-70B-Instruct-Turbo",
            "Qwen/Qwen2.5-72B-Instruct-Turbo",
            "deepseek-ai/DeepSeek-V3",
        ],
    },
}

SMTP_PRESETS = {
    "Gmail (smtp.gmail.com:587)": ("smtp.gmail.com", 587),
    "Outlook / Office 365 (smtp.office365.com:587)": ("smtp.office365.com", 587),
    "Yahoo Mail (smtp.mail.yahoo.com:587)": ("smtp.mail.yahoo.com", 587),
    "iCloud Mail (smtp.mail.me.com:587)": ("smtp.mail.me.com", 587),
    "Zoho Mail (smtp.zoho.com:587)": ("smtp.zoho.com", 587),
    "Custom SMTP Server": ("", 587),
}

# In-memory caches for speed
_RESUME_CACHE: dict[tuple[str, float], tuple[str, str]] = {}
_DISCOVERED_MODELS_CACHE: dict[str, list[str]] = {}
_WORKING_PROVIDER_MODEL: dict[str, str] = {}
_WORKING_SMTP_STRATEGY: dict[str, tuple[int, str, bool]] = {}
# (provider, model) -> perf_counter() time until which the model is skipped (overloaded / retired)
_MODEL_COOLDOWN_UNTIL: dict[tuple[str, str], float] = {}
_MODEL_COOLDOWN_LOCK = threading.Lock()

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

DEFAULT_CONFIG = {
    "ai_provider": "Google Gemini",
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
    "prompt_version": 5,
    # Workflow Toggles
    "dry_run": False,
    "review_before_send": False,
    "duplicate_guard": True,
    # Security: only retry SMTP without TLS certificate verification when explicitly enabled
    "allow_insecure_smtp_tls": False,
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

                if saved.get("sender_email") and not config.get("c2c_sender_email"):
                    config["c2c_sender_email"] = saved["sender_email"]
                    config["c2c_sender_app_password"] = saved.get("sender_app_password", "")
                if saved.get("sender_email") and not config.get("w2_sender_email"):
                    config["w2_sender_email"] = saved["sender_email"]
                    config["w2_sender_app_password"] = saved.get("sender_app_password", "")
                if int(config.get("smtp_port") or 587) == 465:
                    config["smtp_port"] = 587
                if int(saved.get("prompt_version") or 1) < 5:
                    config["gem_instructions"] = DEFAULT_GEM_INSTRUCTION
                    config["resume_tailor_instructions"] = DEFAULT_RESUME_TAILOR_INSTRUCTION
                    config["prompt_version"] = 5
                    save_config(config)
        except Exception:
            pass
    # Copy settings from older releases to the MedhAI path without deleting the original.
    if source_path == LEGACY_CONFIG_PATH and not CONFIG_PATH.exists():
        save_config(config)
    return config


def save_config(config: dict) -> None:
    """Save configuration to disk."""
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)
    except Exception as exc:
        print(f"Warning: Could not save config: {exc}")


# ================= Hard Guardrails: Never Alter Years of Experience or Job Roles =================

_YEARS_PATTERN = re.compile(r"\b(\d{1,2})\s*(\+?)\s*(years?|yrs?)\b", re.IGNORECASE)

_PROTECTED_ROLE_HEADER_PATTERNS = [
    re.compile(
        r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)?\.?\s*20\d{2}\s*(?:-|–|—|to)\s*"
        r"(?:present|current|till\s*date|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)?\.?\s*20\d{2})\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"^\s*(?:client|company|employer|role|title|designation|position|project|education|university)\s*:",
        re.IGNORECASE,
    ),
]


def detect_resume_true_years(resume_plain_text: str) -> str | None:
    """Find the candidate's true stated years of experience from the top of their resume."""
    top_chunk = resume_plain_text[:2500]
    m = _YEARS_PATTERN.search(top_chunk)
    if m:
        return f"{m.group(1)}{m.group(2)}"
    return None


def is_protected_role_or_header_line(line_text: str) -> bool:
    """Return True if `line_text` is a job role/title header, client/date line, or section heading."""
    s = line_text.strip()
    if not s:
        return True
    if len(s) < 55 and s.isupper():
        return True
    for pat in _PROTECTED_ROLE_HEADER_PATTERNS:
        if pat.search(s) and len(s) < 160:
            return True
    return False


def enforce_years_of_experience_lock(
    original_line_text: str,
    candidate_text: str,
    true_resume_years: str | None,
) -> str:
    """
    Hard Python guardrail that prevents any AI model from inflating years of experience.
    """
    orig_match = _YEARS_PATTERN.search(original_line_text or "")
    if orig_match:
        orig_num_plus = f"{orig_match.group(1)}{orig_match.group(2)}"

        def _restore_orig(m):
            return f"{orig_num_plus} {m.group(3)}"

        return _YEARS_PATTERN.sub(_restore_orig, candidate_text)

    if true_resume_years:
        true_digits = int(re.sub(r"\D", "", true_resume_years) or "0")

        def _cap_to_true(m):
            found_digits = int(m.group(1))
            if found_digits > true_digits and true_digits > 0:
                return f"{true_resume_years} {m.group(3)}"
            return m.group(0)

        return _YEARS_PATTERN.sub(_cap_to_true, candidate_text)

    return candidate_text


# ================= Clean Plain-Text & Rich HTML Email Formatter =================


def clean_email_body_no_asterisks(raw_body: str) -> str:
    """Remove any raw Markdown `**` or `*` markers from the email body."""
    text = raw_body.replace("**", "")
    text = re.sub(r"^\s*\*\s+", "- ", text, flags=re.MULTILINE)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def convert_plain_email_to_rich_html(plain_body: str) -> str:
    """
    Convert the clean plain-text email into a natural HTML email where
    bullet lead-ins (`- Category Label: Detail...`) render with `<b>Category Label:</b>`.
    """
    cleaned = clean_email_body_no_asterisks(plain_body)
    lines = cleaned.splitlines()

    html_parts = [
        '<div style="font-family: Arial, Calibri, sans-serif; font-size: 14px; '
        'line-height: 1.5; color: #222222;">'
    ]
    in_list = False
    para_buffer = []

    def _flush_paragraph():
        nonlocal para_buffer
        if para_buffer:
            joined = "<br>\n".join(html.escape(l) for l in para_buffer)
            html_parts.append(f'<p style="margin: 0 0 12px 0;">{joined}</p>')
            para_buffer = []

    def _close_list():
        nonlocal in_list
        if in_list:
            html_parts.append("</ul>")
            in_list = False

    for line in lines:
        stripped = line.strip()
        if not stripped:
            _flush_paragraph()
            _close_list()
            continue

        if stripped.startswith("- ") or stripped.startswith("• "):
            _flush_paragraph()
            if not in_list:
                html_parts.append('<ul style="margin: 0 0 12px 20px; padding: 0;">')
                in_list = True
            bullet_content = stripped[2:].strip()
            if ":" in bullet_content:
                head, rest = bullet_content.split(":", 1)
                li_html = f"<b>{html.escape(head.strip())}:</b>{html.escape(rest)}"
            else:
                li_html = html.escape(bullet_content)
            html_parts.append(f'<li style="margin-bottom: 6px;">{li_html}</li>')
        else:
            _close_list()
            para_buffer.append(stripped)

    _flush_paragraph()
    _close_list()
    html_parts.append("</div>")
    return "\n".join(html_parts)


# ================= Multi-Path Local CSV History Discovery & Sync =================

CSV_HEADERS = [
    "timestamp",
    "emp_type",
    "sender_email",
    "recipient_email",
    "subject",
    "attachment_name",
    "edits_count",
    "message_id",
    "jd_text",
]


def _get_candidate_csv_paths(config: dict | None = None) -> list[Path]:
    """Return all candidate locations where `sent_applications.csv` may exist on the user's PC."""
    cfg = config or load_config()
    candidates = []

    custom_p = (cfg.get("custom_csv_path") or "").strip()
    if custom_p:
        candidates.append(Path(custom_p))

    candidates.extend(
        [
            PRIMARY_HISTORY_CSV_PATH,
            BACKUP_HISTORY_CSV_PATH,
            LEGACY_HISTORY_CSV_PATH,
            INITIAL_CWD / "sent_applications.csv",
            Path.cwd() / "sent_applications.csv",
            Path.home() / "sent_applications.csv",
            Path.home() / "Desktop" / "sent_applications.csv",
            Path.home() / "Downloads" / "sent_applications.csv",
        ]
    )

    for key in ("c2c_resume_path", "w2_resume_path"):
        res_p = (cfg.get(key) or "").strip()
        if res_p:
            try:
                res_dir = Path(res_p).resolve().parent
                candidates.append(res_dir / "sent_applications.csv")
            except Exception:
                pass

    unique_paths = []
    seen = set()
    for p in candidates:
        try:
            norm = os.path.normcase(os.path.abspath(str(p)))
        except Exception:
            norm = str(p)
        if norm not in seen:
            seen.add(norm)
            unique_paths.append(p)
    return unique_paths


def _read_single_csv_file(csv_path: Path) -> list[dict]:
    """Read a CSV file resiliently (handles Excel UTF-8 BOM `utf-8-sig`, CP1252 fallback)."""
    if not csv_path.exists() or not csv_path.is_file():
        return []

    raw_text = ""
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            with open(csv_path, "r", encoding=enc, newline="") as f:
                raw_text = f.read()
            break
        except Exception:
            continue

    if not raw_text.strip():
        return []

    rows = []
    try:
        # Parse the raw text directly (not pre-split lines) so multi-line quoted
        # fields such as `jd_text` keep their blank lines / paragraph breaks.
        reader = csv.reader(io.StringIO(raw_text, newline=""))
        all_raw_rows = list(reader)
        if not all_raw_rows:
            return []

        first_row = [c.strip().lower() for c in all_raw_rows[0]]
        has_header = any(
            h in first_row
            for h in ("timestamp", "date", "recipient_email", "sender_email", "subject", "emp_type")
        )

        if has_header:
            header_map = {}
            for idx, col_name in enumerate(first_row):
                if col_name in ("timestamp", "date", "date / time", "time"):
                    header_map["timestamp"] = idx
                elif col_name in ("emp_type", "mode", "type"):
                    header_map["emp_type"] = idx
                elif col_name in ("sender_email", "from", "from gmail", "sender"):
                    header_map["sender_email"] = idx
                elif col_name in ("recipient_email", "to", "recruiter email", "recipient"):
                    header_map["recipient_email"] = idx
                elif col_name in ("subject", "role", "title"):
                    header_map["subject"] = idx
                elif col_name in ("attachment_name", "resume", "resume sent", "attachment"):
                    header_map["attachment_name"] = idx
                elif col_name in ("edits_count", "edits"):
                    header_map["edits_count"] = idx
                elif col_name in ("message_id", "msgid", "id"):
                    header_map["message_id"] = idx
                elif col_name in ("jd_text", "jd", "job_description", "job description"):
                    header_map["jd_text"] = idx

            for data_row in all_raw_rows[1:]:
                if not any(cell.strip() for cell in data_row):
                    continue
                item = {}
                for key in CSV_HEADERS:
                    col_idx = header_map.get(key)
                    item[key] = (
                        data_row[col_idx].strip()
                        if col_idx is not None and col_idx < len(data_row)
                        else ""
                    )
                if item.get("recipient_email") or item.get("subject"):
                    rows.append(item)
        else:
            for data_row in all_raw_rows:
                if not any(cell.strip() for cell in data_row):
                    continue
                item = {}
                for idx, key in enumerate(CSV_HEADERS):
                    item[key] = data_row[idx].strip() if idx < len(data_row) else ""
                if item.get("recipient_email") or item.get("subject"):
                    rows.append(item)
    except Exception:
        pass

    return rows


def get_active_csv_path(config: dict | None = None) -> Path:
    """Return the active CSV path used for displaying/opening in History."""
    cfg = config or load_config()
    custom_p = (cfg.get("custom_csv_path") or "").strip()
    if custom_p:
        return Path(custom_p)
    return PRIMARY_HISTORY_CSV_PATH


def _default_sender_for_emp_type(emp_type: str, config: dict) -> str:
    """Return the best configured sender email for `emp_type` when a CSV row has a blank sender."""
    c2c_em = (config.get("c2c_sender_email") or "").strip()
    w2_em = (config.get("w2_sender_email") or "").strip()
    extras = [
        (item.get("email") or "").strip()
        for item in config.get("extra_gmail_accounts", [])
        if (item.get("email") or "").strip()
    ]
    if "C2C" in emp_type.upper() and c2c_em:
        return c2c_em
    if ("W2" in emp_type.upper() or "FULL" in emp_type.upper()) and w2_em:
        return w2_em
    return c2c_em or w2_em or (extras[0] if extras else "")


# Merged history kept in memory after the first disk scan, so sending an email no longer
# re-reads and rewrites every candidate CSV (that made each send slower as history grew).
_HISTORY_CACHE: list[dict] | None = None
_HISTORY_LOCK = threading.RLock()


def load_sent_history(config: dict | None = None, force_rescan: bool = False) -> list[dict]:
    """
    Return all application records. The first call (or `force_rescan=True`, e.g. the History
    "Refresh" button) scans all candidate CSV files on disk, merges & deduplicates records,
    backfills blank `sender_email` values, and syncs the CSV files. Later calls use memory.
    """
    global _HISTORY_CACHE
    with _HISTORY_LOCK:
        if _HISTORY_CACHE is not None and not force_rescan:
            return list(_HISTORY_CACHE)
        merged = _scan_and_sync_history_from_disk(config)
        _HISTORY_CACHE = merged
        return list(merged)


def _scan_and_sync_history_from_disk(config: dict | None = None) -> list[dict]:
    cfg = config or load_config()
    merged = []
    seen_keys = set()
    healed_any = False

    for csv_path in _get_candidate_csv_paths(cfg):
        for row in _read_single_csv_file(csv_path):
            raw_sender = (row.get("sender_email") or "").strip()
            if not raw_sender or raw_sender.lower() in ("dry run", "not set", "(not configured)"):
                inferred = _default_sender_for_emp_type(row.get("emp_type", ""), cfg)
                if inferred:
                    row["sender_email"] = inferred
                    healed_any = True

            dedup_key = (
                (row.get("timestamp") or "").strip(),
                (row.get("recipient_email") or "").strip().lower(),
                (row.get("subject") or "").strip(),
            )
            if dedup_key not in seen_keys:
                seen_keys.add(dedup_key)
                merged.append(row)

    if merged or healed_any:
        _write_all_history_to_targets(merged, cfg)

    return merged


def _write_all_history_to_targets(rows: list[dict], config: dict | None = None) -> None:
    """Write the complete merged history list to primary, backup, and optional custom CSVs."""
    targets = [PRIMARY_HISTORY_CSV_PATH, BACKUP_HISTORY_CSV_PATH]
    cfg = config or load_config()
    custom_p = (cfg.get("custom_csv_path") or "").strip()
    if custom_p:
        targets.append(Path(custom_p))

    seen = set()
    for t_path in targets:
        try:
            norm = os.path.normcase(os.path.abspath(str(t_path)))
            if norm in seen:
                continue
            seen.add(norm)
            t_path.parent.mkdir(parents=True, exist_ok=True)
            with open(t_path, "w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
                writer.writeheader()
                for r in rows:
                    writer.writerow({k: r.get(k, "") for k in CSV_HEADERS})
        except Exception:
            pass


def _history_target_paths(config: dict | None = None) -> list[Path]:
    cfg = config or load_config()
    targets = [PRIMARY_HISTORY_CSV_PATH, BACKUP_HISTORY_CSV_PATH]
    custom_p = (cfg.get("custom_csv_path") or "").strip()
    if custom_p:
        targets.append(Path(custom_p))
    unique, seen = [], set()
    for t_path in targets:
        norm = os.path.normcase(os.path.abspath(str(t_path)))
        if norm not in seen:
            seen.add(norm)
            unique.append(t_path)
    return unique


def append_sent_history(record: dict, config: dict | None = None) -> None:
    """Append one record to memory and append a single row to each synced CSV file."""
    row = {k: str(record.get(k, "")) for k in CSV_HEADERS}
    with _HISTORY_LOCK:
        load_sent_history(config)  # one-time disk scan if the cache is empty
        _HISTORY_CACHE.append(row)
        for t_path in _history_target_paths(config):
            try:
                t_path.parent.mkdir(parents=True, exist_ok=True)
                is_new = not t_path.exists() or t_path.stat().st_size == 0
                # A new file gets the Excel-friendly BOM + header; existing files are appended to.
                with open(t_path, "a", encoding="utf-8-sig" if is_new else "utf-8", newline="") as f:
                    writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
                    if is_new:
                        writer.writeheader()
                    writer.writerow(row)
            except Exception:
                pass


def find_previous_submission(recipient_email: str, config: dict | None = None) -> dict | None:
    """Return the most recent submission to `recipient_email` if one exists (ignoring Dry Runs)."""
    target = recipient_email.strip().lower()
    if not target:
        return None
    for row in reversed(load_sent_history(config)):
        emp_mode = (row.get("emp_type") or "").upper()
        if "DRY RUN" in emp_mode:
            continue
        if (row.get("recipient_email") or "").strip().lower() == target:
            return row
    return None


# ================= O(N) Fast Resume Parsing & 80%+ JD Skill-Match Engine =================


def extract_emails_regex(text: str, sender_email: str = "") -> list[str]:
    """Extract all valid email addresses from raw JD text using regex."""
    pattern = r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}"
    found = re.findall(pattern, text)
    seen = set()
    unique = []
    for email_addr in found:
        cleaned = email_addr.strip(".,;:()[]<>\"'")
        if cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            unique.append(cleaned)

    if len(unique) > 1 and sender_email:
        sender_lower = sender_email.strip().lower()
        others = [e for e in unique if e.lower() != sender_lower]
        self_matches = [e for e in unique if e.lower() == sender_lower]
        return others + self_matches

    return unique


def split_batch_jds(raw_text: str) -> list[str]:
    """Split a text box into multiple JDs if separated by `===`."""
    text = raw_text.strip()
    if not text:
        return []
    parts = re.split(r"^\s*={3,}\s*$", text, flags=re.MULTILINE)
    return [p.strip() for p in parts if p.strip()]


def iter_all_docx_paragraphs_fast(document):
    """O(N) native lxml traversal of all `<w:p>` elements in the document body and tables."""
    for p_elem in document.element.body.iter(qn("w:p")):
        yield Paragraph(p_elem, document)


def get_cached_resume_data(file_path: str) -> tuple[str, str]:
    """Return `(plain_text, numbered_lines)` for a resume file, cached by `(path, mtime)`."""
    if not file_path or not os.path.isfile(file_path):
        raise FileNotFoundError(f"Resume file not found: {file_path}")

    mtime = os.path.getmtime(file_path)
    cache_key = (os.path.abspath(file_path), mtime)
    if cache_key in _RESUME_CACHE:
        return _RESUME_CACHE[cache_key]

    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        if PdfReader is None:
            raise ImportError("Please install pypdf: pip install pypdf")
        reader = PdfReader(file_path)
        pages = [page.extract_text() or "" for page in reader.pages]
        plain = "\n".join(pages).strip()
        lines = [line.strip() for line in plain.splitlines() if line.strip()]
    elif ext == ".docx":
        if docx is None:
            raise ImportError("Please install python-docx: pip install python-docx")
        document = docx.Document(file_path)
        lines = [
            p.text.strip()
            for p in iter_all_docx_paragraphs_fast(document)
            if p.text.strip()
        ]
        plain = "\n".join(lines)
    else:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            plain = f.read().strip()
        lines = [line.strip() for line in plain.splitlines() if line.strip()]

    numbered = "\n".join(f"[Line {i+1}] {line}" for i, line in enumerate(lines))
    _RESUME_CACHE[cache_key] = (plain, numbered)
    return plain, numbered


def _normalize_ws(s: str) -> str:
    """Normalize non-breaking spaces, tabs, and smart quotes for resilient matching."""
    return (
        s.replace("\xa0", " ")
        .replace("’", "'")
        .replace("“", '"')
        .replace("”", '"')
        .replace("–", "-")
        .replace("—", "-")
        .strip()
    )


def replace_text_in_paragraph_strictly_preserving_runs(
    paragraph, target: str, replacement: str
) -> bool:
    """
    Surgically replace `target` with `replacement` inside a `python-docx` Paragraph
    WITHOUT touching paragraph styles, bullets, indentation, fonts, sizes, colors,
    or bold lead-in runs.
    """
    target = target.strip()
    replacement = replacement.strip()
    if not target or target == replacement:
        return False

    for run in paragraph.runs:
        if target in run.text:
            run.text = run.text.replace(target, replacement, 1)
            return True

    runs = paragraph.runs
    if not runs:
        return False

    full_text = "".join(r.text for r in runs)
    start_char = full_text.find(target)

    if start_char == -1:
        norm_full = _normalize_ws(full_text)
        norm_target = _normalize_ws(target)
        if norm_target and norm_target in norm_full and len(norm_full) == len(full_text):
            start_char = norm_full.find(norm_target)
            end_char = start_char + len(norm_target)
        else:
            return False
    else:
        end_char = start_char + len(target)

    run_spans = []
    curr = 0
    for idx, r in enumerate(runs):
        r_len = len(r.text)
        run_spans.append((idx, curr, curr + r_len))
        curr += r_len

    overlapping = [
        (idx, r_start, r_end)
        for idx, r_start, r_end in run_spans
        if r_end > start_char and r_start < end_char
    ]
    if not overlapping:
        return False

    first_idx, first_start, _ = overlapping[0]
    last_idx, last_start, _ = overlapping[-1]

    prefix = runs[first_idx].text[: start_char - first_start]
    suffix = runs[last_idx].text[end_char - last_start :]

    if first_idx == last_idx:
        runs[first_idx].text = prefix + replacement + suffix
    else:
        if runs[first_idx].bold and not runs[last_idx].bold:
            runs[first_idx].text = prefix
            for mid_idx in range(first_idx + 1, last_idx):
                runs[mid_idx].text = ""
            runs[last_idx].text = replacement + suffix
        else:
            runs[first_idx].text = prefix + replacement + suffix
            for clear_idx in range(first_idx + 1, last_idx + 1):
                runs[clear_idx].text = ""

    return True


def replace_line_by_index_preserving_format(paragraph, replacement: str) -> bool:
    """
    Fallback when `line_number` is known and AI provided an updated version of the line:
    preserves bold lead-in labels (`Cloud & DevOps: `) and bullet symbols (`• `).
    """
    runs = paragraph.runs
    if not runs:
        return False

    clean_repl = replacement.strip()
    if not clean_repl:
        return False

    bold_prefix_runs = []
    body_runs = []
    in_prefix = True
    for r in runs:
        if in_prefix and r.bold:
            bold_prefix_runs.append(r)
        else:
            in_prefix = False
            body_runs.append(r)

    if bold_prefix_runs and body_runs:
        prefix_str = "".join(r.text for r in bold_prefix_runs)
        if ":" in prefix_str and ":" in clean_repl:
            prefix_label = prefix_str.split(":", 1)[0].strip().lower()
            repl_label = clean_repl.split(":", 1)[0].strip().lower()
            if prefix_label == repl_label:
                clean_repl = clean_repl.split(":", 1)[1].strip()
                if not prefix_str.endswith(" "):
                    clean_repl = " " + clean_repl
        elif not prefix_str.endswith(" ") and not clean_repl.startswith(" "):
            clean_repl = " " + clean_repl

        body_runs[0].text = clean_repl
        for r in body_runs[1:]:
            r.text = ""
        return True

    orig_str = paragraph.text
    for sym in ("•\t", "• ", "● ", "▪ ", "❖ ", "➢ ", "- "):
        if orig_str.startswith(sym):
            clean_repl = sym + clean_repl.lstrip("•●▪❖➢-* \t")
            break
    else:
        clean_repl = clean_repl.lstrip("•●▪❖➢-* \t")

    runs[0].text = clean_repl
    for r in runs[1:]:
        r.text = ""
    return True


def insert_cloned_bullet_after(anchor_paragraph, new_bullet_text: str) -> bool:
    """
    Deep-clone `anchor_paragraph`'s exact OpenXML `<w:p>` element (preserving bullet
    list `<w:numPr>`, indentation `<w:ind>`, spacing `<w:spacing>`, paragraph style,
    and run font/size/color `<w:rPr>`) and insert the new bullet point immediately
    after `anchor_paragraph`.
    """
    new_text = new_bullet_text.strip()
    if not new_text:
        return False

    anchor_str = anchor_paragraph.text
    for sym in ("•\t", "• ", "● ", "▪ ", "❖ ", "➢ ", "- "):
        if anchor_str.startswith(sym):
            new_text = sym + new_text.lstrip("•●▪❖➢-* \t")
            break
    else:
        new_text = new_text.lstrip("•●▪❖➢-* \t")

    new_p_elem = copy.deepcopy(anchor_paragraph._p)
    anchor_paragraph._p.addnext(new_p_elem)
    new_para = Paragraph(new_p_elem, anchor_paragraph._parent)

    if new_para.runs:
        target_run = new_para.runs[-1]
        for r in new_para.runs:
            if not r.bold:
                target_run = r
                break
        target_run.text = new_text
        for r in list(new_para.runs):
            if r._r is not target_run._r:
                new_p_elem.remove(r._r)
    else:
        new_para.add_run(new_text)

    return True


def emp_slug(emp_type: str) -> str:
    return "C2C" if "C2C" in emp_type.upper() else "W2_FT"


def apply_surgical_edits_to_resume_copy(
    source_resume_path: str,
    employment_type: str,
    edits: list[dict],
) -> tuple[str, list[dict]]:
    """
    Copy `source_resume_path` to a clean temporary directory (keeping the exact
    original filename) and apply both `"replace"` and `"add_bullet_after"` edits,
    enforcing hard Python guardrails so years of experience, job roles/titles,
    client headers, and dates are NEVER altered!
    """
    ext = os.path.splitext(source_resume_path)[1].lower()
    if ext == ".pdf":
        raise ValueError(
            "Strict format-preserving resume updates require a Word (.docx) default resume. "
            "Please select a .docx resume or uncheck 'Update Resume'."
        )

    plain_resume, _ = get_cached_resume_data(source_resume_path)
    true_resume_years = detect_resume_true_years(plain_resume)

    temp_dir = tempfile.mkdtemp(prefix="tailored_resume_")
    tailored_path = os.path.join(temp_dir, os.path.basename(source_resume_path))
    shutil.copy2(source_resume_path, tailored_path)

    applied_edits = []

    if ext == ".docx":
        tailored_doc = docx.Document(tailored_path)
        snapshot_paras = [
            p for p in iter_all_docx_paragraphs_fast(tailored_doc) if p.text.strip()
        ]
        anchor_last_node = {}

        for item in edits:
            action = (item.get("action") or "replace").strip().lower()
            orig = (item.get("original_text") or "").strip()
            repl = (item.get("replacement_text") or "").strip()
            reason = (item.get("reason") or "").strip()
            line_num = item.get("line_number")
            try:
                line_idx = int(line_num) - 1 if line_num is not None else -1
            except (ValueError, TypeError):
                line_idx = -1

            if not repl:
                continue

            target_p = None
            if 0 <= line_idx < len(snapshot_paras):
                cand_p = snapshot_paras[line_idx]
                if not orig or orig in cand_p.text or _normalize_ws(orig) in _normalize_ws(cand_p.text):
                    target_p = cand_p

            if target_p is None and orig:
                for p in snapshot_paras:
                    if orig in p.text or _normalize_ws(orig) in _normalize_ws(p.text):
                        target_p = p
                        break

            if target_p is None and 0 <= line_idx < len(snapshot_paras):
                target_p = snapshot_paras[line_idx]

            if target_p is None:
                continue

            repl = enforce_years_of_experience_lock(
                original_line_text=target_p.text,
                candidate_text=repl,
                true_resume_years=true_resume_years,
            )

            if "add" in action or "insert" in action:
                insert_anchor = anchor_last_node.get(target_p._p, target_p)
                if insert_cloned_bullet_after(insert_anchor, repl):
                    nxt = insert_anchor._p.getnext()
                    if nxt is not None:
                        anchor_last_node[target_p._p] = Paragraph(nxt, insert_anchor._parent)
                    applied_edits.append(
                        {
                            "action": "ADDED POINT",
                            "original_text": f"After: {target_p.text[:65]}...",
                            "replacement_text": repl,
                            "reason": reason or "Added JD technical point",
                        }
                    )
            else:
                if is_protected_role_or_header_line(target_p.text):
                    continue

                replaced_ok = False
                if orig and replace_text_in_paragraph_strictly_preserving_runs(target_p, orig, repl):
                    replaced_ok = True
                elif replace_line_by_index_preserving_format(target_p, repl):
                    replaced_ok = True

                if replaced_ok:
                    applied_edits.append(
                        {
                            "action": "UPDATED SKILL/POINT",
                            "original_text": orig or target_p.text[:65],
                            "replacement_text": repl,
                            "reason": reason or "Aligned technical skill with JD",
                        }
                    )

        tailored_doc.save(tailored_path)
    else:
        with open(tailored_path, "r", encoding="utf-8", errors="ignore") as f:
            text_data = f.read()
        for item in edits:
            action = (item.get("action") or "replace").strip().lower()
            orig = (item.get("original_text") or "").strip()
            repl = (item.get("replacement_text") or "").strip()
            reason = (item.get("reason") or "").strip()
            if not orig or not repl:
                continue
            repl = enforce_years_of_experience_lock(orig, repl, true_resume_years)
            if ("add" in action or "insert" in action) and orig in text_data:
                text_data = text_data.replace(orig, f"{orig}\n• {repl.lstrip('•-* ')}", 1)
                applied_edits.append(
                    {
                        "action": "ADDED POINT",
                        "original_text": f"After: {orig[:65]}...",
                        "replacement_text": repl,
                        "reason": reason,
                    }
                )
            elif orig in text_data and orig != repl and not is_protected_role_or_header_line(orig):
                text_data = text_data.replace(orig, repl, 1)
                applied_edits.append(
                    {
                        "action": "UPDATED SKILL/POINT",
                        "original_text": orig,
                        "replacement_text": repl,
                        "reason": reason,
                    }
                )
        with open(tailored_path, "w", encoding="utf-8") as f:
            f.write(text_data)

    archive_dir = SCRIPT_DIR / "tailored_resumes"
    archive_dir.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    archive_copy = (
        archive_dir / f"{emp_slug(employment_type)}_{ts}_{os.path.basename(source_resume_path)}"
    )
    n = 2
    while archive_copy.exists():  # JDs prepared in parallel can finish within the same second
        archive_copy = (
            archive_dir / f"{emp_slug(employment_type)}_{ts}_{n}_{os.path.basename(source_resume_path)}"
        )
        n += 1
    shutil.copy2(tailored_path, archive_copy)

    return tailored_path, applied_edits


def convert_docx_to_pdf_fast(docx_path: str) -> str:
    """Convert `.docx` to `.pdf` using docx2pdf, Windows Word COM, or LibreOffice."""
    if docx_path.lower().endswith(".pdf"):
        return docx_path

    pdf_path = os.path.splitext(docx_path)[0] + ".pdf"

    if docx2pdf is not None:
        try:
            docx2pdf.convert(docx_path, pdf_path)
            if os.path.isfile(pdf_path):
                return pdf_path
        except Exception:
            pass

    if os.name == "nt":
        abs_docx = os.path.abspath(docx_path).replace("'", "''")
        abs_pdf = os.path.abspath(pdf_path).replace("'", "''")
        ps_cmd = (
            "$word = New-Object -ComObject Word.Application; "
            "$word.Visible = $false; "
            f"$doc = $word.Documents.Open('{abs_docx}', $false, $true); "
            f"$doc.SaveAs([ref]'{abs_pdf}', [ref]17); "
            "$doc.Close($false); "
            "$word.Quit()"
        )
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
                check=True,
                timeout=25,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if os.path.isfile(pdf_path):
                return pdf_path
        except Exception:
            pass

    try:
        subprocess.run(
            [
                "libreoffice",
                "--headless",
                "--convert-to",
                "pdf",
                "--outdir",
                os.path.dirname(os.path.abspath(docx_path)),
                os.path.abspath(docx_path),
            ],
            check=True,
            timeout=25,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if os.path.isfile(pdf_path):
            return pdf_path
    except Exception as exc:
        raise RuntimeError(
            f"Could not convert .docx to .pdf automatically ({exc}). "
            "Install `pip install docx2pdf` (with Microsoft Word) or uncheck 'Attach as .PDF'."
        ) from exc

    raise RuntimeError("PDF conversion did not produce an output file.")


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

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Strip markdown fences
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.MULTILINE).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # Extract outermost {...}
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return json.loads(text[start : end + 1])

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
        "edits": data.get("edits", []) if isinstance(data.get("edits"), list) else [],
        "provider_used": used_provider,
        "model_used": used_model,
    }


# ================= Fast Cached SMTP Sender (Proven Port 465 SSL & Port 587 STARTTLS) =================

SMTP_TIMEOUT_SECONDS = 30


def _response_text(response) -> str:
    if isinstance(response, bytes):
        return response.decode("utf-8", errors="replace").strip()
    return str(response or "").strip()


def _clean_16char_app_password(raw_pw: str, is_gmail: bool = True) -> str:
    """
    Use the exact whitespace removal (`"".join(pw.split())`) proven in GMAIL-TEST-PASSWORD-WINDOW-V2.
    Also strips surrounding quotes if pasted, and if a 32-char concatenation exists from an older
    config save, extracts the last 16 characters.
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
    # If there is a 4x4 spaced Google App Password inside a longer string, take the last 4x4 match
    spaced_blocks = re.findall(
        r"([a-zA-Z]{4})\s+([a-zA-Z]{4})\s+([a-zA-Z]{4})\s+([a-zA-Z]{4})", s
    )
    if spaced_blocks and len("".join(s.split())) > 16:
        return "".join(spaced_blocks[-1])

    password = "".join(s.split())
    if is_gmail and len(password) == 32:
        return password[-16:]
    return password


def _connect_and_authenticate_single_port(
    smtp_host: str,
    port: int,
    sender_email: str,
    password: str,
    use_verified_ssl: bool = True,
    log_fn=None,
):
    """
    Exact connection & authentication sequence proven in GMAIL-TEST-PASSWORD-WINDOW-V2:
    - Port 465: `smtplib.SMTP_SSL(smtp_host, 465, timeout=30, context=context)` -> `smtp.ehlo()` -> `smtp.login()`
      (NEVER calls `starttls()` on Port 465).
    - Port 587: `smtplib.SMTP(smtp_host, 587, timeout=30)` -> `smtp.ehlo()` -> `smtp.starttls(context=context)`
      -> `smtp.ehlo()` -> `smtp.login()`.
    """
    smtp = None
    stage = "opening connection"
    connection_type = "SSL" if port == 465 else "STARTTLS"
    try:
        context = (
            ssl.create_default_context()
            if use_verified_ssl
            else ssl._create_unverified_context()
        )
        if port == 465:
            stage = "opening TLS connection (Port 465 SSL)"
            smtp = smtplib.SMTP_SSL(
                smtp_host,
                port,
                timeout=SMTP_TIMEOUT_SECONDS,
                context=context,
            )
        else:
            stage = "opening SMTP connection (Port 587 STARTTLS)"
            smtp = smtplib.SMTP(
                smtp_host,
                port,
                timeout=SMTP_TIMEOUT_SECONDS,
            )
            stage = "EHLO before STARTTLS"
            code, message = smtp.ehlo()
            if code != 250:
                raise smtplib.SMTPHeloError(code, message)

            stage = "STARTTLS"
            smtp.starttls(context=context)

        stage = "EHLO over TLS"
        code, message = smtp.ehlo()
        if code != 250:
            raise smtplib.SMTPHeloError(code, message)

        stage = "authentication"
        smtp.login(sender_email, password)
        if log_fn:
            log_fn(
                f"  • Connected & authenticated to {smtp_host}:{port} ({connection_type})"
            )
        return smtp

    except Exception:
        if smtp is not None:
            try:
                smtp.quit()
            except Exception:
                try:
                    smtp.close()
                except Exception:
                    pass
        raise


def _open_authenticated_smtp_connection(
    smtp_server: str,
    preferred_port: int,
    sender_email: str,
    sender_password: str,
    log_fn=None,
    fallback_passwords: list[str] | None = None,
    on_password_healed=None,
    allow_insecure_tls: bool = False,
):
    """
    Connect and authenticate to SMTP using the exact proven Port 465 (SSL) and Port 587 (STARTTLS)
    handshake from GMAIL-TEST-PASSWORD-WINDOW-V2.

    Certificate verification is always attempted first. Retrying WITHOUT verification (needed only
    behind antivirus / corporate TLS inspection) happens only when `allow_insecure_tls` is True,
    because sending a password over an unverified connection exposes it to interception.
    """
    clean_email = "".join(str(sender_email or "").split()).strip("\"'")
    if not clean_email:
        raise ValueError(
            "Sender email address is empty. Please enter your sender email under AI & Settings → Sender accounts."
        )

    is_gmail = clean_email.lower().endswith(("@gmail.com", "@googlemail.com"))
    smtp_host = (
        "smtp.gmail.com"
        if is_gmail
        else ((smtp_server or "smtp.gmail.com").strip() or "smtp.gmail.com")
    )

    clean_password = _clean_16char_app_password(sender_password, is_gmail=is_gmail)
    if not clean_password:
        raise ValueError(
            f"App Password for {clean_email} is empty (0 characters after removing whitespace). "
            f"Use 'Set & test' for {clean_email} under AI & Settings → Sender accounts to paste your App Password."
        )

    if is_gmail and len(clean_password) != 16:
        raise ValueError(
            f"App Password for {clean_email} has {len(clean_password)} characters after removing whitespace "
            f"(expected exactly 16 characters). Use 'Clear' then 'Set & test' under AI & Settings → Sender accounts and paste only "
            f"the 16-character Google App Password."
        )

    # Try Port 465 (SSL) and Port 587 (STARTTLS), prioritizing cached or preferred port
    ports_to_try = [465, 587] if int(preferred_port or 587) == 465 else [587, 465]
    cached = _WORKING_SMTP_STRATEGY.get(clean_email.lower())
    if cached and cached[0] in (465, 587):
        ports_to_try = [cached[0]] + [p for p in (465, 587) if p != cached[0]]

    errors = []
    for port in ports_to_try:
        try:
            srv = _connect_and_authenticate_single_port(
                smtp_host=smtp_host,
                port=port,
                sender_email=clean_email,
                password=clean_password,
                use_verified_ssl=True,
                log_fn=log_fn,
            )
            _WORKING_SMTP_STRATEGY[clean_email.lower()] = (
                port,
                "SSL" if port == 465 else "STARTTLS",
                True,
            )
            raw_compact = "".join(str(sender_password or "").split())
            if clean_password != raw_compact and on_password_healed:
                try:
                    on_password_healed(clean_email, clean_password)
                except Exception:
                    pass
            return srv

        except smtplib.SMTPAuthenticationError as auth_err:
            server_resp = _response_text(auth_err.smtp_error)
            _WORKING_SMTP_STRATEGY.pop(clean_email.lower(), None)
            raise ValueError(
                f"{smtp_host} rejected login for {clean_email} on port {port} "
                f"(SMTP {auth_err.smtp_code}, password length: {len(clean_password)} chars).\n"
                f"Server response: {server_resp}\n\n"
                f"Open AI & Settings → Sender accounts and use 'Set & Test' for {clean_email} "
                "to paste and verify your App Password."
            ) from auth_err

        except ssl.SSLError as ssl_err:
            if not allow_insecure_tls:
                errors.append(
                    f"Port {port}: TLS certificate verification failed ({ssl_err}). If antivirus or a "
                    "corporate proxy inspects TLS traffic, enable 'Allow unverified TLS' in Settings."
                )
                continue
            if log_fn:
                log_fn(f"  ⚠️ Port {port}: retrying WITHOUT certificate verification (enabled in Settings).")
            try:
                srv = _connect_and_authenticate_single_port(
                    smtp_host=smtp_host,
                    port=port,
                    sender_email=clean_email,
                    password=clean_password,
                    use_verified_ssl=False,
                    log_fn=log_fn,
                )
                _WORKING_SMTP_STRATEGY[clean_email.lower()] = (
                    port,
                    "SSL" if port == 465 else "STARTTLS",
                    False,
                )
                return srv
            except smtplib.SMTPAuthenticationError as auth_err:
                server_resp = _response_text(auth_err.smtp_error)
                raise ValueError(
                    f"{smtp_host} rejected login for {clean_email} on port {port} "
                    f"(SMTP {auth_err.smtp_code}, password length: {len(clean_password)} chars).\n"
                    f"Server response: {server_resp}"
                ) from auth_err
            except Exception as exc2:
                errors.append(f"Port {port}: {ssl_err} / {exc2}")

        except Exception as exc:
            errors.append(f"Port {port}: {type(exc).__name__}: {exc}")

    raise ConnectionError(
        f"Could not connect to {smtp_host} on Port 587 or Port 465.\nDetails:\n  - "
        + "\n  - ".join(errors)
    )


class SmtpConnectionPool:
    """
    Keeps one authenticated SMTP connection per sender open for a whole batch, so each email
    skips the TCP + TLS handshake + login (~1-3s). Stale connections are detected and reopened.
    """

    MAX_AGE_SECONDS = 240  # Gmail drops idle sessions after a few minutes; reconnect before that
    IDLE_CHECK_SECONDS = 20  # after this much idle time, NOOP-check the connection first

    def __init__(self):
        self._conns: dict[tuple[str, str], tuple[object, float, float]] = {}
        self._lock = threading.Lock()

    def get(self, key: tuple[str, str], opener):
        now = time.perf_counter()
        with self._lock:
            entry = self._conns.get(key)
        if entry:
            srv, opened_at, last_used = entry
            alive = now - opened_at < self.MAX_AGE_SECONDS
            if alive and now - last_used > self.IDLE_CHECK_SECONDS:
                try:
                    alive = srv.noop()[0] == 250
                except Exception:
                    alive = False
            if alive:
                return srv
            self.discard(key)
        srv = opener()
        with self._lock:
            self._conns[key] = (srv, now, now)
        return srv

    def mark_used(self, key: tuple[str, str]) -> None:
        with self._lock:
            entry = self._conns.get(key)
            if entry:
                self._conns[key] = (entry[0], entry[1], time.perf_counter())

    def discard(self, key: tuple[str, str]) -> None:
        with self._lock:
            entry = self._conns.pop(key, None)
        if entry:
            _close_smtp_quietly(entry[0])

    def close_all(self) -> None:
        with self._lock:
            entries = list(self._conns.values())
            self._conns.clear()
        for srv, _, _ in entries:
            _close_smtp_quietly(srv)


def _close_smtp_quietly(server) -> None:
    try:
        server.quit()
    except Exception:
        try:
            server.close()
        except Exception:
            pass


def send_email_with_attachment(
    smtp_server: str,
    smtp_port: int,
    sender_email: str,
    sender_password: str,
    recipient_email: str,
    subject: str,
    body: str,
    attachment_path: str = "",
    in_reply_to: str = "",
    log_fn=None,
    fallback_passwords: list[str] | None = None,
    on_password_healed=None,
    allow_insecure_tls: bool = False,
    smtp_pool: "SmtpConnectionPool | None" = None,
) -> str:
    """
    Send a multipart email (clean Plain-Text + Rich HTML) via direct SMTP and return `Message-ID`.
    With `smtp_pool`, the sender's authenticated connection is reused across emails.
    """
    clean_sender = "".join(str(sender_email or "").split()).strip("\"'")
    clean_recipient = "".join(str(recipient_email or "").split()).strip("\"'")
    clean_body = clean_email_body_no_asterisks(body)
    html_body = convert_plain_email_to_rich_html(clean_body)

    msg = EmailMessage()
    msg["From"] = clean_sender
    msg["To"] = clean_recipient
    msg["Subject"] = clean_email_body_no_asterisks(subject)
    domain_part = (
        clean_sender.split("@")[-1].strip() if "@" in clean_sender else "gmail.com"
    )
    msg_id = make_msgid(domain=domain_part)
    msg["Message-ID"] = msg_id
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to

    msg.set_content(clean_body)
    msg.add_alternative(html_body, subtype="html")

    if attachment_path and os.path.isfile(attachment_path):
        mime_type, _ = mimetypes.guess_type(attachment_path)
        if mime_type:
            maintype, subtype = mime_type.split("/", 1)
        else:
            maintype, subtype = "application", "octet-stream"

        with open(attachment_path, "rb") as f:
            file_data = f.read()
        msg.add_attachment(
            file_data,
            maintype=maintype,
            subtype=subtype,
            filename=os.path.basename(attachment_path),
        )

    def _open():
        return _open_authenticated_smtp_connection(
            smtp_server=smtp_server.strip() or "smtp.gmail.com",
            preferred_port=int(smtp_port or 587),
            sender_email=clean_sender,
            sender_password=sender_password,
            log_fn=log_fn,
            fallback_passwords=fallback_passwords,
            on_password_healed=on_password_healed,
            allow_insecure_tls=allow_insecure_tls,
        )

    if smtp_pool is None:
        server = _open()
        try:
            server.send_message(msg)
        finally:
            _close_smtp_quietly(server)
        return msg_id

    pool_key = ((smtp_server or "").strip().lower(), clean_sender.lower())
    server = smtp_pool.get(pool_key, _open)
    try:
        server.send_message(msg)
    except (smtplib.SMTPResponseException, smtplib.SMTPRecipientsRefused):
        # The server answered and refused the message: report it, never resend.
        smtp_pool.mark_used(pool_key)
        raise
    except (smtplib.SMTPServerDisconnected, ConnectionError, OSError) as exc:
        # The reused connection died before the message was accepted: reconnect once and resend.
        smtp_pool.discard(pool_key)
        if log_fn:
            log_fn(f"  • SMTP connection was closed by the server ({type(exc).__name__}) — reconnecting...")
        server = smtp_pool.get(pool_key, _open)
        server.send_message(msg)
    smtp_pool.mark_used(pool_key)
    return msg_id


# ================= Small Parsing Helpers =================


def _is_gmail_address(addr: str) -> bool:
    return "".join(str(addr or "").split()).lower().endswith(("@gmail.com", "@googlemail.com"))


def _safe_int(raw, default: int) -> int:
    try:
        return int(float(str(raw).strip()))
    except (TypeError, ValueError):
        return default


def _safe_float(raw, default: float) -> float:
    try:
        return float(str(raw).strip())
    except (TypeError, ValueError):
        return default


# ================= Modern Desktop Theme =================

PALETTE = {
    "bg": "#0b1020",
    "sidebar": "#080c18",
    "sidebar_hover": "#10162a",
    "sidebar_active": "#161d35",
    "surface": "#111729",
    "surface_alt": "#0e1426",
    "elevated": "#1b2338",
    "input": "#0c1222",
    "border": "#1e263b",
    "border_strong": "#2a3450",
    "text": "#e6e9f2",
    "text_muted": "#97a0b8",
    "text_faint": "#5f6982",
    "accent": "#6366f1",
    "accent_hover": "#7c7ff5",
    "accent_pressed": "#4f46e5",
    "accent_disabled": "#2b2d63",
    "accent_soft": "#1f2152",
    "accent_text": "#a5b4fc",
    "selection": "#3730a3",
    "success": "#34d399",
    "warning": "#fbbf24",
    "danger": "#f87171",
    "danger_bg": "#2a1419",
    "danger_hover": "#4a1c24",
    "danger_border": "#5b2129",
    "console": "#070b16",
}

FONTS: dict = {}
UI_SCALE = 1.0


def S(px: float) -> int:
    """Scale a pixel measurement for the current display DPI."""
    return max(1, int(round(px * UI_SCALE)))


def _enable_windows_dpi_awareness() -> None:
    """Render crisp (non-blurry) text on high-DPI Windows displays. Must run before tk.Tk()."""
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            import ctypes

            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _apply_dark_titlebar(win) -> None:
    """Use a dark native title bar on Windows 10/11 so the window chrome matches the theme."""
    if os.name != "nt":
        return
    try:
        import ctypes

        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        on = ctypes.c_int(1)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (new / old builds)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(on), ctypes.sizeof(on)
            ) == 0:
                break
        hex_bg = PALETTE["sidebar"].lstrip("#")
        colorref = ctypes.c_int(int(hex_bg[4:6] + hex_bg[2:4] + hex_bg[0:2], 16))
        ctypes.windll.dwmapi.DwmSetWindowAttribute(  # DWMWA_CAPTION_COLOR (Windows 11)
            hwnd, 35, ctypes.byref(colorref), ctypes.sizeof(colorref)
        )
    except Exception:
        pass


def _make_app_icon(root) -> "tk.PhotoImage | None":
    """Draw a small rounded indigo app icon (no image files needed)."""
    try:
        size = 32
        radius = 8
        img = tk.PhotoImage(width=size, height=size)
        accent = PALETTE["accent"]
        for y in range(size):
            for x in range(size):
                dx = max(radius - x, 0, x - (size - 1 - radius))
                dy = max(radius - y, 0, y - (size - 1 - radius))
                if dx * dx + dy * dy > radius * radius:
                    continue  # leave corner pixels transparent
                # Simple white "M": two stems plus two diagonals meeting in the middle
                stems = 9 <= y <= 22 and (9 <= x <= 11 or 20 <= x <= 22)
                diag = 9 <= y <= 16 and (
                    abs(x - (11 + (y - 9) * 0.64)) <= 1.1 or abs(x - (20 - (y - 9) * 0.64)) <= 1.1
                )
                img.put("#ffffff" if (stems or diag) else accent, (x, y))
        return img
    except Exception:
        return None


def apply_modern_theme(root) -> None:
    """Configure a flat, dark, modern ttk theme for the whole application."""
    global UI_SCALE
    import tkinter.font as tkfont

    P = PALETTE
    try:
        UI_SCALE = min(2.5, max(1.0, root.winfo_fpixels("1i") / 96.0))
    except Exception:
        UI_SCALE = 1.0

    families = set(tkfont.families(root))
    ui = next(
        (
            f
            for f in (
                "Segoe UI Variable Text",
                "Segoe UI",
                "Inter",
                "SF Pro Text",
                "Helvetica Neue",
                "Ubuntu",
                "Cantarell",
                "DejaVu Sans",
                "Arial",
            )
            if f in families
        ),
        "TkDefaultFont",
    )
    ui_display = next(
        (f for f in ("Segoe UI Variable Display", "Segoe UI Semibold", ui) if f in families),
        ui,
    )
    mono = next(
        (
            f
            for f in (
                "Cascadia Mono",
                "Cascadia Code",
                "JetBrains Mono",
                "Consolas",
                "SF Mono",
                "Menlo",
                "DejaVu Sans Mono",
                "Courier New",
            )
            if f in families
        ),
        "TkFixedFont",
    )

    FONTS.clear()
    FONTS.update(
        {
            "ui_family": ui,
            "mono_family": mono,
            "ui": (ui, 9),
            "ui_bold": (ui, 9, "bold"),
            "small": (ui, 8),
            "small_bold": (ui, 8, "bold"),
            "caption": (ui, 7, "bold"),
            "h1": (ui_display, 16, "bold"),
            "h2": (ui, 11, "bold"),
            "section": (ui, 9, "bold"),
            "brand": (ui_display, 14, "bold"),
            "logo": (ui_display, 14, "bold"),
            "nav_icon": (ui, 11),
            "mono": (mono, 9),
            "mono_small": (mono, 8),
            "timer": (mono, 18, "bold"),
            "button": (ui, 9),
            "button_bold": (ui, 9, "bold"),
        }
    )

    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont"):
        try:
            tkfont.nametofont(name).configure(family=ui, size=9)
        except tk.TclError:
            pass

    root.configure(bg=P["bg"])
    # Combobox drop-down list colours
    root.option_add("*TCombobox*Listbox.background", P["elevated"])
    root.option_add("*TCombobox*Listbox.foreground", P["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", P["accent"])
    root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
    root.option_add("*TCombobox*Listbox.font", FONTS["ui"])
    root.option_add("*TCombobox*Listbox.borderWidth", 0)
    root.option_add("*TCombobox*Listbox.relief", "flat")

    style = ttk.Style(root)
    style.theme_use("clam")

    style.configure(
        ".",
        background=P["surface"],
        foreground=P["text"],
        fieldbackground=P["input"],
        bordercolor=P["border"],
        lightcolor=P["surface"],
        darkcolor=P["surface"],
        troughcolor=P["input"],
        focuscolor=P["surface"],
        selectbackground=P["selection"],
        selectforeground="#ffffff",
        insertcolor=P["text"],
        font=FONTS["ui"],
        relief="flat",
    )
    style.map(".", foreground=[("disabled", P["text_faint"])])

    # ---- Frames & labels ----
    style.configure("TFrame", background=P["surface"])
    style.configure("App.TFrame", background=P["bg"])
    style.configure("TLabel", background=P["surface"], foreground=P["text"])
    style.configure("App.TLabel", background=P["bg"], foreground=P["text"])
    style.configure("AppMuted.TLabel", background=P["bg"], foreground=P["text_muted"], font=FONTS["small"])
    style.configure("PageTitle.TLabel", background=P["bg"], foreground=P["text"], font=FONTS["h1"])
    style.configure("PageSub.TLabel", background=P["bg"], foreground=P["text_muted"], font=FONTS["ui"])
    style.configure("CardTitle.TLabel", background=P["surface"], foreground=P["text"], font=FONTS["h2"])
    style.configure("Section.TLabel", background=P["surface"], foreground=P["text"], font=FONTS["section"])
    style.configure("Muted.TLabel", background=P["surface"], foreground=P["text_muted"], font=FONTS["small"])
    style.configure("Field.TLabel", background=P["surface"], foreground=P["text_muted"], font=FONTS["small_bold"])
    style.configure("FieldHint.TLabel", background=P["surface"], foreground=P["text_faint"], font=FONTS["small"])
    style.configure("FieldOk.TLabel", background=P["surface"], foreground=P["success"], font=FONTS["small_bold"])
    style.configure("FieldWarn.TLabel", background=P["surface"], foreground=P["warning"], font=FONTS["small_bold"])
    style.configure("Status.TLabel", background=P["surface"], foreground=P["text"], font=FONTS["ui_bold"])
    style.configure(
        "Badge.TLabel",
        background=P["accent_soft"],
        foreground=P["accent_text"],
        font=FONTS["caption"],
        padding=(S(8), S(2)),
    )
    style.configure("TSeparator", background=P["border"])

    # ---- Buttons ----
    btn_pad = (S(12), S(5))
    style.configure(
        "TButton",
        background=P["elevated"],
        foreground=P["text"],
        bordercolor=P["border_strong"],
        lightcolor=P["elevated"],
        darkcolor=P["elevated"],
        focuscolor=P["elevated"],
        focusthickness=0,
        padding=btn_pad,
        font=FONTS["button"],
        anchor="center",
    )
    style.map(
        "TButton",
        background=[("disabled", P["surface"]), ("pressed", P["border"]), ("active", P["border_strong"])],
        lightcolor=[("disabled", P["surface"]), ("pressed", P["border"]), ("active", P["border_strong"])],
        darkcolor=[("disabled", P["surface"]), ("pressed", P["border"]), ("active", P["border_strong"])],
        bordercolor=[("focus", P["accent"]), ("disabled", P["border"])],
        foreground=[("disabled", P["text_faint"])],
    )

    def _variant(name, bg, fg, hover, pressed, border=None, disabled_bg=None, disabled_fg=None, font=None,
                 padding=None, disabled_border=None):
        border = border or bg
        style.configure(
            name,
            background=bg,
            foreground=fg,
            bordercolor=border,
            lightcolor=bg,
            darkcolor=bg,
            focuscolor=bg,
            font=font or FONTS["button"],
            padding=padding or btn_pad,
        )
        dbg = disabled_bg or P["surface"]
        style.map(
            name,
            background=[("disabled", dbg), ("pressed", pressed), ("active", hover)],
            lightcolor=[("disabled", dbg), ("pressed", pressed), ("active", hover)],
            darkcolor=[("disabled", dbg), ("pressed", pressed), ("active", hover)],
            bordercolor=[("disabled", disabled_border or dbg), ("focus", P["accent_text"]), ("active", hover)],
            foreground=[("disabled", disabled_fg or P["text_faint"])],
        )

    _variant(
        "Accent.TButton", P["accent"], "#ffffff", P["accent_hover"], P["accent_pressed"],
        disabled_bg=P["accent_disabled"], disabled_fg="#8b90c9", font=FONTS["button_bold"],
    )
    _variant(
        "Danger.TButton", P["danger_bg"], P["danger"], P["danger_hover"], P["danger_border"],
        border=P["danger_border"], font=FONTS["button_bold"], disabled_border=P["border"],
    )
    _variant("Ghost.TButton", P["bg"], P["text_muted"], P["elevated"], P["border"], border=P["border_strong"])
    _variant("CardGhost.TButton", P["surface"], P["text_muted"], P["elevated"], P["border"], border=P["border_strong"])
    small_pad = (S(9), S(3))
    _variant(
        "Small.TButton", P["elevated"], P["text"], P["border_strong"], P["border"],
        border=P["border_strong"], font=FONTS["small"], padding=small_pad,
    )
    _variant(
        "SmallAccent.TButton", P["accent"], "#ffffff", P["accent_hover"], P["accent_pressed"],
        disabled_bg=P["accent_disabled"], font=FONTS["small_bold"], padding=small_pad,
    )
    _variant(
        "SmallGhost.TButton", P["surface"], P["text_muted"], P["elevated"], P["border"],
        border=P["border_strong"], font=FONTS["small"], padding=small_pad,
    )
    style.map("Ghost.TButton", foreground=[("disabled", P["text_faint"]), ("active", P["text"])])
    style.map("CardGhost.TButton", foreground=[("disabled", P["text_faint"]), ("active", P["text"])])
    style.map("SmallGhost.TButton", foreground=[("disabled", P["text_faint"]), ("active", P["text"])])

    # ---- Inputs ----
    entry_pad = (S(8), S(4))
    style.configure(
        "TEntry",
        fieldbackground=P["input"],
        foreground=P["text"],
        bordercolor=P["border_strong"],
        lightcolor=P["input"],
        darkcolor=P["input"],
        insertcolor=P["text"],
        padding=entry_pad,
    )
    style.map(
        "TEntry",
        bordercolor=[("focus", P["accent"])],
        lightcolor=[("focus", P["input"])],
        fieldbackground=[("disabled", P["surface"]), ("readonly", P["surface"])],
    )
    style.configure(
        "TCombobox",
        fieldbackground=P["input"],
        background=P["input"],
        foreground=P["text"],
        bordercolor=P["border_strong"],
        lightcolor=P["input"],
        darkcolor=P["input"],
        arrowcolor=P["text_muted"],
        arrowsize=S(13),
        insertcolor=P["text"],
        padding=entry_pad,
        selectbackground=P["input"],
        selectforeground=P["text"],
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", P["input"]), ("disabled", P["surface"])],
        background=[("active", P["elevated"]), ("readonly", P["input"])],
        bordercolor=[("focus", P["accent"]), ("active", P["border_strong"])],
        lightcolor=[("focus", P["input"])],
        darkcolor=[("focus", P["input"])],
        arrowcolor=[("active", P["text"])],
        selectbackground=[("focus", P["input"])],
        selectforeground=[("focus", P["text"])],
        foreground=[("readonly", P["text"]), ("disabled", P["text_faint"])],
    )

    for name, bg in (("TCheckbutton", P["surface"]), ("App.TCheckbutton", P["bg"])):
        style.configure(
            name,
            background=bg,
            foreground=P["text"],
            indicatorbackground=P["input"],
            indicatorforeground="#ffffff",
            indicatormargin=(0, 0, S(8), 0),
            indicatorsize=S(14),
            upperbordercolor=P["border_strong"],
            lowerbordercolor=P["border_strong"],
            focuscolor=bg,
            focusthickness=0,
            padding=(0, S(3)),
            font=FONTS["ui"],
        )
        style.map(
            name,
            background=[("active", bg)],
            foreground=[("disabled", P["text_faint"]), ("active", "#ffffff")],
            indicatorbackground=[
                ("disabled", P["surface"]),
                ("pressed", P["accent_pressed"]),
                ("selected", P["accent"]),
                ("active", P["elevated"]),
            ],
            upperbordercolor=[("selected", P["accent"]), ("active", P["accent_text"])],
            lowerbordercolor=[("selected", P["accent"]), ("active", P["accent_text"])],
        )

    # Replace clam's "X" indicator with rounded, modern checkbox images
    try:
        box = S(15)
        gap = S(8)
        _THEME_IMAGES.clear()
        img_off = _render_checkbox_image(box, gap, P["input"], P["border_strong"], None)
        img_hover = _render_checkbox_image(box, gap, P["elevated"], P["accent_text"], None)
        img_on = _render_checkbox_image(box, gap, P["accent"], P["accent"], "#ffffff")
        img_on_hover = _render_checkbox_image(box, gap, P["accent_hover"], P["accent_hover"], "#ffffff")
        img_dis = _render_checkbox_image(box, gap, P["surface"], P["border"], None)
        img_on_dis = _render_checkbox_image(box, gap, P["accent_disabled"], P["accent_disabled"], "#8b90c9")
        _THEME_IMAGES.extend([img_off, img_hover, img_on, img_on_hover, img_dis, img_on_dis])
        style.element_create(
            "Modern.Checkbutton.indicator",
            "image",
            img_off,
            ("disabled", "selected", img_on_dis),
            ("disabled", img_dis),
            ("active", "selected", img_on_hover),
            ("selected", img_on),
            ("active", img_hover),
        )
        check_layout = [
            (
                "Checkbutton.padding",
                {
                    "sticky": "nswe",
                    "children": [
                        ("Modern.Checkbutton.indicator", {"side": "left", "sticky": ""}),
                        ("Checkbutton.label", {"side": "left", "sticky": "nswe"}),
                    ],
                },
            )
        ]
        style.layout("TCheckbutton", check_layout)
        style.layout("App.TCheckbutton", check_layout)
    except tk.TclError:
        pass  # fall back to the default clam indicator

    # ---- Scrollbars (thin, arrow-less) ----
    for orient, sticky in (("Vertical", "ns"), ("Horizontal", "ew")):
        layout = [
            (
                f"{orient}.Scrollbar.trough",
                {"sticky": sticky, "children": [(f"{orient}.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]},
            )
        ]
        for prefix, trough in (("", P["surface"]), ("App.", P["bg"]), ("Input.", P["input"]), ("Console.", P["console"])):
            sb_style = f"{prefix}{orient}.TScrollbar"
            style.layout(sb_style, layout)
            style.configure(
                sb_style,
                troughcolor=trough,
                background=P["border_strong"],
                bordercolor=trough,
                lightcolor=P["border_strong"],
                darkcolor=P["border_strong"],
                arrowsize=S(9),
                gripcount=0,
                relief="flat",
            )
            style.map(
                sb_style,
                background=[("pressed", P["text_faint"]), ("active", P["text_faint"])],
                lightcolor=[("pressed", P["text_faint"]), ("active", P["text_faint"])],
                darkcolor=[("pressed", P["text_faint"]), ("active", P["text_faint"])],
            )

    # ---- Progress bar ----
    style.configure(
        "Accent.Horizontal.TProgressbar",
        troughcolor=P["input"],
        background=P["accent"],
        bordercolor=P["input"],
        lightcolor=P["accent"],
        darkcolor=P["accent"],
        thickness=S(4),
    )

    # ---- Treeview ----
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    style.configure(
        "Treeview",
        background=P["surface"],
        fieldbackground=P["surface"],
        foreground=P["text"],
        bordercolor=P["surface"],
        lightcolor=P["surface"],
        darkcolor=P["surface"],
        rowheight=S(27),
        font=FONTS["ui"],
    )
    style.map(
        "Treeview",
        background=[("selected", P["selection"])],
        foreground=[("selected", "#ffffff")],
    )
    style.configure(
        "Treeview.Heading",
        background=P["surface_alt"],
        foreground=P["text_muted"],
        bordercolor=P["border"],
        lightcolor=P["surface_alt"],
        darkcolor=P["surface_alt"],
        relief="flat",
        padding=(S(8), S(6)),
        font=FONTS["small_bold"],
    )
    style.map("Treeview.Heading", background=[("active", P["elevated"])], foreground=[("active", P["text"])])

    # ---- Notebook with hidden tabs (navigation lives in the sidebar) ----
    style.layout("Hidden.TNotebook.Tab", [])
    style.layout("Hidden.TNotebook", [("Notebook.client", {"sticky": "nswe"})])
    style.configure(
        "Hidden.TNotebook",
        background=P["bg"],
        borderwidth=0,
        bordercolor=P["bg"],
        lightcolor=P["bg"],
        darkcolor=P["bg"],
        tabmargins=0,
        padding=0,
    )

    # ---- Paned windows ----
    style.configure("TPanedwindow", background=P["bg"])
    style.configure(
        "Sash",
        sashthickness=S(10),
        gripcount=0,
        background=P["bg"],
        lightcolor=P["bg"],
        darkcolor=P["bg"],
        bordercolor=P["bg"],
    )


_THEME_IMAGES: list = []  # keep references so Tk does not garbage-collect theme images


def _render_checkbox_image(size: int, pad_right: int, fill: str, border: str, check: str | None):
    """Draw a rounded checkbox (optionally with a checkmark) as a PhotoImage."""
    img = tk.PhotoImage(width=size + pad_right, height=size)
    radius = max(2, size // 4)
    bw = max(1, round(size / 14))

    def seg_dist(px, py, ax, ay, bx, by):
        vx, vy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / float(vx * vx + vy * vy)))
        cx, cy = ax + t * vx, ay + t * vy
        return ((px - cx) ** 2 + (py - cy) ** 2) ** 0.5

    p1 = (size * 0.24, size * 0.52)
    p2 = (size * 0.43, size * 0.71)
    p3 = (size * 0.77, size * 0.31)
    stroke = max(1.0, size * 0.085)
    for y in range(size):
        row = []
        for x in range(size):
            dx = max(radius - x, 0, x - (size - 1 - radius))
            dy = max(radius - y, 0, y - (size - 1 - radius))
            d2 = dx * dx + dy * dy
            if d2 > radius * radius:
                row.append(None)
                continue
            edge = x < bw or y < bw or x >= size - bw or y >= size - bw or d2 > (radius - bw) ** 2
            color = border if edge else fill
            if check is not None:
                cxp, cyp = x + 0.5, y + 0.5
                if min(seg_dist(cxp, cyp, *p1, *p2), seg_dist(cxp, cyp, *p2, *p3)) <= stroke:
                    color = check
            row.append(color)
        for x, color in enumerate(row):
            if color:
                img.put(color, (x, y))
    return img


def _draw_rounded_rect(canvas, x1, y1, x2, y2, r, **kwargs):
    points = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
        x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


class Tooltip:
    """Lightweight hover tooltip."""

    def __init__(self, widget, text: str, delay_ms: int = 450):
        self.widget = widget
        self.text = text
        self.delay_ms = delay_ms
        self._after_id = None
        self._tip = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _event=None):
        self._cancel()
        self._after_id = self.widget.after(self.delay_ms, self._show)

    def _cancel(self):
        if self._after_id:
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def _show(self):
        if self._tip or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + S(4)
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + S(6)
            tip = tk.Toplevel(self.widget)
            tip.wm_overrideredirect(True)
            tip.configure(bg=PALETTE["border_strong"])
            tk.Label(
                tip,
                text=self.text,
                bg=PALETTE["elevated"],
                fg=PALETTE["text"],
                font=FONTS.get("small"),
                padx=S(8),
                pady=S(4),
                justify=tk.LEFT,
            ).pack(padx=1, pady=1)
            tip.wm_geometry(f"+{x}+{y}")
            self._tip = tip
        except Exception:
            self._tip = None

    def _hide(self, _event=None):
        self._cancel()
        if self._tip is not None:
            try:
                self._tip.destroy()
            except Exception:
                pass
            self._tip = None


class ModernText(tk.Frame):
    """A flat, themed multi-line text box with a thin scrollbar. The tk.Text is `.text`."""

    def __init__(
        self,
        parent,
        *,
        height: int = 6,
        mono: bool = False,
        readonly: bool = False,
        console: bool = False,
        font=None,
        wrap=tk.WORD,
    ):
        P = PALETTE
        bg = P["console"] if console else P["input"]
        super().__init__(
            parent,
            bg=bg,
            highlightthickness=1,
            highlightbackground=P["border"] if console else P["border_strong"],
            highlightcolor=P["border_strong"],
        )
        self._idle_border = P["border"] if console else P["border_strong"]
        self.text = tk.Text(
            self,
            wrap=wrap,
            height=height,
            bg=bg,
            fg=P["text"],
            insertbackground=P["text"],
            selectbackground=P["selection"],
            selectforeground="#ffffff",
            inactiveselectbackground=P["selection"],
            relief=tk.FLAT,
            borderwidth=0,
            highlightthickness=0,
            padx=S(10),
            pady=S(7),
            font=font or (FONTS["mono"] if (mono or console) else FONTS["ui"]),
            undo=not readonly,
            spacing1=S(1),
            spacing3=S(1),
        )
        sb_style = "Console.Vertical.TScrollbar" if console else "Input.Vertical.TScrollbar"
        self.vsb = ttk.Scrollbar(self, orient=tk.VERTICAL, command=self.text.yview, style=sb_style)
        self.text.configure(yscrollcommand=self.vsb.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        self.vsb.grid(row=0, column=1, sticky="ns", padx=(0, S(3)), pady=S(3))
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        if readonly:
            self.text.configure(state=tk.DISABLED)
        else:
            self.text.bind("<FocusIn>", lambda _e: self.configure(highlightbackground=P["accent"]), add="+")
            self.text.bind("<FocusOut>", lambda _e: self.configure(highlightbackground=self._idle_border), add="+")


def make_card(parent, title: str | None = None, subtitle: str | None = None, padding: int | None = None):
    """Create a bordered surface card. Returns the card; put content in `card.body`,
    header buttons/badges in `card.actions`."""
    P = PALETTE
    pad = S(15) if padding is None else padding
    card = tk.Frame(
        parent,
        bg=P["surface"],
        highlightthickness=1,
        highlightbackground=P["border"],
        highlightcolor=P["border"],
    )
    card.actions = None
    if title:
        head = ttk.Frame(card)
        head.pack(fill=tk.X, padx=pad, pady=(pad, 0))
        left = ttk.Frame(head)
        left.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Label(left, text=title, style="CardTitle.TLabel").pack(anchor="w")
        if subtitle:
            ttk.Label(left, text=subtitle, style="Muted.TLabel").pack(anchor="w", pady=(S(2), 0))
        card.actions = ttk.Frame(head)
        card.actions.pack(side=tk.RIGHT, anchor="n")
    card.body = ttk.Frame(card)
    card.body.pack(fill=tk.BOTH, expand=True, padx=pad, pady=(S(10) if title else pad, pad))
    return card


class ScrollFrame(ttk.Frame):
    """Vertically scrollable container. Put children in `.inner`."""

    def __init__(self, parent):
        super().__init__(parent, style="App.TFrame")
        self.canvas = tk.Canvas(self, bg=PALETTE["bg"], highlightthickness=0, bd=0)
        self.vsb = ttk.Scrollbar(self, orient=tk.VERTICAL, command=self.canvas.yview, style="App.Vertical.TScrollbar")
        self.inner = ttk.Frame(self.canvas, style="App.TFrame")
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.vsb.pack(side=tk.RIGHT, fill=tk.Y, padx=(S(6), 0))
        self.inner.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind(
            "<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width - S(2))
        )
        self.bind_all("<MouseWheel>", self._on_wheel, add="+")
        self.bind_all("<Button-4>", self._on_wheel, add="+")
        self.bind_all("<Button-5>", self._on_wheel, add="+")

    def _on_wheel(self, event):
        try:
            if not self.winfo_ismapped():
                return
            widget = self.winfo_containing(event.x_root, event.y_root)
        except Exception:
            return
        node = widget
        while node is not None:
            if isinstance(node, (tk.Text, ttk.Treeview, tk.Listbox)):
                return  # let scrollable children handle their own wheel
            if node is self:
                break
            node = getattr(node, "master", None)
        if node is not self:
            return
        first, last = self.canvas.yview()
        if first <= 0.0 and last >= 1.0:
            return
        if getattr(event, "num", None) == 4:
            step = -1
        elif getattr(event, "num", None) == 5:
            step = 1
        else:
            step = -1 if event.delta > 0 else 1
            step *= max(1, abs(event.delta) // 120)
        self.canvas.yview_scroll(step * 3, "units")


# ================= Main Desktop UI =================


# ================= Batch Pipeline Helpers =================

PREFETCH_WORKERS = 2  # JDs prepared in parallel ahead of the one being sent
_PDF_CONVERT_LOCK = threading.Lock()


class _TaskCancelled(Exception):
    """Raised inside a background preparation when the user pressed Stop."""


class _TaskLog:
    """
    Buffers a JD's log lines while it is prepared in the background, then replays them (and
    streams new ones live) once that JD becomes the current one, so the log stays in order.
    """

    def __init__(self, app):
        self._app = app
        self._lock = threading.Lock()
        self._buffer: list[str] = []
        self._status: str | None = None
        self._live = False

    def log(self, message: str) -> None:
        with self._lock:
            if not self._live:
                self._buffer.append(message)
                return
            self._app._log(message)

    def status(self, text: str) -> None:
        with self._lock:
            self._status = text
            if self._live:
                self._app._set_step_status(text)

    def go_live(self) -> None:
        with self._lock:
            self._live = True
            for message in self._buffer:
                self._app._log(message)
            self._buffer.clear()
            if self._status:
                self._app._set_step_status(self._status)


class MedhAIApp:
    """MedhAI desktop interface for multi-provider AI career workflows."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("MedhAI — Intelligent Career Automation")
        apply_modern_theme(self.root)

        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        win_w = min(S(1440), int(screen_w * 0.92))
        win_h = min(S(940), int(screen_h * 0.88))
        pos_x = max(0, (screen_w - win_w) // 2)
        pos_y = max(0, (screen_h - win_h) // 3)
        self.root.geometry(f"{win_w}x{win_h}+{pos_x}+{pos_y}")
        self.root.minsize(min(S(1100), win_w), min(S(700), win_h))
        self._app_icon = _make_app_icon(self.root)
        if self._app_icon is not None:
            try:
                self.root.iconphoto(True, self._app_icon)
            except Exception:
                pass

        self.config = load_config()
        self._cancel_requested = False
        self._is_running = False
        self._run_start_time = 0.0
        self._current_step_text = "Ready"
        self._history_rows_cache = []
        self._active_provider_for_key_entry = self.config.get("ai_provider", "Google Gemini")
        self._log_font_size = 9
        self._inputs_collapsed = False
        self._popout_log_win = None
        self._popout_log_box = None
        self._secret_entries = []
        self._nav_items = []
        self._active_page = 0
        self._pw_badges = {}

        self._build_ui()
        self._refresh_provider_and_model_selectors()
        self._refresh_sender_dropdowns()
        self._refresh_history_table()
        self._update_run_mode_ui()
        _apply_dark_titlebar(self.root)

    def _build_ui(self) -> None:
        shell = tk.Frame(self.root, bg=PALETTE["bg"])
        shell.pack(fill=tk.BOTH, expand=True)

        self._build_sidebar(shell)

        content = ttk.Frame(shell, style="App.TFrame")
        content.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.notebook = ttk.Notebook(content, style="Hidden.TNotebook")
        self.notebook.pack(fill=tk.BOTH, expand=True)

        page_pad = (S(24), S(18), S(24), S(16))
        workspace_tab = ttk.Frame(self.notebook, style="App.TFrame", padding=page_pad)
        settings_tab = ttk.Frame(self.notebook, style="App.TFrame", padding=page_pad)
        history_tab = ttk.Frame(self.notebook, style="App.TFrame", padding=page_pad)
        self.notebook.add(workspace_tab, text="Applications")
        self.notebook.add(settings_tab, text="AI & Settings")
        self.notebook.add(history_tab, text="History & Follow-ups")

        self._build_workspace_tab(workspace_tab)
        self._build_settings_tab(settings_tab)
        self._build_history_tab(history_tab)

        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)
        self._set_nav_active(0)

        # Keyboard shortcuts
        self.root.bind_all("<Control-Key-1>", lambda _e: self._select_page(0))
        self.root.bind_all("<Control-Key-2>", lambda _e: self._select_page(1))
        self.root.bind_all("<Control-Key-3>", lambda _e: self._select_page(2))
        self.root.bind_all(
            "<Control-Return>", lambda _e: None if self._is_running else self._on_submit()
        )
        self.root.bind_all("<Control-s>", lambda _e: self._save_all_settings())

    def _build_sidebar(self, parent) -> None:
        P = PALETTE
        side = tk.Frame(parent, bg=P["sidebar"], width=S(240))
        side.pack(side=tk.LEFT, fill=tk.Y)
        side.pack_propagate(False)
        tk.Frame(parent, bg=P["border"], width=1).pack(side=tk.LEFT, fill=tk.Y)

        brand = tk.Frame(side, bg=P["sidebar"])
        brand.pack(fill=tk.X, padx=S(20), pady=(S(26), S(30)))
        logo = tk.Canvas(
            brand, width=S(38), height=S(38), bg=P["sidebar"], highlightthickness=0, bd=0
        )
        logo.pack(side=tk.LEFT)
        _draw_rounded_rect(logo, 1, 1, S(38) - 1, S(38) - 1, S(11), fill=P["accent"], outline="")
        logo.create_text(S(19), S(19), text="M", fill="#ffffff", font=FONTS["logo"])
        words = tk.Frame(brand, bg=P["sidebar"])
        words.pack(side=tk.LEFT, padx=(S(12), 0))
        tk.Label(
            words, text="MedhAI", font=FONTS["brand"], fg=P["text"], bg=P["sidebar"]
        ).pack(anchor="w")
        tk.Label(
            words, text="Career automation", font=FONTS["small"], fg=P["text_muted"], bg=P["sidebar"]
        ).pack(anchor="w")

        tk.Label(
            side, text="WORKSPACE", font=FONTS["caption"], fg=P["text_faint"], bg=P["sidebar"]
        ).pack(anchor="w", padx=S(26), pady=(0, S(8)))

        nav_spec = (
            ("✦", "Applications", "Ctrl+1"),
            ("⚙", "AI & Settings", "Ctrl+2"),
            ("◷", "History & Follow-ups", "Ctrl+3"),
        )
        for idx, (glyph, label, shortcut) in enumerate(nav_spec):
            item = tk.Frame(side, bg=P["sidebar"], cursor="hand2")
            item.pack(fill=tk.X, padx=S(12), pady=S(2))
            bar = tk.Frame(item, bg=P["sidebar"], width=S(3))
            bar.pack(side=tk.LEFT, fill=tk.Y)
            icon = tk.Label(
                item, text=glyph, font=FONTS["nav_icon"], fg=P["text_muted"], bg=P["sidebar"], width=2
            )
            icon.pack(side=tk.LEFT, padx=(S(10), S(6)), pady=S(9))
            lbl = tk.Label(
                item, text=label, font=FONTS["ui"], fg=P["text_muted"], bg=P["sidebar"], anchor="w"
            )
            lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)
            Tooltip(lbl, shortcut)
            for w in (item, bar, icon, lbl):
                w.bind("<Button-1>", lambda _e, i=idx: self._select_page(i))
                w.bind("<Enter>", lambda _e, i=idx: self._hover_nav(i, True))
                w.bind("<Leave>", lambda _e, i=idx: self._hover_nav(i, False))
            self._nav_items.append({"frame": item, "bar": bar, "icon": icon, "label": lbl})

        foot = tk.Frame(
            side, bg=P["surface"], highlightthickness=1, highlightbackground=P["border"]
        )
        foot.pack(side=tk.BOTTOM, fill=tk.X, padx=S(14), pady=S(16))
        inner = tk.Frame(foot, bg=P["surface"])
        inner.pack(fill=tk.X, padx=S(14), pady=S(12))
        tk.Label(
            inner, text="AI ENGINE", font=FONTS["caption"], fg=P["text_faint"], bg=P["surface"]
        ).pack(anchor="w")
        self.engine_status_var = tk.StringVar(value="")
        tk.Label(
            inner,
            textvariable=self.engine_status_var,
            font=FONTS["small"],
            fg=P["text"],
            bg=P["surface"],
            justify=tk.LEFT,
            anchor="w",
            wraplength=S(180),
        ).pack(anchor="w", fill=tk.X, pady=(S(4), S(10)))
        self.mode_status_label = tk.Label(
            inner, text="", font=FONTS["small_bold"], bg=P["surface"], fg=P["success"], anchor="w"
        )
        self.mode_status_label.pack(anchor="w")

    def _hover_nav(self, idx: int, hovering: bool) -> None:
        if idx == self._active_page or idx >= len(self._nav_items):
            return
        color = PALETTE["sidebar_hover"] if hovering else PALETTE["sidebar"]
        item = self._nav_items[idx]
        for key in ("frame", "bar", "icon", "label"):
            item[key].configure(bg=color)

    def _set_nav_active(self, idx: int) -> None:
        P = PALETTE
        self._active_page = idx
        for i, item in enumerate(self._nav_items):
            active = i == idx
            bg = P["sidebar_active"] if active else P["sidebar"]
            for key in ("frame", "icon", "label"):
                item[key].configure(bg=bg)
            item["bar"].configure(bg=P["accent"] if active else bg)
            item["icon"].configure(fg=P["accent_text"] if active else P["text_muted"])
            item["label"].configure(
                fg=P["text"] if active else P["text_muted"],
                font=FONTS["ui_bold"] if active else FONTS["ui"],
            )

    def _select_page(self, idx: int) -> None:
        try:
            self.notebook.select(idx)
        except Exception:
            pass

    def _page_header(self, parent, title: str, subtitle: str = "", subtitle_var=None):
        """Create a page title row and return the right-hand frame for page actions."""
        hdr = ttk.Frame(parent, style="App.TFrame")
        hdr.pack(fill=tk.X, pady=(0, S(14)))
        actions = ttk.Frame(hdr, style="App.TFrame")
        actions.pack(side=tk.RIGHT, anchor="s", padx=(S(20), 0))
        left = ttk.Frame(hdr, style="App.TFrame")
        left.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Label(left, text=title, style="PageTitle.TLabel").pack(anchor="w")
        if subtitle_var is not None:
            ttk.Label(left, textvariable=subtitle_var, style="PageSub.TLabel").pack(anchor="w", pady=(S(2), 0))
        elif subtitle:
            ttk.Label(left, text=subtitle, style="PageSub.TLabel").pack(anchor="w", pady=(S(2), 0))
        return actions

    def _themed_toplevel(self, title: str, width: int, height: int, modal: bool = False) -> tk.Toplevel:
        win = tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg=PALETTE["bg"])
        w, h = S(width), S(height)
        try:
            self.root.update_idletasks()
            rx, ry = self.root.winfo_rootx(), self.root.winfo_rooty()
            rw, rh = self.root.winfo_width(), self.root.winfo_height()
            x = max(0, rx + (rw - w) // 2)
            y = max(0, ry + (rh - h) // 3)
            win.geometry(f"{w}x{h}+{x}+{y}")
        except Exception:
            win.geometry(f"{w}x{h}")
        if modal:
            win.transient(self.root)
            win.grab_set()
        _apply_dark_titlebar(win)
        return win

    def _update_sidebar_status(self) -> None:
        if not hasattr(self, "engine_status_var") or not hasattr(self, "provider_var"):
            return
        prov = self.provider_var.get()
        short_prov = prov.split(" (")[0]
        mod = self.model_var.get().strip() if hasattr(self, "model_var") else ""
        self.engine_status_var.set(f"{short_prov}\n{mod or 'default model'}")
        if hasattr(self, "dry_run_var") and self.dry_run_var.get():
            self.mode_status_label.configure(text="●  Preview mode (dry run)", fg=PALETTE["warning"])
        else:
            self.mode_status_label.configure(text="●  Live sending", fg=PALETTE["success"])

    def _update_run_mode_ui(self) -> None:
        if hasattr(self, "submit_btn"):
            self.submit_btn.configure(
                text="Generate preview" if self.dry_run_var.get() else "Generate & send"
            )
        self._update_sidebar_status()

    def _on_tab_changed(self, _event=None) -> None:
        try:
            current_tab = self.notebook.index(self.notebook.select())
        except Exception:
            return
        self._set_nav_active(current_tab)
        if current_tab == 2:
            self._refresh_history_table()

    def _build_jd_card(self, parent, column: int, title: str, badge: str, prefix: str) -> dict:
        card = make_card(parent, title=title)
        card.grid(row=0, column=column, sticky="nsew", padx=(0, S(8)) if column == 0 else (S(8), 0))
        ttk.Label(card.actions, text=badge, style="Badge.TLabel").pack(side=tk.RIGHT)

        body = card.body
        body.columnconfigure(1, weight=1)

        ttk.Label(body, text="Send from", style="Field.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, S(12)), pady=S(4)
        )
        sender_var = tk.StringVar()
        sender_combo = ttk.Combobox(body, textvariable=sender_var, state="readonly")
        sender_combo.grid(row=0, column=1, columnspan=2, sticky="ew", pady=S(4))

        ttk.Label(body, text="Resume", style="Field.TLabel").grid(
            row=1, column=0, sticky="w", padx=(0, S(12)), pady=S(4)
        )
        resume_key = f"{prefix}_resume_path"
        resume_var = tk.StringVar(value=self.config.get(resume_key, ""))
        ttk.Entry(body, textvariable=resume_var).grid(row=1, column=1, sticky="ew", pady=S(4))
        ttk.Button(
            body,
            text="Browse…",
            style="Small.TButton",
            command=lambda: self._browse_resume(resume_var, resume_key),
        ).grid(row=1, column=2, sticky="e", padx=(S(8), 0), pady=S(4))

        ttk.Label(body, text="Note to AI", style="Field.TLabel").grid(
            row=2, column=0, sticky="w", padx=(0, S(12)), pady=S(4)
        )
        note_var = tk.StringVar()
        note_entry = ttk.Entry(body, textvariable=note_var)
        note_entry.grid(row=2, column=1, columnspan=2, sticky="ew", pady=S(4))
        Tooltip(note_entry, "Optional extra instruction for this batch, e.g. “emphasise Kafka and AWS”.")

        opts = ttk.Frame(body)
        opts.grid(row=3, column=0, columnspan=3, sticky="w", pady=(S(8), S(6)))
        tailor_var = tk.BooleanVar(value=self.config.get(f"tailor_{prefix}_resume", False))
        pdf_var = tk.BooleanVar(value=self.config.get(f"convert_{prefix}_pdf", False))
        sig_var = tk.BooleanVar(value=self.config.get(f"append_{prefix}_sig", True))
        tailor_cb = ttk.Checkbutton(opts, text="Tailor resume", variable=tailor_var)
        tailor_cb.pack(side=tk.LEFT, padx=(0, S(18)))
        Tooltip(tailor_cb, "Edit skills & bullet points in a copy of your .docx resume to match the JD.\n"
                           "Years of experience, titles, clients and dates stay locked.")
        ttk.Checkbutton(opts, text="Attach as PDF", variable=pdf_var).pack(side=tk.LEFT, padx=(0, S(18)))
        ttk.Checkbutton(opts, text="Append signature", variable=sig_var).pack(side=tk.LEFT)

        jd_head = ttk.Frame(body)
        jd_head.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(S(6), S(4)))
        ttk.Label(jd_head, text="Job description(s)", style="Field.TLabel").pack(side=tk.LEFT)
        ttk.Label(jd_head, text="Separate multiple JDs with a line of ===", style="FieldHint.TLabel").pack(
            side=tk.RIGHT
        )

        jd_box = ModernText(body, height=4, mono=True)
        jd_box.grid(row=5, column=0, columnspan=3, sticky="nsew")
        body.rowconfigure(5, weight=1)

        return {
            "sender_var": sender_var,
            "sender_combo": sender_combo,
            "resume_var": resume_var,
            "note_var": note_var,
            "tailor_var": tailor_var,
            "pdf_var": pdf_var,
            "sig_var": sig_var,
            "jd_text": jd_box.text,
        }

    def _build_workspace_tab(self, parent: ttk.Frame) -> None:
        actions = self._page_header(
            parent,
            "Applications",
            "Paste job descriptions, tailor with AI, review and send.",
        )

        # ---- Engine selector (header) ----
        ttk.Label(actions, text="Provider", style="AppMuted.TLabel").pack(side=tk.LEFT, padx=(0, S(6)))
        self.provider_var = tk.StringVar(value=self.config.get("ai_provider", "Google Gemini"))
        self.ws_provider_combo = ttk.Combobox(
            actions,
            textvariable=self.provider_var,
            values=list(AI_PROVIDERS.keys()),
            state="readonly",
            width=26,
        )
        self.ws_provider_combo.pack(side=tk.LEFT, padx=(0, S(14)))
        self.ws_provider_combo.bind("<<ComboboxSelected>>", self._on_provider_changed)

        ttk.Label(actions, text="Model", style="AppMuted.TLabel").pack(side=tk.LEFT, padx=(0, S(6)))
        self.model_var = tk.StringVar(
            value=self.config.get("provider_models", {}).get(self.provider_var.get(), "gemini-3.8-flash")
        )
        self.ws_model_combo = ttk.Combobox(actions, textvariable=self.model_var, width=28)
        self.ws_model_combo.pack(side=tk.LEFT)
        for seq in ("<<ComboboxSelected>>", "<Return>", "<FocusOut>"):
            self.ws_model_combo.bind(seq, self._on_model_changed)
        refresh_btn = ttk.Button(
            actions, text="↻", width=3, style="Ghost.TButton", command=self._fetch_live_models_clicked
        )
        refresh_btn.pack(side=tk.LEFT, padx=(S(6), 0))
        Tooltip(refresh_btn, "Fetch the live model list for this provider")

        self.cross_fallback_var = tk.BooleanVar(value=self.config.get("cross_provider_fallback", True))

        # ---- Resizable split: inputs on top, run console below ----
        self.workspace_paned = ttk.PanedWindow(parent, orient=tk.VERTICAL)
        self.workspace_paned.pack(fill=tk.BOTH, expand=True)

        self.top_inputs_container = ttk.Frame(self.workspace_paned, style="App.TFrame")
        self.workspace_paned.add(self.top_inputs_container, weight=1)

        columns_frame = ttk.Frame(self.top_inputs_container, style="App.TFrame")
        columns_frame.pack(fill=tk.BOTH, expand=True)
        columns_frame.columnconfigure(0, weight=1, uniform="jd")
        columns_frame.columnconfigure(1, weight=1, uniform="jd")
        columns_frame.rowconfigure(0, weight=1)

        c2c = self._build_jd_card(columns_frame, 0, "Contract role", "C2C", "c2c")
        self.c2c_sender_choice_var = c2c["sender_var"]
        self.c2c_sender_combo = c2c["sender_combo"]
        self.c2c_resume_var = c2c["resume_var"]
        self.c2c_note_var = c2c["note_var"]
        self.tailor_c2c_var = c2c["tailor_var"]
        self.convert_c2c_pdf_var = c2c["pdf_var"]
        self.append_c2c_sig_var = c2c["sig_var"]
        self.c2c_jd_text = c2c["jd_text"]

        w2 = self._build_jd_card(columns_frame, 1, "Full-time role", "W2 / FT", "w2")
        self.w2_sender_choice_var = w2["sender_var"]
        self.w2_sender_combo = w2["sender_combo"]
        self.w2_resume_var = w2["resume_var"]
        self.w2_note_var = w2["note_var"]
        self.tailor_w2_var = w2["tailor_var"]
        self.convert_w2_pdf_var = w2["pdf_var"]
        self.append_w2_sig_var = w2["sig_var"]
        self.w2_jd_text = w2["jd_text"]

        # ---- Run panel ----
        self.bottom_monitor_container = ttk.Frame(self.workspace_paned, style="App.TFrame")
        self.workspace_paned.add(self.bottom_monitor_container, weight=1)

        run_card = make_card(self.bottom_monitor_container)
        run_card.pack(fill=tk.BOTH, expand=True)
        body = run_card.body

        top = ttk.Frame(body)
        top.pack(fill=tk.X)

        self.big_timer_var = tk.StringVar(value="00.0s")
        self.big_timer_label = tk.Label(
            top,
            textvariable=self.big_timer_var,
            font=FONTS["timer"],
            fg=PALETTE["accent_text"],
            bg=PALETTE["surface"],
        )
        self.big_timer_label.pack(side=tk.LEFT, padx=(0, S(16)))

        # Buttons are packed (right side) before the status column so they never get squeezed.
        self.submit_btn = ttk.Button(
            top, text="Generate & send", style="Accent.TButton", command=self._on_submit
        )
        self.submit_btn.pack(side=tk.RIGHT)
        Tooltip(self.submit_btn, "Ctrl+Enter")
        self.cancel_btn = ttk.Button(
            top, text="Stop", style="Danger.TButton", command=self._on_cancel, state=tk.DISABLED
        )
        self.cancel_btn.pack(side=tk.RIGHT, padx=(0, S(8)))
        self.toggle_inputs_btn = ttk.Button(
            top, text="Expand log", style="CardGhost.TButton", command=self._toggle_maximize_live_view
        )
        self.toggle_inputs_btn.pack(side=tk.RIGHT, padx=(0, S(8)))
        popout_btn = ttk.Button(
            top, text="Pop out", style="CardGhost.TButton", command=self._open_popout_monitor
        )
        popout_btn.pack(side=tk.RIGHT, padx=(0, S(8)))
        Tooltip(popout_btn, "Open the live log in its own window (e.g. on a second monitor)")

        status_col = ttk.Frame(top)
        status_col.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, S(16)))
        self.status_label_var = tk.StringVar(value="Ready — paste a job description and press Generate")
        self.status_banner_label = ttk.Label(status_col, textvariable=self.status_label_var, style="Status.TLabel")
        self.status_banner_label.pack(anchor="w", fill=tk.X)
        self.status_banner_label.bind(
            "<Configure>", lambda e: self.status_banner_label.configure(wraplength=max(S(120), e.width))
        )
        self.progress_bar = ttk.Progressbar(
            status_col, mode="determinate", value=0, style="Accent.Horizontal.TProgressbar"
        )
        self.progress_bar.pack(fill=tk.X, pady=(S(6), 0))

        ttk.Separator(body).pack(fill=tk.X, pady=S(10))

        opts = ttk.Frame(body)
        opts.pack(fill=tk.X)
        self.dry_run_var = tk.BooleanVar(value=self.config.get("dry_run", False))
        self.review_popup_var = tk.BooleanVar(value=self.config.get("review_before_send", False))
        self.dup_guard_var = tk.BooleanVar(value=self.config.get("duplicate_guard", True))
        ttk.Checkbutton(opts, text="Preview only (dry run)", variable=self.dry_run_var).pack(
            side=tk.LEFT, padx=(0, S(18))
        )
        ttk.Checkbutton(opts, text="Review before sending", variable=self.review_popup_var).pack(
            side=tk.LEFT, padx=(0, S(18))
        )
        ttk.Checkbutton(opts, text="Warn on duplicate recruiter", variable=self.dup_guard_var).pack(
            side=tk.LEFT, padx=(0, S(18))
        )
        fallback_cb = ttk.Checkbutton(opts, text="Provider failover", variable=self.cross_fallback_var)
        fallback_cb.pack(side=tk.LEFT)
        Tooltip(fallback_cb, "If the selected provider fails, try other providers that have an API key saved")
        self.dry_run_var.trace_add("write", lambda *_: self._update_run_mode_ui())

        ttk.Button(opts, text="A+", width=3, style="SmallGhost.TButton",
                   command=lambda: self._adjust_log_font(1)).pack(side=tk.RIGHT)
        ttk.Button(opts, text="A−", width=3, style="SmallGhost.TButton",
                   command=lambda: self._adjust_log_font(-1)).pack(side=tk.RIGHT, padx=(0, S(4)))
        ttk.Button(opts, text="Clear log", style="SmallGhost.TButton",
                   command=self._clear_log_box).pack(side=tk.RIGHT, padx=(0, S(8)))
        ttk.Button(opts, text="Clear JDs", style="SmallGhost.TButton",
                   command=self._clear_jds).pack(side=tk.RIGHT, padx=(0, S(6)))

        console = ModernText(body, height=6, console=True, readonly=True)
        console.pack(fill=tk.BOTH, expand=True, pady=(S(10), 0))
        self.log_box = console.text
        self._configure_log_tags(self.log_box)

    def _configure_log_tags(self, text_widget: tk.Text) -> None:
        f_sz = self._log_font_size
        mono = FONTS.get("mono_family", "Consolas")
        text_widget.configure(font=(mono, f_sz))
        text_widget.tag_configure("header", foreground="#a5b4fc", font=(mono, f_sz, "bold"))
        text_widget.tag_configure("success", foreground="#34d399", font=(mono, f_sz, "bold"))
        text_widget.tag_configure("step", foreground="#fcd34d", font=(mono, f_sz))
        text_widget.tag_configure("skill_edit", foreground="#c4b5fd", font=(mono, f_sz))
        text_widget.tag_configure("warn", foreground="#fb923c", font=(mono, f_sz, "bold"))
        text_widget.tag_configure("error", foreground="#f87171", font=(mono, f_sz, "bold"))
        text_widget.tag_configure("normal", foreground="#cbd5e1", font=(mono, f_sz))

    def _classify_log_tag(self, message: str) -> str:
        s = message.strip()
        if s.startswith("===") or s.startswith("---") or s.startswith("⚡") or s.startswith("▶"):
            return "header"
        if "✅" in s or "🏁" in s:
            return "success"
        if "❌" in s or "🛑" in s or "ERROR:" in s:
            return "error"
        if "⚠️" in s or "⏭" in s:
            return "warn"
        if "Step 1/4" in s or "Step 2/4" in s or "Step 3/4" in s or "Step 4/4" in s:
            return "step"
        if "[ADDED POINT]" in s or "[UPDATED SKILL/POINT]" in s or "->" in s:
            return "skill_edit"
        return "normal"

    def _adjust_log_font(self, delta: int) -> None:
        self._log_font_size = max(8, min(18, self._log_font_size + delta))
        self._configure_log_tags(self.log_box)
        if self._popout_log_box is not None and self._popout_log_box.winfo_exists():
            self._configure_log_tags(self._popout_log_box)

    def _clear_log_box(self) -> None:
        self.log_box.configure(state=tk.NORMAL)
        self.log_box.delete("1.0", tk.END)
        self.log_box.configure(state=tk.DISABLED)
        if self._popout_log_box is not None and self._popout_log_box.winfo_exists():
            self._popout_log_box.configure(state=tk.NORMAL)
            self._popout_log_box.delete("1.0", tk.END)
            self._popout_log_box.configure(state=tk.DISABLED)

    def _toggle_maximize_live_view(self) -> None:
        try:
            if not self._inputs_collapsed:
                self.workspace_paned.forget(self.top_inputs_container)
                self._inputs_collapsed = True
                self.toggle_inputs_btn.configure(text="Show inputs")
            else:
                self.workspace_paned.insert(0, self.top_inputs_container, weight=1)
                self._inputs_collapsed = False
                self.toggle_inputs_btn.configure(text="Expand log")
        except Exception:
            pass

    def _open_popout_monitor(self) -> None:
        if self._popout_log_win is not None and self._popout_log_win.winfo_exists():
            self._popout_log_win.lift()
            self._popout_log_win.focus_force()
            return

        P = PALETTE
        win = self._themed_toplevel("MedhAI — Live monitor", 1080, 760)
        self._popout_log_win = win

        frame = ttk.Frame(win, style="App.TFrame", padding=S(18))
        frame.pack(fill=tk.BOTH, expand=True)

        card = make_card(frame)
        card.pack(fill=tk.BOTH, expand=True)
        top = ttk.Frame(card.body)
        top.pack(fill=tk.X, pady=(0, S(12)))
        tk.Label(
            top, textvariable=self.big_timer_var, font=FONTS["timer"], fg=P["accent_text"], bg=P["surface"]
        ).pack(side=tk.LEFT, padx=(0, S(18)))
        ttk.Label(top, textvariable=self.status_label_var, style="Status.TLabel").pack(
            side=tk.LEFT, fill=tk.X, expand=True
        )

        console = ModernText(card.body, console=True)
        console.pack(fill=tk.BOTH, expand=True)
        pop_box = console.text
        self._configure_log_tags(pop_box)

        existing_text = self.log_box.get("1.0", tk.END)
        if existing_text.strip():
            for line in existing_text.splitlines():
                pop_box.insert(tk.END, line + "\n", self._classify_log_tag(line))
            pop_box.see(tk.END)
        pop_box.configure(state=tk.DISABLED)
        self._popout_log_box = pop_box

    def _field_label(self, parent, text: str, row: int, column: int = 0) -> None:
        ttk.Label(parent, text=text, style="Field.TLabel").grid(
            row=row, column=column, sticky="w", padx=(0, S(14)), pady=S(5)
        )

    def _build_account_block(self, parent, column: int, title: str, prefix: str) -> None:
        email_key = f"{prefix}_sender_email"
        pw_key = f"{prefix}_sender_app_password"

        blk = ttk.Frame(parent)
        blk.grid(row=0, column=column, sticky="nsew", padx=(0, S(14)) if column == 0 else (S(14), 0))
        blk.columnconfigure(0, weight=1)

        ttk.Label(blk, text=title, style="Section.TLabel").grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, S(8)))

        ttk.Label(blk, text="Email address", style="Field.TLabel").grid(row=1, column=0, columnspan=3, sticky="w")
        em_var = tk.StringVar(value=str(self.config.get(email_key, "")))
        self.setting_vars[email_key] = em_var
        ttk.Entry(blk, textvariable=em_var).grid(row=2, column=0, columnspan=3, sticky="ew", pady=(S(3), S(10)))

        lbl_row = ttk.Frame(blk)
        lbl_row.grid(row=3, column=0, columnspan=3, sticky="ew")
        ttk.Label(lbl_row, text="App password", style="Field.TLabel").pack(side=tk.LEFT)
        len_var = tk.StringVar(value="")
        badge = ttk.Label(lbl_row, textvariable=len_var, style="FieldHint.TLabel")
        badge.pack(side=tk.RIGHT)

        pw_var = tk.StringVar(value=str(self.config.get(pw_key, "")))
        self.setting_vars[pw_key] = pw_var
        pw_entry = ttk.Entry(blk, textvariable=pw_var, show="•")
        pw_entry.grid(row=4, column=0, sticky="ew", pady=(S(3), 0))
        self._secret_entries.append(pw_entry)

        ttk.Button(
            blk, text="Clear", style="SmallGhost.TButton",
            command=lambda: (pw_var.set(""), pw_entry.focus_set()),
        ).grid(row=4, column=1, padx=(S(8), 0), pady=(S(3), 0))
        ttk.Button(
            blk, text="Set & test", style="SmallAccent.TButton",
            command=lambda: self._open_password_test_window(email_key, pw_key, title),
        ).grid(row=4, column=2, padx=(S(6), 0), pady=(S(3), 0))

        pw_var.trace_add("write", lambda *_: self._update_pw_length_badges())
        em_var.trace_add("write", lambda *_: self._update_pw_length_badges())

        setattr(self, f"{prefix}_pw_entry", pw_entry)
        setattr(self, f"{prefix}_pw_len_var", len_var)
        self._pw_badges[pw_key] = (email_key, len_var, badge)

    def _build_settings_tab(self, parent: ttk.Frame) -> None:
        self._page_header(
            parent,
            "AI & Settings",
            "Choose your AI engine, connect sender accounts and fine-tune the instructions MedhAI follows.",
        )

        # Sticky footer with save action
        footer = ttk.Frame(parent, style="App.TFrame")
        footer.pack(side=tk.BOTTOM, fill=tk.X, pady=(S(12), 0))
        ttk.Button(
            footer, text="Save settings", style="Accent.TButton", command=self._save_all_settings
        ).pack(side=tk.RIGHT)
        self.show_secrets_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            footer,
            text="Show API keys & passwords",
            variable=self.show_secrets_var,
            command=self._toggle_show_secrets,
            style="App.TCheckbutton",
        ).pack(side=tk.LEFT)
        footer_note = ttk.Label(
            footer,
            text=f"Stored in plain text at ~/{CONFIG_PATH.name} — keep it private.  Ctrl+S saves.",
            style="AppMuted.TLabel",
        )
        footer_note.pack(side=tk.LEFT, padx=(S(18), 0))
        Tooltip(footer_note, str(CONFIG_PATH))

        scroller = ScrollFrame(parent)
        scroller.pack(fill=tk.BOTH, expand=True)
        page = scroller.inner
        page.columnconfigure(0, weight=1, uniform="settings")
        page.columnconfigure(1, weight=1, uniform="settings")
        gap = S(16)

        # ---- 1. AI provider ----
        ai = make_card(page, "AI provider", "API keys and preferred models are remembered per provider.")
        ai.grid(row=0, column=0, sticky="nsew", padx=(0, gap // 2), pady=(0, gap))
        b = ai.body
        b.columnconfigure(1, weight=1)

        self._field_label(b, "Provider", 0)
        self.settings_provider_combo = ttk.Combobox(
            b, textvariable=self.provider_var, values=list(AI_PROVIDERS.keys()), state="readonly"
        )
        self.settings_provider_combo.grid(row=0, column=1, columnspan=2, sticky="ew", pady=S(5))
        self.settings_provider_combo.bind("<<ComboboxSelected>>", self._on_provider_changed)

        self._field_label(b, "Model", 1)
        self.settings_model_combo = ttk.Combobox(b, textvariable=self.model_var)
        self.settings_model_combo.grid(row=1, column=1, sticky="ew", pady=S(5))
        for seq in ("<<ComboboxSelected>>", "<Return>", "<FocusOut>"):
            self.settings_model_combo.bind(seq, self._on_model_changed)
        ttk.Button(
            b, text="Fetch models", style="Small.TButton", command=self._fetch_live_models_clicked
        ).grid(row=1, column=2, sticky="e", padx=(S(8), 0), pady=S(5))

        self._field_label(b, "API key", 2)
        init_key = self.config.get("provider_api_keys", {}).get(self.provider_var.get(), "")
        self.provider_api_key_var = tk.StringVar(value=init_key)
        api_key_entry = ttk.Entry(b, textvariable=self.provider_api_key_var, show="•")
        api_key_entry.grid(row=2, column=1, columnspan=2, sticky="ew", pady=S(5))
        self._secret_entries.append(api_key_entry)

        self._field_label(b, "Custom API URL", 3)
        self.custom_url_var = tk.StringVar(
            value=self.config.get("custom_ai_base_url", "https://api.together.xyz/v1/chat/completions")
        )
        ttk.Entry(b, textvariable=self.custom_url_var).grid(row=3, column=1, columnspan=2, sticky="ew", pady=S(5))
        ttk.Label(
            b, text="Only used by “Custom OpenAI-Compatible API”.", style="FieldHint.TLabel"
        ).grid(row=4, column=1, columnspan=2, sticky="w")

        ai_btns = ttk.Frame(b)
        ai_btns.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(S(14), 0))
        ttk.Button(
            ai_btns, text="Test connection", style="Accent.TButton", command=self._test_ai_connection
        ).pack(side=tk.LEFT)
        ttk.Checkbutton(
            ai_btns, text="Fail over to other providers", variable=self.cross_fallback_var
        ).pack(side=tk.LEFT, padx=(S(16), 0))

        # ---- 2. Email delivery ----
        mail = make_card(page, "Email delivery", "SMTP server used for applications and follow-ups.")
        mail.grid(row=0, column=1, sticky="nsew", padx=(gap // 2, 0), pady=(0, gap))
        m = mail.body
        m.columnconfigure(1, weight=1)

        current_host = str(self.config.get("smtp_server", "smtp.gmail.com")).strip().lower()
        preset_label = next(
            (lbl for lbl, (host, _p) in SMTP_PRESETS.items() if host and host == current_host),
            "Custom SMTP Server",
        )
        self._field_label(m, "Provider preset", 0)
        self.smtp_preset_var = tk.StringVar(value=preset_label)
        smtp_preset_combo = ttk.Combobox(
            m, textvariable=self.smtp_preset_var, values=list(SMTP_PRESETS.keys()), state="readonly"
        )
        smtp_preset_combo.grid(row=0, column=1, sticky="ew", pady=S(5))
        smtp_preset_combo.bind("<<ComboboxSelected>>", self._on_smtp_preset_changed)

        self._field_label(m, "SMTP host", 1)
        host_row = ttk.Frame(m)
        host_row.grid(row=1, column=1, sticky="ew", pady=S(5))
        self.smtp_server_var = tk.StringVar(value=str(self.config.get("smtp_server", "smtp.gmail.com")))
        self.smtp_port_var = tk.StringVar(value=str(self.config.get("smtp_port", 587)))
        ttk.Entry(host_row, textvariable=self.smtp_port_var, width=6).pack(side=tk.RIGHT)
        ttk.Label(host_row, text="Port", style="Field.TLabel").pack(side=tk.RIGHT, padx=(S(12), S(8)))
        ttk.Entry(host_row, textvariable=self.smtp_server_var).pack(side=tk.LEFT, fill=tk.X, expand=True)

        self._field_label(m, "Delay between emails", 2)
        delay_row = ttk.Frame(m)
        delay_row.grid(row=2, column=1, sticky="w", pady=S(5))
        self.batch_delay_var = tk.StringVar(value=str(self.config.get("batch_delay_seconds", 2)))
        ttk.Entry(delay_row, textvariable=self.batch_delay_var, width=6).pack(side=tk.LEFT)
        ttk.Label(delay_row, text="seconds", style="Muted.TLabel").pack(side=tk.LEFT, padx=(S(8), 0))

        self.allow_insecure_tls_var = tk.BooleanVar(value=self.config.get("allow_insecure_smtp_tls", False))
        insecure_cb = ttk.Checkbutton(
            m, text="Allow unverified TLS (not recommended)", variable=self.allow_insecure_tls_var
        )
        insecure_cb.grid(row=3, column=0, columnspan=2, sticky="w", pady=(S(12), 0))
        Tooltip(
            insecure_cb,
            "Only enable if antivirus or a corporate proxy intercepts TLS and verified\n"
            "connections fail. Without verification your password could be intercepted.",
        )
        ttk.Label(
            m,
            text="Gmail addresses always use smtp.gmail.com and try ports 465 and 587.",
            style="FieldHint.TLabel",
        ).grid(row=4, column=0, columnspan=2, sticky="w", pady=(S(6), 0))

        # ---- 3. Sender accounts ----
        acc = make_card(
            page,
            "Sender accounts",
            "For Gmail, create a 16-character App Password (Google Account → Security) — never use your normal password.",
        )
        acc.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(0, gap))
        a = acc.body
        a.columnconfigure(0, weight=1, uniform="acc")
        a.columnconfigure(1, weight=1, uniform="acc")

        self.setting_vars = {}
        self._build_account_block(a, 0, "Contract (C2C)", "c2c")
        self._build_account_block(a, 1, "Full-time / W2", "w2")

        ttk.Separator(a).grid(row=1, column=0, columnspan=2, sticky="ew", pady=S(18))

        extra = ttk.Frame(a)
        extra.grid(row=2, column=0, columnspan=2, sticky="ew")
        extra.columnconfigure(0, weight=3)
        extra.columnconfigure(1, weight=2)
        ttk.Label(extra, text="Additional accounts", style="Section.TLabel").grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, S(8))
        )
        ttk.Label(extra, text="Email address", style="Field.TLabel").grid(row=1, column=0, sticky="w")
        ttk.Label(extra, text="App password", style="Field.TLabel").grid(row=1, column=1, sticky="w")
        self.extra_email_var = tk.StringVar()
        ttk.Entry(extra, textvariable=self.extra_email_var).grid(
            row=2, column=0, sticky="ew", padx=(0, S(10)), pady=(S(3), 0)
        )
        self.extra_pass_var = tk.StringVar()
        extra_pw_entry = ttk.Entry(extra, textvariable=self.extra_pass_var, show="•")
        extra_pw_entry.grid(row=2, column=1, sticky="ew", pady=(S(3), 0))
        self._secret_entries.append(extra_pw_entry)
        ttk.Button(extra, text="Add account", style="Small.TButton", command=self._add_extra_gmail).grid(
            row=2, column=2, padx=(S(10), 0), pady=(S(3), 0)
        )
        ttk.Button(
            extra, text="Remove all", style="SmallGhost.TButton", command=self._clear_extra_gmails
        ).grid(row=2, column=3, padx=(S(6), 0), pady=(S(3), 0))
        self.extra_accounts_var = tk.StringVar(value="")
        ttk.Label(extra, textvariable=self.extra_accounts_var, style="FieldHint.TLabel").grid(
            row=3, column=0, columnspan=4, sticky="w", pady=(S(6), 0)
        )

        tests = ttk.Frame(a)
        tests.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(S(16), 0))
        ttk.Button(
            tests, text="Test login (465 & 587)", style="Small.TButton", command=self._test_smtp_connections
        ).pack(side=tk.LEFT)
        ttk.Button(
            tests, text="Send test email to myself", style="Small.TButton", command=self._send_real_test_email
        ).pack(side=tk.LEFT, padx=(S(8), 0))

        # ---- 4. Signatures ----
        sig = make_card(page, "Signatures", "Appended to the end of each email when “Append signature” is on.")
        sig.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=(0, gap))
        s = sig.body
        s.columnconfigure(0, weight=1, uniform="sig")
        s.columnconfigure(1, weight=1, uniform="sig")
        ttk.Label(s, text="Contract (C2C)", style="Field.TLabel").grid(row=0, column=0, sticky="w", pady=(0, S(4)))
        ttk.Label(s, text="Full-time / W2", style="Field.TLabel").grid(
            row=0, column=1, sticky="w", padx=(S(14), 0), pady=(0, S(4))
        )
        c2c_sig_box = ModernText(s, height=5, mono=True)
        c2c_sig_box.grid(row=1, column=0, sticky="nsew", padx=(0, S(7)))
        self.c2c_sig_text = c2c_sig_box.text
        self.c2c_sig_text.insert("1.0", self.config.get("c2c_signature", DEFAULT_C2C_SIGNATURE))
        w2_sig_box = ModernText(s, height=5, mono=True)
        w2_sig_box.grid(row=1, column=1, sticky="nsew", padx=(S(7), 0))
        self.w2_sig_text = w2_sig_box.text
        self.w2_sig_text.insert("1.0", self.config.get("w2_signature", DEFAULT_W2_SIGNATURE))

        # ---- 5. AI instructions ----
        prompts = make_card(
            page,
            "AI instructions",
            "What the model is told. These guide the AI — always review generated emails and resume edits.",
        )
        prompts.grid(row=3, column=0, columnspan=2, sticky="nsew")
        ttk.Button(
            prompts.actions, text="Reset to defaults", style="SmallGhost.TButton",
            command=self._reset_prompts_to_latest,
        ).pack(side=tk.RIGHT)
        pb = prompts.body
        pb.columnconfigure(0, weight=1)
        ttk.Label(pb, text="Email writer", style="Field.TLabel").grid(row=0, column=0, sticky="w", pady=(0, S(4)))
        gem_box = ModernText(pb, height=12, font=FONTS["mono_small"])
        gem_box.grid(row=1, column=0, sticky="nsew")
        self.gem_text = gem_box.text
        self.gem_text.insert("1.0", self.config.get("gem_instructions", DEFAULT_GEM_INSTRUCTION))
        ttk.Label(pb, text="Resume tailoring", style="Field.TLabel").grid(
            row=2, column=0, sticky="w", pady=(S(14), S(4))
        )
        tailor_box = ModernText(pb, height=10, font=FONTS["mono_small"])
        tailor_box.grid(row=3, column=0, sticky="nsew")
        self.tailor_text = tailor_box.text
        self.tailor_text.insert(
            "1.0", self.config.get("resume_tailor_instructions", DEFAULT_RESUME_TAILOR_INSTRUCTION)
        )

        self._update_pw_length_badges()
        self._toggle_show_secrets()

    def _toggle_show_secrets(self) -> None:
        mask = "" if self.show_secrets_var.get() else "•"
        for entry_w in self._secret_entries:
            try:
                entry_w.configure(show=mask)
            except Exception:
                pass

    def _update_pw_length_badges(self) -> None:
        if not hasattr(self, "setting_vars"):
            return
        for pw_key, (email_key, len_var, badge) in self._pw_badges.items():
            if pw_key not in self.setting_vars or email_key not in self.setting_vars:
                continue
            is_gmail = _is_gmail_address(self.setting_vars[email_key].get())
            n = len(re.sub(r"\s+", "", str(self.setting_vars[pw_key].get() or "")))
            if n == 0:
                len_var.set("Not set")
                style = "FieldHint.TLabel"
            elif not is_gmail:
                len_var.set(f"{n} characters")
                style = "FieldOk.TLabel"
            elif n == 16:
                len_var.set("✓ 16 characters")
                style = "FieldOk.TLabel"
            elif n > 16:
                len_var.set(f"{n} characters — expected 16, click Clear")
                style = "FieldWarn.TLabel"
            else:
                len_var.set(f"{n} of 16 characters")
                style = "FieldWarn.TLabel"
            try:
                badge.configure(style=style)
            except Exception:
                pass

    def _heal_password_for_email(self, email_addr: str, working_pw: str) -> None:
        """Called when SMTP login succeeds using a healed 16-char slice so config is updated permanently."""
        em_low = (email_addr or "").strip().lower()
        if not em_low or not working_pw:
            return

        def _update_ui_and_cfg():
            c2c_em = self.setting_vars["c2c_sender_email"].get().strip().lower()
            w2_em = self.setting_vars["w2_sender_email"].get().strip().lower()
            changed = False
            if c2c_em == em_low and self.setting_vars["c2c_sender_app_password"].get() != working_pw:
                self.setting_vars["c2c_sender_app_password"].set(working_pw)
                self.config["c2c_sender_app_password"] = working_pw
                changed = True
            if w2_em == em_low and self.setting_vars["w2_sender_app_password"].get() != working_pw:
                self.setting_vars["w2_sender_app_password"].set(working_pw)
                self.config["w2_sender_app_password"] = working_pw
                changed = True
            for item in self.config.get("extra_gmail_accounts", []):
                if (item.get("email") or "").strip().lower() == em_low:
                    if item.get("app_password") != working_pw:
                        item["app_password"] = working_pw
                        changed = True
            if changed:
                save_config(self.config)
                self._update_pw_length_badges()

        self.root.after(0, _update_ui_and_cfg)

    def _on_provider_changed(self, _event=None) -> None:
        prev_prov = self._active_provider_for_key_entry
        if prev_prov:
            self.config.setdefault("provider_api_keys", {})[prev_prov] = self.provider_api_key_var.get().strip()

        new_prov = self.provider_var.get()
        self._active_provider_for_key_entry = new_prov
        self.config["ai_provider"] = new_prov

        saved_key = self.config.get("provider_api_keys", {}).get(new_prov, "")
        self.provider_api_key_var.set(saved_key)

        p_info = AI_PROVIDERS.get(new_prov, AI_PROVIDERS["Google Gemini"])
        models_list = list(_DISCOVERED_MODELS_CACHE.get(new_prov) or p_info.get("models", []))
        saved_model = self.config.get("provider_models", {}).get(new_prov) or p_info["default_model"]
        self.ws_model_combo["values"] = models_list
        self.settings_model_combo["values"] = models_list
        self.model_var.set(saved_model)
        save_config(self.config)
        self._update_sidebar_status()

    def _on_model_changed(self, _event=None) -> None:
        prov = self.provider_var.get()
        chosen_model = self.model_var.get().strip()
        if prov and chosen_model:
            if self.config.setdefault("provider_models", {}).get(prov) != chosen_model:
                self.config["provider_models"][prov] = chosen_model
                if prov == "Google Gemini":
                    self.config["gemini_model"] = chosen_model
                save_config(self.config)
        self._update_sidebar_status()

    def _on_smtp_preset_changed(self, _event=None) -> None:
        preset = self.smtp_preset_var.get()
        host, port = SMTP_PRESETS.get(preset, ("", 587))
        if host:
            self.smtp_server_var.set(host)
            self.smtp_port_var.set(str(port))

    def _refresh_provider_and_model_selectors(self) -> None:
        prov = self.provider_var.get()
        if prov not in AI_PROVIDERS:
            prov = "Google Gemini"
            self.provider_var.set(prov)
        self._active_provider_for_key_entry = prov
        p_info = AI_PROVIDERS[prov]
        models_list = list(p_info.get("models", []))
        self.ws_model_combo["values"] = models_list
        self.settings_model_combo["values"] = models_list

        saved_model = (
            self.config.get("provider_models", {}).get(prov)
            or p_info["default_model"]
        )
        self.model_var.set(saved_model)
        self.provider_api_key_var.set(
            self.config.get("provider_api_keys", {}).get(prov, "")
        )

    def _fetch_live_models_clicked(self) -> None:
        self._sync_config_from_ui()
        prov = self.provider_var.get()
        api_key = self.config.get("provider_api_keys", {}).get(prov, "")

        def _bg():
            self._log(f"🔄 Fetching live model list for [{prov}]...")
            _DISCOVERED_MODELS_CACHE.pop(prov, None)
            models = discover_provider_models_live(
                prov, api_key, self.config.get("custom_ai_base_url", "")
            )
            if models:
                def _upd():
                    self.ws_model_combo["values"] = models
                    self.settings_model_combo["values"] = models
                    if self.model_var.get() not in models:
                        self.model_var.set(models[0])
                self.root.after(0, _upd)
                self._log(
                    f"✅ Loaded {len(models)} models for [{prov}]: {', '.join(models[:8])}..."
                )
            else:
                self._log(f"⚠️ Could not fetch live models for [{prov}]; using built-in model list.")

        threading.Thread(target=_bg, daemon=True).start()

    def _test_ai_connection(self) -> None:
        self._sync_config_from_ui()
        prov = self.provider_var.get()
        mod = self.model_var.get().strip()

        def _bg():
            t0 = time.perf_counter()
            try:
                self._log(f"🧪 Testing [{prov} -> {mod}]...")
                data, used_prov, used_mod = call_universal_ai_with_failover(
                    config=self.config,
                    contents='Return JSON: {"status": "ok"}',
                    system_instruction="Respond ONLY with valid JSON.",
                    temperature=0.1,
                    log_fn=self._log,
                )
                dt = time.perf_counter() - t0
                msg = f"✅ [{used_prov} -> {used_mod}] responded in {dt:.1f}s!\nResponse: {data}"
                self._log(msg)
                self.root.after(0, lambda: messagebox.showinfo("AI Test Successful", msg))
            except Exception as exc:
                err_msg = f"❌ AI Test Failed: {exc}"
                self._log(err_msg)
                self.root.after(0, lambda: messagebox.showerror("AI Test Failed", err_msg))

        threading.Thread(target=_bg, daemon=True).start()

    def _reset_prompts_to_latest(self) -> None:
        self.gem_text.delete("1.0", tk.END)
        self.gem_text.insert("1.0", DEFAULT_GEM_INSTRUCTION)
        self.tailor_text.delete("1.0", tk.END)
        self.tailor_text.insert("1.0", DEFAULT_RESUME_TAILOR_INSTRUCTION)
        self._sync_config_from_ui()
        messagebox.showinfo(
            "Prompts Updated",
            "Loaded the latest human-tone Email & Skill-Only Resume Tailoring prompts (with Experience & Role Lock) and saved!",
        )

    def _build_history_tab(self, parent: ttk.Frame) -> None:
        P = PALETTE
        self.csv_status_var = tk.StringVar(value=f"{get_active_csv_path(self.config)}  ·  0 applications")
        actions = self._page_header(parent, "History & Follow-ups", subtitle_var=self.csv_status_var)
        ttk.Button(actions, text="Link CSV…", style="Ghost.TButton", command=self._browse_custom_csv).pack(
            side=tk.LEFT
        )
        ttk.Button(actions, text="Open in Excel", style="Ghost.TButton", command=self._open_csv_in_excel).pack(
            side=tk.LEFT, padx=(S(8), 0)
        )
        ttk.Button(actions, text="Refresh", command=lambda: self._refresh_history_table(force_rescan=True)).pack(side=tk.LEFT, padx=(S(8), 0))

        history_paned = ttk.PanedWindow(parent, orient=tk.VERTICAL)
        history_paned.pack(fill=tk.BOTH, expand=True)

        # 1. Applications table
        table_card = make_card(history_paned, "Sent applications")
        self.history_filter_var = tk.StringVar()
        search = ttk.Entry(table_card.actions, textvariable=self.history_filter_var, width=34)
        search.pack(side=tk.RIGHT)
        ttk.Label(table_card.actions, text="Search", style="Field.TLabel").pack(side=tk.RIGHT, padx=(0, S(8)))
        self.history_filter_var.trace_add("write", lambda *_: self._render_history_rows(keep_selection=True))

        cols = (
            "timestamp",
            "emp_type",
            "sender_email",
            "recipient_email",
            "subject",
            "attachment_name",
            "edits_count",
            "jd_preview",
        )
        tree_wrap = ttk.Frame(table_card.body)
        tree_wrap.pack(fill=tk.BOTH, expand=True)
        tree_wrap.rowconfigure(0, weight=1)
        tree_wrap.columnconfigure(0, weight=1)
        self.history_tree = ttk.Treeview(tree_wrap, columns=cols, show="headings", selectmode="extended", height=6)
        vsb = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.history_tree.yview)
        hsb = ttk.Scrollbar(tree_wrap, orient="horizontal", command=self.history_tree.xview)
        self.history_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.history_tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns", padx=(S(4), 0))
        hsb.grid(row=1, column=0, sticky="ew", pady=(S(4), 0))

        headings = {
            "timestamp": ("Date", 130, False),
            "emp_type": ("Mode", 110, False),
            "sender_email": ("From", 190, False),
            "recipient_email": ("Recruiter", 200, False),
            "subject": ("Subject", 300, True),
            "attachment_name": ("Resume", 170, False),
            "edits_count": ("Edits", 60, False),
            "jd_preview": ("Job description", 260, True),
        }
        for col, (lbl, width, stretch) in headings.items():
            self.history_tree.heading(col, text=lbl, anchor="w")
            self.history_tree.column(
                col, width=S(width), minwidth=S(50), anchor="center" if col == "edits_count" else "w", stretch=stretch
            )
        self.history_tree.tag_configure("odd", background=P["surface_alt"])
        self.history_tree.tag_configure("even", background=P["surface"])
        self.history_tree.tag_configure("dry", foreground=P["text_muted"])

        self.history_tree.bind("<<TreeviewSelect>>", self._on_history_row_selected)
        self.history_tree.bind("<Double-1>", self._on_history_row_double_clicked)
        history_paned.add(table_card, weight=3)

        # Bottom row: saved JD (left) and follow-up composer (right), side by side
        bottom = ttk.PanedWindow(history_paned, orient=tk.HORIZONTAL)
        history_paned.add(bottom, weight=2)

        # 2. Saved JD viewer
        jd_card = make_card(bottom, "Saved job description")
        jd_btns = ttk.Frame(jd_card.body)
        jd_btns.pack(side=tk.BOTTOM, fill=tk.X, pady=(S(10), 0))
        ttk.Button(jd_btns, text="Copy", style="SmallGhost.TButton",
                   command=self._copy_selected_jd_to_clipboard).pack(side=tk.LEFT)
        ttk.Button(jd_btns, text="Load into Applications", style="SmallGhost.TButton",
                   command=self._load_selected_jd_into_tab1).pack(side=tk.LEFT, padx=(S(6), 0))
        ttk.Button(jd_btns, text="Open full view", style="SmallGhost.TButton",
                   command=self._open_selected_jd_popup).pack(side=tk.LEFT, padx=(S(6), 0))
        self.jd_ref_meta_var = tk.StringVar(value="Select an application above to see its saved job description.")
        meta_lbl = ttk.Label(jd_card.body, textvariable=self.jd_ref_meta_var, style="Muted.TLabel")
        meta_lbl.pack(anchor="w", fill=tk.X)
        meta_lbl.bind("<Configure>", lambda e: meta_lbl.configure(wraplength=max(S(120), e.width)))
        viewer = ModernText(jd_card.body, height=4, mono=True, readonly=True)
        viewer.pack(fill=tk.BOTH, expand=True, pady=(S(6), 0))
        self.saved_jd_viewer = viewer.text
        bottom.add(jd_card, weight=1)

        # 3. Follow-up
        fu_card = make_card(bottom, "Follow-up", "Replies in the original thread · {subject} {date} {signature}")
        fu_row = ttk.Frame(fu_card.body)
        fu_row.pack(side=tk.BOTTOM, fill=tk.X, pady=(S(10), 0))
        self.followup_btn = ttk.Button(
            fu_row, text="Send follow-up", style="Accent.TButton", command=self._send_selected_followups
        )
        self.followup_btn.pack(side=tk.RIGHT)
        Tooltip(self.followup_btn, "Sends to every selected row in the table above")
        ttk.Label(fu_row, text="From", style="Field.TLabel").pack(side=tk.LEFT)
        self.fu_sender_choice_var = tk.StringVar(value="Auto (Match Row / Active C2C or W2 Email)")
        self.fu_sender_combo = ttk.Combobox(fu_row, textvariable=self.fu_sender_choice_var, state="readonly", width=30)
        self.fu_sender_combo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(S(8), S(10)))
        fu_box = ModernText(fu_card.body, height=4)
        fu_box.pack(fill=tk.BOTH, expand=True)
        self.followup_text = fu_box.text
        self.followup_text.insert("1.0", self.config.get("followup_template", DEFAULT_FOLLOWUP_TEMPLATE))
        bottom.add(fu_card, weight=1)

    def _get_first_selected_history_row(self) -> dict | None:
        selected_ids = self.history_tree.selection()
        if not selected_ids:
            return None
        try:
            idx = int(selected_ids[0])
            if 0 <= idx < len(self._history_rows_cache):
                return self._history_rows_cache[idx]
        except Exception:
            pass
        return None

    def _on_history_row_selected(self, _event=None) -> None:
        row = self._get_first_selected_history_row()
        if not row:
            return

        ts = row.get("timestamp", "")
        mode = row.get("emp_type", "")
        rec = row.get("recipient_email", "")
        subj = row.get("subject", "")
        jd_val = (row.get("jd_text") or "").strip()

        self.jd_ref_meta_var.set(f"[{ts}]  {mode}  |  To: {rec}  |  {subj[:65]}")

        self.saved_jd_viewer.configure(state=tk.NORMAL)
        self.saved_jd_viewer.delete("1.0", tk.END)
        if jd_val:
            header_summary = (
                f"=== APPLICATION & JD RECORD ===\n"
                f"Date/Time       : {ts}\n"
                f"Employment Mode : {mode}\n"
                f"From Email      : {row.get('sender_email', '')}\n"
                f"Recruiter Email : {rec}\n"
                f"Subject         : {subj}\n"
                f"Resume Attached : {row.get('attachment_name', '')} ({row.get('edits_count', '0')} edits)\n"
                f"{'=' * 70}\n\n"
                f"{jd_val}\n"
            )
            self.saved_jd_viewer.insert("1.0", header_summary)
        else:
            self.saved_jd_viewer.insert(
                "1.0",
                f"Application Subject: {subj}\n"
                f"Recruiter Email: {rec}\n"
                f"Date Sent: {ts}\n\n"
                "(Note: This older record was saved before JD preservation was enabled. "
                "All new C2C and W2/Full-Time submissions automatically save their full JD text here.)",
            )
        self.saved_jd_viewer.configure(state=tk.DISABLED)

    def _on_history_row_double_clicked(self, _event=None) -> None:
        self._open_selected_jd_popup()

    def _copy_selected_jd_to_clipboard(self) -> None:
        row = self._get_first_selected_history_row()
        if not row:
            messagebox.showinfo(
                "Select a Row", "Please select an application row in the table first."
            )
            return
        jd_val = (row.get("jd_text") or "").strip()
        if not jd_val:
            messagebox.showwarning(
                "No JD Stored",
                "This older application row does not have a saved JD text.",
            )
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(jd_val)
        messagebox.showinfo("Copied", "Saved Job Description (JD) copied to clipboard!")

    def _load_selected_jd_into_tab1(self) -> None:
        row = self._get_first_selected_history_row()
        if not row:
            messagebox.showinfo(
                "Select a Row", "Please select an application row in the table first."
            )
            return
        jd_val = (row.get("jd_text") or "").strip()
        if not jd_val:
            messagebox.showwarning(
                "No JD Stored",
                "This older application row does not have a saved JD text.",
            )
            return
        mode = (row.get("emp_type") or "").upper()
        if "W2" in mode or "FULL" in mode:
            self.w2_jd_text.delete("1.0", tk.END)
            self.w2_jd_text.insert("1.0", jd_val)
            target_box_name = "W2 / Full-Time"
        else:
            self.c2c_jd_text.delete("1.0", tk.END)
            self.c2c_jd_text.insert("1.0", jd_val)
            target_box_name = "C2C (Corp-to-Corp)"

        self.notebook.select(0)
        self._log(f"🔁 Loaded saved JD from history back into Applications ({target_box_name}).")

    def _open_selected_jd_popup(self) -> None:
        row = self._get_first_selected_history_row()
        if not row:
            messagebox.showinfo("Select a row", "Please select an application in the table first.")
            return

        subj = row.get("subject", "Saved JD")
        win = self._themed_toplevel(f"Job description — {subj}", 900, 700)
        frame = ttk.Frame(win, style="App.TFrame", padding=S(20))
        frame.pack(fill=tk.BOTH, expand=True)
        ttk.Label(frame, text=subj or "Saved job description", style="PageTitle.TLabel", wraplength=S(840)).pack(
            anchor="w"
        )
        meta = "   ·   ".join(
            v
            for v in (
                row.get("timestamp", ""),
                row.get("emp_type", ""),
                f"To {row.get('recipient_email', '')}" if row.get("recipient_email") else "",
                row.get("attachment_name", ""),
            )
            if v
        )
        ttk.Label(frame, text=meta, style="PageSub.TLabel").pack(anchor="w", pady=(S(4), S(14)))

        box = ModernText(frame, mono=True, font=(FONTS["mono_family"], 11))
        box.pack(fill=tk.BOTH, expand=True)
        jd_val = (row.get("jd_text") or "").strip()
        box.text.insert(
            "1.0",
            jd_val or "(No job description was stored for this older record. New submissions save it automatically.)",
        )
        box.text.configure(state=tk.DISABLED)

    def _browse_custom_csv(self) -> None:
        prev_cwd = os.getcwd()
        try:
            file_path = filedialog.askopenfilename(
                title="Select or Link Local sent_applications.csv File",
                initialdir=str(SCRIPT_DIR),
                filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")],
            )
        finally:
            try:
                os.chdir(prev_cwd)
            except Exception:
                pass

        if file_path:
            self.config["custom_csv_path"] = file_path
            save_config(self.config)
            self._refresh_history_table(force_rescan=True)
            self._log(f"Linked CSV history file: {file_path}")

    def _open_csv_in_excel(self) -> None:
        self._refresh_history_table()
        csv_path = get_active_csv_path(self.config)
        if not csv_path.exists():
            _write_all_history_to_targets([], self.config)
        try:
            if os.name == "nt":
                os.startfile(str(csv_path))
            elif shutil.which("xdg-open"):
                subprocess.Popen(["xdg-open", str(csv_path)])
            elif shutil.which("open"):
                subprocess.Popen(["open", str(csv_path)])
            else:
                messagebox.showinfo("CSV Path", f"CSV is located at:\n{csv_path}")
        except Exception as exc:
            messagebox.showinfo(
                "CSV Location", f"CSV file path:\n{csv_path}\n\n({exc})"
            )

    def _refresh_history_table(self, force_rescan: bool = False) -> None:
        if not hasattr(self, "history_tree"):
            return
        rows = load_sent_history(self.config, force_rescan=force_rescan)
        self._history_rows_cache = list(reversed(rows))
        self._render_history_rows(keep_selection=False)
        if hasattr(self, "csv_status_var"):
            self.csv_status_var.set(
                f"{get_active_csv_path(self.config)}  ·  {len(rows)} application(s)"
            )

    def _render_history_rows(self, keep_selection: bool = False) -> None:
        tree = self.history_tree
        previous = tree.selection() if keep_selection else ()
        tree.delete(*tree.get_children())
        query = (self.history_filter_var.get() if hasattr(self, "history_filter_var") else "").strip().lower()

        shown = 0
        for idx, r in enumerate(self._history_rows_cache):
            if query:
                haystack = " ".join(str(r.get(k, "")) for k in CSV_HEADERS if k != "message_id").lower()
                if query not in haystack:
                    continue
            raw_jd = (r.get("jd_text") or "").strip()
            one_line_jd = " ".join(raw_jd.split())[:120] if raw_jd else "—"
            tags = ["odd" if shown % 2 else "even"]
            if "DRY RUN" in (r.get("emp_type") or "").upper():
                tags.append("dry")
            tree.insert(
                "",
                tk.END,
                iid=str(idx),
                values=(
                    r.get("timestamp", ""),
                    r.get("emp_type", ""),
                    r.get("sender_email", ""),
                    r.get("recipient_email", ""),
                    r.get("subject", ""),
                    r.get("attachment_name", ""),
                    r.get("edits_count", "0"),
                    one_line_jd,
                ),
                tags=tuple(tags),
            )
            shown += 1

        keep = [iid for iid in previous if tree.exists(iid)]
        children = tree.get_children()
        if keep:
            tree.selection_set(keep)
        elif children:
            tree.selection_set(children[0])
        else:
            self.jd_ref_meta_var.set(
                "No applications match your search." if query else "No applications recorded yet."
            )
            self.saved_jd_viewer.configure(state=tk.NORMAL)
            self.saved_jd_viewer.delete("1.0", tk.END)
            self.saved_jd_viewer.configure(state=tk.DISABLED)
            return
        self._on_history_row_selected()

    def _get_all_configured_passwords(self) -> list[str]:
        pws = []
        for k in ("c2c_sender_app_password", "w2_sender_app_password"):
            if k in self.setting_vars:
                v = _normalize_app_password(self.setting_vars[k].get(), is_gmail=True)
                if v and v not in pws:
                    pws.append(v)
        for item in self.config.get("extra_gmail_accounts", []):
            v = _normalize_app_password(item.get("app_password") or "", is_gmail=True)
            if v and v not in pws:
                pws.append(v)
        return pws

    def _get_accounts_map(self) -> dict[str, tuple[str, str]]:
        """
        Return unified map of configured sender accounts so the main application,
        Follow-Up sender, and Delivery Test ALWAYS read the exact same credentials.
        """
        accounts = {}
        c2c_email = "".join(self.setting_vars["c2c_sender_email"].get().split()).strip("\"'")
        c2c_pass = _clean_16char_app_password(
            self.setting_vars["c2c_sender_app_password"].get(),
            is_gmail=c2c_email.lower().endswith(("@gmail.com", "@googlemail.com")),
        )
        w2_email = "".join(self.setting_vars["w2_sender_email"].get().split()).strip("\"'")
        w2_pass = _clean_16char_app_password(
            self.setting_vars["w2_sender_app_password"].get(),
            is_gmail=w2_email.lower().endswith(("@gmail.com", "@googlemail.com")),
        )

        # If extra_gmail_accounts has a 16-char password for C2C or W2 while C2C/W2 box is empty, heal it
        for item in self.config.get("extra_gmail_accounts", []):
            em = "".join(str(item.get("email") or "").split()).strip("\"'")
            pw = _clean_16char_app_password(
                item.get("app_password") or "",
                is_gmail=em.lower().endswith(("@gmail.com", "@googlemail.com")),
            )
            if c2c_email and em.lower() == c2c_email.lower() and not c2c_pass and len(pw) == 16:
                c2c_pass = pw
                self.setting_vars["c2c_sender_app_password"].set(pw)
            if w2_email and em.lower() == w2_email.lower() and not w2_pass and len(pw) == 16:
                w2_pass = pw
                self.setting_vars["w2_sender_app_password"].set(pw)

        c2c_label = f"C2C Email ({c2c_email or 'Not Set'})"
        w2_label = f"W2/FT Email ({w2_email or 'Not Set'})"
        accounts[c2c_label] = (c2c_email, c2c_pass)
        accounts[w2_label] = (w2_email, w2_pass)

        for item in self.config.get("extra_gmail_accounts", []):
            em = "".join(str(item.get("email") or "").split()).strip("\"'")
            pw = _clean_16char_app_password(
                item.get("app_password") or "",
                is_gmail=em.lower().endswith(("@gmail.com", "@googlemail.com")),
            )
            if not em:
                continue
            # Avoid conflicting duplicate credentials when the email is already C2C or W2
            if c2c_email and em.lower() == c2c_email.lower():
                continue
            if w2_email and em.lower() == w2_email.lower():
                continue
            lbl = f"Extra Email ({em})"
            accounts[lbl] = (em, pw)

        return accounts

    def _resolve_sender_credentials(
        self,
        preferred_email_or_label: str = "",
        emp_type: str = "",
    ) -> tuple[str, str]:
        """Unified credential resolver used by sending, account tests, and follow-ups."""
        accounts_map = self._get_accounts_map()
        pref = (preferred_email_or_label or "").strip()

        if pref in accounts_map:
            em, pw = accounts_map[pref]
            if em and pw:
                return em, pw

        # Extract email inside parentheses if label was e.g. 'Extra Email (user@gmail.com)'
        m_paren = re.search(r"\(([a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})\)", pref)
        target_email = m_paren.group(1).lower() if m_paren else (pref.lower() if "@" in pref else "")
        if target_email:
            for _, (em, pw) in accounts_map.items():
                if em.strip().lower() == target_email and pw:
                    return em.strip(), pw.strip()

        c2c_em, c2c_pw = list(accounts_map.values())[0]
        w2_em, w2_pw = list(accounts_map.values())[1]

        emp_up = (emp_type or "").upper()
        if "C2C" in emp_up and c2c_em and c2c_pw:
            return c2c_em, c2c_pw
        if ("W2" in emp_up or "FULL" in emp_up) and w2_em and w2_pw:
            return w2_em, w2_pw

        for _, (em, pw) in accounts_map.items():
            if em and pw:
                return em, pw

        for _, (em, pw) in accounts_map.items():
            if em:
                return em, pw

        return pref, ""

    def _refresh_sender_dropdowns(self) -> None:
        accounts_map = self._get_accounts_map()
        labels = list(accounts_map.keys())
        self.c2c_sender_combo["values"] = labels
        self.w2_sender_combo["values"] = labels

        if labels:
            configured_labels = [lbl for lbl, (em, _) in accounts_map.items() if em]
            fallback_lbl = configured_labels[0] if configured_labels else labels[0]

            if self.c2c_sender_choice_var.get() not in labels or "Not Set" in self.c2c_sender_choice_var.get():
                self.c2c_sender_choice_var.set(
                    labels[0] if accounts_map[labels[0]][0] else fallback_lbl
                )
            if self.w2_sender_choice_var.get() not in labels or "Not Set" in self.w2_sender_choice_var.get():
                w2_cand = labels[1] if len(labels) > 1 else labels[0]
                self.w2_sender_choice_var.set(
                    w2_cand if accounts_map[w2_cand][0] else fallback_lbl
                )

        if hasattr(self, "extra_accounts_var"):
            extras = [em for lbl, (em, _pw) in accounts_map.items() if lbl.startswith("Extra Email") and em]
            self.extra_accounts_var.set(
                "Saved: " + ", ".join(extras) if extras else "No additional accounts saved."
            )

        if hasattr(self, "fu_sender_combo"):
            auto_lbl = "Auto (Match Row / Active C2C or W2 Email)"
            fu_values = [auto_lbl] + labels
            self.fu_sender_combo["values"] = fu_values
            if self.fu_sender_choice_var.get() not in fu_values:
                self.fu_sender_choice_var.set(auto_lbl)

    def _add_extra_gmail(self) -> None:
        em = "".join(self.extra_email_var.get().split()).strip("\"'")
        pw = _clean_16char_app_password(
            self.extra_pass_var.get(),
            is_gmail=em.lower().endswith(("@gmail.com", "@googlemail.com")),
        )
        if not em or not pw:
            messagebox.showwarning(
                "Missing Details", "Please enter both the email address and its 16-character App Password."
            )
            return

        if em.lower().endswith(("@gmail.com", "@googlemail.com")) and len(pw) != 16:
            messagebox.showerror(
                "Check App Password",
                f"Received {len(pw)} characters after removing whitespace.\n\n"
                "Expected exactly 16 characters. Paste only the generated Google App Password.",
            )
            return

        c2c_em = "".join(self.setting_vars["c2c_sender_email"].get().split()).strip("\"'")
        w2_em = "".join(self.setting_vars["w2_sender_email"].get().split()).strip("\"'")

        if c2c_em and em.lower() == c2c_em.lower():
            self.setting_vars["c2c_sender_app_password"].set(pw)
        elif w2_em and em.lower() == w2_em.lower():
            self.setting_vars["w2_sender_app_password"].set(pw)
        else:
            extra_list = list(self.config.get("extra_gmail_accounts", []))
            updated = False
            for item in extra_list:
                if (item.get("email") or "").strip().lower() == em.lower():
                    item["email"] = em
                    item["app_password"] = pw
                    updated = True
                    break
            if not updated:
                extra_list.append({"email": em, "app_password": pw})
            self.config["extra_gmail_accounts"] = extra_list

        self.extra_email_var.set("")
        self.extra_pass_var.set("")
        _WORKING_SMTP_STRATEGY.clear()
        self._sync_config_from_ui()
        self._log(f"✅ Saved 16-character App Password for {em}")

    def _clear_extra_gmails(self) -> None:
        self.config["extra_gmail_accounts"] = []
        _WORKING_SMTP_STRATEGY.clear()
        self._sync_config_from_ui()
        self._log("Cleared extra sender accounts.")

    def _open_password_test_window(self, email_key: str, password_key: str, account_label: str) -> None:
        """
        Private App Password popup: captures the password in a fresh entry, checks its length
        (16 characters for Gmail), tests SMTP login on Port 465 (SSL) and Port 587 (STARTTLS)
        in the background, and saves it into Settings and `~/.medhai_config.json` on success.
        """
        current_email = "".join(self.setting_vars[email_key].get().split()).strip("\"'")
        if not current_email:
            messagebox.showwarning(
                "Enter email first",
                f"Please enter the {account_label} email address first.",
                parent=self.root,
            )
            return

        is_gmail = _is_gmail_address(current_email)
        smtp_host = "smtp.gmail.com" if is_gmail else (self.smtp_server_var.get().strip() or "smtp.gmail.com")

        win = self._themed_toplevel(f"Set & test password — {current_email}", 540, 330, modal=True)
        win.resizable(False, False)
        frame = ttk.Frame(win, style="App.TFrame", padding=S(20))
        frame.pack(fill=tk.BOTH, expand=True)
        card = make_card(frame, account_label, current_email)
        card.pack(fill=tk.BOTH, expand=True)
        body = card.body

        ttk.Label(
            body,
            text=(
                "Paste your 16-character Google App Password — not your normal Gmail password."
                if is_gmail
                else f"Paste the SMTP / app password for this account. It will be tested against {smtp_host}."
            ),
            style="Muted.TLabel",
            wraplength=S(440),
            justify=tk.LEFT,
        ).pack(anchor="w", pady=(0, S(10)))

        password_var = tk.StringVar(value="")
        entry = ttk.Entry(body, textvariable=password_var, show="•", font=FONTS["ui"])
        entry.pack(fill=tk.X)

        show_password = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            body,
            text="Show password",
            variable=show_password,
            command=lambda: entry.configure(show="" if show_password.get() else "•"),
        ).pack(anchor="w", pady=(S(8), S(8)))

        status_var = tk.StringVar(value=f"Ready to test {smtp_host} on ports 465 (SSL) and 587 (STARTTLS).")
        ttk.Label(body, textvariable=status_var, style="Muted.TLabel", wraplength=S(440), justify=tk.LEFT).pack(
            anchor="w", fill=tk.X
        )

        buttons = ttk.Frame(body)
        buttons.pack(fill=tk.X, side=tk.BOTTOM, pady=(S(14), 0))
        state = {"busy": False}

        def finish(password: str, results: dict, err_details: list) -> None:
            state["busy"] = False
            if not win.winfo_exists():
                return
            run_btn.configure(state=tk.NORMAL)
            if any(results.values()):
                self.setting_vars[password_key].set(password)
                _WORKING_SMTP_STRATEGY.clear()
                self._sync_config_from_ui()
                summary_lines = [
                    f"Account: {current_email}",
                    f"Port 465 (SSL): {'SUCCESS' if results.get(465) else 'FAILED'}",
                    f"Port 587 (STARTTLS): {'SUCCESS' if results.get(587) else 'FAILED'}",
                    "",
                    "✅ Password verified and saved.",
                ]
                self._log("\n=== SMTP Test & Save ===\n" + "\n".join(summary_lines))
                messagebox.showinfo("Password saved", "\n".join(summary_lines), parent=win)
                password_var.set("")
                win.destroy()
            else:
                fail_msg = (
                    f"{smtp_host} rejected or could not complete login for {current_email} "
                    "on both Port 465 and Port 587.\n\n" + "\n".join(err_details)
                )
                status_var.set("Login failed — see details.")
                self._log("\n=== SMTP Test Failed ===\n" + fail_msg)
                messagebox.showerror("Authentication failed", fail_msg, parent=win)
                entry.focus_set()

        def submit(_event=None):
            if state["busy"]:
                return
            password = "".join(password_var.get().split()).strip("\"'")
            if not password or (is_gmail and len(password) != 16):
                messagebox.showerror(
                    "Check app password",
                    f"Received {len(password)} characters after removing spaces.\n\n"
                    + ("Expected exactly 16 characters. " if is_gmail else "")
                    + "Paste only the generated app password, without quotation marks.",
                    parent=win,
                )
                entry.focus_set()
                return

            state["busy"] = True
            run_btn.configure(state=tk.DISABLED)
            status_var.set(f"Testing {smtp_host} on ports 465 and 587…")

            def worker():
                results = {}
                err_details = []
                for port in (465, 587):
                    try:
                        srv = _connect_and_authenticate_single_port(
                            smtp_host=smtp_host,
                            port=port,
                            sender_email=current_email,
                            password=password,
                            use_verified_ssl=True,
                            log_fn=self._log,
                        )
                        try:
                            srv.quit()
                        except Exception:
                            pass
                        results[port] = True
                    except smtplib.SMTPAuthenticationError as auth_err:
                        results[port] = False
                        err_details.append(
                            f"Port {port}: SMTP {auth_err.smtp_code} — {_response_text(auth_err.smtp_error)}"
                        )
                    except Exception as exc:
                        results[port] = False
                        err_details.append(f"Port {port}: {type(exc).__name__}: {exc}")
                self.root.after(0, lambda: finish(password, results, err_details))

            threading.Thread(target=worker, daemon=True).start()

        def cancel():
            password_var.set("")
            win.destroy()

        run_btn = ttk.Button(buttons, text="Test & save", style="Accent.TButton", command=submit)
        run_btn.pack(side=tk.RIGHT)
        ttk.Button(buttons, text="Cancel", style="CardGhost.TButton", command=cancel).pack(
            side=tk.RIGHT, padx=(0, S(8))
        )

        win.bind("<Return>", submit)
        win.bind("<Escape>", lambda _e: cancel())
        win.protocol("WM_DELETE_WINDOW", cancel)
        win.after(100, entry.focus_set)

    def _test_smtp_connections(self) -> None:
        _WORKING_SMTP_STRATEGY.clear()
        self._sync_config_from_ui()
        accounts_map = self._get_accounts_map()
        seen_emails = set()
        configured = []
        for lbl, (em, pw) in accounts_map.items():
            if em and pw and em.lower() not in seen_emails:
                seen_emails.add(em.lower())
                configured.append((lbl, em, pw))

        if not configured:
            messagebox.showwarning(
                "No Email Configured",
                "Please enter at least one sender email address and its 16-character App Password first "
                "(or use 'Set & test' under AI & Settings → Sender accounts).",
            )
            return

        def _run_test():
            results = []
            for lbl, em, pw in configured:
                clean_pw = _clean_16char_app_password(
                    pw, is_gmail=em.lower().endswith(("@gmail.com", "@googlemail.com"))
                )
                port_statuses = []
                any_ok = False
                last_err = ""
                for port in (465, 587):
                    try:
                        srv = _connect_and_authenticate_single_port(
                            smtp_host="smtp.gmail.com"
                            if em.lower().endswith(("@gmail.com", "@googlemail.com"))
                            else (self.config["smtp_server"] or "smtp.gmail.com"),
                            port=port,
                            sender_email=em,
                            password=clean_pw,
                            use_verified_ssl=True,
                            log_fn=self._log,
                        )
                        try:
                            srv.quit()
                        except Exception:
                            pass
                        port_statuses.append(f"Port {port}: SUCCESS")
                        any_ok = True
                    except smtplib.SMTPAuthenticationError as auth_err:
                        port_statuses.append(f"Port {port}: FAILED (SMTP {auth_err.smtp_code})")
                        last_err = _response_text(auth_err.smtp_error)
                    except Exception as exc:
                        port_statuses.append(f"Port {port}: FAILED ({type(exc).__name__})")
                        last_err = str(exc)

                if any_ok:
                    results.append(
                        f"✅ {lbl} ({len(clean_pw)} chars):\n   " + " | ".join(port_statuses)
                    )
                else:
                    results.append(
                        f"❌ {lbl} ({len(clean_pw)} chars):\n   "
                        + " | ".join(port_statuses)
                        + (f"\n   Server response: {last_err}" if last_err else "")
                    )

            summary = "\n\n".join(results)
            self._log("\n=== SMTP Connection Test (Port 465 SSL & Port 587 STARTTLS) ===\n" + summary)
            self.root.after(
                0, lambda: messagebox.showinfo("SMTP Connection Test", summary)
            )

        threading.Thread(target=_run_test, daemon=True).start()

    def _send_real_test_email(self) -> None:
        """Send a real test email to the sender's own address to verify end-to-end delivery."""
        self._sync_config_from_ui()
        accounts_map = self._get_accounts_map()
        seen_emails = set()
        configured = []
        for lbl, (em, pw) in accounts_map.items():
            if em and pw and em.lower() not in seen_emails:
                seen_emails.add(em.lower())
                configured.append((lbl, em, pw))

        if not configured:
            messagebox.showwarning(
                "No Email Configured",
                "Please configure at least one email address and its App Password under AI & Settings first.",
            )
            return

        def _run_send():
            results = []
            for lbl, em, pw in configured:
                t0 = time.perf_counter()
                try:
                    msg_id = send_email_with_attachment(
                        smtp_server=self.config["smtp_server"],
                        smtp_port=int(self.config["smtp_port"] or 587),
                        sender_email=em,
                        sender_password=pw,
                        recipient_email=em,
                        subject=f"SMTP Delivery Test — {em}",
                        body=(
                            f"Hi,\n\n"
                            f"This is a live test email sent from your MedhAI application "
                            f"using {em}.\n\n"
                            f"Your SMTP configuration and App Password are working properly!"
                        ),
                        attachment_path="",
                        log_fn=self._log,
                        allow_insecure_tls=bool(self.config.get("allow_insecure_smtp_tls")),
                    )
                    dt = time.perf_counter() - t0
                    results.append(
                        f"✅ {lbl}: Sent real test email to {em} in {dt:.1f}s!\n   Message-ID: {msg_id}"
                    )
                except Exception as exc:
                    results.append(f"❌ {lbl}: {exc}")

            summary = "\n\n".join(results)
            self._log("\n=== Live Test Email Send ===\n" + summary)
            self.root.after(
                0, lambda: messagebox.showinfo("Live Test Email Results", summary)
            )

        threading.Thread(target=_run_send, daemon=True).start()

    def _browse_resume(self, target_var: tk.StringVar, config_key: str) -> None:
        prev_cwd = os.getcwd()
        try:
            file_path = filedialog.askopenfilename(
                title="Select Default Resume",
                filetypes=[
                    ("Resume Files", "*.docx *.pdf *.txt"),
                    ("Word Documents (Best for Strict Updates)", "*.docx"),
                    ("PDF Files", "*.pdf"),
                    ("Text Files", "*.txt"),
                    ("All Files", "*.*"),
                ],
            )
        finally:
            try:
                os.chdir(prev_cwd)
            except Exception:
                pass

        if file_path:
            target_var.set(file_path)
            self.config[config_key] = file_path
            save_config(self.config)
            self._refresh_history_table(force_rescan=True)
            self._log(f"Saved default resume for {config_key}: {file_path}")

    def _sync_config_from_ui(self) -> None:
        email_for_password = {
            "c2c_sender_app_password": "c2c_sender_email",
            "w2_sender_app_password": "w2_sender_email",
        }
        for key, var in self.setting_vars.items():
            if "password" in key.lower():
                em_key = email_for_password.get(key, "")
                em_val = self.setting_vars[em_key].get() if em_key in self.setting_vars else ""
                # Only apply Gmail-specific 16-character healing to Gmail accounts; other
                # providers' passwords must be kept exactly as entered.
                raw_v = _clean_16char_app_password(var.get(), is_gmail=_is_gmail_address(em_val))
            else:
                raw_v = "".join(var.get().split()).strip("\"'")
            if var.get() != raw_v:
                var.set(raw_v)
            self.config[key] = raw_v

        # Remove duplicate entries from extra_gmail_accounts that match C2C or W2 so stale passwords never linger
        c2c_em = self.config.get("c2c_sender_email", "").strip().lower()
        c2c_pw = self.config.get("c2c_sender_app_password", "").strip()
        w2_em = self.config.get("w2_sender_email", "").strip().lower()
        w2_pw = self.config.get("w2_sender_app_password", "").strip()
        deduped_extras = []
        for item in self.config.get("extra_gmail_accounts", []):
            em = "".join(str(item.get("email") or "").split()).strip("\"'")
            pw = _clean_16char_app_password(item.get("app_password") or "", is_gmail=_is_gmail_address(em))
            if not em:
                continue
            em_low = em.lower()
            if c2c_em and em_low == c2c_em:
                if not c2c_pw and pw:
                    self.config["c2c_sender_app_password"] = pw
                    self.setting_vars["c2c_sender_app_password"].set(pw)
                continue
            if w2_em and em_low == w2_em:
                if not w2_pw and pw:
                    self.config["w2_sender_app_password"] = pw
                    self.setting_vars["w2_sender_app_password"].set(pw)
                continue
            deduped_extras.append({"email": em, "app_password": pw})
        self.config["extra_gmail_accounts"] = deduped_extras

        prov = self.provider_var.get()
        mod = self.model_var.get().strip()
        key_val = self.provider_api_key_var.get().strip()

        self.config["ai_provider"] = prov
        self.config.setdefault("provider_api_keys", {})[prov] = key_val
        if mod:
            self.config.setdefault("provider_models", {})[prov] = mod
        if prov == "Google Gemini":
            self.config["gemini_api_key"] = key_val
            if mod:
                self.config["gemini_model"] = mod

        self.config["custom_ai_base_url"] = self.custom_url_var.get().strip()
        self.config["cross_provider_fallback"] = self.cross_fallback_var.get()
        self.config["smtp_server"] = self.smtp_server_var.get().strip() or "smtp.gmail.com"
        port = _safe_int(self.smtp_port_var.get(), 587)
        self.config["smtp_port"] = port if 0 < port < 65536 else 587
        self.config["batch_delay_seconds"] = max(0.0, _safe_float(self.batch_delay_var.get(), 2.0))
        self.smtp_port_var.set(str(self.config["smtp_port"]))
        self.batch_delay_var.set(f"{self.config['batch_delay_seconds']:g}")
        self.config["allow_insecure_smtp_tls"] = bool(self.allow_insecure_tls_var.get())

        self.config["c2c_resume_path"] = self.c2c_resume_var.get().strip()
        self.config["w2_resume_path"] = self.w2_resume_var.get().strip()
        self.config["tailor_c2c_resume"] = self.tailor_c2c_var.get()
        self.config["tailor_w2_resume"] = self.tailor_w2_var.get()
        self.config["convert_c2c_pdf"] = self.convert_c2c_pdf_var.get()
        self.config["convert_w2_pdf"] = self.convert_w2_pdf_var.get()
        self.config["append_c2c_sig"] = self.append_c2c_sig_var.get()
        self.config["append_w2_sig"] = self.append_w2_sig_var.get()
        self.config["c2c_signature"] = self.c2c_sig_text.get("1.0", tk.END).strip()
        self.config["w2_signature"] = self.w2_sig_text.get("1.0", tk.END).strip()
        self.config["followup_template"] = self.followup_text.get("1.0", tk.END).strip()
        self.config["gem_instructions"] = self.gem_text.get("1.0", tk.END).strip()
        self.config["resume_tailor_instructions"] = self.tailor_text.get("1.0", tk.END).strip()
        self.config["dry_run"] = self.dry_run_var.get()
        self.config["review_before_send"] = self.review_popup_var.get()
        self.config["duplicate_guard"] = self.dup_guard_var.get()
        self.config["prompt_version"] = 5
        save_config(self.config)
        self._refresh_sender_dropdowns()
        self._update_pw_length_badges()
        self._update_sidebar_status()

    def _save_all_settings(self) -> None:
        _WORKING_SMTP_STRATEGY.clear()
        self._sync_config_from_ui()
        self._refresh_history_table(force_rescan=True)
        messagebox.showinfo("Settings Saved", f"Configuration saved to {CONFIG_PATH}")

    def _clear_jds(self) -> None:
        self.c2c_jd_text.delete("1.0", tk.END)
        self.w2_jd_text.delete("1.0", tk.END)
        self.c2c_note_var.set("")
        self.w2_note_var.set("")

    def _log(self, message: str) -> None:
        def _append():
            tag = self._classify_log_tag(message)
            self.log_box.configure(state=tk.NORMAL)
            self.log_box.insert(tk.END, message + "\n", tag)
            self.log_box.see(tk.END)
            self.log_box.configure(state=tk.DISABLED)

            if self._popout_log_box is not None and self._popout_log_box.winfo_exists():
                self._popout_log_box.configure(state=tk.NORMAL)
                self._popout_log_box.insert(tk.END, message + "\n", tag)
                self._popout_log_box.see(tk.END)
                self._popout_log_box.configure(state=tk.DISABLED)

        self.root.after(0, _append)

    def _set_step_status(self, step_text: str) -> None:
        self._current_step_text = step_text

    def _tick_timer(self) -> None:
        if not self._is_running:
            return
        elapsed = time.perf_counter() - self._run_start_time
        self.big_timer_var.set(f"{elapsed:04.1f}s")
        self.status_label_var.set(self._current_step_text)
        self.root.after(150, self._tick_timer)

    def _on_cancel(self) -> None:
        self._cancel_requested = True
        self._log("🛑 Stop requested — finishing current network call and halting...")
        self._current_step_text = "Stopping after the current step…"
        self.status_label_var.set(self._current_step_text)

    def _ask_yes_no_main_thread(self, title: str, prompt: str) -> bool:
        result_holder = {"ans": False}
        done_event = threading.Event()

        def _show():
            result_holder["ans"] = messagebox.askyesno(title, prompt, parent=self.root)
            done_event.set()

        self.root.after(0, _show)
        done_event.wait()
        return result_holder["ans"]

    def _show_quick_edit_popup_main_thread(
        self,
        emp_type: str,
        sender_email: str,
        recipient_email: str,
        subject: str,
        body: str,
        attachment_path: str,
        applied_edits: list[dict],
    ) -> dict | None:
        result_holder = {"data": None}
        done_event = threading.Event()

        def _open_modal():
            dry = bool(self.config.get("dry_run"))
            win = self._themed_toplevel(f"Review email — {emp_type}", 860, 760, modal=True)
            frm = ttk.Frame(win, style="App.TFrame", padding=S(20))
            frm.pack(fill=tk.BOTH, expand=True)

            ttk.Label(frm, text="Review before sending", style="PageTitle.TLabel").pack(anchor="w")
            ttk.Label(
                frm,
                text=f"{emp_type}   ·   From {sender_email or '(not configured)'}   ·   "
                f"{os.path.basename(attachment_path)} ({len(applied_edits)} resume edit(s))",
                style="PageSub.TLabel",
            ).pack(anchor="w", pady=(S(4), S(14)))

            btn_bar = ttk.Frame(frm, style="App.TFrame")
            btn_bar.pack(side=tk.BOTTOM, fill=tk.X, pady=(S(14), 0))

            card = make_card(frm)
            card.pack(fill=tk.BOTH, expand=True)
            b = card.body
            b.columnconfigure(1, weight=1)

            ttk.Label(b, text="To", style="Field.TLabel").grid(row=0, column=0, sticky="w", padx=(0, S(14)), pady=S(5))
            rec_var = tk.StringVar(value=recipient_email)
            ttk.Entry(b, textvariable=rec_var).grid(row=0, column=1, sticky="ew", pady=S(5))
            ttk.Label(b, text="Subject", style="Field.TLabel").grid(
                row=1, column=0, sticky="w", padx=(0, S(14)), pady=S(5)
            )
            sub_var = tk.StringVar(value=subject)
            ttk.Entry(b, textvariable=sub_var).grid(row=1, column=1, sticky="ew", pady=S(5))

            ttk.Label(b, text="Message", style="Field.TLabel").grid(row=2, column=0, columnspan=2, sticky="w", pady=(S(10), S(4)))
            body_box = ModernText(b, height=14)
            body_box.grid(row=3, column=0, columnspan=2, sticky="nsew")
            body_box.text.insert("1.0", body)
            b.rowconfigure(3, weight=3)

            if applied_edits:
                ttk.Label(b, text=f"Resume changes ({len(applied_edits)})", style="Field.TLabel").grid(
                    row=4, column=0, columnspan=2, sticky="w", pady=(S(12), S(4))
                )
                edits_box = ModernText(b, height=5, font=FONTS["mono_small"])
                edits_box.grid(row=5, column=0, columnspan=2, sticky="nsew")
                lines = []
                for i, e in enumerate(applied_edits, 1):
                    lines.append(f"{i}. [{e.get('action', 'EDIT')}] {e.get('replacement_text', '')}")
                edits_box.text.insert("1.0", "\n".join(lines))
                edits_box.text.configure(state=tk.DISABLED)
                b.rowconfigure(5, weight=1)

            def _approve():
                result_holder["data"] = {
                    "recipient_email": rec_var.get().strip(),
                    "subject": sub_var.get().strip(),
                    "body": body_box.text.get("1.0", tk.END).strip(),
                }
                win.destroy()
                done_event.set()

            def _skip():
                result_holder["data"] = None
                win.destroy()
                done_event.set()

            win.protocol("WM_DELETE_WINDOW", _skip)
            ttk.Button(btn_bar, text="Skip this JD", style="Ghost.TButton", command=_skip).pack(side=tk.LEFT)
            ttk.Button(
                btn_bar,
                text="Approve" if dry else "Approve & send",
                style="Accent.TButton",
                command=_approve,
            ).pack(side=tk.RIGHT)

        self.root.after(0, _open_modal)
        done_event.wait()
        return result_holder["data"]

    def _on_submit(self) -> None:
        self._sync_config_from_ui()

        c2c_raw = self.c2c_jd_text.get("1.0", tk.END).strip()
        w2_raw = self.w2_jd_text.get("1.0", tk.END).strip()

        c2c_jds = split_batch_jds(c2c_raw)
        w2_jds = split_batch_jds(w2_raw)

        if not c2c_jds and not w2_jds:
            messagebox.showwarning(
                "No JD Provided",
                "Please paste at least one Job Description into Input 1 (C2C) or Input 2 (W2/Full-Time).",
            )
            return

        if c2c_jds and (
            not self.config["c2c_resume_path"]
            or not os.path.isfile(self.config["c2c_resume_path"])
        ):
            messagebox.showerror(
                "Missing C2C Resume",
                "Please select a valid Default C2C Resume file in Input 1.",
            )
            return

        if w2_jds and (
            not self.config["w2_resume_path"]
            or not os.path.isfile(self.config["w2_resume_path"])
        ):
            messagebox.showerror(
                "Missing W2 Resume",
                "Please select a valid Default W2 / Full-Time Resume file in Input 2.",
            )
            return

        tasks = []
        if c2c_jds:
            c2c_sender_email, c2c_sender_pass = self._resolve_sender_credentials(
                self.c2c_sender_choice_var.get(), "C2C"
            )
            for idx, jd_item in enumerate(c2c_jds, 1):
                tasks.append(
                    {
                        "emp_type": f"C2C #{idx}" if len(c2c_jds) > 1 else "C2C (Corp-to-Corp)",
                        "jd_text": jd_item,
                        "resume_path": self.config["c2c_resume_path"],
                        "should_tailor": self.tailor_c2c_var.get(),
                        "convert_pdf": self.convert_c2c_pdf_var.get(),
                        "signature_block": (
                            self.config["c2c_signature"]
                            if self.append_c2c_sig_var.get()
                            else ""
                        ),
                        "custom_note": self.c2c_note_var.get().strip(),
                        "sender_email": c2c_sender_email,
                        "sender_password": c2c_sender_pass,
                    }
                )
        if w2_jds:
            w2_sender_email, w2_sender_pass = self._resolve_sender_credentials(
                self.w2_sender_choice_var.get(), "W2"
            )
            for idx, jd_item in enumerate(w2_jds, 1):
                tasks.append(
                    {
                        "emp_type": f"W2/FT #{idx}" if len(w2_jds) > 1 else "W2 / Full-Time",
                        "jd_text": jd_item,
                        "resume_path": self.config["w2_resume_path"],
                        "should_tailor": self.tailor_w2_var.get(),
                        "convert_pdf": self.convert_w2_pdf_var.get(),
                        "signature_block": (
                            self.config["w2_signature"]
                            if self.append_w2_sig_var.get()
                            else ""
                        ),
                        "custom_note": self.w2_note_var.get().strip(),
                        "sender_email": w2_sender_email,
                        "sender_password": w2_sender_pass,
                    }
                )

        self._cancel_requested = False
        self._is_running = True
        self._run_start_time = time.perf_counter()
        self.submit_btn.configure(state=tk.DISABLED)
        self.cancel_btn.configure(state=tk.NORMAL)
        self.progress_bar.configure(mode="indeterminate")
        self.progress_bar.start(12)
        self._tick_timer()

        threading.Thread(target=self._process_tasks_streaming, args=(tasks,), daemon=True).start()

    def _prepare_task(self, idx: int, total_tasks: int, task: dict, tlog: "_TaskLog") -> dict:
        """Steps 1-3 for one JD (resume read, AI call, resume edits, PDF). Runs ahead in the background."""
        task_t0 = time.perf_counter()
        emp_type = task["emp_type"]
        jd_text = task["jd_text"]
        resume_path = task["resume_path"]
        should_tailor = task["should_tailor"]
        convert_pdf = task["convert_pdf"]
        custom_note = task["custom_note"]
        sender_email = task["sender_email"]
        signature_block = task["signature_block"]
        active_prov = self.config.get("ai_provider", "Google Gemini")
        active_mod = self.config.get("provider_models", {}).get(active_prov, "")

        # Step 1: Fast Resume Read & Regex Email Scan
        tlog.status(
            f"[{idx}/{total_tasks}] {emp_type}: Step 1/4 — Reading resume & extracting email"
        )
        plain_res, _ = get_cached_resume_data(resume_path)
        true_yrs = detect_resume_true_years(plain_res)
        regex_emails = extract_emails_regex(jd_text, sender_email=sender_email)
        tlog.log(
            f"  • [{time.perf_counter() - task_t0:.1f}s] Step 1/4: Resume loaded "
            f"(Locked Experience: {true_yrs or 'preserved'} yrs). "
            f"Regex email(s): {', '.join(regex_emails) if regex_emails else 'will extract via AI'}"
        )

        if self._cancel_requested:
            raise _TaskCancelled()

        # Step 2: Universal Single-Shot AI Call with Auto-Failover
        tlog.status(
            f"[{idx}/{total_tasks}] {emp_type}: Step 2/4 — Calling {active_prov} ({active_mod})"
        )
        tlog.log(
            f"  • [{time.perf_counter() - task_t0:.1f}s] Step 2/4: Calling {active_prov} ({active_mod})..."
        )
        ai_out = process_jd_single_shot_ai(
            config=self.config,
            employment_type=emp_type,
            jd_text=jd_text,
            resume_path=resume_path,
            should_tailor=should_tailor,
            custom_note=custom_note,
            signature_block=signature_block,
            log_fn=tlog.log,
        )
        tlog.log(
            f"  • [{time.perf_counter() - task_t0:.1f}s] Step 2/4: "
            f"[{ai_out['provider_used']} -> {ai_out['model_used']}] generated email & skill plan!"
        )

        if self._cancel_requested:
            raise _TaskCancelled()

        # Step 3: Apply 80%+ JD Skill Additions & Updates + Optional PDF Export
        attachment_to_send = resume_path
        applied_edits = []
        if (should_tailor or custom_note) and ai_out.get("edits"):
            tlog.status(
                f"[{idx}/{total_tasks}] {emp_type}: Step 3/4 — Applying format-locked skill additions & updates"
            )
            attachment_to_send, applied_edits = apply_surgical_edits_to_resume_copy(
                source_resume_path=resume_path,
                employment_type=emp_type,
                edits=ai_out["edits"],
            )
            if applied_edits:
                added_cnt = sum(
                    1 for e in applied_edits if "ADDED" in e.get("action", "")
                )
                upd_cnt = len(applied_edits) - added_cnt
                tlog.log(
                    f"  • [{time.perf_counter() - task_t0:.1f}s] Step 3/4: Applied {len(applied_edits)} skill/point change(s) "
                    f"({added_cnt} new bullet(s) added, {upd_cnt} skill/point line(s) updated — Experience & Format Locked):"
                )
                for e_idx, edit in enumerate(applied_edits, 1):
                    tag = edit.get("action", "EDIT")
                    tlog.log(
                        f"      [{e_idx}] [{tag}] '{edit['original_text']}'\n"
                        f"          -> '{edit['replacement_text']}'"
                    )

        if convert_pdf and attachment_to_send.lower().endswith(".docx"):
            tlog.status(
                f"[{idx}/{total_tasks}] {emp_type}: Step 3/4 — Converting .docx to .pdf"
            )
            with _PDF_CONVERT_LOCK:  # Word/LibreOffice must not run two conversions at once
                attachment_to_send = convert_docx_to_pdf_fast(attachment_to_send)

        return {
            "task_t0": task_t0,
            "regex_emails": regex_emails,
            "ai_out": ai_out,
            "attachment_to_send": attachment_to_send,
            "applied_edits": applied_edits,
        }

    def _process_tasks_streaming(self, tasks: list[dict]) -> None:
        batch_start = time.perf_counter()
        total_tasks = len(tasks)
        delay_sec = float(self.config.get("batch_delay_seconds") or 0)
        active_prov = self.config.get("ai_provider", "Google Gemini")
        active_mod = self.config.get("provider_models", {}).get(active_prov, "")
        all_pws = self._get_all_configured_passwords()
        allow_insecure_tls = bool(self.config.get("allow_insecure_smtp_tls"))
        counts = {"sent": 0, "preview": 0, "failed": 0}
        smtp_pool = SmtpConnectionPool()
        # Upcoming JDs are prepared (AI + resume edits) in the background while the current one
        # is reviewed / sent / waits out the batch delay. Emails still go out one at a time, in order.
        prep_pool = ThreadPoolExecutor(max_workers=PREFETCH_WORKERS, thread_name_prefix="medhai-prep")
        loggers = [_TaskLog(self) for _ in tasks]
        futures = [
            prep_pool.submit(self._prepare_task, i + 1, total_tasks, task, loggers[i])
            for i, task in enumerate(tasks)
        ]

        try:
            self._log("=" * 78)
            self._log(
                f"⚡ Starting {total_tasks} application(s) via [{active_prov} -> {active_mod}] "
                "(Skills & Points Only — Experience & Format Locked)..."
            )

            for idx, task in enumerate(tasks, 1):
                if self._cancel_requested:
                    self._log("🛑 Stopped by user.")
                    break

                emp_type = task["emp_type"]
                jd_text = task["jd_text"]
                sender_email = task["sender_email"]
                sender_password = task["sender_password"]

                self._log("-" * 78)
                self._log(
                    f"▶ [{idx}/{total_tasks}] Processing [{emp_type}] (From: {sender_email or 'Not Set'})..."
                )
                loggers[idx - 1].go_live()

                try:
                    prep = futures[idx - 1].result()
                    task_t0 = prep["task_t0"]
                    regex_emails = prep["regex_emails"]
                    ai_out = prep["ai_out"]
                    attachment_to_send = prep["attachment_to_send"]
                    applied_edits = prep["applied_edits"]

                    if self._cancel_requested:
                        break

                    recipient_email = (
                        regex_emails[0]
                        if regex_emails
                        else ai_out.get("recipient_email", "")
                    )
                    if not recipient_email or "@" not in recipient_email:
                        self._log(
                            f"  ❌ ERROR: No valid recruiter email found in [{emp_type}] JD."
                        )
                        continue

                    subject = ai_out["subject"]
                    body = ai_out["body"]

                    # Duplicate Recruiter Guard
                    if self.config.get("duplicate_guard"):
                        prev = find_previous_submission(recipient_email, self.config)
                        if prev:
                            proceed = self._ask_yes_no_main_thread(
                                "Duplicate Recruiter Email Detected",
                                f"You already emailed {recipient_email} on {prev.get('timestamp')}\n"
                                f"Subject: {prev.get('subject')}\n\n"
                                "Do you still want to send this email?",
                            )
                            if not proceed:
                                self._log(
                                    f"  ⏭ Skipped duplicate recipient: {recipient_email}"
                                )
                                continue

                    # Optional Quick Edit Popup Before Sending
                    if self.config.get("review_before_send"):
                        edited = self._show_quick_edit_popup_main_thread(
                            emp_type=emp_type,
                            sender_email=sender_email,
                            recipient_email=recipient_email,
                            subject=subject,
                            body=body,
                            attachment_path=attachment_to_send,
                            applied_edits=applied_edits,
                        )
                        if edited is None:
                            self._log(f"  ⏭ Skipped [{emp_type}] via Quick Edit popup.")
                            continue
                        recipient_email = edited["recipient_email"]
                        subject = edited["subject"]
                        body = edited["body"]

                    self._log(f"  • From Email : {sender_email or '(Not Configured)'}")
                    self._log(f"  • To Email   : {recipient_email}")
                    self._log(f"  • Attachment : {os.path.basename(attachment_to_send)}")
                    self._log(f"  • Subject    : {subject}")
                    self._log(f"  • Body:\n{body}\n")

                    # Step 4: Send via Direct SMTP (and log to CSV History with preserved JD text)
                    if self.config.get("dry_run"):
                        self._log(
                            f"  ✅ [{time.perf_counter() - task_t0:.1f}s] [DRY RUN] Ready (not sent): {sender_email} -> {recipient_email}"
                        )
                        append_sent_history(
                            {
                                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                                "emp_type": f"{emp_type} [DRY RUN]",
                                "sender_email": sender_email or _default_sender_for_emp_type(emp_type, self.config),
                                "recipient_email": recipient_email,
                                "subject": subject,
                                "attachment_name": os.path.basename(attachment_to_send),
                                "edits_count": str(len(applied_edits)),
                                "message_id": "",
                                "jd_text": jd_text,
                            },
                            self.config,
                        )
                        counts["preview"] += 1
                        self.root.after(0, self._refresh_history_table)
                    else:
                        if not sender_email or not sender_password:
                            raise ValueError(
                                f"Sender Email or App Password for [{emp_type}] is missing under AI & Settings."
                            )
                        self._set_step_status(
                            f"[{idx}/{total_tasks}] {emp_type}: Step 4/4 — Sending email to {recipient_email}"
                        )
                        send_t0 = time.perf_counter()
                        msg_id = send_email_with_attachment(
                            smtp_server=self.config["smtp_server"],
                            smtp_port=int(self.config["smtp_port"] or 587),
                            sender_email=sender_email,
                            sender_password=sender_password,
                            recipient_email=recipient_email,
                            subject=subject,
                            body=body,
                            attachment_path=attachment_to_send,
                            log_fn=self._log,
                            fallback_passwords=all_pws,
                            on_password_healed=self._heal_password_for_email,
                            allow_insecure_tls=allow_insecure_tls,
                            smtp_pool=smtp_pool,
                        )
                        counts["sent"] += 1
                        send_dt = time.perf_counter() - send_t0
                        total_task_dt = time.perf_counter() - task_t0
                        self._log(
                            f"  ✅ Sent [{emp_type}] email to {recipient_email} in {send_dt:.1f}s "
                            f"(Total JD time: {total_task_dt:.1f}s)!"
                        )

                        append_sent_history(
                            {
                                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                                "emp_type": emp_type,
                                "sender_email": sender_email,
                                "recipient_email": recipient_email,
                                "subject": subject,
                                "attachment_name": os.path.basename(attachment_to_send),
                                "edits_count": str(len(applied_edits)),
                                "message_id": msg_id,
                                "jd_text": jd_text,
                            },
                            self.config,
                        )
                        self.root.after(0, self._refresh_history_table)

                        if idx < total_tasks and delay_sec > 0 and not self._cancel_requested:
                            self._set_step_status(
                                f"Waiting {delay_sec:.0f}s before next JD..."
                            )
                            wait_until = time.perf_counter() + delay_sec
                            while time.perf_counter() < wait_until and not self._cancel_requested:
                                time.sleep(0.1)

                except _TaskCancelled:
                    break
                except Exception as task_exc:
                    counts["failed"] += 1
                    self._log(f"  ❌ Error on [{emp_type}]: {task_exc}")
                    continue

            total_dt = time.perf_counter() - batch_start
            summary = f"{counts['sent']} sent · {counts['preview']} previewed · {counts['failed']} failed"
            if self._cancel_requested:
                self._log(f"🛑 Stopped after {total_dt:.1f}s ({summary}).")
                final_status = f"Stopped — {summary}"
            else:
                self._log(f"🏁 Finished {total_tasks} task(s) in {total_dt:.1f}s ({summary}).")
                final_status = f"Done in {total_dt:.1f}s — {summary}"
            self.root.after(
                0,
                lambda: (
                    self.big_timer_var.set(f"{total_dt:04.1f}s"),
                    self.status_label_var.set(final_status),
                ),
            )

        except Exception as exc:
            self._log(f"❌ Error: {exc}")
            self.root.after(
                0, lambda: self.status_label_var.set("Error — see the log below")
            )
        finally:
            prep_pool.shutdown(wait=False, cancel_futures=True)
            smtp_pool.close_all()
            self._is_running = False
            self.root.after(0, self._reset_action_buttons)

    def _reset_action_buttons(self) -> None:
        self.progress_bar.stop()
        self.progress_bar.configure(mode="determinate", value=0)
        self.submit_btn.configure(state=tk.NORMAL)
        self.cancel_btn.configure(state=tk.DISABLED)

    def _send_selected_followups(self) -> None:
        self._sync_config_from_ui()
        selected_ids = self.history_tree.selection()
        if not selected_ids:
            messagebox.showwarning(
                "No Application Selected",
                "Please select one or more sent applications in the table first.",
            )
            return

        chosen_rows = [self._history_rows_cache[int(iid)] for iid in selected_ids]
        # Dry-run rows were never actually emailed, so there is nothing to follow up on.
        selected_rows = [
            r for r in chosen_rows if "DRY RUN" not in (r.get("emp_type") or "").upper()
        ]
        skipped_dry = len(chosen_rows) - len(selected_rows)
        if not selected_rows:
            messagebox.showwarning(
                "Only previews selected",
                "The selected row(s) are dry-run previews that were never sent, so there is nothing to follow up on.",
            )
            return
        confirm_msg = f"Send {len(selected_rows)} follow-up email(s) now?"
        if skipped_dry:
            confirm_msg += f"\n\n{skipped_dry} dry-run preview row(s) will be skipped."
        if not messagebox.askyesno("Send follow-ups", confirm_msg):
            return
        template = self.config.get("followup_template", DEFAULT_FOLLOWUP_TEMPLATE)
        override_choice = self.fu_sender_choice_var.get().strip()
        all_pws = self._get_all_configured_passwords()

        self.followup_btn.configure(state=tk.DISABLED)

        def _run_followups():
            sent_count = 0
            smtp_pool = SmtpConnectionPool()
            try:
                for row in selected_rows:
                    row_sender = (row.get("sender_email") or "").strip()
                    recipient_email = (row.get("recipient_email") or "").strip()
                    orig_subject = (row.get("subject") or "").strip()
                    sent_date = (row.get("timestamp") or "").split(" ")[0]
                    msg_id = (row.get("message_id") or "").strip()
                    emp_type = row.get("emp_type", "C2C")

                    pref_key = (
                        override_choice
                        if not override_choice.startswith("Auto")
                        else row_sender
                    )
                    sender_email, sender_pass = self._resolve_sender_credentials(
                        pref_key, emp_type
                    )

                    if not sender_email or not sender_pass:
                        self._log(
                            f"❌ Cannot follow up to {recipient_email}: please enter a sender email and "
                            "App Password under AI & Settings and click Save."
                        )
                        continue

                    sig = (
                        self.config["c2c_signature"]
                        if "C2C" in emp_type.upper()
                        else self.config["w2_signature"]
                    )
                    fu_subject = (
                        orig_subject
                        if orig_subject.lower().startswith("re:")
                        else f"Re: {orig_subject}"
                    )
                    fu_body = (
                        template.replace("{subject}", orig_subject)
                        .replace("{date}", sent_date)
                        .replace("{signature}", sig)
                    )

                    send_email_with_attachment(
                        smtp_server=self.config["smtp_server"],
                        smtp_port=int(self.config["smtp_port"] or 587),
                        sender_email=sender_email,
                        sender_password=sender_pass,
                        recipient_email=recipient_email,
                        subject=fu_subject,
                        body=fu_body,
                        attachment_path="",
                        in_reply_to=msg_id,
                        log_fn=self._log,
                        fallback_passwords=all_pws,
                        on_password_healed=self._heal_password_for_email,
                        allow_insecure_tls=bool(self.config.get("allow_insecure_smtp_tls")),
                        smtp_pool=smtp_pool,
                    )
                    sent_count += 1
                    self._log(
                        f"✅ Sent threaded Follow-Up: {sender_email} -> {recipient_email} ({fu_subject})"
                    )
                self.root.after(
                    0,
                    lambda: messagebox.showinfo(
                        "Follow-Ups Complete",
                        f"Successfully sent {sent_count} of {len(selected_rows)} follow-up email(s).",
                    ),
                )
            except Exception as exc:
                self._log(f"❌ Follow-Up Error: {exc}")
            finally:
                smtp_pool.close_all()
                self.root.after(0, lambda: self.followup_btn.configure(state=tk.NORMAL))

        threading.Thread(target=_run_followups, daemon=True).start()


def main() -> None:
    _enable_windows_dpi_awareness()
    root_window = tk.Tk()
    MedhAIApp(root_window)
    root_window.mainloop()


if __name__ == "__main__":
    main()