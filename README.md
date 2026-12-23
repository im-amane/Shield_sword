# Sentinel🛡️剣 · Ani World Security & Management

Ani World's Telegram group protection + community bot. Description for GitHub About: `Sentinel — Ani World Telegram protection, moderation, XP ranks and anime bot (Python, stdlib only)`

> Rebuilt 2026-12-23: the old `app/` package had been deleted from the repo, leaving `main.py` importing a missing module. This rebuild is one stdlib-only `main.py` — nothing to install, runs on any free host.

## Features
- Welcome + arithmetic CAPTCHA for new members
- `/rules` Ani World rules, `/report` (reply) → owner + admin log chat
- XP per message, ranks Genin → Chunin → Jonin → Hokage, `/rank`, `/top`
- `/anime <name>` via AniList (no API key)
- `/id` shows Chat ID + User ID (copyable) — this replaces PR #32, whose photo-caption code no longer exists on main; close PR #32 after this lands
- Moderation (admin, reply-to-target): `/warn` (3 = 1h mute) `/unwarn` `/mute` `/unmute` `/ban` `/kick` `/unban` `/purge`
- Anti-link, bad-word filter (`BAD_WORDS` env), flood guard (60s mute)
- Owner `/panel` with member/report counts
- SQLite storage (XP, warns, reports)

## Run
```bash
export BOT_TOKEN=...   # from @BotFather, host env only - never commit
export OWNER_ID=...    # your Telegram user id
python main.py
```
Optional env: `DATABASE_PATH=/data/aniworld.sqlite3`, `MAIN_GROUP_URL`, `ADMIN_LOG_CHAT_ID`, `BAD_WORDS=word1,word2`.

Bot needs admin rights in the group: Delete Messages, Restrict Members, Ban Users.
For `/report` + commands in groups, turn BotFather Group Privacy **off** if you want XP/filters on all messages.

## Tests
```bash
python -m unittest discover -s tests -v
```

## Deploy note
Free permanent host only (no card). `railway.json` start command is `python main.py`. Secrets only in host variables.
