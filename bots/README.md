# Ani World Bots (6)

1. Sentinel — security + management (ye repo)
2. Peak Adventure — game
3. Music — voice chat music
4. News — `news_bot.py` (3 channel post)
5. Support — `support_bot.py` (ticket/FAQ/ask)
6. Character — `character_bot.py` (name/details, Anime News gate)

News/Support/Character: BotFather se alag bot banao, host env mein BOT_TOKEN + OWNER_ID dalo, bot ko saare 6 chats mein admin banao, file chalao.

Note: Ye independent sibling bots hain. Sentinel ka Railway start command (`python -m app.main`) inhe run nahi karta; inki alag deployment/token lagti hai.

Deployment note: har sibling bot ki alag service/token hogi; uski service
mein usi bot ka apna BOT_TOKEN + OWNER_ID dalo (Sentinel wala token dobara
use karne se getUpdates conflict hoga). Inhe is repository se hataya nahi
gaya hai kyunki inki bahari deployment ownership yahan se verify nahi
hoti; hatane se pehle confirm karo koi service in files se deploy nahi
ho rahi.
