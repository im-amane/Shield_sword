import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["DATABASE_PATH"] = ":memory:"
import main

class T(unittest.TestCase):
    def test_scope_only_management_copyright_security_automation(self):
        for gone in ("anime","rank","top","giveaway","draw","join","poll",
                     "remind","reminders","afk","photo","profile","dp"):
            self.assertNotIn(gone, main.COMMAND_NAMES)
        for attr in ("anime_search","rank_for_xp","xp_for_message","add_xp",
                     "parse_poll","set_afk","create_giveaway","add_reminder"):
            self.assertFalse(hasattr(main, attr), attr)
        for kept in ("post","setchannel","channel","channelstats","schedule",
                     "scheduled","unschedule","fsub","protect","copyright",
                     "mediaguard","dmca","member","whois","id"):
            self.assertIn(kept, main.COMMAND_NAMES)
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
    def test_warn_db(self):
        c = main.db()
        self.assertEqual(main.add_warn(c, -1, 7), 1)
        self.assertEqual(main.add_warn(c, -1, 7, -1), 0)
    def test_captcha(self):
        a, b, ans = main.captcha(); self.assertEqual(a + b, ans)
    def test_rules_welcome(self):
        self.assertIn("Ani World Rules", main.RULES)
        self.assertIn("copyright-free", main.WELCOME)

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
        c=main.db(); main.upsert_member(c,-5,{"id":5,"first_name":"A"})
        with tempfile.TemporaryDirectory() as d:
            for i in range(4):
                path=main.backup_db(c,backup_dir=d,keep=2,now=1700000000+i*10)
            files=sorted(os.listdir(d))
            self.assertEqual(len(files),2)
            import sqlite3
            self.assertEqual(sqlite3.connect(path).execute("SELECT first_name FROM members WHERE user_id=5").fetchone()[0],"A")

if __name__ == "__main__":
    unittest.main()

class CommandsProfilePhoto(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.orig_api, self.orig_send_photo = main.api, main.send_photo
        main.api = lambda method, **kw: (self.calls.append((method, kw)),
                                         {"ok": True, "result": {"username": "sentinel_bot", "status": "member",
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
            self.assertLessEqual(len(d), 48)  # short, samajh aane wali description
            self.assertIn("/" + c, main.commands_text(is_owner=True))
        for needed in ("start","help","about","info","member","dmca","channel","copyright","rules","report","panel"):
            self.assertIn(needed, names)
    def test_register_bot_profile(self):
        results = main.register_bot_profile()
        methods = [m for m, _ in self.calls]
        for m in ("getMe","setMyName","setMyDescription","setMyShortDescription","setMyCommands"):
            self.assertIn(m, methods)
        self.assertEqual(methods.count("setMyCommands"), 4)  # default+private+group+admins
        cmds = [kw for m, kw in self.calls if m == "setMyCommands"][0]["commands"]
        # owner commands public menu mein nahi, alag owner scope mein jate hain
        self.assertEqual([c["command"] for c in cmds],
                         [c for c, _ in main.EVERYONE_CMDS + main.ADMIN_CMDS])
        self.assertNotIn("panel", [c["command"] for c in cmds])
        self.assertEqual(main.BOT_USERNAME, "sentinel_bot")
    def test_help_about_unknown_replies_threaded(self):
        c = main.db()
        photos = []
        main.send_photo = lambda chat_id, photo, caption="", **kw: (
            photos.append((chat_id, bool(photo), caption, kw)), {"ok": True})[1]
        main.handle(self.msg("/help"), c)
        # professional look: banner picture + screenshot-style caption card
        self.assertTrue(photos and photos[-1][1])
        self.assertIn("Quick Start", photos[-1][2])
        self.assertEqual(photos[-1][3]["reply_parameters"]["message_id"], 10)
        self.assertIn("inline_keyboard", photos[-1][3]["reply_markup"])
        self.assertEqual(photos[-1][3]["_category"], "home")
        main.handle(self.msg("/about", mid=11), c)
        self.assertTrue(photos and photos[-1][1])  # logo photo ke saath
        self.assertIn("Sentinel", photos[-1][2])
        main.handle(self.msg("/xyzabc", mid=12), c)  # error reply par bhi banner
        self.assertIn("Unknown command /xyzabc", photos[-1][2])
        self.assertEqual(photos[-1][3]["_category"], "alert")
        self.assertEqual(photos[-1][3]["reply_markup"]["inline_keyboard"][0][0]["callback_data"], "m:home")
        main.handle(self.msg("/hlep", mid=13), c)  # typo -> suggestion
        self.assertIn("/help", photos[-1][2])
    def test_start_welcome_banner_and_member_photo(self):
        c = main.db(); photos = []
        main.send_photo = lambda chat_id, photo, caption="", **kw: (
            photos.append((chat_id, photo, caption, kw)), {"ok": True})[1]
        main.handle(self.msg("/start"), c)  # upar banner, neeche screenshot look card
        self.assertTrue(photos and photos[-1][1])
        self.assertIn("Quick Start", photos[-1][2])
        self.assertEqual(photos[-1][3].get("parse_mode"),"HTML")
        self.assertEqual(photos[-1][3]["_category"],"home")
        # new member welcome banner + captcha
        main.handle({"message_id": 20, "chat": {"id": -5, "type": "supergroup"},
                     "from": {"id": 1, "first_name": "Admin"},
                     "new_chat_members": [{"id": 8, "first_name": "New", "is_bot": False}]}, c)
        self.assertIn("Welcome to Ani World, New!", photos[-1][2])
        self.assertIn("Verify:", photos[-1][2])
        # /member -> getUserProfilePhotos largest file_id + member details
        main.handle(self.msg("/member", mid=21), c)
        self.assertEqual(photos[-1][1], "big")
        self.assertIn("User ID: `7`", photos[-1][2])
        # /id bhi profile photo ke saath
        main.handle(self.msg("/id", mid=22), c)
        self.assertEqual(photos[-1][1], "big"); self.assertIn("Chat ID: `99`", photos[-1][2])
    def test_banner_fallback_and_other_bot_ignored(self):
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
    def test_duration_schedule_placeholders(self):
        self.assertEqual(main.parse_duration("10m"),600)
        self.assertEqual(main.parse_duration("2h"),7200)
        self.assertEqual(main.parse_duration("3d"),259200)
        self.assertEqual(main.parse_duration("60"),3600)
        self.assertEqual(main.parse_duration("abc"),0)
        self.assertEqual(main.format_duration(7200),"2 hours")
        self.assertGreater(main.parse_schedule_when("2h",now=1000),1000)
        self.assertEqual(main.parse_schedule_when("18:30",now=1000) % 86400, 13*3600)  # 18:30 IST = 13:00 UTC
        self.assertEqual(main.parse_schedule_when("25:99",now=1000),0)
        self.assertEqual(main.parse_channel_ref("https://t.me/aniworld"),"@aniworld")
        self.assertEqual(main.parse_channel_ref("-100123"),-100123)
        self.assertEqual(main.parse_channel_ref("galat naam!"),"")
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
    def test_removed_commands_unknown(self):
        c=main.db()
        for i,cmd in enumerate(("/poll Best? | A | B","/giveaway 60 prize","/remind 10m chai",
                                "/anime naruto","/rank","/top","/afk chai","/photo")):
            main.handle(self.msg(cmd,uid=8,mid=20+i),c)
            self.assertIn("Unknown command",self.sent()[-1]["text"],cmd)
    def test_neat_clean_help_settings(self):
        self.assertIn("Sentinel",main.HELP)
        self.assertIn("/save",main.commands_text())
        for needed in ("save","filter","lock","tban","tmute","setrules","setwelcome",
                       "setgoodbye","post","schedule","copyright","fsub","dmca"):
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
    def test_main_menu_screenshot_look(self):
        rows=main.main_keyboard()["inline_keyboard"]
        self.assertEqual([b["text"] for b in rows[0]],["➕ Add Sentinel to Group"])
        self.assertEqual(len(rows[1]),2)  # rotating soft cross-links
        self.assertTrue(all(b["url"].startswith("https://t.me/") for b in rows[1]))
        self.assertEqual([[b["text"] for b in r] for r in rows[2:]],[
            ["📝 Help Center","🛡️ About Sentinel"],
            ["👑 Owner","📜 Rules"],
            ["🏠 Community","✖ Cancel"]])
        self.assertEqual(rows[0][0]["url"],"https://t.me/sentinel_bot?startgroup=true")
        self.assertEqual(rows[4][1]["callback_data"],"m:cancel")
        text=main.main_menu_text()
        for needed in ("<b>🛡️ Sentinel · Ani World 剣</b>",
            "<blockquote>⚡ <b>Quick Start</b>","/secure","/community","/rules","/help",
            "</blockquote>",
            "<i>Protection with control. Moderation with context.</i>"):
            self.assertIn(needed,text)
    def test_about_professional_short(self):
        text=main.about_text()
        for needed in ("<b>🛡️ About Sentinel","<blockquote>⚡ <b>What I Do</b>",
            "Security","Management","Copyright","Automation","</blockquote>"):
            self.assertIn(needed,text)
        self.assertLess(len(text),700)
        self.assertLess(len(main.main_menu_text()),500)
        c=main.db()
        t,kb=main.menu_page("about",c,-5,{"id":7})
        labels=[b["text"] for r in kb["inline_keyboard"] for b in r]
        self.assertIn("🏠 Community",labels)
        self.assertTrue(any("Back" in l for l in labels))
        self.assertTrue(any("Cancel" in l for l in labels))
        self.assertFalse(any("Entertainment" in l or l=="👥 Members" for l in labels))
    def test_community_help_owner_cancel_pages(self):
        self.c=main.db()
        self.cb("m:community"); self.assertIn("Community",self.edits()[-1]["text"])
        self.cb("m:helpcenter"); self.assertIn("Help Center",self.edits()[-1]["text"])
        self.cb("m:about"); self.assertIn("Sentinel",self.edits()[-1]["text"])
        self.cb("m:owner")  # uid 7 = owner
        self.assertIn("👑 Owner",self.edits()[-1]["text"])
        self.cb("m:owner",uid=99)  # non-owner band
        self.assertIn("sirf owner",self.edits()[-1]["text"])
        self.calls.clear(); self.cb("m:cancel")
        self.assertIn("deleteMessage",[m for m,_ in self.calls])
    def test_submenu_edits_same_message_back_home(self):
        self.c=main.db()
        self.cb("m:rules")
        self.assertIn("Ani World Rules",self.edits()[-1]["text"])
        kb=self.edits()[-1]["reply_markup"]["inline_keyboard"]
        self.assertEqual([b["callback_data"] for b in kb[-1]],["m:helpcenter","m:cancel"])  # Back + Cancel
        self.assertFalse([kw for m,kw in self.calls if m=="sendMessage"])  # naya msg nahi
        self.cb("m:home")
        self.assertIn("Quick Start",self.edits()[-1]["text"])
        self.assertEqual(self.edits()[-1].get("parse_mode"),"HTML")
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
        self.assertIn("Telegram admin",self.edits()[-1]["text"])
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
    def test_stats_no_xp_lines(self):
        main.handle(self.msg("/stats"), self.c)
        text=" ".join(self.sent())
        self.assertIn("Group Stats", text); self.assertNotIn("XP", text)
    def test_purge_capped_at_100(self):
        m = self.msg("/purge", uid=1, mid=1000)
        m["reply_to_message"] = {"message_id": 1, "from": {"id": 8}}
        main.handle(m, self.c)
        deletes = [kw for meth, kw in self.calls if meth == "deleteMessage"]
        self.assertEqual(len(deletes), 100)
    def test_scheduled_helpers(self):
        pid=main.add_scheduled(self.c,-5,"@aniworld","hello channel",9999999999,1)
        self.assertEqual([r[0] for r in main.scheduled_list(self.c,-5)],[pid])
        self.assertTrue(main.unschedule(self.c,-5,pid))
        self.assertEqual(main.scheduled_list(self.c,-5),[])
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

class NewFeatures(unittest.TestCase):
    """Approvals/federation/pin/promote/blocklist/disable/connect/appeal/stats."""
    def setUp(self):
        self.calls=[]; self.orig_api=main.api; self.orig_owner=main.OWNER_ID
        main.OWNER_ID=7
        def fake(method,**kw):
            self.calls.append((method,kw))
            result={"username":"sentinel_bot",
                    "status":"administrator" if kw.get("user_id")==7 else "member",
                    "invite_link":"https://t.me/+testlink",
                    "pinned_message":{"message_id":3,"text":"pinned wala"}}
            return {"ok":True,"result":result}
        main.api=fake
        self.c=main.db()
    def tearDown(self):
        main.api=self.orig_api; main.OWNER_ID=self.orig_owner
        main._REPLY_CTX.clear(); main._fsub_cooldown.clear(); main._SEND_REDIRECT.clear()
    def msg(self,text,uid=7,mid=10,chat_id=-5,chat_type="supergroup",**extra):
        m={"message_id":mid,"chat":{"id":chat_id,"type":chat_type},
           "from":{"id":uid,"first_name":"Amane" if uid==7 else "New",
                   "username":"amane" if uid==7 else "newbie"},"text":text}
        m.update(extra); return m
    def sent(self):
        return [kw for m,kw in self.calls if m=="sendMessage"]
    def methods(self):
        return [m for m,_ in self.calls]
    def test_approve_exempts_guard_and_locks(self):
        main.handle(self.msg("/approve 8"),self.c)
        self.assertTrue(main.is_approved(self.c,-5,8))
        self.calls.clear()
        main.handle(self.msg("join t.me/x",uid=8,mid=11),self.c)  # link, par approved
        self.assertNotIn("deleteMessage",self.methods())
        main.handle(self.msg("/unapprove 8",mid=12),self.c)
        self.assertFalse(main.is_approved(self.c,-5,8))
        self.calls.clear()
        main.handle(self.msg("join t.me/x",uid=8,mid=13),self.c)
        self.assertIn("deleteMessage",self.methods())  # guard phir laga
        main.handle(self.msg("/approved",mid=14),self.c)
        self.assertIn("Approved",self.sent()[-1]["text"])
    def test_federation_shared_ban(self):
        main.handle(self.msg("/newfed Ani Fed"),self.c)
        fed=main.chat_federation(self.c,-5)
        self.assertIsNotNone(fed)
        main.join_federation(self.c,fed["fed_id"],-6)  # dusra linked group
        self.calls.clear()
        main.handle(self.msg("/fban 42 spam hai",mid=11),self.c)
        bans=[kw["chat_id"] for m,kw in self.calls if m=="banChatMember"]
        self.assertEqual(sorted(bans),[-6,-5])  # dono groups mein ban
        self.assertTrue(main.is_fed_banned(self.c,-6,42))
        # join par bhi block
        self.calls.clear()
        main.handle({"message_id":12,"chat":{"id":-6,"type":"supergroup"},
                     "from":{"id":1,"first_name":"Admin"},
                     "new_chat_members":[{"id":42,"first_name":"Bad","is_bot":False}]},self.c)
        self.assertIn("banChatMember",self.methods())
        main.handle(self.msg("/fbans",mid=13),self.c)
        self.assertIn("42",self.sent()[-1]["text"])
        main.handle(self.msg("/unfban 42",mid=14),self.c)
        self.assertFalse(main.is_fed_banned(self.c,-5,42))
        main.handle(self.msg("/fedinfo",mid=15),self.c)
        self.assertIn("Ani Fed",self.sent()[-1]["text"])
        main.handle(self.msg("/leavefed",mid=16),self.c)
        self.assertIsNone(main.chat_federation(self.c,-5))
    def test_copyright_guard_and_allow_exempt(self):
        self.assertTrue(main.copyright_reason("magnet:?xt=urn:btih:abc"))
        self.assertTrue(main.copyright_reason("dekho https://nyaa.si/view/1"))
        self.assertEqual(main.copyright_reason("official site par dekho"),"")
        self.assertEqual(main.copyright_reason("https://nyaa.si/x",["nyaa.si"]),"")
        main.handle(self.msg("free download magnet:?xt=urn:btih:abc",uid=8),self.c)
        self.assertIn("deleteMessage",self.methods())  # copyright guard delete
        self.assertEqual(self.c.execute(
            "SELECT count FROM strikes WHERE chat_id=-5 AND user_id=8").fetchone()[0],1)
        main.handle(self.msg("/allow nyaa.si",mid=11),self.c)
        self.calls.clear()
        main.handle(self.msg("dekho https://nyaa.si/view/1",uid=8,mid=12),self.c)
        self.assertNotIn("deleteMessage",self.methods())  # /allow exempt
        main.handle(self.msg("/copyright off",mid=13),self.c)
        self.assertEqual(main.get_setting(self.c,-5,"copyright"),"off")
    def test_pin_promote_title_invite(self):
        reply={"message_id":3,"from":{"id":8,"first_name":"New"}}
        main.handle(self.msg("/pin",reply_to_message=reply),self.c)
        pin=[kw for m,kw in self.calls if m=="pinChatMessage"][-1]
        self.assertEqual(pin["message_id"],3)
        main.handle(self.msg("/pinned",mid=11),self.c)
        self.assertIn("pinned wala",self.sent()[-1]["text"])
        main.handle(self.msg("/unpin all",mid=12),self.c)
        self.assertIn("unpinAllChatMessages",self.methods())
        main.handle(self.msg("/promote 8 Jonin",mid=13),self.c)
        promo=[kw for m,kw in self.calls if m=="promoteChatMember"][-1]
        self.assertTrue(promo["can_delete_messages"])
        title=[kw for m,kw in self.calls if m=="setChatAdministratorCustomTitle"][-1]
        self.assertEqual(title["custom_title"],"Jonin")
        main.handle(self.msg("/demote 8",mid=14),self.c)
        promo=[kw for m,kw in self.calls if m=="promoteChatMember"][-1]
        self.assertFalse(promo["can_delete_messages"])
        main.handle(self.msg("/title Hokage",mid=15),self.c)
        title=[kw for m,kw in self.calls if m=="setChatAdministratorCustomTitle"][-1]
        self.assertEqual((title["user_id"],title["custom_title"]),(7,"Hokage"))
        main.handle(self.msg("/invite 48",mid=16),self.c)
        self.assertIn("t.me/+testlink",self.sent()[-1]["text"])
    def test_blocklist_action_and_disable_enable(self):
        main.handle(self.msg("/blockword bakwas"),self.c)
        main.handle(self.msg("/blockaction mute",mid=11),self.c)
        self.calls.clear()
        main.handle(self.msg("ye bakwas hai",uid=8,mid=12),self.c)
        self.assertIn("deleteMessage",self.methods())
        self.assertIn("restrictChatMember",self.methods())  # mute action
        main.handle(self.msg("/blocklist",mid=13),self.c)
        self.assertIn("bakwas",self.sent()[-1]["text"])
        main.handle(self.msg("/unblockword bakwas",mid=14),self.c)
        self.assertEqual(main.blockwords(self.c,-5),[])
        main.handle(self.msg("/disable notes",mid=15),self.c)
        self.assertEqual(main.disabled_cmds(self.c,-5),["notes"])
        main.handle(self.msg("/notes",uid=8,mid=16),self.c)
        self.assertIn("disabled",self.sent()[-1]["text"])
        main.handle(self.msg("/disable help",mid=17),self.c)  # core lockout-proof
        self.assertNotIn("help",main.disabled_cmds(self.c,-5))
        main.handle(self.msg("/enable notes",mid=18),self.c)
        main.handle(self.msg("/notes",uid=8,mid=19),self.c)
        self.assertIn("Notes",self.sent()[-1]["text"])
    def test_connect_pm_manage_group(self):
        main.handle(self.msg("/connect",chat_id=99,chat_type="private"),self.c)
        self.assertIn("/connect",self.sent()[-1]["text"])
        main.handle(self.msg("/settings",mid=11,chat_id=99,chat_type="private"),self.c)
        self.assertIn("PM se group manage",self.sent()[-1]["text"])  # bina connect hint
        main.handle(self.msg("/connect -5",mid=12,chat_id=99,chat_type="private"),self.c)
        self.assertEqual(main.get_connection(self.c,7),-5)
        main.handle(self.msg("/settings",mid=13,chat_id=99,chat_type="private"),self.c)
        last=self.sent()[-1]
        self.assertEqual(last["chat_id"],99)  # reply PM mein, group mein nahi
        self.assertIn("Sentinel Settings",last["text"])
        main.handle(self.msg("/disconnect",mid=14,chat_id=99,chat_type="private"),self.c)
        self.assertIsNone(main.get_connection(self.c,7))
    def test_appeal_stats_zombies(self):
        main.handle(self.msg("/appeal galti ho gayi",uid=8,chat_id=88,chat_type="private"),self.c)
        self.assertEqual(len(main.pending_appeals(self.c)),1)
        self.assertTrue(any(kw["chat_id"]==7 for kw in self.sent()))  # owner ko gaya
        main.handle(self.msg("/appeals",mid=11,chat_id=99,chat_type="private"),self.c)
        self.assertIn("galti",self.sent()[-1]["text"])
        main.handle(self.msg("/appeals done 1",mid=12,chat_id=99,chat_type="private"),self.c)
        self.assertEqual(main.pending_appeals(self.c),[])
        main.upsert_member(self.c,-5,{"id":8,"first_name":"New"},count_msg=True)
        main.handle(self.msg("/stats",uid=8,mid=13),self.c)
        self.assertIn("Group Stats",self.sent()[-1]["text"])
        main.handle(self.msg("/stats",uid=8,mid=14,chat_id=88,chat_type="private"),self.c)
        self.assertIn("Tumhari Stats",self.sent()[-1]["text"])
        # zombies: left member record clean
        self.assertEqual(main.zombie_reason({},{"result":{"status":"left"}}),"left")
        self.assertEqual(main.zombie_reason({},{"result":{"status":"member","user":{"first_name":""}}}),
                         "deleted account")
        orig=main.api
        main.api=lambda method,**kw:(self.calls.append((method,kw)),
            {"ok":True,"result":{"status":"left" if kw.get("user_id")==8 else "administrator"}})[1]
        try:
            main.handle(self.msg("/zombies clean",mid=15),self.c)
        finally:
            main.api=orig
        self.assertIn("Zombies",self.sent()[-1]["text"])
        self.assertIn("Bot API poori member list nahi deta",self.sent()[-1]["text"])
        self.assertIsNone(main.member_row(self.c,-5,8))
    def test_new_commands_registered(self):
        for needed in ("approve","unapprove","approved","newfed","joinfed","fban","unfban",
                       "pin","unpin","promote","demote","title","zombies","blockword",
                       "blocklist","blockaction","disable","enable","connect","appeal",
                       "invite","stats"):
            self.assertIn(needed,main.COMMAND_NAMES)
        self.assertLessEqual(len(main.COMMANDS),100)  # Telegram command menu limit

class InlineCleanPanels(unittest.TestCase):
    """Clean inline look: har reply card+buttons, manage/security automation panel."""
    def setUp(self):
        self.calls=[]; self.orig_api=main.api; self.orig_owner=main.OWNER_ID
        self.orig_photo=main.send_photo
        main.OWNER_ID=7
        def fake(method,**kw):
            self.calls.append((method,kw))
            return {"ok":True,"result":{"username":"sentinel_bot",
                "status":"administrator" if kw.get("user_id")==7 else "member",
                "photos":[[{"file_id":"big"}]]}}
        main.api=fake; self.c=main.db()
    def tearDown(self):
        main.api=self.orig_api; main.OWNER_ID=self.orig_owner
        main.send_photo=self.orig_photo; main._REPLY_CTX.clear()
        main.raid_guard.set_raid(-5,False)
    def msg(self,text,uid=7,mid=10,chat_id=-5,chat_type="supergroup",**extra):
        m={"message_id":mid,"chat":{"id":chat_id,"type":chat_type},
           "from":{"id":uid,"first_name":"Amane","username":"amane"},"text":text}
        m.update(extra); return m
    def sent(self): return [kw for m,kw in self.calls if m=="sendMessage"]
    def cb(self,data,uid=7,chat_id=-5,chat_type="supergroup"):
        main.handle_callback({"id":"cb","data":data,
            "from":{"id":uid,"first_name":"Amane"},
            "message":{"message_id":50,"chat":{"id":chat_id,"type":chat_type}}},self.c)
    def edits(self): return [kw for m,kw in self.calls if m=="editMessageText"]
    def btn_texts(self,kb):
        return [b["text"] for r in kb["inline_keyboard"] for b in r]
    def test_every_reply_card_and_buttons(self):
        main.handle(self.msg("/dmca",uid=8),self.c)
        kb=self.sent()[-1]["reply_markup"]
        self.assertEqual([b["callback_data"] for b in kb["inline_keyboard"][0]],
                         ["m:rules","m:home"])  # default back/home har reply par
        main.handle(self.msg("/stats",uid=8,mid=11),self.c)
        self.assertIn("─",self.sent()[-1]["text"])  # short card
        self.assertIn("inline_keyboard",self.sent()[-1]["reply_markup"])
        main.handle(self.msg("/rules",uid=8,mid=12),self.c)
        self.assertIn("inline_keyboard",self.sent()[-1]["reply_markup"])
        self.assertEqual(main.as_card("Title\nline"),"Title\n"+"─"*18+"\nline")
        self.assertEqual(main.as_card("ek line"),"ek line")
    def test_security_automation_all_toggles_same_message(self):
        self.cb("m:security")
        labels=" ".join(self.btn_texts(self.edits()[-1]["reply_markup"]))
        for word in ("Anti-link","Captcha","Raid","Night","Slow","Clean","Locks","Block"):
            self.assertIn(word,labels)
        self.assertFalse(self.sent())  # submenu = edit, naya message nahi
        for key in ("antilink","captcha","clean","night"):
            before=main.get_setting(self.c,-5,key,"off" if key in ("clean","night") else "on")
            self.cb(f"m:tog:{key}")
            after=main.get_setting(self.c,-5,key,"off" if key in ("clean","night") else "on")
            self.assertNotEqual(before,after,key)
        self.cb("m:slow"); self.assertEqual(main.get_setting(self.c,-5,"slow","0"),"5")
        self.cb("m:slow"); self.assertEqual(main.get_setting(self.c,-5,"slow","0"),"10")
        self.cb("m:raid:toggle"); self.assertTrue(main.raid_guard.in_raid(-5))
        self.cb("m:raid:toggle"); self.assertFalse(main.raid_guard.in_raid(-5))
        self.cb("m:blockaction")
        self.assertEqual(main.get_setting(self.c,-5,"block_action","delete"),"warn")
        # locks button se on/off
        self.cb("m:locks")
        self.assertIn("sticker"," ".join(self.btn_texts(self.edits()[-1]["reply_markup"])).lower())
        self.cb("m:lock:sticker"); self.assertEqual(main.locked_types(self.c,-5),["sticker"])
        self.cb("m:lock:sticker"); self.assertEqual(main.locked_types(self.c,-5),[])
        # settings page par bhi sab toggles
        self.cb("m:settings")
        labels=" ".join(self.btn_texts(self.edits()[-1]["reply_markup"]))
        for word in ("Anti-link","Captcha","Welcome","Goodbye","Clean","Night","Slow","Raid"):
            self.assertIn(word,labels)
        self.assertIn("Locks:",self.edits()[-1]["text"])
    def test_admin_manage_panel_and_non_admin_blocked(self):
        self.cb("m:admin")
        labels=" ".join(self.btn_texts(self.edits()[-1]["reply_markup"]))
        for word in ("Manage","Security","Settings","Locks","Logs","Raid"):
            self.assertIn(word,labels)
        self.cb("m:manage")
        labels=" ".join(self.btn_texts(self.edits()[-1]["reply_markup"]))
        for word in ("Logs","Notes","Filters","Approved","Blocklist","Disabled","Allowlist","Federation"):
            self.assertIn(word,labels)
        for page in ("m:security","m:manage","m:settings"):
            self.cb(page,uid=99)
            self.assertIn("Telegram admin",self.edits()[-1]["text"])
        self.cb("m:lock:photo",uid=99)  # non-admin toggle nahi kar sakta
        self.assertEqual(main.locked_types(self.c,-5),[])
        self.cb("m:slow",uid=99)
        self.assertEqual(main.get_setting(self.c,-5,"slow","0"),"0")
    def test_member_card_buttons_confirm_action(self):
        main.upsert_member(self.c,-5,{"id":8,"first_name":"New"},count_msg=True)
        photos=[]
        main.send_photo=lambda chat_id,photo,caption="",**kw:(photos.append((caption,kw)),{"ok":True})[1]
        main.handle(self.msg("/member",reply_to_message=
            {"message_id":1,"from":{"id":8,"first_name":"New"}}),self.c)
        labels=" ".join(self.btn_texts(photos[-1][1]["reply_markup"]))
        for word in ("Member","Warn","Mute","Ban","Kick","Approve","Rules","Home"):
            self.assertIn(word,labels)
        self.cb("m:member:8")
        self.assertIn("User ID: `8`",self.edits()[-1]["text"])
        self.cb("m:member:8")
        self.assertIn("Messages:",self.edits()[-1]["text"])
        self.calls.clear()
        self.cb("m:act:ban:8")  # pehle confirm, ban abhi nahi
        self.assertIn("Confirm",self.edits()[-1]["text"])
        self.assertNotIn("banChatMember",[m for m,_ in self.calls])
        self.cb("m:actok:ban:8")
        self.assertIn("banChatMember",[m for m,_ in self.calls])
        self.calls.clear()
        self.cb("m:actok:mute:8",uid=99)  # non-admin action blocked
        self.assertNotIn("restrictChatMember",[m for m,_ in self.calls])
    def test_notes_buttons_and_aliases_menu_limit(self):
        main.handle(self.msg("/save faq Legal sites dekho"),self.c)
        self.cb("m:notes")
        datas=[b.get("callback_data") for r in self.edits()[-1]["reply_markup"]["inline_keyboard"] for b in r]
        self.assertIn("m:note:faq",datas)
        self.cb("m:note:faq")
        self.assertIn("Legal sites",self.edits()[-1]["text"])
        main.handle(self.msg("/ping",uid=8,mid=11),self.c)
        self.assertIn("Pong",self.sent()[-1]["text"])
        main.handle(self.msg("/menu",uid=8,mid=12),self.c)
        self.assertIn("inline_keyboard",self.sent()[-1]["reply_markup"])
        self.assertLessEqual(len(main.COMMANDS),100)  # Telegram menu limit
        self.assertEqual(len(main.COMMANDS),100)
    def test_pm_connect_panel_buttons(self):
        main.set_connection(self.c,7,-5)
        self.cb("m:tog:antilink",chat_id=99,chat_type="private")
        self.assertEqual(main.get_setting(self.c,-5,"antilink"),"off")  # group par laga
        self.assertIn("Settings",self.edits()[-1]["text"])  # PM message hi edit


class ChannelCopyright(unittest.TestCase):
    """Channel management + copyright-free protection + fsub + schedule."""
    def setUp(self):
        self.calls=[]; self.orig_api=main.api; self.orig_owner=main.OWNER_ID
        self.orig_channel=main.CHANNEL_ID
        main.OWNER_ID=7; main.CHANNEL_ID=""
        def fake(method,**kw):
            self.calls.append((method,kw))
            if method=="getChat":
                return {"ok":True,"result":{"title":"Ani World","username":"aniworld","type":"channel"}}
            if method=="getChatMemberCount":
                return {"ok":True,"result":1234}
            if method=="getChatMember":
                if kw.get("chat_id")=="@aniworld":
                    if kw.get("user_id")==10:
                        return {"ok":False,"description":"bot is not admin"}
                    status="member" if kw.get("user_id") in (7,9) else "left"
                    return {"ok":True,"result":{"status":status}}
                return {"ok":True,"result":{"status":"administrator" if kw.get("user_id")==7 else "member"}}
            return {"ok":True,"result":{"username":"sentinel_bot","status":"member"}}
        main.api=fake; self.c=main.db()
    def tearDown(self):
        main.api=self.orig_api; main.OWNER_ID=self.orig_owner
        main.CHANNEL_ID=self.orig_channel
        main._REPLY_CTX.clear(); main._fsub_cooldown.clear()
    def msg(self,text,uid=7,mid=10,**extra):
        m={"message_id":mid,"chat":{"id":-5,"type":"supergroup","title":"Ani World"},
           "from":{"id":uid,"first_name":"Amane" if uid==7 else "New"},"text":text}
        m.update(extra); return m
    def sent(self): return [kw for m,kw in self.calls if m=="sendMessage"]
    def methods(self): return [m for m,_ in self.calls]
    def cb(self,data,uid=7,chat_id=-5,chat_type="supergroup"):
        main.handle_callback({"id":"cb","data":data,
            "from":{"id":uid,"first_name":"Amane"},
            "message":{"message_id":50,"chat":{"id":chat_id,"type":chat_type}}},self.c)
    def edits(self): return [kw for m,kw in self.calls if m=="editMessageText"]
    def test_setchannel_post_protect_channelstats(self):
        main.handle(self.msg("/post pehle channel jodo"),self.c)
        self.assertIn("/setchannel",self.sent()[-1]["text"])
        main.handle(self.msg("/setchannel https://t.me/aniworld",mid=11),self.c)
        self.assertEqual(main.channel_ref(self.c,-5),"@aniworld")
        self.assertIn("Channel Management",self.sent()[-1]["text"])
        main.handle(self.msg("/post Naya episode official site par hai",mid=12),self.c)
        post=[kw for kw in self.sent() if kw["chat_id"]=="@aniworld"][-1]
        self.assertIn("official site",post["text"]); self.assertFalse(post["protect_content"])
        main.handle(self.msg("/protect on",mid=13),self.c)
        self.assertEqual(main.get_setting(self.c,-5,"protect","off"),"on")
        reply={"message_id":3,"from":{"id":8,"first_name":"New"}}
        main.handle(self.msg("/post",mid=14,reply_to_message=reply),self.c)
        copy=[kw for m,kw in self.calls if m=="copyMessage"][-1]
        self.assertEqual((copy["chat_id"],copy["message_id"],copy["protect_content"]),
                         ("@aniworld",3,True))  # media copy + protected
        main.handle(self.msg("/channelstats",mid=15),self.c)
        self.assertIn("Ani World",self.sent()[-1]["text"])
        self.assertIn("1234",self.sent()[-1]["text"])
        main.handle(self.msg("/channel post dusra post",mid=16),self.c)
        self.assertIn("dusra post",[kw for kw in self.sent() if kw["chat_id"]=="@aniworld"][-1]["text"])
        main.handle(self.msg("/post admin nahi",uid=8,mid=17),self.c)
        self.assertIn("Admin only",self.sent()[-1]["text"])
    def test_schedule_list_unschedule_sweep(self):
        main.set_setting(self.c,-5,"channel","@aniworld")
        main.handle(self.msg("/schedule 2h Kal ka update official hai"),self.c)
        self.assertIn("Scheduled post #1",self.sent()[-1]["text"])
        main.handle(self.msg("/scheduled",mid=11),self.c)
        self.assertIn("Kal ka update",self.sent()[-1]["text"])
        main.handle(self.msg("/schedule 18:30 Sham wala post",mid=12),self.c)
        self.assertEqual(len(main.scheduled_list(self.c,-5)),2)
        main.handle(self.msg("/unschedule 2",mid=13),self.c)
        self.assertEqual(len(main.scheduled_list(self.c,-5)),1)
        pid=main.add_scheduled(self.c,-5,"@aniworld","due wala post",0,7)
        main.sweep_scheduled(self.c,now=9999999999)
        self.assertTrue(any(kw["chat_id"]=="@aniworld" and "due wala" in kw["text"]
                            for kw in self.sent()))  # auto-post
        self.assertEqual(main.scheduled_list(self.c,-5),[])
    def test_fsub_blocks_non_member_only(self):
        main.set_setting(self.c,-5,"channel","@aniworld")
        main.handle(self.msg("/fsub on"),self.c)
        self.assertEqual(main.get_setting(self.c,-5,"fsub","off"),"on")
        self.calls.clear()
        main.handle(self.msg("hello sab ko",uid=8,mid=11),self.c)  # channel join nahi
        self.assertIn("deleteMessage",self.methods())
        warn=[kw for kw in self.sent() if "channel join karo" in kw["text"]][-1]
        btns=[b for r in warn["reply_markup"]["inline_keyboard"] for b in r]
        self.assertTrue(any(b.get("url")=="https://t.me/aniworld" for b in btns))
        self.calls.clear()
        main.handle(self.msg("joined hoon main",uid=9,mid=12),self.c)  # joined member
        self.assertNotIn("deleteMessage",self.methods())
        main.handle(self.msg("api fail par bhi chalega",uid=10,mid=13),self.c)
        self.assertNotIn("deleteMessage",self.methods())  # fail-open
        main.handle(self.msg("/rules",uid=8,mid=14),self.c)  # command band nahi
        self.assertIn("Ani World Rules",self.sent()[-1]["text"])
    def test_mediaguard_dmca_and_copyright_page(self):
        main.handle(self.msg("/mediaguard on"),self.c)
        photo=[{"file_id":"x","file_unique_id":"uniq1"}]
        main.handle(self.msg("",uid=8,mid=11,photo=photo),self.c)
        self.assertNotIn("deleteMessage",self.methods())  # pehli baar ok
        main.handle(self.msg("",uid=9,mid=12,photo=photo),self.c)
        self.assertIn("deleteMessage",self.methods())  # repost delete
        reply={"message_id":11,"from":{"id":8,"first_name":"New"}}
        main.handle(self.msg("/dmca ye copyrighted hai",uid=9,mid=13,reply_to_message=reply),self.c)
        self.assertIn("Copyright report #1",self.sent()[-1]["text"])
        owner=[kw for kw in self.sent() if kw["chat_id"]==7][-1]
        datas=[b.get("callback_data") for r in owner["reply_markup"]["inline_keyboard"] for b in r]
        self.assertIn("m:dmdel:-5:11",datas)
        self.calls.clear()
        self.cb("m:dmdel:-5:11",chat_id=99,chat_type="private")
        self.assertIn(("deleteMessage",{"chat_id":-5,"message_id":11}),
                      [(m,kw) for m,kw in self.calls])
        self.cb("m:copyright")
        self.assertIn("Copyright Protection",self.edits()[-1]["text"])
        self.assertIn("Forward lock",self.edits()[-1]["text"])
        self.cb("m:togcr:copyright")
        self.assertEqual(main.get_setting(self.c,-5,"copyright"),"off")
        self.assertIn("Copyright Protection",self.edits()[-1]["text"])  # wahi page
        self.cb("m:channel",uid=99)
        self.assertIn("Telegram admin",self.edits()[-1]["text"])
    def test_main_menu_and_settings_scope(self):
        labels=[b["text"] for r in main.main_keyboard()["inline_keyboard"] for b in r]
        joined=" ".join(labels)
        for word in ("Community","Help Center","Owner","About Sentinel",
                     "Add Sentinel to Group","Cancel"):
            self.assertIn(word,joined)
        for gone in ("Top XP","Reminder"):
            self.assertNotIn(gone,joined)
        self.cb("m:settings")
        labels=" ".join(b["text"] for r in self.edits()[-1]["reply_markup"]["inline_keyboard"] for b in r)
        for word in ("Copyright","Media guard","Force-subscribe","Post protection","Channel"):
            self.assertIn(word,labels)
        self.cb("m:tog:fsub")
        self.assertEqual(main.get_setting(self.c,-5,"fsub","off"),"on")
        self.cb("m:channel")
        self.assertIn("Channel Management",self.edits()[-1]["text"])
        self.cb("m:togch:protect")
        self.assertEqual(main.get_setting(self.c,-5,"protect","off"),"on")
        self.assertIn("Channel Management",self.edits()[-1]["text"])

class SecureAllCommunity(unittest.TestCase):
    def setUp(self):
        self.calls=[]; self.orig_api=main.api; self.orig_owner=main.OWNER_ID
        main.OWNER_ID=7
        main.api=lambda m,**kw:(self.calls.append((m,kw)),
            {"ok":True,"result":{"username":"sentinel_bot","status":"administrator"}})[1]
        self.c=main.db()
    def tearDown(self):
        main.api=self.orig_api; main.OWNER_ID=self.orig_owner; main._REPLY_CTX.clear()
    def test_community_six_links_and_entertainment(self):
        text,kb=main.menu_page("community",self.c,-5,{"id":9},is_admin_user=False)
        urls=[b.get("url","") for row in kb["inline_keyboard"] for b in row]
        for u in ("AniWorldUpdates","AniWorld_AnimeNews","AniWorldAnnouncements",
                  "weare_sword","you_know_support","ask_and_listen"):
            self.assertTrue(any(u in x for x in urls),u)
        text,kb=main.menu_page("entertainment",self.c,-5,{"id":9})
        urls=[b.get("url","") for row in kb["inline_keyboard"] for b in row]
        self.assertTrue(any("Peakadvanture_bot" in x for x in urls))
        self.assertTrue(any("telegram-vc-music-bot" in x for x in urls))
        self.assertIn("assistant",text)
    def test_community_no_numbers_and_sword_gate(self):
        text,kb=main.menu_page("community",self.c,-5,{"id":9},is_admin_user=False)
        self.assertNotIn("Step",text); self.assertNotIn("1.",text)
        labels=[b["text"] for r in kb["inline_keyboard"] for b in r]
        self.assertFalse(any(t[:2] in ("1️⃣","2️⃣") for t in labels))
        self.assertTrue(any("Cancel" in t for t in labels))
        self.assertTrue(any(t.startswith("⬅️") for t in labels))
        w=main.welcome_text(self.c,-5,{"first_name":"A"},{"title":"G"})
        self.assertIn("weare_sword",w)
        # gate: join nahi = False, joined = True, check fail = None (fail-open)
        main.api=lambda m,**kw:{"ok":True,"result":{"status":"left"}}
        self.assertEqual(main.gate_status(99)[2],"weare_sword")
        main.api=lambda m,**kw:{"ok":True,"result":{"status":"member"}}
        self.assertIs(main.gate_status(99),True)
        main.api=lambda m,**kw:None
        self.assertIs(main.gate_status(12345),True)  # check fail = fail-open
        t,kb=main.gate_card()
        urls=[b.get("url","") for r in kb["inline_keyboard"] for b in r]
        self.assertIn("https://t.me/weare_sword",urls)
        self.assertTrue(any("Joined" in b["text"] for r in kb["inline_keyboard"] for b in r))
        # /start private bina join = menu khulega (soft links, force nahi)
        main.api=lambda m,**kw:(self.calls.append((m,kw)),
            {"ok":True,"result":{"status":"left"}})[1]
        self.calls.clear()
        main.handle({"message_id":1,"text":"/start","chat":{"id":99,"type":"private"},
                     "from":{"id":99,"first_name":"A"}},self.c)
        sent=str(self.calls)
        self.assertIn("Quick Start",sent)
        rows=main.cross_link_row(0); self.assertEqual(len(rows),2)
        self.assertNotEqual(main.cross_link_row(0),main.cross_link_row(1))
    def test_chainpost_no_numbers(self):
        for i in range(1,7):
            t=main.chainpost_text(i)
            self.assertNotIn("Step",t)
            self.assertIn("https://t.me/weare_sword",t)
        msg=lambda uid,txt: {"message_id":1,"text":txt,"chat":{"id":uid,"type":"private"},
                             "from":{"id":uid,"first_name":"A"}}
        main.handle(msg(99,"/chainpost"),self.c)
        self.assertFalse(any("Pinned Posts" in str(kw) for m,kw in self.calls))
    def test_secure_preset_and_manual_override(self):
        main.apply_secure_preset(self.c,-5,7)
        for k in ("antilink","captcha","clean","night","copyright","mediaguard","protect"):
            self.assertEqual(main.get_setting(self.c,-5,k),"on",k)
        self.assertEqual(main.get_setting(self.c,-5,"slow"),"5")
        self.assertEqual(main.channel_ref(self.c,-5),"@AniWorldUpdates")
        for kind in ("url","forward","inline","contact"):
            self.assertIn(kind,main.locked_types(self.c,-5))
        main.set_setting(self.c,-5,"night","off")  # manual override
        self.assertEqual(main.get_setting(self.c,-5,"night"),"off")
    def test_secure_button_admin_only_and_auto_on_admin(self):
        cb=lambda uid: main.handle_callback({"id":"x","data":"m:secure:apply",
            "from":{"id":uid},"message":{"message_id":1,
            "chat":{"id":-5,"type":"supergroup"}}},self.c)
        main.api=lambda m,**kw:(self.calls.append((m,kw)),
            {"ok":True,"result":{"status":"member"}})[1]
        cb(99); self.assertNotEqual(main.get_setting(self.c,-5,"fsub","off"),"on")
        main.handle_my_chat_member({"chat":{"id":-9,"type":"supergroup"},
            "from":{"id":7},"new_chat_member":{"status":"administrator"}},self.c)
        self.assertEqual(main.get_setting(self.c,-9,"captcha"),"on")
        self.assertIn("sendMessage",[m for m,_ in self.calls])
    def test_channel_post_audit_and_alert(self):
        main.handle_channel_post({"chat":{"id":-1001,"type":"channel","title":"News"},
            "text":"free https://gogoanime.example"},self.c)
        self.assertEqual(self.c.execute(
            "SELECT COUNT(*) FROM audit WHERE action='channel-post'").fetchone()[0],1)
        self.assertTrue(any(kw.get("chat_id")==7 for m,kw in self.calls if m=="sendMessage"))


class BannerDesign(unittest.TestCase):
    """Har reply: category banner picture + clean card; fail = text fallback."""
    def setUp(self):
        self.calls=[]; self.photos=[]
        self.orig_api, self.orig_photo = main.api, main.send_photo
        self.orig_multi, self.orig_owner = main._multipart, main.OWNER_ID
        main.OWNER_ID=7
        main.api=lambda method,**kw:(self.calls.append((method,kw)),
            {"ok":True,"result":{"username":"sentinel_bot","status":"administrator",
             "photo":[{"file_id":"fid-banner"}]}})[1]
        main.send_photo=lambda chat_id,photo,caption="",**kw:(
            self.photos.append((chat_id,photo,caption,kw)),{"ok":True})[1]
    def tearDown(self):
        main.api, main.send_photo = self.orig_api, self.orig_photo
        main._multipart, main.OWNER_ID = self.orig_multi, self.orig_owner
        main._REPLY_CTX.clear(); main._PHOTO_FILE_IDS.clear()
    def msg(self,text,uid=7,mid=10,**extra):
        m={"message_id":mid,"chat":{"id":-5,"type":"supergroup","title":"Ani World"},
           "from":{"id":uid,"first_name":"Amane"},"text":text}
        m.update(extra); return m
    def test_category_banners_embedded_and_inferred(self):
        import base64
        for cat in ("home","security","management","channel","copyright",
                    "entertainment","help","owner","welcome","alert"):
            data=base64.b64decode(main.CATEGORY_BANNERS_B64[cat])
            self.assertTrue(data.startswith(b"\xff\xd8"),cat)  # JPEG
            self.assertGreater(len(data),10000,cat)
        self.assertEqual(main.banner_category("© Copyright report"),"copyright")
        self.assertEqual(main.banner_category("📢 Channel panel"),"channel")
        self.assertEqual(main.banner_category("🎮 Entertainment bots"),"entertainment")
        self.assertEqual(main.banner_category("👑 Owner panel"),"owner")
        self.assertEqual(main.banner_category("⚠️ Warn 1/3"),"alert")
        self.assertEqual(main.banner_category("🔇 Muted."),"security")
        self.assertEqual(main.banner_category("📜 Rules"),"help")
    def test_every_command_reply_has_banner(self):
        c=main.db()
        for cmd in ("/rules","/commands","/ping","/secure","/channel","/copyright"):
            self.photos.clear(); main.handle(self.msg(cmd),c)
            self.assertTrue(self.photos,cmd)
            self.assertTrue(self.photos[-1][1],cmd)  # picture bytes/file_id
            self.assertIn("inline_keyboard",self.photos[-1][3]["reply_markup"],cmd)
            self.assertLessEqual(len(self.photos[-1][2]),1024,cmd)
        # moderation action reply
        self.photos.clear()
        main.handle(self.msg("/warn",reply_to_message={"message_id":1,"from":{"id":9}}),c)
        self.assertTrue(self.photos and "Warn" in self.photos[-1][2])
    def test_automated_notice_and_owner_report_banner(self):
        c=main.db()
        main.guard_strike(c,-5,{"id":9,"first_name":"Spam"},"link")
        self.assertTrue(self.photos and "Strike" in self.photos[-1][2])
        self.photos.clear()
        main.ADMIN_LOG_CHAT_ID="-100777"
        try:
            main.log_admin("Guard link chat -5 user 9",c,-5,0,9,"guard")
        finally:
            main.ADMIN_LOG_CHAT_ID=""
        self.assertTrue(self.photos and self.photos[-1][0]==-100777)
    def test_photo_fail_text_fallback_and_overflow(self):
        main.send_photo=lambda *a,**kw: None
        main.send(99,"🛡️ Test card\nline")
        sent=[kw for m,kw in self.calls if m=="sendMessage"]
        self.assertIn("Test card",sent[-1]["text"])  # crash nahi, text gaya
        # lambi details: banner caption chhota, poora text neeche
        self.photos.clear()
        main.send_photo=lambda chat_id,photo,caption="",**kw:(
            self.photos.append((chat_id,photo,caption,kw)),{"ok":True})[1]
        long_text="📜 Logs\n"+"x"*2000
        main.send(99,long_text)
        self.assertLessEqual(len(self.photos[-1][2]),1024)
        sent=[kw for m,kw in self.calls if m=="sendMessage"]
        self.assertIn("x"*2000,sent[-1]["text"])  # kuch kata nahi
    def test_file_id_cache_and_media_edit_swap(self):
        # pehla upload file_id cache kare, dusra wahi use kare
        main.send_photo=self.orig_photo
        main._multipart=lambda method,fields,ff,fn,data,ctype="image/jpeg":(
            self.calls.append((method,fields)),
            {"ok":True,"result":{"photo":[{"file_id":"cached-1"}]}})[1]
        main.send(99,"🛡️ Secure All ON",banner="security")
        self.assertEqual(main._PHOTO_FILE_IDS.get("security"),"cached-1")
        main.send(99,"🛡️ Secure All ON",banner="security")
        photo_calls=[kw for m,kw in self.calls if m=="sendPhoto"]
        self.assertEqual(photo_calls[-1]["photo"],"cached-1")  # dobara upload nahi
        # submenu: photo message par category banner swap (editMessageMedia)
        self.calls.clear()
        msg={"message_id":50,"chat":{"id":-5,"type":"supergroup"},
             "photo":[{"file_id":"old"}]}
        main.edit_menu(msg,"© Copyright Guard\n──────────────────\nreport karo",
                       main.back_keyboard(),category="copyright")
        media=[kw for m,kw in self.calls if m=="editMessageMedia"]
        self.assertTrue(media)
        self.assertIn("Copyright Guard",media[-1]["media"]["caption"])
        # media edit fail -> caption edit fallback
        main._multipart=lambda *a,**kw: None
        main._PHOTO_FILE_IDS.pop("copyright",None)
        self.calls.clear()
        main.edit_menu(msg,"© Copyright Guard\n──────────────────\nreport karo",
                       main.back_keyboard(),category="copyright")
        self.assertIn("editMessageCaption",[m for m,_ in self.calls])


class OwnerPanel(unittest.TestCase):
    """Owner: chats list/stats/alerts/logs/gban/remote security. Chat content nahi."""
    def setUp(self):
        self.calls=[]; self.orig_api=main.api; self.orig_owner=main.OWNER_ID
        main.OWNER_ID=7
        main.api=lambda method,**kw:(self.calls.append((method,kw)),
            {"ok":True,"result":{"username":"sentinel_bot","status":"administrator"}})[1]
        self.c=main.db()
        main.record_chat(self.c,{"id":-5,"type":"supergroup","title":"Ani World",
                                 "username":"weare_sword"},bot_status="administrator")
        main.record_chat(self.c,{"id":-1001,"type":"channel","title":"AniWorld Updates",
                                 "username":"AniWorldUpdates"},bot_status="administrator")
    def tearDown(self):
        main.api=self.orig_api; main.OWNER_ID=self.orig_owner; main._REPLY_CTX.clear()
    def cb(self,data,uid=7):
        main.handle_callback({"id":"cb","data":data,
            "from":{"id":uid,"first_name":"Amane"},
            "message":{"message_id":50,"chat":{"id":7,"type":"private"}}},self.c)
    def edits(self):
        return [kw for m,kw in self.calls if m in ("editMessageText","editMessageCaption")]
    def test_owner_hub_chats_stats_alerts_logs(self):
        main.record_audit(self.c,-5,0,9,"guard","secret chat text yahan nahi dikhna chahiye")
        main.add_gban(self.c,42,"spam")
        for page,needed in (("owner","Owner Panel"),("ownerchats","Ani World"),
                            ("ownerstats","Bot Stats"),("owneral","Security Alerts"),
                            ("ownerlogs","Audit Logs"),("ownergbans","Global Bans"),
                            ("ownercmds","Owner Commands")):
            text,kb=main.menu_page(page,self.c,7,{"id":7},is_admin_user=True)
            self.assertIn(needed,text,page)
            self.assertNotIn("secret chat text",text,page)  # chat content kabhi nahi
        text,_=main.menu_page("ownerchats",self.c,7,{"id":7},is_admin_user=True)
        self.assertIn("AniWorld Updates",text)
        # non-owner ko kuch nahi
        for page in ("owner","ownerchats","owneral","ownerlogs","ownergbans"):
            text,_=main.menu_page(page,self.c,7,{"id":99},is_admin_user=False)
            self.assertIn("sirf owner",text,page)
    def test_remote_security_only_and_owner_only(self):
        self.cb("m:owntog:-5:antilink")
        self.assertEqual(main.get_setting(self.c,-5,"antilink"),"off")
        self.assertIn("Remote Security",self.edits()[-1]["text"])
        # non-security setting remote se nahi badlegi
        main.set_setting(self.c,-5,"welcome","on")
        self.cb("m:owntog:-5:welcome")
        self.assertEqual(main.get_setting(self.c,-5,"welcome"),"on")
        # non-owner toggle nahi kar sakta
        self.cb("m:owntog:-5:antilink",uid=99)
        self.assertEqual(main.get_setting(self.c,-5,"antilink"),"off")
        self.assertIn("sirf owner",self.edits()[-1]["text"])
    def test_owner_unban_button_and_commands_split(self):
        main.add_gban(self.c,42,"spam")
        self.cb("m:ownungban:42")
        self.assertFalse(main.is_gbanned(self.c,42))
        public=main.commands_text()
        self.assertIn("/secure — Ek tap mein full security ON",public)
        self.assertNotIn("/panel",public)  # owner commands alag
        self.assertIn("/panel",main.commands_text(is_owner=True))
        self.assertIn("sirf bot owner",main.owner_commands_text())
    def test_channel_post_content_not_stored(self):
        main.handle_channel_post({"chat":{"id":-1002,"type":"channel","title":"News"},
            "text":"private post content"},self.c)
        detail=self.c.execute(
            "SELECT detail FROM audit WHERE action='channel-post'").fetchone()[0]
        self.assertEqual(detail,"")
        self.assertTrue(any(ch["chat_id"]==-1002 for ch in main.known_chats(self.c)))


class MaxProtection(unittest.TestCase):
    """Maximum copyright+security: episode-leak, obfuscated link, owner alert."""
    def setUp(self):
        self.calls=[]; self.orig_api=main.api; self.orig_owner=main.OWNER_ID
        main.OWNER_ID=7
        main.api=lambda m,**kw:(self.calls.append((m,kw)),
            {"ok":True,"result":{"username":"sentinel_bot","status":"member"}})[1]
        self.c=main.db()
    def tearDown(self):
        main.api=self.orig_api; main.OWNER_ID=self.orig_owner; main._REPLY_CTX.clear()
    def msg(self,text,uid=9,mid=10,**extra):
        m={"message_id":mid,"chat":{"id":-5,"type":"supergroup","title":"Ani World"},
           "from":{"id":uid,"first_name":"New"},"text":text}
        m.update(extra); return m
    def test_episode_leak_patterns_and_safe_text(self):
        self.assertTrue(main.copyright_reason("ep 12 download link bhejo"))
        self.assertTrue(main.copyright_reason("gogo anime dot io par dekho"))
        self.assertTrue(main.copyright_reason("watch anime online free yahan"))
        self.assertEqual(main.copyright_reason("kal episode 12 aayega, excited!"),"")
        self.assertEqual(main.copyright_reason("episode 12 discussion 720p mein dekha"),"")
        self.assertEqual(main.copyright_reason("official site par dekho"),"")
    def test_msg_level_check_filename_entity_forward(self):
        self.assertTrue(main.copyright_reason_msg(
            {"document":{"file_name":"Show.S01E02.720p.mkv"}}))
        self.assertTrue(main.copyright_reason_msg(
            {"text":"dekho","entities":[{"url":"https://nyaa"+".si/view/1"}]}))
        self.assertTrue(main.copyright_reason_msg(
            {"forward_origin":{"chat":{"username":"gogoanime_official"}}}))
        self.assertEqual(main.copyright_reason_msg({"text":"nice episode tha"}),"")
    def test_group_copyright_delete_strike_owner_alert(self):
        main.handle(self.msg("ep 12 download link"),self.c)
        self.assertIn("deleteMessage",[m for m,_ in self.calls])
        owner=[kw for m,kw in self.calls if m=="sendMessage" and kw.get("chat_id")==7]
        self.assertTrue(any("Copyright block" in kw.get("text","") for kw in owner))
        self.assertNotIn("download link",owner[-1]["text"])  # content forward nahi
    def test_channel_post_alert_has_delete_button(self):
        main.handle_channel_post({"message_id":44,
            "chat":{"id":-1001,"type":"channel","title":"News"},
            "text":"ep 9 download link"},self.c)
        owner=[kw for m,kw in self.calls if m=="sendMessage" and kw.get("chat_id")==7]
        kb=str(owner[-1].get("reply_markup",""))
        self.assertIn("m:dmdel:-1001:44",kb)
    def test_secure_preset_extra_locks_and_honest_limit(self):
        main.apply_secure_preset(self.c,-5,7)
        for kind in ("url","forward","inline","contact","poll","location"):
            self.assertIn(kind,main.locked_types(self.c,-5))
        text,kb=main.menu_page("copyright",self.c,-5,{"id":7},is_admin_user=True)
        self.assertIn("100% guarantee koi bot nahi",text)
        self.assertNotIn("encrypted backups",main.main_menu_text())

    def test_daily_report_auto_once_and_owner_command(self):
        import time as _t
        now=int(_t.time())
        # aaj 10 baje IST ka epoch banao
        ist=now+19800; midnight=ist-(ist%86400); ten_ist=midnight-19800+10*3600
        self.assertTrue(main.sweep_daily_report(self.c,ten_ist))
        self.assertFalse(main.sweep_daily_report(self.c,ten_ist+60))  # dobara nahi
        owner=[kw for m,kw in self.calls if m in ("sendMessage","sendPhoto")
               and kw.get("chat_id")==7]
        self.assertTrue(owner)
        self.assertIn("Daily Owner Report",main.daily_report_text(self.c,ten_ist))
        self.assertIn("dailyreport",[c for c,_ in main.OWNER_CMDS])
        self.assertNotIn("/dailyreport",main.commands_text())
    def test_zombie_sweep_weekly_baseline_then_clean(self):
        main.record_chat(self.c,{"id":-5,"type":"supergroup","title":"Ani World"},
                         bot_status="administrator")
        main.upsert_member(self.c,-5,{"id":42,"first_name":"Gone"},status="member")
        now=2000000000
        self.assertEqual(main.sweep_zombie_cleanup(self.c,now),0)  # baseline
        main.api=lambda m,**kw:(self.calls.append((m,kw)),
            {"ok":True,"result":{"status":"left","user":{"id":42}}})[1]
        self.assertEqual(main.sweep_zombie_cleanup(self.c,now+8*86400),1)
        self.assertIsNone(main.member_row(self.c,-5,42))

    def test_owner_button_opens_im_amane(self):
        rows=main.main_keyboard()["inline_keyboard"]
        owner=[b for r in rows for b in r if "Owner" in b["text"]][0]
        self.assertEqual(owner.get("url"),"https://t.me/im_amane")
        text,kb=main.menu_page("owner",self.c,-5,{"id":7},is_admin_user=True)
        self.assertNotIn("@im_amane",text)  # username sirf Owner button link mein
    def test_no_entertainment_members_buttons_back_cancel_everywhere(self):
        for page,adm in (("community",False),("helpcenter",False),("helpcenter",True),
                         ("admin",True),("manage",True),("about",False),
                         ("settings",True),("owner",True),("rules",False)):
            text,kb=main.menu_page(page,self.c,-5,{"id":7},is_admin_user=adm)
            labels=[b["text"] for r in kb["inline_keyboard"] for b in r]
            self.assertFalse(any("Entertainment" in t for t in labels),page)
            self.assertFalse(any(t=="👥 Members" for t in labels),page)
            self.assertTrue(any("Cancel" in t for t in labels),page)
            self.assertTrue(any(t.startswith("⬅️") for t in labels),page)
        # normal user ko admin page nahi khulta, label saaf hai
        text,kb=main.menu_page("admin",self.c,-5,{"id":99},is_admin_user=False)
        self.assertIn("Telegram admin (ya bot owner)",text)
        text,kb=main.menu_page("helpcenter",self.c,-5,{"id":99},is_admin_user=False)
        labels=[b["text"] for r in kb["inline_keyboard"] for b in r]
        self.assertFalse(any("Group Admin" in t for t in labels))
