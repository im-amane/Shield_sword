"""Third-stage audit regression tests."""
import ast
import io
import json
import os
import re
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("DATABASE_PATH", ":memory:")
import ai_security
import main

ROOT = os.path.join(os.path.dirname(__file__), "..")


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class PythonCompat(unittest.TestCase):
    def test_all_sources_parse_as_python310(self):
        for rel in ("main.py", "ai_security.py", "app/main.py",
                    "bots/character_bot.py", "bots/news_bot.py",
                    "bots/support_bot.py"):
            ast.parse(read(rel), filename=rel, feature_version=(3, 10))

    def test_owner_stats_lines_values(self):
        c = main.db()
        main.record_chat(c, {"id": -1, "type": "supergroup", "title": "G"})
        main.record_chat(c, {"id": -2, "type": "channel", "title": "C"})
        joined = "\n".join(main.owner_stats_lines(c))
        self.assertIn("Groups: 1", joined)
        self.assertIn("Channels: 1", joined)
        self.assertIn("Scheduled failed: 0", joined)


class ConfigValidation(unittest.TestCase):
    def test_missing_owner_is_error_and_never_grants_owner(self):
        r = main.validate_config({"BOT_TOKEN": "123456789:" + "A" * 35})
        self.assertTrue(any("OWNER_ID" in e for e in r["errors"]))
        orig_owner, orig_api = main.OWNER_ID, main.api
        main.OWNER_ID = 0
        main.api = lambda m, **kw: {"ok": True, "result": {"status": "member"}}
        main._admin_cache.clear()
        try:
            self.assertFalse(main.is_admin(-5, 0))
            self.assertFalse(main.is_admin(-5, 123))
        finally:
            main.OWNER_ID, main.api = orig_owner, orig_api
            main._admin_cache.clear()

    def test_secret_never_echoed_and_new_vars_validated(self):
        secret = "123456789:" + "B" * 35
        r = main.validate_config({
            "BOT_TOKEN": secret, "OWNER_ID": "42",
            "MEDIA_RETENTION_DAYS": "notanint",
            "AI_PROVIDER_THRESHOLD": "101"})
        self.assertNotIn(secret, json.dumps(r))
        text = json.dumps(r)
        self.assertIn("MEDIA_RETENTION_DAYS", text)
        self.assertIn("AI_PROVIDER_THRESHOLD", text)

    def test_env_inventory_matches_code_docs_and_example(self):
        env_example = read(".env.example")
        readme = read("README.md")
        found = set()
        for rel in ("main.py", "ai_security.py"):
            found |= set(re.findall(
                r'(?:environ\.get|_env_int|_env_bool)\("([A-Z_]+)"', read(rel)))
        self.assertIn("MEDIA_RETENTION_DAYS", found)
        self.assertIn("AI_PROVIDER_THRESHOLD", found)
        for var in sorted(found):
            self.assertIn(var + "=", env_example, var)
            self.assertIn("`" + var + "`", readme, var)


class ScheduledFailure(unittest.TestCase):
    def setUp(self):
        self.c = main.db()
        self.orig = (main.api, main.OWNER_ID, main.send)
        main.OWNER_ID = 7
        main.api = lambda m, **kw: None
        self.sent = []
        main.send = lambda chat_id, text, **kw: self.sent.append(
            (chat_id, text, kw))

    def tearDown(self):
        main.api, main.OWNER_ID, main.send = self.orig

    def test_final_failure_notifies_owner_once_and_record_visible(self):
        pid = main.add_scheduled(self.c, -5, "@chan", "hello", 100, 7)
        now = 1000
        for _ in range(3):
            main.sweep_scheduled(self.c, now=now)
            now += 1000
        row = self.c.execute(
            "SELECT done,attempts,last_error,failed_at,failure_notified "
            "FROM scheduled_posts WHERE id=?", (pid,)).fetchone()
        self.assertEqual((row[0], row[1]), (1, 3))
        self.assertIn("final", row[2])
        self.assertGreater(row[3], 0)
        self.assertEqual(row[4], 1)
        alerts = [s for s in self.sent if s[0] == 7]
        self.assertEqual(len(alerts), 1)
        self.assertIn("#" + str(pid), alerts[0][1])
        self.assertIn("@chan", alerts[0][1])
        self.assertEqual(alerts[0][2].get("banner"), "alert")
        main.sweep_scheduled(self.c, now=now + 10000)
        self.assertEqual(len([s for s in self.sent if s[0] == 7]), 1)
        main.send = self.orig[2]
        text, _kb = main.menu_page("scheduled", self.c, -5,
                                   {"id": 7}, is_admin_user=True)
        self.assertIn("Final failed", text)
        self.assertIn("#" + str(pid), text)


class MediaRetention(unittest.TestCase):
    def setUp(self):
        self.c = main.db()
        self.orig_days = main.MEDIA_RETENTION_DAYS
        main.MEDIA_RETENTION_DAYS = 90

    def tearDown(self):
        main.MEDIA_RETENTION_DAYS = self.orig_days

    def test_old_deleted_recent_kept_duplicate_still_detected(self):
        now = int(time.time())
        self.c.execute("INSERT INTO media_seen VALUES(?,?,?,?,?)",
                       (-5, "old", 8, 1, now - 100 * 86400))
        self.c.execute("INSERT INTO media_seen VALUES(?,?,?,?,?)",
                       (-5, "recent", 8, 2, now - 10 * 86400))
        self.c.commit()
        self.assertEqual(main.sweep_media_retention(self.c, now=now), 1)
        rows = [r[0] for r in self.c.execute(
            "SELECT file_unique_id FROM media_seen")]
        self.assertEqual(rows, ["recent"])
        self.assertTrue(main.record_media(self.c, -5, "recent", 9, 99))
        self.c.execute("INSERT INTO media_seen VALUES(?,?,?,?,?)",
                       (-5, "old2", 8, 3, now - 100 * 86400))
        self.c.commit()
        self.assertEqual(main.sweep_media_retention(self.c, now=now + 60), 0)
        self.assertEqual(
            main.sweep_media_retention(self.c, now=now + 60, force=True), 1)

    def test_retention_zero_keeps_everything(self):
        main.MEDIA_RETENTION_DAYS = 0
        now = int(time.time())
        self.c.execute("INSERT INTO media_seen VALUES(?,?,?,?,?)",
                       (-5, "ancient", 8, 1, now - 3650 * 86400))
        self.c.commit()
        self.assertEqual(
            main.sweep_media_retention(self.c, now=now, force=True), 0)
        self.assertEqual(self.c.execute(
            "SELECT COUNT(*) FROM media_seen").fetchone()[0], 1)


class AiRepeatAndCoverage(unittest.TestCase):
    def setUp(self):
        ai_security._cache.clear()
        ai_security._calls.clear()
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        for k in list(os.environ):
            if k.startswith("AI_"):
                del os.environ[k]

    def tearDown(self):
        self.env.stop()

    def test_repeat_count_two_adds_context_not_spam_alone(self):
        plain = ai_security.heuristic_assess("hello doston", repeat_count=2)
        self.assertLess(plain["risk"], 45)
        self.assertIn("same message repeated", plain["reasons"])
        risky = ai_security.heuristic_assess(
            "urgent, join dm now @someone", repeat_count=2)
        once = ai_security.heuristic_assess("urgent, join dm now @someone")
        self.assertGreater(risky["risk"], once["risk"])

    def test_gift_card_and_wallet_scams_and_normal_chat(self):
        self.assertGreaterEqual(ai_security.assess(
            "Pay with gift card to unlock your prize")["risk"], 35)
        self.assertGreaterEqual(ai_security.assess(
            "Send payment to bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh")["risk"], 35)
        for text in ("Gift card se game kharida kal",
                     "Admin, please pin the rules",
                     "Crypto market aaj down hai bhai"):
            self.assertEqual(ai_security.assess(text)["decision"], "allow", text)

    def test_provider_threshold_configurable(self):
        os.environ["AI_API_KEY"] = "test-key"
        calls = []

        def opener(req, timeout=None):
            calls.append(req)
            payload = {"choices": [{"message": {"content": json.dumps(
                {"risk": 10, "categories": [], "explanation": "ok"})}}]}
            return FakeResp(json.dumps(payload).encode())

        ai_security.assess("urgent, limited time", opener=opener)
        self.assertEqual(calls, [])
        os.environ["AI_PROVIDER_THRESHOLD"] = "10"
        ai_security.assess("urgent, limited time", opener=opener)
        self.assertEqual(len(calls), 1)

    def test_repeat_context_reaches_ai_in_group_guard(self):
        orig_api, orig_owner = main.api, main.OWNER_ID
        main.OWNER_ID = 7
        main._admin_cache.clear()
        main.dup_guard.seen.clear()
        main.flood.hits.clear()
        main.api = lambda m, **kw: {"ok": True, "result": {"status": "member"}}
        c = main.db()
        main.upsert_member(c, -5, {"id": 8, "first_name": "New"},
                           now=int(time.time()) - 30 * 86400, verified=True)
        text = "urgent, join dm now @someone"
        try:
            for mid in (10, 11):
                main.handle({"message_id": mid,
                             "chat": {"id": -5, "type": "supergroup"},
                             "from": {"id": 8, "first_name": "New"},
                             "text": text}, c)
            reviews = c.execute(
                "SELECT COUNT(*) FROM audit WHERE action='ai-review'"
            ).fetchone()[0]
            self.assertEqual(reviews, 1)
        finally:
            main.api, main.OWNER_ID = orig_api, orig_owner
            main._REPLY_CTX.clear()


class BotsIsolation(unittest.TestCase):
    def test_sibling_bots_not_started_by_sentinel(self):
        railway = read("railway.json")
        self.assertIn("python -m app.main", railway)
        self.assertNotIn("bots/", railway)
        src = read("main.py")
        self.assertNotIn("import bots", src)
        self.assertNotIn("from bots", src)
        for name in ("character_bot.py", "news_bot.py", "support_bot.py"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "bots", name)))


if __name__ == "__main__":
    unittest.main()
