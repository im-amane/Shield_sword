"""Sentinel - Ani World Telegram security & management bot (stdlib only).

Rebuilt after the old app/ package was deleted from the repo, which left
main.py importing a missing module. One file, no dependencies: long
polling via urllib, SQLite for XP/warns/reports.

Env: BOT_TOKEN, OWNER_ID required. Optional: DATABASE_PATH, MAIN_GROUP_URL,
ADMIN_LOG_CHAT_ID, BAD_WORDS, RAID_WARN_JOINS, RAID_JOINS, RAID_WINDOW_SECONDS,
CAPTCHA_SECONDS, NEW_MEMBER_LINK_HOURS, BACKUP_DIR, BACKUP_KEEP, BACKUP_INTERVAL_HOURS.
Secrets live only in host env vars - never in chat or GitHub.
"""
import glob, hashlib, json, os, random, re, sqlite3, time, urllib.request, urllib.error, uuid
from collections import defaultdict, deque

TOKEN = os.environ.get("BOT_TOKEN", "")
OWNER_ID = int(os.environ.get("OWNER_ID", "0") or 0)
DB_PATH = os.environ.get("DATABASE_PATH", "aniworld.sqlite3")
MAIN_GROUP_URL = os.environ.get("MAIN_GROUP_URL", "")
ADMIN_LOG_CHAT_ID = os.environ.get("ADMIN_LOG_CHAT_ID", "")
BAD_WORDS = [w.strip().lower() for w in os.environ.get("BAD_WORDS", "").split(",") if w.strip()]
def _env_int(name, default):
    try: return int(os.environ.get(name, "") or default)
    except ValueError: return default
RAID_WARN_JOINS=_env_int("RAID_WARN_JOINS",20)      # joins/window -> owner alert
RAID_JOINS=_env_int("RAID_JOINS",50)                # joins/window -> raid mode
RAID_WINDOW=_env_int("RAID_WINDOW_SECONDS",60)
RAID_MODE_SECONDS=_env_int("RAID_MODE_SECONDS",600)
CAPTCHA_SECONDS=_env_int("CAPTCHA_SECONDS",180)
NEW_MEMBER_LINK_HOURS=_env_int("NEW_MEMBER_LINK_HOURS",24)
BACKUP_DIR=os.environ.get("BACKUP_DIR","backups")
BACKUP_KEEP=_env_int("BACKUP_KEEP",7)
BACKUP_INTERVAL_HOURS=_env_int("BACKUP_INTERVAL_HOURS",24)
LINK_RE = re.compile(r"(https?://|t\.me/|www\.)", re.I)

RULES = ("🛡️ Ani World Rules\n"
         "1. Respect everyone - no abuse, hate or harassment.\n"
         "2. No spam, flood or unsolicited promotion links.\n"
         "3. No spoilers without a spoiler tag.\n"
         "4. Use official/legal sources for anime & manga.\n"
         "5. Admins' word is final - appeal politely in DM.\n"
         "Break rules = warn → mute → ban.")
WELCOME = ("Welcome to Ani World, {name}! 🥷\n"
           "Read /rules, say hi, and tell us your favourite anime.\n"
           "Chat to earn XP and climb Genin → Chunin → Jonin → Hokage.")

# ---------- pure helpers (tested) ----------
def rank_for_xp(xp):
    for need, name in [(5000, "Hokage"), (2000, "Jonin"), (500, "Chunin"), (0, "Genin")]:
        if xp >= need:
            return name
    return "Genin"

def xp_for_message(text):
    return 5 if len((text or "").strip()) >= 3 else 0

def contains_bad_word(text, words=BAD_WORDS):
    low = (text or "").lower()
    return any(re.search(r"\b" + re.escape(w) + r"\b", low) for w in words)

def contains_link(text):
    return bool(LINK_RE.search(text or ""))

def id_text(chat_id, user_id, username=""):
    """PR #32 intent, rebuilt: /id shows Chat ID + User ID, copyable."""
    lines = [f"Chat ID: `{chat_id}`", f"User ID: `{user_id}`"]
    if username:
        lines.append(f"Username: @{username}")
    return "\n".join(lines)

def captcha():
    a, b = random.randint(2, 9), random.randint(2, 9)
    return a, b, a + b

class FloodGuard:
    def __init__(self, limit=6, window=10):
        self.limit, self.window, self.hits = limit, window, defaultdict(deque)
    def check(self, user_id, now=None):
        now = now or time.time()
        q = self.hits[user_id]
        while q and q[0] < now - self.window:
            q.popleft()
        q.append(now)
        return len(q) > self.limit

class RaidGuard:
    """Join-velocity guard: warn threshold, then raid mode per chat."""
    def __init__(self, warn=RAID_WARN_JOINS, raid=RAID_JOINS, window=RAID_WINDOW, mode_seconds=RAID_MODE_SECONDS):
        self.warn,self.raid,self.window,self.mode_seconds=warn,raid,window,mode_seconds
        self.joins=defaultdict(deque); self.raid_until={}
    def record_join(self, chat_id, now=None):
        now=now or time.time(); q=self.joins[chat_id]
        while q and q[0] < now-self.window: q.popleft()
        q.append(now); n=len(q)
        if n>=self.raid:
            self.raid_until[chat_id]=now+self.mode_seconds; return "raid",n
        if n>=self.warn: return "warn",n
        return "ok",n
    def in_raid(self, chat_id, now=None):
        return self.raid_until.get(chat_id,0) > (now or time.time())
    def set_raid(self, chat_id, on, now=None):
        self.raid_until[chat_id]=(now or time.time())+self.mode_seconds if on else 0

class DuplicateGuard:
    """Same normalized text repeated quickly = spam."""
    def __init__(self, limit=3, window=60):
        self.limit,self.window,self.seen=limit,window,defaultdict(deque)
    def check(self, chat_id, user_id, text, now=None):
        now=now or time.time()
        key=(chat_id,user_id,hashlib.sha1(normalize_text(text).encode()).hexdigest())
        q=self.seen[key]
        while q and q[0] < now-self.window: q.popleft()
        q.append(now); return len(q)>=self.limit

def normalize_text(text):
    return re.sub(r"\s+"," ",(text or "").strip().lower())

def mention_count(text):
    return len(re.findall(r"@[A-Za-z0-9_]{3,}", text or ""))

def caps_ratio(text):
    letters=[c for c in (text or "") if c.isalpha()]
    return (sum(c.isupper() for c in letters)/len(letters)) if len(letters)>=20 else 0.0

def spam_reason(text, *, is_new_member=False, antilink=True, bad_words=BAD_WORDS):
    """Return a short reason string or '' - automated guard, no admin needed."""
    t=text or ""
    if contains_bad_word(t,bad_words): return "bad word"
    if antilink and contains_link(t): return "link"
    if mention_count(t)>=5: return "mention spam"
    if caps_ratio(t)>0.8: return "caps spam"
    if len(t)>1500: return "oversized message"
    if is_new_member and (contains_link(t) or mention_count(t)>=2): return "new-member promo"
    return ""

def strike_action(strikes):
    """Escalation ladder for automated guard strikes."""
    if strikes>=4: return ("ban",0)
    if strikes==3: return ("mute",3600)
    if strikes==2: return ("mute",600)
    return ("warn",0)

TEXT_ONLY={"can_send_messages":True,"can_send_audios":False,"can_send_documents":False,
 "can_send_photos":False,"can_send_videos":False,"can_send_video_notes":False,
 "can_send_voice_notes":False,"can_send_polls":False,"can_send_other_messages":False,
 "can_add_web_page_previews":False}
FULL_PERMS={"can_send_messages":True,"can_send_audios":True,"can_send_documents":True,
 "can_send_photos":True,"can_send_videos":True,"can_send_video_notes":True,
 "can_send_voice_notes":True,"can_send_polls":True,"can_send_other_messages":True,
 "can_add_web_page_previews":True}

# ---------- db ----------
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("CREATE TABLE IF NOT EXISTS xp(user_id INTEGER PRIMARY KEY, xp INTEGER DEFAULT 0, name TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS warns(chat_id INTEGER, user_id INTEGER, count INTEGER DEFAULT 0, PRIMARY KEY(chat_id,user_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER, reporter INTEGER, target INTEGER, reason TEXT, ts INTEGER)")
    conn.execute("""CREATE TABLE IF NOT EXISTS members(chat_id INTEGER,user_id INTEGER,username TEXT,first_name TEXT,last_name TEXT,
      joined_at INTEGER,last_seen INTEGER,msg_count INTEGER DEFAULT 0,status TEXT DEFAULT 'member',verified INTEGER DEFAULT 0,
      PRIMARY KEY(chat_id,user_id))""")
    conn.execute("CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,ts INTEGER,chat_id INTEGER,actor INTEGER,target INTEGER,action TEXT,detail TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS strikes(chat_id INTEGER,user_id INTEGER,count INTEGER DEFAULT 0,last_ts INTEGER,PRIMARY KEY(chat_id,user_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS chat_settings(chat_id INTEGER,key TEXT,value TEXT,PRIMARY KEY(chat_id,key))")
    return conn

def upsert_member(conn, chat_id, user, now=None, joined=False, count_msg=False, status=None, verified=None):
    now=int(now or time.time()); uid=user.get("id")
    if not uid: return None
    conn.execute("""INSERT INTO members(chat_id,user_id,username,first_name,last_name,joined_at,last_seen,msg_count,status,verified)
      VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(chat_id,user_id) DO UPDATE SET
      username=excluded.username,first_name=excluded.first_name,last_name=excluded.last_name,
      last_seen=excluded.last_seen,msg_count=msg_count+excluded.msg_count,
      status=COALESCE(?,status),verified=COALESCE(?,verified)""",
      (chat_id,uid,user.get("username",""),user.get("first_name",""),user.get("last_name",""),
       now,now,1 if count_msg else 0,status or "member",1 if verified else 0,status,
       (1 if verified else 0) if verified is not None else None))
    conn.commit()
    return member_row(conn,chat_id,uid)

def member_row(conn, chat_id, user_id):
    cur=conn.execute("SELECT chat_id,user_id,username,first_name,last_name,joined_at,last_seen,msg_count,status,verified FROM members WHERE chat_id=? AND user_id=?",(chat_id,user_id))
    r=cur.fetchone()
    if not r: return None
    keys=["chat_id","user_id","username","first_name","last_name","joined_at","last_seen","msg_count","status","verified"]
    return dict(zip(keys,r))

def member_text(conn, chat_id, user_id):
    m=member_row(conn,chat_id,user_id)
    if not m: return f"Member `{user_id}` ka record nahi hai (bot ke saamne kabhi active nahi hua)."
    xp_row=conn.execute("SELECT xp FROM xp WHERE user_id=?",(user_id,)).fetchone(); xp=xp_row[0] if xp_row else 0
    w_row=conn.execute("SELECT count FROM warns WHERE chat_id=? AND user_id=?",(chat_id,user_id)).fetchone()
    s_row=conn.execute("SELECT count FROM strikes WHERE chat_id=? AND user_id=?",(chat_id,user_id)).fetchone()
    fmt=lambda ts: time.strftime("%Y-%m-%d %H:%M UTC",time.gmtime(ts)) if ts else "-"
    name=" ".join(x for x in [m["first_name"],m["last_name"]] if x) or "shinobi"
    return (f"👤 {name}"+(f" (@{m['username']})" if m["username"] else "")+
      f"\nUser ID: `{user_id}` · Status: {m['status']} · Verified: {'yes' if m['verified'] else 'no'}"
      f"\nJoined/recorded: {fmt(m['joined_at'])} · Last seen: {fmt(m['last_seen'])}"
      f"\nMessages: {m['msg_count']} · XP: {xp} ({rank_for_xp(xp)}) · Warns: {w_row[0] if w_row else 0}/3 · Guard strikes: {s_row[0] if s_row else 0}")

def record_audit(conn, chat_id, actor, target, action, detail=""):
    conn.execute("INSERT INTO audit(ts,chat_id,actor,target,action,detail) VALUES(?,?,?,?,?,?)",
                 (int(time.time()),chat_id,actor,target,action,detail)); conn.commit()

def add_strike(conn, chat_id, user_id):
    conn.execute("INSERT INTO strikes(chat_id,user_id,count,last_ts) VALUES(?,?,1,?) ON CONFLICT(chat_id,user_id) DO UPDATE SET count=count+1,last_ts=excluded.last_ts",
                 (chat_id,user_id,int(time.time()))); conn.commit()
    return conn.execute("SELECT count FROM strikes WHERE chat_id=? AND user_id=?",(chat_id,user_id)).fetchone()[0]

def get_setting(conn, chat_id, key, default="on"):
    r=conn.execute("SELECT value FROM chat_settings WHERE chat_id=? AND key=?",(chat_id,key)).fetchone()
    return r[0] if r else default

def set_setting(conn, chat_id, key, value):
    conn.execute("INSERT INTO chat_settings(chat_id,key,value) VALUES(?,?,?) ON CONFLICT(chat_id,key) DO UPDATE SET value=excluded.value",
                 (chat_id,key,value)); conn.commit()

def backup_db(conn, backup_dir=BACKUP_DIR, keep=BACKUP_KEEP, now=None):
    """Consistent SQLite snapshot via backup API + rotation. Returns path."""
    os.makedirs(backup_dir,exist_ok=True)
    stamp=time.strftime("%Y%m%d-%H%M%S",time.gmtime(now or time.time()))
    path=os.path.join(backup_dir,f"sentinel-{stamp}.sqlite3")
    dest=sqlite3.connect(path)
    try: conn.backup(dest)
    finally: dest.close()
    check=sqlite3.connect(path)
    ok=check.execute("PRAGMA integrity_check").fetchone()[0]; check.close()
    if ok!="ok": raise RuntimeError(f"backup integrity: {ok}")
    old=sorted(glob.glob(os.path.join(backup_dir,"sentinel-*.sqlite3")))
    for f in old[:-keep] if keep>0 else []:
        try: os.remove(f)
        except OSError: pass
    return path

def add_xp(conn, user_id, amount, name=""):
    conn.execute("INSERT INTO xp(user_id,xp,name) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET xp=xp+excluded.xp, name=excluded.name",
                 (user_id, amount, name)); conn.commit()
    return conn.execute("SELECT xp FROM xp WHERE user_id=?", (user_id,)).fetchone()[0]

def add_warn(conn, chat_id, user_id, delta=1):
    conn.execute("INSERT INTO warns(chat_id,user_id,count) VALUES(?,?,?) ON CONFLICT(chat_id,user_id) DO UPDATE SET count=MAX(0,count+excluded.count)",
                 (chat_id, user_id, delta)); conn.commit()
    return conn.execute("SELECT count FROM warns WHERE chat_id=? AND user_id=?", (chat_id, user_id)).fetchone()[0]

# ---------- telegram api ----------
def api(method, **params):
    if not TOKEN:
        return None
    req = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}",
        data=json.dumps(params).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=35) as r:
            return json.loads(r.read())
    except Exception as e:
        print(f"[api] {method} error: {e}", flush=True)
        return None

def send(chat_id, text, **kw):
    return api("sendMessage", chat_id=chat_id, text=text, **kw)

def is_admin(chat_id, user_id):
    if user_id == OWNER_ID:
        return True
    r = api("getChatMember", chat_id=chat_id, user_id=user_id)
    return bool(r and r.get("result", {}).get("status") in ("administrator", "creator"))

def log_admin(text, conn=None, chat_id=0, actor=0, target=0, action="log"):
    """Admin log: audit table (always) + ADMIN_LOG_CHAT_ID channel if set."""
    if conn is not None:
        record_audit(conn, chat_id, actor, target, action, text[:500])
    if ADMIN_LOG_CHAT_ID:
        send(int(ADMIN_LOG_CHAT_ID), "🛡️ "+text)

def send_document(chat_id, path, caption=""):
    if not TOKEN: return None
    boundary="sentinel"+uuid.uuid4().hex
    with open(path,"rb") as f: data=f.read()
    body=(f"--{boundary}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{chat_id}\r\n"
          f"--{boundary}\r\nContent-Disposition: form-data; name=\"caption\"\r\n\r\n{caption}\r\n"
          f"--{boundary}\r\nContent-Disposition: form-data; name=\"document\"; filename=\"{os.path.basename(path)}\"\r\n"
          "Content-Type: application/octet-stream\r\n\r\n").encode()+data+f"\r\n--{boundary}--\r\n".encode()
    req=urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/sendDocument",data=body,
        headers={"Content-Type":f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req,timeout=60) as r: return json.loads(r.read())
    except Exception as e:
        print(f"[api] sendDocument error: {e}",flush=True); return None

def anime_search(query):
    """AniList GraphQL, no key needed."""
    gql = "query($s:String){Media(search:$s,type:ANIME){title{romaji english} averageScore episodes status description(asHtml:false) siteUrl}}"
    req = urllib.request.Request("https://graphql.anilist.co",
        data=json.dumps({"query": gql, "variables": {"s": query}}).encode(),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            m = json.loads(r.read())["data"]["Media"]
    except Exception:
        return "Anime nahi mila / AniList down hai, baad mein try karo."
    if not m:
        return "Anime nahi mila."
    t = m["title"].get("english") or m["title"].get("romaji")
    desc = re.sub("<[^>]+>", "", m.get("description") or "")[:300]
    return f"🎌 {t}\nScore: {m.get('averageScore')}/100 · Episodes: {m.get('episodes')} · {m.get('status')}\n{desc}\n{m.get('siteUrl','')}"

HELP = ("🛡️ Sentinel commands\n/start /rules /id /rank /top /anime <name> /member (reply)\n"
        "/report (reply karke) - admin ko report\n"
        "Admin: /warn /unwarn /mute /unmute /ban /kick /unban /purge /members /logs\n"
        "Admin: /raidmode on|off|status /settings /antilink on|off /captcha on|off\n"
        "Owner: /panel /backup")

pending_captcha = {}  # (chat_id,user_id) -> (answer, expiry_ts)
flood = FloodGuard(); raid_guard = RaidGuard(); dup_guard = DuplicateGuard()

def sweep_captcha(conn, now=None):
    """Unverified after CAPTCHA_SECONDS: kick (can rejoin), audit + log."""
    now=now or time.time()
    for (chat_id,uid),(ans,expiry) in list(pending_captcha.items()):
        if expiry<=now:
            pending_captcha.pop((chat_id,uid),None)
            api("banChatMember",chat_id=chat_id,user_id=uid)
            api("unbanChatMember",chat_id=chat_id,user_id=uid,only_if_banned=True)
            upsert_member(conn,chat_id,{"id":uid},status="kicked-unverified")
            log_admin(f"Captcha timeout kick chat {chat_id} user {uid}",conn,chat_id,0,uid,"captcha-kick")

def handle(msg, conn):
    chat = msg.get("chat", {}); chat_id = chat.get("id")
    user = msg.get("from", {}); uid = user.get("id")
    text = msg.get("text", "") or ""
    if not chat_id or not uid:
        return
    # member details: record everyone the bot sees
    if chat.get("type") in ("group","supergroup"):
        upsert_member(conn, chat_id, user, count_msg=bool(text))
    # left member
    left=msg.get("left_chat_member")
    if left:
        upsert_member(conn, chat_id, left, status="left")
        log_admin(f"Member left chat {chat_id} user {left.get('id')}",conn,chat_id,uid,left.get("id"),"leave")
    # new members: raid guard + welcome + captcha (text-only until verified)
    for m in msg.get("new_chat_members", []) or []:
        if m.get("is_bot"):
            if uid != OWNER_ID and not is_admin(chat_id, uid):
                api("banChatMember",chat_id=chat_id,user_id=m["id"])
                log_admin(f"Unauthorised bot kicked chat {chat_id} bot {m['id']} added by {uid}",conn,chat_id,uid,m["id"],"bot-kick")
            continue
        upsert_member(conn, chat_id, m, joined=True, status="member", verified=False)
        level,count=raid_guard.record_join(chat_id)
        if level=="warn":
            log_admin(f"⚠️ Raid warning chat {chat_id}: {count} joins/{RAID_WINDOW}s",conn,chat_id,0,m["id"],"raid-warn")
            if OWNER_ID: send(OWNER_ID,f"⚠️ Ani World raid warning: chat {chat_id}, {count} joins in {RAID_WINDOW}s.")
        if level=="raid":
            log_admin(f"🚨 RAID MODE chat {chat_id}: {count} joins/{RAID_WINDOW}s, {RAID_MODE_SECONDS}s",conn,chat_id,0,m["id"],"raid-mode")
            if OWNER_ID: send(OWNER_ID,f"🚨 RAID MODE ON chat {chat_id} ({count} joins/{RAID_WINDOW}s). Naye member text-only + captcha.")
            send(chat_id,"🚨 Raid protection ON hai. Naye members ko verify karna hoga.")
        if get_setting(conn,chat_id,"captcha")=="on" or raid_guard.in_raid(chat_id):
            a, b, ans = captcha()
            pending_captcha[(chat_id, m["id"])] = (ans, time.time()+CAPTCHA_SECONDS)
            send(chat_id, WELCOME.format(name=m.get("first_name", "shinobi")) +
                 f"\nVerify: {a} + {b} = ? (jawab likho, {CAPTCHA_SECONDS//60} min, warna kick)")
            api("restrictChatMember", chat_id=chat_id, user_id=m["id"], permissions=TEXT_ONLY)
        else:
            upsert_member(conn,chat_id,m,verified=True)
            send(chat_id, WELCOME.format(name=m.get("first_name", "shinobi")))
    if (chat_id, uid) in pending_captcha and text.strip().isdigit():
        ans,expiry=pending_captcha.pop((chat_id, uid))
        if int(text.strip()) == ans and time.time()<=expiry:
            upsert_member(conn,chat_id,user,verified=True)
            api("restrictChatMember",chat_id=chat_id,user_id=uid,permissions=FULL_PERMS)
            send(chat_id, f"✅ Verified, {user.get('first_name','')}! Ani World mein swagat hai.")
            log_admin(f"Verified chat {chat_id} user {uid}",conn,chat_id,uid,uid,"verified")
            return
    if not text:
        return
    cmd = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""
    args = text.split()[1:]
    reply = msg.get("reply_to_message", {})
    target = (reply.get("from") or {}).get("id")

    if cmd == "/start":
        extra = f"\nMain group: {MAIN_GROUP_URL}" if MAIN_GROUP_URL and chat.get("type") == "private" else ""
        send(chat_id, "🛡️ Sentinel — Ani World's guardian.\n" + HELP + extra)
    elif cmd == "/rules":
        send(chat_id, RULES)
    elif cmd == "/help":
        send(chat_id, HELP)
    elif cmd == "/id":
        t = reply.get("from") or user
        send(chat_id, id_text(chat_id, t.get("id"), t.get("username", "")), parse_mode="Markdown")
    elif cmd == "/rank":
        row = conn.execute("SELECT xp FROM xp WHERE user_id=?", (target or uid,)).fetchone()
        xp = row[0] if row else 0
        send(chat_id, f"XP: {xp} · Rank: {rank_for_xp(xp)}")
    elif cmd == "/top":
        rows = conn.execute("SELECT name,xp FROM xp ORDER BY xp DESC LIMIT 10").fetchall()
        send(chat_id, "🏆 Ani World Top\n" + "\n".join(f"{i+1}. {n or 'shinobi'} — {x} XP ({rank_for_xp(x)})" for i, (n, x) in enumerate(rows)) or "Abhi koi XP nahi.")
    elif cmd == "/anime":
        send(chat_id, anime_search(" ".join(args)) if args else "Use: /anime naruto")
    elif cmd == "/report":
        if not target:
            send(chat_id, "Report ke liye us message par reply karke /report likho.")
        else:
            reason = " ".join(args) or "no reason"
            conn.execute("INSERT INTO reports(chat_id,reporter,target,reason,ts) VALUES(?,?,?,?,?)",
                         (chat_id, uid, target, reason, int(time.time()))); conn.commit()
            send(chat_id, "🚨 Report admin ko bhej di.")
            log_admin(f"🚨 Report chat {chat_id}: user {target} by {uid} — {reason}",conn,chat_id,uid,target,"report")
            if OWNER_ID:
                send(OWNER_ID, f"🚨 Ani World report: chat {chat_id}, target {target}, by {uid} — {reason}")
    elif cmd in ("/member","/whois"):
        send(chat_id, member_text(conn,chat_id,target or uid), parse_mode="Markdown")
    elif cmd == "/panel":
        if uid != OWNER_ID:
            send(chat_id, "Owner only.")
        else:
            q=lambda sql: conn.execute(sql).fetchone()[0]
            backups=sorted(glob.glob(os.path.join(BACKUP_DIR,"sentinel-*.sqlite3")))
            send(chat_id, f"🛡️ Sentinel Panel\nMembers recorded: {q('SELECT COUNT(*) FROM members')}"
                 f"\nWith XP: {q('SELECT COUNT(*) FROM xp')} · Reports: {q('SELECT COUNT(*) FROM reports')}"
                 f"\nAudit log entries: {q('SELECT COUNT(*) FROM audit')} · Guard strikes: {q('SELECT COALESCE(SUM(count),0) FROM strikes')}"
                 f"\nRaid mode chats: {sum(1 for c in raid_guard.raid_until if raid_guard.in_raid(c))}"
                 f"\nLast backup: {os.path.basename(backups[-1]) if backups else 'none yet'} ({len(backups)} kept)\n" + HELP)
    elif cmd == "/backup":
        if uid != OWNER_ID:
            send(chat_id,"Owner only.")
        else:
            try:
                path=backup_db(conn)
                log_admin(f"Backup created {os.path.basename(path)}",conn,chat_id,uid,0,"backup")
                send(chat_id,f"💾 Backup ready: {os.path.basename(path)} (integrity ok, {BACKUP_KEEP} kept). Owner DM mein bhej raha hoon.")
                if OWNER_ID: send_document(OWNER_ID,path,"Sentinel backup")
            except Exception as e:
                send(chat_id,f"Backup fail: {e}")
    elif cmd in ("/members","/logs","/raidmode","/settings","/antilink","/captcha"):
        if chat.get("type")=="private" or not is_admin(chat_id,uid):
            send(chat_id,"Admin only (group mein)."); return
        if cmd=="/members":
            rows=conn.execute("SELECT first_name,username,msg_count,status FROM members WHERE chat_id=? ORDER BY last_seen DESC LIMIT 15",(chat_id,)).fetchall()
            total=conn.execute("SELECT COUNT(*) FROM members WHERE chat_id=?",(chat_id,)).fetchone()[0]
            send(chat_id,f"👥 Recorded members: {total}\n" + "\n".join(
                f"• {n or 'shinobi'}{' @'+u if u else ''} — {c} msgs, {st}" for n,u,c,st in rows))
        elif cmd=="/logs":
            rows=conn.execute("SELECT ts,action,actor,target,detail FROM audit WHERE chat_id=? ORDER BY id DESC LIMIT 15",(chat_id,)).fetchall()
            send(chat_id,"📜 Admin log (recent)\n" + ("\n".join(
                f"{time.strftime('%d %b %H:%M',time.gmtime(ts))} {a} actor {ac} target {tg}" for ts,a,ac,tg,d in rows) or "Abhi koi entry nahi."))
        elif cmd=="/raidmode":
            mode=(args[0].lower() if args else "status")
            if mode in ("on","off"):
                raid_guard.set_raid(chat_id,mode=="on")
                log_admin(f"Raid mode {mode} chat {chat_id} by {uid}",conn,chat_id,uid,0,"raidmode")
            send(chat_id,f"🚨 Raid mode: {'ON' if raid_guard.in_raid(chat_id) else 'OFF'}")
        elif cmd=="/settings":
            send(chat_id,"⚙️ Guard settings\n"
                 f"Anti-link: {get_setting(conn,chat_id,'antilink')}\nCaptcha: {get_setting(conn,chat_id,'captcha')}"
                 f"\nRaid mode: {'ON' if raid_guard.in_raid(chat_id) else 'OFF'}"
                 f"\nRaid thresholds: warn {RAID_WARN_JOINS}/{RAID_WINDOW}s, raid {RAID_JOINS}/{RAID_WINDOW}s")
        else:
            key="antilink" if cmd=="/antilink" else "captcha"
            val=(args[0].lower() if args else "")
            if val in ("on","off"):
                set_setting(conn,chat_id,key,val)
                log_admin(f"{key}={val} chat {chat_id} by {uid}",conn,chat_id,uid,0,"setting")
            send(chat_id,f"{key}: {get_setting(conn,chat_id,key)}")
    elif cmd in ("/warn", "/unwarn", "/mute", "/unmute", "/ban", "/kick", "/unban", "/purge"):
        if chat.get("type") == "private" or not is_admin(chat_id, uid):
            send(chat_id, "Admin only (group mein)."); return
        if cmd == "/purge":
            if reply.get("message_id"):
                for mid in range(reply["message_id"], msg["message_id"] + 1):
                    api("deleteMessage", chat_id=chat_id, message_id=mid)
            return
        if not target:
            send(chat_id, "Target ke message par reply karke command do."); return
        if cmd == "/warn":
            c = add_warn(conn, chat_id, target, 1)
            send(chat_id, f"⚠️ Warn {c}/3")
            if c >= 3:
                api("restrictChatMember", chat_id=chat_id, user_id=target,
                    permissions={"can_send_messages": False}, until_date=int(time.time()) + 3600)
                send(chat_id, "3 warn — 1 ghanta mute.")
        elif cmd == "/unwarn":
            send(chat_id, f"Warn ab {add_warn(conn, chat_id, target, -1)}/3")
        elif cmd == "/mute":
            api("restrictChatMember", chat_id=chat_id, user_id=target, permissions={"can_send_messages": False})
            send(chat_id, "🔇 Muted.")
        elif cmd == "/unmute":
            api("restrictChatMember", chat_id=chat_id, user_id=target,
                permissions={"can_send_messages": True, "can_send_photos": True, "can_send_videos": True})
            send(chat_id, "🔊 Unmuted.")
        elif cmd == "/ban":
            api("banChatMember", chat_id=chat_id, user_id=target); send(chat_id, "⛔ Banned.")
        elif cmd == "/kick":
            api("banChatMember", chat_id=chat_id, user_id=target)
            api("unbanChatMember", chat_id=chat_id, user_id=target, only_if_banned=True)
            send(chat_id, "👢 Kicked.")
        elif cmd == "/unban":
            api("unbanChatMember", chat_id=chat_id, user_id=target, only_if_banned=True)
            send(chat_id, "✅ Unbanned.")
        log_admin(f"{cmd} chat {chat_id} target {target} by {uid}",conn,chat_id,uid,target,cmd)
    elif not cmd:
        # automated guard (groups, non-admin): delete + escalating strikes
        if chat.get("type") in ("group", "supergroup") and uid != OWNER_ID and not is_admin(chat_id, uid):
            m=member_row(conn,chat_id,uid)
            is_new=bool(m and m["joined_at"] and time.time()-m["joined_at"] < NEW_MEMBER_LINK_HOURS*3600 and not m["verified"])
            reason=spam_reason(text,is_new_member=is_new,
                               antilink=get_setting(conn,chat_id,"antilink")=="on" or raid_guard.in_raid(chat_id))
            if not reason and dup_guard.check(chat_id,uid,text): reason="duplicate spam"
            if not reason and flood.check(uid): reason="flood"
            if reason:
                api("deleteMessage", chat_id=chat_id, message_id=msg["message_id"])
                strikes=add_strike(conn,chat_id,uid); action,secs=strike_action(strikes)
                if action=="mute":
                    api("restrictChatMember",chat_id=chat_id,user_id=uid,
                        permissions={"can_send_messages":False},until_date=int(time.time())+secs)
                elif action=="ban":
                    api("banChatMember",chat_id=chat_id,user_id=uid)
                    upsert_member(conn,chat_id,user,status="banned-auto")
                log_admin(f"Guard {reason} chat {chat_id} user {uid} strike {strikes} -> {action}",conn,chat_id,0,uid,"guard")
                send(chat_id,f"🛡️ {user.get('first_name','')}, {reason} allowed nahi. Strike {strikes} — {action}."
                     + (f" ({secs//60} min)" if secs else "")+" /rules dekho.")
                return
        gain = xp_for_message(text)
        if gain:
            add_xp(conn, uid, gain, user.get("first_name", ""))

def main():
    if not TOKEN:
        raise SystemExit("BOT_TOKEN env missing")
    conn = db()
    api("deleteWebhook", drop_pending_updates=False)
    print("[Sentinel] polling started", flush=True)
    offset = 0; last_backup = 0
    while True:
        try: sweep_captcha(conn)
        except Exception as e: print(f"[captcha] {e}",flush=True)
        if BACKUP_INTERVAL_HOURS>0 and time.time()-last_backup >= BACKUP_INTERVAL_HOURS*3600:
            try:
                path=backup_db(conn); last_backup=time.time()
                log_admin(f"Auto backup {os.path.basename(path)}",conn,0,0,0,"backup")
            except Exception as e: print(f"[backup] {e}",flush=True); last_backup=time.time()
        r = api("getUpdates", offset=offset, timeout=10,
                allowed_updates=["message","edited_message"])
        if not r or not r.get("ok"):
            time.sleep(5); continue
        for upd in r.get("result", []):
            offset = upd["update_id"] + 1
            try:
                msg=upd.get("message") or upd.get("edited_message")
                if msg: handle(msg, conn)
            except Exception as e:
                print(f"[handle] error: {e}", flush=True)

if __name__ == "__main__":
    main()
