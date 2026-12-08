"""
Plot to Keys Instagram bot.
Runs every hour on GitHub Actions. Each run:
  1. Publishes today's post (once a day, from content/posts.json).
  2. Replies to new comments on recent posts.
  3. Replies to new DMs.
  4. Writes new posts when fewer than 7 are left (needs ANTHROPIC_API_KEY).
  5. On Mondays, emails a weekly report.
  6. Keeps the Instagram access token fresh.
Uses only Instagram's official API (Instagram API with Instagram Login).
"""
import json, os, re, smtplib, subprocess, sys, time, datetime as dt
from email.mime.text import MIMEText
from zoneinfo import ZoneInfo
import requests

ROOT = os.path.dirname(os.path.abspath(__file__))
POSTS = os.path.join(ROOT, "content", "posts.json")
STATE = os.path.join(ROOT, "state.json")
IG = "https://graph.instagram.com/v22.0"
UK = ZoneInfo("Europe/London")

TOKEN = os.environ.get("IG_ACCESS_TOKEN", "").strip()
ANTHROPIC_KEY = os.environ.get("ANTHROPIC_API_KEY", "").strip()
MODEL = os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5")
POST_HOUR = int(os.environ.get("POST_HOUR_UK", "9"))           # post at/after 9am UK time
REPORT_TO = os.environ.get("REPORT_EMAIL", "plot-keys@outlook.com")
DRY = os.environ.get("DRY_RUN", "").lower() in ("1", "true", "yes")
REPO = os.environ.get("GITHUB_REPOSITORY", "")
BRANCH = os.environ.get("GITHUB_REF_NAME", "main")
MAX_REPLIES = 15                                                 # per run, to stay well inside rate limits

now = dt.datetime.now(UK)
today = now.date().isoformat()

def log(*a): print(now.strftime("%H:%M"), *a, flush=True)

def load(path, default):
    try:
        with open(path) as f: return json.load(f)
    except Exception: return default

def save(path, data):
    with open(path, "w") as f: json.dump(data, f, indent=2, ensure_ascii=False)

state = load(STATE, {})
state.setdefault("posted", [])            # post ids already published
state.setdefault("replied_comments", [])  # comment ids already handled
state.setdefault("replied_messages", [])  # message ids already handled
state.setdefault("flagged", [])           # things the bot left for a human
state.setdefault("log", [])

def note(msg):
    log(msg); state["log"] = (state["log"] + [f"{now:%Y-%m-%d %H:%M} {msg}"])[-200:]

# ---------- Instagram API ----------
def ig(method, path, **params):
    params["access_token"] = TOKEN
    url = path if path.startswith("http") else f"{IG}/{path.lstrip('/')}"
    if DRY and method != "GET":
        log("DRY RUN, would", method, path, {k: (v[:60] + "…" if isinstance(v, str) and len(v) > 60 else v) for k, v in params.items() if k != "access_token"})
        return {"id": "dry-run"}
    if method == "GET":
        r = requests.get(url, params=params, timeout=60)
    else:
        body = params.pop("_json", None)
        r = requests.post(url, params=params, json=body, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(f"Instagram API {r.status_code} on {path}: {r.text[:400]}")
    return r.json()

def me():
    return ig("GET", "me", fields="user_id,username,followers_count,media_count")

# ---------- 1. daily post ----------
def image_url(post_id):
    return f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/content/images/{post_id}.png"

def publish_today(user):
    if state.get("last_post_date") == today:
        return log("Already posted today.")
    if now.hour < POST_HOUR:
        return log(f"Before {POST_HOUR}:00 UK, not posting yet.")
    posts = load(POSTS, [])
    queue = [p for p in posts if p["id"] not in state["posted"]
             and os.path.exists(os.path.join(ROOT, "content", "images", p["id"] + ".png"))]
    if not queue:
        return note("No posts left in the queue. Add ANTHROPIC_API_KEY so the bot can write more.")
    p = queue[0]
    c = ig("POST", f"{user['user_id']}/media", image_url=image_url(p["id"]), caption=p["caption"])
    cid = c["id"]
    for _ in range(20):                                  # wait until Instagram has fetched the image
        if DRY: break
        st = ig("GET", cid, fields="status_code").get("status_code")
        if st == "FINISHED": break
        if st == "ERROR": raise RuntimeError(f"Instagram could not process image for {p['id']}")
        time.sleep(6)
    ig("POST", f"{user['user_id']}/media_publish", creation_id=cid)
    state["posted"].append(p["id"]); state["last_post_date"] = today
    note(f"Posted {p['id']}")

# ---------- Claude helpers ----------
BRAND = open(os.path.join(ROOT, "content", "brand.md")).read() if os.path.exists(os.path.join(ROOT, "content", "brand.md")) else ""

def claude(system, user_msg, max_tokens=800):
    r = requests.post("https://api.anthropic.com/v1/messages", timeout=120, headers={
        "x-api-key": ANTHROPIC_KEY, "anthropic-version": "2023-06-01", "content-type": "application/json"},
        json={"model": MODEL, "max_tokens": max_tokens, "system": system,
              "messages": [{"role": "user", "content": user_msg}]})
    if r.status_code >= 400:
        raise RuntimeError(f"Claude API {r.status_code}: {r.text[:300]}")
    return "".join(b.get("text", "") for b in r.json().get("content", []))

def parse_json(text):
    m = re.search(r"\{.*\}|\[.*\]", text, re.S)
    return json.loads(m.group(0)) if m else None

REPLY_RULES = BRAND + """

You reply on Instagram as Plot to Keys. Rules:
- Warm, short (1-2 sentences, max 300 characters), British English, at most one emoji.
- Never give legal, tax, financial or structural advice as fact. Say it's general and point to the council, HMRC, lender or a professional.
- Never invent facts, prices or features. Only mention features listed above.
- Never argue. If a comment is abusive, spam, a complaint, a refund/billing issue, a press or business enquiry, or anything you are unsure about: action "flag" (no reply).
- For app problems: say sorry and ask them to email plot-keys@outlook.com.
- If a reply adds nothing (e.g. just emojis from a bot account), action "skip".
Return ONLY JSON: {"action": "reply" | "skip" | "flag", "reply": "text or empty", "reason": "few words"}"""

def decide(kind, text, context=""):
    if not ANTHROPIC_KEY:
        if kind == "dm":
            return {"action": "reply", "reply": "Thanks for getting in touch with Plot to Keys! 🏡 We'll get back to you soon. For app help you can also email plot-keys@outlook.com."}
        return {"action": "skip"}
    out = parse_json(claude(REPLY_RULES, f"Type: Instagram {kind}\nContext: {context}\nMessage: {text}"))
    return out or {"action": "flag", "reason": "could not decide"}

# ---------- 2. comments ----------
def handle_comments(user, budget):
    media = ig("GET", f"{user['user_id']}/media", fields="id,caption,timestamp", limit=10).get("data", [])
    for m in media:
        comments = ig("GET", f"{m['id']}/comments", fields="id,text,username,timestamp,replies{username}", limit=50).get("data", [])
        for c in comments:
            if budget[0] <= 0: return
            if c["id"] in state["replied_comments"]: continue
            if c.get("username") == user.get("username"):
                state["replied_comments"].append(c["id"]); continue
            if any(r.get("username") == user.get("username") for r in (c.get("replies") or {}).get("data", [])):
                state["replied_comments"].append(c["id"]); continue
            d = decide("comment", c.get("text", ""), context=(m.get("caption") or "")[:300])
            if d.get("action") == "reply" and d.get("reply"):
                ig("POST", f"{c['id']}/replies", message=d["reply"][:2000])
                note(f"Replied to comment by @{c.get('username')}")
                budget[0] -= 1
            elif d.get("action") == "flag":
                state["flagged"].append({"when": today, "type": "comment", "from": c.get("username"), "text": c.get("text"), "why": d.get("reason")})
                note(f"Flagged comment by @{c.get('username')} for you")
            state["replied_comments"].append(c["id"])
    state["replied_comments"] = state["replied_comments"][-3000:]

# ---------- 3. DMs ----------
def handle_dms(user, budget):
    try:
        convs = ig("GET", "me/conversations", platform="instagram",
                   fields="participants,messages.limit(5){id,from,message,created_time}").get("data", [])
    except RuntimeError as e:
        return log("DMs not available yet:", str(e)[:200])
    for cv in convs:
        msgs = (cv.get("messages") or {}).get("data", [])
        if not msgs: continue
        last = msgs[0]                                     # newest first
        sender = last.get("from", {})
        if sender.get("id") == user.get("user_id") or sender.get("username") == user.get("username"):
            continue                                       # we spoke last
        if last["id"] in state["replied_messages"]: continue
        created = dt.datetime.fromisoformat(last["created_time"].replace("+0000", "+00:00"))
        if (dt.datetime.now(dt.timezone.utc) - created).total_seconds() > 23 * 3600:
            state["replied_messages"].append(last["id"]); continue   # outside Instagram's 24h reply window
        if budget[0] <= 0: return
        history = "\n".join(f"{'Us' if m.get('from',{}).get('id')==user.get('user_id') else 'Them'}: {m.get('message','')}" for m in reversed(msgs))
        d = decide("direct message", last.get("message", ""), context=history[-1200:])
        if d.get("action") == "reply" and d.get("reply"):
            ig("POST", "me/messages", _json={"recipient": {"id": sender.get("id")}, "message": {"text": d["reply"][:1000]}})
            note(f"Replied to a DM from @{sender.get('username', sender.get('id'))}")
            budget[0] -= 1
        elif d.get("action") == "flag":
            state["flagged"].append({"when": today, "type": "dm", "from": sender.get("username"), "text": last.get("message"), "why": d.get("reason")})
            note("Flagged a DM for you")
        state["replied_messages"].append(last["id"])
    state["replied_messages"] = state["replied_messages"][-3000:]

# ---------- 4. write new posts ----------
POST_WRITER = BRAND + """

Write new Instagram posts for Plot to Keys. Each post is a branded graphic plus a caption.
Mix: planning tips per nation, money tips, build tips, app features, community/forum, engagement questions.
Do not repeat any existing headline. Use ONLY facts from the fact sheet; if unsure, write a general tip with no numbers.
Return ONLY a JSON array of objects with these keys:
 id (kebab-case, short), theme ("cream" or "blue"), tag (2-3 words), headline (max 60 chars; wrap ONE key phrase in _underscores_ to highlight it),
 layout ("text" | "big" | "list"), text (max 170 chars; may use **bold**; for text/big layouts), big (for "big": max 9 chars, e.g. "8 weeks"),
 items (for "list": 3-6 short items), scene (false for big/list layouts), caption (80-160 words, British English, 2-4 emojis, ends with a question or tip; no hashtags, no link).
"""
HASHTAGS = "#selfbuild #ukselfbuild #selfbuilduk #housebuild #customhome #newbuild #buildingmyhome #dreamhome #homebuilding #plottokeys"

def refill():
    posts = load(POSTS, [])
    left = [p for p in posts if p["id"] not in state["posted"]]
    if len(left) >= 7: return log(f"{len(left)} posts left in the queue.")
    if not ANTHROPIC_KEY: return note(f"Only {len(left)} posts left. Add ANTHROPIC_API_KEY so the bot can write more.")
    existing = "\n".join(p["headline"] for p in posts)
    new = parse_json(claude(POST_WRITER, f"Existing headlines:\n{existing}\n\nWrite 14 new posts.", max_tokens=8000)) or []
    added = 0
    for p in new:
        if not isinstance(p, dict) or not p.get("headline") or not p.get("caption"): continue
        p["id"] = f"{today}-{added+1:02d}-" + re.sub(r"[^a-z0-9-]", "", str(p.get("id", "post")).lower())[:30]
        p["caption"] = p["caption"].strip() + "\n\n📲 Plot to Keys is free on the App Store. Link in bio.\n\n" + HASHTAGS
        if p.get("layout") == "text": p.pop("layout")
        posts.append(p); added += 1
    save(POSTS, posts)
    open(os.path.join(ROOT, ".needs-render"), "w").write("1")
    note(f"Wrote {added} new posts (images render in the next step).")

# ---------- 5. weekly report ----------
def weekly_report(user):
    if now.weekday() != 0 or state.get("last_report") == today or now.hour < POST_HOUR: return
    host, login, pw = os.environ.get("SMTP_HOST"), os.environ.get("SMTP_USER"), os.environ.get("SMTP_PASS")
    sender = os.environ.get("SMTP_FROM", REPORT_TO)
    media = ig("GET", f"{user['user_id']}/media", fields="id,caption,timestamp,like_count,comments_count", limit=7).get("data", [])
    lines = [f"Plot to Keys Instagram, week to {today}", "",
             f"Followers: {user.get('followers_count')}   (last week: {state.get('last_followers', 'n/a')})",
             f"Posts published in total: {len(state['posted'])}", "", "Last 7 posts:"]
    for m in media:
        lines.append(f"  {m['timestamp'][:10]}  ❤ {m.get('like_count',0)}  💬 {m.get('comments_count',0)}  {(m.get('caption') or '').splitlines()[0][:60]}")
    flagged = [f for f in state["flagged"] if f["when"] >= (now.date() - dt.timedelta(days=7)).isoformat()]
    lines += ["", f"Left for you to answer ({len(flagged)}):"] + [f"  [{f['type']}] @{f.get('from')}: {str(f.get('text'))[:140]}  ({f.get('why')})" for f in flagged]
    left = len([p for p in load(POSTS, []) if p['id'] not in state['posted']])
    lines += ["", f"Posts left in the queue: {left}", "", "Recent activity:"] + ["  " + l for l in state["log"][-25:]]
    body = "\n".join(lines)
    print(body)
    if host and login and pw and not DRY:
        msg = MIMEText(body, "plain", "utf-8"); msg["Subject"] = f"Instagram weekly report: {user.get('followers_count')} followers"
        msg["From"] = f"Plot to Keys bot <{sender}>"; msg["To"] = REPORT_TO
        with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", "587"))) as s:
            s.starttls(); s.login(login, pw); s.send_message(msg)
        note("Weekly report emailed")
    state["last_report"] = today; state["last_followers"] = user.get("followers_count")

# ---------- 6. token refresh ----------
def refresh_token():
    last = state.get("token_refreshed")
    if last and (now.date() - dt.date.fromisoformat(last)).days < 7: return
    if DRY: return
    r = requests.get("https://graph.instagram.com/refresh_access_token",
                     params={"grant_type": "ig_refresh_token", "access_token": TOKEN}, timeout=60)
    if r.status_code >= 400:
        return note(f"Token refresh failed: {r.text[:200]}")
    new = r.json().get("access_token")
    if new and os.environ.get("GH_PAT") and new != TOKEN:
        subprocess.run(["gh", "secret", "set", "IG_ACCESS_TOKEN", "--repo", REPO, "--body", new],
                       env={**os.environ, "GH_TOKEN": os.environ["GH_PAT"]}, check=False, capture_output=True)
    state["token_refreshed"] = today
    note("Instagram token refreshed (valid for another 60 days)")

def main():
    if not TOKEN:
        print("Waiting for setup: IG_ACCESS_TOKEN is not set yet. See SETUP.md.")
        return
    errors = []
    user = me()
    log(f"Running as @{user.get('username')} ({user.get('followers_count')} followers){' [DRY RUN]' if DRY else ''}")
    budget = [MAX_REPLIES]
    for step in (lambda: refresh_token(), lambda: publish_today(user), lambda: handle_comments(user, budget),
                 lambda: handle_dms(user, budget), lambda: refill(), lambda: weekly_report(user)):
        try: step()
        except Exception as e:
            errors.append(str(e)); note(f"Error: {str(e)[:300]}")
    save(STATE, state)
    if errors: sys.exit(1)

if __name__ == "__main__":
    main()
