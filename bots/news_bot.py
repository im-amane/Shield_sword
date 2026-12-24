"""Ani World News Bot — Ani World. Token sirf host env mein."""
import json,os,time,urllib.request
TOKEN=os.environ.get("BOT_TOKEN","")
OWNER_ID=int(os.environ.get("OWNER_ID","0") or 0)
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
def gate_next(uid,chain):
    """Agla missing chat; sab joined to None. Check fail = skip (fail-open)."""
    if OWNER_ID and uid==OWNER_ID: return None
    for sym,name,uname in chain:
        r=api("getChatMember",chat_id="@"+uname,user_id=uid)
        if not r or not r.get("ok"): continue
        st=(r.get("result") or {}).get("status","")
        if st not in ("member","administrator","creator"): return (sym,name,uname)
    return None
def gate_card(missing,why):
    sym,name,uname=missing
    text=(f"<b>{sym} {name} Join Karo</b>\n{why}\n\n"
          f"<blockquote>{sym} <b>{name}</b>\n"
          "✅ Join karke <b>Joined — Check</b> dabao</blockquote>")
    return text,kb([[{"text":f"{sym} Join {name}","url":f"https://t.me/{uname}"}],
        [btn("✅ Joined — Check","gatecheck")],
        [OWNER_BTN,btn("✖ Cancel","cancel")]])

CHAIN=[("📣","Announcements","AniWorldAnnouncements"),
       ("💬","We Are Sword","weare_sword"),
       ("📢","AniWorld Updates","AniWorldUpdates"),
       ("📰","Anime News","AniWorld_AnimeNews"),
       ("🆘","Support","you_know_support"),
       ("🎧","Ask and Listen","ask_and_listen")]
CHANNELS=["@AniWorldUpdates","@AniWorld_AnimeNews","@AniWorldAnnouncements"]
def start_text():
    return ("<b>📰 Ani World News</b>\n"
            "Anime news aur updates, seedha channel par.\n\n"
            "<blockquote>⚡ <b>Quick Start</b>\n"
            "• /latest — Taaza posts\n• /help — Help</blockquote>")
def start_kb():
    return kb([[{"text":"📢 Updates","url":"https://t.me/AniWorldUpdates"},
                {"text":"📰 Anime News","url":"https://t.me/AniWorld_AnimeNews"}],
               [{"text":"📣 Announcements","url":"https://t.me/AniWorldAnnouncements"},
                {"text":"💬 We Are Sword","url":"https://t.me/weare_sword"}],
               [OWNER_BTN,btn("✖ Cancel","cancel")]])
def handle(msg):
    chat=(msg.get("chat") or {}).get("id"); uid=(msg.get("from") or {}).get("id")
    text=(msg.get("text") or "").strip()
    if not chat or not text.startswith("/"): return
    cmd=text.split()[0].split("@")[0].lower(); arg=text[len(text.split()[0]):].strip()
    if cmd=="/post":  # owner: teeno channel par post
        if uid!=OWNER_ID: send(chat,"👑 Ye sirf owner ke liye hai."); return
        if not arg: send(chat,"Use: /post <text>"); return
        ok=sum(1 for c in CHANNELS if (api("sendMessage",chat_id=c,text=arg,parse_mode="HTML") or {}).get("ok"))
        send(chat,f"📢 Post ho gaya: {ok}/3 channel."); return
    missing=gate_next(uid,CHAIN)
    if missing:
        t,k=gate_card(missing,"News bot use karne ke liye ye join karna hai.")
        send(chat,t,k); return
    send(chat,start_text(),start_kb())
def handle_callback(cb):
    msg=cb.get("message") or {}; chat=(msg.get("chat") or {}).get("id")
    uid=(cb.get("from") or {}).get("id"); data=cb.get("data") or ""
    if data=="cancel":
        api("answerCallbackQuery",callback_query_id=cb.get("id"),text="✖ Cancelled")
        api("deleteMessage",chat_id=chat,message_id=msg.get("message_id")); return
    missing=gate_next(uid,CHAIN)
    if missing:
        api("answerCallbackQuery",callback_query_id=cb.get("id"),text="Abhi join nahi dikha.",show_alert=True)
        t,k=gate_card(missing,"News bot use karne ke liye ye join karna hai.")
        api("editMessageText",chat_id=chat,message_id=msg.get("message_id"),text=t,parse_mode="HTML",reply_markup=k); return
    api("answerCallbackQuery",callback_query_id=cb.get("id"),text="✅ Welcome!")
    api("editMessageText",chat_id=chat,message_id=msg.get("message_id"),text=start_text(),parse_mode="HTML",reply_markup=start_kb())
def main():
    if not TOKEN: print("BOT_TOKEN set karo (host env mein)"); return
    offset=0; print("News bot polling",flush=True)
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
