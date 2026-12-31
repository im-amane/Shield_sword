"""Sentinel🛡️剣 - Telegram channel + group security/management bot (stdlib only).

Scope sirf 4 cheezein: (1) channel + group management, (2) copyright-free
protection, (3) security, (4) automation. Iske bahar kuch nahi.
One file, no dependencies: long polling via urllib, SQLite records.

Env: BOT_TOKEN, OWNER_ID required. Optional: DATABASE_PATH,
ADMIN_LOG_CHAT_ID, BAD_WORDS, BOT_USERNAME, CHANNEL_ID, RAID_WARN_JOINS,
RAID_JOINS, RAID_WINDOW_SECONDS, RAID_MODE_SECONDS, CAPTCHA_SECONDS,
NEW_MEMBER_LINK_HOURS, BACKUP_DIR, BACKUP_KEEP, BACKUP_INTERVAL_HOURS,
WELCOME_BANNER, BOT_PROFILE_PHOTO, AI_API_KEY, AI_BASE_URL, AI_MODEL,
AI_ENABLED, AI_REVIEW_THRESHOLD, AI_ACTION_THRESHOLD, AI_TIMEOUT_SECONDS,
AI_RATE_LIMIT_PER_MINUTE, AI_CACHE_TTL_SECONDS, OWNER_USERNAME (optional)
(legacy aliases WELCOME_PHOTO_URL / PROFILE_PHOTO_URL bhi chalte hain).
Secrets live only in host env vars - never in chat or GitHub.
"""
import base64, difflib, glob, hashlib, json, os, random, re, sqlite3, time, urllib.request, urllib.error, uuid
try:
    from assets_data import BANNER_JPG_B64, LOGO_JPG_B64, CATEGORY_BANNERS_B64
except Exception:  # assets optional - text fallback everywhere
    BANNER_JPG_B64 = LOGO_JPG_B64 = ""
    CATEGORY_BANNERS_B64 = {}
from collections import defaultdict, deque
try:
    import ai_security
except Exception:  # AI layer optional - rule guard hamesha chalega
    ai_security = None

TOKEN = os.environ.get("BOT_TOKEN", "")
try:
    OWNER_ID = int(os.environ.get("OWNER_ID", "0") or 0)
except ValueError:
    OWNER_ID = 0  # galat OWNER_ID = owner commands band, bot crash nahi
DB_PATH = os.environ.get("DATABASE_PATH", "").strip() or "aniworld.sqlite3"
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
BACKUP_DIR=os.environ.get("BACKUP_DIR","").strip() or "backups"
BACKUP_KEEP=_env_int("BACKUP_KEEP",7)
BACKUP_INTERVAL_HOURS=_env_int("BACKUP_INTERVAL_HOURS",24)
MEDIA_RETENTION_DAYS=_env_int("MEDIA_RETENTION_DAYS",90)  # 0 = media history hamesha rakho
# Photo overrides: Telegram file_id, https URL, or local path. Empty = embedded Sentinel art.
WELCOME_BANNER=os.environ.get("WELCOME_BANNER","") or os.environ.get("WELCOME_PHOTO_URL","")
BOT_PROFILE_PHOTO=os.environ.get("BOT_PROFILE_PHOTO","") or os.environ.get("PROFILE_PHOTO_URL","")
BOT_USERNAME=os.environ.get("BOT_USERNAME","").lstrip("@")
OWNER_USERNAME=os.environ.get("OWNER_USERNAME","im_amane").strip().lstrip("@") or "im_amane"
OWNER_URL=f"https://t.me/{OWNER_USERNAME}"
CHANNEL_ID=os.environ.get("CHANNEL_ID","").strip()  # default channel (@name ya -100 id), /setchannel se per-group override

# ---------- deployment config validation ----------
# Har env var ka inventory README + .env.example mein hai. Validator kabhi
# secret values print/return nahi karta — sirf variable naam + masla batata hai.
_INT_ENV_RANGES = {
    "RAID_WARN_JOINS": (1, None), "RAID_JOINS": (1, None),
    "RAID_WINDOW_SECONDS": (1, None), "RAID_MODE_SECONDS": (1, None),
    "CAPTCHA_SECONDS": (1, None), "NEW_MEMBER_LINK_HOURS": (0, None),
    "BACKUP_KEEP": (0, None), "BACKUP_INTERVAL_HOURS": (0, None),
    "MEDIA_RETENTION_DAYS": (0, 3650), "AI_PROVIDER_THRESHOLD": (0, 100),
    "AI_REVIEW_THRESHOLD": (0, 100), "AI_ACTION_THRESHOLD": (0, 100),
    "AI_TIMEOUT_SECONDS": (1, 15), "AI_RATE_LIMIT_PER_MINUTE": (1, 600),
    "AI_CACHE_TTL_SECONDS": (0, 86400),
}

def validate_config(env=None):
    """Startup config check. Returns {"errors": [...], "warnings": [...]}.

    Errors = required cheez missing/galat (bot sahi nahi chalega).
    Warnings = optional cheez galat/conflicting hai; default/fallback chalega,
    bot crash nahi hoga. Optional integration configured hi nahi hai to
    wo error nahi hai. Secret values kabhi shamil nahi hoti.
    """
    env = os.environ if env is None else env
    get = lambda name: str(env.get(name, "") or "").strip()
    errors, warnings = [], []
    token = get("BOT_TOKEN")
    if not token:
        errors.append("BOT_TOKEN missing hai (Railway Variables mein BotFather token do)")
    elif not re.fullmatch(r"\d+:[A-Za-z0-9_-]{20,}", token):
        warnings.append("BOT_TOKEN ka format aam Telegram token jaisa nahi lagta; BotFather se dobara check karo")
    owner = get("OWNER_ID")
    if not owner:
        errors.append("OWNER_ID missing hai (apna numeric Telegram user ID do)")
    elif not owner.isdigit() or int(owner) <= 0:
        errors.append("OWNER_ID positive numeric Telegram user ID hona chahiye (@username nahi)")
    for name in ("BOT_USERNAME", "OWNER_USERNAME"):
        value = get(name).lstrip("@")
        if value and not re.fullmatch(r"[A-Za-z0-9_]{5,32}", value):
            warnings.append(f"{name} valid Telegram username format mein nahi hai")
    log_chat = get("ADMIN_LOG_CHAT_ID")
    if log_chat and not re.fullmatch(r"-?\d+", log_chat):
        warnings.append("ADMIN_LOG_CHAT_ID numeric chat ID hona chahiye; admin log nahi jayega")
    channel = get("CHANNEL_ID")
    if channel and not (re.fullmatch(r"@[A-Za-z0-9_]{5,32}", channel)
                         or re.fullmatch(r"-100\d+", channel)):
        warnings.append("CHANNEL_ID @channelname ya -100... numeric ID hona chahiye")
    ints = {}
    for name, (low, high) in _INT_ENV_RANGES.items():
        raw = get(name)
        if not raw:
            continue
        try:
            value = int(raw)
        except ValueError:
            warnings.append(f"{name} integer nahi hai; default use hoga")
            continue
        ints[name] = value
        if value < low or (high is not None and value > high):
            warnings.append(f"{name} supported range se bahar hai; value clamp/default hogi")
    if ints.get("RAID_WARN_JOINS", 20) > ints.get("RAID_JOINS", 50):
        warnings.append("RAID_WARN_JOINS, RAID_JOINS se zyada hai; warn alert raid mode ke baad ayega")
    if ints.get("AI_REVIEW_THRESHOLD", 45) > ints.get("AI_ACTION_THRESHOLD", 75):
        warnings.append("AI_REVIEW_THRESHOLD, AI_ACTION_THRESHOLD se zyada hai; review threshold clamp hoga")
    if ints.get("BACKUP_INTERVAL_HOURS", 24) == 0:
        warnings.append("BACKUP_INTERVAL_HOURS=0 hai; auto backup band rahega (manual /backup chalega)")
    db_path = get("DATABASE_PATH")
    if db_path and db_path != ":memory:":
        parent = os.path.dirname(os.path.abspath(db_path))
        if not os.path.isdir(parent):
            warnings.append("DATABASE_PATH ka folder abhi exist nahi karta; Railway volume mount/path check karo")
    for primary, alias in (("WELCOME_BANNER", "WELCOME_PHOTO_URL"),
                           ("BOT_PROFILE_PHOTO", "PROFILE_PHOTO_URL")):
        if get(primary) and get(alias):
            warnings.append(f"{primary} aur legacy {alias} dono set hain; {primary} use hoga")
    ai_enabled_raw = get("AI_ENABLED").lower()
    ai_key = get("AI_API_KEY")
    if ai_enabled_raw and ai_enabled_raw not in ("1", "true", "yes", "on", "0", "false", "no", "off"):
        warnings.append("AI_ENABLED boolean nahi hai (true/false do); key ke hisab se auto hoga")
    elif ai_enabled_raw in ("1", "true", "yes", "on") and not ai_key:
        warnings.append("AI_ENABLED=true hai lekin AI_API_KEY nahi hai; sirf local heuristic chalega")
    elif ai_enabled_raw in ("0", "false", "no", "off") and ai_key:
        warnings.append("AI_API_KEY set hai lekin AI_ENABLED=false hai; provider call nahi hoga")
    base_url = get("AI_BASE_URL")
    if base_url and ai_security is not None and not ai_security._safe_base_url(base_url):
        warnings.append("AI_BASE_URL valid HTTPS URL nahi hai; AI provider band rahega, heuristic chalega")
    if get("AI_MODEL") and not ai_key:
        warnings.append("AI_MODEL set hai lekin AI_API_KEY nahi hai; model abhi use nahi hoga")
    return {"errors": errors, "warnings": warnings}

LINK_RE = re.compile(r"(https?://|t\.me/|www\.)", re.I)

RULES = ("🛡️ Group Rules\n"
         "1. Respect everyone - no abuse, hate or harassment.\n"
         "2. No spam, flood or unsolicited promotion links.\n"
         "3. No spoilers without a spoiler tag.\n"
         "4. Use official/legal sources for copyrighted content.\n"
         "5. Admins' word is final - appeal politely in DM.\n"
         "Break rules = warn → mute → ban.")
WELCOME = ("Welcome to {chat}, {name}! 🛡️\n"
           "Read /rules, say hi, and keep it copyright-free — "
           "sirf official/legal sources share karo.")

# ---------- pure helpers (tested) ----------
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
    def count(self, chat_id, user_id, text, now=None):
        """Window mein yehi text kitni baar aaya (is message samet)."""
        now=now or time.time()
        key=(chat_id,user_id,hashlib.sha1(normalize_text(text).encode()).hexdigest())
        q=self.seen[key]
        while q and q[0] < now-self.window: q.popleft()
        q.append(now); return len(q)
    def check(self, chat_id, user_id, text, now=None):
        return self.count(chat_id, user_id, text, now=now) >= self.limit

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
    parent = os.path.dirname(os.path.abspath(DB_PATH)) if DB_PATH != ":memory:" else ""
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("CREATE TABLE IF NOT EXISTS warns(chat_id INTEGER, user_id INTEGER, count INTEGER DEFAULT 0, PRIMARY KEY(chat_id,user_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER, reporter INTEGER, target INTEGER, reason TEXT, ts INTEGER)")
    conn.execute("""CREATE TABLE IF NOT EXISTS members(chat_id INTEGER,user_id INTEGER,username TEXT,first_name TEXT,last_name TEXT,
      joined_at INTEGER,last_seen INTEGER,msg_count INTEGER DEFAULT 0,status TEXT DEFAULT 'member',verified INTEGER DEFAULT 0,
      PRIMARY KEY(chat_id,user_id))""")
    conn.execute("CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,ts INTEGER,chat_id INTEGER,actor INTEGER,target INTEGER,action TEXT,detail TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS strikes(chat_id INTEGER,user_id INTEGER,count INTEGER DEFAULT 0,last_ts INTEGER,PRIMARY KEY(chat_id,user_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS chat_settings(chat_id INTEGER,key TEXT,value TEXT,PRIMARY KEY(chat_id,key))")
    conn.execute("CREATE TABLE IF NOT EXISTS notes(chat_id INTEGER,name TEXT,text TEXT,PRIMARY KEY(chat_id,name))")
    conn.execute("CREATE TABLE IF NOT EXISTS filters(chat_id INTEGER,keyword TEXT,reply TEXT,PRIMARY KEY(chat_id,keyword))")
    conn.execute("CREATE TABLE IF NOT EXISTS gbans(user_id INTEGER PRIMARY KEY,reason TEXT,ts INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS allowlist(chat_id INTEGER,domain TEXT,PRIMARY KEY(chat_id,domain))")
    conn.execute("CREATE TABLE IF NOT EXISTS approvals(chat_id INTEGER,user_id INTEGER,approved_by INTEGER,ts INTEGER,PRIMARY KEY(chat_id,user_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS federations(fed_id TEXT PRIMARY KEY,name TEXT,owner_id INTEGER,created INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS fed_chats(fed_id TEXT,chat_id INTEGER PRIMARY KEY)")
    conn.execute("CREATE TABLE IF NOT EXISTS fed_bans(fed_id TEXT,user_id INTEGER,reason TEXT,banned_by INTEGER,ts INTEGER,PRIMARY KEY(fed_id,user_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS blocklist(chat_id INTEGER,word TEXT,PRIMARY KEY(chat_id,word))")
    conn.execute("CREATE TABLE IF NOT EXISTS connections(user_id INTEGER PRIMARY KEY,chat_id INTEGER,ts INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS scheduled_posts(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id INTEGER,channel TEXT,text TEXT,due INTEGER,created_by INTEGER,done INTEGER DEFAULT 0)")
    conn.execute("CREATE TABLE IF NOT EXISTS media_seen(chat_id INTEGER,file_unique_id TEXT,user_id INTEGER,message_id INTEGER,ts INTEGER,PRIMARY KEY(chat_id,file_unique_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS copyright_reports(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id INTEGER,reporter INTEGER,target INTEGER,message_id INTEGER,reason TEXT,ts INTEGER,status TEXT DEFAULT 'pending')")
    conn.execute("""CREATE TABLE IF NOT EXISTS chats(chat_id INTEGER PRIMARY KEY,title TEXT,
      type TEXT,username TEXT,bot_status TEXT,first_seen INTEGER,last_seen INTEGER)""")
    conn.execute("CREATE TABLE IF NOT EXISTS appeals(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id INTEGER,user_id INTEGER,reason TEXT,ts INTEGER,status TEXT DEFAULT 'pending')")
    # AI upgrade (safe, additive): captcha/raid persistence + scheduled retry
    conn.execute("CREATE TABLE IF NOT EXISTS pending_captcha(chat_id INTEGER,user_id INTEGER,answer INTEGER,expiry INTEGER,PRIMARY KEY(chat_id,user_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS raid_state(chat_id INTEGER PRIMARY KEY,until_ts INTEGER)")
    cols={r[1] for r in conn.execute("PRAGMA table_info(scheduled_posts)")}
    if "attempts" not in cols:
        conn.execute("ALTER TABLE scheduled_posts ADD COLUMN attempts INTEGER DEFAULT 0")
    if "last_error" not in cols:
        conn.execute("ALTER TABLE scheduled_posts ADD COLUMN last_error TEXT DEFAULT ''")
    # Second-stage AI review: additive only; old posts default to no review state.
    for col, ddl in (("failure_notified", "INTEGER DEFAULT 0"),
                     ("failed_at", "INTEGER DEFAULT 0"),
                     ("review_status", "TEXT DEFAULT ''"),
                     ("ai_risk", "INTEGER DEFAULT 0"),
                     ("ai_reason", "TEXT DEFAULT ''"),
                     ("reviewed_by", "INTEGER DEFAULT 0"),
                     ("reviewed_at", "INTEGER DEFAULT 0")):
        if col not in cols:
            conn.execute(f"ALTER TABLE scheduled_posts ADD COLUMN {col} {ddl}")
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

def record_chat(conn, chat, bot_status=None, now=None):
    """Bot wale group/channel ki sirf metadata (title/type/id) — chat content nahi."""
    chat=chat or {}; chat_id=chat.get("id")
    if not chat_id or chat.get("type") not in ("group","supergroup","channel"):
        return None
    now=int(now or time.time())
    conn.execute("""INSERT INTO chats(chat_id,title,type,username,bot_status,first_seen,last_seen)
      VALUES(?,?,?,?,?,?,?) ON CONFLICT(chat_id) DO UPDATE SET
      title=COALESCE(NULLIF(excluded.title,''),title), type=excluded.type,
      username=COALESCE(NULLIF(excluded.username,''),username),
      bot_status=COALESCE(excluded.bot_status,bot_status), last_seen=excluded.last_seen""",
      (chat_id,chat.get("title",""),chat.get("type",""),chat.get("username",""),
       bot_status,now,now))
    conn.commit()
    return chat_id
def known_chats(conn, limit=30):
    rows=conn.execute("""SELECT chat_id,title,type,username,bot_status,last_seen FROM chats
      ORDER BY last_seen DESC LIMIT ?""",(limit,)).fetchall()
    return [dict(zip(("chat_id","title","type","username","bot_status","last_seen"),r))
            for r in rows]
def chat_title(conn, chat_id):
    r=conn.execute("SELECT title FROM chats WHERE chat_id=?",(chat_id,)).fetchone()
    return (r[0] if r and r[0] else str(chat_id))
SECURITY_ACTIONS=("guard","raid-warn","raid-mode","raidmode","gban","fban","dmca",
  "dmca-delete","report","captcha-kick","blocklist","lock","fsub","mediaguard",
  "bot-kick","owner-remote-setting")
def audit_lines(conn, actions=None, limit=12):
    """Moderation/audit log lines: time, action, chat, actor, target.
    Chat ka content/detail yahan kabhi nahi dikhta (privacy)."""
    if actions:
        marks=",".join("?"*len(actions))
        rows=conn.execute(f"""SELECT ts,chat_id,actor,target,action FROM audit
          WHERE action IN ({marks}) ORDER BY id DESC LIMIT ?""",
          (*actions,limit)).fetchall()
    else:
        rows=conn.execute("""SELECT ts,chat_id,actor,target,action FROM audit
          ORDER BY id DESC LIMIT ?""",(limit,)).fetchall()
    return [f"{time.strftime('%d %b %H:%M',time.gmtime(ts))} · {a} · "
            f"{chat_title(conn,cid)[:28]} · actor {ac} → target {tg}"
            for ts,cid,ac,tg,a in rows]
def owner_stats_lines(conn):
    # SQL strings f-string ke bahar: Python 3.10+ par bhi chalega
    # (3.12 se pehle f-string expression mein backslash/escaped quote nahi chalta).
    q = lambda sql, *a: conn.execute(sql, a).fetchone()[0]
    day = int(time.time()) - 86400
    groups = q("SELECT COUNT(*) FROM chats WHERE type IN ('group','supergroup')")
    channels = q("SELECT COUNT(*) FROM chats WHERE type='channel'")
    members = q("SELECT COUNT(*) FROM members")
    unique_users = q("SELECT COUNT(DISTINCT user_id) FROM members")
    strikes = q("SELECT COALESCE(SUM(count),0) FROM strikes")
    audit_24h = q("SELECT COUNT(*) FROM audit WHERE ts>?", day)
    reports = q("SELECT COUNT(*) FROM reports")
    copyright_reports = q("SELECT COUNT(*) FROM copyright_reports")
    appeals = q("SELECT COUNT(*) FROM appeals WHERE status='pending'")
    gbans = q("SELECT COUNT(*) FROM gbans")
    scheduled = q("SELECT COUNT(*) FROM scheduled_posts WHERE done=0")
    failed = q("SELECT COUNT(*) FROM scheduled_posts WHERE failed_at>0")
    raid_chats = sum(1 for c in raid_guard.raid_until if raid_guard.in_raid(c))
    return [
      f"👥 Groups: {groups} · 📢 Channels: {channels}",
      f"👤 Members recorded: {members} · Unique users: {unique_users}",
      f"🛡️ Guard strikes: {strikes} · Audit 24h: {audit_24h}",
      f"🚨 Reports: {reports} · © Reports: {copyright_reports}"
      f" · Appeals pending: {appeals}",
      f"⛔ Global bans: {gbans} · ⏰ Scheduled pending: {scheduled}"
      f" · ❌ Scheduled failed: {failed}",
      f"🚨 Raid mode chats: {raid_chats}"]
def member_row(conn, chat_id, user_id):
    cur=conn.execute("SELECT chat_id,user_id,username,first_name,last_name,joined_at,last_seen,msg_count,status,verified FROM members WHERE chat_id=? AND user_id=?",(chat_id,user_id))
    r=cur.fetchone()
    if not r: return None
    keys=["chat_id","user_id","username","first_name","last_name","joined_at","last_seen","msg_count","status","verified"]
    return dict(zip(keys,r))

def member_text(conn, chat_id, user_id):
    m=member_row(conn,chat_id,user_id)
    if not m: return f"👤 Member\nUser ID: `{user_id}`\nRecord nahi hai (bot ke saamne kabhi active nahi hua)."
    w_row=conn.execute("SELECT count FROM warns WHERE chat_id=? AND user_id=?",(chat_id,user_id)).fetchone()
    s_row=conn.execute("SELECT count FROM strikes WHERE chat_id=? AND user_id=?",(chat_id,user_id)).fetchone()
    fmt=lambda ts: time.strftime("%Y-%m-%d %H:%M UTC",time.gmtime(ts)) if ts else "-"
    name=" ".join(x for x in [m["first_name"],m["last_name"]] if x) or "shinobi"
    return (f"👤 {name}"+(f" (@{m['username']})" if m["username"] else "")+
      f"\nUser ID: `{user_id}` · Status: {m['status']} · Verified: {'yes' if m['verified'] else 'no'}"
      f"\nJoined/recorded: {fmt(m['joined_at'])} · Last seen: {fmt(m['last_seen'])}"
      f"\nMessages: {m['msg_count']} · Warns: {w_row[0] if w_row else 0}/3 · Guard strikes: {s_row[0] if s_row else 0}")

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

# ---------- management helpers (notes/filters/locks) ----------
# Inspired by classic group-manager feature sets (e.g. Rose); original implementation.
LOCK_TYPES = {"url":"links","link":"links","sticker":"stickers","gif":"GIFs","animation":"GIFs",
  "photo":"photos","video":"videos","voice":"voice notes","audio":"audio","document":"documents",
  "file":"documents","forward":"forwards","mention":"@mentions","poll":"polls","contact":"contacts",
  "location":"locations","inline":"inline-bot results"}
def parse_duration(text):
    """'10m' '2h' '3d' '1w' or plain minutes -> seconds, else 0."""
    m=re.fullmatch(r"(\d+)\s*([mhdw])?", (text or "").strip().lower())
    if not m: return 0
    return int(m.group(1)) * {"m":60,"h":3600,"d":86400,"w":604800,None:60}[m.group(2)]
def format_duration(secs):
    for unit,size in (("week",604800),("day",86400),("hour",3600),("minute",60)):
        if secs>=size and secs%size==0:
            n=secs//size; return f"{n} {unit}"+("s" if n>1 else "")
    return f"{secs} seconds"
def fill_placeholders(template, user, chat):
    name=(user or {}).get("first_name","shinobi")
    return (template.replace("{name}",name)
      .replace("{username}","@"+user["username"] if (user or {}).get("username") else name)
      .replace("{id}",str((user or {}).get("id","")))
      .replace("{chat}",(chat or {}).get("title","this group")))
def card(title, lines):
    """Neat clean look: one consistent card style for every reply."""
    return title + "\n" + "─"*18 + ("\n" + "\n".join(lines) if lines else "")
def save_note(conn, chat_id, name, text):
    conn.execute("INSERT INTO notes(chat_id,name,text) VALUES(?,?,?) ON CONFLICT(chat_id,name) DO UPDATE SET text=excluded.text",
                 (chat_id,name.lower(),text)); conn.commit()
def get_note(conn, chat_id, name):
    r=conn.execute("SELECT text FROM notes WHERE chat_id=? AND name=?",(chat_id,name.lower())).fetchone()
    return r[0] if r else None
def save_filter(conn, chat_id, keyword, reply):
    conn.execute("INSERT INTO filters(chat_id,keyword,reply) VALUES(?,?,?) ON CONFLICT(chat_id,keyword) DO UPDATE SET reply=excluded.reply",
                 (chat_id,keyword.lower(),reply)); conn.commit()
def match_filter(conn, chat_id, text):
    low=(text or "").lower()
    for kw,reply in conn.execute("SELECT keyword,reply FROM filters WHERE chat_id=?",(chat_id,)):
        if re.search(r"\b"+re.escape(kw)+r"\b", low): return reply
    return None
def locked_types(conn, chat_id):
    raw=get_setting(conn,chat_id,"locks","")
    return [x for x in raw.split(",") if x]
def set_lock(conn, chat_id, kind, on):
    cur=set(locked_types(conn,chat_id))
    (cur.add if on else cur.discard)(kind)
    set_setting(conn,chat_id,"locks",",".join(sorted(cur)))
    return sorted(cur)
# ---------- one-tap Secure All preset (automated, manual override hamesha) ----------
SECURE_PRESET={"antilink":"on","captcha":"on","welcome":"on","clean":"on",
  "night":"on","night_hours":"23-7","slow":"5","copyright":"on",
  "mediaguard":"on","fsub":"off","protect":"on","block_action":"delete"}
SECURE_LOCKS=["url","forward","inline","contact","poll","location"]
def apply_secure_preset(conn, chat_id, actor=0):
    """Ek tap: saari automation ON. Baad mein har toggle button/command se badal sakte ho."""
    for k,v in SECURE_PRESET.items(): set_setting(conn,chat_id,k,v)
    for kind in SECURE_LOCKS: set_lock(conn,chat_id,kind,True)
    if CHANNEL_ID and not get_setting(conn,chat_id,"channel",""):
        set_setting(conn,chat_id,"channel",str(CHANNEL_ID))
    record_audit(conn,chat_id,actor,0,"secure-preset","Secure All preset applied")
    return ["✅ Anti-link · Captcha · Welcome · Clean join/leave",
      "✅ Flood/duplicate/raid guard (hamesha auto) · 🌙 Night 23-7 IST · 🐌 Slow 5s",
      "✅ © Copyright/piracy guard · Media guard · AI security guard",
      "ℹ️ Force-subscribe default OFF hai — owner chahe to /fsub on kare.",
      "✅ Channel post protection (forward/save band, jahan Telegram allow kare)",
      "🔒 Locks: links, forwards, inline, contacts, polls, location",
      "Manual override: Settings/Security buttons ya commands se kabhi bhi badlo."]
def message_lock_kind(msg):
    """Which lock type this message matches, or ''."""
    text=msg.get("text","") or msg.get("caption","") or ""
    if msg.get("sticker"): return "sticker"
    if msg.get("animation"): return "gif"
    if msg.get("photo"): return "photo"
    if msg.get("video") or msg.get("video_note"): return "video"
    if msg.get("voice"): return "voice"
    if msg.get("audio"): return "audio"
    if msg.get("document"): return "document"
    if msg.get("poll"): return "poll"
    if msg.get("contact"): return "contact"
    if msg.get("location") or msg.get("venue"): return "location"
    if msg.get("forward_origin") or msg.get("forward_from") or msg.get("forward_from_chat"): return "forward"
    if msg.get("via_bot"): return "inline"
    if contains_link(text): return "url"
    if mention_count(text)>=1 and "@" in text: return "mention"
    return ""
def rules_text(conn, chat_id):
    return get_setting(conn,chat_id,"rules","") or RULES
def welcome_text(conn, chat_id, user, chat):
    return fill_placeholders(get_setting(conn,chat_id,"welcome_text","") or WELCOME, user, chat)
def goodbye_text(conn, chat_id, user, chat):
    return fill_placeholders(get_setting(conn,chat_id,"goodbye_text","") or
        "👋 {name} left {chat}. Goodbye!", user, chat)
# protection extras (research: Rose/Shieldy/Combot-style, original code)
def add_gban(conn, user_id, reason=""):
    conn.execute("INSERT INTO gbans(user_id,reason,ts) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET reason=excluded.reason",
                 (user_id, reason, int(time.time()))); conn.commit()
def remove_gban(conn, user_id):
    conn.execute("DELETE FROM gbans WHERE user_id=?", (user_id,)); conn.commit()
def is_gbanned(conn, user_id):
    return conn.execute("SELECT 1 FROM gbans WHERE user_id=?", (user_id,)).fetchone() is not None
def allow_domain(conn, chat_id, domain, on=True):
    d = re.sub(r"^(https?://)?(www\.)?", "", (domain or "").strip().lower()).split("/")[0]
    if not d: return ""
    if on:
        conn.execute("INSERT OR IGNORE INTO allowlist(chat_id,domain) VALUES(?,?)", (chat_id, d))
    else:
        conn.execute("DELETE FROM allowlist WHERE chat_id=? AND domain=?", (chat_id, d))
    conn.commit(); return d
def allowed_domains(conn, chat_id):
    return [r[0] for r in conn.execute("SELECT domain FROM allowlist WHERE chat_id=? ORDER BY domain", (chat_id,))]
def links_all_allowed(text, domains):
    """Har link allowed domain par hai to True (anti-link se chhoot)."""
    urls = re.findall(r"(?:https?://|www\.)([A-Za-z0-9.-]+)", text or "", re.I)
    urls += re.findall(r"\bt\.me/", text or "", re.I) and ["t.me"] or []
    if not urls: return False
    return all(any(u.lower() == d or u.lower().endswith("." + d) for d in domains) for u in urls)
# approvals / federation / blocklist / disable / connect / appeal (original)
def approve_user(conn, chat_id, user_id, by=0):
    conn.execute("INSERT INTO approvals(chat_id,user_id,approved_by,ts) VALUES(?,?,?,?) "
                 "ON CONFLICT(chat_id,user_id) DO UPDATE SET approved_by=excluded.approved_by",
                 (chat_id,user_id,by,int(time.time()))); conn.commit()
def unapprove_user(conn, chat_id, user_id):
    conn.execute("DELETE FROM approvals WHERE chat_id=? AND user_id=?",(chat_id,user_id)); conn.commit()
def is_approved(conn, chat_id, user_id):
    return conn.execute("SELECT 1 FROM approvals WHERE chat_id=? AND user_id=?",
                        (chat_id,user_id)).fetchone() is not None
def approved_users(conn, chat_id):
    return [r[0] for r in conn.execute(
        "SELECT user_id FROM approvals WHERE chat_id=? ORDER BY ts",(chat_id,))]
def create_federation(conn, name, owner_id):
    fed_id=uuid.uuid4().hex[:8]
    conn.execute("INSERT INTO federations(fed_id,name,owner_id,created) VALUES(?,?,?,?)",
                 (fed_id,name or "Sentinel Federation",owner_id,int(time.time()))); conn.commit()
    return fed_id
def federation(conn, fed_id):
    r=conn.execute("SELECT fed_id,name,owner_id FROM federations WHERE fed_id=?",
                   ((fed_id or "").lower(),)).fetchone()
    return dict(zip(("fed_id","name","owner_id"),r)) if r else None
def join_federation(conn, fed_id, chat_id):
    if not federation(conn,fed_id): return False
    conn.execute("INSERT INTO fed_chats(fed_id,chat_id) VALUES(?,?) "
                 "ON CONFLICT(chat_id) DO UPDATE SET fed_id=excluded.fed_id",
                 (fed_id.lower(),chat_id)); conn.commit(); return True
def leave_federation(conn, chat_id):
    cur=conn.execute("DELETE FROM fed_chats WHERE chat_id=?",(chat_id,)); conn.commit()
    return cur.rowcount>0
def chat_federation(conn, chat_id):
    r=conn.execute("SELECT fed_id FROM fed_chats WHERE chat_id=?",(chat_id,)).fetchone()
    return federation(conn,r[0]) if r else None
def fed_chats(conn, fed_id):
    return [r[0] for r in conn.execute("SELECT chat_id FROM fed_chats WHERE fed_id=?",(fed_id,))]
def fed_ban(conn, fed_id, user_id, reason="", by=0):
    conn.execute("INSERT INTO fed_bans(fed_id,user_id,reason,banned_by,ts) VALUES(?,?,?,?,?) "
                 "ON CONFLICT(fed_id,user_id) DO UPDATE SET reason=excluded.reason",
                 (fed_id,user_id,reason,by,int(time.time()))); conn.commit()
def fed_unban(conn, fed_id, user_id):
    conn.execute("DELETE FROM fed_bans WHERE fed_id=? AND user_id=?",(fed_id,user_id)); conn.commit()
def is_fed_banned(conn, chat_id, user_id):
    fed=chat_federation(conn,chat_id)
    return bool(fed and conn.execute("SELECT 1 FROM fed_bans WHERE fed_id=? AND user_id=?",
                                     (fed["fed_id"],user_id)).fetchone())
def fed_bans(conn, fed_id):
    return conn.execute("SELECT user_id,reason FROM fed_bans WHERE fed_id=? ORDER BY ts DESC LIMIT 15",
                        (fed_id,)).fetchall()
def add_blockword(conn, chat_id, word, on=True):
    w=(word or "").strip().lower()
    if not w: return ""
    if on:
        conn.execute("INSERT OR IGNORE INTO blocklist(chat_id,word) VALUES(?,?)",(chat_id,w))
    else:
        conn.execute("DELETE FROM blocklist WHERE chat_id=? AND word=?",(chat_id,w))
    conn.commit(); return w
def blockwords(conn, chat_id):
    return [r[0] for r in conn.execute("SELECT word FROM blocklist WHERE chat_id=? ORDER BY word",(chat_id,))]
def match_blockword(conn, chat_id, text):
    words=blockwords(conn,chat_id)
    low=(text or "").lower()
    for w in words:
        if re.search(r"\b"+re.escape(w)+r"\b",low): return w
    return ""
CORE_CMDS={"start","help","commands","disable","enable","disabled","connect","disconnect"}
def disabled_cmds(conn, chat_id):
    return [x for x in get_setting(conn,chat_id,"disabled_cmds","").split(",") if x]
def set_disabled(conn, chat_id, cmd, on):
    cur=set(disabled_cmds(conn,chat_id))
    (cur.add if on else cur.discard)(cmd)
    set_setting(conn,chat_id,"disabled_cmds",",".join(sorted(cur)))
    return sorted(cur)
def set_connection(conn, user_id, chat_id):
    conn.execute("INSERT INTO connections(user_id,chat_id,ts) VALUES(?,?,?) "
                 "ON CONFLICT(user_id) DO UPDATE SET chat_id=excluded.chat_id,ts=excluded.ts",
                 (user_id,chat_id,int(time.time()))); conn.commit()
def get_connection(conn, user_id):
    r=conn.execute("SELECT chat_id FROM connections WHERE user_id=?",(user_id,)).fetchone()
    return r[0] if r else None
def clear_connection(conn, user_id):
    conn.execute("DELETE FROM connections WHERE user_id=?",(user_id,)); conn.commit()
def add_appeal(conn, chat_id, user_id, reason):
    cur=conn.execute("INSERT INTO appeals(chat_id,user_id,reason,ts) VALUES(?,?,?,?)",
                     (chat_id,user_id,reason,int(time.time()))); conn.commit(); return cur.lastrowid
def pending_appeals(conn):
    return conn.execute("SELECT id,chat_id,user_id,reason FROM appeals WHERE status='pending' "
                        "ORDER BY id DESC LIMIT 15").fetchall()
def zombie_reason(member, api_result):
    """Recorded member ab zombie hai? Bot API poori member list nahi deta,
    isliye sirf recorded members check hote hain."""
    result=(api_result or {}).get("result") or {}
    status=result.get("status","")
    user=result.get("user") or {}
    if status in ("left","kicked"): return status
    if status in ("member","restricted") and not (user.get("first_name") or "").strip():
        return "deleted account"
    return ""
def stats_text(conn, chat_id, user_id=None, is_group=True):
    q=lambda sql,p=(): conn.execute(sql,p).fetchone()[0]
    if not is_group:
        conn_chat=get_connection(conn,user_id)
        return card("📊 Tumhari Stats",[
            f"Connected group: {conn_chat or 'koi nahi (/connect chat_id)'}",
            f"Pending appeals: {q('SELECT COUNT(*) FROM appeals WHERE user_id=? AND status=?',(user_id,'pending'))}",
            f"Copyright reports bheje: {q('SELECT COUNT(*) FROM copyright_reports WHERE reporter=?',(user_id,))}"])
    fed=chat_federation(conn,chat_id)
    top=conn.execute("SELECT first_name,msg_count FROM members WHERE chat_id=? "
                     "ORDER BY msg_count DESC LIMIT 1",(chat_id,)).fetchone()
    return card("📊 Group Stats",[
        f"Recorded members: {q('SELECT COUNT(*) FROM members WHERE chat_id=?',(chat_id,))}"
        f" · Messages: {q('SELECT COALESCE(SUM(msg_count),0) FROM members WHERE chat_id=?',(chat_id,))}",
        f"Top chatter: {top[0] or 'shinobi'} ({top[1]} msgs)" if top else "Top chatter: —",
        f"Warns: {q('SELECT COALESCE(SUM(count),0) FROM warns WHERE chat_id=?',(chat_id,))}"
        f" · Guard strikes: {q('SELECT COALESCE(SUM(count),0) FROM strikes WHERE chat_id=?',(chat_id,))}",
        f"Notes: {q('SELECT COUNT(*) FROM notes WHERE chat_id=?',(chat_id,))}"
        f" · Filters: {q('SELECT COUNT(*) FROM filters WHERE chat_id=?',(chat_id,))}"
        f" · Blockwords: {len(blockwords(conn,chat_id))}",
        f"Channel: {channel_ref(conn,chat_id) or 'set nahi (/setchannel)'}"
        f" · Scheduled posts: {q('SELECT COUNT(*) FROM scheduled_posts WHERE chat_id=? AND done=0',(chat_id,))}",
        f"Copyright guard: {get_setting(conn,chat_id,'copyright','on')}"
        f" · Force-subscribe: {get_setting(conn,chat_id,'fsub','off')}",
        f"Approved: {len(approved_users(conn,chat_id))}"
        f" · Disabled commands: {', '.join(disabled_cmds(conn,chat_id)) or 'none'}",
        f"Federation: {fed['name']+' ('+fed['fed_id']+')' if fed else 'koi nahi'}"
        f" · Raid mode: {'ON' if raid_guard.in_raid(chat_id) else 'OFF'}"])
PROMOTE_PERMS={"can_manage_chat":True,"can_delete_messages":True,"can_manage_video_chats":True,
  "can_restrict_members":True,"can_promote_members":False,"can_change_info":True,
  "can_invite_users":True,"can_pin_messages":True}
DEMOTE_PERMS={k:False for k in PROMOTE_PERMS}
def night_active(hours, now=None):
    """hours='23-7' IST mein abhi night hai?"""
    m = re.fullmatch(r"(\d{1,2})-(\d{1,2})", (hours or "").strip())
    if not m: return False
    start, end = int(m.group(1)) % 24, int(m.group(2)) % 24
    hour = time.gmtime((now or time.time()) + 5.5 * 3600).tm_hour  # IST
    return start <= hour < end if start < end else (hour >= start or hour < end)
class SlowGuard:
    def __init__(self): self.last = {}
    def check(self, chat_id, user_id, seconds, now=None):
        now = now or time.time(); key = (chat_id, user_id)
        if seconds > 0 and now - self.last.get(key, 0) < seconds: return True
        self.last[key] = now; return False
slow_guard = SlowGuard()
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

def add_warn(conn, chat_id, user_id, delta=1):
    conn.execute("INSERT INTO warns(chat_id,user_id,count) VALUES(?,?,?) ON CONFLICT(chat_id,user_id) DO UPDATE SET count=MAX(0,count+excluded.count)",
                 (chat_id, user_id, delta)); conn.commit()
    return conn.execute("SELECT count FROM warns WHERE chat_id=? AND user_id=?", (chat_id, user_id)).fetchone()[0]


# ---------- channel management + copyright-free protection (original) ----------
# Chhoti original piracy-pattern list: torrent/magnet + jaane-maane piracy domains.
COPYRIGHT_DOMAINS = ("thepiratebay","piratebay","1337x","rarbg","torrentgalaxy",
  "yts.mx","yts.lt","nyaa.si","fmovies","123movies","soap2day","putlocker",
  "gomovies","yesmovies","kissasian","gogoanime","9anime","aniwatch","zoro.to",
  "animepahe","hianime","aniwave","kickassanime","animekai","animesuge",
  "wcostream","kimcartoon","sflix","hdtoday","cineb","lookmovie",
  "flixtor","eztv","limetorrents","torlock","zooqle","btdig",
  "solidtorrents","anidex","tokyotosho","subsplease","erai-raws","horriblesubs")
# File-host sirf episode/download context ke saath block (legit drive link safe)
FILE_HOSTS = ("drive.google","mega.nz","mediafire","terabox","pixeldrain","gofile.io","filemoon","streamtape","doodstream","vidcloud","upcloud","mixdrop","voe.sx","filelions","anonfiles","bayfiles")
def _squash(text):
    """Obfuscated link pakdo: spaced/dot/hxxp/zero-width form saaf karo."""
    t=(text or "").lower().replace("hxxp","http")
    t=re.sub(r"[\u200b-\u200d\ufeff]","",t)
    t=re.sub(r"\s*(\[dot\]|\(dot\)|\bdot\b)\s*",".",t)
    return re.sub(r"[^a-z0-9.:/?=&_-]","",t)
def copyright_reason(text, allowed=()):
    """Piracy/copyrighted-content link pattern mile to label, warna ''. /allow exempt."""
    low=(text or "").lower()
    if not low: return ""
    allowed=[str(a).lower() for a in (allowed or ())]
    def exempt(token):
        return any(a and (a in token or token in a or a in low) for a in allowed)
    if "magnet:?xt=" in low and not exempt("magnet"): return "magnet link"
    if re.search(r"\.torrent\b", low) and not exempt("torrent"): return "torrent file"
    squashed=_squash(low)
    for d in COPYRIGHT_DOMAINS:
        if (d in low or _squash(d) in squashed) and not exempt(d):
            return f"piracy site ({d})"
    # episode leak patterns
    if re.search(r"\b(ep|episode|eps)\s*\.?\s*\d+\b.{0,30}\b(download|leak|link)\b", low) \
            or re.search(r"\b(download|leaked|leak)\b.{0,30}\b(ep|episode|anime|movie)\b", low) \
            or re.search(r"\bwatch\b.{0,20}\b(anime|episode|movie)\b.{0,20}\bfree\b", low):
        if not exempt("episode"): return "episode leak/download"
    if any(h in low or _squash(h) in squashed for h in FILE_HOSTS) \
            and re.search(r"\b(ep|episode|anime|movie|download|leak|480p|720p|1080p|mkv|mp4)\b", low) \
            and not exempt("file-host"):
        return "file-host episode share"
    if (re.search(r"\bs\d{1,2}e\d{1,3}\b.{0,25}\b(mkv|mp4|avi|480p|720p|1080p|web-dl|bluray)\b", low) \
            or re.search(r"\b(ep|episode)\s*\.?\s*\d+\b.{0,25}\b(mkv|mp4|avi)\b", low)) \
            and not exempt("episode"):
        return "episode media file"
    if re.search(r"\b(torrent|magnet)\b.{0,20}\b(download|link)\b", low) \
            and not exempt("torrent"):
        return "torrent download"
    return ""
def copyright_reason_msg(msg, allowed=()):
    """Text + caption + link entities + file name + forward source check."""
    parts=[msg.get("text","") or "", msg.get("caption","") or ""]
    for ent in (msg.get("entities") or []) + (msg.get("caption_entities") or []):
        if ent.get("url"): parts.append(ent["url"])
    for key in ("document","video","audio","animation"):
        name=(msg.get(key) or {}).get("file_name","")
        if name: parts.append(name)
    origin=msg.get("forward_origin") or {}
    fwd_chat=origin.get("chat") or msg.get("forward_from_chat") or {}
    for field in ("username","title"):
        if fwd_chat.get(field): parts.append(str(fwd_chat[field]))
    return copyright_reason(" ".join(parts), allowed)
def parse_channel_ref(text):
    """'@name' | '-100123' | 'https://t.me/name' -> '@name' ya int id, warna ''."""
    t=(text or "").strip()
    m=re.fullmatch(r"(?:https?://)?t\.me/([A-Za-z][A-Za-z0-9_]{3,})", t)
    if m: return "@"+m.group(1)
    if re.fullmatch(r"@[A-Za-z][A-Za-z0-9_]{3,}", t): return t
    if re.fullmatch(r"-?\d+", t): return int(t)
    return ""
def channel_ref(conn, chat_id):
    """Per-group /setchannel, warna CHANNEL_ID env default."""
    ref=get_setting(conn,chat_id,"channel","") or CHANNEL_ID
    parsed=parse_channel_ref(str(ref))
    return parsed if parsed != "" else ""
def channel_join_url(ref):
    return f"https://t.me/{str(ref).lstrip('@')}" if isinstance(ref,str) and ref.startswith("@") else ""
def add_scheduled(conn, chat_id, channel, text, due, created_by):
    cur=conn.execute("INSERT INTO scheduled_posts(chat_id,channel,text,due,created_by) VALUES(?,?,?,?,?)",
                     (chat_id,str(channel),text,int(due),created_by)); conn.commit(); return cur.lastrowid
def scheduled_list(conn, chat_id):
    return conn.execute("SELECT id,channel,text,due,review_status,ai_risk FROM scheduled_posts WHERE chat_id=? AND done=0 ORDER BY due LIMIT 15",
                        (chat_id,)).fetchall()
def unschedule(conn, chat_id, post_id):
    cur=conn.execute("DELETE FROM scheduled_posts WHERE id=? AND chat_id=? AND done=0",(post_id,chat_id))
    conn.commit(); return cur.rowcount>0
def due_scheduled(conn, now=None):
    """Due posts that may publish; AI-held posts are deliberately excluded."""
    return conn.execute(
        "SELECT id,chat_id,channel,text,review_status FROM scheduled_posts "
        "WHERE done=0 AND due<=? AND COALESCE(review_status,'')!='held' "
        "ORDER BY due", (int(now or time.time()),)).fetchall()
def set_scheduled_review(conn, post_id, status, risk=0, reason="", reviewed_by=0):
    conn.execute(
        "UPDATE scheduled_posts SET review_status=?,ai_risk=?,ai_reason=?,"
        "reviewed_by=?,reviewed_at=? WHERE id=?",
        (status, int(risk or 0), str(reason or "")[:500], int(reviewed_by or 0),
         int(time.time()), post_id))
    conn.commit()
def parse_schedule_when(token, now=None):
    """'10m'/'2h'/'1d' duration ya 'HH:MM' IST (aaj, beet gaya to kal) -> epoch, warna 0."""
    now=now or time.time(); t=(token or "").strip().lower()
    m=re.fullmatch(r"(\d{1,2}):(\d{2})", t)
    if m:
        hh,mm=int(m.group(1)),int(m.group(2))
        if hh>23 or mm>59: return 0
        ist=now+19800  # IST = UTC+5:30
        ist_midnight=ist-(ist % 86400)
        due=ist_midnight-19800+hh*3600+mm*60
        return int(due if due>now else due+86400)
    secs=parse_duration(t)
    return int(now+secs) if secs else 0
def media_unique_id(msg):
    """Message ke media ka file_unique_id (repost pehchanne ke liye), warna ''."""
    for key in ("video","document","audio","animation","voice","video_note","sticker"):
        obj=msg.get(key) or {}
        if obj.get("file_unique_id"): return obj["file_unique_id"]
    photos=msg.get("photo") or []
    if photos and photos[-1].get("file_unique_id"): return photos[-1]["file_unique_id"]
    return ""
def record_media(conn, chat_id, file_unique_id, user_id, message_id):
    """Pehle dekha hua media (dusra message) hai to True; naya hai to record karke False."""
    row=conn.execute("SELECT message_id FROM media_seen WHERE chat_id=? AND file_unique_id=?",
                     (chat_id,file_unique_id)).fetchone()
    if row: return row[0] != message_id
    conn.execute("INSERT OR IGNORE INTO media_seen(chat_id,file_unique_id,user_id,message_id,ts) VALUES(?,?,?,?,?)",
                 (chat_id,file_unique_id,user_id,message_id,int(time.time()))); conn.commit()
    return False
def sweep_media_retention(conn, now=None, force=False):
    """Purani media_seen history saaf karo (roz ek baar, har message par nahi).

    MEDIA_RETENTION_DAYS=0 matlab history hamesha rakho. Sirf media_seen
    table chhuta hai; audit/unrelated records kabhi delete nahi hote.
    Cleanup fail ho to bot rukta nahi, 0 return hota hai.
    """
    try:
        if MEDIA_RETENTION_DAYS <= 0:
            return 0
        now = int(now or time.time())
        last = int(get_setting(conn, 0, "media_retention_sweep_ts", "0") or 0)
        if not force and last and now - last < 86400:
            return 0
        set_setting(conn, 0, "media_retention_sweep_ts", str(now))
        cutoff = now - MEDIA_RETENTION_DAYS * 86400
        cur = conn.execute(
            "DELETE FROM media_seen WHERE ts>0 AND ts<?", (cutoff,))
        conn.commit()
        return cur.rowcount or 0
    except Exception:
        return 0
def add_copyright_report(conn, chat_id, reporter, target, message_id, reason):
    cur=conn.execute("INSERT INTO copyright_reports(chat_id,reporter,target,message_id,reason,ts) VALUES(?,?,?,?,?,?)",
                     (chat_id,reporter,target,message_id,reason,int(time.time()))); conn.commit()
    return cur.lastrowid
def is_channel_member_result(result):
    """getChatMember result se joined hai ya nahi. API fail = None (fail-open)."""
    if not result or not result.get("ok"): return None
    r=result.get("result") or {}
    status=r.get("status","")
    if status in ("member","administrator","creator"): return True
    if status=="restricted": return bool(r.get("is_member"))
    return False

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

_REPLY_CTX = {}  # {chat_id, message_id} - current message being handled, for threaded replies
def _reply_kw(chat_id, kw):
    if kw.pop("reply", True) and "reply_parameters" not in kw \
            and _REPLY_CTX.get("chat_id") == chat_id and _REPLY_CTX.get("message_id"):
        kw["reply_parameters"] = {"message_id": _REPLY_CTX["message_id"],
                                  "allow_sending_without_reply": True}
    return kw
_SEND_REDIRECT = {}  # {group_chat_id: pm_chat_id} - /connect PM management ke liye
def _dest(chat_id):
    return _SEND_REDIRECT.get(chat_id, chat_id)
def as_card(text):
    """Clean look: multi-line reply = short card (pehli line title), 1 line = short hi hai."""
    text = (text or "").strip()
    if not text or "─" in text or text.startswith("<b>"):
        return text
    lines = [l for l in text.splitlines()]
    return card(lines[0], lines[1:]) if len(lines) > 1 else text
def _default_kb():
    return {"inline_keyboard": [[{"text": "Rules", "callback_data": "m:rules"},
                                  {"text": "⌂ Home", "callback_data": "m:home"}]]}
def _clean_kw(kw):
    """Har reply par inline buttons default; raw/no_buttons sirf internal/user-content ke liye."""
    if kw.pop("_prepared", False):
        return True  # send() ne card+buttons pehle hi set kar diye
    raw = kw.pop("raw", False)
    if kw.pop("no_buttons", False):
        kw.pop("reply_markup", None)
    elif "reply_markup" not in kw:
        kw["reply_markup"] = _default_kb()
    return raw
# ---------- professional banner design system ----------
# Har reply: upar category banner picture, neeche saaf caption card + buttons.
# Photo fail ho to text fallback, bot kabhi crash nahi. Pehli baar upload,
# phir Telegram file_id cache se wahi banner turant (dobara upload nahi).
_PHOTO_FILE_IDS = {}
_BANNER_BYTES = {}
def banner_category(text, explicit=None):
    """Reply ke topic se banner category: security/management/channel/..."""
    if explicit in CATEGORY_BANNERS_B64:
        return explicit
    t = (text or "").lower()
    if "security systems" in t or "⬢ sentinel" in t or "quick start" in t:
        return "home"
    rules = [
        ("copyright", ("copyright", "dmca", "©", "piracy", "media guard", "repost")),
        ("channel", ("channel", "force-subscribe", "scheduled post", "📢", "post protection")),
        ("welcome", ("welcome to", "swagat", "verified", "verify:", "goodbye")),
        ("owner", ("owner", "sentinel panel", "backup", "global ban", "gban")),
        ("alert", ("unknown command", "🚨", "⚠️", "❌", "raid", "report admin", "alert")),
        ("security", ("secure", "security", "captcha", "anti-", "lock", "warn", "mute",
                      "ban", "kick", "spam", "flood", "strike", "guard", "night mode",
                      "slow", "blocklist", "approved", "federation", "fban")),
        ("help", ("help", "commands", "rules", "about sentinel", "guardian")),
        ("management", ("member", "admin", "settings", "notes", "filter",
                        "logs", "stats", "manage", "invite", "pin", "promote")),
    ]
    for cat, words in rules:
        if any(w in t for w in words):
            return cat
    return "home"
def category_photo(cat):
    """Cached Telegram file_id, warna embedded banner bytes."""
    if cat in _PHOTO_FILE_IDS:
        return _PHOTO_FILE_IDS[cat]
    if cat not in _BANNER_BYTES:
        b64 = CATEGORY_BANNERS_B64.get(cat) or CATEGORY_BANNERS_B64.get("home", "")
        try:
            _BANNER_BYTES[cat] = base64.b64decode(b64) if b64 else ""
        except Exception:
            _BANNER_BYTES[cat] = ""
    return _BANNER_BYTES[cat]
def _remember_photo(cat, result):
    try:
        fid = result["result"]["photo"][-1]["file_id"]
        if cat and fid:
            _PHOTO_FILE_IDS[cat] = fid
    except Exception:
        pass
def _caption_overflow(text):
    """Caption limit 1024: lambi details katengi nahi, neeche alag message."""
    if len(text) <= 1024:
        return text, None
    title = next((l for l in text.splitlines() if l.strip()), "🛡️ Sentinel")
    return card(title[:120], ["📄 Poori details neeche wale message mein 👇"]), text
def _html_kw(text):
    """Sirf apne professional HTML templates (start/about/help) parse karo."""
    t=(text or "").lstrip()
    return {"parse_mode":"HTML"} if t.startswith("<b>") else {}
def send(chat_id, text, **kw):
    """Har bot reply banner picture + clean card + buttons ke saath.
    banner=False sirf internal; banner="security" category force karta hai."""
    chat_id = _dest(chat_id)
    banner = kw.pop("banner", True)
    if not _clean_kw(kw):
        text = as_card(text)
    for k,v in _html_kw(text).items(): kw.setdefault(k,v)
    kw = _reply_kw(chat_id, kw)  # threaded reply banner par bhi
    if banner is not False:
        cat = banner_category(text, banner if isinstance(banner, str) else None)
        caption, overflow = _caption_overflow(text)
        photo_kw = dict(kw); photo_kw["_prepared"] = True; photo_kw["_category"] = cat
        result = send_photo(chat_id, category_photo(cat), caption, **photo_kw)
        if _ok(result):
            if overflow:  # poori details, bina buttons ke saaf text
                api("sendMessage", chat_id=chat_id, text=overflow,
                    **_reply_kw(chat_id, {"reply": False}))
            return result
        # photo fail (ya banner asset nahi) -> text fallback, reply kabhi ruke nahi
    return api("sendMessage", chat_id=chat_id, text=text, **_reply_kw(chat_id, kw))
def _multipart(method, fields, file_field, filename, data, ctype="image/jpeg"):
    if not TOKEN: return None
    boundary = "sentinel" + uuid.uuid4().hex
    body = b""
    for k, v in fields.items():
        if v is None: continue
        if not isinstance(v, str): v = json.dumps(v)
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n").encode()
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{file_field}\"; "
             f"filename=\"{filename}\"\r\nContent-Type: {ctype}\r\n\r\n").encode() + data
    body += f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}", data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: return json.loads(r.read())
    except Exception as e:
        print(f"[api] {method} error: {e}", flush=True); return None
def _photo_bytes(photo):
    """bytes | local path -> bytes; URL/file_id str -> None (send as-is)."""
    if isinstance(photo, (bytes, bytearray)): return bytes(photo)
    if isinstance(photo, str) and photo and not photo.startswith(("http://", "https://")) \
            and os.path.isfile(photo):
        with open(photo, "rb") as f: return f.read()
    return None
def send_photo(chat_id, photo, caption="", **kw):
    """Photo ke saath reply. photo = bytes | local path | URL | Telegram file_id."""
    chat_id = _dest(chat_id)
    cat = kw.pop("_category", None)
    if not _clean_kw(kw):
        caption = as_card(caption)
    kw = _reply_kw(chat_id, kw)
    caption = (caption or "")[:1024]  # Telegram caption limit
    data = _photo_bytes(photo)
    if data:
        result = _multipart("sendPhoto", {"chat_id": chat_id, "caption": caption, **kw},
                            "photo", "sentinel-banner.jpg", data)
    elif photo:
        result = api("sendPhoto", chat_id=chat_id, photo=photo, caption=caption, **kw)
    else:
        return None
    _remember_photo(cat, result)  # agli baar file_id se turant banner
    return result
def _ok(result):
    return bool(result and result.get("ok"))
def banner_photo():
    return WELCOME_BANNER or (base64.b64decode(BANNER_JPG_B64) if BANNER_JPG_B64 else "")
def logo_photo():
    return BOT_PROFILE_PHOTO or (base64.b64decode(LOGO_JPG_B64) if LOGO_JPG_B64 else "")
def send_banner(chat_id, caption, **kw):
    """Welcome banner photo reply; photo fail ho to banner-card/text fallback."""
    cat = kw.pop("banner", "welcome")
    photo = WELCOME_BANNER or category_photo(cat) or banner_photo()
    if _ok(send_photo(chat_id, photo, caption, _category=cat, **kw)): return True
    send(chat_id, caption, banner=cat, **kw); return False
def profile_photo_file_id(user_id, api_func=None):
    r = (api_func or api)("getUserProfilePhotos", user_id=user_id, offset=0, limit=1)
    try:
        sizes = r["result"]["photos"][0]
        return sizes[-1]["file_id"]  # largest size
    except Exception:
        return ""
def send_profile_photo(chat_id, user_id, caption, **kw):
    """Member ki profile photo ke saath reply; photo na ho to text reply."""
    fid = profile_photo_file_id(user_id)
    if fid and _ok(send_photo(chat_id, fid, caption, **kw)): return True
    send(chat_id, caption, **kw); return False

_admin_cache = {}  # (chat_id,user_id) -> (expiry, bool); API calls kam
def is_admin(chat_id, user_id):
    if OWNER_ID and user_id == OWNER_ID:
        return True
    key = (chat_id, user_id)
    hit = _admin_cache.get(key)
    if hit and hit[0] > time.time():
        return hit[1]
    r = api("getChatMember", chat_id=chat_id, user_id=user_id)
    result = bool(r and r.get("result", {}).get("status") in ("administrator", "creator"))
    if r and r.get("ok"):  # API fail par cache nahi, agli baar phir try
        _admin_cache[key] = (time.time() + 60, result)
    return result
def log_admin(text, conn=None, chat_id=0, actor=0, target=0, action="log"):
    """Admin log: audit table (always) + ADMIN_LOG_CHAT_ID channel if set."""
    if conn is not None:
        record_audit(conn, chat_id, actor, target, action, text[:500])
    if ADMIN_LOG_CHAT_ID:
        try: send(int(ADMIN_LOG_CHAT_ID), "🛡️ "+text, no_buttons=True, raw=True,
                  banner=banner_category(text))
        except ValueError: pass  # galat chat id set hai, audit table mein log ho gaya

def guard_strike(conn, chat_id, user, reason, allow_ban=True):
    """Automated guard strike: delete caller karta hai, yahan ladder + log + notice."""
    uid=user.get("id")
    strikes=add_strike(conn,chat_id,uid); action,secs=strike_action(strikes)
    if action=="ban" and not allow_ban:
        # AI-only action kabhi permanent ban nahi: repeat high risk par bhi mute.
        action,secs="mute",3600
    if action=="mute":
        api("restrictChatMember",chat_id=chat_id,user_id=uid,
            permissions={"can_send_messages":False},until_date=int(time.time())+secs)
    elif action=="ban":
        api("banChatMember",chat_id=chat_id,user_id=uid)
        upsert_member(conn,chat_id,user,status="banned-auto")
    log_admin(f"Guard {reason} chat {chat_id} user {uid} strike {strikes} -> {action}",conn,chat_id,0,uid,"guard")
    send(chat_id,f"🛡️ Nice try, {user.get('first_name','')}. Security ne pakad liya — {reason} blocked. Strike {strikes} — {action}."
         + (f" ({secs//60} min)" if secs else "")+" /rules dekho.", reply=False)
    return strikes, action

def send_document(chat_id, path, caption=""):
    with open(path, "rb") as f: data = f.read()
    return _multipart("sendDocument", {"chat_id": chat_id, "caption": caption},
                      "document", os.path.basename(path), data, "application/octet-stream")

# ---------- bot identity, about, command menu ----------
BOT_NAME = "Sentinel🛡️剣"
BOT_SHORT_DESCRIPTION = ("Telegram channel + group security: AI guard, copyright guard, "
                         "captcha, moderation and automation.")  # <=120 chars
BOT_DESCRIPTION = ("🛡️ Sentinel — automated Telegram security guardian.\n\n"
    "Sirf 4 kaam: channel + group management, copyright-free protection, security aur automation. "
    "Welcome + captcha, raid/anti-spam guard, moderation, channel posts + scheduling, "
    "force-subscribe, admin logs aur automatic backups.\n\n"
    "Members ke liye: /rules, /member, /report, /dmca. Poori command list ke liye /help bhejo.")
ABOUT = ("<b>🛡️ About Sentinel🛡️剣</b>\n"
    "<i>Autonomous Community Security &amp; Management</i>\n\n"
    "Main Telegram channels aur groups ko chup-chaap surakshit "
    "aur vyavasthit rakhta hoon.\n\n"
    "<blockquote>⚡ <b>What I Do</b>\n"
    "🛡️ <b>Security</b> — captcha, anti-spam, raid guard\n"
    "🧭 <b>Management</b> — welcome, rules, notes, scheduled posts\n"
    "© <b>Copyright</b> — piracy guard, DMCA, media guard\n"
    "🤖 <b>Automation</b> — night/slow mode, cleanup, daily owner report</blockquote>\n\n"
    
    "<i>Protection with control. Moderation with context.</i>")
# (command, description) - registered with setMyCommands, shown in Telegram command menu
COMMANDS = [
    ("start", "Menu kholo"),
    ("help", "Madad + menu"),
    ("commands", "Saare commands (short mein)"),
    ("about", "Bot ke baare mein"),
    ("info", "Bot ke baare mein"),
    ("rules", "Group ke rules dekho"),
    ("id", "Apni + chat ki ID dekho"),
    ("member", "Member ki jaankari (reply karo)"),
    ("whois", "Member ki jaankari (reply karo)"),
    ("report", "Admin ko report (reply karo)"),
    ("dmca", "Copyright report (reply karo)"),
    ("notes", "Saved notes dekho"),
    ("get", "Note kholo: /get naam"),
    ("filters", "Auto-reply words dekho"),
    ("locks", "Band cheezein dekho"),
    ("locktypes", "Kya-kya band ho sakta hai"),
    ("stats", "Group ki stats dekho"),
    ("appeal", "Ban hatane ki appeal bhejo"),
    ("connect", "PM se group chalao"),
    ("disconnect", "PM connection band karo"),
    ("ping", "Bot online hai ya nahi"),
    ("save", "Note save karo: /save naam text"),
    ("clearnote", "Note delete karo"),
    ("filter", "Auto-reply set karo"),
    ("stop", "Auto-reply band karo"),
    ("lock", "Cheez band karo: /lock sticker"),
    ("unlock", "Cheez kholo: /unlock sticker"),
    ("setrules", "Group rules likho"),
    ("welcome", "Welcome on/off karo"),
    ("setwelcome", "Welcome message likho"),
    ("goodbye", "Goodbye on/off karo"),
    ("setgoodbye", "Goodbye message likho"),
    ("warn", "Warning do (reply karo)"),
    ("unwarn", "Ek warning hatao"),
    ("mute", "Bolna band karo (reply karo)"),
    ("tmute", "Kuch der mute: /tmute 2h"),
    ("unmute", "Mute hatao"),
    ("ban", "Group se bahar karo"),
    ("tban", "Kuch der ban: /tban 3d"),
    ("kick", "Baharkar wapas aane do"),
    ("unban", "Ban hatao"),
    ("purge", "Bahut saare message delete karo"),
    ("members", "Members ki list dekho"),
    ("logs", "Admin kaam ka log dekho"),
    ("raidmode", "Raid mode on/off karo"),
    ("settings", "Saari settings dekho"),
    ("secure", "Ek tap mein full security ON"),
    ("antilink", "Link band/chalu karo"),
    ("captcha", "Naye member check on/off"),
    ("night", "Raat ko chat band: /night 23-7"),
    ("slow", "Slow chat: /slow 10"),
    ("clean", "Join/leave message saaf karo"),
    ("allow", "Link allow karo: /allow site.com"),
    ("unallow", "Allowed link hatao"),
    ("allowlist", "Allowed links dekho"),
    ("approve", "Bharosemand member banao"),
    ("unapprove", "Bharosa hatao"),
    ("approved", "Bharosemand members dekho"),
    ("pin", "Message upar chipkao"),
    ("unpin", "Pin hatao"),
    ("pinned", "Pinned message dekho"),
    ("promote", "Admin banao"),
    ("demote", "Admin hatao"),
    ("title", "Admin ka title likho"),
    ("zombies", "Deleted/left members saaf karo"),
    ("blockword", "Word band karo"),
    ("unblockword", "Band word kholo"),
    ("blocklist", "Band words dekho"),
    ("blockaction", "Band word par kya ho"),
    ("disable", "Command band karo"),
    ("enable", "Command chalu karo"),
    ("disabled", "Band commands dekho"),
    ("invite", "Invite link banao"),
    ("newfed", "Groups ka federation banao"),
    ("joinfed", "Federation join karo"),
    ("leavefed", "Federation chhodo"),
    ("fedinfo", "Federation ki jaankari"),
    ("fban", "Federation ke sab groups se ban"),
    ("unfban", "Federation ban hatao"),
    ("fbans", "Federation ban list dekho"),
    ("setchannel", "Channel jodo: /setchannel @naam"),
    ("channel", "Channel ki jaankari"),
    ("channelstats", "Channel members gino"),
    ("post", "Channel par post karo"),
    ("schedule", "Post baad ke liye rakho"),
    ("scheduled", "Rakhe hue posts dekho"),
    ("unschedule", "Rakha post hatao"),
    ("fsub", "Pehle channel join, phir chat"),
    ("protect", "Post forward/save band karo"),
    ("copyright", "Piracy link guard on/off"),
    ("mediaguard", "Duplicate media guard on/off"),
    ("panel", "Owner panel (sirf owner)"),
    ("backup", "Backup lo (sirf owner)"),
    ("gban", "Har group se ban (sirf owner)"),
    ("ungban", "Global ban hatao (sirf owner)"),
    ("gbans", "Global ban list (sirf owner)"),
    ("appeals", "Appeals dekho (sirf owner)"),
    ("dailyreport", "Aaj ki owner report (sirf owner)"),
]
_OWNER = {"panel", "backup", "gban", "ungban", "gbans", "appeals", "dailyreport"}
_EVERYONE = {"start","help","commands","about","info","rules","id",
  "member","whois","report","dmca","notes","get","filters","locks",
  "locktypes","stats","appeal","connect","disconnect","ping"}
EVERYONE_CMDS = [c for c in COMMANDS if c[0] in _EVERYONE]
ADMIN_CMDS = [c for c in COMMANDS if c[0] not in _EVERYONE and c[0] not in _OWNER]
OWNER_CMDS = [c for c in COMMANDS if c[0] in _OWNER]
# PM /connect ke baad ye admin commands PM se connected group par chalte hain
CONNECTABLE = {c for c, _ in ADMIN_CMDS} - {"newfed", "fedinfo"}
COMMAND_NAMES = [c for c, _ in COMMANDS]
def _cmd_lines(cmds):
    return [f"/{c} — {d}" for c, d in cmds]
def commands_text(is_owner=False):
    """Short description ke saath commands. Owner commands alag, sirf owner ko.
    Koi bhi apne group mein bot add karke yehi commands use kar sakta hai."""
    lines = ["👤 Sab ke liye (koi bhi use kare)"] + _cmd_lines(EVERYONE_CMDS)
    lines += ["", "🛡️ Group admin ke liye"] + _cmd_lines(ADMIN_CMDS)
    if is_owner:
        lines += ["", "👑 Sirf owner ke liye"] + _cmd_lines(OWNER_CMDS)
    lines += ["", "Apne group mein use karna hai? Bot add karo, admin rights do,",
              "/secure dabao — bas, security shuru."]
    return card("📋 Commands — Short Mein", lines)
def owner_commands_text():
    return card("👑 Owner Commands (alag)", _cmd_lines(OWNER_CMDS) +
                ["", "Ye commands sirf bot owner ke liye hain."])
def about_text():
    return ABOUT

# ---------- short inline menu (main 8 button, submenu = same message edit) ----------
def _btn(text, data):
    return {"text": text, "callback_data": data}
def _kb(rows):
    return {"inline_keyboard": rows}
HOME_ROW = [_btn("⌂ Home", "m:home")]
def add_to_group_url():
    return f"https://t.me/{BOT_USERNAME}?startgroup=true" if BOT_USERNAME else ""
def main_keyboard():
    add = ({"text": "＋ Add to Group", "url": add_to_group_url()}
           if add_to_group_url() else _btn("＋ Add to Group", "m:addgroup"))
    return _kb([
        [add],
        [_btn("☰ Help Center", "m:helpcenter"), _btn("⬢ About", "m:about")],
        [{"text": "★ Owner", "url": OWNER_URL}, _btn("✕ Cancel", "m:cancel")],
    ])
def back_keyboard(back=None):
    row = ([_btn("← Group Admin", "m:admin")] if back == "admin" else []) + HOME_ROW
    return _kb([row])
def main_menu_text():
    return ("<b>⬢ Sentinel🛡️剣</b>\n"
        "Automated security and management for your channel and group.\n\n"
        "<blockquote>⚡ <b>Quick Start</b>\n"
        "• /secure — Enable full security\n"
        "• /rules — Group rules\n"
        "• /help — Commands and setup</blockquote>")
ADMIN_PAGES = {"admin", "manage", "security", "settings", "locks", "members", "secure",
               "logs", "raid", "approved", "blocklist", "disabled", "allowlist", "fed",
               "channel", "copyright", "scheduled"}
LOCK_CANON = ["url", "sticker", "gif", "photo", "video", "voice", "audio",
              "document", "forward", "mention", "poll", "contact", "location", "inline"]
SLOW_STEPS = [0, 5, 10, 30, 60]
def _tick(conn, chat_id, key, default="on"):
    return "✅" if get_setting(conn, chat_id, key, default) == "on" else "❌"
def _slow_secs(conn, chat_id):
    try: return int(get_setting(conn, chat_id, "slow", "0") or 0)
    except ValueError: return 0
def _back_admin():
    return [_btn("← Group Admin", "m:admin")] + HOME_ROW
def admin_keyboard():
    return _kb([
        [_btn("⬢ Secure All (1 tap)", "m:secure")],
        [_btn("Manage", "m:manage"), _btn("⬢ Security", "m:security")],
        [_btn("Settings", "m:settings"), _btn("Locks", "m:locks")],
        [_btn("Logs", "m:logs"), _btn("Raid Mode", "m:raid")],
        [_btn("Commands", "m:commands")],
        [_btn("Channel", "m:channel"), _btn("© Copyright", "m:copyright")],
        HOME_ROW])
def settings_keyboard(conn, chat_id):
    """Sab automation ek jagah, button dabao = on/off (same message refresh)."""
    raid_on = raid_guard.in_raid(chat_id)
    return _kb([
        [_btn(f"{_tick(conn,chat_id,'antilink')} Anti-link", "m:tog:antilink"),
         _btn(f"{_tick(conn,chat_id,'captcha')} Captcha", "m:tog:captcha")],
        [_btn(f"{_tick(conn,chat_id,'welcome')} Welcome", "m:tog:welcome"),
         _btn(f"{_tick(conn,chat_id,'goodbye','off')} Goodbye", "m:tog:goodbye")],
        [_btn(f"{_tick(conn,chat_id,'clean','off')} Clean join/leave", "m:tog:clean"),
         _btn(f"{_tick(conn,chat_id,'night','off')} Night mode", "m:tog:night")],
        [_btn(f"Slow: {_slow_secs(conn,chat_id)}s", "m:slow"),
         _btn(f"{'' if raid_on else ''} Raid mode", "m:raid:toggle")],
        [_btn(f"{_tick(conn,chat_id,'copyright')} © Copyright guard", "m:tog:copyright"),
         _btn(f"{_tick(conn,chat_id,'mediaguard','off')} Media guard", "m:tog:mediaguard")],
        [_btn(f"{_tick(conn,chat_id,'fsub','off')} Force-subscribe", "m:tog:fsub"),
         _btn(f"{_tick(conn,chat_id,'protect','off')} Post protection", "m:tog:protect")],
        [_btn("Locks", "m:locks"), _btn("⬢ Security", "m:security")],
        [_btn("Channel", "m:channel"), _btn("© Copyright", "m:copyright")],
        _back_admin()])
def security_keyboard(conn, chat_id):
    raid_on = raid_guard.in_raid(chat_id)
    return _kb([
        [_btn(f"{_tick(conn,chat_id,'antilink')} Anti-link", "m:tog:antilink"),
         _btn(f"{_tick(conn,chat_id,'captcha')} Captcha", "m:tog:captcha")],
        [_btn(f"{'' if raid_on else ''} Raid mode", "m:raid:toggle"),
         _btn(f"{_tick(conn,chat_id,'night','off')} Night mode", "m:tog:night")],
        [_btn(f"Slow: {_slow_secs(conn,chat_id)}s", "m:slow"),
         _btn(f"{_tick(conn,chat_id,'clean','off')} Clean join/leave", "m:tog:clean")],
        [_btn("Locks", "m:locks"),
         _btn(f"⊘ Block: {get_setting(conn,chat_id,'block_action','delete')}", "m:blockaction")],
        [_btn("Approved", "m:approved"), _btn("⊘ Blocklist", "m:blocklist")],
        [_btn(f"{_tick(conn,chat_id,'copyright')} © Copyright guard", "m:togcr:copyright"),
         _btn(f"{_tick(conn,chat_id,'mediaguard','off')} Media guard", "m:togcr:mediaguard")],
        _back_admin()])
def locks_keyboard(conn, chat_id):
    cur = set(locked_types(conn, chat_id))
    rows = []
    for i in range(0, len(LOCK_CANON), 2):
        rows.append([_btn(f"{'' if k in cur else ''} {LOCK_TYPES[k]}", f"m:lock:{k}")
                     for k in LOCK_CANON[i:i+2]])
    rows.append(_back_admin())
    return _kb(rows)
def manage_keyboard():
    return _kb([
        [_btn("Logs", "m:logs"), _btn("Notes", "m:notes")],
        [_btn("Filters", "m:filters")],
        [_btn("Approved", "m:approved"), _btn("⊘ Blocklist", "m:blocklist")],
        [_btn("⊘ Disabled cmds", "m:disabled"), _btn("Allowlist", "m:allowlist")],
        [_btn("Federation", "m:fed"), _btn("Settings", "m:settings")],
        [_btn("Channel", "m:channel"), _btn("© Copyright", "m:copyright")],
        _back_admin()])
def member_keyboard(target_id, is_admin_user=False, chat_id=None):
    """Member card buttons; admin ko action buttons bhi (confirm ke baad lagega).
    chat_id diya ho to action usi chat par lagega (report DM buttons)."""
    suffix=f":{chat_id}" if chat_id is not None else ""
    rows = [[_btn("◉ Member", f"m:member:{target_id}"),
             _btn("Rules", "m:rules")]]
    if is_admin_user:
        rows += [[_btn("Warn", f"m:act:warn:{target_id}{suffix}"),
                  _btn("Mute", f"m:act:mute:{target_id}{suffix}")],
                 [_btn("Unmute", f"m:act:unmute:{target_id}{suffix}"),
                  _btn("Approve", f"m:act:approve:{target_id}{suffix}")],
                 [_btn("⊘ Ban", f"m:act:ban:{target_id}{suffix}"),
                  _btn("→ Kick", f"m:act:kick:{target_id}{suffix}")]]
    rows.append(HOME_ROW)
    return _kb(rows)
def _menu_page(page, conn, chat_id, user, is_admin_user=False):
    """(short text, keyboard) for one menu page. Ek page = ek topic, mix nahi."""
    uid = (user or {}).get("id")
    if page in ADMIN_PAGES and not is_admin_user:
        return "🛡️ Ye sirf is group ke Telegram admin (ya bot owner) ke liye hai.", back_keyboard()
    if page == "cancel":
        return "✖ Cancelled.", _kb([])
    if page == "secure":
        return card("🛡️ Secure All — Sentinel Setup",[
            "Ek tap mein is group ki saari automation ON ho jayegi:",
            "anti-spam/link, flood, raid, captcha, locks, night/slow,",
            "copyright/piracy + media guard, clean service msgs, audit log,",
            "channel post protection.",
            "Force-subscribe default OFF rahega, owner chahe to on kare.",
            "Baad mein har setting button/command se manual badal sakte ho."]), _kb([
            [_btn("Secure All ON Karo","m:secure:apply")],
            [_btn("Settings","m:settings"),_btn("⬢ Security","m:security")],
            _back_admin()])
    if page == "helpcenter":
        return ("<b>📚 Help Center</b>\n"
            "Setup sirf 1 minute ka hai 👇\n\n"
            "<blockquote>⚡ <b>Quick Setup</b>\n"
            "1️⃣ ➕ Add Sentinel to Group dabao\n"
            "2️⃣ Admin rights do (Delete, Restrict, Ban)\n"
            "3️⃣ /secure dabao — guard shuru ✅\n"
            "📢 Channel ke liye bot ko channel admin banao, phir /setchannel</blockquote>\n\n"
            "<i>Baaki sab automation khud sambhal lega.</i>"), _kb([
            [_btn("Commands", "m:commands"), _btn("⬢ Protection", "m:protection")],
            ] + ([[_btn("© Copyright", "m:copyright"), _btn("Channel", "m:channel")],
                  [_btn("⬢ Group Admin", "m:admin")]] if is_admin_user else []) + [
            [_btn("Rules", "m:rules")],
            HOME_ROW])
    if page == "owner" or page.startswith("owner"):
        if not OWNER_ID or uid != OWNER_ID:
            return "👑 Ye sirf owner ke liye hai.", back_keyboard()
        owner_back = [_btn("Owner Panel", "m:owner")] + HOME_ROW
        if page == "owner":
            return card("👑 Owner Panel", ["👑 Owner Panel"]
                        + owner_stats_lines(conn) + [
                "",
                "Owner ki nazar: alerts + logs + stats.",
                "Dusre groups ki chat content yahan nahi dikhti — privacy pehle.",
                "Remote setting sirf security ki hai; group admin kabhi bhi",
                "badal sakta hai ya bot hata sakta hai."]), _kb([
                [_btn("◉ Groups + Channels", "m:ownerchats"),
                 _btn("▦ Stats", "m:ownerstats")],
                [_btn("Security Alerts", "m:owneral"),
                 _btn("Audit Logs", "m:ownerlogs")],
                [_btn("⊘ Global Bans", "m:ownergbans"),
                 _btn("Owner Commands", "m:ownercmds")],
                [_btn("⬢ Group Admin", "m:admin"), _btn("Commands", "m:commands")],
                HOME_ROW])
        if page == "ownerchats":
            chats = known_chats(conn)
            lines = []
            btns = []
            for ch in chats[:12]:
                icon = "📢" if ch["type"] == "channel" else "👥"
                members = conn.execute(
                    "SELECT COUNT(*) FROM members WHERE chat_id=?",
                    (ch["chat_id"],)).fetchone()[0]
                lines.append(f"{icon} {ch['title'] or ch['chat_id']}"
                             f"{' @'+ch['username'] if ch['username'] else ''}"
                             f" · {ch['bot_status'] or 'member'} · {members} recorded")
                if ch["type"] in ("group", "supergroup"):
                    btns.append(_btn(f"⬢ {(ch['title'] or ch['chat_id'])}"[:32],
                                     f"m:ownerchat:{ch['chat_id']}"))
            rows = [btns[i:i+2] for i in range(0, len(btns), 2)]
            rows.append(owner_back)
            return card("👥 Bot Wale Groups + Channels",
                        (lines or ["Abhi koi group/channel record nahi.",
                                   "Bot add hote hi yahan aa jayega."]) +
                        ["", "Group button = sirf security settings (remote).",
                         "Chat content owner ko nahi dikhta."]), _kb(rows)
        if page.startswith("ownerchat:"):
            target_chat = int(page.split(":", 1)[1]) if page.split(":",1)[1].lstrip("-").isdigit() else 0
            keys = [("antilink","Anti-link","on"),("captcha","Captcha","on"),
                    ("copyright","© Copyright guard","on"),
                    ("mediaguard","Media guard","off"),("night","Night mode","off"),
                    ("clean","Clean join/leave","off")]
            btns = [_btn(f"{_tick(conn,target_chat,k,d)} {label}",
                         f"m:owntog:{target_chat}:{k}") for k, label, d in keys]
            rows = [btns[i:i+2] for i in range(0, len(btns), 2)]
            rows.append([_btn("◉ Groups + Channels", "m:ownerchats")] + HOME_ROW)
            return card(f"🛡️ Remote Security — {chat_title(conn,target_chat)[:40]}", [
                "Sirf security settings hain, aur kuch nahi.",
                "Group admin yehi settings kabhi bhi badal sakta hai.",
                "Chat padhna/forward karna yahan nahi hota."]), _kb(rows)
        if page == "ownerstats":
            return card("📊 Bot Stats", owner_stats_lines(conn)), _kb([owner_back])
        if page == "owneral":
            return card("🚨 Security Alerts",
                        audit_lines(conn, SECURITY_ACTIONS) or
                        ["Abhi koi security alert nahi."]), _kb([owner_back])
        if page == "ownerlogs":
            return card("📜 Moderation / Audit Logs",
                        audit_lines(conn) or ["Abhi koi log entry nahi."]), _kb([owner_back])
        if page == "ownergbans":
            rows = conn.execute("SELECT user_id,reason FROM gbans ORDER BY ts DESC LIMIT 10").fetchall()
            btns = [_btn(f"Unban {u}", f"m:ownungban:{u}") for u, _ in rows]
            kb_rows = [btns[i:i+2] for i in range(0, len(btns), 2)]
            kb_rows.append(owner_back)
            return card("⛔ Global Bans",
                        [f"• `{u}` {r}" for u, r in rows] or ["List khaali hai."] +
                        ["", "Naya gban: user ke message par reply karke /gban reason"]), _kb(kb_rows)
        if page == "ownercmds":
            return owner_commands_text(), _kb([owner_back])
        return card("👑 Owner Panel", owner_stats_lines(conn)), _kb([owner_back])
    if page == "addgroup":
        return card("➕ Add Sentinel to Group", [
            "Bot username abhi load nahi hua.",
            "Group mein manually add karo, phir admin rights do",
            "(Delete, Restrict, Ban)."]), back_keyboard()
    if page == "rules":
        return rules_text(conn, chat_id)[:900], back_keyboard()
    if page in ("member", "profile"):
        name = (user or {}).get("first_name", "shinobi")
        uname = (user or {}).get("username", "")
        if member_row(conn, chat_id, uid):
            text = as_card(member_text(conn, chat_id, uid))
        else:
            text = card(f"👤 {name}", [
                f"User ID: `{uid}`" + (f" · @{uname}" if uname else ""),
                "Group mein active hote hi record ban jayega."])
        return text, _kb([
            [_btn("Rules", "m:rules"), _btn("Notes", "m:notes")], HOME_ROW])
    if page == "notes":
        rows = [r[0] for r in conn.execute(
            "SELECT name FROM notes WHERE chat_id=? ORDER BY name LIMIT 20", (chat_id,))]
        btns = [_btn("" + n, f"m:note:{n}") for n in rows
                if len(("m:note:" + n).encode()) <= 60][:12]
        kb_rows = [btns[i:i+2] for i in range(0, len(btns), 2)]
        kb_rows.append([_btn("← Manage", "m:manage")] + HOME_ROW if is_admin_user else HOME_ROW)
        lines = [" ".join("#" + n for n in rows)] if rows else ["Abhi koi note nahi."]
        return card("📝 Notes", lines + ["Button dabao ya #naam bhejo."]), _kb(kb_rows)
    if page == "filters":
        rows = [r[0] for r in conn.execute(
            "SELECT keyword FROM filters WHERE chat_id=? ORDER BY keyword LIMIT 20", (chat_id,))]
        return card("🔎 Filters", ["• " + n for n in rows] or
                    ["Abhi koi filter nahi. Admin: /filter word reply"]), _kb([
            [_btn("← Manage", "m:manage")] + HOME_ROW if is_admin_user else HOME_ROW])
    if page == "about":
        return about_text(), _kb([
            [_btn("Rules", "m:rules"), _btn("Commands", "m:commands")],
            [_btn("⬢ Protection", "m:protection"), _btn("☰ Help Center", "m:helpcenter")],
            ] + ([[_btn("© Copyright", "m:copyright"), _btn("Channel", "m:channel")]]
                 if is_admin_user else []) + [HOME_ROW])
    if page == "protection":
        return ("<b>🛡️ Protection</b>\n"
            "Har khatre par nazar, bina shor ke.\n\n"
            "<blockquote>⚡ <b>Guard Systems</b>\n"
            "✅ Captcha — naye member ki jaanch\n"
            "🚨 Raid + anti-spam — link, flood, duplicate band\n"
            "🔒 Locks · 🌙 Night mode · 🐌 Slow mode\n"
            "⛔ Global ban + federation ban\n"
            "© Copyright guard — piracy links delete + strike\n"
            "📢 Channel — post, schedule, force-subscribe\n"
            "📜 Audit log · 💾 Automatic backup</blockquote>\n\n"
            "<i>Setup: bot add karo, admin rights do, /secure dabao.</i>"), _kb([
            ] + ([[_btn("⬢ Group Admin", "m:admin")]] if is_admin_user else []) + [
            [_btn("Commands", "m:commands")], HOME_ROW])
    if page == "commands":
        return commands_text(is_owner=bool(OWNER_ID and uid == OWNER_ID)), _kb(
            ([[_btn("⬢ Group Admin", "m:admin")]] if is_admin_user else []) + [
            [_btn("⬢ Protection", "m:protection")], HOME_ROW])
    if page == "admin":
        return card("🛡️ Group Admin Panel", ["Ye page is group ke Telegram admin (ya bot owner) ke liye hai.",
            "Manage ya Security — button dabao 👇"]), admin_keyboard()
    if page == "manage":
        return card("🧭 Manage", ["Notes, filters, lists — sab button se."]), manage_keyboard()
    if page == "security":
        return card("🛡️ Security Automation", [
            "Button dabao = on/off, wahi message refresh hoga.",
            f"🌙 Night: {get_setting(conn,chat_id,'night_hours','23-7')} IST"
            f" · 🐌 Slow: {_slow_secs(conn,chat_id)}s"
            f" · 🚨 Raid: {'ON' if raid_guard.in_raid(chat_id) else 'OFF'}"]), \
            security_keyboard(conn, chat_id)
    if page == "settings":
        return card("⚙️ Sentinel Settings", [
            f"{_tick(conn,chat_id,'antilink')} Anti-link · {_tick(conn,chat_id,'captcha')} Captcha"
            f" · {_tick(conn,chat_id,'welcome')} Welcome · {_tick(conn,chat_id,'goodbye','off')} Goodbye",
            f"{_tick(conn,chat_id,'clean','off')} Clean · {_tick(conn,chat_id,'night','off')} Night"
            f" ({get_setting(conn,chat_id,'night_hours','23-7')} IST) · 🐌 Slow: {_slow_secs(conn,chat_id)}s",
            f"{_tick(conn,chat_id,'copyright')} © Copyright · {_tick(conn,chat_id,'mediaguard','off')} Media guard"
            f" · {_tick(conn,chat_id,'fsub','off')} Force-sub · {_tick(conn,chat_id,'protect','off')} Protect",
            f"📢 Channel: {channel_ref(conn,chat_id) or 'set nahi (/setchannel)'}",
            f"🔒 Locks: {', '.join(locked_types(conn,chat_id)) or 'none'}",
            f"📝 Notes: {conn.execute('SELECT COUNT(*) FROM notes WHERE chat_id=?',(chat_id,)).fetchone()[0]}"
            f" · 🔎 Filters: {conn.execute('SELECT COUNT(*) FROM filters WHERE chat_id=?',(chat_id,)).fetchone()[0]}",
            f"🚨 Raid mode: {'ON' if raid_guard.in_raid(chat_id) else 'OFF'}"
            f" (warn {RAID_WARN_JOINS}/{RAID_WINDOW}s, raid {RAID_JOINS}/{RAID_WINDOW}s)",
            "Button dabao = on/off"]), settings_keyboard(conn, chat_id)
    if page == "locks":
        cur = locked_types(conn, chat_id)
        if is_admin_user:
            return card("🔒 Locks", [
                "Locked: " + (", ".join(cur) if cur else "kuch nahi"),
                "Button dabao = lock/unlock"]), locks_keyboard(conn, chat_id)
        return card("🔒 Locks", ["• " + LOCK_TYPES.get(x, x) for x in cur]
                    or ["Kuch locked nahi hai."]), back_keyboard()
    if page == "members":
        total = conn.execute("SELECT COUNT(*) FROM members WHERE chat_id=?",
                             (chat_id,)).fetchone()[0]
        rows = conn.execute("SELECT first_name,username,msg_count,status FROM members "
                            "WHERE chat_id=? ORDER BY last_seen DESC LIMIT 10", (chat_id,)).fetchall()
        lines = [f"Recorded members: {total}"] + [
            f"• {n or 'shinobi'}{' @'+u if u else ''} — {c} msgs, {st}"
            for n, u, c, st in rows]
        return card("👥 Members", lines), _kb([
            [_btn("Manage", "m:manage")] + _back_admin()])
    if page == "logs":
        rows = conn.execute("SELECT ts,action,actor,target FROM audit WHERE chat_id=? "
                            "ORDER BY id DESC LIMIT 10", (chat_id,)).fetchall()
        lines = [f"{time.strftime('%d %b %H:%M', time.gmtime(ts))} {a} actor {ac} target {tg}"
                 for ts, a, ac, tg in rows]
        return card("📜 Admin Log", lines or ["Abhi koi entry nahi."]), _kb([
            [_btn("Manage", "m:manage")] + _back_admin()])
    if page == "raid":
        on = raid_guard.in_raid(chat_id)
        return card("🚨 Raid Mode", [f"Abhi: {'ON' if on else 'OFF'}",
                    "ON = naye member text-only + captcha"]), _kb([
            [_btn("ON karo", "m:raid:on"), _btn("OFF karo", "m:raid:off")],
            [_btn("⬢ Security", "m:security")] + _back_admin()])
    if page == "approved":
        rows = approved_users(conn, chat_id)
        return card("✅ Approved Members",
                    [f"• `{u}`" for u in rows] or ["Koi approved nahi. /approve (reply/id)"]), _kb([
            [_btn("Manage", "m:manage")] + _back_admin()])
    if page == "blocklist":
        words = blockwords(conn, chat_id)
        return card("🚫 Blocklist", [
            "Words: " + (", ".join(words) if words else "khaali hai"),
            f"Action: {get_setting(conn,chat_id,'block_action','delete')}"
            " — Security page se badlo"]), _kb([
            [_btn("⬢ Security", "m:security")] + _back_admin()])
    if page == "disabled":
        cur = disabled_cmds(conn, chat_id)
        return card("🚫 Disabled Commands",
                    [" ".join("/" + c for c in cur)] if cur
                    else ["Koi command band nahi hai."]), _kb([
            [_btn("Manage", "m:manage")] + _back_admin()])
    if page == "allowlist":
        doms = allowed_domains(conn, chat_id)
        return card("✅ Allowlist",
                    ["• " + d for d in doms] or ["Khaali hai. /allow youtube.com"]), _kb([
            [_btn("Manage", "m:manage")] + _back_admin()])
    if page == "fed":
        fed = chat_federation(conn, chat_id)
        if not fed:
            lines = ["Ye group kisi federation mein nahi hai.", "/newfed naam ya /joinfed fed_id"]
        else:
            lines = [f"{fed['name']} (`{fed['fed_id']}`)",
                     f"Linked groups: {len(fed_chats(conn, fed['fed_id']))}"
                     f" · Fed bans: {len(fed_bans(conn, fed['fed_id']))}"]
        return card("🌐 Federation", lines), _kb([
            [_btn("Manage", "m:manage")] + _back_admin()])
    if page == "channel":
        ref = channel_ref(conn, chat_id)
        pending = conn.execute("SELECT COUNT(*) FROM scheduled_posts WHERE chat_id=? AND done=0",
                               (chat_id,)).fetchone()[0]
        return card("📢 Channel Management", [
            f"Channel: {ref or 'set nahi — /setchannel @username'}",
            f"{_tick(conn,chat_id,'fsub','off')} Force-subscribe · "
            f"{_tick(conn,chat_id,'protect','off')} Post protection",
            f"⏰ Scheduled posts pending: {pending}",
            "Post: /post text (reply = media copy)",
            "Schedule: /schedule 2h text ya /schedule 18:30 text",
            "Info: /channelstats"]), _kb([
            [_btn(f"{_tick(conn,chat_id,'fsub','off')} Force-subscribe", "m:togch:fsub"),
             _btn(f"{_tick(conn,chat_id,'protect','off')} Protect posts", "m:togch:protect")],
            [_btn("◷ Scheduled", "m:scheduled"), _btn("© Copyright", "m:copyright")],
            [_btn("Settings", "m:settings"), _btn("⬢ Security", "m:security")],
            _back_admin()])
    if page == "scheduled":
        rows = scheduled_list(conn, chat_id)
        lines = [f"#{i} {time.strftime('%d %b %H:%M UTC', time.gmtime(d))} → {ch}: "
                 f"{'[AI HELD] ' if status == 'held' else ''}{t[:60]}"
                 for i, ch, t, d, status, _risk in rows] or ["Koi scheduled post nahi. /schedule 2h text"]
        failed = conn.execute(
            "SELECT id,channel,last_error FROM scheduled_posts "
            "WHERE chat_id=? AND failed_at>0 ORDER BY failed_at DESC LIMIT 5",
            (chat_id,)).fetchall()
        if failed:
            lines += ["❌ Final failed (record safe hai):"] + [
                f"#{i} → {ch}: {err or 'send failed'}" for i, ch, err in failed]
        return card("⏰ Scheduled Channel Posts", lines +
                    ["Hatao: /unschedule id"]), _kb([
            [_btn("Channel", "m:channel")] + _back_admin()])
    if page == "copyright":
        fwd = "forward" in locked_types(conn, chat_id)
        return card("© Copyright Protection", [
            f"{_tick(conn,chat_id,'copyright')} Copyright guard — piracy/torrent/magnet/episode-leak delete + strike + owner alert",
            f"{_tick(conn,chat_id,'mediaguard','off')} Media guard — duplicate media repost delete",
            f"{'🔒' if fwd else '🔓'} Forward lock — {'ON' if fwd else 'OFF'} (/lock forward)",
            "Report: message par reply karke /dmca reason (owner ko delete button jayega)",
            "Sach: pattern guard hai — 100% guarantee koi bot nahi de sakta, screenshot rokna Telegram par hai.",
            "Exempt domain: /allow example.com · Approved/admin exempt"]), _kb([
            [_btn(f"{_tick(conn,chat_id,'copyright')} Copyright guard", "m:togcr:copyright"),
             _btn(f"{_tick(conn,chat_id,'mediaguard','off')} Media guard", "m:togcr:mediaguard")],
            [_btn("Locks", "m:locks"), _btn("Channel", "m:channel")],
            _back_admin()])
    return main_menu_text(), main_keyboard()  # home / unknown page
PAGE_PARENT = {"helpcenter": "home", "about": "home",
    "owner": "home", "member": "home",
    "profile": "home", "rules": "helpcenter", "commands": "helpcenter",
    "protection": "helpcenter", "admin": "home", "addgroup": "home",
    "secure": "admin", "manage": "admin", "security": "admin",
    "settings": "admin", "locks": "admin", "members": "admin",
    "logs": "admin", "raid": "admin", "channel": "admin",
    "copyright": "admin", "scheduled": "channel", "notes": "manage",
    "filters": "manage", "approved": "manage", "blocklist": "manage",
    "disabled": "manage", "allowlist": "manage", "fed": "manage"}
def menu_page(page, conn, chat_id, user, is_admin_user=False):
    """Har page ke neeche Back (pichla page) + Cancel (menu band) button."""
    text, kb = _menu_page(page, conn, chat_id, user, is_admin_user)
    if page == "cancel":
        return text, kb
    rows = [list(r) for r in kb.get("inline_keyboard", [])]
    labels = [b.get("text", "") for r in rows for b in r]
    if any("✕ Cancel" in t for t in labels):
        return text, kb
    base = page.split(":")[0]
    parent = "owner" if base.startswith("owner") and base != "owner" else PAGE_PARENT.get(base, "home")
    if parent in ADMIN_PAGES and not is_admin_user:
        parent = "home"
    nav = []
    if not any(t.startswith("⬅️") for t in labels):
        nav.append(_btn("← Back", f"m:{parent}"))
    nav.append(_btn("✕ Cancel", "m:cancel"))
    rows.append(nav)
    return text, _kb(rows)
def register_bot_profile(api_func=None):
    """Set bot name/about/description + command menu in Telegram (startup par)."""
    global BOT_USERNAME
    api_func = api_func or api
    results = {}
    me = api_func("getMe")
    if me and me.get("ok"):
        BOT_USERNAME = (me.get("result") or {}).get("username", "") or BOT_USERNAME
    results["name"] = api_func("setMyName", name=BOT_NAME)
    results["description"] = api_func("setMyDescription", description=BOT_DESCRIPTION)
    results["short_description"] = api_func("setMyShortDescription",
                                            short_description=BOT_SHORT_DESCRIPTION)
    public = [{"command": c, "description": d} for c, d in EVERYONE_CMDS + ADMIN_CMDS]
    for scope in (None, {"type": "all_private_chats"}, {"type": "all_group_chats"},
                  {"type": "all_chat_administrators"}):
        kw = {"commands": public}
        if scope: kw["scope"] = scope
        results[f"commands:{scope['type'] if scope else 'default'}"] = api_func("setMyCommands", **kw)
    if OWNER_ID:  # owner commands alag, sirf owner ki chat mein dikhenge
        results["commands:owner"] = api_func("setMyCommands",
            commands=[{"command": c, "description": d} for c, d in COMMANDS],
            scope={"type": "chat", "chat_id": OWNER_ID})
    return results

pending_captcha = {}  # (chat_id,user_id) -> (answer, expiry_ts); DB me bhi save hota hai
def _captcha_save(conn, chat_id, uid, ans, expiry):
    pending_captcha[(chat_id, uid)] = (ans, expiry)
    try:
        conn.execute("INSERT OR REPLACE INTO pending_captcha VALUES(?,?,?,?)",
                     (chat_id, uid, int(ans), int(expiry))); conn.commit()
    except Exception:
        pass
def _captcha_clear(conn, chat_id, uid):
    pending_captcha.pop((chat_id, uid), None)
    try:
        conn.execute("DELETE FROM pending_captcha WHERE chat_id=? AND user_id=?",
                     (chat_id, uid)); conn.commit()
    except Exception:
        pass
def _captcha_load(conn):
    try:
        for chat_id, uid, ans, expiry in conn.execute(
                "SELECT chat_id,user_id,answer,expiry FROM pending_captcha"):
            pending_captcha[(chat_id, uid)] = (ans, expiry)
    except Exception:
        pass
def _raid_save(conn, chat_id):
    try:
        conn.execute("INSERT OR REPLACE INTO raid_state VALUES(?,?)",
                     (chat_id, int(raid_guard.raid_until.get(chat_id, 0)))); conn.commit()
    except Exception:
        pass
def _raid_load(conn):
    try:
        for chat_id, until_ts in conn.execute("SELECT chat_id,until_ts FROM raid_state"):
            if until_ts and until_ts > time.time():
                raid_guard.raid_until[chat_id] = until_ts
    except Exception:
        pass
_fsub_cooldown = {}  # (chat_id,user_id) -> last force-subscribe warning ts
flood = FloodGuard(); raid_guard = RaidGuard(); dup_guard = DuplicateGuard()

def sweep_captcha(conn, now=None):
    """Unverified after CAPTCHA_SECONDS: kick (can rejoin), audit + log."""
    now=now or time.time()
    _captcha_load(conn); _raid_load(conn)
    for (chat_id,uid),(ans,expiry) in list(pending_captcha.items()):
        if expiry<=now:
            _captcha_clear(conn,chat_id,uid)
            api("banChatMember",chat_id=chat_id,user_id=uid)
            api("unbanChatMember",chat_id=chat_id,user_id=uid,only_if_banned=True)
            upsert_member(conn,chat_id,{"id":uid},status="kicked-unverified")
            log_admin(f"Captcha timeout kick chat {chat_id} user {uid}",conn,chat_id,0,uid,"captcha-kick")

def sweep_scheduled(conn, now=None):
    """Due posts: low publish, medium owner review, high AI hold.

    Provider/AI failure never loses a post: it publishes through the existing
    retry path. An owner-approved held post is not AI-held a second time.
    """
    for post_id,chat_id,channel,text,review_status in due_scheduled(conn,now):
        if ai_security is not None and review_status != "approved" and \
                get_setting(conn,chat_id,"ai_guard","on")=="on":
            try:
                verdict = ai_security.assess(text)
            except Exception:
                verdict = None  # AI fail = post normal chalega, khoyega nahi
            if verdict and verdict["decision"] == "action":
                summary = ai_security.summary_line(verdict)
                set_scheduled_review(conn,post_id,"held",verdict["risk"],summary)
                log_admin(f"AI scheduled-post HELD #{post_id}: {summary}",
                          conn,chat_id,0,0,"ai-hold")
                if OWNER_ID:
                    send(OWNER_ID,
                         f"⛔ Scheduled post #{post_id} AI high-risk par HOLD hai.\n"
                         f"{summary}\nOwner approve kare tabhi publish hoga.",
                         reply=False, banner="alert",
                         reply_markup=_kb([
                           [_btn("✅ Approve + Publish",f"m:schedok:{post_id}"),
                            _btn("✕ Reject",f"m:schedno:{post_id}")],HOME_ROW]))
                continue
            if verdict and verdict["decision"] == "review":
                summary = ai_security.summary_line(verdict)
                set_scheduled_review(conn,post_id,"review",verdict["risk"],summary)
                log_admin(f"AI scheduled-post review #{post_id}: {summary}",
                          conn,chat_id,0,0,"ai-review")
                if OWNER_ID:
                    send(OWNER_ID,
                         f"⚠️ Scheduled post #{post_id} AI review: {summary}. "
                         "Medium risk hai, post publish ho raha hai.",
                         reply=False, banner="alert",
                         reply_markup=_kb([HOME_ROW]))
        ref=parse_channel_ref(channel)
        r=api("sendMessage",chat_id=ref,text=text,
              protect_content=get_setting(conn,chat_id,"protect","off")=="on")
        if _ok(r):
            conn.execute("UPDATE scheduled_posts SET done=1 WHERE id=?",(post_id,))
            conn.commit()
            log_admin(f"Scheduled post #{post_id} -> {channel} ok",
                      conn,chat_id,0,0,"schedule")
        else:
            row=conn.execute("SELECT attempts FROM scheduled_posts WHERE id=?",
                             (post_id,)).fetchone()
            attempts=(row[0] if row and row[0] else 0)+1
            if attempts>=3:
                # Final failure: record safe rakho, owner ko sirf ek baar batao.
                failed_at=int(now or time.time())
                conn.execute("UPDATE scheduled_posts SET done=1,attempts=?,"
                             "last_error=?,failed_at=? WHERE id=?",
                             (attempts,"send failed x3 (final)",failed_at,post_id))
                conn.commit()
                log_admin(f"Scheduled post #{post_id} -> {channel} FINAL FAIL "
                          f"attempt {attempts}/3", conn,chat_id,0,0,"schedule-fail")
                row=conn.execute("SELECT failure_notified FROM scheduled_posts "
                                 "WHERE id=?",(post_id,)).fetchone()
                if OWNER_ID and not (row and row[0]):
                    send(OWNER_ID,
                         f"❌ Scheduled post #{post_id} final fail ho gaya.\n"
                         f"Destination: {channel}\n"
                         "3 attempts ke baad bhi send nahi hua. Post record "
                         "database mein safe hai, dobara schedule kar sakte ho. "
                         "Channel mein bot admin hai ya nahi, check kar lo.",
                         reply=False, banner="alert",
                         reply_markup=_kb([HOME_ROW]))
                    conn.execute("UPDATE scheduled_posts SET failure_notified=1 "
                                 "WHERE id=?",(post_id,)); conn.commit()
            else:
                conn.execute("UPDATE scheduled_posts SET attempts=?,last_error=?,due=? WHERE id=?",
                             (attempts,"send failed",int(now or time.time())+300,post_id))
                conn.commit()
                log_admin(f"Scheduled post #{post_id} -> {channel} FAIL attempt {attempts}/3",
                          conn,chat_id,0,0,"schedule")

def daily_report_text(conn, now=None):
    """Owner daily summary: Amane akela owner, bots saara kaam karte hain."""
    now=int(now or time.time()); day=now-86400
    q=lambda sql,*a: conn.execute(sql,a).fetchone()[0]
    acts=conn.execute("SELECT action,COUNT(*) FROM audit WHERE ts>? "
                      "GROUP BY action ORDER BY COUNT(*) DESC LIMIT 6",(day,)).fetchall()
    lines=owner_stats_lines(conn)+[
      f"📅 Pichhle 24h actions: {', '.join(f'{a} {n}' for a,n in acts) or 'koi nahi'}",
      f"© Copyright blocks 24h: {q('SELECT COUNT(*) FROM audit WHERE ts>? AND detail LIKE ?',day,'%copyright%')}",
      f"😴 Inactive members (30 din se nahi dikhe): {q('SELECT COUNT(*) FROM members WHERE last_seen<? AND status=?',now-30*86400,'member')}",
      "Sab automation chal raha hai — welcome/captcha, guard, night/slow, "
      "scheduled posts, clean join/leave, backup. Manual override: /panel buttons."]
    return card("📋 Daily Owner Report — Sentinel", lines)
def sweep_daily_report(conn, now=None):
    """Roz subah 9 baje IST ke baad ek baar owner ko summary (auto)."""
    now=int(now or time.time())
    ist=time.gmtime(now+19800)
    if ist.tm_hour < 9 or not OWNER_ID: return False
    today=time.strftime("%Y-%m-%d",ist)
    if get_setting(conn,0,"daily_report_date","")==today: return False
    set_setting(conn,0,"daily_report_date",today)
    send(OWNER_ID,daily_report_text(conn,now),reply=False,
         reply_markup=_kb([[_btn("Owner Panel","m:owner")],HOME_ROW]),banner="owner")
    record_audit(conn,0,0,OWNER_ID,"daily-report","Daily owner summary bheja")
    return True
def sweep_zombie_cleanup(conn, now=None):
    """Weekly auto: recorded left/deleted members ke records saaf (bot admin chats)."""
    now=int(now or time.time())
    last=int(get_setting(conn,0,"zombie_sweep_ts","0") or 0)
    if not last:
        set_setting(conn,0,"zombie_sweep_ts",str(now)); return 0
    if now-last < 7*86400: return 0
    set_setting(conn,0,"zombie_sweep_ts",str(now))
    cleaned=0
    for ch in known_chats(conn,limit=50):
        if ch["type"] not in ("group","supergroup") or ch["bot_status"]!="administrator":
            continue
        rows=conn.execute("SELECT user_id FROM members WHERE chat_id=? AND status='member' "
                          "LIMIT 100",(ch["chat_id"],)).fetchall()
        for (member_id,) in rows:
            reason=zombie_reason({"user_id":member_id},
                api("getChatMember",chat_id=ch["chat_id"],user_id=member_id))
            if reason:
                if reason=="deleted account":
                    api("banChatMember",chat_id=ch["chat_id"],user_id=member_id)
                conn.execute("DELETE FROM members WHERE chat_id=? AND user_id=?",
                             (ch["chat_id"],member_id)); cleaned+=1
        conn.commit()
    if cleaned:
        record_audit(conn,0,0,0,"zombies-auto",f"Weekly zombie cleanup: {cleaned} records")
        if OWNER_ID:
            send(OWNER_ID,f"🧟 Weekly zombie cleanup: {cleaned} left/deleted records saaf ho gaye.",
                 reply=False,reply_markup=_kb([HOME_ROW]))
    return cleaned

def _handle(msg, conn, edited=False):
    chat = msg.get("chat", {}); chat_id = chat.get("id")
    user = msg.get("from", {}); uid = user.get("id")
    text = msg.get("text", "") or ""
    if not chat_id or not uid:
        return
    _REPLY_CTX.clear(); _REPLY_CTX.update(chat_id=chat_id, message_id=msg.get("message_id"))
    # member details: record everyone the bot sees
    if chat.get("type") in ("group","supergroup"):
        record_chat(conn, chat)
        upsert_member(conn, chat_id, user, count_msg=bool(text))
    # clean service messages (join/leave) agar admin ne on kiya ho
    if (msg.get("new_chat_members") or msg.get("left_chat_member")) \
            and get_setting(conn,chat_id,"clean","off")=="on":
        api("deleteMessage",chat_id=chat_id,message_id=msg.get("message_id"))
    # left member
    left=msg.get("left_chat_member")
    if left:
        upsert_member(conn, chat_id, left, status="left")
        if get_setting(conn,chat_id,"goodbye","off")=="on" and not left.get("is_bot"):
            send(chat_id, goodbye_text(conn,chat_id,left,chat), reply=False, no_buttons=True)
        log_admin(f"Member left chat {chat_id} user {left.get('id')}",conn,chat_id,uid,left.get("id"),"leave")
    # new members: raid guard + welcome + captcha (text-only until verified)
    for m in msg.get("new_chat_members", []) or []:
        if m.get("is_bot"):
            if uid != OWNER_ID and not is_admin(chat_id, uid):
                api("banChatMember",chat_id=chat_id,user_id=m["id"])
                log_admin(f"Unauthorised bot kicked chat {chat_id} bot {m['id']} added by {uid}",conn,chat_id,uid,m["id"],"bot-kick")
            continue
        if is_gbanned(conn, m["id"]):  # global ban list: join par hi block
            api("banChatMember",chat_id=chat_id,user_id=m["id"])
            log_admin(f"Gban join block chat {chat_id} user {m['id']}",conn,chat_id,0,m["id"],"gban")
            continue
        if is_fed_banned(conn, chat_id, m["id"]):  # federation ban: linked group mein block
            api("banChatMember",chat_id=chat_id,user_id=m["id"])
            log_admin(f"Fedban join block chat {chat_id} user {m['id']}",conn,chat_id,0,m["id"],"fban")
            continue
        upsert_member(conn, chat_id, m, joined=True, status="member", verified=False)
        level,count=raid_guard.record_join(chat_id)
        if level=="warn":
            log_admin(f"⚠️ Raid warning chat {chat_id}: {count} joins/{RAID_WINDOW}s",conn,chat_id,0,m["id"],"raid-warn")
            if OWNER_ID: send(OWNER_ID,f"⚠️ Sentinel raid warning: chat {chat_id}, {count} joins in {RAID_WINDOW}s.",no_buttons=True,raw=True)
        if level=="raid":
            _raid_save(conn,chat_id)
            log_admin(f"🚨 RAID MODE chat {chat_id}: {count} joins/{RAID_WINDOW}s, {RAID_MODE_SECONDS}s",conn,chat_id,0,m["id"],"raid-mode")
            if OWNER_ID: send(OWNER_ID,f"🚨 RAID MODE ON chat {chat_id} ({count} joins/{RAID_WINDOW}s). Naye member text-only + captcha.",no_buttons=True,raw=True)
            send(chat_id,"🚨 Raid protection ON hai. Naye members ko verify karna hoga.")
        if is_approved(conn,chat_id,m["id"]):
            # approved member: captcha nahi, seedha verified (raid mein bhi)
            upsert_member(conn,chat_id,m,verified=True)
            if get_setting(conn,chat_id,"welcome")=="on":
                send_banner(chat_id, welcome_text(conn,chat_id,m,chat), reply_markup=_kb([[_btn("Rules","m:rules"),_btn("☰ Help Center","m:helpcenter")],HOME_ROW]))
        elif get_setting(conn,chat_id,"captcha")=="on" or raid_guard.in_raid(chat_id):
            a, b, ans = captcha()
            _captcha_save(conn, chat_id, m["id"], ans, time.time()+CAPTCHA_SECONDS)
            wtext=welcome_text(conn,chat_id,m,chat)
            verify_kb=_kb([[_btn("Main human hoon", f"m:verify:{m['id']}")],[_btn("Rules","m:rules")]])
            if get_setting(conn,chat_id,"welcome")=="on":
                send_banner(chat_id, wtext +
                     f"\nVerify: button dabao ya {a} + {b} = ? likho ({CAPTCHA_SECONDS//60} min, warna kick)",
                     reply_markup=verify_kb)
            else:
                send(chat_id, f"Verify: button dabao ya {a} + {b} = ? likho ({CAPTCHA_SECONDS//60} min, warna kick)",
                     reply_markup=verify_kb)
            api("restrictChatMember", chat_id=chat_id, user_id=m["id"], permissions=TEXT_ONLY)
        else:
            upsert_member(conn,chat_id,m,verified=True)
            if get_setting(conn,chat_id,"welcome")=="on":
                send_banner(chat_id, welcome_text(conn,chat_id,m,chat), reply_markup=_kb([[_btn("Rules","m:rules"),_btn("☰ Help Center","m:helpcenter")],HOME_ROW]))
    if (chat_id, uid) in pending_captcha and text.strip().isdigit():
        ans,expiry=pending_captcha[(chat_id, uid)]
        if int(text.strip()) != ans and time.time()<=expiry:
            send(chat_id, "❌ Galat jawab, dobara try karo — ya ✅ button dabao.")
            return
        _captcha_clear(conn,chat_id, uid)
        if int(text.strip()) == ans and time.time()<=expiry:
            upsert_member(conn,chat_id,user,verified=True)
            api("restrictChatMember",chat_id=chat_id,user_id=uid,permissions=FULL_PERMS)
            send(chat_id, f"✅ Verified — verification complete, {user.get('first_name','')}! Entry officially approved — group mein swagat hai.")
            log_admin(f"Verified chat {chat_id} user {uid}",conn,chat_id,uid,uid,"verified")
            return
    # content locks (non-admin, groups): locked type = delete
    if chat.get("type") in ("group","supergroup") and uid != OWNER_ID and not msg.get("new_chat_members"):
        kind=message_lock_kind(msg)
        if kind and kind in locked_types(conn,chat_id) and not is_admin(chat_id,uid) \
                and not is_approved(conn,chat_id,uid):
            api("deleteMessage",chat_id=chat_id,message_id=msg.get("message_id"))
            log_admin(f"Lock {kind} delete chat {chat_id} user {uid}",conn,chat_id,0,uid,"lock")
            send(chat_id,f"🔒 {LOCK_TYPES.get(kind,kind)} is group mein locked hai.",reply=False)
            return
    # media record sabka (admin ka post bhi repost pehchan mein aaye)
    _media_dup=False
    if chat.get("type") in ("group","supergroup") and not msg.get("new_chat_members"):
        _fid=media_unique_id(msg)
        if _fid:
            _media_dup=record_media(conn,chat_id,_fid,uid,msg.get("message_id"))
    # copyright guard + media repost guard + force-subscribe (media/caption par bhi,
    # command par nahi; admin/approved/owner exempt)
    if chat.get("type") in ("group","supergroup") and uid != OWNER_ID \
            and not msg.get("new_chat_members") and not text.startswith("/") \
            and not is_approved(conn,chat_id,uid) and not is_admin(chat_id,uid):
        if get_setting(conn,chat_id,"copyright","on")=="on":
            creason=copyright_reason_msg(msg, allowed_domains(conn,chat_id))
            if creason:
                api("deleteMessage",chat_id=chat_id,message_id=msg.get("message_id"))
                guard_strike(conn,chat_id,user,f"copyright ({creason})")
                if OWNER_ID:
                    send(OWNER_ID,f"© Copyright block: chat {chat_id}, user {uid}, "
                         f"reason {creason}. Message delete + strike ho gaya.",
                         reply=False,reply_markup=_kb([HOME_ROW]))
                return
        if _media_dup and get_setting(conn,chat_id,"mediaguard","off")=="on":
            api("deleteMessage",chat_id=chat_id,message_id=msg.get("message_id"))
            log_admin(f"Duplicate media delete chat {chat_id} user {uid}",conn,chat_id,0,uid,"mediaguard")
            send(chat_id,"© Ye media pehle post ho chuka hai — repost delete kar diya.",reply=False)
            return
        if get_setting(conn,chat_id,"fsub","off")=="on":
            ref=channel_ref(conn,chat_id)
            if ref and is_channel_member_result(
                    api("getChatMember",chat_id=ref,user_id=uid)) is False:
                api("deleteMessage",chat_id=chat_id,message_id=msg.get("message_id"))
                key=(chat_id,uid)
                if time.time()-_fsub_cooldown.get(key,0) >= 60:
                    _fsub_cooldown[key]=time.time()
                    url=channel_join_url(ref)
                    kb=_kb([[ {"text":"Channel Join Karo","url":url} ]] + [HOME_ROW]) if url else _kb([HOME_ROW])
                    send(chat_id,f"📢 {user.get('first_name','')}, pehle channel join karo "
                                 f"({ref}), phir yahan chat kar sakte ho.",reply=False,reply_markup=kb)
                log_admin(f"Force-subscribe block chat {chat_id} user {uid}",conn,chat_id,0,uid,"fsub")
                return
    if not text:
        return
    raw_cmd = text.split()[0] if text.startswith("/") else ""
    cmd = raw_cmd.split("@")[0].lower()
    mention = raw_cmd.split("@", 1)[1].lower() if "@" in raw_cmd else ""
    if mention and BOT_USERNAME and mention != BOT_USERNAME.lower():
        return  # dusre bot ka command hai
    if edited and cmd:
        return  # edited message par command dobara nahi chalega
    args = text.split()[1:]
    reply = msg.get("reply_to_message", {})
    target = (reply.get("from") or {}).get("id")
    if cmd and chat.get("type") in ("group","supergroup") and uid != OWNER_ID \
            and cmd[1:] in disabled_cmds(conn,chat_id) and not is_admin(chat_id,uid):
        send(chat_id, f"🚫 {cmd} is group mein admin ne disabled kiya hai.")
        return

    if cmd == "/start":
        if chat.get("type") == "private":
            send(chat_id, "<b>🛡️ Sentinel online hai.</b>\n"
                 "Group/channel security aur management — bina drama, full control.\n\n"
                 + main_menu_text(), reply_markup=main_keyboard())
        else:
            send(chat_id, "<b>🛡️ Sentinel duty par hai.</b> Security active, group safe.\n\n"
                 + main_menu_text(), reply_markup=main_keyboard())
    elif cmd == "/secure":
        if chat.get("type") not in ("group","supergroup") or not (uid==OWNER_ID or is_admin(chat_id,uid)):
            send(chat_id,"Admin only (group mein chalao, ya PM /connect ke baad).")
        else:
            lines=apply_secure_preset(conn,chat_id,uid)
            send(chat_id,card("🛡️ Secure All ON Ho Gaya",lines),
                 reply_markup=_kb([[_btn("Settings","m:settings"),
                                    _btn("⬢ Security","m:security")],HOME_ROW]))
    elif cmd == "/rules":
        send(chat_id, rules_text(conn,chat_id)[:900], reply_markup=back_keyboard())
    elif cmd in ("/help", "/menu"):
        send(chat_id, main_menu_text(), reply_markup=main_keyboard())
    elif cmd == "/ping":
        send(chat_id, card("🏓 Pong", ["Sentinel online hai. 🛡️"]))
    elif cmd == "/commands":
        send(chat_id, commands_text(is_owner=uid == OWNER_ID),
             reply_markup=back_keyboard())
    elif cmd in ("/about", "/info"):
        kb = menu_page("about", conn, chat_id, user)[1]
        if not _ok(send_photo(chat_id, logo_photo(), about_text(), reply_markup=kb, parse_mode="HTML")):
            send(chat_id, about_text(), reply_markup=kb)
    elif cmd == "/id":
        t = reply.get("from") or user
        send_profile_photo(chat_id, t.get("id"),
                           id_text(chat_id, t.get("id"), t.get("username", "")),
                           reply_markup=member_keyboard(t.get("id"),
                               chat.get("type") in ("group","supergroup") and is_admin(chat_id, uid)))
    elif cmd == "/admins":
        r = api("getChatAdministrators", chat_id=chat_id)
        admins = [a.get("user", {}) for a in ((r or {}).get("result") or [])]
        send(chat_id, card("🛡️ Admins",
             [f"• {a.get('first_name','shinobi')}" + (f" @{a['username']}" if a.get("username") else "")
              for a in admins] or ["Admin list nahi mili (group mein try karo)."]),
             reply_markup=_kb([[_btn("⬢ Group Admin", "m:admin")] + HOME_ROW]))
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
                send(OWNER_ID, f"🚨 Sentinel report: chat {chat_id}, target {target}, by {uid} — {reason}",
                     reply=False, reply_markup=member_keyboard(target,True,chat_id))
    elif cmd == "/dmca":
        if not target or not reply.get("message_id"):
            send(chat_id, "© Copyright report ke liye us message par reply karke /dmca reason likho.")
        else:
            reason = " ".join(args) or "copyrighted content"
            rid = add_copyright_report(conn, chat_id, uid, target, reply["message_id"], reason)
            send(chat_id, f"© Copyright report #{rid} admin ko bhej di. Dhanyavaad!")
            log_admin(f"© DMCA report #{rid} chat {chat_id}: user {target} by {uid} — {reason}",
                      conn,chat_id,uid,target,"dmca")
            if OWNER_ID:
                send(OWNER_ID, f"© Copyright report #{rid}: chat {chat_id}, message {reply['message_id']}, "
                               f"target {target}, by {uid} — {reason}", reply=False,
                     reply_markup=_kb([[_btn("Message Delete Karo",
                                             f"m:dmdel:{chat_id}:{reply['message_id']}")], HOME_ROW]))
    elif cmd in ("/member","/whois"):
        send_profile_photo(chat_id, target or uid, member_text(conn,chat_id,target or uid),
                           reply_markup=member_keyboard(target or uid,
                               chat.get("type") in ("group","supergroup") and is_admin(chat_id, uid)))
    elif cmd == "/panel":
        if uid != OWNER_ID:
            send(chat_id, "Owner only.")
        else:
            t, kb = menu_page("owner", conn, chat_id, user, is_admin_user=True)
            send(chat_id, t, reply_markup=kb, banner="owner")
    elif cmd == "/dailyreport":
        if uid != OWNER_ID:
            send(chat_id, "Owner only.")
        else:
            send(chat_id, daily_report_text(conn), banner="owner",
                 reply_markup=_kb([[_btn("Owner Panel","m:owner")],HOME_ROW]))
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
    elif cmd in ("/gban","/ungban","/gbans"):
        if uid != OWNER_ID:
            send(chat_id,"Owner only.")
        elif cmd=="/gbans":
            rows=conn.execute("SELECT user_id,reason FROM gbans ORDER BY ts DESC LIMIT 15").fetchall()
            send(chat_id, card("⛔ Global Bans",
                 [f"• `{u}` {r}" for u,r in rows] or ["List khaali hai."]))
        elif not target:
            send(chat_id,"Target ke message par reply karke command do.")
        elif cmd=="/gban":
            add_gban(conn,target," ".join(args))
            api("banChatMember",chat_id=chat_id,user_id=target)
            log_admin(f"Gban user {target} by {uid}",conn,chat_id,uid,target,"gban")
            send(chat_id,"⛔ Global ban lag gaya — har group mein block.")
        else:
            remove_gban(conn,target)
            send(chat_id,"✅ Global ban hat gaya.")
    elif cmd in ("/setchannel","/channel","/channelstats","/post","/schedule",
                 "/scheduled","/unschedule","/fsub","/protect","/copyright","/mediaguard"):
        if chat.get("type")=="private" or not is_admin(chat_id,uid):
            send(chat_id,"Admin only (group mein, ya PM /connect ke baad)."); return
        ref=channel_ref(conn,chat_id)
        val=(args[0].lower() if args else "")
        def need_channel():
            if ref: return True
            send(chat_id,"📢 Pehle channel jodo: /setchannel @username (bot ko channel admin banao).")
            return False
        def do_post(post_text):
            if not need_channel(): return
            protect=get_setting(conn,chat_id,"protect","off")=="on"
            if reply.get("message_id") and not post_text:
                r=api("copyMessage",chat_id=ref,from_chat_id=chat_id,
                      message_id=reply["message_id"],protect_content=protect)
            elif reply.get("message_id"):
                r=api("copyMessage",chat_id=ref,from_chat_id=chat_id,
                      message_id=reply["message_id"],caption=post_text[:1024],
                      protect_content=protect)
            elif post_text:
                r=api("sendMessage",chat_id=ref,text=post_text,protect_content=protect)
            else:
                send(chat_id,"Use: /post text  (ya media message par reply karke /post)"); return
            if _ok(r):
                log_admin(f"Channel post -> {ref} by {uid}",conn,chat_id,uid,0,"post")
                send(chat_id,f"📢 Channel ({ref}) par post ho gaya."
                     + (" © Protected hai (forward/save band)." if protect else ""))
            else:
                send(chat_id,"❌ Post fail — bot channel mein admin hai? /setchannel sahi hai?")
        if cmd=="/setchannel":
            new_ref=parse_channel_ref(args[0]) if args else ""
            if new_ref=="":
                send(chat_id,"Use: /setchannel @username  ya  /setchannel -1001234567890")
            else:
                set_setting(conn,chat_id,"channel",str(new_ref))
                log_admin(f"Channel set {new_ref} chat {chat_id} by {uid}",conn,chat_id,uid,0,"channel")
                text,kb=menu_page("channel",conn,chat_id,user,is_admin_user=True)
                send(chat_id,text,reply_markup=kb)
        elif cmd=="/post":
            do_post(" ".join(args))
        elif cmd=="/channel" and val=="post":
            do_post(" ".join(args[1:]))
        elif cmd in ("/channel","/channelstats"):
            if not need_channel(): return
            info=((api("getChat",chat_id=ref) or {}).get("result") or {})
            count=((api("getChatMemberCount",chat_id=ref) or {}).get("result"))
            title=info.get("title") or str(ref)
            uname=info.get("username")
            send(chat_id,card("📢 Channel Info",[
                f"{title}" + (f" (@{uname})" if uname else f" ({ref})"),
                f"Members: {count if isinstance(count,int) else 'nahi mila (bot ko channel admin banao)'}",
                f"Force-subscribe: {get_setting(conn,chat_id,'fsub','off')}"
                f" · Post protection: {get_setting(conn,chat_id,'protect','off')}",
                f"Scheduled pending: {len(scheduled_list(conn,chat_id))}"]),
                reply_markup=_kb([[_btn("Channel Panel","m:channel"),
                                   _btn("◷ Scheduled","m:scheduled")],HOME_ROW]))
        elif cmd=="/schedule":
            if not need_channel(): return
            due=parse_schedule_when(args[0]) if args else 0
            post_text=" ".join(args[1:]) or (reply.get("text") or "")
            if not due or not post_text:
                send(chat_id,"Use: /schedule 2h post text  ya  /schedule 18:30 post text (IST)")
            else:
                pid=add_scheduled(conn,chat_id,ref,post_text,due,uid)
                log_admin(f"Scheduled #{pid} -> {ref} due {due} by {uid}",conn,chat_id,uid,0,"schedule")
                send(chat_id,f"⏰ Scheduled post #{pid} — "
                     f"{time.strftime('%d %b %H:%M UTC',time.gmtime(due))} par {ref} mein jayega. "
                     "List: /scheduled · Hatao: /unschedule "+str(pid))
        elif cmd=="/scheduled":
            text,kb=menu_page("scheduled",conn,chat_id,user,is_admin_user=True)
            send(chat_id,text,reply_markup=kb)
        elif cmd=="/unschedule":
            pid=int(args[0]) if args and args[0].isdigit() else 0
            send(chat_id,f"⏰ Scheduled post #{pid} hat gaya." if pid and unschedule(conn,chat_id,pid)
                 else "Use: /unschedule id  (id /scheduled se dekho)")
        else:  # fsub / protect / copyright / mediaguard on|off
            key=cmd[1:]
            if val in ("on","off"):
                if key=="fsub" and val=="on" and not ref:
                    send(chat_id,"📢 Pehle channel jodo: /setchannel @username, phir /fsub on"); return
                set_setting(conn,chat_id,key,val)
                log_admin(f"{key}={val} chat {chat_id} by {uid}",conn,chat_id,uid,0,"setting")
            page="channel" if key in ("fsub","protect") else "copyright"
            text,kb=menu_page(page,conn,chat_id,user,is_admin_user=True)
            send(chat_id,text,reply_markup=kb)
    elif cmd in ("/night","/slow","/clean","/allow","/unallow","/allowlist"):
        if chat.get("type")=="private" or not is_admin(chat_id,uid):
            send(chat_id,"Admin only (group mein)."); return
        val=(args[0].lower() if args else "")
        if cmd=="/night":
            if val=="off": set_setting(conn,chat_id,"night","off")
            elif re.fullmatch(r"\d{1,2}-\d{1,2}",val):
                set_setting(conn,chat_id,"night","on"); set_setting(conn,chat_id,"night_hours",val)
            text,kb=menu_page("security",conn,chat_id,user,is_admin_user=True)
            send(chat_id,text,reply_markup=kb)
        elif cmd=="/slow":
            secs=0 if val=="off" else (int(val) if val.isdigit() else -1)
            if secs>=0: set_setting(conn,chat_id,"slow",str(secs))
            text,kb=menu_page("security",conn,chat_id,user,is_admin_user=True)
            send(chat_id,text,reply_markup=kb)
        elif cmd=="/clean":
            if val in ("on","off"): set_setting(conn,chat_id,"clean",val)
            text,kb=menu_page("security",conn,chat_id,user,is_admin_user=True)
            send(chat_id,text,reply_markup=kb)
        elif cmd=="/allowlist":
            doms=allowed_domains(conn,chat_id)
            send(chat_id,card("✅ Allowlist",["• "+d for d in doms] or ["Khaali hai. /allow youtube.com"]))
        else:
            d=allow_domain(conn,chat_id,val,on=(cmd=="/allow")) if val else ""
            send(chat_id,f"✅ {d} {'allow ho gaya' if cmd=='/allow' else 'hat gaya'}."
                 if d else f"Use: {cmd} youtube.com")
    elif cmd in ("/notes","/get","/filters","/locks","/locktypes"):
        if cmd in ("/notes","/filters","/locks","/locktypes"):
            page={"notes":"notes","filters":"filters"}.get(cmd[1:], "locks")
            adm=chat.get("type") in ("group","supergroup") and is_admin(chat_id,uid)
            text,kb=menu_page(page,conn,chat_id,user,is_admin_user=adm)
            if cmd=="/locktypes" and not adm:
                text=card("🔒 Lock types", ["• /lock "+k+" — "+v for k,v in LOCK_TYPES.items()])
            send(chat_id, text, reply_markup=kb)
        elif cmd=="/get":
            note=get_note(conn,chat_id,args[0]) if args else None
            send(chat_id, note or "Note nahi mila. /notes dekho.", raw=bool(note),
                 reply_markup=_kb([[_btn("Notes","m:notes")]+HOME_ROW]))
    elif cmd in ("/save","/clearnote","/filter","/stop","/lock","/unlock","/setrules",
                 "/welcome","/setwelcome","/goodbye","/setgoodbye"):
        if chat.get("type")=="private" or not is_admin(chat_id,uid):
            send(chat_id,"Admin only (group mein)."); return
        body=" ".join(args)
        if cmd=="/save":
            note_text=" ".join(args[1:]) or (reply.get("text") or "")
            if not args or not note_text: send(chat_id,"Use: /save naam text  (ya message par reply karke /save naam)")
            else:
                save_note(conn,chat_id,args[0],note_text)
                send(chat_id,f"📝 Note #{args[0].lower()} save ho gaya.")
        elif cmd=="/clearnote":
            if args:
                conn.execute("DELETE FROM notes WHERE chat_id=? AND name=?",(chat_id,args[0].lower())); conn.commit()
            send(chat_id,"📝 Note delete ho gaya." if args else "Use: /clearnote naam")
        elif cmd=="/filter":
            if len(args)<2: send(chat_id,"Use: /filter word reply text")
            else:
                save_filter(conn,chat_id,args[0]," ".join(args[1:]))
                send(chat_id,f"🔎 Filter '{args[0].lower()}' set — word aate hi auto-reply dunga.")
        elif cmd=="/stop":
            if args:
                conn.execute("DELETE FROM filters WHERE chat_id=? AND keyword=?",(chat_id,args[0].lower())); conn.commit()
            send(chat_id,"🔎 Filter hata diya." if args else "Use: /stop word")
        elif cmd in ("/lock","/unlock"):
            kind=(args[0].lower() if args else "")
            if kind not in LOCK_TYPES:
                send(chat_id,"Use: /lock sticker  — types ke liye /locktypes")
            else:
                cur=set_lock(conn,chat_id,kind,cmd=="/lock")
                log_admin(f"{cmd} {kind} chat {chat_id} by {uid}",conn,chat_id,uid,0,cmd)
                text,kb=menu_page("locks",conn,chat_id,user,is_admin_user=True)
                send(chat_id,text,reply_markup=kb)
        elif cmd=="/setrules":
            rules=body or (reply.get("text") or "")
            if not rules: send(chat_id,"Use: /setrules apne rules likho")
            else:
                set_setting(conn,chat_id,"rules",rules)
                send(chat_id,"📜 Rules set ho gaye. /rules se dekho.")
        elif cmd in ("/welcome","/goodbye"):
            key=cmd[1:]; val=(args[0].lower() if args else "")
            if val in ("on","off"): set_setting(conn,chat_id,key,val)
            send(chat_id,f"{'👋 Welcome' if key=='welcome' else '👋 Goodbye'}: {get_setting(conn,chat_id,key,'on' if key=='welcome' else 'off')}")
        elif cmd in ("/setwelcome","/setgoodbye"):
            key="welcome_text" if cmd=="/setwelcome" else "goodbye_text"
            if not body: send(chat_id,f"Use: {cmd} message  ({{name}} {{username}} {{chat}} chalega)")
            else:
                set_setting(conn,chat_id,key,body)
                send(chat_id,"👋 Message set ho gaya.")
    elif cmd in ("/members","/logs","/raidmode","/settings","/antilink","/captcha"):
        if chat.get("type")=="private" or not is_admin(chat_id,uid):
            send(chat_id,"Admin only (group mein)."); return
        if cmd in ("/members","/logs","/raidmode","/settings"):
            if cmd=="/raidmode":
                mode=(args[0].lower() if args else "status")
                if mode in ("on","off"):
                    raid_guard.set_raid(chat_id,mode=="on"); _raid_save(conn,chat_id)
                    log_admin(f"Raid mode {mode} chat {chat_id} by {uid}",conn,chat_id,uid,0,"raidmode")
            page={"/members":"members","/logs":"logs","/raidmode":"raid","/settings":"settings"}[cmd]
            text,kb=menu_page(page,conn,chat_id,user,is_admin_user=True)
            send(chat_id,text,reply_markup=kb)
        else:
            key="antilink" if cmd=="/antilink" else "captcha"
            val=(args[0].lower() if args else "")
            if val in ("on","off"):
                set_setting(conn,chat_id,key,val)
                log_admin(f"{key}={val} chat {chat_id} by {uid}",conn,chat_id,uid,0,"setting")
            text,kb=menu_page("security",conn,chat_id,user,is_admin_user=True)
            send(chat_id,text,reply_markup=kb)
    elif cmd in ("/warn", "/unwarn", "/mute", "/tmute", "/unmute", "/ban", "/tban", "/kick", "/unban", "/purge"):
        if chat.get("type") == "private" or not is_admin(chat_id, uid):
            send(chat_id, "Admin only (group mein)."); return
        if cmd == "/purge":
            if reply.get("message_id"):
                start=max(reply["message_id"], msg["message_id"]-99)  # ek baar mein max 100
                for mid in range(start, msg["message_id"] + 1):
                    api("deleteMessage", chat_id=chat_id, message_id=mid)
            return
        if not target:
            send(chat_id, "Target ke message par reply karke command do."); return
        if cmd == "/warn":
            c = add_warn(conn, chat_id, target, 1)
            send(chat_id, f"⚠️ Warn {c}/3", reply_markup=member_keyboard(target,True))
            if c >= 3:
                api("restrictChatMember", chat_id=chat_id, user_id=target,
                    permissions={"can_send_messages": False}, until_date=int(time.time()) + 3600)
                send(chat_id, "3 warn — 1 ghanta mute.")
        elif cmd == "/unwarn":
            send(chat_id, f"Warn ab {add_warn(conn, chat_id, target, -1)}/3", reply_markup=member_keyboard(target,True))
        elif cmd == "/mute":
            api("restrictChatMember", chat_id=chat_id, user_id=target, permissions={"can_send_messages": False})
            send(chat_id, "🔇 Muted.", reply_markup=member_keyboard(target,True))
        elif cmd == "/tmute":
            secs=parse_duration(args[0]) if args else 0
            if not secs: send(chat_id,"Use: reply + /tmute 2h  (10m, 2h, 3d, 1w)")
            else:
                api("restrictChatMember",chat_id=chat_id,user_id=target,
                    permissions={"can_send_messages":False},until_date=int(time.time())+secs)
                send(chat_id,f"🔇 {format_duration(secs)} ke liye muted.")
        elif cmd == "/tban":
            secs=parse_duration(args[0]) if args else 0
            if not secs: send(chat_id,"Use: reply + /tban 3d  (10m, 2h, 3d, 1w)")
            else:
                api("banChatMember",chat_id=chat_id,user_id=target,until_date=int(time.time())+secs)
                send(chat_id,f"⛔ {format_duration(secs)} ke liye banned.")
        elif cmd == "/unmute":
            api("restrictChatMember", chat_id=chat_id, user_id=target,
                permissions=FULL_PERMS)
            send(chat_id, "🔊 Unmuted.", reply_markup=member_keyboard(target,True))
        elif cmd == "/ban":
            api("banChatMember", chat_id=chat_id, user_id=target); send(chat_id, "⛔ Banned.", reply_markup=member_keyboard(target,True))
        elif cmd == "/kick":
            api("banChatMember", chat_id=chat_id, user_id=target)
            api("unbanChatMember", chat_id=chat_id, user_id=target, only_if_banned=True)
            send(chat_id, "👢 Kicked.", reply_markup=member_keyboard(target,True))
        elif cmd == "/unban":
            api("unbanChatMember", chat_id=chat_id, user_id=target, only_if_banned=True)
            send(chat_id, "✅ Unbanned.", reply_markup=member_keyboard(target,True))
        log_admin(f"{cmd} chat {chat_id} target {target} by {uid}",conn,chat_id,uid,target,cmd)
    elif cmd == "/stats":
        send(chat_id, stats_text(conn, chat_id, uid,
                                 is_group=chat.get("type") in ("group","supergroup")))
    elif cmd == "/appeal":
        if not args:
            send(chat_id, "Use: /appeal reason likho (bot DM mein bhejna best hai).")
        else:
            aid = add_appeal(conn, chat_id, uid, " ".join(args)[:500])
            send(chat_id, f"📨 Appeal #{aid} owner ko bhej di. Faisla owner ka hoga.")
            log_admin(f"Appeal #{aid} chat {chat_id} user {uid}", conn, chat_id, uid, uid, "appeal")
            if OWNER_ID:
                send(OWNER_ID, f"📨 Ban appeal #{aid}: user {uid}, chat {chat_id}\n{' '.join(args)[:500]}")
    elif cmd == "/appeals":
        if uid != OWNER_ID:
            send(chat_id, "Owner only.")
        elif args[:1] == ["done"] and len(args) > 1 and args[1].isdigit():
            conn.execute("UPDATE appeals SET status='done' WHERE id=?", (int(args[1]),)); conn.commit()
            send(chat_id, f"📨 Appeal #{args[1]} done mark ho gayi.")
        else:
            rows = pending_appeals(conn)
            send(chat_id, card("📨 Pending Appeals",
                 [f"#{i} user `{u}` chat {c} — {r}" for i, c, u, r in rows]
                 or ["Koi pending appeal nahi."]))
    elif cmd in ("/connect", "/disconnect"):
        if cmd == "/disconnect":
            clear_connection(conn, uid)
            send(chat_id, "🔌 PM connection hat gaya.")
        elif chat.get("type") in ("group", "supergroup"):
            send(chat_id, f"🔌 PM mein mujhe bhejo: /connect {chat_id}\n"
                          "Phir admin commands PM se is group par chalenge.")
        elif args and args[0].lstrip("-").isdigit():
            target_chat = int(args[0])
            if uid == OWNER_ID or is_admin(target_chat, uid):
                set_connection(conn, uid, target_chat)
                send(chat_id, f"🔌 Connected: group {target_chat}. Ab PM se /settings, "
                              "/members, /lock sticker jaise admin commands chalenge. "
                              "Hataane ke liye /disconnect.")
            else:
                send(chat_id, "❌ Tum us group ke admin nahi ho (ya bot wahan admin nahi hai).")
        else:
            cur = get_connection(conn, uid)
            send(chat_id, f"🔌 Connected group: {cur}" if cur else
                 "Use: group mein /connect likho, wahan se chat ID milega, phir PM mein /connect chat_id.")
    elif cmd in ("/newfed", "/joinfed", "/leavefed", "/fedinfo", "/fban", "/unfban", "/fbans"):
        fed = chat_federation(conn, chat_id) if chat.get("type") in ("group","supergroup") else None
        tgt = target or (int(args[0]) if args and args[0].lstrip("-").isdigit() else None)
        rest = args if target else args[1:]
        if cmd == "/newfed":
            if chat.get("type") in ("group","supergroup") and not is_admin(chat_id, uid):
                send(chat_id, "Admin only (group mein)."); return
            fed_id = create_federation(conn, " ".join(args)[:60], uid)
            if chat.get("type") in ("group","supergroup"):
                join_federation(conn, fed_id, chat_id)
            send(chat_id, card("🌐 Federation ban gayi", [
                f"Naam: {' '.join(args) or 'Sentinel Federation'}",
                f"Fed ID: `{fed_id}`",
                "Dusre group ke admin: /joinfed " + fed_id,
                "Fed ban sab linked groups mein lagega: /fban (reply/id)"]))
            log_admin(f"New federation {fed_id} by {uid}", conn, chat_id, uid, 0, "newfed")
        elif cmd == "/fedinfo":
            info = federation(conn, args[0]) if args else fed
            if not info:
                send(chat_id, "Federation nahi mili. /newfed naam ya /joinfed fed_id use karo.")
            else:
                send(chat_id, card("🌐 Federation", [
                    f"{info['name']} (`{info['fed_id']}`)",
                    f"Owner: `{info['owner_id']}` · Linked groups: {len(fed_chats(conn, info['fed_id']))}",
                    f"Fed bans: {len(fed_bans(conn, info['fed_id']))}"]))
        elif chat.get("type") == "private" or not is_admin(chat_id, uid):
            send(chat_id, "Admin only (group mein, ya PM /connect ke baad)."); return
        elif cmd == "/joinfed":
            if args and join_federation(conn, args[0], chat_id):
                info = federation(conn, args[0])
                send(chat_id, f"🌐 Group federation '{info['name']}' ({info['fed_id']}) se jud gaya. "
                              "Fed-banned log yahan join nahi kar payenge.")
                log_admin(f"Join federation {info['fed_id']} chat {chat_id} by {uid}",
                          conn, chat_id, uid, 0, "joinfed")
            else:
                send(chat_id, "Use: /joinfed fed_id (sahi ID do).")
        elif cmd == "/leavefed":
            send(chat_id, "🌐 Federation chhod di." if leave_federation(conn, chat_id)
                 else "Ye group kisi federation mein nahi hai.")
        elif not fed:
            send(chat_id, "Ye group kisi federation mein nahi hai. /newfed ya /joinfed fed_id.")
        elif cmd == "/fbans":
            rows = fed_bans(conn, fed["fed_id"])
            send(chat_id, card(f"🌐 Fed Bans — {fed['name']}",
                 [f"• `{u}` {r}" for u, r in rows] or ["List khaali hai."]))
        elif not tgt:
            send(chat_id, "Target ke message par reply karo ya user ID do.")
        elif cmd == "/fban":
            fed_ban(conn, fed["fed_id"], tgt, " ".join(rest), uid)
            for c in fed_chats(conn, fed["fed_id"]):
                api("banChatMember", chat_id=c, user_id=tgt)
            log_admin(f"Fban user {tgt} fed {fed['fed_id']} by {uid}", conn, chat_id, uid, tgt, "fban")
            send(chat_id, f"🌐⛔ Fed ban lag gaya — {len(fed_chats(conn, fed['fed_id']))} linked groups mein block.")
        else:
            fed_unban(conn, fed["fed_id"], tgt)
            for c in fed_chats(conn, fed["fed_id"]):
                api("unbanChatMember", chat_id=c, user_id=tgt, only_if_banned=True)
            send(chat_id, "🌐✅ Fed ban hat gaya, sab linked groups mein unban.")
    elif cmd in ("/approve","/unapprove","/approved","/pin","/unpin","/pinned","/promote",
                 "/demote","/title","/zombies","/blockword","/unblockword","/blocklist",
                 "/blockaction","/disable","/enable","/disabled","/invite"):
        if chat.get("type") == "private" or not is_admin(chat_id, uid):
            send(chat_id, "Admin only (group mein, ya PM /connect ke baad)."); return
        tgt = target or (int(args[0]) if args and args[0].lstrip("-").isdigit() else None)
        rest = args if target else args[1:]
        if cmd == "/approved":
            rows = approved_users(conn, chat_id)
            send(chat_id, card("✅ Approved Members",
                 [f"• `{u}`" for u in rows] or ["Koi approved nahi. /approve (reply/id)"]))
        elif cmd in ("/approve", "/unapprove"):
            if not tgt:
                send(chat_id, "Target ke message par reply karo ya user ID do.")
            elif cmd == "/approve":
                approve_user(conn, chat_id, tgt, uid)
                send(chat_id, "✅ Approved — guard/locks/captcha se chhoot mil gayi.")
                log_admin(f"Approve user {tgt} chat {chat_id} by {uid}", conn, chat_id, uid, tgt, "approve")
            else:
                unapprove_user(conn, chat_id, tgt)
                send(chat_id, "✅ Approval hat gaya — guard phir se lagega.")
        elif cmd == "/pin":
            if not reply.get("message_id"):
                send(chat_id, "Pin karne wale message par reply karke /pin likho.")
            else:
                r = api("pinChatMessage", chat_id=chat_id, message_id=reply["message_id"],
                        disable_notification="loud" not in [a.lower() for a in args])
                send(chat_id, "📌 Pinned." if _ok(r) else "📌 Pin fail — bot ko Pin Messages right do.")
        elif cmd == "/unpin":
            if args and args[0].lower() == "all":
                api("unpinAllChatMessages", chat_id=chat_id); send(chat_id, "📌 Saare pin hat gaye.")
            elif reply.get("message_id"):
                api("unpinChatMessage", chat_id=chat_id, message_id=reply["message_id"])
                send(chat_id, "📌 Unpinned.")
            else:
                api("unpinChatMessage", chat_id=chat_id); send(chat_id, "📌 Latest pin hat gaya.")
        elif cmd == "/pinned":
            r = api("getChat", chat_id=chat_id)
            pinned = ((r or {}).get("result") or {}).get("pinned_message") or {}
            send(chat_id, "📌 Pinned: " + ((pinned.get("text") or pinned.get("caption") or
                 f"message {pinned.get('message_id')}")[:300]) if pinned else "📌 Kuch pinned nahi hai.")
        elif cmd in ("/promote", "/demote"):
            if not tgt:
                send(chat_id, "Target ke message par reply karo ya user ID do.")
            else:
                r = api("promoteChatMember", chat_id=chat_id, user_id=tgt,
                        **(PROMOTE_PERMS if cmd == "/promote" else DEMOTE_PERMS))
                title = " ".join(rest)[:16]
                if cmd == "/promote" and title and _ok(r):
                    api("setChatAdministratorCustomTitle", chat_id=chat_id, user_id=tgt,
                        custom_title=title)
                send(chat_id, (f"👑 Promoted{' — title: ' + title if title else ''}."
                               if cmd == "/promote" else "👑 Demoted — admin rights hat gaye.")
                     if _ok(r) else "❌ Fail — bot ko Add Admins right chahiye, aur target member ho.")
                log_admin(f"{cmd} user {tgt} chat {chat_id} by {uid}", conn, chat_id, uid, tgt, cmd)
        elif cmd == "/title":
            who = tgt or uid
            title = " ".join(rest if tgt else args)
            if not title or len(title) > 16:
                send(chat_id, "Use: /title naam (max 16 characters; reply karke kisi admin ka bhi).")
            else:
                r = api("setChatAdministratorCustomTitle", chat_id=chat_id, user_id=who,
                        custom_title=title)
                send(chat_id, f"🏷️ Title set: {title}" if _ok(r) else
                     "❌ Title fail — wo admin ho aur bot ko Add Admins right ho.")
        elif cmd == "/zombies":
            rows = conn.execute("SELECT user_id,first_name,status FROM members WHERE chat_id=? "
                                "AND status='member' LIMIT 100", (chat_id,)).fetchall()
            zombies = []
            for member_id, name, _status in rows:
                reason = zombie_reason({"user_id": member_id},
                                       api("getChatMember", chat_id=chat_id, user_id=member_id))
                if reason:
                    zombies.append((member_id, name, reason))
            clean = bool(args and args[0].lower() == "clean")
            if clean:
                for member_id, _name, reason in zombies:
                    if reason == "deleted account":
                        api("banChatMember", chat_id=chat_id, user_id=member_id)
                    conn.execute("DELETE FROM members WHERE chat_id=? AND user_id=?",
                                 (chat_id, member_id))
                conn.commit()
                log_admin(f"Zombies clean {len(zombies)} chat {chat_id} by {uid}",
                          conn, chat_id, uid, 0, "zombies")
            send(chat_id, card("🧟 Zombies", [
                f"Recorded members checked: {len(rows)} · Zombies mile: {len(zombies)}",
                *[f"• `{z}` {n or ''} — {r}" for z, n, r in zombies[:10]],
                "🧹 Records clean ho gaye." if clean and zombies else
                "Clean karne ke liye: /zombies clean" if zombies else "Sab saaf hai. ✅",
                "Note: Bot API poori member list nahi deta — sirf bot ke recorded members check hote hain."]))
        elif cmd in ("/blockword", "/unblockword"):
            if not args:
                send(chat_id, f"Use: {cmd} word")
            else:
                w = add_blockword(conn, chat_id, args[0], on=(cmd == "/blockword"))
                send(chat_id, f"🚫 '{w}' blocklist mein {'add ho gaya' if cmd == '/blockword' else 'se hat gaya'}."
                     f" Action: {get_setting(conn,chat_id,'block_action','delete')}")
        elif cmd == "/blocklist":
            words = blockwords(conn, chat_id)
            send(chat_id, card("🚫 Blocklist", [
                "Words: " + (", ".join(words) if words else "khaali hai"),
                f"Action: {get_setting(conn,chat_id,'block_action','delete')}"
                " (badlo: /blockaction delete|warn|mute|ban)",
                "Approved/admin exempt hain."]))
        elif cmd == "/blockaction":
            val = args[0].lower() if args else ""
            if val in ("delete", "warn", "mute", "ban"):
                set_setting(conn, chat_id, "block_action", val)
            send(chat_id, f"🚫 Block action: {get_setting(conn,chat_id,'block_action','delete')}"
                          " — set: /blockaction delete|warn|mute|ban")
        elif cmd in ("/disable", "/enable"):
            name = (args[0].lower().lstrip("/") if args else "")
            if name not in COMMAND_NAMES:
                send(chat_id, f"Use: {cmd} notes (sahi command naam do, /commands dekho)")
            elif name in CORE_CMDS:
                send(chat_id, f"🚫 /{name} core command hai, disable nahi hoga (lockout se bachne ke liye).")
            else:
                cur = set_disabled(conn, chat_id, name, cmd == "/disable")
                send(chat_id, f"{'🚫' if cmd == '/disable' else '✅'} /{name} "
                              f"{'disabled' if cmd == '/disable' else 'enabled'}."
                              f" Band list: {', '.join(cur) or 'khaali'}")
                log_admin(f"{cmd} {name} chat {chat_id} by {uid}", conn, chat_id, uid, 0, cmd)
        elif cmd == "/disabled":
            cur = disabled_cmds(conn, chat_id)
            send(chat_id, card("🚫 Disabled Commands",
                 [" ".join("/" + c for c in cur)] if cur else ["Koi command band nahi hai."]))
        elif cmd == "/invite":
            hours = int(args[0]) if args and args[0].isdigit() else 24
            r = api("createChatInviteLink", chat_id=chat_id, name="Sentinel invite",
                    expire_date=int(time.time()) + hours * 3600)
            link = ((r or {}).get("result") or {}).get("invite_link", "")
            send(chat_id, f"🔗 Invite link ({hours}h valid):\n{link}" if link else
                 "❌ Link fail — bot ko Invite Users right do.")
            if link:
                log_admin(f"Invite link chat {chat_id} by {uid} {hours}h", conn, chat_id, uid, 0, "invite")
    elif cmd:
        close = difflib.get_close_matches(cmd[1:], COMMAND_NAMES, n=1, cutoff=0.6)
        hint = f" Kya aapka matlab /{close[0]} tha?" if close else ""
        send(chat_id, f"❓ Unknown command {cmd}.{hint}",
             reply_markup=_kb([HOME_ROW]))
    elif not cmd:
        # automated guard (groups, non-admin, non-approved): delete + escalating strikes
        if chat.get("type") in ("group", "supergroup") and uid != OWNER_ID \
                and not is_approved(conn, chat_id, uid) and not is_admin(chat_id, uid):
            m=member_row(conn,chat_id,uid)
            is_new=bool(m and m["joined_at"] and time.time()-m["joined_at"] < NEW_MEMBER_LINK_HOURS*3600 and not m["verified"])
            # night mode: raat ko non-admin message delete (strike nahi)
            if get_setting(conn,chat_id,"night","off")=="on" and \
                    night_active(get_setting(conn,chat_id,"night_hours","23-7")):
                api("deleteMessage",chat_id=chat_id,message_id=msg["message_id"])
                send(chat_id,"🌙 Night mode hai, subah baat karte hain.",reply=False); return
            # slow mode: bahut jaldi dusra message delete (strike nahi)
            slow_secs=int(get_setting(conn,chat_id,"slow","0") or 0)
            if slow_guard.check(chat_id,uid,slow_secs):
                api("deleteMessage",chat_id=chat_id,message_id=msg["message_id"])
                log_admin(f"Slow mode delete chat {chat_id} user {uid}",conn,chat_id,0,uid,"slow")
                return
            blocked=match_blockword(conn,chat_id,text)
            if blocked:
                action=get_setting(conn,chat_id,"block_action","delete")
                api("deleteMessage",chat_id=chat_id,message_id=msg["message_id"])
                note=""
                if action=="warn":
                    note=f" Warn {add_warn(conn,chat_id,uid,1)}/3."
                elif action=="mute":
                    api("restrictChatMember",chat_id=chat_id,user_id=uid,
                        permissions={"can_send_messages":False},until_date=int(time.time())+3600)
                    note=" 1 ghanta mute."
                elif action=="ban":
                    api("banChatMember",chat_id=chat_id,user_id=uid); note=" Banned."
                log_admin(f"Blockword '{blocked}' chat {chat_id} user {uid} -> {action}",
                          conn,chat_id,0,uid,"blocklist")
                send(chat_id,f"🚫 {user.get('first_name','')}, ye word blocklist mein hai.{note}",
                     reply=False)
                return
            reason=spam_reason(text,is_new_member=is_new,
                               antilink=get_setting(conn,chat_id,"antilink")=="on" or raid_guard.in_raid(chat_id))
            if reason in ("link","new-member promo") and \
                    links_all_allowed(text,allowed_domains(conn,chat_id)):
                reason=""  # allowlisted domain hai
            dup_count=dup_guard.count(chat_id,uid,text) if not reason and text else 0
            if not reason and dup_count>=dup_guard.limit: reason="duplicate spam"
            if not reason and flood.check(uid): reason="flood"
            if reason:
                api("deleteMessage", chat_id=chat_id, message_id=msg["message_id"])
                guard_strike(conn,chat_id,user,reason)
                return
            # AI security (hybrid): rule guard ke upar extra context.
            # High risk = delete + strike ladder; medium = admin review alert,
            # message rehta hai. AI akela kabhi ban nahi karta.
            if ai_security is not None and get_setting(conn,chat_id,"ai_guard","on")=="on":
                try:
                    verdict = ai_security.assess(text, is_new_member=is_new,
                                                 repeat_count=dup_count)
                except Exception:
                    verdict = None
                if verdict and verdict["decision"] == "action":
                    api("deleteMessage", chat_id=chat_id, message_id=msg["message_id"])
                    log_admin(f"AI block chat {chat_id} user {uid}: "
                              f"{ai_security.summary_line(verdict)}",
                              conn,chat_id,0,uid,"ai-guard")
                    guard_strike(conn,chat_id,user,
                                 f"AI security ({','.join(verdict['categories']) or 'risk'} "
                                 f"{verdict['risk']}/100)", allow_ban=False)
                    return
                if verdict and verdict["decision"] == "review":
                    log_admin(f"AI review chat {chat_id} user {uid}: "
                              f"{ai_security.summary_line(verdict)}",
                              conn,chat_id,0,uid,"ai-review")
        if text.startswith("#") and len(text)>1:
            note=get_note(conn,chat_id,text[1:].split()[0])
            if note: send(chat_id,note,raw=True)
        else:
            freply=match_filter(conn,chat_id,text)
            if freply: send(chat_id,fill_placeholders(freply,user,chat),raw=True)

def handle(msg, conn, edited=False):
    """PM /connect: admin command PM se connected group par chalao, reply PM mein."""
    chat = msg.get("chat", {}); text = msg.get("text", "") or ""
    uid = (msg.get("from") or {}).get("id")
    cmd = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""
    if chat.get("type") == "private" and cmd[1:] in CONNECTABLE and uid:
        target_chat = get_connection(conn, uid)
        if not target_chat:
            _REPLY_CTX.clear(); _REPLY_CTX.update(chat_id=chat.get("id"),
                                                  message_id=msg.get("message_id"))
            send(chat.get("id"), "🔌 PM se group manage karne ke liye pehle group mein "
                                 "/connect likho, phir PM mein /connect chat_id bhejo.")
            return
        if uid != OWNER_ID and not is_admin(target_chat, uid):
            clear_connection(conn, uid)
            send(chat.get("id"), "❌ Tum ab us group ke admin nahi ho — connection hat gaya.")
            return
        routed = dict(msg)
        routed["chat"] = {"id": target_chat, "type": "supergroup"}
        _SEND_REDIRECT[target_chat] = chat.get("id")
        try:
            _handle(routed, conn, edited=edited)
        finally:
            _SEND_REDIRECT.pop(target_chat, None)
        return
    _handle(msg, conn, edited=edited)

PAGE_CATEGORY = {"home":"home",
    "helpcenter":"help","commands":"help","rules":"help","about":"help","notes":"management",
    "filters":"management","members":"management","manage":"management","admin":"management",
    "settings":"management","logs":"management","approved":"security","blocklist":"security",
    "disabled":"security","allowlist":"security","fed":"security","security":"security",
    "locks":"security","raid":"alert","secure":"security","channel":"channel",
    "scheduled":"channel","copyright":"copyright","owner":"owner","member":"management",
    "ownerchats":"owner","ownerchat":"owner","ownerstats":"owner","owneral":"alert",
    "ownerlogs":"owner","ownergbans":"owner","ownercmds":"owner"}
def edit_menu(msg, text, keyboard, category=None):
    """Submenu = wahi photo message edit: category banner swap + caption card.
    Media edit fail ho to caption edit, woh bhi fail to naya banner message."""
    chat_id=(msg.get("chat") or {}).get("id"); mid=msg.get("message_id")
    text = as_card(text)
    kw=_html_kw(text)
    cat = banner_category(text, category)
    caption, overflow = _caption_overflow(text)
    if msg.get("photo"):
        photo = category_photo(cat)
        media = {"type":"photo","media":photo if isinstance(photo,str) else "attach://banner",
                 "caption":caption, **kw}
        if isinstance(photo,(bytes,bytearray)) and photo:
            r=_multipart("editMessageMedia",
                {"chat_id":chat_id,"message_id":mid,"media":media,"reply_markup":keyboard},
                "banner","sentinel-banner.jpg",bytes(photo))
        elif photo:
            r=api("editMessageMedia",chat_id=chat_id,message_id=mid,media=media,
                  reply_markup=keyboard)
        else:
            r=None
        _remember_photo(cat, r)
        if not _ok(r) and "not modified" not in str((r or {}).get("description","")):
            r=api("editMessageCaption",chat_id=chat_id,message_id=mid,
                  caption=caption,reply_markup=keyboard,**kw)
    else:
        r=api("editMessageText",chat_id=chat_id,message_id=mid,
              text=text,reply_markup=keyboard,**kw)
    if _ok(r) or "not modified" in str((r or {}).get("description","")):
        if overflow and msg.get("photo"):
            api("sendMessage",chat_id=chat_id,text=overflow)
        return True
    send(chat_id,text,reply=False,reply_markup=keyboard,banner=cat)
    return False

def handle_callback(cb, conn):
    """Inline menu: button dabao, wahi message badal jata hai. Back = Home."""
    msg = cb.get("message") or {}
    chat = msg.get("chat") or {}; chat_id = chat.get("id")
    user = cb.get("from") or {}; uid = user.get("id")
    data = cb.get("data") or ""
    if not chat_id or not uid:
        api("answerCallbackQuery", callback_query_id=cb.get("id")); return
    _REPLY_CTX.clear(); _REPLY_CTX.update(chat_id=chat_id, message_id=msg.get("message_id"))
    if data.startswith("m:verify:"):
        target_id=int(data.rsplit(":",1)[1])
        if uid != target_id:
            api("answerCallbackQuery", callback_query_id=cb.get("id"),
                text="Ye button naye member ke liye hai.", show_alert=True); return
        api("answerCallbackQuery", callback_query_id=cb.get("id"), text="✅ Verified!")
        if (chat_id,uid) in pending_captcha:
            _captcha_clear(conn,chat_id,uid)
            upsert_member(conn,chat_id,user,verified=True)
            api("restrictChatMember",chat_id=chat_id,user_id=uid,permissions=FULL_PERMS)
            log_admin(f"Verified (button) chat {chat_id} user {uid}",conn,chat_id,uid,uid,"verified")
            edit_menu(msg, f"✅ Verified, {user.get('first_name','')}! group mein swagat hai.",
                      _kb([HOME_ROW]))
        return
    # purane menu:* button bhi chalein
    legacy={"menu:rules":"rules","menu:about":"about","menu:help":"home",
            "menu:top":"home","menu:photo":"member"}
    page=legacy.get(data, data[2:] if data.startswith("m:") else "home")
    if page == "cancel":  # menu band: message delete, na ho to khaali edit
        api("answerCallbackQuery", callback_query_id=cb.get("id"), text="✖ Cancelled")
        if not _ok(api("deleteMessage", chat_id=chat_id, message_id=msg.get("message_id"))):
            edit_menu(msg, "✖ Cancelled.", _kb([]))
        return
    if page == "gatecheck":
        api("answerCallbackQuery", callback_query_id=cb.get("id"), text="✅ Welcome!")
        edit_menu(msg, main_menu_text(), main_keyboard()); return
    # PM /connect: button PM mein, kaam connected group par
    eff_chat=chat_id
    if chat.get("type")=="private":
        eff_chat=get_connection(conn,uid) or chat_id
    admin_user = uid==OWNER_ID or is_admin(eff_chat,uid)
    toast=""
    def done(text,keyboard):
        api("answerCallbackQuery", callback_query_id=cb.get("id"),
            **({"text":toast} if toast else {}))
        base_page = page.split(":")[0]
        edit_menu(msg,text,keyboard,
                  category=PAGE_CATEGORY.get(base_page) or banner_category(text))
    if page.startswith("owntog:") or page.startswith("ownungban:"):
        if not OWNER_ID or uid != OWNER_ID:
            toast="Ye sirf owner ke liye hai."
            done("👑 Ye sirf owner ke liye hai.",back_keyboard()); return
        if page.startswith("ownungban:"):
            tid=int(page.split(":",1)[1]) if page.split(":",1)[1].lstrip("-").isdigit() else 0
            remove_gban(conn,tid)
            log_admin(f"Owner ungban user {tid}",conn,0,uid,tid,"ungban")
            toast="Global ban hat gaya"; page="ownergbans"
        else:
            parts=page.split(":")
            target_chat=int(parts[1]) if len(parts)>2 and parts[1].lstrip("-").isdigit() else 0
            key=parts[2] if len(parts)>2 else ""
            allowed={"antilink":"on","captcha":"on","copyright":"on",
                     "mediaguard":"off","night":"off","clean":"off"}
            if target_chat and key in allowed:  # sirf security settings, aur kuch nahi
                new="off" if get_setting(conn,target_chat,key,allowed[key])=="on" else "on"
                set_setting(conn,target_chat,key,new); toast=f"{key}: {new}"
                log_admin(f"Owner remote security {key}={new} chat {target_chat}",
                          conn,target_chat,uid,0,"owner-remote-setting")
            page=f"ownerchat:{target_chat}"
        text,keyboard=menu_page(page,conn,eff_chat,user,is_admin_user=True)
        done(text,keyboard); return
    if page.startswith(("schedok:","schedno:")):
        post_id=int(page.split(":",1)[1]) if page.split(":",1)[1].isdigit() else 0
        if not OWNER_ID or uid != OWNER_ID:
            toast="Ye sirf owner ke liye hai."
            done("👑 Ye sirf owner ke liye hai.",back_keyboard()); return
        row=conn.execute(
            "SELECT chat_id,review_status,done,ai_risk,ai_reason FROM scheduled_posts WHERE id=?",
            (post_id,)).fetchone()
        if not row or row[2] or row[1] != "held":
            toast="Post held nahi hai"
            done(card("⏰ Scheduled Post",[f"#{post_id} ab AI hold par nahi hai."]),
                 _kb([HOME_ROW])); return
        if page.startswith("schedok:"):
            set_scheduled_review(conn,post_id,"approved",row[3],row[4],reviewed_by=uid)
            conn.execute("UPDATE scheduled_posts SET due=? WHERE id=?",
                         (int(time.time()),post_id)); conn.commit()
            log_admin(f"AI scheduled-post #{post_id} owner approved",
                      conn,row[0],uid,0,"ai-approve")
            toast="Approved — publish hoga"
            done(card("✅ Scheduled Post Approved",
                      [f"#{post_id} agle sweep mein publish hoga."]),
                 _kb([HOME_ROW])); return
        set_scheduled_review(conn,post_id,"rejected",row[3],row[4],reviewed_by=uid)
        conn.execute("UPDATE scheduled_posts SET done=1 WHERE id=?",(post_id,))
        conn.commit()
        log_admin(f"AI scheduled-post #{post_id} owner rejected",
                  conn,row[0],uid,0,"ai-reject")
        toast="Rejected — publish nahi hoga"
        done(card("✕ Scheduled Post Rejected",
                  [f"#{post_id} publish nahi hoga. Record safe hai."]),
             _kb([HOME_ROW])); return
    if page.startswith("dmdel:"):
        parts=page.split(":")
        rep_chat=int(parts[1]) if len(parts)>2 and parts[1].lstrip("-").isdigit() else 0
        rep_msg=int(parts[2]) if len(parts)>2 and parts[2].isdigit() else 0
        if uid==OWNER_ID or (rep_chat and is_admin(rep_chat,uid)):
            api("deleteMessage",chat_id=rep_chat,message_id=rep_msg)
            conn.execute("UPDATE copyright_reports SET status='deleted' WHERE chat_id=? AND message_id=?",
                         (rep_chat,rep_msg)); conn.commit()
            log_admin(f"© DMCA message deleted chat {rep_chat} msg {rep_msg} by {uid}",
                      conn,rep_chat,uid,0,"dmca-delete")
            toast="© Message delete ho gaya"
            done(card("© Copyright Report",["Reported message delete kar diya. "]),_kb([HOME_ROW]))
        else:
            toast="Ye sirf admin ke liye hai."
            done("🛡️ Ye sirf admin ke liye hai.",back_keyboard())
        return
    # member card buttons
    if page.startswith("member:"):
        tid=int(page.split(":")[1]) if page.split(":")[1].lstrip("-").isdigit() else uid
        done(as_card(member_text(conn,eff_chat,tid)),member_keyboard(tid,admin_user))
        return
    if page.startswith("note:"):
        note=get_note(conn,eff_chat,page[5:])
        done(note or "Note nahi mila.",_kb([[_btn("← Notes","m:notes")]+HOME_ROW]))
        return
    if page.startswith("act:") or page.startswith("actok:"):
        parts=page.split(":")
        action=parts[1] if len(parts)>1 else ""
        tid=int(parts[2]) if len(parts)>2 and parts[2].lstrip("-").isdigit() else 0
        act_chat=int(parts[3]) if len(parts)>3 and parts[3].lstrip("-").isdigit() else eff_chat
        act_admin=uid==OWNER_ID or is_admin(act_chat,uid)
        suffix=f":{act_chat}" if len(parts)>3 else ""
        if not act_admin or action not in ("warn","mute","unmute","ban","kick","approve"):
            toast="Ye sirf admin ke liye hai."
            done("🛡️ Ye sirf admin ke liye hai.",back_keyboard()); return
        if page.startswith("act:"):  # pehle confirm, galti se ban nahi
            done(card("⚠️ Confirm karo",[f"{action} — user `{tid}` par lagega?"]),
                 _kb([[_btn("Haan, karo",f"m:actok:{action}:{tid}{suffix}"),
                       _btn("✕ Cancel",f"m:member:{tid}")],HOME_ROW])); return
        if action=="warn":
            c=add_warn(conn,act_chat,tid,1); toast=f"Warn {c}/3"
            if c>=3:
                api("restrictChatMember",chat_id=act_chat,user_id=tid,
                    permissions={"can_send_messages":False},until_date=int(time.time())+3600)
        elif action=="mute":
            api("restrictChatMember",chat_id=act_chat,user_id=tid,
                permissions={"can_send_messages":False}); toast="Muted"
        elif action=="unmute":
            api("restrictChatMember",chat_id=act_chat,user_id=tid,permissions=FULL_PERMS)
            toast="Unmuted"
        elif action=="ban":
            api("banChatMember",chat_id=act_chat,user_id=tid); toast="Banned"
        elif action=="kick":
            api("banChatMember",chat_id=act_chat,user_id=tid)
            api("unbanChatMember",chat_id=act_chat,user_id=tid,only_if_banned=True)
            toast="Kicked"
        elif action=="approve":
            if is_approved(conn,act_chat,tid):
                unapprove_user(conn,act_chat,tid); toast="Approval hat gaya"
            else:
                approve_user(conn,act_chat,tid,uid); toast="Approved"
        log_admin(f"Button {action} chat {act_chat} target {tid} by {uid}",
                  conn,act_chat,uid,tid,action)
        done(card("✅ Ho gaya",[f"{action} — user `{tid}`",toast]),
             member_keyboard(tid,act_admin,act_chat if suffix else None)); return
    if page=="secure:apply":
        if admin_user:
            lines=apply_secure_preset(conn,eff_chat,uid); toast="🛡️ Secure All ON"
            done(card("🛡️ Secure All ON Ho Gaya",lines),_kb([
                [_btn("Settings","m:settings"),_btn("⬢ Security","m:security")],
                [_btn("Rules","m:rules")]+HOME_ROW])); return
        page="secure"
    elif page.startswith(("tog:","togch:","togcr:")):
        key=page.split(":",1)[1]
        if key in ("antilink","captcha","welcome","goodbye","clean","night",
                   "copyright","mediaguard","fsub","protect") and admin_user:
            default="off" if key in ("goodbye","clean","night","mediaguard","fsub","protect") else "on"
            new="off" if get_setting(conn,eff_chat,key,default)=="on" else "on"
            set_setting(conn,eff_chat,key,new); toast=f"{key}: {new}"
            log_admin(f"{key}={new} chat {eff_chat} by {uid}",conn,eff_chat,uid,0,"setting")
        page="channel" if page.startswith("togch:") else \
             "copyright" if page.startswith("togcr:") else "settings"
    elif page.startswith("lock:"):
        kind=page[5:]
        if admin_user and kind in LOCK_CANON:
            on=kind not in locked_types(conn,eff_chat)
            set_lock(conn,eff_chat,kind,on); toast=f"{LOCK_TYPES[kind]} {'locked' if on else 'unlocked'}"
            log_admin(f"Button {'lock' if on else 'unlock'} {kind} chat {eff_chat} by {uid}",
                      conn,eff_chat,uid,0,"lock")
        page="locks"
    elif page=="slow":
        if admin_user:
            cur=_slow_secs(conn,eff_chat)
            nxt=SLOW_STEPS[(SLOW_STEPS.index(cur)+1)%len(SLOW_STEPS)] if cur in SLOW_STEPS else 0
            set_setting(conn,eff_chat,"slow",str(nxt)); toast=f"Slow mode: {nxt}s"
            log_admin(f"slow={nxt} chat {eff_chat} by {uid}",conn,eff_chat,uid,0,"setting")
        page="security"
    elif page=="blockaction":
        if admin_user:
            order=["delete","warn","mute","ban"]
            cur=get_setting(conn,eff_chat,"block_action","delete")
            nxt=order[(order.index(cur)+1)%len(order)] if cur in order else "delete"
            set_setting(conn,eff_chat,"block_action",nxt); toast=f"Block action: {nxt}"
            log_admin(f"block_action={nxt} chat {eff_chat} by {uid}",conn,eff_chat,uid,0,"setting")
        page="security"
    elif page.startswith("raid:"):
        if admin_user:
            on=(not raid_guard.in_raid(eff_chat)) if page=="raid:toggle" else page=="raid:on"
            raid_guard.set_raid(eff_chat,on); _raid_save(conn,eff_chat)
            toast="Raid mode "+("ON" if on else "OFF")
            log_admin(f"Raid mode {toast} chat {eff_chat} by {uid}",conn,eff_chat,uid,0,"raidmode")
        page="raid" if page in ("raid:on","raid:off") else "security"
    text,keyboard=menu_page(page,conn,eff_chat,user,is_admin_user=admin_user)
    done(text,keyboard)

def _channel_ai_text(msg):
    """Text/caption/link/file-name only; no author/chat identity for AI."""
    parts=[msg.get("text","") or "", msg.get("caption","") or ""]
    for ent in (msg.get("entities") or []) + (msg.get("caption_entities") or []):
        if isinstance(ent,dict) and ent.get("url"):
            parts.append(str(ent["url"]))
    for key in ("document","video","audio","animation"):
        name=(msg.get(key) or {}).get("file_name","")
        if name: parts.append(str(name))
    return " ".join(parts)[:2000]

def handle_channel_post(msg, conn):
    """Channel audit + copyright/duplicate/AI alert; kabhi auto-delete nahi."""
    chat=msg.get("chat") or {}; chat_id=chat.get("id")
    if not chat_id: return
    record_chat(conn, chat)
    record_audit(conn,chat_id,0,0,"channel-post","")  # post content store nahi hota
    reasons=[]
    reason=copyright_reason_msg(msg)
    if reason: reasons.append(f"© {reason}")
    fid=media_unique_id(msg)
    dup=record_media(conn,chat_id,fid,0,msg.get("message_id")) if fid else False
    if dup: reasons.append("duplicate media repost")
    if ai_security is not None and get_setting(conn,chat_id,"ai_guard","on")=="on":
        try:
            verdict=ai_security.assess(_channel_ai_text(msg))
        except Exception:
            verdict=None  # AI fail par copyright/duplicate guard phir bhi chalega
        if verdict and verdict["decision"] != "allow":
            summary=ai_security.summary_line(verdict)
            reasons.append(summary)
            log_admin(f"AI channel-post {verdict['decision']} chat {chat_id}: {summary}",
                      conn,chat_id,0,0,"ai-channel")
    if reasons:
        why="; ".join(reasons)
        log_admin(f"Channel alert chat {chat_id}: {why}",
                  conn,chat_id,0,0,"channel-alert")
        if OWNER_ID:
            send(OWNER_ID,
                 f"⚠️ Channel alert {chat.get('title','')} ({chat_id}): {why} — "
                 "post check karo. AI ne auto-delete nahi kiya.",
                 reply=False, banner="alert", reply_markup=_kb([
                   [_btn("Post Delete Karo",f"m:dmdel:{chat_id}:{msg.get('message_id')}")],
                   HOME_ROW]))

def handle_my_chat_member(upd, conn):
    """Bot group mein admin bante hi Secure All auto ON + notice (manual override buttons)."""
    chat=upd.get("chat") or {}; chat_id=chat.get("id")
    new=(upd.get("new_chat_member") or {}).get("status","")
    if not chat_id: return
    record_chat(conn, chat, bot_status=new)
    if new!="administrator": return
    if chat.get("type") in ("group","supergroup"):
        lines=apply_secure_preset(conn,chat_id,(upd.get("from") or {}).get("id",0))
        send(chat_id,card("🛡️ Sentinel Active — Secure All ON",lines),
             reply=False,reply_markup=_kb([
               [_btn("Settings","m:settings"),_btn("⬢ Security","m:security")],
               [_btn("Rules","m:rules")]+HOME_ROW]))
    elif chat.get("type")=="channel":
        record_audit(conn,chat_id,0,0,"channel-admin","Sentinel channel admin bana")
        if OWNER_ID:
            send(OWNER_ID,f"📢 Sentinel channel admin ban gaya: {chat.get('title','')} ({chat_id}). "
                 "Group mein /setchannel karke post/schedule/protect chalu karo.",
                 reply=False,reply_markup=_kb([HOME_ROW]))
def main():
    config_check = validate_config()
    for warning in config_check["warnings"]:
        print(f"[config] WARNING: {warning}", flush=True)
    if config_check["errors"]:
        raise SystemExit("Config error: " + "; ".join(config_check["errors"]))
    conn = db()
    api("deleteWebhook", drop_pending_updates=False)
    try:
        register_bot_profile()  # name, about/description, command menu
        print(f"[Sentinel] profile + {len(COMMANDS)} commands registered", flush=True)
    except Exception as e:
        print(f"[profile] {e}", flush=True)
    print("[Sentinel] polling started", flush=True)
    offset = 0; last_backup = 0
    while True:
        try: sweep_captcha(conn); sweep_scheduled(conn); sweep_daily_report(conn); sweep_zombie_cleanup(conn); sweep_media_retention(conn)
        except Exception as e: print(f"[sweep] {e}",flush=True)
        if BACKUP_INTERVAL_HOURS>0 and time.time()-last_backup >= BACKUP_INTERVAL_HOURS*3600:
            try:
                path=backup_db(conn); last_backup=time.time()
                log_admin(f"Auto backup {os.path.basename(path)}",conn,0,0,0,"backup")
            except Exception as e: print(f"[backup] {e}",flush=True); last_backup=time.time()
        r = api("getUpdates", offset=offset, timeout=10,
                allowed_updates=["message","edited_message","callback_query",
                                 "channel_post","edited_channel_post","my_chat_member"])
        if not r or not r.get("ok"):
            time.sleep(5); continue
        for upd in r.get("result", []):
            offset = upd["update_id"] + 1
            try:
                if upd.get("my_chat_member"):
                    handle_my_chat_member(upd["my_chat_member"], conn)
                elif upd.get("channel_post") or upd.get("edited_channel_post"):
                    handle_channel_post(upd.get("channel_post") or upd["edited_channel_post"], conn)
                elif upd.get("callback_query"):
                    handle_callback(upd["callback_query"], conn)
                elif upd.get("edited_message"):
                    handle(upd["edited_message"], conn, edited=True)
                elif upd.get("message"):
                    handle(upd["message"], conn)
            except Exception as e:
                print(f"[handle] error: {e}", flush=True)

if __name__ == "__main__":
    main()
