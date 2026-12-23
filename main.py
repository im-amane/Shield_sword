"""Sentinel - Ani World Telegram security & management bot (stdlib only).

Rebuilt after the old app/ package was deleted from the repo, which left
main.py importing a missing module. One file, no dependencies: long
polling via urllib, SQLite for XP/warns/reports.

Env: BOT_TOKEN, OWNER_ID required. Optional: DATABASE_PATH,
MAIN_GROUP_URL, OWNER_CONTACT_URL, ADMIN_LOG_CHAT_ID, BAD_WORDS (comma list).
Secrets live only in host env vars - never in chat or GitHub.
"""
import json, os, random, re, sqlite3, time, urllib.request, urllib.error
from collections import defaultdict, deque

TOKEN = os.environ.get("BOT_TOKEN", "")
OWNER_ID = int(os.environ.get("OWNER_ID", "0") or 0)
DB_PATH = os.environ.get("DATABASE_PATH", "aniworld.sqlite3")
MAIN_GROUP_URL = os.environ.get("MAIN_GROUP_URL", "")
ADMIN_LOG_CHAT_ID = os.environ.get("ADMIN_LOG_CHAT_ID", "")
BAD_WORDS = [w.strip().lower() for w in os.environ.get("BAD_WORDS", "").split(",") if w.strip()]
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

# ---------- db ----------
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("CREATE TABLE IF NOT EXISTS xp(user_id INTEGER PRIMARY KEY, xp INTEGER DEFAULT 0, name TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS warns(chat_id INTEGER, user_id INTEGER, count INTEGER DEFAULT 0, PRIMARY KEY(chat_id,user_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER, reporter INTEGER, target INTEGER, reason TEXT, ts INTEGER)")
    return conn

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

def log_admin(text):
    if ADMIN_LOG_CHAT_ID:
        send(int(ADMIN_LOG_CHAT_ID), text)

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

HELP = ("🛡️ Sentinel commands\n/start /rules /id /rank /top /anime <name>\n"
        "/report (reply karke) - admin ko report\n"
        "Admin: /warn /unwarn /mute /unmute /ban /kick /unban /purge\n"
        "Owner: /panel")

pending_captcha = {}  # (chat_id,user_id) -> answer
flood = FloodGuard()

def handle(msg, conn):
    chat = msg.get("chat", {}); chat_id = chat.get("id")
    user = msg.get("from", {}); uid = user.get("id")
    text = msg.get("text", "") or ""
    if not chat_id or not uid:
        return
    # new members: welcome + captcha note
    for m in msg.get("new_chat_members", []) or []:
        if m.get("is_bot"):
            continue
        a, b, ans = captcha()
        pending_captcha[(chat_id, m["id"])] = ans
        send(chat_id, WELCOME.format(name=m.get("first_name", "shinobi")) +
             f"\nVerify: {a} + {b} = ? (jawab likho, 3 min)")
        api("restrictChatMember", chat_id=chat_id, user_id=m["id"],
            permissions={"can_send_messages": True})  # text only until verified is host-config dependent
    if (chat_id, uid) in pending_captcha and text.strip().isdigit():
        if int(text.strip()) == pending_captcha.pop((chat_id, uid)):
            send(chat_id, f"✅ Verified, {user.get('first_name','')}! Ani World mein swagat hai.")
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
            log_admin(f"🚨 Report chat {chat_id}: user {target} by {uid} — {reason}")
            if OWNER_ID:
                send(OWNER_ID, f"🚨 Ani World report: chat {chat_id}, target {target}, by {uid} — {reason}")
    elif cmd == "/panel":
        if uid != OWNER_ID:
            send(chat_id, "Owner only.")
        else:
            n = conn.execute("SELECT COUNT(*) FROM xp").fetchone()[0]
            r = conn.execute("SELECT COUNT(*) FROM reports").fetchone()[0]
            send(chat_id, f"🛡️ Sentinel Panel\nMembers with XP: {n}\nReports: {r}\n" + HELP)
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
        log_admin(f"{cmd} chat {chat_id} target {target} by {uid}")
    elif not cmd:
        # filters + XP (groups)
        if chat.get("type") in ("group", "supergroup") and uid != OWNER_ID:
            if contains_bad_word(text) or contains_link(text):
                if not is_admin(chat_id, uid):
                    api("deleteMessage", chat_id=chat_id, message_id=msg["message_id"])
                    send(chat_id, f"⚠️ {user.get('first_name','')}, link/bad word allowed nahi. /rules dekho.")
                    return
            if flood.check(uid):
                api("restrictChatMember", chat_id=chat_id, user_id=uid,
                    permissions={"can_send_messages": False}, until_date=int(time.time()) + 60)
                send(chat_id, "🌊 Flood — 60 second mute.")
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
    offset = 0
    while True:
        r = api("getUpdates", offset=offset, timeout=30)
        if not r or not r.get("ok"):
            time.sleep(5); continue
        for upd in r.get("result", []):
            offset = upd["update_id"] + 1
            try:
                if upd.get("message"):
                    handle(upd["message"], conn)
            except Exception as e:
                print(f"[handle] error: {e}", flush=True)

if __name__ == "__main__":
    main()
