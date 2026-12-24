"""Ani World Character Bot — character name/details. Token sirf host env mein.
Special feature (/name, /collect) sirf AniWorld_AnimeNews members ke liye.
Data original short facts hai, koi copyrighted art/text nahi."""
import json,os,time,urllib.request
TOKEN=os.environ.get("BOT_TOKEN","")
OWNER_ID=int(os.environ.get("OWNER_ID","0") or 0)
GATE=("📰","Anime News","AniWorld_AnimeNews")
LINKS=[("📢","Updates","AniWorldUpdates"),("📰","Anime News","AniWorld_AnimeNews"),
 ("📣","Announcements","AniWorldAnnouncements"),("💬","We Are Sword","weare_sword"),
 ("🆘","Support","you_know_support"),("🎧","Ask and Listen","ask_and_listen")]
# name, series, role, trait (original one-line)
CHARACTERS=[
 ("Naruto Uzumaki","Naruto","Hero","Hokage banne ka sapna, kabhi haar nahi maanta"),
 ("Sasuke Uchiha","Naruto","Rival","Sharingan wala shaant badla-lene wala"),
 ("Monkey D. Luffy","One Piece","Captain","Rubber body, Pirate King ka sapna"),
 ("Roronoa Zoro","One Piece","Swordsman","Teen talwaar wala, raasta bhool jata hai"),
 ("Goku","Dragon Ball","Hero","Saiyan, ladne mein sabse aage"),
 ("Vegeta","Dragon Ball","Prince","Saiyan prince, garv hi pehchan"),
 ("Ichigo Kurosaki","Bleach","Soul Reaper","Badi talwaar, doston ke liye ladta hai"),
 ("Levi Ackerman","Attack on Titan","Captain","Sabse tez sipahi, safai pasand"),
 ("Mikasa Ackerman","Attack on Titan","Soldier","Scarf wali, Eren ki rakshak"),
 ("Gojo Satoru","Jujutsu Kaisen","Teacher","Aankhon par patti, sabse taqatwar"),
 ("Yuji Itadori","Jujutsu Kaisen","Hero","Sukuna ki ungli kha gaya ladka"),
 ("Tanjiro Kamado","Demon Slayer","Slayer","Paani wali talwaar, behen ko bachana hai"),
 ("Nezuko Kamado","Demon Slayer","Demon","Bamboo munh mein, phir bhi pyaari"),
 ("Saitama","One Punch Man","Hero","Ek punch mein khatm"),
 ("Light Yagami","Death Note","Student","Notebook se duniya badalne chala"),
 ("L Lawliet","Death Note","Detective","Meetha kha kar case solve karta hai"),
 ("Edward Elric","Fullmetal Alchemist","Alchemist","Chhota kad, bada dimaag"),
 ("Sailor Moon","Sailor Moon","Guardian","Chaand ki rakshak"),
 ("Hinata Hyuga","Naruto","Ninja","Byakugan wali, sharmili par mazboot"),
 ("Nami","One Piece","Navigator","Mausam padhne wali, paise pasand"),
]
def api(method,**params):
    if not TOKEN: return None
    req=urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}",
        data=json.dumps(params).encode(),headers={"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=35) as r: return json.loads(r.read())
    except Exception as e:
        print("[api]",method,e,flush=True); return None
def send(chat_id,text,kb=None):
    p=dict(chat_id=chat_id,text=text,parse_mode="HTML")
    if kb: p["reply_markup"]=kb
    return api("sendMessage",**p)
def kb(rows): return {"inline_keyboard":rows}
def btn(t,d): return {"text":t,"callback_data":d}
OWNER_BTN={"text":"👑 Owner","url":"https://t.me/im_amane"}
def cross_row(seed=None):
    i=(int(time.time())//3600 if seed is None else int(seed))%len(LINKS)
    return [{"text":f"{LINKS[(i+j)%len(LINKS)][0]} {LINKS[(i+j)%len(LINKS)][1]}",
             "url":f"https://t.me/{LINKS[(i+j)%len(LINKS)][2]}"} for j in range(2)]
def joined(uid):
    """True joined, False nahi, None check fail (fail-open)."""
    if OWNER_ID and uid==OWNER_ID: return True
    r=api("getChatMember",chat_id="@"+GATE[2],user_id=uid)
    if not r or not r.get("ok"): return None
    st=(r.get("result") or {}).get("status","")
    return st in ("member","administrator","creator") or bool((r.get("result") or {}).get("is_member"))
def gate_card():
    sym,name,uname=GATE
    text=(f"<b>{sym} {name} Join Karo</b>\n"
          "Character name feature ke liye ye ek join chahiye.\n\n"
          f"<blockquote>{sym} <b>{name}</b>\n"
          "✅ Join karke <b>Joined — Check</b> dabao</blockquote>")
    return text,kb([[{"text":f"{sym} Join {name}","url":f"https://t.me/{uname}"}],
        [btn("✅ Joined — Check","gatecheck")],
        [btn("⬅️ Back","home"),btn("✖ Cancel","cancel")]])
def start_text():
    return ("<b>🌸 Ani World Character</b>\n"
            "Collect kiye character ka name aur details yahan milega.\n\n"
            "<blockquote>⚡ <b>Quick Start</b>\n"
            "• /name gojo — Character dhundho\n"
            "• /collect — Collection list\n"
            "• /help — Help</blockquote>")
def start_kb():
    return kb([cross_row(),[OWNER_BTN,btn("✖ Cancel","cancel")]])
def find(query):
    q=query.strip().lower()
    if not q: return []
    return [c for c in CHARACTERS if q in c[0].lower() or q in c[1].lower()][:5]
def card(c):
    return (f"<b>🌸 {c[0]}</b>\n<blockquote>📺 <b>{c[1]}</b>\n"
            f"🎭 {c[2]}\n✨ {c[3]}</blockquote>")
def handle(msg):
    chat=(msg.get("chat") or {}).get("id"); uid=(msg.get("from") or {}).get("id")
    text=(msg.get("text") or "").strip()
    if not chat or not text.startswith("/"): return
    cmd=text.split()[0].split("@")[0].lower(); arg=text[len(text.split()[0]):].strip()
    if cmd in ("/name","/collect"):
        if joined(uid) is False:
            t,k=gate_card(); send(chat,t,k); return
        if cmd=="/collect":
            names="\n".join(f"🌸 {c[0]} — {c[1]}" for c in CHARACTERS)
            send(chat,f"<b>🌸 Collection</b>\n<blockquote>{names}</blockquote>",
                 kb([cross_row(),[btn("⬅️ Back","home"),btn("✖ Cancel","cancel")]])); return
        hits=find(arg)
        if not hits:
            send(chat,"🔎 Nahi mila. /name ke baad name ya series likho.",
                 kb([[btn("⬅️ Back","home"),btn("✖ Cancel","cancel")]])); return
        for c in hits: send(chat,card(c),kb([cross_row(),
            [btn("⬅️ Back","home"),btn("✖ Cancel","cancel")]]))
        return
    send(chat,start_text(),start_kb())
def handle_callback(cb):
    msg=cb.get("message") or {}; chat=(msg.get("chat") or {}).get("id")
    uid=(cb.get("from") or {}).get("id"); data=cb.get("data") or ""
    if data=="cancel":
        api("answerCallbackQuery",callback_query_id=cb.get("id"),text="✖ Cancelled")
        api("deleteMessage",chat_id=chat,message_id=msg.get("message_id")); return
    if data=="gatecheck" and joined(uid) is False:
        api("answerCallbackQuery",callback_query_id=cb.get("id"),text="Abhi join nahi dikha.",show_alert=True)
        t,k=gate_card()
        api("editMessageText",chat_id=chat,message_id=msg.get("message_id"),text=t,parse_mode="HTML",reply_markup=k); return
    api("answerCallbackQuery",callback_query_id=cb.get("id"),text="✅ Welcome!")
    api("editMessageText",chat_id=chat,message_id=msg.get("message_id"),
        text=start_text(),parse_mode="HTML",reply_markup=start_kb())
def main():
    if not TOKEN: print("BOT_TOKEN set karo (host env mein)"); return
    offset=0; print("Character bot polling",flush=True)
    while True:
        r=api("getUpdates",offset=offset,timeout=25,allowed_updates=["message","callback_query"]) or {}
        for up in r.get("result",[]):
            offset=max(offset,up["update_id"]+1)
            try:
                if up.get("callback_query"): handle_callback(up["callback_query"])
                elif up.get("message"): handle(up["message"])
            except Exception as e: print("update error",e,flush=True)
        time.sleep(1)
if __name__=="__main__": main()
