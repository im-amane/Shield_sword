"""Sentinel - Ani World Telegram security & management bot (stdlib only).

Rebuilt after the old app/ package was deleted from the repo, which left
main.py importing a missing module. One file, no dependencies: long
polling via urllib, SQLite for XP/warns/reports.

Env: BOT_TOKEN, OWNER_ID required. Optional: DATABASE_PATH, MAIN_GROUP_URL,
ADMIN_LOG_CHAT_ID, BAD_WORDS, BOT_USERNAME, RAID_WARN_JOINS, RAID_JOINS,
RAID_WINDOW_SECONDS, RAID_MODE_SECONDS, CAPTCHA_SECONDS, NEW_MEMBER_LINK_HOURS,
BACKUP_DIR, BACKUP_KEEP, BACKUP_INTERVAL_HOURS, WELCOME_BANNER, BOT_PROFILE_PHOTO
(legacy aliases WELCOME_PHOTO_URL / PROFILE_PHOTO_URL bhi chalte hain).
Secrets live only in host env vars - never in chat or GitHub.
"""
import base64, difflib, glob, hashlib, json, os, random, re, sqlite3, time, urllib.request, urllib.error, uuid
try:
    from assets_data import BANNER_JPG_B64, LOGO_JPG_B64
except Exception:  # assets optional - text fallback everywhere
    BANNER_JPG_B64 = LOGO_JPG_B64 = ""
from collections import defaultdict, deque

TOKEN = os.environ.get("BOT_TOKEN", "")
try:
    OWNER_ID = int(os.environ.get("OWNER_ID", "0") or 0)
except ValueError:
    OWNER_ID = 0  # galat OWNER_ID = owner commands band, bot crash nahi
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
# Photo overrides: Telegram file_id, https URL, or local path. Empty = embedded Ani World art.
WELCOME_BANNER=os.environ.get("WELCOME_BANNER","") or os.environ.get("WELCOME_PHOTO_URL","")
BOT_PROFILE_PHOTO=os.environ.get("BOT_PROFILE_PHOTO","") or os.environ.get("PROFILE_PHOTO_URL","")
BOT_USERNAME=os.environ.get("BOT_USERNAME","").lstrip("@")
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
    parent = os.path.dirname(os.path.abspath(DB_PATH)) if DB_PATH != ":memory:" else ""
    if parent:
        os.makedirs(parent, exist_ok=True)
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
    conn.execute("CREATE TABLE IF NOT EXISTS notes(chat_id INTEGER,name TEXT,text TEXT,PRIMARY KEY(chat_id,name))")
    conn.execute("CREATE TABLE IF NOT EXISTS filters(chat_id INTEGER,keyword TEXT,reply TEXT,PRIMARY KEY(chat_id,keyword))")
    conn.execute("CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id INTEGER,user_id INTEGER,text TEXT,due INTEGER,done INTEGER DEFAULT 0)")
    conn.execute("""CREATE TABLE IF NOT EXISTS giveaways(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id INTEGER,prize TEXT,
      ends_at INTEGER,created_by INTEGER,winner INTEGER,status TEXT DEFAULT 'open')""")
    conn.execute("CREATE TABLE IF NOT EXISTS giveaway_entries(giveaway_id INTEGER,user_id INTEGER,name TEXT,PRIMARY KEY(giveaway_id,user_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS gbans(user_id INTEGER PRIMARY KEY,reason TEXT,ts INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS allowlist(chat_id INTEGER,domain TEXT,PRIMARY KEY(chat_id,domain))")
    conn.execute("CREATE TABLE IF NOT EXISTS approvals(chat_id INTEGER,user_id INTEGER,approved_by INTEGER,ts INTEGER,PRIMARY KEY(chat_id,user_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS afk(user_id INTEGER PRIMARY KEY,username TEXT,reason TEXT,since INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS federations(fed_id TEXT PRIMARY KEY,name TEXT,owner_id INTEGER,created INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS fed_chats(fed_id TEXT,chat_id INTEGER PRIMARY KEY)")
    conn.execute("CREATE TABLE IF NOT EXISTS fed_bans(fed_id TEXT,user_id INTEGER,reason TEXT,banned_by INTEGER,ts INTEGER,PRIMARY KEY(fed_id,user_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS blocklist(chat_id INTEGER,word TEXT,PRIMARY KEY(chat_id,word))")
    conn.execute("CREATE TABLE IF NOT EXISTS connections(user_id INTEGER PRIMARY KEY,chat_id INTEGER,ts INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS appeals(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id INTEGER,user_id INTEGER,reason TEXT,ts INTEGER,status TEXT DEFAULT 'pending')")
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

# ---------- multifunctional helpers (notes/filters/locks/poll/giveaway/reminders) ----------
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
      .replace("{chat}",(chat or {}).get("title","Ani World")))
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
        "👋 {name} left {chat}. Sayonara, shinobi!", user, chat)
def add_reminder(conn, chat_id, user_id, text, due):
    cur=conn.execute("INSERT INTO reminders(chat_id,user_id,text,due) VALUES(?,?,?,?)",
                     (chat_id,user_id,text,int(due))); conn.commit(); return cur.lastrowid
def due_reminders(conn, now=None):
    return conn.execute("SELECT id,chat_id,user_id,text FROM reminders WHERE done=0 AND due<=?",
                        (int(now or time.time()),)).fetchall()
def create_giveaway(conn, chat_id, prize, ends_at, created_by):
    cur=conn.execute("INSERT INTO giveaways(chat_id,prize,ends_at,created_by) VALUES(?,?,?,?)",
                     (chat_id,prize,int(ends_at),created_by)); conn.commit(); return cur.lastrowid
def join_giveaway(conn, gid, user):
    g=conn.execute("SELECT status FROM giveaways WHERE id=?",(gid,)).fetchone()
    if not g or g[0]!="open": return False
    conn.execute("INSERT OR IGNORE INTO giveaway_entries(giveaway_id,user_id,name) VALUES(?,?,?)",
                 (gid,user.get("id"),user.get("first_name","shinobi"))); conn.commit(); return True
def draw_giveaway(conn, gid):
    g=conn.execute("SELECT status FROM giveaways WHERE id=?",(gid,)).fetchone()
    if not g or g[0]!="open": return None  # already drawn = winner fix, dobara draw nahi
    entries=conn.execute("SELECT user_id,name FROM giveaway_entries WHERE giveaway_id=?",(gid,)).fetchall()
    if not entries: return None
    winner=random.choice(entries)
    conn.execute("UPDATE giveaways SET status='drawn',winner=? WHERE id=?",(winner[0],gid)); conn.commit()
    return winner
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
# approvals / afk / federation / blocklist / disable / connect / appeal (original)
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
def set_afk(conn, user, reason=""):
    conn.execute("INSERT INTO afk(user_id,username,reason,since) VALUES(?,?,?,?) "
                 "ON CONFLICT(user_id) DO UPDATE SET username=excluded.username,"
                 "reason=excluded.reason,since=excluded.since",
                 (user.get("id"),(user.get("username") or "").lower(),reason,int(time.time())))
    conn.commit()
def get_afk(conn, user_id=None, username=""):
    if user_id:
        r=conn.execute("SELECT user_id,username,reason,since FROM afk WHERE user_id=?",(user_id,)).fetchone()
    elif username:
        r=conn.execute("SELECT user_id,username,reason,since FROM afk WHERE username=?",
                       (username.lower().lstrip("@"),)).fetchone()
    else:
        r=None
    return dict(zip(("user_id","username","reason","since"),r)) if r else None
def clear_afk(conn, user_id):
    row=get_afk(conn,user_id)
    if row:
        conn.execute("DELETE FROM afk WHERE user_id=?",(user_id,)); conn.commit()
    return row
def afk_text(row, now=None):
    mins=max(0,int(((now or time.time())-row["since"])//60))
    ago=f"{mins} min" if mins<60 else f"{mins//60}h {mins%60}m"
    who="@"+row["username"] if row["username"] else f"User {row['user_id']}"
    return f"💤 {who} AFK hai ({ago} se)"+(f" — {row['reason']}" if row["reason"] else "")
def create_federation(conn, name, owner_id):
    fed_id=uuid.uuid4().hex[:8]
    conn.execute("INSERT INTO federations(fed_id,name,owner_id,created) VALUES(?,?,?,?)",
                 (fed_id,name or "Ani World Federation",owner_id,int(time.time()))); conn.commit()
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
        xp=q("SELECT COALESCE((SELECT xp FROM xp WHERE user_id=?),0)",(user_id,))
        conn_chat=get_connection(conn,user_id)
        return card("📊 Tumhari Stats",[
            f"XP: {xp} · Rank: {rank_for_xp(xp)}",
            f"Pending reminders: {q('SELECT COUNT(*) FROM reminders WHERE user_id=? AND done=0',(user_id,))}",
            f"AFK: {'on' if get_afk(conn,user_id) else 'off'}",
            f"Connected group: {conn_chat or 'koi nahi (/connect chat_id)'}"])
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
def parse_poll(text):
    parts=[x.strip() for x in (text or "").split("|") if x.strip()]
    return (parts[0],parts[1:11]) if len(parts)>=3 else (None,[])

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
    if not text or "─" in text:
        return text
    lines = [l for l in text.splitlines()]
    return card(lines[0], lines[1:]) if len(lines) > 1 else text
def _default_kb():
    return {"inline_keyboard": [[{"text": "📜 Rules", "callback_data": "m:rules"},
                                  {"text": "🏠 Home", "callback_data": "m:home"}]]}
def _clean_kw(kw):
    """Har reply par inline buttons default; raw/no_buttons sirf internal/user-content ke liye."""
    raw = kw.pop("raw", False)
    if kw.pop("no_buttons", False):
        kw.pop("reply_markup", None)
    elif "reply_markup" not in kw:
        kw["reply_markup"] = _default_kb()
    return raw
def send(chat_id, text, **kw):
    chat_id = _dest(chat_id)
    if not _clean_kw(kw):
        text = as_card(text)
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
    if not _clean_kw(kw):
        caption = as_card(caption)
    kw = _reply_kw(chat_id, kw)
    caption = (caption or "")[:1024]  # Telegram caption limit
    data = _photo_bytes(photo)
    if data:
        return _multipart("sendPhoto", {"chat_id": chat_id, "caption": caption, **kw},
                          "photo", "ani-world.jpg", data)
    if photo:
        return api("sendPhoto", chat_id=chat_id, photo=photo, caption=caption, **kw)
    return None
def _ok(result):
    return bool(result and result.get("ok"))
def banner_photo():
    return WELCOME_BANNER or (base64.b64decode(BANNER_JPG_B64) if BANNER_JPG_B64 else "")
def logo_photo():
    return BOT_PROFILE_PHOTO or (base64.b64decode(LOGO_JPG_B64) if LOGO_JPG_B64 else "")
def send_banner(chat_id, caption, **kw):
    """Welcome/about banner photo reply; photo fail ho to text fallback."""
    if _ok(send_photo(chat_id, banner_photo(), caption, **kw)): return True
    send(chat_id, caption, **kw); return False
def profile_photo_file_id(user_id, api_func=None):
    r = (api_func or api)("getUserProfilePhotos", user_id=user_id, offset=0, limit=1)
    try:
        sizes = r["result"]["photos"][0]
        return sizes[-1]["file_id"]  # largest size
    except Exception:
        return ""
def profile_caption(conn, chat_id, user):
    """Profile photo caption: member details, record na ho to naam + IDs."""
    if member_row(conn, chat_id, user.get("id")):
        return member_text(conn, chat_id, user.get("id"))
    name = user.get("first_name", "shinobi")
    return f"🖼️ {name}\n" + id_text(chat_id, user.get("id"), user.get("username", ""))
def send_profile_photo(chat_id, user_id, caption, **kw):
    """Member ki profile photo ke saath reply; photo na ho to text reply."""
    fid = profile_photo_file_id(user_id)
    if fid and _ok(send_photo(chat_id, fid, caption, **kw)): return True
    send(chat_id, caption, **kw); return False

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
        try: send(int(ADMIN_LOG_CHAT_ID), "🛡️ "+text, no_buttons=True, raw=True)
        except ValueError: pass  # galat chat id set hai, audit table mein log ho gaya

def send_document(chat_id, path, caption=""):
    with open(path, "rb") as f: data = f.read()
    return _multipart("sendDocument", {"chat_id": chat_id, "caption": caption},
                      "document", os.path.basename(path), data, "application/octet-stream")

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

# ---------- bot identity, about, command menu ----------
BOT_NAME = "Sentinel🛡️剣 · Ani World"
BOT_SHORT_DESCRIPTION = ("Ani World group protection & management: automated guard, captcha, "
                         "moderation, member details and XP ranks.")  # <=120 chars (Telegram limit)
BOT_DESCRIPTION = ("🛡️ Sentinel — Ani World\'s automated guardian.\n\n"
    "Protection + group management, bina kahe group ka dhyaan rakhta hai: welcome banner + captcha, "
    "raid guard, anti-spam/link/flood guard with escalating strikes, moderation, member details, "
    "admin logs and automatic backups.\n\n"
    "Members ke liye: /rules, /rank, /top, /anime, /photo. Poori command list ke liye /help bhejo.")
ABOUT = ("🛡️ Sentinel🛡️剣 — Ani World ka guardian\n"
    "──────────────────\n"
    "Protection + group management, bina kahe dhyaan rakhta hoon.\n"
    "Captcha · raid guard · anti-spam · moderation · XP ranks\n\n"
    "Neeche button dabao, sab short mein milega.")
# (command, description) - registered with setMyCommands, shown in Telegram command menu
COMMANDS = [
    ("start", "Bot shuru karo - welcome banner + menu"),
    ("help", "Saare commands ki list"),
    ("commands", "Saare commands ki list"),
    ("about", "Bot ke baare mein information"),
    ("info", "Bot ke baare mein information"),
    ("rules", "Group rules dekho"),
    ("id", "Chat ID + User ID (profile photo ke saath)"),
    ("photo", "Profile photo dekho (reply karke kisi ki bhi)"),
    ("profile", "Profile photo + details"),
    ("member", "Member details (reply karke)"),
    ("whois", "Member details (reply karke)"),
    ("rank", "Apna XP aur rank"),
    ("top", "Top XP members"),
    ("anime", "Anime search - /anime naruto"),
    ("report", "Message par reply karke admin ko report"),
    ("notes", "Saved notes ki list"),
    ("get", "Note kholo - /get naam ya #naam"),
    ("filters", "Auto-reply filters ki list"),
    ("locks", "Locked content types dekho"),
    ("locktypes", "Lock ho sakne wale types"),
    ("remind", "Reminder lagao - /remind 10m text"),
    ("reminders", "Apne pending reminders"),
    ("join", "Giveaway join karo - /join id"),
    ("afk", "AFK set karo - /afk reason (mention par auto-reply)"),
    ("stats", "Group / apni stats dekho"),
    ("appeal", "Ban appeal bhejo - /appeal reason"),
    ("connect", "PM se group manage - /connect chat_id"),
    ("disconnect", "PM group connection hatao"),
    ("save", "Admin: note save karo - /save naam text"),
    ("clearnote", "Admin: note delete karo"),
    ("filter", "Admin: auto-reply filter - /filter word reply"),
    ("stop", "Admin: filter hatao - /stop word"),
    ("lock", "Admin: content lock - /lock sticker"),
    ("unlock", "Admin: content unlock - /unlock sticker"),
    ("setrules", "Admin: group rules set karo"),
    ("welcome", "Admin: welcome on|off"),
    ("setwelcome", "Admin: welcome message set karo"),
    ("goodbye", "Admin: goodbye on|off"),
    ("setgoodbye", "Admin: goodbye message set karo"),
    ("warn", "Admin: warn do (reply) - 3 warn = 1h mute"),
    ("unwarn", "Admin: ek warn hatao (reply)"),
    ("mute", "Admin: mute karo (reply)"),
    ("tmute", "Admin: timed mute - reply + /tmute 2h"),
    ("unmute", "Admin: unmute karo (reply)"),
    ("ban", "Admin: ban karo (reply)"),
    ("tban", "Admin: timed ban - reply + /tban 3d"),
    ("kick", "Admin: kick karo (reply)"),
    ("unban", "Admin: unban karo (reply)"),
    ("purge", "Admin: reply se yahan tak messages delete"),
    ("poll", "Admin: poll banao - /poll Sawal | A | B"),
    ("giveaway", "Admin: giveaway - /giveaway 60 prize"),
    ("draw", "Admin: giveaway winner nikalo - /draw id"),
    ("members", "Admin: recorded members list"),
    ("logs", "Admin: recent admin/guard log"),
    ("raidmode", "Admin: raid mode on|off|status"),
    ("settings", "Admin: guard settings dekho"),
    ("antilink", "Admin: anti-link on|off"),
    ("captcha", "Admin: captcha on|off"),
    ("night", "Admin: night mode - /night 23-7 ya off"),
    ("slow", "Admin: slow mode - /slow 10 ya off"),
    ("clean", "Admin: join/leave message clean on|off"),
    ("allow", "Admin: link allowlist - /allow youtube.com"),
    ("unallow", "Admin: allowlist se hatao"),
    ("allowlist", "Admin: allowed domains dekho"),
    ("approve", "Admin: approve karo (reply/id) - guard se chhoot"),
    ("unapprove", "Admin: approval hatao (reply/id)"),
    ("approved", "Admin: approved members list"),
    ("pin", "Admin: message pin karo (reply)"),
    ("unpin", "Admin: unpin karo (reply ya /unpin all)"),
    ("pinned", "Admin: pinned message dekho"),
    ("promote", "Admin: admin banao (reply/id) + optional title"),
    ("demote", "Admin: admin hatao (reply/id)"),
    ("title", "Admin: custom title set karo (reply) - /title naam"),
    ("zombies", "Admin: deleted/left recorded members - /zombies clean"),
    ("blockword", "Admin: word block karo - /blockword word"),
    ("unblockword", "Admin: blocked word hatao"),
    ("blocklist", "Admin: blocked words + action dekho"),
    ("blockaction", "Admin: block action - delete|warn|mute|ban"),
    ("disable", "Admin: command band karo - /disable rank"),
    ("enable", "Admin: command chalu karo - /enable rank"),
    ("disabled", "Admin: band commands list"),
    ("invite", "Admin: invite link banao - /invite [hours]"),
    ("newfed", "Admin: federation banao - /newfed naam"),
    ("joinfed", "Admin: federation join karo - /joinfed fed_id"),
    ("leavefed", "Admin: federation chhodo"),
    ("fedinfo", "Admin: federation info - /fedinfo [fed_id]"),
    ("fban", "Admin: federation ban (reply/id) - sab fed groups block"),
    ("unfban", "Admin: federation ban hatao (reply/id)"),
    ("fbans", "Admin: federation ban list"),
    ("panel", "Owner: bot panel + stats"),
    ("backup", "Owner: database backup lo"),
    ("gban", "Owner: global ban (reply) - har group block"),
    ("ungban", "Owner: global ban hatao (reply)"),
    ("gbans", "Owner: global ban list"),
    ("appeals", "Owner: pending ban appeals - /appeals done id"),
]
_OWNER = {"panel", "backup", "gban", "ungban", "gbans", "appeals"}
_EVERYONE = {"start","help","commands","about","info","rules","id","photo","profile",
  "member","whois","rank","top","anime","report","notes","get","filters","locks",
  "locktypes","remind","reminders","join","afk","stats","appeal","connect","disconnect"}
EVERYONE_CMDS = [c for c in COMMANDS if c[0] in _EVERYONE]
ADMIN_CMDS = [c for c in COMMANDS if c[0] not in _EVERYONE and c[0] not in _OWNER]
OWNER_CMDS = [c for c in COMMANDS if c[0] in _OWNER]
# PM /connect ke baad ye admin commands PM se connected group par chalte hain
CONNECTABLE = {c for c, _ in ADMIN_CMDS} - {"newfed", "fedinfo"}
COMMAND_NAMES = [c for c, _ in COMMANDS]
def commands_text():
    """Compact list: sirf naam, grouped - description wala wall nahi."""
    join = lambda cmds: " ".join("/" + c for c, _ in cmds)
    return card("📋 All Commands", [
        "👤 " + join(EVERYONE_CMDS), "",
        "🛡️ " + join(ADMIN_CMDS), "",
        "👑 " + join(OWNER_CMDS)])
def about_text():
    return ABOUT + (f"\nMain group: {MAIN_GROUP_URL}" if MAIN_GROUP_URL else "")

# ---------- short inline menu (main 8 button, submenu = same message edit) ----------
def _btn(text, data):
    return {"text": text, "callback_data": data}
def _kb(rows):
    return {"inline_keyboard": rows}
HOME_ROW = [_btn("🏠 Home", "m:home")]
def add_to_group_url():
    return f"https://t.me/{BOT_USERNAME}?startgroup=true" if BOT_USERNAME else ""
def main_keyboard():
    """Main menu: 8 button, 2 per row + Add-to-group. Kuch mix nahi."""
    rows = [
        [_btn("📜 Rules", "m:rules"),    _btn("👤 Profile", "m:profile")],
        [_btn("🏆 Top XP", "m:top"),     _btn("🎌 Anime", "m:anime")],
        [_btn("📝 Notes", "m:notes"),    _btn("⏰ Reminder", "m:remind")],
        [_btn("🛡️ Admin", "m:admin"),    _btn("ℹ️ About", "m:about")],
    ]
    if add_to_group_url():
        rows.append([{"text": "➕ Add me to your group", "url": add_to_group_url()}])
    return _kb(rows)
def help_keyboard():  # purana naam, ab main menu hi hai
    return main_keyboard()
def back_keyboard(back=None):
    row = ([_btn("⬅️ Admin", "m:admin")] if back == "admin" else []) + HOME_ROW
    return _kb([row])
def main_menu_text():
    return card("🛡️ Sentinel — Ani World", ["Kya chahiye? Button dabao 👇"])
HELP = main_menu_text()
ADMIN_PAGES = {"admin", "manage", "security", "settings", "locks", "members",
               "logs", "raid", "approved", "blocklist", "disabled", "allowlist", "fed"}
LOCK_CANON = ["url", "sticker", "gif", "photo", "video", "voice", "audio",
              "document", "forward", "mention", "poll", "contact", "location", "inline"]
SLOW_STEPS = [0, 5, 10, 30, 60]
def _tick(conn, chat_id, key, default="on"):
    return "✅" if get_setting(conn, chat_id, key, default) == "on" else "❌"
def _slow_secs(conn, chat_id):
    try: return int(get_setting(conn, chat_id, "slow", "0") or 0)
    except ValueError: return 0
def _back_admin():
    return [_btn("⬅️ Admin", "m:admin")] + HOME_ROW
def admin_keyboard():
    return _kb([
        [_btn("🧭 Manage", "m:manage"), _btn("🛡️ Security", "m:security")],
        [_btn("⚙️ Settings", "m:settings"), _btn("🔒 Locks", "m:locks")],
        [_btn("👥 Members", "m:members"), _btn("📜 Logs", "m:logs")],
        [_btn("🚨 Raid Mode", "m:raid"), _btn("📋 Commands", "m:commands")],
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
        [_btn(f"🐌 Slow: {_slow_secs(conn,chat_id)}s", "m:slow"),
         _btn(f"{'✅' if raid_on else '❌'} Raid mode", "m:raid:toggle")],
        [_btn("🔒 Locks", "m:locks"), _btn("🛡️ Security", "m:security")],
        _back_admin()])
def security_keyboard(conn, chat_id):
    raid_on = raid_guard.in_raid(chat_id)
    return _kb([
        [_btn(f"{_tick(conn,chat_id,'antilink')} Anti-link", "m:tog:antilink"),
         _btn(f"{_tick(conn,chat_id,'captcha')} Captcha", "m:tog:captcha")],
        [_btn(f"{'✅' if raid_on else '❌'} Raid mode", "m:raid:toggle"),
         _btn(f"{_tick(conn,chat_id,'night','off')} Night mode", "m:tog:night")],
        [_btn(f"🐌 Slow: {_slow_secs(conn,chat_id)}s", "m:slow"),
         _btn(f"{_tick(conn,chat_id,'clean','off')} Clean join/leave", "m:tog:clean")],
        [_btn("🔒 Locks", "m:locks"),
         _btn(f"🚫 Block: {get_setting(conn,chat_id,'block_action','delete')}", "m:blockaction")],
        [_btn("✅ Approved", "m:approved"), _btn("🚫 Blocklist", "m:blocklist")],
        _back_admin()])
def locks_keyboard(conn, chat_id):
    cur = set(locked_types(conn, chat_id))
    rows = []
    for i in range(0, len(LOCK_CANON), 2):
        rows.append([_btn(f"{'🔒' if k in cur else '🔓'} {LOCK_TYPES[k]}", f"m:lock:{k}")
                     for k in LOCK_CANON[i:i+2]])
    rows.append(_back_admin())
    return _kb(rows)
def manage_keyboard():
    return _kb([
        [_btn("👥 Members", "m:members"), _btn("📜 Logs", "m:logs")],
        [_btn("📝 Notes", "m:notes"), _btn("🔎 Filters", "m:filters")],
        [_btn("✅ Approved", "m:approved"), _btn("🚫 Blocklist", "m:blocklist")],
        [_btn("🚫 Disabled cmds", "m:disabled"), _btn("✅ Allowlist", "m:allowlist")],
        [_btn("🌐 Federation", "m:fed"), _btn("⚙️ Settings", "m:settings")],
        _back_admin()])
def member_keyboard(target_id, is_admin_user=False):
    """Member card buttons; admin ko action buttons bhi (confirm ke baad lagega)."""
    rows = [[_btn("👤 Profile", f"m:member:{target_id}"),
             _btn("🏆 Rank", f"m:rankm:{target_id}")]]
    if is_admin_user:
        rows += [[_btn("⚠️ Warn", f"m:act:warn:{target_id}"),
                  _btn("🔇 Mute", f"m:act:mute:{target_id}")],
                 [_btn("🔊 Unmute", f"m:act:unmute:{target_id}"),
                  _btn("✅ Approve", f"m:act:approve:{target_id}")],
                 [_btn("⛔ Ban", f"m:act:ban:{target_id}"),
                  _btn("👢 Kick", f"m:act:kick:{target_id}")]]
    rows.append([_btn("📜 Rules", "m:rules")] + HOME_ROW)
    return _kb(rows)
def menu_page(page, conn, chat_id, user, is_admin_user=False):
    """(short text, keyboard) for one menu page. Ek page = ek topic, mix nahi."""
    uid = (user or {}).get("id")
    if page in ADMIN_PAGES and not is_admin_user:
        return "🛡️ Ye sirf admin ke liye hai.", back_keyboard()
    if page == "rules":
        return rules_text(conn, chat_id)[:900], back_keyboard()
    if page == "profile":
        row = conn.execute("SELECT xp FROM xp WHERE user_id=?", (uid,)).fetchone()
        xp = row[0] if row else 0
        name = (user or {}).get("first_name", "shinobi")
        uname = (user or {}).get("username", "")
        return card(f"👤 {name}", [
            f"Rank: {rank_for_xp(xp)} · XP: {xp}",
            f"User ID: `{uid}`" + (f" · @{uname}" if uname else ""),
            "Photo ke liye /photo bhejo."]), _kb([
            [_btn("🏆 Top XP", "m:top"), _btn("📜 Rules", "m:rules")], HOME_ROW])
    if page == "top":
        rows = conn.execute("SELECT name,xp FROM xp ORDER BY xp DESC LIMIT 10").fetchall()
        lines = [f"{i+1}. {n or 'shinobi'} — {x} XP ({rank_for_xp(x)})"
                 for i, (n, x) in enumerate(rows)]
        return card("🏆 Ani World Top", lines or ["Abhi koi XP nahi — group mein chat karo!"]), _kb([
            [_btn("👤 Profile", "m:profile")] + HOME_ROW])
    if page == "anime":
        return card("🎌 Anime Search", ["Likh ke bhejo:", "/anime naruto"]), back_keyboard()
    if page == "notes":
        rows = [r[0] for r in conn.execute(
            "SELECT name FROM notes WHERE chat_id=? ORDER BY name LIMIT 20", (chat_id,))]
        btns = [_btn("📝 " + n, f"m:note:{n}") for n in rows
                if len(("m:note:" + n).encode()) <= 60][:12]
        kb_rows = [btns[i:i+2] for i in range(0, len(btns), 2)]
        kb_rows.append([_btn("⬅️ Manage", "m:manage")] + HOME_ROW if is_admin_user else HOME_ROW)
        lines = [" ".join("#" + n for n in rows)] if rows else ["Abhi koi note nahi."]
        return card("📝 Notes", lines + ["Button dabao ya #naam bhejo."]), _kb(kb_rows)
    if page == "filters":
        rows = [r[0] for r in conn.execute(
            "SELECT keyword FROM filters WHERE chat_id=? ORDER BY keyword LIMIT 20", (chat_id,))]
        return card("🔎 Filters", ["• " + n for n in rows] or
                    ["Abhi koi filter nahi. Admin: /filter word reply"]), _kb([
            [_btn("⬅️ Manage", "m:manage")] + HOME_ROW if is_admin_user else HOME_ROW])
    if page == "remind":
        rows = conn.execute("SELECT text,due FROM reminders WHERE user_id=? AND done=0 "
                            "ORDER BY due LIMIT 5", (uid,)).fetchall()
        lines = [f"• {t}" for t, _ in rows] or ["Koi pending reminder nahi."]
        return card("⏰ Reminder", lines + ["Naya: /remind 10m chai"]), back_keyboard()
    if page == "about":
        return about_text(), _kb([
            [_btn("🛡️ Protection", "m:protection"), _btn("📋 Commands", "m:commands")],
            HOME_ROW])
    if page == "protection":
        return card("🛡️ Protection", [
            "✅ Captcha — button ya math, fail = kick",
            "🚨 Raid guard — zyada join = auto raid mode",
            "🧹 Anti-spam — link/flood/duplicate, strike par mute/ban",
            "🔒 Locks · 🌙 Night mode · 🐌 Slow mode",
            "⛔ Global ban + federation ban — har linked group mein block",
            "✅ Approved members guard se exempt · 🚫 Blocklist words",
            "📜 Admin log · 💾 Auto backup",
            "",
            "Setup: Add button dabao, phir admin rights do",
            "(Delete, Restrict, Ban). Bas, guard shuru."]), _kb([
            [_btn("🛡️ Admin Panel", "m:admin"), _btn("📋 Commands", "m:commands")],
            HOME_ROW])
    if page == "commands":
        return commands_text(), _kb([
            [_btn("🛡️ Admin", "m:admin"), _btn("🛡️ Protection", "m:protection")],
            HOME_ROW])
    if page == "admin":
        return card("🛡️ Admin Panel", ["Manage ya Security — button dabao 👇"]), admin_keyboard()
    if page == "manage":
        return card("🧭 Manage", ["Members, notes, filters, lists — sab button se."]), manage_keyboard()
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
            [_btn("🧭 Manage", "m:manage")] + _back_admin()])
    if page == "logs":
        rows = conn.execute("SELECT ts,action,actor,target FROM audit WHERE chat_id=? "
                            "ORDER BY id DESC LIMIT 10", (chat_id,)).fetchall()
        lines = [f"{time.strftime('%d %b %H:%M', time.gmtime(ts))} {a} actor {ac} target {tg}"
                 for ts, a, ac, tg in rows]
        return card("📜 Admin Log", lines or ["Abhi koi entry nahi."]), _kb([
            [_btn("🧭 Manage", "m:manage")] + _back_admin()])
    if page == "raid":
        on = raid_guard.in_raid(chat_id)
        return card("🚨 Raid Mode", [f"Abhi: {'ON' if on else 'OFF'}",
                    "ON = naye member text-only + captcha"]), _kb([
            [_btn("🚨 ON karo", "m:raid:on"), _btn("✅ OFF karo", "m:raid:off")],
            [_btn("🛡️ Security", "m:security")] + _back_admin()])
    if page == "approved":
        rows = approved_users(conn, chat_id)
        return card("✅ Approved Members",
                    [f"• `{u}`" for u in rows] or ["Koi approved nahi. /approve (reply/id)"]), _kb([
            [_btn("🧭 Manage", "m:manage")] + _back_admin()])
    if page == "blocklist":
        words = blockwords(conn, chat_id)
        return card("🚫 Blocklist", [
            "Words: " + (", ".join(words) if words else "khaali hai"),
            f"Action: {get_setting(conn,chat_id,'block_action','delete')}"
            " — Security page se badlo"]), _kb([
            [_btn("🛡️ Security", "m:security")] + _back_admin()])
    if page == "disabled":
        cur = disabled_cmds(conn, chat_id)
        return card("🚫 Disabled Commands",
                    [" ".join("/" + c for c in cur)] if cur
                    else ["Koi command band nahi hai."]), _kb([
            [_btn("🧭 Manage", "m:manage")] + _back_admin()])
    if page == "allowlist":
        doms = allowed_domains(conn, chat_id)
        return card("✅ Allowlist",
                    ["• " + d for d in doms] or ["Khaali hai. /allow youtube.com"]), _kb([
            [_btn("🧭 Manage", "m:manage")] + _back_admin()])
    if page == "fed":
        fed = chat_federation(conn, chat_id)
        if not fed:
            lines = ["Ye group kisi federation mein nahi hai.", "/newfed naam ya /joinfed fed_id"]
        else:
            lines = [f"{fed['name']} (`{fed['fed_id']}`)",
                     f"Linked groups: {len(fed_chats(conn, fed['fed_id']))}"
                     f" · Fed bans: {len(fed_bans(conn, fed['fed_id']))}"]
        return card("🌐 Federation", lines), _kb([
            [_btn("🧭 Manage", "m:manage")] + _back_admin()])
    return main_menu_text(), main_keyboard()  # home / unknown page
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
    cmds = [{"command": c, "description": d} for c, d in COMMANDS]
    for scope in (None, {"type": "all_private_chats"}, {"type": "all_group_chats"},
                  {"type": "all_chat_administrators"}):
        kw = {"commands": cmds}
        if scope: kw["scope"] = scope
        results[f"commands:{scope['type'] if scope else 'default'}"] = api_func("setMyCommands", **kw)
    return results

pending_captcha = {}  # (chat_id,user_id) -> (answer, expiry_ts)
_afk_cooldown = {}  # (chat_id,afk_user_id) -> last auto-reply ts (spam rokne ke liye)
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

def sweep_reminders(conn, now=None):
    for rid,chat_id,uid,text in due_reminders(conn,now):
        conn.execute("UPDATE reminders SET done=1 WHERE id=?",(rid,)); conn.commit()
        send(chat_id,f"⏰ Reminder: {text}",reply=False)
def sweep_giveaways(conn, now=None):
    now=now or time.time()
    for gid,chat_id,prize in conn.execute(
            "SELECT id,chat_id,prize FROM giveaways WHERE status='open' AND ends_at<=?",(int(now),)).fetchall():
        winner=draw_giveaway(conn,gid)
        if winner:
            send(chat_id,card("🎁 Giveaway Result",[f"Prize: {prize}",f"🏆 Winner: {winner[1]} (ID {winner[0]})"]),reply=False)
        else:
            conn.execute("UPDATE giveaways SET status='drawn' WHERE id=?",(gid,)); conn.commit()
            send(chat_id,f"🎁 Giveaway ({prize}) khatam — koi entry nahi aayi.",reply=False)

def _handle(msg, conn, edited=False):
    chat = msg.get("chat", {}); chat_id = chat.get("id")
    user = msg.get("from", {}); uid = user.get("id")
    text = msg.get("text", "") or ""
    if not chat_id or not uid:
        return
    _REPLY_CTX.clear(); _REPLY_CTX.update(chat_id=chat_id, message_id=msg.get("message_id"))
    # member details: record everyone the bot sees
    if chat.get("type") in ("group","supergroup"):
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
            if OWNER_ID: send(OWNER_ID,f"⚠️ Ani World raid warning: chat {chat_id}, {count} joins in {RAID_WINDOW}s.",no_buttons=True,raw=True)
        if level=="raid":
            log_admin(f"🚨 RAID MODE chat {chat_id}: {count} joins/{RAID_WINDOW}s, {RAID_MODE_SECONDS}s",conn,chat_id,0,m["id"],"raid-mode")
            if OWNER_ID: send(OWNER_ID,f"🚨 RAID MODE ON chat {chat_id} ({count} joins/{RAID_WINDOW}s). Naye member text-only + captcha.",no_buttons=True,raw=True)
            send(chat_id,"🚨 Raid protection ON hai. Naye members ko verify karna hoga.")
        if is_approved(conn,chat_id,m["id"]):
            # approved member: captcha nahi, seedha verified (raid mein bhi)
            upsert_member(conn,chat_id,m,verified=True)
            if get_setting(conn,chat_id,"welcome")=="on":
                send_banner(chat_id, welcome_text(conn,chat_id,m,chat), reply_markup=_kb([[_btn("📜 Rules","m:rules")]+HOME_ROW]))
        elif get_setting(conn,chat_id,"captcha")=="on" or raid_guard.in_raid(chat_id):
            a, b, ans = captcha()
            pending_captcha[(chat_id, m["id"])] = (ans, time.time()+CAPTCHA_SECONDS)
            wtext=welcome_text(conn,chat_id,m,chat)
            verify_kb=_kb([[_btn("✅ Main human hoon", f"m:verify:{m['id']}")]])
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
                send_banner(chat_id, welcome_text(conn,chat_id,m,chat), reply_markup=_kb([[_btn("📜 Rules","m:rules")]+HOME_ROW]))
    if (chat_id, uid) in pending_captcha and text.strip().isdigit():
        ans,expiry=pending_captcha[(chat_id, uid)]
        if int(text.strip()) != ans and time.time()<=expiry:
            send(chat_id, "❌ Galat jawab, dobara try karo — ya ✅ button dabao.")
            return
        pending_captcha.pop((chat_id, uid),None)
        if int(text.strip()) == ans and time.time()<=expiry:
            upsert_member(conn,chat_id,user,verified=True)
            api("restrictChatMember",chat_id=chat_id,user_id=uid,permissions=FULL_PERMS)
            send(chat_id, f"✅ Verified, {user.get('first_name','')}! Ani World mein swagat hai.")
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
        send_banner(chat_id, main_menu_text(), reply_markup=main_keyboard())
    elif cmd == "/rules":
        send(chat_id, rules_text(conn,chat_id)[:900], reply_markup=back_keyboard())
    elif cmd in ("/help", "/menu"):
        send(chat_id, main_menu_text(), reply_markup=main_keyboard())
    elif cmd == "/ping":
        send(chat_id, card("🏓 Pong", ["Sentinel online hai. 🛡️"]))
    elif cmd == "/commands":
        send(chat_id, commands_text(), reply_markup=back_keyboard())
    elif cmd in ("/about", "/info"):
        kb = menu_page("about", conn, chat_id, user)[1]
        if not _ok(send_photo(chat_id, logo_photo(), about_text(), reply_markup=kb)):
            send(chat_id, about_text(), reply_markup=kb)
    elif cmd == "/id":
        t = reply.get("from") or user
        send_profile_photo(chat_id, t.get("id"),
                           id_text(chat_id, t.get("id"), t.get("username", "")),
                           reply_markup=member_keyboard(t.get("id"),
                               chat.get("type") in ("group","supergroup") and is_admin(chat_id, uid)))
    elif cmd in ("/photo", "/profile", "/dp", "/me"):
        t = user if cmd == "/me" else (reply.get("from") or user)
        send_profile_photo(chat_id, t.get("id"), profile_caption(conn, chat_id, t),
                           reply_markup=member_keyboard(t.get("id"),
                               chat.get("type") in ("group","supergroup") and is_admin(chat_id, uid)))
    elif cmd == "/rank":
        row = conn.execute("SELECT xp FROM xp WHERE user_id=?", (target or uid,)).fetchone()
        xp = row[0] if row else 0
        send(chat_id, card("🏆 Rank", [f"XP: {xp} · Rank: {rank_for_xp(xp)}"]),
             reply_markup=member_keyboard(target or uid))
    elif cmd == "/top":
        text, kb = menu_page("top", conn, chat_id, user)
        send(chat_id, text, reply_markup=kb)
    elif cmd == "/admins":
        r = api("getChatAdministrators", chat_id=chat_id)
        admins = [a.get("user", {}) for a in ((r or {}).get("result") or [])]
        send(chat_id, card("🛡️ Admins",
             [f"• {a.get('first_name','shinobi')}" + (f" @{a['username']}" if a.get("username") else "")
              for a in admins] or ["Admin list nahi mili (group mein try karo)."]),
             reply_markup=_kb([[_btn("🛡️ Admin Panel", "m:admin")] + HOME_ROW]))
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
                send(OWNER_ID, f"🚨 Ani World report: chat {chat_id}, target {target}, by {uid} — {reason}",no_buttons=True,raw=True)
    elif cmd in ("/member","/whois"):
        send_profile_photo(chat_id, target or uid, member_text(conn,chat_id,target or uid),
                           reply_markup=member_keyboard(target or uid,
                               chat.get("type") in ("group","supergroup") and is_admin(chat_id, uid)))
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
                 f"\nGlobal bans: {q('SELECT COUNT(*) FROM gbans')}"
                 f"\nLast backup: {os.path.basename(backups[-1]) if backups else 'none yet'} ({len(backups)} kept)",
                 reply_markup=admin_keyboard())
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
    elif cmd in ("/notes","/get","/filters","/locks","/locktypes","/remind","/reminders","/join"):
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
                 reply_markup=_kb([[_btn("📝 Notes","m:notes")]+HOME_ROW]))
        elif cmd=="/remind":
            secs=parse_duration(args[0]) if args else 0
            if not secs or len(args)<2:
                send(chat_id,"Use: /remind 10m chai peeni hai  (10m, 2h, 3d, 1w)")
            else:
                add_reminder(conn,chat_id,uid," ".join(args[1:]),time.time()+secs)
                send(chat_id,f"⏰ Reminder set — {format_duration(secs)} baad yaad dila dunga.")
        elif cmd=="/reminders":
            rows=conn.execute("SELECT text,due FROM reminders WHERE user_id=? AND done=0 ORDER BY due LIMIT 10",(uid,)).fetchall()
            send(chat_id, card("⏰ Reminders", [f"• {t} — {time.strftime('%d %b %H:%M UTC',time.gmtime(d))}" for t,d in rows] or ["Koi pending reminder nahi."]))
        elif cmd=="/join":
            gid=int(args[0]) if args and args[0].isdigit() else 0
            send(chat_id, "🎁 Giveaway join ho gaya, best of luck!" if gid and join_giveaway(conn,gid,user)
                 else "Giveaway nahi mila ya band ho chuka hai.")
    elif cmd in ("/save","/clearnote","/filter","/stop","/lock","/unlock","/setrules",
                 "/welcome","/setwelcome","/goodbye","/setgoodbye","/poll","/giveaway","/draw"):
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
        elif cmd=="/poll":
            question,options=parse_poll(body)
            if not question: send(chat_id,"Use: /poll Sawal? | Option A | Option B")
            else:
                api("sendPoll",chat_id=chat_id,question=question,options=[{"text":o} for o in options],
                    is_anonymous=False,reply_markup=_kb([HOME_ROW]))
        elif cmd=="/giveaway":
            secs=parse_duration(args[0]) if args else 0
            prize=" ".join(args[1:])
            if not secs or not prize: send(chat_id,"Use: /giveaway 60 prize naam  (60 = minutes, ya 2h/1d)")
            else:
                gid=create_giveaway(conn,chat_id,prize,time.time()+secs,uid)
                send(chat_id,card("🎁 Giveaway",[f"Prize: {prize}",f"Time: {format_duration(secs)}",
                    f"Join: /join {gid} ya button dabao"]),
                    reply_markup=_kb([[_btn("🎁 Join Giveaway",f"giveaway:join:{gid}")],HOME_ROW]))
                log_admin(f"Giveaway {gid} chat {chat_id} prize {prize}",conn,chat_id,uid,0,"giveaway")
        elif cmd=="/draw":
            gid=int(args[0]) if args and args[0].isdigit() else 0
            winner=draw_giveaway(conn,gid) if gid else None
            send(chat_id,f"🏆 Giveaway winner: {winner[1]} (ID {winner[0]})" if winner
                 else "Winner nahi mila — entries hain ya id sahi hai?")
    elif cmd in ("/members","/logs","/raidmode","/settings","/antilink","/captcha"):
        if chat.get("type")=="private" or not is_admin(chat_id,uid):
            send(chat_id,"Admin only (group mein)."); return
        if cmd in ("/members","/logs","/raidmode","/settings"):
            if cmd=="/raidmode":
                mode=(args[0].lower() if args else "status")
                if mode in ("on","off"):
                    raid_guard.set_raid(chat_id,mode=="on")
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
    elif cmd == "/afk":
        set_afk(conn, user, " ".join(args)[:200])
        send(chat_id, "💤 AFK set ho gaya. Koi mention/reply karega to bata dunga; "
                      "tumhara agla message AFK hata dega.")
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
                f"Naam: {' '.join(args) or 'Ani World Federation'}",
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
                send(chat_id, f"Use: {cmd} rank (sahi command naam do, /commands dekho)")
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
        # AFK: apna message = wapas aa gaye
        if not edited:
            was_afk = clear_afk(conn, uid)
            if was_afk:
                mins = max(0, int((time.time() - was_afk["since"]) // 60))
                send(chat_id, f"👋 Welcome back, {user.get('first_name','shinobi')}! "
                              f"AFK hat gaya ({mins} min baad).", reply=False, no_buttons=True)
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
                api("deleteMessage",chat_id=chat_id,message_id=msg["message_id"]); return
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
                     + (f" ({secs//60} min)" if secs else "")+" /rules dekho.", reply=False)
                return
        if not edited:  # AFK auto-reply: reply ya @mention par, 60s cooldown
            afk_rows=[]
            if target and target != uid:
                row=get_afk(conn,target)
                if row: afk_rows.append(row)
            for name in re.findall(r"@([A-Za-z0-9_]{3,})", text):
                row=get_afk(conn,username=name)
                if row and row["user_id"] != uid and row not in afk_rows:
                    afk_rows.append(row)
            for row in afk_rows[:2]:
                key=(chat_id,row["user_id"])
                if time.time()-_afk_cooldown.get(key,0) >= 60:
                    _afk_cooldown[key]=time.time()
                    send(chat_id, afk_text(row), reply=False, no_buttons=True)
        if text.startswith("#") and len(text)>1:
            note=get_note(conn,chat_id,text[1:].split()[0])
            if note: send(chat_id,note,raw=True)
        else:
            freply=match_filter(conn,chat_id,text)
            if freply: send(chat_id,fill_placeholders(freply,user,chat),raw=True)
        gain = xp_for_message(text)
        if gain:
            add_xp(conn, uid, gain, user.get("first_name", ""))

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

def edit_menu(msg, text, keyboard):
    """Submenu = wahi message edit, naya message nahi (mix band)."""
    chat_id=(msg.get("chat") or {}).get("id"); mid=msg.get("message_id")
    if msg.get("photo"):
        r=api("editMessageCaption",chat_id=chat_id,message_id=mid,
              caption=text[:1024],reply_markup=keyboard)
    else:
        r=api("editMessageText",chat_id=chat_id,message_id=mid,
              text=text,reply_markup=keyboard)
    if _ok(r) or "not modified" in str((r or {}).get("description","")):
        return True
    send(chat_id,text,reply=False,reply_markup=keyboard)  # purana message edit na ho to fallback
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
    if data.startswith("giveaway:join:"):
        api("answerCallbackQuery", callback_query_id=cb.get("id"))
        gid=int(data.rsplit(":",1)[1])
        send(chat_id, "🎁 Giveaway join ho gaya, best of luck!" if join_giveaway(conn,gid,user)
             else "Giveaway band ho chuka hai.")
        return
    if data.startswith("m:verify:"):
        target_id=int(data.rsplit(":",1)[1])
        if uid != target_id:
            api("answerCallbackQuery", callback_query_id=cb.get("id"),
                text="Ye button naye member ke liye hai.", show_alert=True); return
        api("answerCallbackQuery", callback_query_id=cb.get("id"), text="✅ Verified!")
        if (chat_id,uid) in pending_captcha:
            pending_captcha.pop((chat_id,uid),None)
            upsert_member(conn,chat_id,user,verified=True)
            api("restrictChatMember",chat_id=chat_id,user_id=uid,permissions=FULL_PERMS)
            log_admin(f"Verified (button) chat {chat_id} user {uid}",conn,chat_id,uid,uid,"verified")
            edit_menu(msg, f"✅ Verified, {user.get('first_name','')}! Ani World mein swagat hai.",
                      _kb([HOME_ROW]))
        return
    # purane menu:* button bhi chalein
    legacy={"menu:rules":"rules","menu:about":"about","menu:help":"home",
            "menu:top":"top","menu:photo":"profile"}
    page=legacy.get(data, data[2:] if data.startswith("m:") else "home")
    # PM /connect: button PM mein, kaam connected group par
    eff_chat=chat_id
    if chat.get("type")=="private":
        eff_chat=get_connection(conn,uid) or chat_id
    admin_user = uid==OWNER_ID or is_admin(eff_chat,uid)
    toast=""
    def done(text,keyboard):
        api("answerCallbackQuery", callback_query_id=cb.get("id"),
            **({"text":toast} if toast else {}))
        edit_menu(msg,text,keyboard)
    # member card buttons
    if page.startswith(("member:","rankm:")):
        tid=int(page.split(":")[1]) if page.split(":")[1].lstrip("-").isdigit() else uid
        if page.startswith("rankm:"):
            row=conn.execute("SELECT xp FROM xp WHERE user_id=?",(tid,)).fetchone()
            xp=row[0] if row else 0
            done(card("🏆 Rank",[f"User ID: `{tid}`",f"XP: {xp} · Rank: {rank_for_xp(xp)}"]),
                 member_keyboard(tid,admin_user))
        else:
            done(as_card(member_text(conn,eff_chat,tid)),member_keyboard(tid,admin_user))
        return
    if page.startswith("note:"):
        note=get_note(conn,eff_chat,page[5:])
        done(note or "Note nahi mila.",_kb([[_btn("⬅️ Notes","m:notes")]+HOME_ROW]))
        return
    if page.startswith("act:") or page.startswith("actok:"):
        parts=page.split(":")
        action=parts[1] if len(parts)>1 else ""
        tid=int(parts[2]) if len(parts)>2 and parts[2].lstrip("-").isdigit() else 0
        if not admin_user or action not in ("warn","mute","unmute","ban","kick","approve"):
            toast="Ye sirf admin ke liye hai."
            done("🛡️ Ye sirf admin ke liye hai.",back_keyboard()); return
        if page.startswith("act:"):  # pehle confirm, galti se ban nahi
            done(card("⚠️ Confirm karo",[f"{action} — user `{tid}` par lagega?"]),
                 _kb([[_btn("✅ Haan, karo",f"m:actok:{action}:{tid}"),
                       _btn("❌ Cancel",f"m:member:{tid}")],HOME_ROW])); return
        if action=="warn":
            c=add_warn(conn,eff_chat,tid,1); toast=f"Warn {c}/3"
            if c>=3:
                api("restrictChatMember",chat_id=eff_chat,user_id=tid,
                    permissions={"can_send_messages":False},until_date=int(time.time())+3600)
        elif action=="mute":
            api("restrictChatMember",chat_id=eff_chat,user_id=tid,
                permissions={"can_send_messages":False}); toast="Muted"
        elif action=="unmute":
            api("restrictChatMember",chat_id=eff_chat,user_id=tid,permissions=FULL_PERMS)
            toast="Unmuted"
        elif action=="ban":
            api("banChatMember",chat_id=eff_chat,user_id=tid); toast="Banned"
        elif action=="kick":
            api("banChatMember",chat_id=eff_chat,user_id=tid)
            api("unbanChatMember",chat_id=eff_chat,user_id=tid,only_if_banned=True)
            toast="Kicked"
        elif action=="approve":
            if is_approved(conn,eff_chat,tid):
                unapprove_user(conn,eff_chat,tid); toast="Approval hat gaya"
            else:
                approve_user(conn,eff_chat,tid,uid); toast="Approved"
        log_admin(f"Button {action} chat {eff_chat} target {tid} by {uid}",
                  conn,eff_chat,uid,tid,action)
        done(card("✅ Ho gaya",[f"{action} — user `{tid}`",toast]),
             member_keyboard(tid,admin_user)); return
    if page.startswith("tog:"):
        key=page[4:]
        if key in ("antilink","captcha","welcome","goodbye","clean","night") and admin_user:
            default="off" if key in ("goodbye","clean","night") else "on"
            new="off" if get_setting(conn,eff_chat,key,default)=="on" else "on"
            set_setting(conn,eff_chat,key,new); toast=f"{key}: {new}"
            log_admin(f"{key}={new} chat {eff_chat} by {uid}",conn,eff_chat,uid,0,"setting")
        page="settings"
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
            raid_guard.set_raid(eff_chat,on)
            toast="Raid mode "+("ON" if on else "OFF")
            log_admin(f"Raid mode {toast} chat {eff_chat} by {uid}",conn,eff_chat,uid,0,"raidmode")
        page="raid" if page in ("raid:on","raid:off") else "security"
    text,keyboard=menu_page(page,conn,eff_chat,user,is_admin_user=admin_user)
    done(text,keyboard)

def main():
    if not TOKEN:
        raise SystemExit("BOT_TOKEN env missing")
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
        try: sweep_captcha(conn); sweep_reminders(conn); sweep_giveaways(conn)
        except Exception as e: print(f"[sweep] {e}",flush=True)
        if BACKUP_INTERVAL_HOURS>0 and time.time()-last_backup >= BACKUP_INTERVAL_HOURS*3600:
            try:
                path=backup_db(conn); last_backup=time.time()
                log_admin(f"Auto backup {os.path.basename(path)}",conn,0,0,0,"backup")
            except Exception as e: print(f"[backup] {e}",flush=True); last_backup=time.time()
        r = api("getUpdates", offset=offset, timeout=10,
                allowed_updates=["message","edited_message","callback_query"])
        if not r or not r.get("ok"):
            time.sleep(5); continue
        for upd in r.get("result", []):
            offset = upd["update_id"] + 1
            try:
                if upd.get("callback_query"):
                    handle_callback(upd["callback_query"], conn)
                elif upd.get("edited_message"):
                    handle(upd["edited_message"], conn, edited=True)
                elif upd.get("message"):
                    handle(upd["message"], conn)
            except Exception as e:
                print(f"[handle] error: {e}", flush=True)

if __name__ == "__main__":
    main()
