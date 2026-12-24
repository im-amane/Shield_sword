# Sentinel🛡️剣 · Ani World Channel + Group Management

Ani World ka Telegram bot — **sirf 4 kaam**: (1) channel + group management,
(2) copyright-free protection, (3) security, (4) automation. Iske bahar kuch
nahi. Ek hi stdlib-only `main.py` — kuch install nahi karna, koi bhi free host
chalega (Python 3.10+).
GitHub About: `Sentinel — Ani World Telegram channel + group management, copyright guard, security and automation bot (Python, stdlib only)`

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
  `/scheduled` list, `/unschedule id` — time par auto-post.
- **Force-subscribe**: `/fsub on` — channel join kiye bina group message
  delete + join button warning (admin/approved exempt, API fail = fail-open).
- **Group management**: welcome banner + captcha, custom rules/welcome/goodbye,
  notes (`/save`, `#naam`), keyword filters (auto-reply), pin/promote/demote/
  title, invite link, member details (`/member`, `/whois`, `/id` profile photo
  ke saath), `/members`, `/logs`, `/stats`, PM `/connect` se group management,
  per-chat command disable/enable (core commands lockout-proof).

### 2. © Copyright-free protection
- **Copyright guard** (`/copyright on|off`, default on): piracy/torrent/magnet
  link patterns delete + strike ladder + audit log. `/allow domain` se exempt,
  admin/approved exempt.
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
- Content locks (sticker/photo/video/forward/poll wagera types), blocklist
  words with action (`delete|warn|mute|ban`), link allowlist, approvals
  (guard/locks/captcha se chhoot).
- Moderation (admin, reply-to-target): warn/unwarn (3 warn = 1h mute),
  mute/tmute, ban/tban, kick, unban, purge (max 100 messages).
- Global ban (`/gban` — har group mein join par block), federation
  (`/newfed`, `/joinfed`, `/fban` — ek ban sab linked groups mein), ban
  `/appeal` → owner, `/report` → owner action buttons ke saath, `/zombies`
  cleanup (Bot API poori member list nahi deta, sirf recorded members).

### Ani World community (3 channel + 3 group)
- Channels: [AniWorld Updates](https://t.me/AniWorldUpdates) ·
  [AniWorld Anime News](https://t.me/AniWorld_AnimeNews) ·
  [AniWorld Announcements](https://t.me/AniWorldAnnouncements)
- Groups: [We Are Sword](https://t.me/weare_sword) ·
  [You Know Support](https://t.me/you_know_support) ·
  [Ask and Listen](https://t.me/ask_and_listen)
- **🏠 Community** page par sab 6 ke real link buttons + **🎮 Entertainment**
  page (Peak Adventure game bot + music bot code/checklist; music live ke
  liye assistant account/session host env mein chahiye, deploy owner ke
  kehne par hi).
- **🛡️ Secure All** (`/secure` ya Admin Panel button): ek tap mein
  anti-link/captcha/welcome/clean/night 23-7 IST/slow 5s/copyright+media
  guard/force-subscribe (@AniWorldUpdates)/post protection ON + locks
  (links, forwards, inline, contacts). Bot group mein admin bante hi ye
  preset auto lag jata hai; har setting baad mein button/command se manual
  badal sakte ho. Channel posts audit log mein jate hain, piracy pattern
  par owner alert.

### 4. ⚙️ Automation
- Night mode (IST), slow mode, clean join/leave messages, scheduled channel
  posts, auto backup (integrity-checked SQLite snapshot + rotation, owner
  `/backup` file DM mein), audit log + optional `ADMIN_LOG_CHAT_ID` channel.
- **Professional banner look**: har reply — command, menu, moderation, error,
  automated notice, owner/audit report — upar category banner picture
  (home/security/management/channel/copyright/entertainment/help/owner/
  welcome/alert), neeche saaf caption card + inline buttons (2 per row,
  back/home). Submenu wahi photo message par banner swap + caption edit
  karta hai. Photo fail ho to text fallback, lambi details caption ke neeche
  poori aati hain. Banner pehli baar upload hokar Telegram file_id cache se
  chalta hai, isliye har reply slow nahi hota. `/start`/`/help`
  par screenshot wala Sentinel look (SECURITY SYSTEMS tree) + button:
  🏠 Community | 📚 Help Center, 👑 Owner (sirf owner) | 🛡️ About Sentinel,
  **➕ Add Sentinel to Group**, ✖ Cancel (menu band). Submenu wahi message edit karta
  hai, har page par back + **🏠 Home**. **🛡️ Admin Panel**: Manage, Security,
  Settings (copyright/fsub/protect/media-guard समेत saare toggles), Locks,
  Channel, © Copyright — sab button se on/off. PM `/connect` ke baad panel
  buttons PM se group par kaam karte hain.
- **Bot profile auto-set on startup**: name, about/description, short
  description aur poora command menu (98 commands,
  default/private/group/admin scopes). Bot ki apni profile photo sirf
  BotFather se lagti hai (`/setuserpic`); logo `assets_data.py` mein embedded
  hai. Welcome banner + `/about` logo photo ke saath, photo na mile to text
  fallback. Replies threaded hain.

## Commands (98)

### 👤 Sab ke liye
| Command | Kaam |
|---|---|
| `/start` | Bot shuru karo - welcome banner + menu |
| `/help` | Saare commands ki list |
| `/commands` | Saare commands ki list |
| `/about` | Bot ke baare mein information |
| `/info` | Bot ke baare mein information |
| `/rules` | Group rules dekho |
| `/community` | Ani World ke 3 channel + 3 group |
| `/entertainment` | Game + music bots |
| `/id` | Chat ID + User ID (profile photo ke saath) |
| `/member` | Member details (reply karke) |
| `/whois` | Member details (reply karke) |
| `/report` | Message par reply karke admin ko report |
| `/dmca` | Copyright report - message par reply karke /dmca reason |
| `/notes` | Saved notes ki list |
| `/get` | Note kholo - /get naam ya #naam |
| `/filters` | Auto-reply filters ki list |
| `/locks` | Locked content types dekho |
| `/locktypes` | Lock ho sakne wale types |
| `/stats` | Group / apni stats dekho |
| `/appeal` | Ban appeal bhejo - /appeal reason |
| `/connect` | PM se group manage - /connect chat_id |
| `/disconnect` | PM group connection hatao |

Alias (menu mein nahi, phir bhi chalte hain): `/menu` = `/help`, `/ping`,
`/admins` = admin list.

### 🛡️ Admin (group mein, ya PM `/connect` ke baad)
| Command | Kaam |
|---|---|
| `/save` | Admin: note save karo - /save naam text |
| `/clearnote` | Admin: note delete karo |
| `/filter` | Admin: auto-reply filter - /filter word reply |
| `/stop` | Admin: filter hatao - /stop word |
| `/lock` | Admin: content lock - /lock sticker |
| `/unlock` | Admin: content unlock - /unlock sticker |
| `/setrules` | Admin: group rules set karo |
| `/welcome` | Admin: welcome on|off |
| `/setwelcome` | Admin: welcome message set karo |
| `/goodbye` | Admin: goodbye on|off |
| `/setgoodbye` | Admin: goodbye message set karo |
| `/warn` | Admin: warn do (reply) - 3 warn = 1h mute |
| `/unwarn` | Admin: ek warn hatao (reply) |
| `/mute` | Admin: mute karo (reply) |
| `/tmute` | Admin: timed mute - reply + /tmute 2h |
| `/unmute` | Admin: unmute karo (reply) |
| `/ban` | Admin: ban karo (reply) |
| `/tban` | Admin: timed ban - reply + /tban 3d |
| `/kick` | Admin: kick karo (reply) |
| `/unban` | Admin: unban karo (reply) |
| `/purge` | Admin: reply se yahan tak messages delete |
| `/members` | Admin: recorded members list |
| `/logs` | Admin: recent admin/guard log |
| `/raidmode` | Admin: raid mode on|off|status |
| `/settings` | Admin: guard settings dekho |
| `/secure` | Admin: ek tap Secure All preset - saari automation ON |
| `/antilink` | Admin: anti-link on|off |
| `/captcha` | Admin: captcha on|off |
| `/night` | Admin: night mode - /night 23-7 ya off |
| `/slow` | Admin: slow mode - /slow 10 ya off |
| `/clean` | Admin: join/leave message clean on|off |
| `/allow` | Admin: link allowlist - /allow youtube.com |
| `/unallow` | Admin: allowlist se hatao |
| `/allowlist` | Admin: allowed domains dekho |
| `/approve` | Admin: approve karo (reply/id) - guard se chhoot |
| `/unapprove` | Admin: approval hatao (reply/id) |
| `/approved` | Admin: approved members list |
| `/pin` | Admin: message pin karo (reply) |
| `/unpin` | Admin: unpin karo (reply ya /unpin all) |
| `/pinned` | Admin: pinned message dekho |
| `/promote` | Admin: admin banao (reply/id) + optional title |
| `/demote` | Admin: admin hatao (reply/id) |
| `/title` | Admin: custom title set karo (reply) - /title naam |
| `/zombies` | Admin: deleted/left recorded members - /zombies clean |
| `/blockword` | Admin: word block karo - /blockword word |
| `/unblockword` | Admin: blocked word hatao |
| `/blocklist` | Admin: blocked words + action dekho |
| `/blockaction` | Admin: block action - delete|warn|mute|ban |
| `/disable` | Admin: command band karo - /disable notes |
| `/enable` | Admin: command chalu karo - /enable notes |
| `/disabled` | Admin: band commands list |
| `/invite` | Admin: invite link banao - /invite [hours] |
| `/newfed` | Admin: federation banao - /newfed naam |
| `/joinfed` | Admin: federation join karo - /joinfed fed_id |
| `/leavefed` | Admin: federation chhodo |
| `/fedinfo` | Admin: federation info - /fedinfo [fed_id] |
| `/fban` | Admin: federation ban (reply/id) - sab fed groups block |
| `/unfban` | Admin: federation ban hatao (reply/id) |
| `/fbans` | Admin: federation ban list |
| `/setchannel` | Admin: channel jodo - /setchannel @username ya id |
| `/channel` | Admin: channel info - /channel info ya /channel post text |
| `/channelstats` | Admin: channel title + members count |
| `/post` | Admin: channel par post - /post text (reply = media copy) |
| `/schedule` | Admin: channel post schedule - /schedule 2h text ya 18:30 text |
| `/scheduled` | Admin: pending scheduled channel posts |
| `/unschedule` | Admin: scheduled post hatao - /unschedule id |
| `/fsub` | Admin: force-subscribe on|off - pehle channel join, phir chat |
| `/protect` | Admin: channel post protection on|off (forward/save band) |
| `/copyright` | Admin: copyright guard on|off - piracy links block |
| `/mediaguard` | Admin: duplicate media guard on|off |

### 👑 Owner
| Command | Kaam |
|---|---|
| `/panel` | Owner: bot panel + stats |
| `/backup` | Owner: database backup lo |
| `/gban` | Owner: global ban (reply) - har group block |
| `/ungban` | Owner: global ban hatao (reply) |
| `/gbans` | Owner: global ban list |
| `/appeals` | Owner: pending ban appeals - /appeals done id |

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
| `DATABASE_PATH` | | `aniworld.sqlite3` | SQLite file (host par persistent path do, jaise `/data/aniworld.sqlite3`) |
| `MAIN_GROUP_URL` | | — | `/about` mein main group link |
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

## Files
| File | Kaam |
|---|---|
| `main.py` | Poora bot (stdlib only) |
| `assets_data.py` | Embedded banner + logo + 10 category banners (base64 JPEG) |
| `app/main.py` | Railway entry wrapper |
| `tests/test_bot.py` | Unittest suite |
| `.env.example` | Saare env vars, bina asli values ke |
