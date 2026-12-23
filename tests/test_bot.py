import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["DATABASE_PATH"] = ":memory:"
import main

class T(unittest.TestCase):
    def test_rank(self):
        self.assertEqual(main.rank_for_xp(0), "Genin")
        self.assertEqual(main.rank_for_xp(500), "Chunin")
        self.assertEqual(main.rank_for_xp(2000), "Jonin")
        self.assertEqual(main.rank_for_xp(9999), "Hokage")
    def test_id_pr32(self):
        t = main.id_text(-100123, 456, "amane")
        self.assertIn("Chat ID: `-100123`", t); self.assertIn("User ID: `456`", t)
    def test_filters(self):
        self.assertTrue(main.contains_link("join t.me/x"))
        self.assertFalse(main.contains_link("naruto best hai"))
        self.assertTrue(main.contains_bad_word("ye spamword hai", ["spamword"]))
    def test_flood(self):
        f = main.FloodGuard(limit=3, window=10)
        self.assertFalse(any(f.check(1, now=100 + i) for i in range(3)))
        self.assertTrue(f.check(1, now=104))
    def test_xp_warn_db(self):
        c = main.db()
        self.assertEqual(main.add_xp(c, 7, 10, "A"), 10)
        self.assertEqual(main.add_xp(c, 7, 5, "A"), 15)
        self.assertEqual(main.add_warn(c, -1, 7), 1)
        self.assertEqual(main.add_warn(c, -1, 7, -1), 0)
    def test_captcha(self):
        a, b, ans = main.captcha(); self.assertEqual(a + b, ans)
    def test_rules_welcome(self):
        self.assertIn("Ani World Rules", main.RULES)
        self.assertIn("Genin", main.WELCOME)

if __name__ == "__main__":
    unittest.main()
