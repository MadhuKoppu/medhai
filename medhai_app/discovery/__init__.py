"""
Job discovery: find openings from public sources and send them to the Applications page.

Sources (all optional, all read-only):
- companies.py   company career pages via public ATS APIs (Greenhouse, Lever, Ashby,
                 SmartRecruiters, Workable, Recruitee, Workday) - no key needed
- boards.py      open job boards (Remotive, Remote OK, Himalayas, Arbeitnow) - no key needed
- search_apis.py Adzuna, JSearch (Google for Jobs) and USAJobs - free API key needed
- inbox.py       recruiter JD emails in your own inbox over IMAP (read-only)

LinkedIn, Indeed and Dice are not scraped: their terms forbid it. JSearch covers
LinkedIn/Indeed listings legitimately through Google for Jobs.
"""
