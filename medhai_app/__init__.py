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

__version__ = "8.0.0"
