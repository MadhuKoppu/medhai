"""Registry of supported AI providers and their preset models."""

from __future__ import annotations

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
        "default_model": "claude-sonnet-4-5",
        "models": [
            "claude-sonnet-4-5",
            "claude-sonnet-4-5-20250929",
            "claude-haiku-4-5",
            "claude-haiku-4-5-20251001",
            "claude-opus-4-5",
            "claude-opus-4-5-20251101",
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
