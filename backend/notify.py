"""Notifications and new email, said aloud or forwarded to your phone.
Social media: JARVIS never logs into your accounts. Instead it reads the notification banners Windows already shows
(Instagram, Facebook, WhatsApp, X, Gmail... from a browser or an app) from Windows' own notification log."""
import asyncio, html, os, re, shutil, sqlite3, tempfile, time
from collections import deque
from pathlib import Path
import core, mailbox, telegram, tools, voice as voice_engine

FEED: deque = deque(maxlen=200)
_n = [0]
ERR = {"msg": ""}
WPN = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Notifications" / "wpndatabase.db"


def cfg(): return core.get_settings()["notify"]


def add(kind, app, title, body):
    _n[0] += 1
    it = {"id": _n[0], "ts": time.time(), "kind": kind, "app": app, "title": title, "body": body}
    FEED.append(it)
    return it


def parse_payload(blob):
    s = blob.decode("utf-8", "ignore") if isinstance(blob, (bytes, bytearray)) else str(blob or "")
    texts = [html.unescape(re.sub(r"<[^>]+>", "", t)).strip() for t in re.findall(r"<text[^>]*>(.*?)</text>", s, flags=re.S)]
    return [t for t in texts if t]


def app_name(primary_id, texts):
    if texts and len(texts) > 1:
        last = texts[-1].lower().removeprefix("via ").strip()
        if re.fullmatch(r"[\w-]+(\.[\w-]+)+", last):
            return last
    p = (primary_id or "").split("!")[0]
    name = p.split("_")[0].split(".")[-1] if p else ""
    return {"MSEdge": "Edge"}.get(name, name) or "App"


def _connect():
    if os.name != "nt": raise RuntimeError("Windows only")
    try:
        c = sqlite3.connect(WPN.as_uri() + "?mode=ro", uri=True, timeout=2)
        c.execute("select 1 from Notification limit 1")
        return c
    except Exception:
        tmp = Path(tempfile.mkdtemp())
        for suf in ("", "-wal", "-shm"):
            src = Path(str(WPN) + suf)
            if src.exists(): shutil.copy(src, tmp / ("wpn.db" + suf))
        return sqlite3.connect(tmp / "wpn.db")


def read_after(last):
    c = _connect()
    try:
        rows = c.execute("SELECT n.Id, n.Payload, h.PrimaryId FROM Notification n LEFT JOIN NotificationHandler h ON n.HandlerId = h.RecordId "
                         "WHERE n.Id > ? ORDER BY n.Id", (last,)).fetchall()
        mx = c.execute("SELECT COALESCE(MAX(Id), 0) FROM Notification").fetchone()[0]
        return rows, mx
    finally:
        c.close()


def passes_filter(it):
    words = [w.strip().lower() for w in cfg()["filter"].split(",") if w.strip()]
    return not words or any(w in f"{it['app']} {it['title']} {it['body']}".lower() for w in words)


async def _speaker(q):
    while True:
        text = await q.get()
        voice_engine.VOICE.speak(text)
        for _ in range(100):
            await asyncio.sleep(0.3)
            p = voice_engine.VOICE.say_proc
            if not (p and p.poll() is None): break


async def _announce(it, q):
    c = cfg()
    spoken = f"{it['app']}: {it['title']}. {it['body']}".strip() if it["kind"] == "notification" else f"New email from {it['app']}. {it['title']}."
    if (it["kind"] == "notification" and c["announce"]) or (it["kind"] == "email" and c["emails"]):
        await q.put(spoken[:300])
    if c["forward"]:
        await telegram.push(("Notification: " if it["kind"] == "notification" else "Email: ") + f"{it['app']}\n{it['title']}\n{it['body']}".strip())


async def watcher():
    last_n, last_uid, last_mail = None, None, 0.0
    q: asyncio.Queue = asyncio.Queue()
    asyncio.create_task(_speaker(q))
    while True:
        c = cfg()
        try:
            if c["enabled"] and os.name == "nt":
                if last_n is None:
                    _, last_n = await asyncio.to_thread(read_after, 1 << 60)
                else:
                    rows, mx = await asyncio.to_thread(read_after, last_n)
                    last_n = max(last_n, mx)
                    for _id, payload, pid in rows:
                        texts = parse_payload(payload)
                        if not texts: continue
                        app = app_name(pid, texts)
                        body_parts = texts[1:-1] if len(texts) > 2 and app == texts[-1].lower().removeprefix("via ").strip() else texts[1:]
                        it = {"app": app, "title": texts[0], "body": " ".join(body_parts)}
                        if "jarvis" in app.lower() or not passes_filter(it): continue
                        await _announce(add("notification", app, it["title"], it["body"]), q)
                ERR["msg"] = ""
        except Exception as e:  # noqa
            ERR["msg"] = f"Notifications: {type(e).__name__}: {e}"[:200]
        try:
            if c["emails"] and time.time() - last_mail > 120:
                last_mail = time.time()
                if last_uid is None:
                    last_uid = await asyncio.to_thread(mailbox.latest_uid)
                else:
                    rows = await asyncio.to_thread(mailbox.fetch_headers, False, 8, last_uid)
                    if rows:
                        last_uid = max(r["uid"] for r in rows)
                        for r in reversed(rows[:3]):
                            await _announce(add("email", re.sub(r"<.*?>", "", r["from"]).strip() or r["from"], r["subject"], ""), q)
        except Exception as e:  # noqa
            ERR["msg"] = f"Email: {type(e).__name__}: {e}"[:200]
        await asyncio.sleep(2)


@tools.tool("recent_notifications", "email", "recent_notifications(limit=10) - the latest notifications (social media, apps) and new emails JARVIS has seen")
def recent_notifications(ctx, limit=10):
    items = list(FEED)[-int(limit):][::-1]
    if not items:
        return "No notifications yet. They appear once 'Read Windows notifications' is switched on in Settings."
    return "\n".join(f"[{i['kind']}] {i['app']}: {i['title']} {i['body']}".strip() for i in items)
