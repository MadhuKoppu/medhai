"""Offline tests for settings, history, email and answer parsing. Run with: python -m unittest discover -s tests"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from medhai_app import config, emailer, files, history
from medhai_app.ai import parse_ai_json_response
from medhai_app.textutil import recruiter_emails


class TempDir(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)


class SettingsTests(TempDir):
    def setUp(self):
        super().setUp()
        self.path = self.dir / "config.json"
        for name, value in (("CONFIG_PATH", self.path), ("LEGACY_CONFIG_PATH", self.dir / "old.json")):
            patcher = mock.patch.object(config, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_save_and_load(self):
        config.save_config({"c2c_sender_email": "me@x.com"})
        self.assertEqual(config.load_config()["c2c_sender_email"], "me@x.com")
        self.assertEqual([p.name for p in self.dir.iterdir()], ["config.json"])

    def test_broken_file_is_kept(self):
        self.path.write_text('{"c2c_sender_email": "me@x.com", ', encoding="utf-8")
        with mock.patch("builtins.print"):
            config.load_config()
        self.assertIn("me@x.com", (self.dir / "config.json.broken").read_text(encoding="utf-8"))

    def test_chosen_provider_survives_a_restart(self):
        saved = {"ai_provider": "Google Gemini", "provider_api_keys": {"Anthropic (Claude)": "k"}, "prompt_version": 5}
        self.path.write_text(json.dumps(saved), encoding="utf-8")
        cfg = config.load_config()
        self.assertEqual(cfg["ai_provider"], "Anthropic (Claude)")
        cfg["ai_provider"] = "Google Gemini"
        config.save_config(cfg)
        self.assertEqual(config.load_config()["ai_provider"], "Google Gemini")


class SafeWriteTests(TempDir):
    def swap(self, refusals):
        path = self.dir / "a.json"
        path.write_text("old")
        real, left = files.os.replace, [refusals]

        def flaky(src, dst):
            left[0] -= 1
            if left[0] >= 0:
                raise PermissionError("in use")
            real(src, dst)

        with mock.patch.object(files.os, "replace", flaky), mock.patch.object(files, "SWAP_WAIT_SECONDS", 0):
            files.write_safely(path, "new")
        self.assertEqual(path.read_text(), "new")
        self.assertEqual([p.name for p in self.dir.iterdir()], ["a.json"])

    def test_brief_refusal_is_retried(self):
        self.swap(2)

    def test_lasting_refusal_still_saves(self):
        self.swap(10_000)


class HistoryTests(TempDir):
    def test_very_long_jd_does_not_drop_rows(self):
        path = self.dir / "sent.csv"
        rows = [{"recipient_email": f"r{i}@x.com", "subject": "s", "jd_text": "x" * (200_000 if i == 1 else 5)}
                for i in range(3)]
        with mock.patch.object(history, "PRIMARY_HISTORY_CSV_PATH", path), \
                mock.patch.object(history, "BACKUP_HISTORY_CSV_PATH", path):
            history._write_all_history_to_targets(rows, {"custom_csv_path": ""})
        self.assertEqual(len(history._read_single_csv_file(path)), 3)


class RecipientTests(unittest.TestCase):
    def test_skips_own_and_non_recruiter_addresses(self):
        text = "me@x.com accommodations@acme.com no-reply@acme.com helpdesk@acme.com jane@staffing.com"
        self.assertEqual(recruiter_emails(text, {"Me@x.com"}), ["jane@staffing.com"])
        self.assertEqual(recruiter_emails("Need help? accommodations@acme.com"), [])

    def test_real_recruiters_are_kept(self):
        for addr in ("careers@acme.com", "adam@acme.com", "helpfulhiring@acme.com", "jobs@mediagroup.com"):
            self.assertEqual(recruiter_emails(f"Send to {addr}."), [addr])


class EmailTests(unittest.TestCase):
    def test_subject_with_a_line_break_still_sends(self):
        server = mock.Mock()
        with mock.patch.object(emailer, "_open_authenticated_smtp_connection", return_value=server):
            emailer.send_email_with_attachment("smtp.x.com", 587, "a@x.com", "p", "b@y.com", "Java\nDeveloper", "Hi")
        self.assertEqual(server.send_message.call_args[0][0]["Subject"], "Java Developer")

    def test_bullet_links_are_not_split(self):
        out = emailer.convert_plain_email_to_rich_html("- https://me.dev/x\n- Backend: Java")
        self.assertIn("https://me.dev/x", out)
        self.assertIn("<b>Backend:</b> Java", out)


class AnswerParsingTests(unittest.TestCase):
    def test_real_line_breaks_inside_strings(self):
        self.assertEqual(parse_ai_json_response('```json\n{"body": "Hi,\nBye"}\n```')["body"], "Hi,\nBye")

    def test_list_wrapped_and_non_object(self):
        self.assertEqual(parse_ai_json_response('[{"a": 1}]'), {"a": 1})
        with self.assertRaises(ValueError):
            parse_ai_json_response("42")


if __name__ == "__main__":
    unittest.main()
