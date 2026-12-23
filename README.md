<div align="center">

# 🚀 MedhAI

### Intelligence Behind Every Opportunity.

**Job discovery · AI-assisted resume tailoring · Personalized outreach · Multi-provider AI · Application tracking**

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

It finds openings from company career pages, public job boards, job-search APIs and recruiter emails in your own inbox. It then uses your chosen AI provider to analyze job descriptions and resumes, propose tailored content, and draft application emails. You can review the output, send via your configured SMTP account, and track applications in local CSV history.

> **Current scope:** Job discovery uses public APIs and your own inbox only. It does not scrape LinkedIn, Indeed or Dice, and it never applies on your behalf. This is an assistive tool, not an ATS-score guarantee or an automatic job-application service. Review all AI-generated claims before using them. The application's 80%+ alignment language is a *target in its prompts*, not a measured or guaranteed result.

## 🖥️ Inside MedhAI

MedhAI uses a modern dark interface with sidebar navigation (switch pages with **Ctrl+1 / Ctrl+2 / Ctrl+3 / Ctrl+4**).

| Page | What you can do |
|---|---|
| **Applications** | Paste one or multiple job descriptions, pick the AI provider/model, generate application drafts, watch the live log, and optionally send emails (**Ctrl+Enter**) |
| **AI & Settings** | Select AI providers/models, configure API keys and SMTP accounts, edit signatures, and customize AI instructions (**Ctrl+S** saves) |
| **History & Follow-ups** | Search locally saved applications, revisit job descriptions, and send follow-up messages in existing email threads |
| **Job Discovery** | Search company career pages, job boards, job-search APIs and recruiter emails at once, rank results by how well they match your resume, and send the ones you pick to Applications (**F5** searches) |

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

**Job Discovery:** set what you're looking for, pick sources, and get one ranked list with a skill match against your resume. Send the jobs you pick to the Applications page in one click.

![Job Discovery page with search criteria, ranked results, and job details](assets/5_job_discovery.png)

## 🔥 Key features

- **Job discovery:** Search 340+ built-in careers sites (JPMorgan Chase, Capital One, Citi, Walmart, Amazon, Visa, NVIDIA, Stripe and more) and any other company's career page (Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Recruitee, Workday), job boards (Hacker News "Who is hiring", We Work Remotely, Remotive, Remote OK, Himalayas, Jobicy, Working Nomads, Arbeitnow), job-search APIs (Jooble, Google Jobs via SerpApi, JSearch, Adzuna, USAJobs) and recruiter JD emails in your inbox. Results are de-duplicated, ranked by skill match against your resume, and flagged as new or already applied.
- **Strict JD checks:** Every job description is read for visa sponsorship ("unable to sponsor", "No H1B/OPT"), US citizen or green-card-only requirements ("USC/GC") and security clearance (TS/SCI, polygraph, Secret, Public Trust), quoting the sentence behind each flag. You can also filter by work mode, experience level, years asked, pay, resume match and must-have or excluded JD terms. A job is never shown twice, and an Excel export separates jobs to email from jobs to apply to on the employer's site.
- **Work authorization and spam rules:** Set your status (H1B, OPT, H4-EAD, green card…) to drop every JD that rules it out, including accepted-visa lists such as "Visa: USC, GC, H4 EAD" and "visa independent only". You can also drop W2-only jobs or keep only E-Verify employers. Scams, vendor hotlists, ghost or evergreen postings, reposted old openings, unnamed companies and free-mail recruiters are skipped by default, and a block list hides any company or domain for good. Changing a filter updates the list instantly, with no new search.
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

## 🔎 Job Discovery

The **Job Discovery** page (Ctrl+4) finds openings so you don't have to paste every job description by hand. Every source is optional and read-only, and MedhAI never applies on your behalf.

### Sources

| Source | What it covers | Key needed | Recruiter email in results? |
|---|---|---|---|
| **Top employers** (built in) | 340+ careers sites read from their live feeds: large enterprises on Workday, Oracle Cloud and Amazon Jobs (banks, insurers, healthcare, defense, retail, telecom) plus tech companies on Greenhouse, Ashby, Lever and SmartRecruiters. **View list** shows them all | No | No: you apply through the posting |
| **Your companies** | Any other company that uses Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Recruitee, Workday or Oracle Cloud | No | No: you apply through the posting |
| **Hacker News "Who is hiring"** | The monthly thread where companies post roles themselves, via the public HN API | No | **Often** |
| **We Work Remotely, Remotive, Remote OK, Himalayas, Jobicy, Working Nomads, Arbeitnow** | Public job boards and feeds, mostly remote roles (Arbeitnow is mainly Europe) | No | Rarely |
| **Jooble** | Re-lists US job sites and staffing agencies, including contract/C2C roles (snippets). Its links go through sign-up sites, so it is skipped while **Skip sign-up / lead-gen sites** is on | Free [API key](https://jooble.org/api/about) | Sometimes |
| **Google Jobs (SerpApi)** | Google's job search: LinkedIn, Indeed, ZipRecruiter, Dice and company sites | [SerpApi key](https://serpapi.com/google-jobs-api) (free plan has a monthly quota) | Sometimes |
| **Adzuna** | Re-lists job sites in 19 countries (snippets). Also skipped while **Skip sign-up / lead-gen sites** is on | Free [app ID and key](https://developer.adzuna.com/) | Rarely |
| **JSearch** | Google for Jobs, which includes LinkedIn, Indeed, Glassdoor and company-site listings | Free tier on [RapidAPI](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch) | Sometimes |
| **USAJobs** | US federal government jobs | Free [API key](https://developer.usajobs.gov/) | No |
| **Recruiter emails (inbox)** | JDs that recruiters emailed to your sender accounts (the usual C2C workflow) | No: uses your existing app password over IMAP | **Yes**: the sender or Reply-To address |

LinkedIn, Indeed and Dice are **not** scraped, because their terms forbid it. SerpApi and JSearch reach their listings legitimately through Google Jobs.

**Where C2C roles come from:** employers' own careers sites list mostly full-time roles. Contract and C2C roles are posted by staffing firms, so for those turn on **Scan my inbox** and add a **SerpApi** key. **Jooble** has some too, but only with the sign-up filter off.

### How to use it

1. **What to look for:** enter job titles or keywords (comma-separated). A job matches when every word of one term appears in its title, so `data engineer` also finds "Senior Data Engineer, Platform". **Skill keywords** such as `java`, `react` or `spring boot` (and `java developer`) also match the description of technical roles, because most jobs that need Java are titled "Software Engineer" or "Backend Engineer". Jobs with the keyword in the title are listed first. Optionally add words to exclude, locations, a posted-within window and a job type.
   - **Locations:** `US` also matches US states such as "Seattle, WA". `Remote` matches any remote job, and `Remote US` matches remote jobs open to the US.
   - **Job type:** *Contract / C2C* keeps contract, C2C, 1099 and contract-to-hire roles. Most company boards don't state a type, so *Full-time / W2* also keeps unlabeled jobs.
   - **Work mode** (remote, hybrid, on-site) is read from the location and the JD. **Experience level** comes from the title (Junior/Associate, Senior/Sr/III, Lead/Staff/Principal/Architect, Manager/Director; anything else counts as Mid).
   - **Strict JD checks:** each job description is read for:

     | Check | What it finds | Filter options |
     | --- | --- | --- |
     | Visa sponsorship | "unable to sponsor", "without sponsorship now or in the future", "No H1B / OPT / CPT" and, on the other side, "visa sponsorship available" or "H1B transfer accepted" | *Exclude no-sponsorship / citizen-only* drops those JDs, plus citizen-only and clearance jobs. *Only jobs that say they sponsor* keeps only JDs that state it (few do). |
     | Citizenship | "must be a US citizen", "US citizens only", "USC/GC", "green card holders only", "US person" (ITAR) | Covered by the sponsorship filter. |
     | Security clearance | TS/SCI, polygraph, Top Secret, Secret, DOE Q/L, Public Trust, "must obtain a clearance" | *Exclude jobs that mention clearance*, *Exclude only required clearance* (keeps "clearance preferred"), or *Only clearance jobs*. |

     The **Visa** and **Clearance** columns show the result, and the job details quote the sentence behind each flag so you can check it. Equal-opportunity boilerplate ("without regard to citizenship status"), application questions ("Will you require sponsorship?") and non-visa uses ("executive sponsor") are ignored. Jobs whose JD says nothing are kept and shown as *Not stated*. When a source returns no description at all, the job shows *Unknown (no JD)* because nothing could be checked. This is pattern matching, not legal advice: read the posting before you rely on it.
   - **Max years asked**, **Min pay** (`120k`, `150000` or `65/hr`), **Min resume match %**, **Must mention** (every term must be in the JD) and **Skip if JD mentions** (for example `polygraph, w2 only`). Jobs that don't state years or pay are kept unless you tick **Only jobs that list pay**.
   - **My work authorization** (in *Visa & work authorization*) is the strictest visa filter. Pick your status and every JD that rules it out is dropped:

     | Your status | Dropped when the JD says |
     | --- | --- |
     | H1B (transfer), OPT / STEM OPT, CPT, TN / E-3, needs new sponsorship | any no-sponsorship wording, "No H1B / OPT / CPT", "visa independent only", USC/GC or citizens only, a required clearance |
     | H4-EAD, L2-EAD | "no sponsorship now or in the future", "No EAD", USC/GC or citizens only, a required clearance |
     | Green card, GC-EAD | "US citizens only", a required clearance |
     | Any status | an accepted-visa list such as "Visa: USC, GC, H4 EAD" that doesn't include it |

     An explicit "H1B transfers welcome" or "OPT/CPT OK" overrides a general no-sponsorship line, but never a citizenship or clearance rule. The **Visa** column shows *✗ Not for …*, and the job details list what each JD rules out or welcomes. **Exclude W2-only / no-C2C jobs** drops "W2 only", "No C2C", "no third parties" and "no vendors" JDs. **Only employers that use E-Verify** helps for STEM OPT. **Hide jobs with no JD to check** drops jobs whose source gave no description.
   - **Old jobs:**
     - **Hide jobs with no posted date** is on by default whenever *Posted within* is set, because an undated job could be months old.
     - For Workday, the older of the listing date and the posting's start date is used, so a reposted opening can't pass as new.
   - **Spam & ghost jobs** (each one on by default except *already emailed*):

     | Option | Skips |
     | --- | --- |
     | Possible scams | interviews on Telegram, WhatsApp or Hangouts; upfront or training fees; cheques to buy equipment; reshipping; "earn $500 a day"; requests for your SSN or bank details |
     | Vendor spam | staffing hotlists, bench-sales mail, "URGENT!!!" or "$$$" titles |
     | Ghost / evergreen postings | "General application", "Talent community", "Future opportunities", "evergreen requisition", "not tied to a current opening" |
     | Reposted old openings | the same company, title and city first found 30+ days ago but now showing a newer date |
     | Jobs that name no company | "Confidential", "Our client", blank, or a gmail/yahoo sender |
     | Recruiters with gmail / yahoo / outlook emails | JDs whose recruiter writes from a free mail address |
     | Recruiters I've already emailed | JDs from a company email domain in your History |

     The **Block list** hides a company name, an email domain or one address for good, and **Block** in the job details adds the selected job's company to it. The job details show which flag a job has and the words behind it.
   - **Filters apply instantly:** changing any criterion (posted within, location, visa rules, spam options, block list…) re-filters the results on screen at once, including results saved from an earlier session, with no new search. Only *keywords* and *sources* need **Find jobs**, because they change what is fetched.
   - **Skip jobs that only mention my keyword** (on by default) drops roles that name the keyword once in passing and share few skills with your resume.
   - **Never show a job twice** (on by default): each search adds only jobs no earlier search found. Jobs you haven't applied to or dismissed stay listed under the new ones until they are older than *Posted within*. A job counts as found if it has the same job ID, or the same company, title and city on any source, so reposts and other boards' copies are skipped too. Already-found jobs aren't downloaded again, which leaves more of each employer's download budget for new ones. **Forget found jobs** starts over.
2. **Top employers** is on by default and needs no setup. **Your companies:** add any other employer, one per line, either a **name** (MedhAI detects which system it uses) or its **careers-page URL**. **Check companies** confirms each one before you search. Workday and Oracle sites need the URL unless they are built in. For example:
   ```text
   Stripe
   https://jobs.lever.co/palantir
   https://jobs.ashbyhq.com/notion
   https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite
   ```
3. Tick the other sources you want, then press **Find jobs** (or **F5**). Sources are searched in parallel (a search stops after about four minutes, because careers sites limit how fast they can be read; employers it didn't reach are searched first next time), and **Stop** cancels the search. When nothing matches, MedhAI shows how many postings each filter removed (for example "180 were older than 'Posted within'") and what to loosen; **Source report** shows the same breakdown for every search.
4. **Review the results.** They are ranked by **skill match**, which compares the technical skills named in the job description with those on your selected resume. This is local keyword matching, not AI and not an ATS score, and jobs naming fewer than 3 recognized skills aren't scored. In the first column, `●` marks a job that is new since your last search and `✓` marks one you've already applied to (detected from History). Click a column heading to sort, or type in **Filter** to narrow the list.
5. **Act on the jobs.** Select one or more jobs (Ctrl+A selects all), then use **Send selected to Applications**:
   - **Auto by job type** sends contract and C2C jobs to the Contract panel and the rest to Full-time.
   - Each job is added with its title, location, type, pay, **posting link** and **recruiter email** (when one was found), separated by `===`.
   - The **All / Email recruiter / Apply on site** tabs above the list split the jobs. *Email recruiter* has jobs whose JD includes a recruiter address, so MedhAI can email your tailored resume. *Apply on site* has the rest: open each posting, apply on the employer's site, then click **Applied** in the job details.
   - **Open** (or double-click) opens the job in your browser. **Dismiss** (or Delete) hides it from future searches.
   - **Export ▾ → Excel workbook** saves every job that passes your filters to an `.xlsx` file, so you can work through them later. It has an *Email recruiters* sheet, an *Apply on site* sheet, an *All jobs* sheet and a *Search* sheet recording the criteria. Each job row has clickable posting and email links, a **Status** drop-down (To apply, Emailed, Applied, Interview…), the visa, clearance, pay, years and level checks, a quote of the sentence behind each flag, and the full JD. Every column can be filtered. **Export ▾ → CSV** saves only the jobs in the current tab.
   - **Source report** shows what each source returned and any errors.

**Jobs without a recruiter email:** MedhAI can still tailor your resume for them, but it can't send an email. Apply through the posting link, or add a line like `Contact: name@company.com` to the JD. The live log points you to both.

### Inbox scanning (C2C)

Turn on **Scan my inbox** to pull recruiter JD emails from the sender accounts configured under AI & Settings. It uses the same app password over IMAP (Gmail, Outlook, Yahoo, iCloud and Zoho are detected automatically).

- The mailbox is opened **read-only**: nothing is marked as read, moved, deleted or sent.
- An email only counts as a JD if it reads like one. Replies (`Re:`), job-alert and no-reply senders, newsletters and your own messages are skipped.
- MedhAI pulls the title, client, location and rate from lines such as `Location: Dallas, TX` or `Rate: $70/hr C2C`. The recruiter's **Reply-To** (or From) address becomes the contact.
- Gmail and most providers allow IMAP with an app password. Microsoft 365 work accounts often block basic IMAP login. If so, the Source report shows the error.

## 🔄 How it works

```mermaid
flowchart TD
    S[Job Discovery: career pages, boards, APIs, inbox] -->|Send selected| A
    A[Paste or receive job description] --> B[Load selected resume]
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
- **Job Discovery** sends only your search terms and location to the job sources you enable (plus your registered email to USAJobs, which its API requires, and your API keys to the services they belong to), never your resume. Skill matching runs on your computer. Found, dismissed and applied jobs, detected company boards and the last results are stored in `~/.medhai_discovery.json`. Excel exports contain recruiter emails and full JDs, so keep them private too.
- **Inbox scanning** logs in over IMAP with your app password, opens the inbox read-only, and parses emails locally. Turn it off if you don't want MedhAI to read your mailbox.

## 🗂️ Repository layout

```text
medhai/
├── medhai.py               # Launcher: python medhai.py
├── medhai_app/
│   ├── __main__.py         # Also runnable as: python -m medhai_app
│   ├── config.py           # Settings file, defaults and AI prompts
│   ├── providers.py        # AI provider / model registry
│   ├── ai.py               # Multi-provider AI engine with failover
│   ├── resume.py           # Resume parsing, guardrails, format-preserving edits, PDF export
│   ├── emailer.py          # Email formatting and pooled SMTP sending
│   ├── history.py          # Local CSV application history
│   ├── textutil.py         # Shared text helpers
│   ├── files.py            # Saves files without leaving half-written ones
│   ├── discovery/          # Job Discovery (no UI code)
│   │   ├── companies.py    #   Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Recruitee, Workday, Oracle Cloud, Amazon
│   │   ├── directory.py    #   Built-in list of 340+ careers sites with public careers feeds
│   │   ├── boards.py       #   HN Who is hiring, We Work Remotely, Remotive, Remote OK, Himalayas, Jobicy, …
│   │   ├── search_apis.py  #   Jooble, Google Jobs (SerpApi), JSearch, Adzuna, USAJobs
│   │   ├── inbox.py        #   Recruiter JD emails over read-only IMAP
│   │   ├── filters.py      #   Keyword/location filters and job-type classification
│   │   ├── eligibility.py  #   Sponsorship, citizenship, clearance, work mode, level, years and pay from each JD
│   │   ├── quality.py      #   Scam, vendor-spam, ghost-job and repost detection; block list
│   │   ├── export.py       #   Excel (.xlsx) export, standard library only
│   │   ├── skills.py       #   Local skill matching against your resume
│   │   ├── engine.py       #   Parallel search, de-duplication and ranking
│   │   └── store.py        #   Found / dismissed / applied jobs and saved results
│   └── ui/                 # Desktop interface, one module per page
│       ├── app.py          #   Window, sidebar and page wiring
│       ├── theme.py        #   Dark theme and shared widgets
│       ├── workspace.py    #   Applications page and send pipeline
│       ├── settings.py     #   AI & Settings page
│       ├── history.py      #   History & Follow-ups page
│       └── discovery.py    #   Job Discovery page
├── tests/                  # Offline tests (standard library only)
├── assets/                 # README screenshots (demo data only)
├── requirements.txt        # Python dependencies
└── README.md               # Documentation
```

Runtime files such as `sent_applications.csv` and `tailored_resumes/` are generated locally and intentionally excluded from version control.

## 🧰 Tech stack

**Python · Tkinter / ttk · python-docx · pypdf · REST APIs (urllib) · SMTP / IMAP / SSL · CSV · JSON · threading · OpenXML**

The hosted AI integrations and every job source use HTTP requests through Python's standard library. No provider-specific SDK or extra package is required for Job Discovery.

## ⚠️ Current limitations

- Desktop GUI only; no hosted web dashboard or browser extension.
- No LinkedIn, Indeed or Dice scraping and no automatic applications. JSearch covers their listings through Google for Jobs.
- Most job sources don't publish recruiter emails. Inbox scanning and some JSearch listings are the main source of sendable contacts.
- Job-type detection (contract, C2C, full-time) and skill matching are keyword-based estimates.
- Workday and Oracle careers sites that are not built in must be added by URL. Very large boards are read only up to a cap per search, to stay polite.
- Some provider model IDs in the source are presets and may be deprecated, unavailable, or renamed. Select a supported model for your provider.
- Resume edit guardrails are heuristic. They cannot guarantee truthfulness, preservation of every document element, or a specific ATS match percentage.
- Format-preserving resume edits require `.docx`; PDF parsing is primarily for reading.
- Email sending depends on SMTP server policies and valid credentials.
- The automated tests (`python -m unittest discover -s tests`) cover job filtering, settings, history and email formatting offline. They don't cover live sources, AI providers or the interface.

## 🛣️ Roadmap

- [ ] Store credentials using the OS keychain instead of plaintext JSON
- [ ] Run the automated tests in CI
- [ ] Add a structured before/after resume diff with approval per edit
- [ ] Validate AI-generated claims against source resume evidence
- [ ] Improve provider/model compatibility detection
- [x] Add anonymized screenshots
- [ ] Add a short demo GIF
- [ ] Package desktop executables for Windows/macOS/Linux
- [x] Modularize the single-file application into UI, AI, resume, email, and storage packages
- [x] Job discovery from company career pages, job boards, search APIs and recruiter emails
- [ ] Scheduled background searches with desktop notifications for new matches
- [ ] Optional AI re-ranking of discovered jobs against the full resume

## 🤝 Contributing

Feel free to leave a comment, share suggestions or ideas, report an issue, or open a pull request (PR) if you would like to contribute. All feedback and ideas are welcome. Please avoid including real resumes, recruiter email addresses, API keys, app passwords, or application history in reports and test cases.

## ⭐ Support

If this project helps you streamline your application workflow, consider **starring the repository**. Suggestions, bug reports, and contributions are welcome.

---

<div align="center">

**Built to make job-application workflows more organized, customizable, and reviewable.**

</div>


## 👤 Creator

Created by **Madhu Koppu**.

### Upgrading from an earlier version

MedhAI is now a package (`medhai_app/`), but you still launch it with `python medhai.py`, and existing settings and history are picked up unchanged. It also reads legacy `~/.jd_mailer_config.json` settings if the new `~/.medhai_config.json` does not exist, then saves a copy under the new name. Previous `~/.jd_mailer_sent_applications.csv` history remains discoverable. The original files are not deleted. Keep these files private because settings may contain plaintext credentials.
