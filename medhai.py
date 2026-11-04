#!/usr/bin/env python3
"""
MedhAI — Intelligent Career Automation.
Multi-provider AI resume tailoring, personalized recruiter outreach,
batch application workflows, and follow-up tracking (C2C & W2/Full-Time).

Supported AI Providers & Models (Zero Extra SDK Packages Required):
1. Google Gemini:
   gemini-3.8-flash, gemini-3.8-flash-lite, gemini-3-flash-preview, gemini-2.5-flash,
   gemini-2.5-flash-lite, gemini-2.5-pro, gemini-2.0-flash, gemini-2.0-flash-lite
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
- Multi-Folder Local CSV Discovery, Sync & 1-Click Threaded Follow-Ups in Tab 3

Setup Requirements (run in your terminal):
    pip install pypdf python-docx
"""

import copy
import csv
from datetime import datetime
from email.message import EmailMessage
from email.utils import make_msgid
import html
import json
import mimetypes
import os
from pathlib import Path
import re
import shutil
import smtplib
import ssl
import subprocess
import tempfile
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk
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
            "gemini-3.8-flash",
            "gemini-3.8-flash-lite",
            "gemini-3-flash-preview",
            "gemini-2.5-flash",
            "gemini-2.5-flash-lite",
            "gemini-2.5-pro",
            "gemini-2.0-flash",
            "gemini-2.0-flash-lite",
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

    lines = [line for line in raw_text.splitlines() if line.strip()]
    if not lines:
        return []

    rows = []
    try:
        reader = csv.reader(lines)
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
    """Return the active CSV path used for displaying/opening in Tab 3."""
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


def load_sent_history(config: dict | None = None) -> list[dict]:
    """
    Scan all candidate CSV files on disk, merge & deduplicate all application records,
    automatically backfill any blank `sender_email` values, and sync CSV files.
    """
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


def append_sent_history(record: dict, config: dict | None = None) -> None:
    """Append a new application record and synchronize across local CSV files."""
    existing = load_sent_history(config)
    existing.append({k: str(record.get(k, "")) for k in CSV_HEADERS})
    _write_all_history_to_targets(existing, config)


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
    ts = datetime.now().strftime("%H%M%S")
    archive_copy = (
        archive_dir / f"{emp_slug(employment_type)}_{ts}_{os.path.basename(source_resume_path)}"
    )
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

_HTTP_USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) JDAutoMailer/6.0"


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
            url = f"https://generativelanguage.googleapis.com/v1beta/models?key={clean_key}"
            req = urllib.request.Request(url, headers={"User-Agent": _HTTP_USER_AGENT}, method="GET")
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
        raise ValueError(f"API Key for [{provider_label}] is missing in Tab 2 (Settings).")

    # 1. Google Gemini Native REST API
    if p_id == "gemini":
        m_clean = model_id.strip().replace("models/", "")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{m_clean}:generateContent?key={clean_key}"
        )
        payload = {
            "systemInstruction": {"parts": [{"text": system_instruction}]},
            "contents": [{"role": "user", "parts": [{"text": contents}]}],
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
            },
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": _HTTP_USER_AGENT},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            resp_json = json.loads(resp.read().decode("utf-8"))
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
        with urllib.request.urlopen(req, timeout=30) as resp:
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
            with urllib.request.urlopen(req, timeout=30) as resp:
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


def call_universal_ai_with_failover(
    config: dict,
    contents: str,
    system_instruction: str,
    temperature: float = 0.3,
    log_fn=None,
) -> tuple[dict, str, str]:
    """
    Call the user's selected AI Provider & Model with automatic multi-model failover
    within that provider—and optional cross-provider failover if other API keys are configured!
    Returns `(parsed_json_dict, provider_used, model_used)`.
    """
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

    errors = []

    for prov_name in provider_order:
        p_info = AI_PROVIDERS[prov_name]
        p_id = p_info["id"]
        api_key = (config.get("provider_api_keys", {}).get(prov_name) or "").strip()
        if prov_name == "Google Gemini" and not api_key:
            api_key = (config.get("gemini_api_key") or "").strip()

        if p_id != "ollama" and not api_key:
            continue

        preferred_model = (
            config.get("provider_models", {}).get(prov_name)
            or (config.get("gemini_model") if prov_name == "Google Gemini" else "")
            or p_info["default_model"]
        ).strip()

        # Build ordered candidate model list for this provider
        candidate_models = []
        cached_m = _WORKING_PROVIDER_MODEL.get(prov_name)
        if cached_m:
            candidate_models.append(cached_m)
        if preferred_model and preferred_model not in candidate_models:
            candidate_models.append(preferred_model)
        for m in p_info.get("models", []):
            if m not in candidate_models:
                candidate_models.append(m)

        idx = 0
        while idx < len(candidate_models):
            model_id = candidate_models[idx]
            idx += 1
            try:
                raw_text = _call_single_model_rest(
                    provider_label=prov_name,
                    model_id=model_id,
                    api_key=api_key,
                    contents=contents,
                    system_instruction=system_instruction,
                    temperature=temperature,
                    custom_base_url=config.get("custom_ai_base_url", ""),
                )
                parsed = parse_ai_json_response(raw_text)
                _WORKING_PROVIDER_MODEL[prov_name] = model_id
                return parsed, prov_name, model_id

            except urllib.error.HTTPError as http_err:
                code = http_err.code
                try:
                    err_body = http_err.read().decode("utf-8", errors="ignore")
                except Exception:
                    err_body = str(http_err)

                if p_id == "gemini":
                    suggested = re.findall(r"models/([a-zA-Z0-9.\-_]+)", err_body)
                    for sug in suggested:
                        if sug not in candidate_models:
                            candidate_models.insert(idx, sug)

                if _WORKING_PROVIDER_MODEL.get(prov_name) == model_id:
                    _WORKING_PROVIDER_MODEL.pop(prov_name, None)

                if code in (400, 404, 429, 500, 502, 503, 504):
                    reason = "High Demand (503)" if code == 503 else f"HTTP {code}"
                    if log_fn:
                        log_fn(
                            f"  ⚠️ [{prov_name} -> {model_id}] returned {reason} — switching to next backup model..."
                        )
                    errors.append(f"{prov_name} ({model_id}) -> HTTP {code}")
                    continue

                # If 401/403 (invalid API key for this provider), break to next provider if available
                errors.append(f"{prov_name} ({model_id}) -> HTTP {code}: {err_body[:160]}")
                break

            except Exception as exc:
                if _WORKING_PROVIDER_MODEL.get(prov_name) == model_id:
                    _WORKING_PROVIDER_MODEL.pop(prov_name, None)
                if log_fn:
                    log_fn(
                        f"  ⚠️ [{prov_name} -> {model_id}] failed ({exc}) — trying next model..."
                    )
                errors.append(f"{prov_name} ({model_id}) -> {exc}")
                continue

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
):
    """
    Connect and authenticate to SMTP using the exact proven Port 465 (SSL) and Port 587 (STARTTLS)
    handshake from GMAIL-TEST-PASSWORD-WINDOW-V2.
    """
    clean_email = "".join(str(sender_email or "").split()).strip("\"'")
    if not clean_email:
        raise ValueError(
            "Sender email address is empty. Please enter your Sender Email in Tab 2."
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
            f"Click '🔑 Set & Test' next to {clean_email} in Tab 2 to paste your 16-character App Password."
        )

    if is_gmail and len(clean_password) != 16:
        raise ValueError(
            f"App Password for {clean_email} has {len(clean_password)} characters after removing whitespace "
            f"(expected exactly 16 characters). Click '🔑 Set & Test' or '🗑 Clear' in Tab 2 and paste only "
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
                f"Gmail rejected login for {clean_email} on {smtp_host}:{port} "
                f"(SMTP {auth_err.smtp_code}, password length: {len(clean_password)} chars).\n"
                f"Server response: {server_resp}\n\n"
                f"Click '🔑 Set & Test' next to {clean_email} in Tab 2 to paste & verify your 16-character App Password."
            ) from auth_err

        except ssl.SSLError as ssl_err:
            # Fallback for local antivirus SSL inspection if needed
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
                    f"Gmail rejected login for {clean_email} on {smtp_host}:{port} "
                    f"(SMTP {auth_err.smtp_code}, password length: {len(clean_password)} chars).\n"
                    f"Server response: {server_resp}"
                ) from auth_err
            except Exception as exc2:
                errors.append(f"Port {port}: { ssl_err } / { exc2 }")

        except Exception as exc:
            errors.append(f"Port {port}: {type(exc).__name__}: {exc}")

    raise ConnectionError(
        f"Could not connect to {smtp_host} on Port 587 or Port 465.\nDetails:\n  - "
        + "\n  - ".join(errors)
    )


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
) -> str:
    """Send a multipart email (clean Plain-Text + Rich HTML) via direct SMTP and return `Message-ID`."""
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

    server = _open_authenticated_smtp_connection(
        smtp_server=smtp_server.strip() or "smtp.gmail.com",
        preferred_port=int(smtp_port or 587),
        sender_email=clean_sender,
        sender_password=sender_password,
        log_fn=log_fn,
        fallback_passwords=fallback_passwords,
        on_password_healed=on_password_healed,
    )
    try:
        server.send_message(msg)
    finally:
        try:
            server.quit()
        except Exception:
            try:
                server.close()
            except Exception:
                pass
    return msg_id


# ================= Main Desktop UI =================


class MedhAIApp:
    """MedhAI desktop interface for multi-provider AI career workflows."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(
            "MedhAI | Intelligent Career Automation"
        )
        self.root.geometry("1320x960")
        self.config = load_config()
        self._cancel_requested = False
        self._is_running = False
        self._run_start_time = 0.0
        self._current_step_text = "Ready"
        self._history_rows_cache = []
        self._active_provider_for_key_entry = self.config.get("ai_provider", "Google Gemini")
        self._log_font_size = 10
        self._inputs_collapsed = False
        self._popout_log_win = None
        self._popout_log_box = None
        self._secret_entries = []

        self._build_ui()
        self._refresh_provider_and_model_selectors()
        self._refresh_sender_dropdowns()
        self._refresh_history_table()

    def _build_ui(self) -> None:
        style = ttk.Style()
        if "clam" in style.theme_names():
            style.theme_use("clam")

        main_frame = ttk.Frame(self.root, padding=6)
        main_frame.pack(fill=tk.BOTH, expand=True)

        self.notebook = ttk.Notebook(main_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        # Tab 1: Main JD Submission & High-Visibility Live Timer Workspace
        workspace_tab = ttk.Frame(self.notebook, padding=6)
        self.notebook.add(workspace_tab, text="  1. MedhAI | Applications  ")

        # Tab 2: Universal AI Providers/Models, Multi-Email & Prompt Rules
        settings_tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(
            settings_tab, text="  2. MedhAI | AI & Settings  "
        )

        # Tab 3: Sent Applications Tracker, Saved JD Reference & 1-Click Follow-Up
        history_tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(
            history_tab, text="  3. MedhAI | History & Follow-Ups  "
        )

        self._build_workspace_tab(workspace_tab)
        self._build_settings_tab(settings_tab)
        self._build_history_tab(history_tab)

        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

    def _on_tab_changed(self, _event=None) -> None:
        try:
            current_tab = self.notebook.index(self.notebook.select())
            if current_tab == 2:
                self._refresh_history_table()
        except Exception:
            pass

    def _build_workspace_tab(self, parent: ttk.Frame) -> None:
        # ================= Quick Top AI Provider & Model Selector Bar =================
        ai_bar = ttk.LabelFrame(
            parent,
            text=" MedhAI Intelligence Engine | Select AI Provider & Model ",
            padding=4,
        )
        ai_bar.pack(fill=tk.X, pady=(0, 4))

        ttk.Label(ai_bar, text="AI Provider:").pack(side=tk.LEFT)
        self.provider_var = tk.StringVar(
            value=self.config.get("ai_provider", "Google Gemini")
        )
        self.ws_provider_combo = ttk.Combobox(
            ai_bar,
            textvariable=self.provider_var,
            values=list(AI_PROVIDERS.keys()),
            state="readonly",
            width=28,
        )
        self.ws_provider_combo.pack(side=tk.LEFT, padx=(6, 12))
        self.ws_provider_combo.bind("<<ComboboxSelected>>", self._on_provider_changed)

        ttk.Label(ai_bar, text="AI Model (Select or Type):").pack(side=tk.LEFT)
        self.model_var = tk.StringVar(
            value=self.config.get("provider_models", {}).get(
                self.provider_var.get(), "gemini-3.8-flash"
            )
        )
        self.ws_model_combo = ttk.Combobox(
            ai_bar,
            textvariable=self.model_var,
            width=32,
        )
        self.ws_model_combo.pack(side=tk.LEFT, padx=(6, 8))
        self.ws_model_combo.bind("<<ComboboxSelected>>", self._on_model_changed)

        ttk.Button(
            ai_bar,
            text="🔄 Fetch Live Models",
            command=self._fetch_live_models_clicked,
        ).pack(side=tk.LEFT, padx=(0, 8))

        self.cross_fallback_var = tk.BooleanVar(
            value=self.config.get("cross_provider_fallback", True)
        )
        ttk.Checkbutton(
            ai_bar,
            text="Auto-Failover Across Backup Models",
            variable=self.cross_fallback_var,
        ).pack(side=tk.LEFT)

        # ================= Resizable Split Workspace (Priority Given to Live Timer & Log) =================
        self.workspace_paned = ttk.PanedWindow(parent, orient=tk.VERTICAL)
        self.workspace_paned.pack(fill=tk.BOTH, expand=True)

        # --- TOP PANE (Weight=1): Compact C2C & W2 Input Deck ---
        self.top_inputs_container = ttk.Frame(self.workspace_paned)
        self.workspace_paned.add(self.top_inputs_container, weight=1)

        columns_frame = ttk.Frame(self.top_inputs_container)
        columns_frame.pack(fill=tk.BOTH, expand=True)
        columns_frame.columnconfigure(0, weight=1)
        columns_frame.columnconfigure(1, weight=1)
        columns_frame.rowconfigure(0, weight=1)

        # Left Panel: C2C Input
        c2c_frame = ttk.LabelFrame(
            columns_frame, text=" Input 1: C2C (Corp-to-Corp) JD & Info ", padding=6
        )
        c2c_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 4))

        c2c_top_row = ttk.Frame(c2c_frame)
        c2c_top_row.pack(fill=tk.X, pady=(0, 3))
        ttk.Label(c2c_top_row, text="From Email:").pack(side=tk.LEFT)
        self.c2c_sender_choice_var = tk.StringVar()
        self.c2c_sender_combo = ttk.Combobox(
            c2c_top_row, textvariable=self.c2c_sender_choice_var, state="readonly", width=26
        )
        self.c2c_sender_combo.pack(side=tk.LEFT, padx=(4, 8))

        ttk.Label(c2c_top_row, text="Resume:").pack(side=tk.LEFT)
        self.c2c_resume_var = tk.StringVar(value=self.config.get("c2c_resume_path", ""))
        ttk.Entry(c2c_top_row, textvariable=self.c2c_resume_var).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 4)
        )
        ttk.Button(
            c2c_top_row,
            text="Browse...",
            width=9,
            command=lambda: self._browse_resume(self.c2c_resume_var, "c2c_resume_path"),
        ).pack(side=tk.LEFT)

        c2c_opts = ttk.Frame(c2c_frame)
        c2c_opts.pack(fill=tk.X, pady=(0, 3))
        self.tailor_c2c_var = tk.BooleanVar(value=self.config.get("tailor_c2c_resume", False))
        ttk.Checkbutton(
            c2c_opts,
            text="Tailor Skills & Points (80%+ Match)",
            variable=self.tailor_c2c_var,
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.convert_c2c_pdf_var = tk.BooleanVar(
            value=self.config.get("convert_c2c_pdf", False)
        )
        ttk.Checkbutton(
            c2c_opts,
            text=".PDF",
            variable=self.convert_c2c_pdf_var,
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.append_c2c_sig_var = tk.BooleanVar(
            value=self.config.get("append_c2c_sig", True)
        )
        ttk.Checkbutton(
            c2c_opts,
            text="C2C Sig",
            variable=self.append_c2c_sig_var,
        ).pack(side=tk.LEFT, padx=(0, 8))

        ttk.Label(c2c_opts, text="Note:").pack(side=tk.LEFT)
        self.c2c_note_var = tk.StringVar()
        ttk.Entry(c2c_opts, textvariable=self.c2c_note_var).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 0)
        )

        ttk.Label(
            c2c_frame,
            text="Paste C2C JD(s) below (Separate multiple JDs with ===):",
        ).pack(anchor="w")
        self.c2c_jd_text = scrolledtext.ScrolledText(
            c2c_frame, wrap=tk.WORD, height=5, font=("Consolas", 10)
        )
        self.c2c_jd_text.pack(fill=tk.BOTH, expand=True, pady=(2, 0))

        # Right Panel: W2 / Full-Time Input
        w2_frame = ttk.LabelFrame(
            columns_frame, text=" Input 2: W2 / Full-Time JD & Info ", padding=6
        )
        w2_frame.grid(row=0, column=1, sticky="nsew", padx=(4, 0))

        w2_top_row = ttk.Frame(w2_frame)
        w2_top_row.pack(fill=tk.X, pady=(0, 3))
        ttk.Label(w2_top_row, text="From Email:").pack(side=tk.LEFT)
        self.w2_sender_choice_var = tk.StringVar()
        self.w2_sender_combo = ttk.Combobox(
            w2_top_row, textvariable=self.w2_sender_choice_var, state="readonly", width=26
        )
        self.w2_sender_combo.pack(side=tk.LEFT, padx=(4, 8))

        ttk.Label(w2_top_row, text="Resume:").pack(side=tk.LEFT)
        self.w2_resume_var = tk.StringVar(value=self.config.get("w2_resume_path", ""))
        ttk.Entry(w2_top_row, textvariable=self.w2_resume_var).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 4)
        )
        ttk.Button(
            w2_top_row,
            text="Browse...",
            width=9,
            command=lambda: self._browse_resume(self.w2_resume_var, "w2_resume_path"),
        ).pack(side=tk.LEFT)

        w2_opts = ttk.Frame(w2_frame)
        w2_opts.pack(fill=tk.X, pady=(0, 3))
        self.tailor_w2_var = tk.BooleanVar(value=self.config.get("tailor_w2_resume", False))
        ttk.Checkbutton(
            w2_opts,
            text="Tailor Skills & Points (80%+ Match)",
            variable=self.tailor_w2_var,
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.convert_w2_pdf_var = tk.BooleanVar(
            value=self.config.get("convert_w2_pdf", False)
        )
        ttk.Checkbutton(
            w2_opts,
            text=".PDF",
            variable=self.convert_w2_pdf_var,
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.append_w2_sig_var = tk.BooleanVar(
            value=self.config.get("append_w2_sig", True)
        )
        ttk.Checkbutton(
            w2_opts,
            text="W2 Sig",
            variable=self.append_w2_sig_var,
        ).pack(side=tk.LEFT, padx=(0, 8))

        ttk.Label(w2_opts, text="Note:").pack(side=tk.LEFT)
        self.w2_note_var = tk.StringVar()
        ttk.Entry(w2_opts, textvariable=self.w2_note_var).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 0)
        )

        ttk.Label(
            w2_frame,
            text="Paste W2 / Full-Time JD(s) below (Separate multiple JDs with ===):",
        ).pack(anchor="w")
        self.w2_jd_text = scrolledtext.ScrolledText(
            w2_frame, wrap=tk.WORD, height=5, font=("Consolas", 10)
        )
        self.w2_jd_text.pack(fill=tk.BOTH, expand=True, pady=(2, 0))

        # --- BOTTOM PANE (Weight=3): High-Visibility Live Timer HUD & Priority Console ---
        self.bottom_monitor_container = ttk.Frame(self.workspace_paned)
        self.workspace_paned.add(self.bottom_monitor_container, weight=3)

        # Action Controls + Prominent Live Timer HUD
        hud_outer = tk.Frame(
            self.bottom_monitor_container,
            bg="#0f172a",
            highlightbackground="#334155",
            highlightthickness=1,
            padx=10,
            pady=6,
        )
        hud_outer.pack(fill=tk.X, pady=(4, 4))

        # Left side: Big Digital Live Timer Badge + Live Step Status
        self.big_timer_var = tk.StringVar(value="⏱ 00.0s")
        self.big_timer_label = tk.Label(
            hud_outer,
            textvariable=self.big_timer_var,
            font=("Consolas", 16, "bold"),
            fg="#38bdf8",
            bg="#1e293b",
            padx=12,
            pady=3,
        )
        self.big_timer_label.pack(side=tk.LEFT, padx=(0, 12))

        self.status_label_var = tk.StringVar(
            value="🟢 Ready — Paste JD(s) and click Fast Submit"
        )
        self.status_banner_label = tk.Label(
            hud_outer,
            textvariable=self.status_label_var,
            font=("Segoe UI", 11, "bold"),
            fg="#f8fafc",
            bg="#0f172a",
            anchor="w",
        )
        self.status_banner_label.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Right side of HUD: Primary Submit / Stop / View Controls
        self.submit_btn = tk.Button(
            hud_outer,
            text="⚡ Fast Submit & Auto-Send",
            command=self._on_submit,
            font=("Segoe UI", 10, "bold"),
            fg="#0f172a",
            bg="#4ade80",
            activebackground="#22c55e",
            relief=tk.FLAT,
            padx=12,
            pady=3,
            cursor="hand2",
        )
        self.submit_btn.pack(side=tk.RIGHT, padx=(6, 0))

        self.cancel_btn = tk.Button(
            hud_outer,
            text="🛑 Stop",
            command=self._on_cancel,
            font=("Segoe UI", 9, "bold"),
            fg="#ffffff",
            bg="#ef4444",
            activebackground="#dc2626",
            relief=tk.FLAT,
            padx=10,
            pady=3,
            state=tk.DISABLED,
        )
        self.cancel_btn.pack(side=tk.RIGHT, padx=4)

        self.toggle_inputs_btn = tk.Button(
            hud_outer,
            text="🔼 Maximize Live View",
            command=self._toggle_maximize_live_view,
            font=("Segoe UI", 9, "bold"),
            fg="#0f172a",
            bg="#38bdf8",
            activebackground="#0284c7",
            relief=tk.FLAT,
            padx=8,
            pady=3,
            cursor="hand2",
        )
        self.toggle_inputs_btn.pack(side=tk.RIGHT, padx=4)

        tk.Button(
            hud_outer,
            text="🪟 Pop-Out Monitor",
            command=self._open_popout_monitor,
            font=("Segoe UI", 9),
            fg="#e2e8f0",
            bg="#334155",
            activebackground="#475569",
            activeforeground="#ffffff",
            relief=tk.FLAT,
            padx=8,
            pady=3,
            cursor="hand2",
        ).pack(side=tk.RIGHT, padx=4)

        # Secondary Quick-Toggle Strip
        sub_bar = ttk.Frame(self.bottom_monitor_container)
        sub_bar.pack(fill=tk.X, pady=(0, 3))

        self.dry_run_var = tk.BooleanVar(value=self.config.get("dry_run", False))
        ttk.Checkbutton(
            sub_bar,
            text="Preview Only (Dry Run)",
            variable=self.dry_run_var,
        ).pack(side=tk.LEFT, padx=(0, 10))

        self.review_popup_var = tk.BooleanVar(
            value=self.config.get("review_before_send", False)
        )
        ttk.Checkbutton(
            sub_bar,
            text="Quick Edit Popup Before Send",
            variable=self.review_popup_var,
        ).pack(side=tk.LEFT, padx=(0, 10))

        self.dup_guard_var = tk.BooleanVar(
            value=self.config.get("duplicate_guard", True)
        )
        ttk.Checkbutton(
            sub_bar,
            text="Warn on Duplicate Recruiter Email",
            variable=self.dup_guard_var,
        ).pack(side=tk.LEFT, padx=(0, 10))

        ttk.Button(
            sub_bar,
            text="Clear JDs",
            command=self._clear_jds,
        ).pack(side=tk.LEFT, padx=4)

        ttk.Button(
            sub_bar,
            text="🧹 Clear Console",
            command=self._clear_log_box,
        ).pack(side=tk.RIGHT, padx=(4, 0))
        ttk.Button(
            sub_bar,
            text="🔍 Text +",
            width=8,
            command=lambda: self._adjust_log_font(1),
        ).pack(side=tk.RIGHT, padx=2)
        ttk.Button(
            sub_bar,
            text="🔍 Text -",
            width=8,
            command=lambda: self._adjust_log_font(-1),
        ).pack(side=tk.RIGHT, padx=2)

        self.progress_bar = ttk.Progressbar(
            sub_bar, mode="indeterminate", length=180
        )
        self.progress_bar.pack(side=tk.RIGHT, padx=(8, 8))

        # ================= Large Priority Live Step-by-Step Timer & Output Console =================
        log_frame = ttk.LabelFrame(
            self.bottom_monitor_container,
            text=" Live Step-by-Step Timer, Skill Additions/Updates & Email Status Console (Drag Splitter Above or Click 'Maximize Live View') ",
            padding=6,
        )
        log_frame.pack(fill=tk.BOTH, expand=True)

        self.log_box = scrolledtext.ScrolledText(
            log_frame,
            wrap=tk.WORD,
            height=18,
            font=("Consolas", self._log_font_size),
            bg="#0b1120",
            fg="#e2e8f0",
            insertbackground="#ffffff",
            selectbackground="#1e40af",
            state=tk.DISABLED,
        )
        self.log_box.pack(fill=tk.BOTH, expand=True)
        self._configure_log_tags(self.log_box)

    def _configure_log_tags(self, text_widget: scrolledtext.ScrolledText) -> None:
        f_sz = self._log_font_size
        text_widget.tag_configure(
            "header", foreground="#38bdf8", font=("Consolas", f_sz, "bold")
        )
        text_widget.tag_configure(
            "success", foreground="#4ade80", font=("Consolas", f_sz, "bold")
        )
        text_widget.tag_configure(
            "step", foreground="#fde047", font=("Consolas", f_sz, "bold")
        )
        text_widget.tag_configure(
            "skill_edit", foreground="#c084fc", font=("Consolas", f_sz)
        )
        text_widget.tag_configure(
            "warn", foreground="#fb923c", font=("Consolas", f_sz, "bold")
        )
        text_widget.tag_configure(
            "error", foreground="#f87171", font=("Consolas", f_sz, "bold")
        )
        text_widget.tag_configure(
            "normal", foreground="#e2e8f0", font=("Consolas", f_sz)
        )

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
        self._log_font_size = max(8, min(16, self._log_font_size + delta))
        self.log_box.configure(font=("Consolas", self._log_font_size))
        self._configure_log_tags(self.log_box)
        if self._popout_log_box is not None and self._popout_log_box.winfo_exists():
            self._popout_log_box.configure(font=("Consolas", self._log_font_size))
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
        if not self._inputs_collapsed:
            try:
                self.workspace_paned.forget(self.top_inputs_container)
                self._inputs_collapsed = True
                self.toggle_inputs_btn.configure(
                    text="🔽 Show JD Input Boxes", bg="#facc15"
                )
            except Exception:
                pass
        else:
            try:
                self.workspace_paned.insert(0, self.top_inputs_container, weight=1)
                self._inputs_collapsed = False
                self.toggle_inputs_btn.configure(
                    text="🔼 Maximize Live View", bg="#38bdf8"
                )
            except Exception:
                pass

    def _open_popout_monitor(self) -> None:
        if self._popout_log_win is not None and self._popout_log_win.winfo_exists():
            self._popout_log_win.lift()
            self._popout_log_win.focus_force()
            return

        win = tk.Toplevel(self.root)
        win.title("⏱ Live Timer & Step-by-Step Execution Monitor (Full Screen / Second Monitor View)")
        win.geometry("1080x760")
        self._popout_log_win = win

        top_hud = tk.Frame(win, bg="#0f172a", padx=14, pady=10)
        top_hud.pack(fill=tk.X)

        tk.Label(
            top_hud,
            textvariable=self.big_timer_var,
            font=("Consolas", 20, "bold"),
            fg="#38bdf8",
            bg="#1e293b",
            padx=14,
            pady=4,
        ).pack(side=tk.LEFT, padx=(0, 16))

        tk.Label(
            top_hud,
            textvariable=self.status_label_var,
            font=("Segoe UI", 12, "bold"),
            fg="#f8fafc",
            bg="#0f172a",
            anchor="w",
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        pop_box = scrolledtext.ScrolledText(
            win,
            wrap=tk.WORD,
            font=("Consolas", self._log_font_size + 1),
            bg="#0b1120",
            fg="#e2e8f0",
            insertbackground="#ffffff",
        )
        pop_box.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        self._configure_log_tags(pop_box)

        existing_text = self.log_box.get("1.0", tk.END)
        if existing_text.strip():
            for line in existing_text.splitlines():
                tag = self._classify_log_tag(line)
                pop_box.insert(tk.END, line + "\n", tag)
            pop_box.see(tk.END)
        pop_box.configure(state=tk.DISABLED)
        self._popout_log_box = pop_box

    def _build_settings_tab(self, parent: ttk.Frame) -> None:
        top_grid = ttk.Frame(parent)
        top_grid.pack(fill=tk.X, pady=(0, 6))
        top_grid.columnconfigure(0, weight=1)
        top_grid.columnconfigure(1, weight=1)

        # 1. Universal AI Provider, Model & API Key Configuration
        api_frame = ttk.LabelFrame(
            top_grid,
            text=" MedhAI AI Engine | Providers & Models (Saves Key Per Provider) ",
            padding=6,
        )
        api_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 4))

        ttk.Label(api_frame, text="AI Provider:").grid(
            row=0, column=0, sticky="w", padx=(0, 6), pady=2
        )
        self.settings_provider_combo = ttk.Combobox(
            api_frame,
            textvariable=self.provider_var,
            values=list(AI_PROVIDERS.keys()),
            state="readonly",
            width=30,
        )
        self.settings_provider_combo.grid(row=0, column=1, sticky="ew", pady=2)
        self.settings_provider_combo.bind(
            "<<ComboboxSelected>>", self._on_provider_changed
        )

        ttk.Label(api_frame, text="Preferred AI Model:").grid(
            row=1, column=0, sticky="w", padx=(0, 6), pady=2
        )
        self.settings_model_combo = ttk.Combobox(
            api_frame,
            textvariable=self.model_var,
            width=30,
        )
        self.settings_model_combo.grid(row=1, column=1, sticky="ew", pady=2)
        self.settings_model_combo.bind("<<ComboboxSelected>>", self._on_model_changed)

        ttk.Label(api_frame, text="API Key (for Selected Provider):").grid(
            row=2, column=0, sticky="w", padx=(0, 6), pady=2
        )
        init_prov = self.provider_var.get()
        init_key = self.config.get("provider_api_keys", {}).get(init_prov, "")
        self.provider_api_key_var = tk.StringVar(value=init_key)
        api_key_entry = ttk.Entry(
            api_frame, textvariable=self.provider_api_key_var, show="*", width=30
        )
        api_key_entry.grid(row=2, column=1, sticky="ew", pady=2)

        ttk.Label(api_frame, text="Custom API URL (if Custom):").grid(
            row=3, column=0, sticky="w", padx=(0, 6), pady=2
        )
        self.custom_url_var = tk.StringVar(
            value=self.config.get(
                "custom_ai_base_url", "https://api.together.xyz/v1/chat/completions"
            )
        )
        ttk.Entry(api_frame, textvariable=self.custom_url_var, width=30).grid(
            row=3, column=1, sticky="ew", pady=2
        )

        # SMTP Server & Preset Row inside Left Card
        ttk.Label(api_frame, text="Email Provider Preset:").grid(
            row=4, column=0, sticky="w", padx=(0, 6), pady=2
        )
        self.smtp_preset_var = tk.StringVar(value="Gmail (smtp.gmail.com:587)")
        smtp_preset_combo = ttk.Combobox(
            api_frame,
            textvariable=self.smtp_preset_var,
            values=list(SMTP_PRESETS.keys()),
            state="readonly",
            width=30,
        )
        smtp_preset_combo.grid(row=4, column=1, sticky="ew", pady=2)
        smtp_preset_combo.bind("<<ComboboxSelected>>", self._on_smtp_preset_changed)

        smtp_sub_row = ttk.Frame(api_frame)
        smtp_sub_row.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(2, 0))
        ttk.Label(smtp_sub_row, text="SMTP Host:").pack(side=tk.LEFT)
        self.smtp_server_var = tk.StringVar(
            value=str(self.config.get("smtp_server", "smtp.gmail.com"))
        )
        ttk.Entry(smtp_sub_row, textvariable=self.smtp_server_var, width=16).pack(
            side=tk.LEFT, padx=(4, 8)
        )
        ttk.Label(smtp_sub_row, text="Port:").pack(side=tk.LEFT)
        self.smtp_port_var = tk.StringVar(
            value=str(self.config.get("smtp_port", 587))
        )
        ttk.Entry(smtp_sub_row, textvariable=self.smtp_port_var, width=5).pack(
            side=tk.LEFT, padx=(4, 8)
        )
        ttk.Label(smtp_sub_row, text="Delay(s):").pack(side=tk.LEFT)
        self.batch_delay_var = tk.StringVar(
            value=str(self.config.get("batch_delay_seconds", 2))
        )
        ttk.Entry(smtp_sub_row, textvariable=self.batch_delay_var, width=4).pack(
            side=tk.LEFT, padx=(4, 4)
        )
        ttk.Button(
            smtp_sub_row, text="🧪 Test AI", command=self._test_ai_connection
        ).pack(side=tk.RIGHT)

        api_frame.columnconfigure(1, weight=1)

        # 2. Dedicated C2C Email vs. W2/Full-Time Email Accounts
        gmail_frame = ttk.LabelFrame(
            top_grid,
            text=" 2. Dedicated Sender Email Accounts (C2C Account vs. W2/FT Account + Extra Accounts) ",
            padding=6,
        )
        gmail_frame.grid(row=0, column=1, sticky="nsew", padx=(4, 0))

        self.setting_vars = {}

        # Row 0: C2C Sender Email
        ttk.Label(gmail_frame, text="C2C Sender Email:").grid(
            row=0, column=0, sticky="w", padx=(0, 6), pady=2
        )
        c2c_em_var = tk.StringVar(value=str(self.config.get("c2c_sender_email", "")))
        self.setting_vars["c2c_sender_email"] = c2c_em_var
        ttk.Entry(gmail_frame, textvariable=c2c_em_var, width=30).grid(
            row=0, column=1, columnspan=2, sticky="ew", pady=2
        )

        # Row 1: C2C App Password (standard Entry + Clear button + live char counter)
        ttk.Label(gmail_frame, text="C2C App Password:").grid(
            row=1, column=0, sticky="w", padx=(0, 6), pady=2
        )
        c2c_pw_var = tk.StringVar(
            value=str(self.config.get("c2c_sender_app_password", ""))
        )
        self.setting_vars["c2c_sender_app_password"] = c2c_pw_var
        self.c2c_pw_entry = ttk.Entry(gmail_frame, textvariable=c2c_pw_var, show="", width=22)
        self.c2c_pw_entry.grid(row=1, column=1, sticky="ew", pady=2)
        self._secret_entries.append(self.c2c_pw_entry)

        c2c_pw_tools = ttk.Frame(gmail_frame)
        c2c_pw_tools.grid(row=1, column=2, sticky="e", padx=(4, 0))
        self.c2c_pw_len_var = tk.StringVar(value="")
        ttk.Label(
            c2c_pw_tools, textvariable=self.c2c_pw_len_var, font=("Consolas", 8, "bold")
        ).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(
            c2c_pw_tools,
            text="🗑 Clear",
            width=6,
            command=lambda: (c2c_pw_var.set(""), self.c2c_pw_entry.focus_set()),
        ).pack(side=tk.LEFT, padx=(0, 3))
        ttk.Button(
            c2c_pw_tools,
            text="🔑 Set & Test",
            command=lambda: self._open_password_test_window("c2c_sender_email", "c2c_sender_app_password", "C2C Account"),
        ).pack(side=tk.LEFT)

        # Row 2: W2/FT Sender Email
        ttk.Label(gmail_frame, text="W2/FT Sender Email:").grid(
            row=2, column=0, sticky="w", padx=(0, 6), pady=2
        )
        w2_em_var = tk.StringVar(value=str(self.config.get("w2_sender_email", "")))
        self.setting_vars["w2_sender_email"] = w2_em_var
        ttk.Entry(gmail_frame, textvariable=w2_em_var, width=30).grid(
            row=2, column=1, columnspan=2, sticky="ew", pady=2
        )

        # Row 3: W2/FT App Password (standard Entry + Clear button + live char counter)
        ttk.Label(gmail_frame, text="W2/FT App Password:").grid(
            row=3, column=0, sticky="w", padx=(0, 6), pady=2
        )
        w2_pw_var = tk.StringVar(
            value=str(self.config.get("w2_sender_app_password", ""))
        )
        self.setting_vars["w2_sender_app_password"] = w2_pw_var
        self.w2_pw_entry = ttk.Entry(gmail_frame, textvariable=w2_pw_var, show="", width=22)
        self.w2_pw_entry.grid(row=3, column=1, sticky="ew", pady=2)
        self._secret_entries.append(self.w2_pw_entry)

        w2_pw_tools = ttk.Frame(gmail_frame)
        w2_pw_tools.grid(row=3, column=2, sticky="e", padx=(4, 0))
        self.w2_pw_len_var = tk.StringVar(value="")
        ttk.Label(
            w2_pw_tools, textvariable=self.w2_pw_len_var, font=("Consolas", 8, "bold")
        ).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(
            w2_pw_tools,
            text="🗑 Clear",
            width=6,
            command=lambda: (w2_pw_var.set(""), self.w2_pw_entry.focus_set()),
        ).pack(side=tk.LEFT, padx=(0, 3))
        ttk.Button(
            w2_pw_tools,
            text="🔑 Set & Test",
            command=lambda: self._open_password_test_window("w2_sender_email", "w2_sender_app_password", "W2/FT Account"),
        ).pack(side=tk.LEFT)

        c2c_pw_var.trace_add("write", lambda *_: self._update_pw_length_badges())
        w2_pw_var.trace_add("write", lambda *_: self._update_pw_length_badges())
        self._update_pw_length_badges()

        # Row 4: Extra Email row
        extra_row = ttk.Frame(gmail_frame)
        extra_row.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        ttk.Label(extra_row, text="Extra Email:").pack(side=tk.LEFT)
        self.extra_email_var = tk.StringVar()
        ttk.Entry(extra_row, textvariable=self.extra_email_var, width=16).pack(
            side=tk.LEFT, padx=(4, 4)
        )
        ttk.Label(extra_row, text="Pass:").pack(side=tk.LEFT)
        self.extra_pass_var = tk.StringVar()
        extra_pw_entry = ttk.Entry(
            extra_row, textvariable=self.extra_pass_var, show="", width=12
        )
        extra_pw_entry.pack(side=tk.LEFT, padx=(4, 4))
        self._secret_entries.append(extra_pw_entry)
        ttk.Button(extra_row, text="+ Add", command=self._add_extra_gmail).pack(
            side=tk.LEFT, padx=(0, 4)
        )
        ttk.Button(
            extra_row, text="📨 Send Test Email", command=self._send_real_test_email
        ).pack(side=tk.RIGHT, padx=(4, 0))
        ttk.Button(
            extra_row, text="🔌 Test Login (465 & 587)", command=self._test_smtp_connections
        ).pack(side=tk.RIGHT)

        # Row 5: Show Passwords checkbox
        show_pw_row = ttk.Frame(gmail_frame)
        show_pw_row.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        self.show_secrets_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            show_pw_row,
            text="👁 Show App Passwords (Verify exact 16 chars)",
            variable=self.show_secrets_var,
            command=self._toggle_show_secrets,
        ).pack(side=tk.LEFT)
        self._toggle_show_secrets()

        gmail_frame.columnconfigure(1, weight=1)

        # 3. C2C vs W2 Signature Blocks
        sig_grid = ttk.Frame(parent)
        sig_grid.pack(fill=tk.X, pady=(0, 6))
        sig_grid.columnconfigure(0, weight=1)
        sig_grid.columnconfigure(1, weight=1)

        c2c_sig_frame = ttk.LabelFrame(
            sig_grid,
            text=" C2C Submission Block / Signature (Appended to C2C Emails) ",
            padding=6,
        )
        c2c_sig_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        self.c2c_sig_text = scrolledtext.ScrolledText(
            c2c_sig_frame, wrap=tk.WORD, height=5, font=("Consolas", 9)
        )
        self.c2c_sig_text.pack(fill=tk.BOTH, expand=True)
        self.c2c_sig_text.insert(
            "1.0", self.config.get("c2c_signature", DEFAULT_C2C_SIGNATURE)
        )

        w2_sig_frame = ttk.LabelFrame(
            sig_grid,
            text=" W2 / Full-Time Signature Block (Appended to W2 Emails) ",
            padding=6,
        )
        w2_sig_frame.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        self.w2_sig_text = scrolledtext.ScrolledText(
            w2_sig_frame, wrap=tk.WORD, height=5, font=("Consolas", 9)
        )
        self.w2_sig_text.pack(fill=tk.BOTH, expand=True)
        self.w2_sig_text.insert(
            "1.0", self.config.get("w2_signature", DEFAULT_W2_SIGNATURE)
        )

        # 4. Prompts PanedWindow
        prompts_pane = ttk.PanedWindow(parent, orient=tk.VERTICAL)
        prompts_pane.pack(fill=tk.BOTH, expand=True, pady=(0, 6))

        gem_frame = ttk.LabelFrame(
            prompts_pane,
            text=" 1. Email Writer 'Gem' Instructions (Natural Human Tone — Locks True Years of Experience) ",
            padding=6,
        )
        self.gem_text = scrolledtext.ScrolledText(
            gem_frame, wrap=tk.WORD, height=6, font=("Consolas", 9)
        )
        self.gem_text.pack(fill=tk.BOTH, expand=True)
        self.gem_text.insert(
            "1.0", self.config.get("gem_instructions", DEFAULT_GEM_INSTRUCTION)
        )
        prompts_pane.add(gem_frame, weight=1)

        tailor_frame = ttk.LabelFrame(
            prompts_pane,
            text=" 2. 80%+ JD Skill & Point Tailoring Rules (Updates ONLY Skills & Points — Locks Experience/Roles/Format) ",
            padding=6,
        )
        self.tailor_text = scrolledtext.ScrolledText(
            tailor_frame, wrap=tk.WORD, height=6, font=("Consolas", 9)
        )
        self.tailor_text.pack(fill=tk.BOTH, expand=True)
        self.tailor_text.insert(
            "1.0",
            self.config.get(
                "resume_tailor_instructions", DEFAULT_RESUME_TAILOR_INSTRUCTION
            ),
        )
        prompts_pane.add(tailor_frame, weight=1)

        btn_row = ttk.Frame(parent)
        btn_row.pack(fill=tk.X)
        ttk.Button(
            btn_row, text="Clear Extra Emails", command=self._clear_extra_gmails
        ).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(
            btn_row,
            text="🔄 Reset Prompts to Latest",
            command=self._reset_prompts_to_latest,
        ).pack(side=tk.LEFT)
        ttk.Button(
            btn_row, text="💾 Save All Settings", command=self._save_all_settings
        ).pack(side=tk.RIGHT, ipadx=10, ipady=4)

    def _toggle_show_secrets(self) -> None:
        mask = "" if self.show_secrets_var.get() else "*"
        for entry_w in self._secret_entries:
            try:
                entry_w.configure(show=mask)
            except Exception:
                pass

    def _update_pw_length_badges(self) -> None:
        for key, lbl_var in (
            ("c2c_sender_app_password", getattr(self, "c2c_pw_len_var", None)),
            ("w2_sender_app_password", getattr(self, "w2_pw_len_var", None)),
        ):
            if lbl_var is None or key not in self.setting_vars:
                continue
            raw_val = self.setting_vars[key].get()
            compact = re.sub(r"\s+", "", str(raw_val or ""))
            n = len(compact)
            if n == 0:
                lbl_var.set("(empty)")
            elif n == 16:
                lbl_var.set("(16 chars ✅)")
            elif n > 16:
                lbl_var.set(f"({n} chars ⚠️ click Clear)")
            else:
                lbl_var.set(f"({n} chars ⚠️)")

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
            self.config.setdefault("provider_api_keys", {})[
                prev_prov
            ] = self.provider_api_key_var.get().strip()

        new_prov = self.provider_var.get()
        self._active_provider_for_key_entry = new_prov
        self.config["ai_provider"] = new_prov

        saved_key = self.config.get("provider_api_keys", {}).get(new_prov, "")
        self.provider_api_key_var.set(saved_key)

        p_info = AI_PROVIDERS.get(new_prov, AI_PROVIDERS["Google Gemini"])
        models_list = list(p_info.get("models", []))
        saved_model = (
            self.config.get("provider_models", {}).get(new_prov)
            or p_info["default_model"]
        )
        self.ws_model_combo["values"] = models_list
        self.settings_model_combo["values"] = models_list
        self.model_var.set(saved_model)
        save_config(self.config)

    def _on_model_changed(self, _event=None) -> None:
        prov = self.provider_var.get()
        chosen_model = self.model_var.get().strip()
        if prov and chosen_model:
            self.config.setdefault("provider_models", {})[prov] = chosen_model
            if prov == "Google Gemini":
                self.config["gemini_model"] = chosen_model
            save_config(self.config)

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
        top_bar = ttk.Frame(parent)
        top_bar.pack(fill=tk.X, pady=(0, 6))

        self.csv_status_var = tk.StringVar(
            value=f"CSV File: {get_active_csv_path(self.config)} (0 records)"
        )
        ttk.Label(
            top_bar,
            textvariable=self.csv_status_var,
            font=("Segoe UI", 9, "bold"),
        ).pack(side=tk.LEFT)

        ttk.Button(
            top_bar, text="🔄 Refresh History", command=self._refresh_history_table
        ).pack(side=tk.RIGHT, padx=(4, 0))
        ttk.Button(
            top_bar, text="📊 Open CSV in Excel", command=self._open_csv_in_excel
        ).pack(side=tk.RIGHT, padx=4)
        ttk.Button(
            top_bar, text="📂 Load / Link CSV...", command=self._browse_custom_csv
        ).pack(side=tk.RIGHT, padx=4)

        # Vertical PanedWindow so user can see Sent Table + Preserved JD Viewer + Follow-Up Template
        history_paned = ttk.PanedWindow(parent, orient=tk.VERTICAL)
        history_paned.pack(fill=tk.BOTH, expand=True)

        # 1. Sent Applications Table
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
        tree_frame = ttk.Frame(history_paned)

        self.history_tree = ttk.Treeview(
            tree_frame, columns=cols, show="headings", selectmode="extended", height=9
        )
        vsb = ttk.Scrollbar(
            tree_frame, orient="vertical", command=self.history_tree.yview
        )
        self.history_tree.configure(yscrollcommand=vsb.set)

        headings = {
            "timestamp": ("Date / Time", 125),
            "emp_type": ("Mode", 105),
            "sender_email": ("From Email", 165),
            "recipient_email": ("Recruiter Email", 180),
            "subject": ("Subject", 260),
            "attachment_name": ("Resume Sent", 160),
            "edits_count": ("Edits", 50),
            "jd_preview": ("JD Saved (Preview)", 220),
        }
        for col, (lbl, width) in headings.items():
            self.history_tree.heading(col, text=lbl)
            self.history_tree.column(col, width=width, anchor="w")

        self.history_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)

        self.history_tree.bind("<<TreeviewSelect>>", self._on_history_row_selected)
        self.history_tree.bind("<Double-1>", self._on_history_row_double_clicked)

        history_paned.add(tree_frame, weight=3)

        # 2. Saved Job Description (JD) Reference Viewer Panel
        jd_ref_frame = ttk.LabelFrame(
            history_paned,
            text=" 📄 Preserved Job Description (JD) Reference for Selected Application (Click Any Row Above to View Full JD) ",
            padding=6,
        )
        jd_ref_toolbar = ttk.Frame(jd_ref_frame)
        jd_ref_toolbar.pack(fill=tk.X, pady=(0, 4))

        self.jd_ref_meta_var = tk.StringVar(
            value="Select an application row above to inspect its preserved Job Description (JD)."
        )
        ttk.Label(
            jd_ref_toolbar,
            textvariable=self.jd_ref_meta_var,
            font=("Segoe UI", 9, "bold"),
        ).pack(side=tk.LEFT)

        ttk.Button(
            jd_ref_toolbar,
            text="🪟 View JD in Full Popup",
            command=self._open_selected_jd_popup,
        ).pack(side=tk.RIGHT, padx=(4, 0))
        ttk.Button(
            jd_ref_toolbar,
            text="🔁 Load JD into Tab 1",
            command=self._load_selected_jd_into_tab1,
        ).pack(side=tk.RIGHT, padx=4)
        ttk.Button(
            jd_ref_toolbar,
            text="📋 Copy Saved JD",
            command=self._copy_selected_jd_to_clipboard,
        ).pack(side=tk.RIGHT, padx=4)

        self.saved_jd_viewer = scrolledtext.ScrolledText(
            jd_ref_frame,
            wrap=tk.WORD,
            height=8,
            font=("Consolas", 10),
            bg="#0f172a",
            fg="#e2e8f0",
            insertbackground="#ffffff",
            state=tk.DISABLED,
        )
        self.saved_jd_viewer.pack(fill=tk.BOTH, expand=True)

        history_paned.add(jd_ref_frame, weight=3)

        # 3. Follow-Up Template & 1-Click Send
        fu_container = ttk.Frame(history_paned)
        fu_frame = ttk.LabelFrame(
            fu_container,
            text=" Follow-Up Email Template (Uses {subject}, {date}, and {signature} placeholders) ",
            padding=6,
        )
        fu_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 6))
        self.followup_text = scrolledtext.ScrolledText(
            fu_frame, wrap=tk.WORD, height=4, font=("Consolas", 9)
        )
        self.followup_text.pack(fill=tk.BOTH, expand=True)
        self.followup_text.insert(
            "1.0", self.config.get("followup_template", DEFAULT_FOLLOWUP_TEMPLATE)
        )

        fu_btn_row = ttk.Frame(fu_container)
        fu_btn_row.pack(fill=tk.X)

        ttk.Label(fu_btn_row, text="Follow-Up Sender Email:").pack(side=tk.LEFT)
        self.fu_sender_choice_var = tk.StringVar(
            value="Auto (Match Row / Active C2C or W2 Email)"
        )
        self.fu_sender_combo = ttk.Combobox(
            fu_btn_row,
            textvariable=self.fu_sender_choice_var,
            state="readonly",
            width=42,
        )
        self.fu_sender_combo.pack(side=tk.LEFT, padx=(6, 12))

        self.followup_btn = ttk.Button(
            fu_btn_row,
            text="📩 Send Threaded Follow-Up to Selected Application(s)",
            command=self._send_selected_followups,
        )
        self.followup_btn.pack(side=tk.RIGHT, ipadx=12, ipady=4)

        history_paned.add(fu_container, weight=2)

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
        self._log(f"🔁 Loaded saved JD from history back into Tab 1 ({target_box_name} box).")

    def _open_selected_jd_popup(self) -> None:
        row = self._get_first_selected_history_row()
        if not row:
            messagebox.showinfo(
                "Select a Row", "Please select an application row in the table first."
            )
            return

        win = tk.Toplevel(self.root)
        subj = row.get("subject", "Saved JD")
        win.title(f"📄 Saved Job Description Reference — {subj}")
        win.geometry("880x680")

        top_info = tk.Frame(win, bg="#0f172a", padx=12, pady=8)
        top_info.pack(fill=tk.X)

        meta_str = (
            f"📅 {row.get('timestamp', '')}   |   "
            f"🏷 {row.get('emp_type', '')}   |   "
            f"✉ To: {row.get('recipient_email', '')}   |   "
            f"📎 {row.get('attachment_name', '')}"
        )
        tk.Label(
            top_info,
            text=meta_str,
            font=("Segoe UI", 10, "bold"),
            fg="#38bdf8",
            bg="#0f172a",
            anchor="w",
        ).pack(fill=tk.X)
        tk.Label(
            top_info,
            text=f"Subject: {subj}",
            font=("Segoe UI", 10, "bold"),
            fg="#f8fafc",
            bg="#0f172a",
            anchor="w",
        ).pack(fill=tk.X, pady=(2, 0))

        txt = scrolledtext.ScrolledText(
            win,
            wrap=tk.WORD,
            font=("Consolas", 11),
            bg="#0b1120",
            fg="#e2e8f0",
            padx=10,
            pady=10,
        )
        txt.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        jd_val = (row.get("jd_text") or "").strip()
        txt.insert(
            "1.0",
            jd_val
            if jd_val
            else "(No JD text was stored for this older record. All new submissions save the full JD automatically.)",
        )
        txt.configure(state=tk.DISABLED)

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
            self._refresh_history_table()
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

    def _refresh_history_table(self) -> None:
        if not hasattr(self, "history_tree"):
            return
        for item in self.history_tree.get_children():
            self.history_tree.delete(item)
        rows = load_sent_history(self.config)
        self._history_rows_cache = list(reversed(rows))
        for idx, r in enumerate(self._history_rows_cache):
            raw_jd = (r.get("jd_text") or "").strip()
            one_line_jd = " ".join(raw_jd.split())[:100] if raw_jd else "(No JD saved)"
            self.history_tree.insert(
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
            )
        active_p = get_active_csv_path(self.config)
        if hasattr(self, "csv_status_var"):
            self.csv_status_var.set(
                f"📄 Active CSV: {active_p}  —  {len(rows)} application(s) loaded (with preserved JDs)"
            )
        if self._history_rows_cache:
            try:
                self.history_tree.selection_set("0")
                self._on_history_row_selected()
            except Exception:
                pass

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
        """Unified credential resolver used by Tab 1 Auto-Send, Tab 2 Test, and Tab 3 Follow-Up."""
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

    def _open_password_test_window(
        self, email_key: str, password_key: str, account_label: str
    ) -> None:
        """
        Exact private password popup window from GMAIL-TEST-PASSWORD-WINDOW-V2:
        - Captures the 16-character App Password in a fresh, empty `tk.Entry`.
        - Verifies `len(password) == 16` after `"".join(password_var.get().split())`.
        - Tests both Port 465 (SSL) and Port 587 (STARTTLS) against `smtp.gmail.com`.
        - Automatically saves the verified 16-character password into Tab 2 and `~/.medhai_config.json`!
        """
        current_email = "".join(self.setting_vars[email_key].get().split()).strip("\"'")
        if not current_email:
            messagebox.showwarning(
                "Enter Email First",
                f"Please enter the {account_label} email address first.",
                parent=self.root,
            )
            return

        win = tk.Toplevel(self.root)
        win.title(f"Gmail SMTP Test & Save — {current_email}")
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()

        frame = tk.Frame(win, padx=20, pady=20)
        frame.pack(fill="both", expand=True)

        tk.Label(
            frame,
            text=f"Account: {current_email}",
            font=("Segoe UI", 10, "bold"),
            anchor="w",
        ).pack(fill="x")

        tk.Label(
            frame,
            text=(
                "Paste your generated 16-character Google App Password below.\n"
                "Do not enter your normal Gmail password.\n"
                "Clicking 'Run Test & Save' tests Port 465 (SSL) & Port 587 (STARTTLS) and saves it."
            ),
            justify="left",
            anchor="w",
        ).pack(fill="x", pady=(10, 10))

        password_var = tk.StringVar(value="")
        entry = tk.Entry(
            frame,
            textvariable=password_var,
            show="*",
            width=38,
            font=("Segoe UI", 11),
        )
        entry.pack(fill="x")

        show_password = tk.BooleanVar(value=False)

        def toggle_visibility():
            entry.configure(show="" if show_password.get() else "*")

        tk.Checkbutton(
            frame,
            text="Show password — keep private",
            variable=show_password,
            command=toggle_visibility,
        ).pack(anchor="w", pady=(5, 10))

        status_var = tk.StringVar(value="Ready to test Port 465 (SSL) and Port 587 (STARTTLS).")
        tk.Label(
            frame,
            textvariable=status_var,
            font=("Consolas", 9),
            fg="#1e40af",
            justify="left",
            anchor="w",
        ).pack(fill="x", pady=(0, 10))

        def submit(_event=None):
            password = "".join(password_var.get().split()).strip("\"'")
            if len(password) != 16:
                messagebox.showerror(
                    "Check app password",
                    (
                        f"Received {len(password)} characters after removing whitespace.\n\n"
                        "Expected exactly 16 characters.\n"
                        "Paste only the generated app password, without quotation marks."
                    ),
                    parent=win,
                )
                entry.focus_set()
                return

            status_var.set("Testing smtp.gmail.com on Port 465 (SSL) and Port 587 (STARTTLS)...")
            win.update_idletasks()

            results = {}
            err_details = []
            for port in (465, 587):
                try:
                    srv = _connect_and_authenticate_single_port(
                        smtp_host="smtp.gmail.com",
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

            if any(results.values()):
                # Save verified 16-char password directly into UI & config
                self.setting_vars[password_key].set(password)
                _WORKING_SMTP_STRATEGY.clear()
                self._sync_config_from_ui()
                summary_lines = [
                    f"Account: {current_email}",
                    "Password length check passed: 16 characters.",
                    f"Port 465 (SSL): {'SUCCESS' if results.get(465) else 'FAILED'}",
                    f"Port 587 (STARTTLS): {'SUCCESS' if results.get(587) else 'FAILED'}",
                    "",
                    "✅ Saved verified 16-character App Password to configuration!",
                ]
                self._log("\n=== Gmail SMTP Test & Save ===\n" + "\n".join(summary_lines))
                messagebox.showinfo(
                    "SUCCESS — Credentials Accepted & Saved",
                    "\n".join(summary_lines),
                    parent=win,
                )
                password_var.set("")
                win.destroy()
            else:
                fail_msg = (
                    f"Gmail rejected login for {current_email} on both Port 465 and Port 587.\n\n"
                    + "\n".join(err_details)
                )
                status_var.set("Authentication failed — see details.")
                self._log("\n=== Gmail SMTP Test Failed ===\n" + fail_msg)
                messagebox.showerror("Authentication Failed", fail_msg, parent=win)
                entry.focus_set()

        def cancel():
            password_var.set("")
            win.destroy()

        buttons = tk.Frame(frame)
        buttons.pack(fill="x")
        tk.Button(
            buttons,
            text="Run Test & Save",
            command=submit,
            width=16,
        ).pack(side="left")
        tk.Button(
            buttons,
            text="Cancel",
            command=cancel,
            width=10,
        ).pack(side="right")

        win.bind("<Return>", submit)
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
                "(or click '🔑 Set & Test' next to your email in Tab 2).",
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
                "Please configure at least one email address and its 16-character App Password in Tab 2 first.",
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
                            f"using {em} via smtp.gmail.com.\n\n"
                            f"Your SMTP configuration and 16-character App Password are working properly!"
                        ),
                        attachment_path="",
                        log_fn=self._log,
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
            self._refresh_history_table()
            self._log(f"Saved default resume for {config_key}: {file_path}")

    def _sync_config_from_ui(self) -> None:
        for key, var in self.setting_vars.items():
            if "password" in key.lower():
                raw_v = _clean_16char_app_password(var.get(), is_gmail=True)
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
            pw = _clean_16char_app_password(item.get("app_password") or "", is_gmail=True)
            if not em:
                continue
            em_low = em.lower()
            if c2c_em and em_low == c2c_em:
                if not c2c_pw and len(pw) == 16:
                    self.config["c2c_sender_app_password"] = pw
                    self.setting_vars["c2c_sender_app_password"].set(pw)
                continue
            if w2_em and em_low == w2_em:
                if not w2_pw and len(pw) == 16:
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
        self.config["smtp_port"] = int(self.smtp_port_var.get().strip() or 587)
        self.config["batch_delay_seconds"] = float(self.batch_delay_var.get().strip() or 2)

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
        self.config["resume_tailor_instructions"] = self.tailor_text.get(
            "1.0", tk.END
        ).strip()
        self.config["dry_run"] = self.dry_run_var.get()
        self.config["review_before_send"] = self.review_popup_var.get()
        self.config["duplicate_guard"] = self.dup_guard_var.get()
        self.config["prompt_version"] = 5
        save_config(self.config)
        self._refresh_sender_dropdowns()
        self._update_pw_length_badges()

    def _save_all_settings(self) -> None:
        _WORKING_SMTP_STRATEGY.clear()
        self._sync_config_from_ui()
        self._refresh_history_table()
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
        self.big_timer_var.set(f"⏱ {elapsed:04.1f}s")
        self.status_label_var.set(f"⚡ {self._current_step_text}  [{elapsed:.1f}s]")
        self.root.after(150, self._tick_timer)

    def _on_cancel(self) -> None:
        self._cancel_requested = True
        self._log("🛑 Stop requested — finishing current network call and halting...")
        self.status_label_var.set("🛑 Stopping...")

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
            win = tk.Toplevel(self.root)
            win.title(f"Quick Review & Edit — [{emp_type}]")
            win.geometry("760x620")
            win.transient(self.root)
            win.grab_set()

            frm = ttk.Frame(win, padding=10)
            frm.pack(fill=tk.BOTH, expand=True)

            ttk.Label(
                frm,
                text=f"From Email: {sender_email}   |   Resume: {os.path.basename(attachment_path)} ({len(applied_edits)} skill/point edits)",
                font=("Segoe UI", 9, "bold"),
            ).pack(anchor="w", pady=(0, 6))

            rec_row = ttk.Frame(frm)
            rec_row.pack(fill=tk.X, pady=2)
            ttk.Label(rec_row, text="To (Recruiter):", width=16).pack(side=tk.LEFT)
            rec_var = tk.StringVar(value=recipient_email)
            ttk.Entry(rec_row, textvariable=rec_var).pack(
                side=tk.LEFT, fill=tk.X, expand=True
            )

            sub_row = ttk.Frame(frm)
            sub_row.pack(fill=tk.X, pady=2)
            ttk.Label(sub_row, text="Subject:", width=16).pack(side=tk.LEFT)
            sub_var = tk.StringVar(value=subject)
            ttk.Entry(sub_row, textvariable=sub_var).pack(
                side=tk.LEFT, fill=tk.X, expand=True
            )

            ttk.Label(
                frm, text="Email Body (Sent as Rich HTML + Plain Text — Zero '**' Asterisks):"
            ).pack(anchor="w", pady=(6, 2))
            body_txt = scrolledtext.ScrolledText(
                frm, wrap=tk.WORD, height=18, font=("Consolas", 10)
            )
            body_txt.pack(fill=tk.BOTH, expand=True)
            body_txt.insert("1.0", body)

            btn_bar = ttk.Frame(frm)
            btn_bar.pack(fill=tk.X, pady=(10, 0))

            def _approve():
                result_holder["data"] = {
                    "recipient_email": rec_var.get().strip(),
                    "subject": sub_var.get().strip(),
                    "body": body_txt.get("1.0", tk.END).strip(),
                }
                win.destroy()
                done_event.set()

            def _skip():
                result_holder["data"] = None
                win.destroy()
                done_event.set()

            win.protocol("WM_DELETE_WINDOW", _skip)
            ttk.Button(btn_bar, text="Skip This JD", command=_skip).pack(side=tk.LEFT)
            ttk.Button(
                btn_bar, text="✅ Approve & Send Email Now", command=_approve
            ).pack(side=tk.RIGHT, ipadx=10, ipady=3)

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
        self.progress_bar.start(12)
        self._tick_timer()

        threading.Thread(target=self._process_tasks_streaming, args=(tasks,), daemon=True).start()

    def _process_tasks_streaming(self, tasks: list[dict]) -> None:
        batch_start = time.perf_counter()
        total_tasks = len(tasks)
        delay_sec = float(self.config.get("batch_delay_seconds") or 0)
        active_prov = self.config.get("ai_provider", "Google Gemini")
        active_mod = self.config.get("provider_models", {}).get(active_prov, "")
        all_pws = self._get_all_configured_passwords()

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

                task_t0 = time.perf_counter()
                emp_type = task["emp_type"]
                jd_text = task["jd_text"]
                resume_path = task["resume_path"]
                should_tailor = task["should_tailor"]
                convert_pdf = task["convert_pdf"]
                custom_note = task["custom_note"]
                sender_email = task["sender_email"]
                sender_password = task["sender_password"]
                signature_block = task["signature_block"]

                self._log("-" * 78)
                self._log(
                    f"▶ [{idx}/{total_tasks}] Processing [{emp_type}] (From: {sender_email or 'Not Set'})..."
                )

                try:
                    # Step 1: Fast Resume Read & Regex Email Scan
                    self._set_step_status(
                        f"[{idx}/{total_tasks}] {emp_type}: Step 1/4 — Reading resume & extracting email"
                    )
                    plain_res, _ = get_cached_resume_data(resume_path)
                    true_yrs = detect_resume_true_years(plain_res)
                    regex_emails = extract_emails_regex(jd_text, sender_email=sender_email)
                    self._log(
                        f"  • [{time.perf_counter() - task_t0:.1f}s] Step 1/4: Resume loaded "
                        f"(Locked Experience: {true_yrs or 'preserved'} yrs). "
                        f"Regex email(s): {', '.join(regex_emails) if regex_emails else 'will extract via AI'}"
                    )

                    if self._cancel_requested:
                        break

                    # Step 2: Universal Single-Shot AI Call with Auto-Failover
                    self._set_step_status(
                        f"[{idx}/{total_tasks}] {emp_type}: Step 2/4 — Calling {active_prov} ({active_mod})"
                    )
                    self._log(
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
                        log_fn=self._log,
                    )
                    self._log(
                        f"  • [{time.perf_counter() - task_t0:.1f}s] Step 2/4: "
                        f"[{ai_out['provider_used']} -> {ai_out['model_used']}] generated email & skill plan!"
                    )

                    if self._cancel_requested:
                        break

                    # Step 3: Apply 80%+ JD Skill Additions & Updates + Optional PDF Export
                    attachment_to_send = resume_path
                    applied_edits = []
                    if (should_tailor or custom_note) and ai_out.get("edits"):
                        self._set_step_status(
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
                            self._log(
                                f"  • [{time.perf_counter() - task_t0:.1f}s] Step 3/4: Applied {len(applied_edits)} skill/point change(s) "
                                f"({added_cnt} new bullet(s) added, {upd_cnt} skill/point line(s) updated — Experience & Format Locked):"
                            )
                            for e_idx, edit in enumerate(applied_edits, 1):
                                tag = edit.get("action", "EDIT")
                                self._log(
                                    f"      [{e_idx}] [{tag}] '{edit['original_text']}'\n"
                                    f"          -> '{edit['replacement_text']}'"
                                )

                    if convert_pdf and attachment_to_send.lower().endswith(".docx"):
                        self._set_step_status(
                            f"[{idx}/{total_tasks}] {emp_type}: Step 3/4 — Converting .docx to .pdf"
                        )
                        attachment_to_send = convert_docx_to_pdf_fast(attachment_to_send)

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
                        self.root.after(0, self._refresh_history_table)
                    else:
                        if not sender_email or not sender_password:
                            raise ValueError(
                                f"Sender Email or App Password for [{emp_type}] is missing in Tab 2."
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
                        )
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
                            time.sleep(delay_sec)

                except Exception as task_exc:
                    self._log(f"  ❌ Error on [{emp_type}]: {task_exc}")
                    continue

            total_dt = time.perf_counter() - batch_start
            self._log(f"🏁 Finished all {total_tasks} task(s) in {total_dt:.1f}s total.")
            self.root.after(
                0,
                lambda: (
                    self.big_timer_var.set(f"⏱ {total_dt:04.1f}s"),
                    self.status_label_var.set(
                        f"✅ Completed {total_tasks} application(s) in {total_dt:.1f}s"
                    ),
                ),
            )

        except Exception as exc:
            self._log(f"❌ Error: {exc}")
            self.root.after(
                0, lambda: self.status_label_var.set("❌ Error — check log below")
            )
        finally:
            self._is_running = False
            self.root.after(0, self._reset_action_buttons)

    def _reset_action_buttons(self) -> None:
        self.progress_bar.stop()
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

        selected_rows = [self._history_rows_cache[int(iid)] for iid in selected_ids]
        template = self.config.get("followup_template", DEFAULT_FOLLOWUP_TEMPLATE)
        override_choice = self.fu_sender_choice_var.get().strip()
        all_pws = self._get_all_configured_passwords()

        self.followup_btn.configure(state=tk.DISABLED)

        def _run_followups():
            sent_count = 0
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
                            "App Password in Tab 2 (Settings) and click Save."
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
                self.root.after(0, lambda: self.followup_btn.configure(state=tk.NORMAL))

        threading.Thread(target=_run_followups, daemon=True).start()


if __name__ == "__main__":
    root_window = tk.Tk()
    app = MedhAIApp(root_window)
    root_window.mainloop()