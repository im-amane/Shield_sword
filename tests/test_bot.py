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

class CommandsProfilePhoto(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.orig_api, self.orig_send_photo = main.api, main.send_photo
        main.api = lambda method, **kw: (self.calls.append((method, kw)),
                                         {"ok": True, "result": {"username": "sentinel_bot",
                                          "photos": [[{"file_id": "small"}, {"file_id": "big"}]]}})[1]
    def tearDown(self):
        main.api, main.send_photo = self.orig_api, self.orig_send_photo
        main._REPLY_CTX.clear()
    def msg(self, text, chat_type="private", mid=10):
        return {"message_id": mid, "chat": {"id": 99, "type": chat_type},
                "from": {"id": 7, "first_name": "Amane", "username": "amane"}, "text": text}
    def test_command_menu_and_about_limits(self):
        self.assertLessEqual(len(main.BOT_SHORT_DESCRIPTION), 120)
        self.assertLessEqual(len(main.BOT_DESCRIPTION), 512)
        self.assertLessEqual(len(main.ABOUT), 1024)
        names = [c for c, _ in main.COMMANDS]
        self.assertEqual(len(names), len(set(names)))
        for c, d in main.COMMANDS:
            self.assertRegex(c, r"^[a-z0-9_]{1,32}$"); self.assertTrue(1 <= len(d) <= 256)
            self.assertIn("/" + c, main.HELP)
        for needed in ("start","help","about","info","photo","profile","rules","report","panel"):
            self.assertIn(needed, names)
    def test_register_bot_profile(self):
        results = main.register_bot_profile()
        methods = [m for m, _ in self.calls]
        for m in ("getMe","setMyName","setMyDescription","setMyShortDescription","setMyCommands"):
            self.assertIn(m, methods)
        self.assertEqual(methods.count("setMyCommands"), 4)  # default+private+group+admins
        cmds = [kw for m, kw in self.calls if m == "setMyCommands"][0]["commands"]
        self.assertEqual([c["command"] for c in cmds], main.COMMAND_NAMES)
        self.assertEqual(main.BOT_USERNAME, "sentinel_bot")
    def test_help_about_unknown_replies_threaded(self):
        c = main.db()
        photos = []
        main.send_photo = lambda chat_id, photo, caption="", **kw: (
            photos.append((chat_id, bool(photo), caption, kw)), {"ok": True})[1]
        main.handle(self.msg("/help"), c)
        sent = [kw for m, kw in self.calls if m == "sendMessage"]
        self.assertIn("/photo", sent[-1]["text"])
        self.assertEqual(sent[-1]["reply_parameters"]["message_id"], 10)
        self.assertIn("inline_keyboard", sent[-1]["reply_markup"])
        main.handle(self.msg("/about", mid=11), c)
        self.assertTrue(photos and photos[-1][1])  # logo photo ke saath
        self.assertIn("Sentinel", photos[-1][2])
        main.handle(self.msg("/xyzabc", mid=12), c)
        sent = [kw for m, kw in self.calls if m == "sendMessage"]
        self.assertIn("Unknown command /xyzabc", sent[-1]["text"])
        self.assertIn("/help", sent[-1]["text"])
        main.handle(self.msg("/hlep", mid=13), c)  # typo -> suggestion
        sent = [kw for m, kw in self.calls if m == "sendMessage"]
        self.assertIn("/help", sent[-1]["text"])
    def test_start_welcome_banner_and_profile_photo(self):
        c = main.db(); photos = []
        main.send_photo = lambda chat_id, photo, caption="", **kw: (
            photos.append((chat_id, photo, caption, kw)), {"ok": True})[1]
        main.handle(self.msg("/start"), c)
        self.assertTrue(isinstance(photos[-1][1], bytes) and len(photos[-1][1]) > 10000)  # banner
        self.assertIn("Sentinel", photos[-1][2])
        # new member welcome banner + captcha
        main.handle({"message_id": 20, "chat": {"id": -5, "type": "supergroup"},
                     "from": {"id": 1, "first_name": "Admin"},
                     "new_chat_members": [{"id": 8, "first_name": "New", "is_bot": False}]}, c)
        self.assertIn("Welcome to Ani World, New!", photos[-1][2])
        self.assertIn("Verify:", photos[-1][2])
        # /photo -> getUserProfilePhotos largest file_id
        main.handle(self.msg("/photo", mid=21), c)
        self.assertEqual(photos[-1][1], "big")
        self.assertIn("User ID: `7`", photos[-1][2])
        # /id bhi profile photo ke saath
        main.handle(self.msg("/id", mid=22), c)
        self.assertEqual(photos[-1][1], "big"); self.assertIn("Chat ID: `99`", photos[-1][2])
    def test_photo_fallback_and_other_bot_ignored(self):
        c = main.db()
        main.send_photo = lambda *a, **kw: None  # photo fail
        main.handle(self.msg("/start"), c)
        sent = [kw for m, kw in self.calls if m == "sendMessage"]
        self.assertIn("Sentinel", sent[-1]["text"])  # text fallback
        self.calls.clear()
        main.BOT_USERNAME = "sentinel_bot"
        main.handle(self.msg("/help@other_bot", chat_type="supergroup"), c)
        self.assertEqual(self.calls, [])
    def test_callback_menu(self):
        c = main.db()
        main.handle_callback({"id": "cb1", "data": "menu:rules",
                              "from": {"id": 7, "first_name": "A"},
                              "message": {"message_id": 30, "chat": {"id": 99, "type": "private"}}}, c)
        methods = [m for m, _ in self.calls]
        self.assertIn("answerCallbackQuery", methods)
        sent = [kw for m, kw in self.calls if m == "sendMessage"]
        self.assertIn("Ani World Rules", sent[-1]["text"])
