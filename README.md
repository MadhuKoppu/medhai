<div align="center">

# 🚀 MedhAI

### Intelligence Behind Every Opportunity.

**AI-assisted resume tailoring · Personalized outreach · Multi-provider AI · Application tracking**

Created by **Madhu Koppu**

Repository: https://github.com/MadhuKoppu/medhai

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Desktop](https://img.shields.io/badge/UI-Tkinter-7952B3)
![AI](https://img.shields.io/badge/AI-Multi--Provider-0F766E)
![Status](https://img.shields.io/badge/Status-Local%20Desktop%20App-2563EB)

*A local-first Python desktop tool for people who want more control over how they tailor resumes, contact recruiters, and manage follow-ups.*

</div>

---

## ✨ Meet MedhAI

Applying for jobs often means repeating the same steps: read the job description, identify relevant skills, adjust a resume, draft a recruiter email, attach the right document, and remember when to follow up. **MedhAI brings those steps together in one Tkinter application.**

It uses your chosen AI provider to analyze job descriptions and resumes, propose tailored content, and draft application emails. You can review the output, send via your configured SMTP account, and track applications in local CSV history.

> **Current scope:** Automated job discovery and scraping are planned features, not implemented yet. This is an assistive tool, not an ATS-score guarantee or an automatic job-application service. Review all AI-generated claims before using them. The application's 80%+ alignment language is a *target in its prompts*, not a measured or guaranteed result.

## 🖥️ Inside MedhAI

MedhAI uses a modern dark interface with sidebar navigation (switch pages with **Ctrl+1 / Ctrl+2 / Ctrl+3**).

| Page | What you can do |
|---|---|
| **Applications** | Paste one or multiple job descriptions, pick the AI provider/model, generate application drafts, watch the live log, and optionally send emails (**Ctrl+Enter**) |
| **AI & Settings** | Select AI providers/models, configure API keys and SMTP accounts, edit signatures, and customize AI instructions (**Ctrl+S** saves) |
| **History & Follow-ups** | Search locally saved applications, revisit job descriptions, and send follow-up messages in existing email threads |

### 📸 Screenshots

> All screenshots use demo data only. No real accounts, keys, or applications are shown.

**Applications:** paste job descriptions for contract and full-time roles, generate drafts, and follow each step in the live log, including the resume edits.

![Applications page with job descriptions and live log](assets/1_applications.png)

**AI & Settings:** choose an AI provider and model, configure SMTP email delivery, and connect sender accounts.

![AI & Settings page with provider, email delivery, and sender accounts](assets/2_ai_settings.png)

**Signatures & AI instructions:** edit the signature for each workflow, and the prompts used by the email writer and resume tailor.

![Signatures and editable AI instructions](assets/3_ai_instructions.png)

**History & Follow-ups:** search past applications, view the saved job description, and send a follow-up in the original email thread.

![History & Follow-ups page](assets/4_history_followups.png)

## 🔥 Key features

- **Multi-provider AI:** Provider adapters for Google Gemini, OpenAI, Anthropic, Groq, DeepSeek, xAI, OpenRouter, Mistral, Perplexity, Cohere, Ollama, and custom OpenAI-compatible APIs. Availability of specific models depends on the provider and your account.
- **Job-description-aware drafting:** Generates an email subject, recipient suggestion, and application body using resume and job description context.
- **Resume tailoring:** Proposes technical skill and bullet edits. For `.docx` files, the code attempts to retain existing paragraph and run formatting using `python-docx` and OpenXML cloning.
- **Experience guardrails:** Includes checks intended to avoid changing stated years of experience and protected role/date headers. **These checks are not a complete factual verification system.**
- **Multiple employment workflows:** Separate C2C and W2/full-time configurations, signatures, resumes, and sender accounts.
- **Batch job descriptions:** Separate multiple JDs with a line containing `===`.
- **Email delivery:** SMTP support with presets for Gmail, Outlook/Office 365, Yahoo, iCloud, Zoho, and custom servers.
- **Human review controls:** Dry-run, review-before-send, and duplicate-recipient safeguards are available in settings.
- **Local application history:** CSV-based history, duplicate handling, saved JD references, and threaded follow-ups using message IDs.
- **Optional PDF conversion:** Can attempt conversion from Word using available local conversion tools.

## ⚡ Quick start

### Prerequisites

- Python **3.10 or newer** (uses modern Python type hints)
- Tkinter (usually included with standard Python desktop installations; on some Linux systems install `python3-tk` separately)
- An API key for a supported hosted AI provider **or** a locally running Ollama server
- An SMTP account and appropriate app password/credentials **only if you plan to send emails**

### 1. Clone and install

```bash
git clone https://github.com/MadhuKoppu/medhai.git
cd medhai
python -m venv .venv
```

Activate the environment:

**Windows (PowerShell)**

```powershell
.venv\Scripts\Activate.ps1
```

**macOS / Linux**

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

For optional Word-to-PDF conversion:

```bash
python -m pip install docx2pdf
```

PDF conversion may require Microsoft Word or LibreOffice, depending on your operating system and conversion path.

### 2. Launch the desktop app

```bash
python medhai.py
```

### 3. Configure your workflow

1. Open **AI & Settings** in the sidebar.
2. Select an AI provider and model, then enter your API key (or configure local Ollama).
3. Configure the appropriate C2C or W2 sender account if you want to send email.
4. Select your resume. Use **`.docx`** when enabling format-preserving tailoring; PDF resumes can be read but not surgically edited.
5. Start with **Preview only (dry run)** and **Review before sending** enabled on the Applications page.
6. Paste a job description on the **Applications** page, click **Generate preview**, and inspect the result.
7. Only enable real sending after confirming the recipient, message, and attachment.

### AI & Settings setup, step by step

The **AI & Settings** page contains the AI provider, email, sender-account, signature, and prompt settings. You can use the app to draft content without configuring email; set up SMTP only if you intend to send messages.

#### Choose an AI provider and add its API key

1. On **AI & Settings**, select a provider in the **AI provider** card.
2. Create an API key in that provider's official account dashboard. For example:
   - Google Gemini: [Google AI Studio API keys](https://aistudio.google.com/apikey)
   - OpenAI: [OpenAI API keys](https://platform.openai.com/api-keys)
   - Anthropic: [Anthropic Console](https://console.anthropic.com/)
   - For other hosted providers, use the provider's official developer console.
3. Paste the key into **API key** and choose a model available to your account. MedhAI keeps a separate key and model selection for each provider.
4. If using **Custom OpenAI-Compatible API**, also enter the provider's chat-completions endpoint in **Custom API URL**.
5. Click **Test connection** to check the selected provider/model and credentials. Click **Save settings** (or press Ctrl+S) to save your changes.

API access may require billing or have usage limits. Keep keys private. Prompts, resume content, and job descriptions may be sent to the selected hosted provider. For local Ollama, install Ollama, start its local service, and download a model in PowerShell, for example:

```powershell
ollama pull llama3.2
```

Then select **Ollama (Local Free Offline AI)** and a model that is installed locally. No hosted API key is needed for Ollama.

#### Set up Gmail sending with an App Password

MedhAI's **Set & test** action checks an App Password on ports 465 and 587 (against `smtp.gmail.com` for Gmail addresses, or your configured SMTP host otherwise), then saves it if either connection succeeds. Gmail App Passwords must be exactly 16 characters.

1. Sign in to the Google Account you want MedhAI to send from.
2. Enable **2-Step Verification** in Google Account security settings.
3. Open Google's [App passwords page](https://myaccount.google.com/apppasswords). If the option is unavailable, check your account's security restrictions or ask your Google Workspace administrator; some account types or policies do not permit app passwords.
4. Create an app password for MedhAI and copy the generated 16-character value. Do **not** use your normal Google password.
5. In the **Sender accounts** card, enter that Gmail address under **Contract (C2C)** or **Full-time / W2**, then click the corresponding **Set & test** button.
6. Paste the generated app password in the dialog and click **Test & save**. A successful test saves the password to MedhAI's local configuration. You can also use **Clear** to remove a value.

Use the C2C fields for contract applications and the W2/FT fields for full-time applications. Configure only the account(s) you intend to use. The optional **Additional accounts** fields add another sender account with **Add account**. **Test login (465 & 587)** checks configured sender logins; **Send test email to myself** sends a real test message to each configured sender's own address.

#### Configure email and the rest of AI & Settings

- **Provider preset / SMTP host / Port:** Choose Gmail, Outlook/Office 365, Yahoo, iCloud, or Zoho, or enter your provider's SMTP host and port under **Custom SMTP Server**. Your email provider or administrator can confirm the correct server settings and whether SMTP access is allowed.
- **Allow unverified TLS:** Off by default. TLS certificates are always verified; enable this only if antivirus or a corporate proxy intercepts TLS and verified connections fail, because an unverified connection can expose your password.
- **Delay between emails:** Sets the pause between messages in a batch. Keep a reasonable delay and follow your email provider's sending limits.
- **C2C / W2/FT signatures:** Edit the signature blocks appended to emails in each workflow. Replace placeholder name, email, and phone details before sending.
- **Email Writer and Resume Tailoring instructions:** Adjust the AI prompt text if needed. These are instructions to the model, not factual validation; review generated emails and resume edits.
- **Save settings:** Saves the settings to `~/.medhai_config.json`. The app also persists some provider selections as you change them. Credentials in this file are stored in plaintext; see [Privacy and security](#-privacy-and-security).
- **Show API keys & passwords:** Secrets are hidden by default. Keep them hidden when others can see your screen, and avoid screenshots or screen sharing while credentials are visible.

For a safe first run, configure an AI provider, select a resume and generate a draft without sending email. Then configure email only if needed, test the login, and carefully review each message and attachment before enabling live sending.

## 🔄 How it works

```mermaid
flowchart TD
    A[Paste job description] --> B[Load selected resume]
    B --> C[Analyze with chosen AI provider]
    C --> D[Generate personalized email]
    C --> E[Propose resume edits]
    E --> F[Create tailored resume copy]
    D --> G{Review or dry run?}
    F --> G
    G -->|Preview| H[Inspect generated content]
    G -->|Send enabled| I[Send via SMTP]
    I --> J[Record local CSV history]
    J --> K[Follow up in email thread]
```

### Example input

```text
Senior Data Engineer — Remote
Required: Python, SQL, Apache Kafka, Azure Databricks, ETL pipelines
Contact: recruiter@example.com
===
Analytics Engineer — Hybrid
Required: dbt, Snowflake, SQL, data modeling
Contact: hiring@example.com
```

The app treats the two sections as separate job descriptions. Actual output depends on your resume, prompt configuration, AI provider, and selected workflow.

## 🔐 Privacy and security

**Read this before using the application with real credentials or personal information.**

- The application saves its settings in **`~/.medhai_config.json`**, including API keys and SMTP app passwords **in plaintext**. Protect this file with operating-system permissions; do not share or commit it. This is a known limitation and a priority for future improvement.
- The app also stores application history in local CSV files, which can include recruiter addresses, subjects, and full job-description text. Keep these files private.
- Job descriptions and resume content may be sent to your chosen external AI provider. Review that provider's privacy and data-retention terms before using sensitive information.
- **Cross-provider fallback** is configurable. Disable it if you do not want requests routed to another configured provider.
- Sending email is a real external action. Use dry-run and review modes until you understand the workflow.
- The current SMTP code supports fallback credential attempts. Do not configure unrelated account credentials unless you understand this behavior.
- No credential encryption, OAuth flow, or automated security audit is claimed for this release.

## 🗂️ Repository layout

```text
medhai/
├── assets/             # README screenshots (demo data only)
├── medhai.py       # Desktop UI, AI adapters, tailoring, SMTP, history
├── requirements.txt    # Python dependencies
├── .gitignore          # Excludes private data and generated files
└── README.md           # Documentation
```

Runtime files such as `sent_applications.csv` and `tailored_resumes/` are generated locally and intentionally excluded from version control.

## 🧰 Tech stack

**Python · Tkinter / ttk · python-docx · pypdf · REST APIs (urllib) · SMTP / SSL · CSV · JSON · threading · OpenXML**

The hosted AI integrations use HTTP requests through Python's standard library; no provider-specific AI SDK is required.

## ⚠️ Current limitations

- Desktop GUI only; no hosted web dashboard or browser extension.
- No built-in automated job-board scraping or direct LinkedIn/Indeed applications.
- Some provider model IDs in the source are presets and may be deprecated, unavailable, or renamed. Select a supported model for your provider.
- Resume edit guardrails are heuristic. They cannot guarantee truthfulness, preservation of every document element, or a specific ATS match percentage.
- Format-preserving resume edits require `.docx`; PDF parsing is primarily for reading.
- Email sending depends on SMTP server policies and valid credentials.
- There is no comprehensive automated test suite included in this initial public-ready packaging.

## 🛣️ Roadmap

- [ ] Store credentials using the OS keychain instead of plaintext JSON
- [ ] Add automated tests and CI checks
- [ ] Add a structured before/after resume diff with approval per edit
- [ ] Validate AI-generated claims against source resume evidence
- [ ] Improve provider/model compatibility detection
- [x] Add anonymized screenshots
- [ ] Add a short demo GIF
- [ ] Package desktop executables for Windows/macOS/Linux
- [ ] Modularize the single-file application into UI, AI, resume, email, and storage packages

## 🤝 Contributing

Feel free to leave a comment, share suggestions or ideas, report an issue, or open a pull request (PR) if you would like to contribute. All feedback and ideas are welcome. Please avoid including real resumes, recruiter email addresses, API keys, app passwords, or application history in reports and test cases.

## ⭐ Support

If this project helps you streamline your application workflow, consider **starring the repository**. Suggestions, bug reports, and contributions are welcome.

---

<div align="center">

**Built to make job-application workflows more organized, customizable, and reviewable.**

</div>


## 🔭 Roadmap: intelligent job discovery

Future versions aim to add compliant job discovery through supported job-board APIs, public company career pages, normalized job listings, deduplication, and relevance ranking. Any application submission should remain under user control. These features are **planned, not available in the current release**.

## 👤 Creator

Created by **Madhu Koppu**.

### Upgrading from an earlier version

MedhAI reads legacy `~/.jd_mailer_config.json` settings if the new `~/.medhai_config.json` does not exist, then saves a copy under the new name. Previous `~/.jd_mailer_sent_applications.csv` history remains discoverable. The original files are not deleted. Keep these files private because settings may contain plaintext credentials.
