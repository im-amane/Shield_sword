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
            self.assertIn("/" + c, main.commands_text())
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
        self.assertLess(len(sent[-1]["text"]), 200)  # short menu, wall nahi
        self.assertEqual(sent[-1]["reply_parameters"]["message_id"], 10)
        self.assertIn("inline_keyboard", sent[-1]["reply_markup"])
        main.handle(self.msg("/about", mid=11), c)
        self.assertTrue(photos and photos[-1][1])  # logo photo ke saath
        self.assertIn("Sentinel", photos[-1][2])
        main.handle(self.msg("/xyzabc", mid=12), c)
        sent = [kw for m, kw in self.calls if m == "sendMessage"]
        self.assertIn("Unknown command /xyzabc", sent[-1]["text"])
        self.assertEqual(sent[-1]["reply_markup"]["inline_keyboard"][0][0]["callback_data"], "m:home")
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
        edits = [kw for m, kw in self.calls if m == "editMessageText"]
        self.assertIn("Ani World Rules", edits[-1]["text"])  # same message edit

class Multifunctional(unittest.TestCase):
    def setUp(self):
        self.calls=[]; self.orig_api=main.api; self.orig_owner=main.OWNER_ID
        main.OWNER_ID=7
        main.api=lambda method,**kw:(self.calls.append((method,kw)),
            {"ok":True,"result":{"username":"sentinel_bot","status":"member"}})[1]
    def tearDown(self):
        main.api=main.orig_api if hasattr(main,"orig_api") else self.orig_api
        main.OWNER_ID=self.orig_owner; main._REPLY_CTX.clear()
    def msg(self,text,uid=7,mid=10,**extra):
        m={"message_id":mid,"chat":{"id":-5,"type":"supergroup","title":"Ani World"},
           "from":{"id":uid,"first_name":"Amane","username":"amane"},"text":text}
        m.update(extra); return m
    def sent(self):
        return [kw for m,kw in self.calls if m=="sendMessage"]
    def test_duration_poll_placeholders(self):
        self.assertEqual(main.parse_duration("10m"),600)
        self.assertEqual(main.parse_duration("2h"),7200)
        self.assertEqual(main.parse_duration("3d"),259200)
        self.assertEqual(main.parse_duration("60"),3600)
        self.assertEqual(main.parse_duration("abc"),0)
        self.assertEqual(main.format_duration(7200),"2 hours")
        self.assertEqual(main.parse_poll("Best? | Naruto | Luffy"),("Best?",["Naruto","Luffy"]))
        self.assertEqual(main.parse_poll("only one"),(None,[]))
        self.assertIn("Amane",main.fill_placeholders("Hi {name} {chat}",{"first_name":"Amane"},{"title":"Ani World"}))
    def test_notes_filters(self):
        c=main.db()
        main.handle(self.msg("/save faq Anime legal sites par dekho"),c)
        main.handle(self.msg("/get faq",uid=8,mid=11),c)
        self.assertIn("legal sites",self.sent()[-1]["text"])
        main.handle(self.msg("#faq",uid=8,mid=12),c)
        self.assertIn("legal sites",self.sent()[-1]["text"])
        main.handle(self.msg("/notes",uid=8,mid=13),c)
        self.assertIn("#faq",self.sent()[-1]["text"])
        main.handle(self.msg("/filter naruto Best anime hai {name}!",mid=14),c)
        main.handle(self.msg("naruto kab aayega",uid=8,mid=15),c)
        self.assertIn("Best anime hai Amane!",self.sent()[-1]["text"])
        main.handle(self.msg("/stop naruto",mid=16),c)
        self.assertIsNone(main.match_filter(c,-5,"naruto"))
        main.handle(self.msg("/clearnote faq",mid=17),c)
        self.assertIsNone(main.get_note(c,-5,"faq"))
    def test_locks_enforced(self):
        c=main.db()
        main.handle(self.msg("/lock sticker"),c)
        self.assertEqual(main.locked_types(c,-5),["sticker"])
        self.calls.clear()
        main.handle(self.msg("",uid=8,mid=11,sticker={"file_id":"x"}),c)
        self.assertIn("deleteMessage",[m for m,_ in self.calls])
        main.handle(self.msg("/unlock sticker",mid=12),c)
        self.assertEqual(main.locked_types(c,-5),[])
        self.assertEqual(main.message_lock_kind({"photo":[{}]}),"photo")
        self.assertEqual(main.message_lock_kind({"text":"see t.me/x"}),"url")
    def test_tban_tmute_setrules_welcome_goodbye(self):
        c=main.db()
        reply={"message_id":1,"from":{"id":8,"first_name":"Bad"}}
        main.handle(self.msg("/tmute 2h",reply_to_message=reply),c)
        mute=[kw for m,kw in self.calls if m=="restrictChatMember"][-1]
        self.assertGreater(mute["until_date"],0)
        main.handle(self.msg("/tban 3d",mid=11,reply_to_message=reply),c)
        ban=[kw for m,kw in self.calls if m=="banChatMember"][-1]
        self.assertGreater(ban["until_date"],mute["until_date"])
        main.handle(self.msg("/setrules Apne rules: respect karo",mid=12),c)
        main.handle(self.msg("/rules",uid=8,mid=13),c)
        self.assertIn("respect karo",self.sent()[-1]["text"])
        main.handle(self.msg("/setwelcome Yo {name}, {chat} mein swagat!",mid=14),c)
        self.assertIn("Yo New, Ani World",main.welcome_text(c,-5,{"first_name":"New"},{"title":"Ani World"}))
        main.handle(self.msg("/goodbye on",mid=15),c)
        main.handle(self.msg("",mid=16,left_chat_member={"id":9,"first_name":"Gone"}),c)
        self.assertIn("Gone left",self.sent()[-1]["text"])
    def test_poll_giveaway_reminder(self):
        c=main.db()
        main.handle(self.msg("/poll Best arc? | Pain | Marineford"),c)
        poll=[kw for m,kw in self.calls if m=="sendPoll"][-1]
        self.assertEqual(poll["question"],"Best arc?")
        self.assertEqual(len(poll["options"]),2)
        main.handle(self.msg("/giveaway 60 Premium pass",mid=11),c)
        self.assertIn("Giveaway",self.sent()[-1]["text"])
        main.handle(self.msg("/join 1",uid=8,mid=12),c)
        self.assertIn("join ho gaya",self.sent()[-1]["text"])
        main.handle_callback({"id":"cb","data":"giveaway:join:1","from":{"id":9,"first_name":"Z"},
            "message":{"message_id":13,"chat":{"id":-5,"type":"supergroup"}}},c)
        main.handle(self.msg("/draw 1",mid=14),c)
        self.assertIn("winner",self.sent()[-1]["text"])
        main.handle(self.msg("/remind 10m chai peeni hai",uid=8,mid=15),c)
        self.assertIn("Reminder set",self.sent()[-1]["text"])
        rid=main.add_reminder(c,-5,8,"due wala",0)
        main.sweep_reminders(c,now=9999999999)
        self.assertIn("due wala",self.sent()[-1]["text"])
    def test_neat_clean_help_settings(self):
        self.assertIn("Sentinel",main.HELP)
        self.assertIn("/save",main.commands_text())
        for needed in ("save","filter","lock","tban","tmute","setrules","setwelcome",
                       "setgoodbye","poll","giveaway","remind"):
            self.assertIn(needed,main.COMMAND_NAMES)
        c=main.db()
        main.handle(self.msg("/settings"),c)
        self.assertIn("Sentinel Settings",self.sent()[-1]["text"])
        self.assertIn("Locks:",self.sent()[-1]["text"])

class ShortMenuProtection(unittest.TestCase):
    def setUp(self):
        self.calls=[]; self.orig_api=main.api; self.orig_owner=main.OWNER_ID
        self.orig_user=main.BOT_USERNAME
        main.OWNER_ID=7; main.BOT_USERNAME="sentinel_bot"
        main.api=lambda method,**kw:(self.calls.append((method,kw)),
            {"ok":True,"result":{"username":"sentinel_bot","status":"administrator"}})[1]
    def tearDown(self):
        main.api=self.orig_api; main.OWNER_ID=self.orig_owner
        main.BOT_USERNAME=self.orig_user; main._REPLY_CTX.clear()
        main.pending_captcha.clear()
    def cb(self,data,uid=7,photo=False):
        m={"message_id":50,"chat":{"id":-5,"type":"supergroup"}}
        if photo: m["photo"]=[{"file_id":"x"}]
        main.handle_callback({"id":"cb","data":data,
            "from":{"id":uid,"first_name":"Amane"},"message":m},self.c)
    def edits(self):
        return [kw for m,kw in self.calls if m in ("editMessageText","editMessageCaption")]
    def test_main_menu_8_buttons_add_group(self):
        rows=main.main_keyboard()["inline_keyboard"]
        self.assertEqual([len(r) for r in rows[:4]],[2,2,2,2])  # 8 button, 2 per row
        flat=[b for r in rows for b in r]
        self.assertEqual(len([b for b in flat if "callback_data" in b]),8)
        add=[b for b in flat if b["text"].startswith("➕")]
        self.assertEqual(add[0]["url"],"https://t.me/sentinel_bot?startgroup=true")
        self.assertLess(len(main.main_menu_text()),200)
    def test_submenu_edits_same_message_back_home(self):
        self.c=main.db()
        self.cb("m:rules")
        self.assertIn("Ani World Rules",self.edits()[-1]["text"])
        kb=self.edits()[-1]["reply_markup"]["inline_keyboard"]
        self.assertEqual(kb[-1][0]["callback_data"],"m:home")  # back home
        self.assertFalse([kw for m,kw in self.calls if m=="sendMessage"])  # naya msg nahi
        self.cb("m:home")
        self.assertIn("Button dabao",self.edits()[-1]["text"])
        self.cb("m:about",photo=True)  # photo message = caption edit
        self.assertIn("Sentinel",self.edits()[-1]["caption"])
        self.cb("m:protection")
        self.assertIn("Captcha",self.edits()[-1]["text"])
        self.assertIn("Global ban",self.edits()[-1]["text"])
    def test_admin_submenu_toggles(self):
        self.c=main.db()
        self.cb("m:admin")
        self.assertIn("Admin",self.edits()[-1]["text"])
        self.cb("m:settings")
        self.assertIn("Settings",self.edits()[-1]["text"])
        self.cb("m:tog:antilink")
        self.assertEqual(main.get_setting(self.c,-5,"antilink"),"off")
        self.assertIn("Settings",self.edits()[-1]["text"])  # wahi page refresh
        self.cb("m:raid:on")
        self.assertTrue(main.raid_guard.in_raid(-5))
        main.raid_guard.set_raid(-5,False)
        # non-admin ko admin page nahi
        main.api=lambda method,**kw:(self.calls.append((method,kw)),
            {"ok":True,"result":{"status":"member"}})[1]
        self.cb("m:admin",uid=99)
        self.assertIn("sirf admin",self.edits()[-1]["text"])
    def test_verify_button(self):
        self.c=main.db()
        main.pending_captcha[(-5,8)]=(5,9999999999)
        self.cb("m:verify:8",uid=9)  # dusra dabaye to nahi
        self.assertIn((-5,8),main.pending_captcha)
        self.cb("m:verify:8",uid=8)
        self.assertNotIn((-5,8),main.pending_captcha)
        self.assertIn("Verified",self.edits()[-1]["text"])
    def test_gban_night_slow_allowlist_clean(self):
        c=self.c=main.db()
        main.add_gban(c,42,"spam"); self.assertTrue(main.is_gbanned(c,42))
        main.remove_gban(c,42); self.assertFalse(main.is_gbanned(c,42))
        # IST 23-7: UTC 18:00 = IST 23:30 night, UTC 06:00 = IST 11:30 din
        import calendar
        night_ts=calendar.timegm((2026,12,23,18,0,0))
        day_ts=calendar.timegm((2026,12,23,6,0,0))
        self.assertTrue(main.night_active("23-7",now=night_ts))
        self.assertFalse(main.night_active("23-7",now=day_ts))
        sg=main.SlowGuard()
        self.assertFalse(sg.check(-5,8,10,now=100))
        self.assertTrue(sg.check(-5,8,10,now=105))
        self.assertFalse(sg.check(-5,8,10,now=111))
        self.assertEqual(main.allow_domain(c,-5,"https://www.youtube.com/x"),"youtube.com")
        self.assertTrue(main.links_all_allowed("dekho https://youtube.com/watch",main.allowed_domains(c,-5)))
        self.assertFalse(main.links_all_allowed("dekho https://evil.com",main.allowed_domains(c,-5)))
        for needed in ("gban","night","slow","clean","allow"):
            self.assertIn(needed,main.COMMAND_NAMES)

class CompletionFixes(unittest.TestCase):
    """2026-12-23 completion pass: bug fixes + docs/code match."""
    def setUp(self):
        self.calls = []
        self.orig_api = main.api
        main.api = lambda method, **kw: (self.calls.append((method, kw)),
                                         {"ok": True, "result": {"status": "administrator"}})[1]
        self.c = main.db()
    def tearDown(self):
        main.api = self.orig_api
        main.pending_captcha.clear(); main._REPLY_CTX.clear()
    def sent(self):
        return [kw.get("text", "") for m, kw in self.calls if m == "sendMessage"]
    def msg(self, text, uid=8, mid=10):
        return {"message_id": mid, "chat": {"id": -5, "type": "supergroup"},
                "from": {"id": uid, "first_name": "New"}, "text": text}
    def test_captcha_wrong_answer_can_retry(self):
        main.pending_captcha[(-5, 8)] = (5, 9999999999)
        main.handle(self.msg("3"), self.c)  # galat jawab
        self.assertIn((-5, 8), main.pending_captcha)  # pending raha, stuck nahi
        self.assertTrue(any("Galat" in t for t in self.sent()))
        main.handle(self.msg("5", mid=11), self.c)  # sahi jawab
        self.assertNotIn((-5, 8), main.pending_captcha)
        self.assertTrue(any("Verified" in t for t in self.sent()))
    def test_top_empty_and_filled(self):
        main.handle(self.msg("/top"), self.c)
        self.assertTrue(any("koi XP nahi" in t for t in self.sent()))
        main.add_xp(self.c, 8, 50, "New")
        main.handle(self.msg("/top", mid=11), self.c)
        self.assertTrue(any("50 XP" in t for t in self.sent()))
    def test_purge_capped_at_100(self):
        m = self.msg("/purge", uid=1, mid=1000)
        m["reply_to_message"] = {"message_id": 1, "from": {"id": 8}}
        main.handle(m, self.c)
        deletes = [kw for meth, kw in self.calls if meth == "deleteMessage"]
        self.assertEqual(len(deletes), 100)
    def test_giveaway_draw_once(self):
        gid = main.create_giveaway(self.c, -5, "prize", 9999999999, 1)
        main.join_giveaway(self.c, gid, {"id": 8, "first_name": "New"})
        self.assertIsNotNone(main.draw_giveaway(self.c, gid))
        self.assertIsNone(main.draw_giveaway(self.c, gid))  # dobara draw nahi
    def test_docs_match_code(self):
        root = os.path.join(os.path.dirname(__file__), "..")
        readme = open(os.path.join(root, "README.md"), encoding="utf-8").read()
        for name in main.COMMAND_NAMES:
            self.assertIn(f"`/{name}`", readme, f"README mein /{name} missing")
        self.assertIn(f"{len(main.COMMANDS)} commands", readme)
        env_example = open(os.path.join(root, ".env.example"), encoding="utf-8").read()
        src = open(os.path.join(root, "main.py"), encoding="utf-8").read()
        import re
        for var in set(re.findall(r'(?:environ\.get|_env_int)\("([A-Z_]+)"', src)):
            if var in ("WELCOME_PHOTO_URL", "PROFILE_PHOTO_URL"):
                continue  # legacy aliases, README mein documented
            self.assertIn(var + "=", env_example, f".env.example mein {var} missing")
