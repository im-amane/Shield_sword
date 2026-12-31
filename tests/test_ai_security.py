import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("DATABASE_PATH", ":memory:")
import ai_security
import main


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def provider_reply(risk=90, categories=("scam",), explanation="ai says scam"):
    payload = {"choices": [{"message": {"content": json.dumps(
        {"risk": risk, "categories": list(categories),
         "explanation": explanation})}}]}
    return lambda req, timeout=None: FakeResp(json.dumps(payload).encode())


class AiHeuristics(unittest.TestCase):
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

    def test_normal_message_allowed(self):
        r = ai_security.assess("Kal episode kab aayega bhai?")
        self.assertEqual(r["decision"], "allow")
        self.assertLess(r["risk"], 45)

    def test_phishing_scam_high_risk(self):
        r = ai_security.assess(
            "Urgent! Verify your account and send OTP to claim free crypto bonus "
            "https://secure-verify.example.com/login")
        self.assertGreaterEqual(r["risk"], 75)
        self.assertEqual(r["decision"], "action")
        self.assertIn("phishing", r["categories"])

    def test_missing_key_heuristic_only(self):
        r = ai_security.assess("Send your password to unlock account")
        self.assertEqual(r["source"], "heuristic")

    def test_provider_used_only_when_suspicious(self):
        os.environ["AI_API_KEY"] = "test-key"
        calls = []

        def opener(req, timeout=None):
            calls.append(req)
            return provider_reply()(req, timeout)

        ai_security.assess("hello doston, kaise ho", opener=opener)
        self.assertEqual(calls, [])  # normal message provider ko nahi gaya
        r = ai_security.assess("claim free crypto bonus now", opener=opener)
        self.assertEqual(len(calls), 1)
        self.assertEqual(r["source"], "ai+heuristic")
        self.assertGreaterEqual(r["risk"], 90)
        # cache: dusri baar provider call nahi
        ai_security.assess("claim free crypto bonus now", opener=opener)
        self.assertEqual(len(calls), 1)

    def test_provider_failure_falls_back(self):
        os.environ["AI_API_KEY"] = "bad-key"

        def boom(req, timeout=None):
            raise TimeoutError("slow")

        r = ai_security.assess("claim free crypto bonus, send OTP",
                               opener=boom)
        self.assertEqual(r["source"], "heuristic")
        self.assertGreater(r["risk"], 0)  # heuristic phir bhi kaam karta hai

    def test_thresholds_configurable(self):
        os.environ["AI_REVIEW_THRESHOLD"] = "10"
        os.environ["AI_ACTION_THRESHOLD"] = "20"
        r = ai_security.assess("urgent, limited time offer")
        self.assertIn(r["decision"], ("review", "action"))


class AiIntegration(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.orig_api, self.orig_owner = main.api, main.OWNER_ID
        main.OWNER_ID = 7
        main._admin_cache.clear()
        main.api = lambda m, **kw: (self.calls.append((m, kw)),
            {"ok": True, "result": {"status": "member"}})[1]
        self.c = main.db()
        main.pending_captcha.clear()

    def tearDown(self):
        main.api, main.OWNER_ID = self.orig_api, self.orig_owner
        main._REPLY_CTX.clear()

    def msg(self, text, uid=8, mid=10, chat_type="supergroup"):
        return {"message_id": mid, "chat": {"id": -5, "type": chat_type},
                "from": {"id": uid, "first_name": "New"}, "text": text}

    def test_ai_high_risk_deleted_and_strike(self):
        main.handle(self.msg(
            "Urgent verify your account, send OTP and claim free crypto bonus"),
            self.c)
        methods = [m for m, _ in self.calls]
        self.assertIn("deleteMessage", methods)
        row = self.c.execute(
            "SELECT count FROM strikes WHERE chat_id=-5 AND user_id=8").fetchone()
        self.assertIsNotNone(row)

    def test_private_and_group_start_differ(self):
        main.handle(self.msg("/start", uid=99, chat_type="private"), self.c)
        private = str(self.calls)
        self.calls.clear()
        main.handle(self.msg("/start", uid=99), self.c)
        group = str(self.calls)
        self.assertIn("Sentinel online hai", private)
        self.assertIn("duty par hai", group)

    def test_captcha_persistence(self):
        main._captcha_save(self.c, -5, 8, 5, 9999999999)
        main.pending_captcha.clear()  # restart jaisa
        main._captcha_load(self.c)
        self.assertEqual(main.pending_captcha[(-5, 8)][0], 5)
        main._captcha_clear(self.c, -5, 8)
        main.pending_captcha.clear()
        main._captcha_load(self.c)
        self.assertNotIn((-5, 8), main.pending_captcha)

    def test_raid_persistence(self):
        main.raid_guard.set_raid(-5, True)
        main._raid_save(self.c, -5)
        main.raid_guard.raid_until.clear()
        main._raid_load(self.c)
        self.assertTrue(main.raid_guard.in_raid(-5))
        main.raid_guard.set_raid(-5, False)
        main._raid_save(self.c, -5)

    def test_scheduled_retry_then_done(self):
        import time
        pid = main.add_scheduled(self.c, -5, "@chan", "hello post",
                                 int(time.time()) - 10, 7)
        main.api = lambda m, **kw: (self.calls.append((m, kw)),
                                    {"ok": False})[1]
        main.sweep_scheduled(self.c, now=time.time())
        row = self.c.execute(
            "SELECT done,attempts FROM scheduled_posts WHERE id=?",
            (pid,)).fetchone()
        self.assertEqual(row, (0, 1))  # fail par post khoya nahi, retry pending
        main.api = lambda m, **kw: (self.calls.append((m, kw)),
                                    {"ok": True, "result": {}})[1]
        self.c.execute("UPDATE scheduled_posts SET due=0 WHERE id=?", (pid,))
        self.c.commit()
        main.sweep_scheduled(self.c, now=time.time())
        row = self.c.execute(
            "SELECT done FROM scheduled_posts WHERE id=?", (pid,)).fetchone()
        self.assertEqual(row[0], 1)


if __name__ == "__main__":
    unittest.main()
