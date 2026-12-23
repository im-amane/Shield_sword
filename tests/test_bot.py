import os, sys, tempfile, unittest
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

    def test_raid_guard(self):
        r=main.RaidGuard(warn=3,raid=5,window=60,mode_seconds=600)
        self.assertEqual(r.record_join(-1,now=100)[0],"ok")
        r.record_join(-1,now=101)
        self.assertEqual(r.record_join(-1,now=102)[0],"warn")
        r.record_join(-1,now=103)
        self.assertEqual(r.record_join(-1,now=104)[0],"raid")
        self.assertTrue(r.in_raid(-1,now=200)); self.assertFalse(r.in_raid(-1,now=1000))
        r.set_raid(-1,False,now=200); self.assertFalse(r.in_raid(-1,now=201))
    def test_spam_guard(self):
        self.assertEqual(main.spam_reason("join t.me/x"),"link")
        self.assertEqual(main.spam_reason("@a1x @b2x @c3x @d4x @e5x hi"),"mention spam")
        self.assertEqual(main.spam_reason("THIS IS ALL CAPS SPAM MESSAGE HERE"),"caps spam")
        self.assertEqual(main.spam_reason("naruto best hai"),"")
        self.assertEqual(main.spam_reason("t.me/x",antilink=False,is_new_member=True),"new-member promo")
        d=main.DuplicateGuard(limit=3,window=60)
        self.assertFalse(d.check(-1,1,"same text",now=100))
        self.assertFalse(d.check(-1,1,"Same  Text",now=101))
        self.assertTrue(d.check(-1,1,"same text",now=102))
    def test_strike_ladder(self):
        self.assertEqual(main.strike_action(1),("warn",0))
        self.assertEqual(main.strike_action(2),("mute",600))
        self.assertEqual(main.strike_action(3),("mute",3600))
        self.assertEqual(main.strike_action(4),("ban",0))
    def test_member_details_audit_settings(self):
        c=main.db()
        main.upsert_member(c,-9,{"id":42,"username":"amane","first_name":"Amane"},now=1000,joined=True)
        main.upsert_member(c,-9,{"id":42,"username":"amane","first_name":"Amane"},now=2000,count_msg=True)
        m=main.member_row(c,-9,42)
        self.assertEqual(m["msg_count"],1); self.assertEqual(m["username"],"amane")
        self.assertIn("User ID: `42`",main.member_text(c,-9,42))
        self.assertEqual(main.add_strike(c,-9,42),1)
        self.assertEqual(main.add_strike(c,-9,42),2)
        main.record_audit(c,-9,1,42,"guard","link")
        self.assertEqual(c.execute("SELECT action FROM audit").fetchone()[0],"guard")
        self.assertEqual(main.get_setting(c,-9,"antilink"),"on")
        main.set_setting(c,-9,"antilink","off")
        self.assertEqual(main.get_setting(c,-9,"antilink"),"off")
    def test_backup_rotation(self):
        c=main.db(); main.add_xp(c,5,10,"A")
        with tempfile.TemporaryDirectory() as d:
            for i in range(4):
                path=main.backup_db(c,backup_dir=d,keep=2,now=1700000000+i*10)
            files=sorted(os.listdir(d))
            self.assertEqual(len(files),2)
            import sqlite3
            self.assertEqual(sqlite3.connect(path).execute("SELECT xp FROM xp WHERE user_id=5").fetchone()[0],10)

if __name__ == "__main__":
    unittest.main()
