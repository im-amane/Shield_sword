# Sentinel🛡️剣 — Telegram Channel + Group Security & Management

Dedicated Telegram security/management bot — **sirf 4 kaam**: (1) channel + group management,
(2) copyright-free protection, (3) security, (4) automation. Iske bahar kuch
nahi. Ek hi stdlib-only `main.py` — kuch install nahi karna, koi bhi free host
chalega (Python 3.10+).
GitHub About: `Sentinel — Telegram channel + group security, AI guard, copyright guard and automation bot (Python, stdlib only)`

> `app/main.py` sirf Railway start wrapper hai (`python -m app.main`); bot
> poora top-level `main.py` mein hai.

## Scope (4 areas)

### 1. 📢 Channel + group management
- **Channel jodo**: `/setchannel @username` ya channel ID (bot ko channel
  admin banao), ya `CHANNEL_ID` env default. `/channel` / `/channelstats` —
  title + members count (`getChat` + `getChatMemberCount`).
- **Channel post**: `/post text`, media message par reply karke `/post` =
  media copy channel par. `/channel post text` bhi chalta hai.
- **Scheduled posts**: `/schedule 2h text` ya `/schedule 18:30 text` (IST),
  `/scheduled` list, `/unschedule id` — time par auto-post. AI low risk par
  publish, medium par owner review alert, high risk par post **hold** hota hai;
  owner ke Approve/Reject button ke bina held post publish nahi hota.
- **Force-subscribe**: default **OFF**. Admin chahe to
  `/fsub on` — tab channel join kiye bina group message delete + join button
  warning (admin/approved exempt, API fail = fail-open).
- **Group management**: welcome banner + captcha, custom rules/welcome/goodbye,
  notes (`/save`, `#naam`), keyword filters (auto-reply), pin/promote/demote/
  title, invite link, member details (`/member`, `/whois`, `/id` profile photo
  ke saath), `/members`, `/logs`, `/stats`, PM `/connect` se group management,
  per-chat command disable/enable (core commands lockout-proof).

### 2. © Copyright-free protection
- **Copyright guard** (`/copyright on|off`, default on): piracy/torrent/magnet,
  episode-leak/download, obfuscated links (spaced/dot/hxxp), file-host episode
  share, episode media file name, link entities aur forward source — sab check,
  delete + strike ladder + audit log + owner alert (content forward nahi hota).
  `/allow domain` se exempt, admin/approved exempt.
  Sach: ye pattern guard hai — 100% copyright guarantee koi bot nahi de sakta;
  screenshot/screen-record rokna Telegram par hai.
- **DMCA report**: message par reply karke `/dmca reason` — owner ko report
  **🗑️ Message Delete** button ke saath jati hai.
- **Media guard** (`/mediaguard on|off`): same media (`file_unique_id`) dobara
  post ho to repost delete.
- **Forward lock**: `/lock forward` — forwarded content band.
- **Post protection** (`/protect on|off`): bot ke channel posts
  `protect_content` ke saath — forward/save restricted.
- Inline **© Copyright** page: guard status + toggles button se.

### 3. 🛡️ Security
- Button + math CAPTCHA (fail/timeout = kick, rejoin kar sakta hai), raid guard
  (join-velocity par owner alert, auto raid mode, unauthorised bots kicked).
- Automated guard: link/bad-word/mention/caps/duplicate/flood/new-member-promo,
  edited messages bhi check, strikes: warn → 10m mute → 1h mute → ban.
- **AI security** (`ai_security.py`, hybrid): local heuristic risk scoring
  hamesha chalta hai (phishing/scam/impersonation/toxicity patterns). Host env
  mein `AI_API_KEY` ho to suspicious message hi OpenAI-compatible provider ko
  jata hai (sirf message text, user/chat data nahi), timeout/cache/rate-limit
  ke saath. Provider fail = heuristic + rule guard waise hi chalega. High risk
  (default 75+) = delete + strike ladder, medium (45+) = admin review alert
  audit log mein, message rehta hai. AI akela kabhi ban nahi karta. Per-group
  band karna ho to setting `ai_guard=off`. Channel post par bhi AI
  phishing/scam/impersonation check hota hai — owner ko explanation + delete
  button alert jata hai, lekin AI channel post auto-delete nahi karta.
  Scheduled post high-risk ho to owner review tak hold rehta hai. Provider
  response strictly validate hota hai; message prompt-injection ko instruction
  nahi mana jata, aur user/chat identity provider ko nahi jati.
- Content locks (sticker/photo/video/forward/poll wagera types), blocklist
  words with action (`delete|warn|mute|ban`), link allowlist, approvals
  (guard/locks/captcha se chhoot).
- Moderation (admin, reply-to-target): warn/unwarn (3 warn = 1h mute),
  mute/tmute, ban/tban, kick, unban, purge (max 100 messages).
- Global ban (`/gban` — har group mein join par block), federation
  (`/newfed`, `/joinfed`, `/fban` — ek ban sab linked groups mein), ban
  `/appeal` → owner, `/report` → owner action buttons ke saath, `/zombies`
  cleanup (Bot API poori member list nahi deta, sirf recorded members).

### Secure All preset
- **🛡️ Secure All** (`/secure` ya Group Admin button): ek tap mein
  anti-link/captcha/welcome/clean/night 23-7 IST/slow 5s/copyright+media
  guard/post protection ON + locks (links, forwards, inline, contacts, polls,
  location). Force-subscribe default OFF hai. `CHANNEL_ID` env set ho to wahi
  default channel banta hai; warna admin `/setchannel` se apna channel jodta
  hai — kisi ek community ka channel hardcoded nahi hai. Bot group mein admin
  bante hi ye preset auto lag jata hai; har setting baad mein button/command se
  manual badal sakte ho. Channel posts audit log mein jate hain; copyright,
  duplicate media ya AI risk par owner alert **Post Delete** button ke saath.

### 4. ⚙️ Automation
- Night mode (IST), slow mode, clean join/leave messages, scheduled channel
  posts, auto backup (integrity-checked SQLite snapshot + rotation, owner
  `/backup` file DM mein), audit log + optional `ADMIN_LOG_CHAT_ID` channel.
- **Ek owner, baaki sab bot**: configured owner ke alawa dusra admin zaruri nahi —
  welcome+CAPTCHA, rules, notes/filters auto-reply, approvals, member details,
  stats, pin/unpin sab bot sambhalta hai. **Daily owner report** roz subah
  9 baje IST ke baad auto DM (`/dailyreport` se kabhi bhi), **weekly zombie
  cleanup** auto (left/deleted records), manual override hamesha /panel buttons se.
- **Professional banner look**: har reply — command, menu, moderation, error,
  automated notice, owner/audit report — upar category banner picture
  (home/security/management/channel/copyright/help/owner/
  welcome/alert), neeche saaf caption card + inline buttons (2 per row,
  back/home). Submenu wahi photo message par banner swap + caption edit
  karta hai. Photo fail ho to text fallback, lambi details caption ke neeche
  poori aati hain. Banner pehli baar upload hokar Telegram file_id cache se
  chalta hai, isliye har reply slow nahi hota. `/start`/`/help`
  par short professional look: banner + 2-line intro + ⚡ Quick Start
  quote-block + buttons — **➕ Add Sentinel to Group** (full-width upar),
  📝 Help Center | 🛡️ About Sentinel, 👑 Owner (`OWNER_USERNAME` se
  configurable) | ✖ Cancel (menu band).
  About page bhi professional quote-block style mein hai. Har page par ⬅️ Back + ✖ Cancel button. Submenu wahi message edit karta
  hai, har page par back + **🏠 Home**. **🛡️ Admin Panel**: Manage, Security,
  Settings (copyright/fsub/protect/media-guard समेत saare toggles), Locks,
  Channel, © Copyright — sab button se on/off. PM `/connect` ke baad panel
  buttons PM se group par kaam karte hain.
- **Bot profile auto-set on startup**: name, about/description, short
  description aur poora command menu (98 commands,
  default/private/group/admin scopes; owner commands sirf owner chat scope mein). Bot ki apni profile photo sirf
  BotFather se lagti hai (`/setuserpic`); logo `assets_data.py` mein embedded
  hai. Welcome banner + `/about` logo photo ke saath, photo na mile to text
  fallback. Replies threaded hain.

## Commands (98)

### 👤 Sab ke liye
| Command | Kaam |
|---|---|
| `/start` | Menu kholo |
| `/help` | Madad + menu |
| `/commands` | Saare commands (short mein) |
| `/about` | Bot ke baare mein |
| `/info` | Bot ke baare mein |
| `/rules` | Group ke rules dekho |
| `/id` | Apni + chat ki ID dekho |
| `/member` | Member ki jaankari (reply karo) |
| `/whois` | Member ki jaankari (reply karo) |
| `/report` | Admin ko report (reply karo) |
| `/dmca` | Copyright report (reply karo) |
| `/notes` | Saved notes dekho |
| `/get` | Note kholo: /get naam |
| `/filters` | Auto-reply words dekho |
| `/locks` | Band cheezein dekho |
| `/locktypes` | Kya-kya band ho sakta hai |
| `/stats` | Group ki stats dekho |
| `/appeal` | Ban hatane ki appeal bhejo |
| `/connect` | PM se group chalao |
| `/disconnect` | PM connection band karo |
| `/ping` | Bot online hai ya nahi |

Alias (menu mein nahi, phir bhi chalte hain): `/menu` = `/help`, `/admins` = admin list.

Har command ki short description `/commands` mein milti hai. Owner commands
(👑) alag hain — sirf owner ko dikhte hain, baki sab ke liye user + admin
commands hain, taaki koi bhi apne group mein bot add karke use kar sake.

### 🛡️ Admin (group mein, ya PM `/connect` ke baad)
| Command | Kaam |
|---|---|
| `/save` | Note save karo: /save naam text |
| `/clearnote` | Note delete karo |
| `/filter` | Auto-reply set karo |
| `/stop` | Auto-reply band karo |
| `/lock` | Cheez band karo: /lock sticker |
| `/unlock` | Cheez kholo: /unlock sticker |
| `/setrules` | Group rules likho |
| `/welcome` | Welcome on/off karo |
| `/setwelcome` | Welcome message likho |
| `/goodbye` | Goodbye on/off karo |
| `/setgoodbye` | Goodbye message likho |
| `/warn` | Warning do (reply karo) |
| `/unwarn` | Ek warning hatao |
| `/mute` | Bolna band karo (reply karo) |
| `/tmute` | Kuch der mute: /tmute 2h |
| `/unmute` | Mute hatao |
| `/ban` | Group se bahar karo |
| `/tban` | Kuch der ban: /tban 3d |
| `/kick` | Baharkar wapas aane do |
| `/unban` | Ban hatao |
| `/purge` | Bahut saare message delete karo |
| `/members` | Members ki list dekho |
| `/logs` | Admin kaam ka log dekho |
| `/raidmode` | Raid mode on/off karo |
| `/settings` | Saari settings dekho |
| `/secure` | Ek tap mein full security ON |
| `/antilink` | Link band/chalu karo |
| `/captcha` | Naye member check on/off |
| `/night` | Raat ko chat band: /night 23-7 |
| `/slow` | Slow chat: /slow 10 |
| `/clean` | Join/leave message saaf karo |
| `/allow` | Link allow karo: /allow site.com |
| `/unallow` | Allowed link hatao |
| `/allowlist` | Allowed links dekho |
| `/approve` | Bharosemand member banao |
| `/unapprove` | Bharosa hatao |
| `/approved` | Bharosemand members dekho |
| `/pin` | Message upar chipkao |
| `/unpin` | Pin hatao |
| `/pinned` | Pinned message dekho |
| `/promote` | Admin banao |
| `/demote` | Admin hatao |
| `/title` | Admin ka title likho |
| `/zombies` | Deleted/left members saaf karo |
| `/blockword` | Word band karo |
| `/unblockword` | Band word kholo |
| `/blocklist` | Band words dekho |
| `/blockaction` | Band word par kya ho |
| `/disable` | Command band karo |
| `/enable` | Command chalu karo |
| `/disabled` | Band commands dekho |
| `/invite` | Invite link banao |
| `/newfed` | Groups ka federation banao |
| `/joinfed` | Federation join karo |
| `/leavefed` | Federation chhodo |
| `/fedinfo` | Federation ki jaankari |
| `/fban` | Federation ke sab groups se ban |
| `/unfban` | Federation ban hatao |
| `/fbans` | Federation ban list dekho |
| `/setchannel` | Channel jodo: /setchannel @naam |
| `/channel` | Channel ki jaankari |
| `/channelstats` | Channel members gino |
| `/post` | Channel par post karo |
| `/schedule` | Post baad ke liye rakho |
| `/scheduled` | Rakhe hue posts dekho |
| `/unschedule` | Rakha post hatao |
| `/fsub` | Pehle channel join, phir chat |
| `/protect` | Post forward/save band karo |
| `/copyright` | Piracy link guard on/off |
| `/mediaguard` | Duplicate media guard on/off |

### 👑 Owner Panel (sirf owner)
`/panel` ya 👑 Owner button: bot wale groups/channels ki list, stats,
security alerts, moderation/audit logs, global bans, aur remote settings
**sirf security ke liye** (anti-link/captcha/copyright/media/night/clean).
Dusre groups ki chat content owner ko forward/surveil nahi hoti aur chhupa
full control bhi nahi hai — owner ki nazar = alerts + logs + stats, chat
padhna nahi. Group admin remote setting kabhi bhi badal sakta hai ya bot
hata sakta hai.

### 👑 Owner commands
| Command | Kaam |
|---|---|
| `/panel` | Owner panel (sirf owner) |
| `/backup` | Backup lo (sirf owner) |
| `/gban` | Har group se ban (sirf owner) |
| `/ungban` | Global ban hatao (sirf owner) |
| `/gbans` | Global ban list (sirf owner) |
| `/appeals` | Appeals dekho (sirf owner) |
| `/dailyreport` | Aaj ki owner report (sirf owner) |

## Setup
1. BotFather mein bot banao (`/newbot`), token lo. Group Privacy **off** karo
   (`/setprivacy`) taaki guard/filters saare messages par chalein.
2. Apna Telegram user ID pata karo (bot ko `/id` bhejo) — wahi `OWNER_ID` hai.
3. Env set karo (`.env.example` dekho) aur chalao:
   ```bash
   export BOT_TOKEN=<redacted>
   export OWNER_ID=<tumhara user id>
   python3 main.py
   ```
4. Bot ko group mein add karo (**➕ Add Sentinel to Group** button ya manually)
   aur admin rights do: **Delete Messages, Restrict Members, Ban Users**.
   Channel ke liye bot ko channel admin banao, phir group mein
   `/setchannel @username` — bas, management + guard shuru.

## Deployment guide (Railway)

### 1. Required variables — sirf ye 2 lazmi hain
| Variable | Required/Optional | Purpose | Default | Where to configure |
|---|---|---|---|---|
| `BOT_TOKEN` | REQUIRED | BotFather Telegram bot token | — | Railway Variables |
| `OWNER_ID` | REQUIRED | Owner ka numeric Telegram user ID | — | Railway Variables |

### 2. Optional + conditional variables (sab khali chhod sakte ho)
| Variable | Required/Optional | Purpose | Default | Where to configure |
|---|---|---|---|---|
| `OWNER_USERNAME` | Optional | Owner button ka username (bina `@`) | `im_amane` | Railway Variables |
| `BOT_USERNAME` | Internal/Optional | Bot username; khali ho to `getMe` se auto | auto | Railway Variables (sirf override) |
| `CHANNEL_ID` | Optional | Default channel `@name` ya `-100...` ID | — | Railway Variables |
| `ADMIN_LOG_CHAT_ID` | Optional | Admin/audit log chat numeric ID | — | Railway Variables |
| `BAD_WORDS` | Optional | Extra bad words, comma-separated | — | Railway Variables |
| `DATABASE_PATH` | Optional* | SQLite file path | `aniworld.sqlite3` | Railway Variables |
| `BACKUP_DIR` | Optional | Backup folder | `backups` | Railway Variables |
| `BACKUP_KEEP` | Optional | Kitne backups rakhe | `7` | Railway Variables |
| `BACKUP_INTERVAL_HOURS` | Optional | Auto backup ghante; `0`=band | `24` | Railway Variables |
| `RAID_WARN_JOINS` | Optional | Raid warning joins/window | `20` | Railway Variables |
| `RAID_JOINS` | Optional | Raid mode joins/window | `50` | Railway Variables |
| `RAID_WINDOW_SECONDS` | Optional | Raid window seconds | `60` | Railway Variables |
| `RAID_MODE_SECONDS` | Optional | Raid mode duration seconds | `600` | Railway Variables |
| `CAPTCHA_SECONDS` | Optional | Captcha verify time seconds | `180` | Railway Variables |
| `NEW_MEMBER_LINK_HOURS` | Optional | Naye member link restriction ghante | `24` | Railway Variables |
| `MEDIA_RETENTION_DAYS` | Optional | Duplicate-media history kitne din; `0`=hamesha | `90` | Railway Variables |
| `WELCOME_BANNER` | Optional | Welcome photo override (file_id/https URL/path) | embedded art | Railway Variables |
| `BOT_PROFILE_PHOTO` | Optional | Bot profile photo override | — | Railway Variables |
| `WELCOME_PHOTO_URL` | Optional (legacy) | `WELCOME_BANNER` ka purana alias | — | Mat do, naya naam use karo |
| `PROFILE_PHOTO_URL` | Optional (legacy) | `BOT_PROFILE_PHOTO` ka purana alias | — | Mat do, naya naam use karo |
| `AI_API_KEY` | Conditional | AI provider key; bina iske heuristic-only | — | Railway Variables |
| `AI_ENABLED` | Optional | Provider on/off `true`/`false` | auto (key se) | Railway Variables |
| `AI_BASE_URL` | Optional | OpenAI-compatible HTTPS endpoint | `https://api.openai.com/v1` | Railway Variables |
| `AI_MODEL` | Optional | Provider model naam | `gpt-4o-mini` | Railway Variables |
| `AI_PROVIDER_THRESHOLD` | Optional | Local risk itna ho tab provider bulaya jaye; kam=zyada coverage/cost | `25` | Railway Variables |
| `AI_REVIEW_THRESHOLD` | Optional | Risk 0-100 review alert | `45` | Railway Variables |
| `AI_ACTION_THRESHOLD` | Optional | Risk 0-100 delete+strike | `75` | Railway Variables |
| `AI_TIMEOUT_SECONDS` | Optional | Provider timeout 1-15s | `4` | Railway Variables |
| `AI_RATE_LIMIT_PER_MINUTE` | Optional | Provider calls/minute 1-600 | `30` | Railway Variables |
| `AI_CACHE_TTL_SECONDS` | Optional | AI cache 0-86400s | `3600` | Railway Variables |

\* `DATABASE_PATH` technically optional hai, lekin Railway par persistent
volume ke saath `/data/aniworld.sqlite3` strongly recommended hai, warna
restart/redeploy par data reset ho sakta hai.

**Internal/automatic — kuch dena nahi:** `BOT_USERNAME` `getMe` se aata hai,
banner file_id cache aur saari tables/state SQLite mein auto banti hain.
`PORT` zaruri nahi (bot long-polling hai). Railway ke `RAILWAY_*` variables
code nahi padhta. Banner images embedded hain — upload kuch nahi karna.

**Ab zaruri nahi / purane naam:** `WELCOME_PHOTO_URL`, `PROFILE_PHOTO_URL`
(legacy alias, sirf purane setup ke liye), aur pehle hataye gaye
`GAME_BOT_URL`, `MUSIC_BOT_USERNAME`, `MUSIC_REPO_URL`, `GATE_CHAT`,
`GATE_URL`, `MAIN_GROUP_URL` — ye code ab padhta hi nahi, Railway se hata do.

### 3. Railway setup (copyable checklist)
1. Railway mein is repo se **ek hi** service banao. Start command
   `railway.json` se auto hai: `python -m app.main` (Python 3.12 pin hai).
2. Service → Variables mein ye paste karke asli values bharo:
   ```text
   BOT_TOKEN=<BotFather token>
   OWNER_ID=<apna numeric Telegram user ID>
   DATABASE_PATH=/data/aniworld.sqlite3
   BACKUP_DIR=/data/backups
   ```
3. Persistent data chahiye to service mein Volume add karke mount path
   `/data` rakho. Volume nahi hai to `DATABASE_PATH`/`BACKUP_DIR` hata do —
   bot default path par chalega, bas restart par data reset ho sakta hai.
4. AI provider chahiye to sirf ye aur add karo (warna skip):
   ```text
   AI_API_KEY=<provider key>
   ```
   Baaki `AI_*` defaults sahi hain; model/endpoint badalna ho tabhi do.
5. Deploy karo. Ek hi token par **ek hi** polling service chalao — do
   services same `BOT_TOKEN` par hongi to Telegram `getUpdates` conflict hoga.

### 4. Bot token + Owner ID
- Token: Telegram par @BotFather → `/newbot` → token copy karke sirf
  Railway Variables mein dalo. Group Privacy off karo (`/setprivacy`).
- Owner ID: apna numeric ID hai, `@username` nahi. Bot ko `/id` bhejo ya
  kisi ID bot se pata karo, wahi number `OWNER_ID` mein dalo.

### 5. AI provider configuration
Bina key ke local heuristic + rule guard hamesha chalta hai. `AI_API_KEY`
dalte hi sirf suspicious messages OpenAI-compatible provider ko jate hain
(sirf message text — user/chat ID nahi). Provider fail/timeout/malformed
response par heuristic fallback hai, bot crash nahi hota. Dusra provider ho
to `AI_BASE_URL` (HTTPS) + `AI_MODEL` uske hisab se do.

### 6. Database configuration
SQLite hai, koi alag database server/URL nahi chahiye. Sirf
`DATABASE_PATH` file ki jagah batata hai; tables auto banti hain, purana
data destructive migration ke bina preserve rehta hai.

### 7. First deployment + startup verification
1. Deploy ke baad logs mein `[Sentinel] profile + ... commands registered`
   aur `[Sentinel] polling started` dikhna chahiye.
2. Galat optional value ho to `[config] WARNING: ...` line ayegi — bot
   phir bhi chalega. Required missing ho to `Config error: ...` ke saath
   process rukega aur variable ka naam saaf likha ayega (value kabhi nahi).
3. Bot ko DM mein `/start` bhejo — banner reply ana chahiye. Phir group
   mein add karke admin rights do (Delete, Restrict, Ban), `/id` check karo.

### 8. Common configuration errors
| Error / symptom | Wajah | Fix |
|---|---|---|
| `Config error: BOT_TOKEN missing` | Token variable nahi diya | Railway Variables mein `BOT_TOKEN` dalo |
| `Config error: OWNER_ID missing` / positive numeric | ID nahi diya ya `@username` diya | Numeric user ID dalo |
| `getUpdates` conflict | Same token par 2 services | Ek service band/delete karo |
| Restart par data reset | Volume nahi / path ephemeral | Volume `/data` + `DATABASE_PATH=/data/aniworld.sqlite3` |
| Database folder warning | `DATABASE_PATH` ka folder exist nahi | Volume mount path check karo ya variable hata do |
| AI provider nahi chal raha | Key nahi, `AI_ENABLED=false`, ya HTTP URL | Key dalo, `AI_ENABLED` khali/true, `AI_BASE_URL` HTTPS rakho |
| Owner commands nahi chalte | `OWNER_ID` galat number hai | `/id` se apna sahi numeric ID dalo |

Poora inventory har variable ke format/default ke saath `.env.example`
mein hai. Startup par `validate_config()` missing required, galat
integer/boolean/URL/Telegram ID aur conflicting alias check karta hai —
secret values kabhi log nahi hoti.

## Tests
```bash
python3 -m unittest discover -s tests -v
```
GitHub Actions (`.github/workflows/tests.yml`) har push/PR par Python
3.10, 3.11, 3.12 aur 3.13 par yahi suite chalata hai; Railway par
`.python-version` se 3.12 pin hai, code 3.10+ compatible hai.
Tests network nahi use karte (Telegram API mock hai) aur docs-code match bhi
check karte hain (README mein saare commands + env table, `.env.example` mein saare env vars).

## Deploy note
Free permanent host only (no card). `railway.json` start command
`python -m app.main` hai (wrapper `app/main.py`); `python3 main.py` bhi chalta hai.
Secrets sirf host variables mein. Database ke liye persistent disk/path zaroor do,
warna restart par members/settings reset ho jayenge — `/backup` se snapshot lete raho.
Ek hi bot token par ek hi polling service chalao; do Railway services same repo
+ same `BOT_TOKEN` par hongi to Telegram `getUpdates` conflict hoga. Agar ek
deployment fail aur dusri success hai, failed service ke logs mein pehle
`BOT_TOKEN env missing`, database path permission aur duplicate service check
karo — code ka start command `python -m app.main` verified hai.

## Files
| File | Kaam |
|---|---|
| `main.py` | Poora Sentinel bot (stdlib only) |
| `ai_security.py` | Hybrid heuristic + optional AI provider security layer |
| `assets_data.py` | Embedded banner + logo + 10 category banners (base64 JPEG) |
| `app/main.py` | Railway entry wrapper |
| `tests/test_bot.py`, `tests/test_ai_security.py` | Unittest suites |
| `bots/` | Independent sibling bots; Sentinel deployment in par depend nahi karta |
| `.env.example` | Saare env vars, bina asli values ke |
