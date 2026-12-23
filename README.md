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
