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

## Environment variables
| Variable | Required | Default | Kaam |
|---|---|---|---|
| `BOT_TOKEN` | ✅ | — | BotFather token. Sirf host env mein, kabhi chat/GitHub mein nahi |
| `OWNER_ID` | ✅ | `0` | Owner ka Telegram user ID (panel/backup/gban) |
| `OWNER_USERNAME` | | current owner default | Owner button ka Telegram username (bina `@`) |
| `DATABASE_PATH` | | `aniworld.sqlite3` | SQLite file (host par persistent path do, jaise `/data/aniworld.sqlite3`) |
| `ADMIN_LOG_CHAT_ID` | | — | Admin log channel/chat ID (bot wahan admin ho) |
| `BAD_WORDS` | | — | Comma-separated bad words, jaise `word1,word2` |
| `BOT_USERNAME` | | auto (`getMe`) | Add-to-group button ke liye; startup par khud mil jata hai |
| `CHANNEL_ID` | | — | Default channel `@username` ya `-100...` ID; `/setchannel` se per-group override |
| `RAID_WARN_JOINS` / `RAID_JOINS` | | `20` / `50` | Window mein itne join = owner alert / raid mode |
| `RAID_WINDOW_SECONDS` / `RAID_MODE_SECONDS` | | `60` / `600` | Raid window / raid mode kitni der |
| `CAPTCHA_SECONDS` | | `180` | Verify karne ka time, phir kick |
| `NEW_MEMBER_LINK_HOURS` | | `24` | Naya unverified member itne ghante link/promo nahi bhej sakta |
| `BACKUP_DIR` / `BACKUP_KEEP` / `BACKUP_INTERVAL_HOURS` | | `backups` / `7` / `24` | Auto backup jagah, kitne rakhe, kitne ghante mein (`0` = auto band) |
| `WELCOME_BANNER` / `BOT_PROFILE_PHOTO` | | embedded art | Photo override: Telegram file_id, https URL ya local path |
| `AI_API_KEY` | | — | AI provider key (OpenAI-compatible). Sirf host env mein; bina key heuristic-only |
| `AI_ENABLED` / `AI_BASE_URL` / `AI_MODEL` | | auto / `https://api.openai.com/v1` / `gpt-4o-mini` | AI on/off, provider URL, model |
| `AI_REVIEW_THRESHOLD` / `AI_ACTION_THRESHOLD` | | `45` / `75` | Risk score par review alert / delete+strike |
| `AI_TIMEOUT_SECONDS` / `AI_RATE_LIMIT_PER_MINUTE` / `AI_CACHE_TTL_SECONDS` | | `4` / `30` / `3600` | Provider timeout, rate limit, cache |

## Tests
```bash
python3 -m unittest discover -s tests -v
```
Tests network nahi use karte (Telegram API mock hai) aur docs-code match bhi
check karte hain (README mein saare commands, `.env.example` mein saare env vars).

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
