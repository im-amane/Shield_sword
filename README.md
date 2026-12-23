# Sentinel🛡️剣 · Ani World Security & Management

Ani World ka Telegram group protection + community bot. Ek hi stdlib-only
`main.py` — kuch install nahi karna, koi bhi free host chalega (Python 3.10+).
GitHub About: `Sentinel — Ani World Telegram protection, moderation, XP ranks and anime bot (Python, stdlib only)`

> Rebuilt 2026-12-23: purana `app/` package repo se delete ho gaya tha, isliye
> `main.py` missing module import kar raha tha. Ab bot ek file mein hai;
> `app/main.py` sirf Railway start wrapper hai (`python -m app.main`).

## Features
- **Clean inline look — har cheez button se**: har reply short card + inline
  buttons (**📜 Rules / 🏠 Home** default; internal log/owner alert aur
  AFK/goodbye auto-message bina button, spam na ho). `/start`/`/help` par
  8 button (2 per row: Rules/Profile, Top XP/Anime, Notes/Reminder,
  Admin/About) + **➕ Add me to your group**. Submenu wahi message edit karta
  hai (naya message nahi), har page par back + **🏠 Home**.
  **🛡️ Admin Panel** (Admin button ya owner `/panel`): **🧭 Manage**
  (Members/Logs/Notes/Filters/Approved/Blocklist/Disabled/Allowlist/Federation)
  aur **🛡️ Security Automation** — anti-link, captcha, raid mode, night mode,
  slow mode (0→5→10→30→60s cycle), clean join/leave, block action
  (delete→warn→mute→ban cycle) sab button se on/off; **⚙️ Settings** par
  welcome/goodbye समेत saare toggles; **🔒 Locks** page par har content type
  ka lock/unlock button. `/settings`, `/members`, `/logs`, `/raidmode`,
  `/locks`, `/night`, `/slow`, `/clean`, `/antilink`, `/captcha` bhi wahi
  panel kholte hain. PM `/connect` ke baad panel buttons PM se group par
  kaam karte hain. Notes page par har note ka button.
- **Member card buttons**: `/member`, `/whois`, `/id`, `/photo`, `/profile`
  par Profile/Rank/Rules/Home buttons; admin ko Warn/Mute/Unmute/Approve/
  Ban/Kick bhi — action se pehle Confirm button, galti se ban nahi hota.
  Moderation command replies par bhi wahi member buttons aate hain.
- **Bot profile auto-set on startup**: name, about/description, short description
  aur poora command menu (95 commands, default/private/group/admin scopes).
  Note: bot ki apni profile photo sirf BotFather se lagti hai (`/setuserpic`);
  Bot API se nahi badalti. Logo `assets_data.py` mein embedded hai — file chahiye to:
  `python3 -c "import assets_data,base64;open('logo.jpg','wb').write(base64.b64decode(assets_data.LOGO_JPG_B64))"`
- **Photos**: welcome banner (`/start` + naye member), `/about` par logo,
  `/photo`/`/profile`/`/dp`, `/id`, `/member` par member ki profile photo
  (reply karke kisi ki bhi). Photo na mile to text fallback. Replies threaded hain.
- **Protection** (Rose/Shieldy/Combot-style research, original code):
  button + math CAPTCHA (fail/timeout = kick, rejoin kar sakta hai),
  raid guard (join-velocity par owner alert, auto raid mode, unauthorised bots kicked),
  automated guard (link/bad-word/mention/caps/duplicate/flood/new-member-promo,
  edited messages bhi check, strikes: warn → 10m mute → 1h mute → ban),
  global ban list (`/gban` — har group mein join par block), night mode (IST),
  slow mode, clean service messages, link allowlist, content locks.
- **Moderation** (admin, reply-to-target): warn/unwarn (3 warn = 1h mute),
  mute/tmute, ban/tban, kick, unban, purge (ek baar mein max 100 messages).
- **Community**: XP per message, ranks Genin → Chunin → Jonin → Hokage,
  `/rank`, `/top`, `/anime <name>` (AniList, API key nahi chahiye),
  notes (`/save`, `#naam`), keyword filters, custom rules/welcome/goodbye,
  poll, giveaway (auto-draw), reminders, `/report` → owner + admin log.
- **Approvals + federation + AFK + aur** (original code): `/approve` wale members
  guard/locks/captcha se exempt; federation (`/newfed`, `/joinfed`, `/fban`) se ek
  ban sab linked groups mein lagta hai aur join par bhi block hota hai; `/afk`
  mention/reply par auto-reply deta hai; pin/unpin, promote/demote + custom title,
  blocklist words with action (`delete|warn|mute|ban`), per-chat command
  disable/enable (core commands lockout-proof), PM `/connect` se group management,
  ban `/appeal` → owner, `/invite` link, `/stats`, aur `/zombies` cleanup
  (note: Bot API poori member list nahi deta, sirf recorded members check hote hain).
- **Records**: har member recorded (join/last-seen/messages/status/verified),
  `/member`, admin `/members`, audit log + optional `ADMIN_LOG_CHAT_ID` channel,
  admin `/logs`, owner `/panel`.
- **Backup**: consistent SQLite snapshot (integrity-checked, rotation),
  auto har `BACKUP_INTERVAL_HOURS`, owner `/backup` file DM mein bhejta hai.
- `/id` Chat ID + User ID copyable dikhata hai — ye PR #32 ka kaam pura karta hai
  (uska photo-caption code ab main par hai hi nahi); PR #32 close kar sakte ho.

## Commands (95)

### 👤 Sab ke liye
| Command | Kaam |
|---|---|
| `/start` | Bot shuru karo - welcome banner + menu |
| `/help` | Saare commands ki list |
| `/commands` | Saare commands ki list |
| `/about` | Bot ke baare mein information |
| `/info` | Bot ke baare mein information |
| `/rules` | Group rules dekho |
| `/id` | Chat ID + User ID (profile photo ke saath) |
| `/photo` | Profile photo dekho (reply karke kisi ki bhi) |
| `/profile` | Profile photo + details |
| `/member` | Member details (reply karke) |
| `/whois` | Member details (reply karke) |
| `/rank` | Apna XP aur rank |
| `/top` | Top XP members |
| `/anime` | Anime search - /anime naruto |
| `/report` | Message par reply karke admin ko report |
| `/notes` | Saved notes ki list |
| `/get` | Note kholo - /get naam ya #naam |
| `/filters` | Auto-reply filters ki list |
| `/locks` | Locked content types dekho |
| `/locktypes` | Lock ho sakne wale types |
| `/remind` | Reminder lagao - /remind 10m text |
| `/reminders` | Apne pending reminders |
| `/join` | Giveaway join karo - /join id |

| `/afk` | AFK set karo - /afk reason (mention par auto-reply) |
| `/stats` | Group / apni stats dekho |
| `/appeal` | Ban appeal bhejo - /appeal reason |
| `/connect` | PM se group manage - /connect chat_id |
| `/disconnect` | PM group connection hatao |

Alias (menu mein nahi, 95/100 limit bachane ke liye, phir bhi chalte hain): `/dp` = `/photo`, `/menu` = `/help`, `/me` = apna profile, `/ping`, `/admins` = admin list.

### 🛡️ Admin (group mein)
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
| `/poll` | Admin: poll banao - /poll Sawal | A | B |
| `/giveaway` | Admin: giveaway - /giveaway 60 prize |
| `/draw` | Admin: giveaway winner nikalo - /draw id |
| `/members` | Admin: recorded members list |
| `/logs` | Admin: recent admin/guard log |
| `/raidmode` | Admin: raid mode on|off|status |
| `/settings` | Admin: guard settings dekho |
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
| `/disable` | Admin: command band karo - /disable rank |
| `/enable` | Admin: command chalu karo - /enable rank |
| `/disabled` | Admin: band commands list |
| `/invite` | Admin: invite link banao - /invite [hours] |
| `/newfed` | Admin: federation banao - /newfed naam |
| `/joinfed` | Admin: federation join karo - /joinfed fed_id |
| `/leavefed` | Admin: federation chhodo |
| `/fedinfo` | Admin: federation info - /fedinfo [fed_id] |
| `/fban` | Admin: federation ban (reply/id) - sab fed groups block |
| `/unfban` | Admin: federation ban hatao (reply/id) |
| `/fbans` | Admin: federation ban list |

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
   (`/setprivacy`) taaki XP/filters saare messages par chalein.
2. Apna Telegram user ID pata karo (bot ko `/id` bhejo) — wahi `OWNER_ID` hai.
3. Env set karo (`.env.example` dekho) aur chalao:
   ```bash
   export BOT_TOKEN=<BotFather token>
   export OWNER_ID=<tumhara user id>
   python3 main.py
   ```
4. Bot ko group mein add karo (**➕ Add me to your group** button ya manually)
   aur admin rights do: **Delete Messages, Restrict Members, Ban Users**.
   Bas — welcome, captcha aur guard shuru.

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
warna restart par XP/members reset ho jayenge — `/backup` se snapshot lete raho.

## Files
| File | Kaam |
|---|---|
| `main.py` | Poora bot (stdlib only) |
| `assets_data.py` | Embedded banner + logo (base64 JPEG) |
| `app/main.py` | Railway entry wrapper |
| `tests/test_bot.py` | Unittest suite |
| `.env.example` | Saare env vars, bina asli values ke |
