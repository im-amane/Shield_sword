# Sentinel🛡️剣 · Ani World Security & Management

Ani World's Telegram group protection + community bot. Description for GitHub About: `Sentinel — Ani World Telegram protection, moderation, XP ranks and anime bot (Python, stdlib only)`

> Rebuilt 2026-12-23: the old `app/` package had been deleted from the repo, leaving `main.py` importing a missing module. This rebuild is one stdlib-only `main.py` — nothing to install, runs on any free host.

## Features
- **Bot profile info auto-set on startup**: name, about/description, short description and the full
  Telegram command menu (`setMyName`/`setMyDescription`/`setMyShortDescription`/`setMyCommands`
  for default, private, group and admin scopes) — 31 commands
- **Help menu**: `/help`/`/commands` full list grouped (everyone/admin/owner) with inline buttons
  (Rules/About/Top/My Photo/All Commands); `/about`/`/info` bot information with logo photo;
  unknown commands get a reply with a closest-match suggestion (other bots' commands ignored)
- **Photos**: welcome banner photo for new members and `/start` (embedded Ani World banner,
  override with `WELCOME_BANNER`), logo photo on `/about` (override `BOT_PROFILE_PHOTO`),
  member profile photo on `/photo`/`/profile`/`/dp`, `/id` and `/member` (reply to see theirs);
  photo fail/no profile photo = text fallback. All bot replies are threaded reply messages.
  Note: a bot's own profile picture can only be set via BotFather (`/setuserpic`) — use
  `assets/logo.jpg`; the Bot API cannot change it.
- Welcome + arithmetic CAPTCHA for new members
- `/rules` Ani World rules, `/report` (reply) → owner + admin log chat
- XP per message, ranks Genin → Chunin → Jonin → Hokage, `/rank`, `/top`
- `/anime <name>` via AniList (no API key)
- `/id` shows Chat ID + User ID (copyable) — this replaces PR #32, whose photo-caption code no longer exists on main; close PR #32 after this lands
- Moderation (admin, reply-to-target): `/warn` (3 = 1h mute) `/unwarn` `/mute` `/unmute` `/ban` `/kick` `/unban` `/purge`
- **Raid guard**: join-velocity warning to owner, raid mode auto-on (new members text-only + CAPTCHA), unauthorised bots kicked, `/raidmode on|off|status`
- **Automated guard** (no admin needed): link/bad-word/mention/caps/duplicate/flood/new-member-promo detection, edited messages checked too, escalating strikes warn → 10m mute → 1h mute → ban
- **Member details**: every member recorded (join/last-seen/message count/status/verified), `/member` (reply), admin `/members`
- **Admin log**: every guard/mod/report action in audit table + optional `ADMIN_LOG_CHAT_ID` channel, admin `/logs`
- **Backup**: consistent SQLite snapshot (integrity-checked, rotation), auto every `BACKUP_INTERVAL_HOURS`, owner `/backup` sends file to owner DM
- Per-chat `/settings`, `/antilink on|off`, `/captcha on|off`; CAPTCHA timeout = kick (can rejoin)
- Owner `/panel` with member/report counts
- SQLite storage (XP, warns, reports)

## Run
```bash
export BOT_TOKEN=...   # from @BotFather, host env only - never commit
export OWNER_ID=...    # your Telegram user id
python main.py
```
Optional env: `DATABASE_PATH=/data/aniworld.sqlite3`, `MAIN_GROUP_URL`, `ADMIN_LOG_CHAT_ID`, `BAD_WORDS=word1,word2`, `RAID_WARN_JOINS=20`, `RAID_JOINS=50`, `RAID_WINDOW_SECONDS=60`, `CAPTCHA_SECONDS=180`, `NEW_MEMBER_LINK_HOURS=24`, `BACKUP_DIR=backups`, `BACKUP_KEEP=7`, `BACKUP_INTERVAL_HOURS=24`, `WELCOME_BANNER`/`BOT_PROFILE_PHOTO` (file_id, https URL or local path; empty = embedded Ani World banner/logo).

Bot needs admin rights in the group: Delete Messages, Restrict Members, Ban Users.
For `/report` + commands in groups, turn BotFather Group Privacy **off** if you want XP/filters on all messages.

## Tests
```bash
python -m unittest discover -s tests -v
```

## Deploy note
Free permanent host only (no card). `railway.json` start command is `python -m app.main` (wrapper in `app/main.py`). Secrets only in host variables.

## Multifunctional update (neat & clean)
Inspired by classic group-manager feature sets (Rose-style), original implementation — no copied code/text.
- **Neat clean look**: one card style everywhere, grouped command menu (everyone/admin/owner), ✅/❌ settings panel
- **Notes**: admin `/save naam text`, anyone `/get naam`, `#naam`, `/notes`, admin `/clearnote`
- **Filters**: admin `/filter word reply`, `/filters`, `/stop word` — keyword aate hi auto-reply (`{name}` chalega)
- **Locks**: admin `/lock sticker|url|gif|photo|video|voice|audio|document|forward|mention|poll|contact|location|inline`, `/unlock`, `/locks`, `/locktypes` — locked type non-admin bheje to delete
- **Timed mod**: reply + `/tmute 2h`, `/tban 3d` (10m/2h/3d/1w)
- **Custom text**: `/setrules`, `/welcome on|off`, `/setwelcome`, `/goodbye on|off`, `/setgoodbye` (`{name} {username} {chat} {id}`)
- **Poll**: admin `/poll Sawal? | A | B` (Telegram native poll)
- **Giveaway**: admin `/giveaway 60 prize`, `/join id` ya Join button, time khatam par auto-draw, admin `/draw id`
- **Reminders**: `/remind 10m text`, `/reminders` — time par bot yaad dilata hai

## Short inline menu + protection update
Sab mix band: `/start`/`/help` par short main menu — 8 inline button (2 per row:
Rules/Profile, Top XP/Anime, Notes/Reminder, Admin/About) + **➕ Add me to your group**
button (`t.me/<bot>?startgroup=true`). Submenu wahi message edit karta hai
(`editMessageText`/`editMessageCaption`), har page par **🏠 Home** back button,
ek page = ek topic, short text. Admin submenu: Settings (tap = on/off toggle),
Locks, Members, Logs, Raid Mode. About → 🛡️ Protection page (setup steps ke saath).
`/commands` = compact naam-only list.

Protection features (Rose/Shieldy/Combot-style research, original code):
- **Button captcha**: welcome par "✅ Main human hoon" button (sirf naya member daba sakta hai) ya math jawab
- **Global ban list**: owner `/gban` (reply), `/ungban`, `/gbans` — gbanned user join par hi har group mein block
- **Night mode**: admin `/night 23-7` (IST) / `/night off` — raat ko non-admin message delete
- **Slow mode**: admin `/slow 10` / `/slow off` — jaldi message delete, strike nahi
- **Clean service**: admin `/clean on` — join/leave service message auto-delete
- **Link allowlist**: admin `/allow youtube.com`, `/unallow`, `/allowlist` — allowed domain anti-link se exempt
