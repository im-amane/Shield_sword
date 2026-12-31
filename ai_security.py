"""Sentinel AI security layer (stdlib only, fail-safe).

Hybrid design:
- Fast local heuristics always run (no network, no key needed).
- An OpenAI-compatible provider is consulted only for suspicious text,
  only when AI_API_KEY is set in the host environment.
- Any provider failure/timeout/rate-limit falls back to heuristics.
  Rule-based protection in main.py never depends on this module.

Privacy: only the (truncated) message text is sent to the provider.
No user ids, names, chat ids or history leave the bot.
Secrets: AI_API_KEY is read from env only, never logged or returned.
"""
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from collections import deque


def _env_int(name, default):
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        return default


def _env_bool(name, default=None):
    raw = os.environ.get(name, "").strip().lower()
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    return default


def config():
    """Read config fresh from env (tests/host changes need no restart logic)."""
    key = os.environ.get("AI_API_KEY", "").strip()
    enabled = _env_bool("AI_ENABLED", default=bool(key))
    return {
        "enabled": bool(enabled and key),
        "api_key": key,
        "base_url": os.environ.get("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
        "model": os.environ.get("AI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
        "timeout": max(1, _env_int("AI_TIMEOUT_SECONDS", 4)),
        "review_threshold": min(100, max(0, _env_int("AI_REVIEW_THRESHOLD", 45))),
        "action_threshold": min(100, max(0, _env_int("AI_ACTION_THRESHOLD", 75))),
        "rate_limit": max(1, _env_int("AI_RATE_LIMIT_PER_MINUTE", 30)),
        "cache_ttl": max(0, _env_int("AI_CACHE_TTL_SECONDS", 3600)),
    }


# (category, points, pattern, human reason)
_RULES = [
    ("phishing", 45, r"\b(verify|confirm|unlock|restore)\b.{0,40}\b(account|wallet|login|password)\b",
     "account verification lure"),
    ("phishing", 40, r"\b(send|share|enter|give)\b.{0,30}\b(otp|password|pin|cvv|seed phrase|private key)\b",
     "asks for OTP/password/secret"),
    ("scam", 40, r"\b(free|claim|win|won|giveaway|airdrop|bonus)\b.{0,40}\b(crypto|usdt|btc|eth|money|cash|prize|reward)\b",
     "free money / giveaway lure"),
    ("scam", 35, r"\b(double|triple)\b.{0,25}\b(money|crypto|investment|usdt|btc)\b|\bguaranteed\b.{0,25}\b(profit|return|income)\b",
     "guaranteed profit claim"),
    ("impersonation", 35, r"\b(i am|this is|official)\b.{0,30}\b(admin|support|moderator|telegram team|owner)\b",
     "claims to be admin/support"),
    ("phishing", 30, r"https?://[^\s]*(login|verify|secure|wallet|claim|bonus|free)[^\s]*",
     "suspicious login/claim link"),
    ("spam", 25, r"\b(join|dm|message|contact)\b.{0,25}\b(now|fast|quickly|immediately)\b.{0,40}(https?://|t\.me/|@\w+)",
     "urgent join/DM promotion"),
    ("spam", 20, r"(https?://|t\.me/|www\.)[^\s]*\s+.*(https?://|t\.me/|www\.)",
     "multiple promotional links"),
    ("toxicity", 30, r"\b(kill yourself|kys|die bitch|hate you all)\b",
     "severe abusive language"),
    ("urgency", 15, r"\b(urgent|hurry|limited time|last chance|act now|expires soon)\b",
     "pressure/urgency wording"),
]
_SHORT_LINK = re.compile(r"https?://(bit\.ly|tinyurl\.com|t\.co|rb\.gy|shorturl\.at)/", re.I)


def heuristic_assess(text, *, is_new_member=False, repeat_count=0):
    """Local risk scoring. Returns dict(risk, categories, reasons)."""
    t = (text or "")[:2000]
    low = t.lower()
    risk, categories, reasons = 0, [], []
    for category, points, pattern, reason in _RULES:
        if re.search(pattern, low):
            risk += points
            if category not in categories:
                categories.append(category)
            reasons.append(reason)
    if _SHORT_LINK.search(t):
        risk += 20
        if "phishing" not in categories:
            categories.append("phishing")
        reasons.append("shortened link hides destination")
    mentions = len(re.findall(r"@[A-Za-z0-9_]{3,}", t))
    if mentions >= 5:
        risk += 20
        categories.append("spam") if "spam" not in categories else None
        reasons.append("mass mentions")
    letters = [c for c in t if c.isalpha()]
    if len(letters) >= 20 and sum(c.isupper() for c in letters) / len(letters) > 0.8:
        risk += 10
        reasons.append("shouting / caps spam")
    if repeat_count >= 3:
        risk += 25
        if "spam" not in categories:
            categories.append("spam")
        reasons.append("repeated coordinated-style message")
    if is_new_member and risk:
        risk += 10
        reasons.append("new member")
    return {"risk": min(100, risk), "categories": categories, "reasons": reasons}


_cache = {}          # sha256 -> (expiry, result)
_calls = deque()     # provider call timestamps (rate limit)


def _provider_assess(text, cfg, opener=None):
    """One OpenAI-compatible chat call. Raises on any failure (caller falls back)."""
    now = time.time()
    while _calls and _calls[0] < now - 60:
        _calls.popleft()
    if len(_calls) >= cfg["rate_limit"]:
        raise RuntimeError("ai rate limit")
    _calls.append(now)
    prompt = (
        "You are a Telegram group security classifier. Assess this single message "
        "for spam, phishing, scam, impersonation and toxicity. "
        'Reply ONLY with JSON: {"risk":0-100,"categories":["spam"],"explanation":"short reason"}. '
        "Message: " + json.dumps(text[:1000])
    )
    body = json.dumps({
        "model": cfg["model"],
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "max_tokens": 200,
    }).encode()
    req = urllib.request.Request(
        cfg["base_url"] + "/chat/completions", data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + cfg["api_key"]})
    open_fn = opener or urllib.request.urlopen
    with open_fn(req, timeout=cfg["timeout"]) as resp:
        data = json.loads(resp.read())
    content = data["choices"][0]["message"]["content"]
    match = re.search(r"\{.*\}", content, re.S)
    parsed = json.loads(match.group(0) if match else content)
    return {
        "risk": min(100, max(0, int(parsed.get("risk", 0)))),
        "categories": [str(c)[:30] for c in parsed.get("categories", [])][:6],
        "explanation": str(parsed.get("explanation", ""))[:300],
    }


def assess(text, *, is_new_member=False, repeat_count=0, opener=None):
    """Hybrid assessment. Never raises; provider failure = heuristic result.

    Returns dict: risk, categories, reasons, explanation, source
    ('heuristic' | 'ai+heuristic'), decision ('allow'|'review'|'action').
    """
    cfg = config()
    local = heuristic_assess(text, is_new_member=is_new_member,
                             repeat_count=repeat_count)
    result = {
        "risk": local["risk"],
        "categories": list(local["categories"]),
        "reasons": list(local["reasons"]),
        "explanation": "; ".join(local["reasons"]),
        "source": "heuristic",
    }
    # Provider only for suspicious text: saves cost, limits data sharing.
    if cfg["enabled"] and local["risk"] >= 25:
        cache_key = hashlib.sha256(
            (cfg["model"] + "\0" + (text or "")[:1000]).encode()).hexdigest()
        cached = _cache.get(cache_key)
        if cached and cached[0] > time.time():
            ai = cached[1]
        else:
            try:
                ai = _provider_assess(text or "", cfg, opener=opener)
                if cfg["cache_ttl"]:
                    _cache[cache_key] = (time.time() + cfg["cache_ttl"], ai)
            except Exception:
                ai = None  # fail-safe: heuristics + rule guard keep working
        if ai is not None:
            result["risk"] = min(100, max(local["risk"], ai["risk"]))
            for cat in ai["categories"]:
                if cat not in result["categories"]:
                    result["categories"].append(cat)
            if ai["explanation"]:
                result["explanation"] = ai["explanation"]
                result["reasons"].append(ai["explanation"])
            result["source"] = "ai+heuristic"
    if result["risk"] >= cfg["action_threshold"]:
        result["decision"] = "action"
    elif result["risk"] >= cfg["review_threshold"]:
        result["decision"] = "review"
    else:
        result["decision"] = "allow"
    return result


def summary_line(result):
    """Short admin-facing explanation, e.g. for audit log / alert."""
    cats = ",".join(result.get("categories") or ["risk"])
    return (f"AI risk {result.get('risk', 0)}/100 [{cats}] "
            f"{result.get('explanation') or 'suspicious pattern'} "
            f"({result.get('source', 'heuristic')})")
