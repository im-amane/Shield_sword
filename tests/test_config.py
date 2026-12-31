"""Deployment config validation + env inventory completeness tests."""
import os
import re
import unittest

os.environ.setdefault("DATABASE_PATH", ":memory:")
import main  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOOD = {"BOT_TOKEN": "123456789:" + "A" * 35, "OWNER_ID": "123456789"}


class ValidateConfig(unittest.TestCase):
    def test_good_minimal_config(self):
        result = main.validate_config(dict(GOOD))
        self.assertEqual(result["errors"], [])

    def test_missing_required_named_without_values(self):
        result = main.validate_config({})
        joined = " ".join(result["errors"])
        self.assertIn("BOT_TOKEN", joined)
        self.assertIn("OWNER_ID", joined)

    def test_invalid_owner_id(self):
        for bad in ("@im_amane", "0", "-5", "abc"):
            result = main.validate_config({**GOOD, "OWNER_ID": bad})
            self.assertTrue(result["errors"], bad)

    def test_secret_value_never_in_messages(self):
        secret = "999999999:" + "S" * 35
        result = main.validate_config({**GOOD, "BOT_TOKEN": secret,
                                       "AI_API_KEY": "sk-secret-value",
                                       "AI_ENABLED": "maybe"})
        joined = " ".join(result["errors"] + result["warnings"])
        self.assertNotIn(secret, joined)
        self.assertNotIn("sk-secret-value", joined)

    def test_invalid_optional_warns_not_errors(self):
        result = main.validate_config({**GOOD,
                                       "RAID_JOINS": "abc",
                                       "AI_ENABLED": "maybe",
                                       "ADMIN_LOG_CHAT_ID": "@log",
                                       "CHANNEL_ID": "not a channel"})
        self.assertEqual(result["errors"], [])
        joined = " ".join(result["warnings"])
        for name in ("RAID_JOINS", "AI_ENABLED", "ADMIN_LOG_CHAT_ID", "CHANNEL_ID"):
            self.assertIn(name, joined)

    def test_ai_conditional_warnings(self):
        result = main.validate_config({**GOOD, "AI_ENABLED": "true"})
        self.assertIn("AI_API_KEY", " ".join(result["warnings"]))
        result = main.validate_config({**GOOD, "AI_API_KEY": "k",
                                       "AI_BASE_URL": "http://evil.example/v1"})
        self.assertIn("AI_BASE_URL", " ".join(result["warnings"]))
        # Bina key ke AI optional hai — error kabhi nahi.
        self.assertEqual(main.validate_config(dict(GOOD))["errors"], [])

    def test_conflicting_alias_and_thresholds(self):
        result = main.validate_config({**GOOD,
                                       "WELCOME_BANNER": "a",
                                       "WELCOME_PHOTO_URL": "b",
                                       "AI_REVIEW_THRESHOLD": "90",
                                       "AI_ACTION_THRESHOLD": "75",
                                       "RAID_WARN_JOINS": "60",
                                       "RAID_JOINS": "50"})
        joined = " ".join(result["warnings"])
        self.assertIn("WELCOME_BANNER", joined)
        self.assertIn("AI_REVIEW_THRESHOLD", joined)
        self.assertIn("RAID_WARN_JOINS", joined)


class EnvInventory(unittest.TestCase):
    def test_every_code_env_var_documented(self):
        env_example = open(os.path.join(ROOT, ".env.example"), encoding="utf-8").read()
        readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
        found = set()
        for fname in ("main.py", "ai_security.py"):
            src = open(os.path.join(ROOT, fname), encoding="utf-8").read()
            found |= set(re.findall(
                r'(?:environ\.get|_env_int|_env_bool)\("([A-Z_]+)"', src))
        self.assertGreater(len(found), 25)
        for var in sorted(found):
            self.assertIn(var + "=", env_example, f".env.example mein {var} missing")
            self.assertIn(f"`{var}`", readme, f"README table mein {var} missing")

    def test_no_real_looking_secrets_in_env_example(self):
        env_example = open(os.path.join(ROOT, ".env.example"), encoding="utf-8").read()
        self.assertIsNone(re.search(r"\d{6,}:[A-Za-z0-9_-]{20,}", env_example))
        self.assertNotIn("sk-", env_example)


if __name__ == "__main__":
    unittest.main()
