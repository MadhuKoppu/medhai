#!/usr/bin/env python3
"""
MedhAI launcher.

The application lives in the `medhai_app` package:

    medhai_app/
        config.py      settings file, defaults and prompts
        providers.py   AI provider / model registry
        ai.py          multi-provider AI engine with failover
        resume.py      resume parsing, guardrails and format-preserving edits
        emailer.py     email formatting and SMTP sending
        history.py     local CSV application history
        textutil.py    shared text helpers
        discovery/     job discovery from public job APIs and your inbox
        ui/            desktop interface (one module per page)

Run with:  python medhai.py   (or: python -m medhai_app)
"""

from medhai_app.ui.app import main

if __name__ == "__main__":
    main()
