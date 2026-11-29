"""WhatsApp from your phone, through Twilio's WhatsApp sandbox.
JARVIS asks Twilio for new messages every few seconds (outgoing connections only), so nothing is exposed to the internet
and no tunnel or webhook is needed. Only messages from YOUR WhatsApp number are obeyed."""
import asyncio, re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from types import SimpleNamespace
import httpx
import brain, core, tools, voice

STATE = {"running": False, "error": "", "task": None, "worker": None, "pending": None, "q": None, "active_until": 0.0}
API = "https://api.twilio.com/2010-04-01/Accounts/"
EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "video/mp4": ".mp4", "video/3gpp": ".3gp",
       "audio/ogg": ".ogg", "audio/mpeg": ".mp3", "application/pdf": ".pdf"}


def cfg(): return core.get_settings()["whatsapp"]
def norm(n): return re.sub(r"[^\d+]", "", n or "")
def wa(n):
    n = norm(n)
    return "whatsapp:" + (n if n.startswith("+") else "+" + n)


def to_whatsapp(t):
    t = re.sub(r"```(?:\w+)?\n?(.*?)```", r"\1", t, flags=re.S)
    t = re.sub(r"\*\*(.+?)\*\*", r"*\1*", t)
    t = re.sub(r"^#{1,6}\s*", "", t, flags=re.M)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1: \2", t)
    return t.strip() or "Done."


def chunks(t, n=1500):
    out, cur = [], ""
    for line in t.split("\n"):
        while len(line) > n:
            if cur: out.append(cur); cur = ""
            out.append(line[:n]); line = line[n:]
        if len(cur) + len(line) + 1 > n:
            out.append(cur); cur = line
        else:
            cur = (cur + "\n" + line) if cur else line
    if cur: out.append(cur)
    return out or ["Done."]


async def _send(h, text):
    c = cfg()
    for part in chunks(to_whatsapp(text)):
        r = await h.post(f"{API}{c['twilio_sid']}/Messages.json", data={"From": wa(c["sandbox_number"]), "To": wa(c["owner_number"]), "Body": part})
        if r.status_code >= 400:
            STATE["error"] = f"Could not send a reply ({r.status_code}): {r.text[:200]}"
            return False
        await asyncio.sleep(3.2)  # the sandbox allows one message every 3 seconds
    return True


async def _media(h, m):
    paths, texts = [], []
    if int(m.get("num_media") or 0) == 0:
        return paths, texts
    r = await h.get("https://api.twilio.com" + m["subresource_uris"]["media"])
    for i, it in enumerate(r.json().get("media_list", [])):
        ct = it.get("content_type", "")
        d = await h.get("https://api.twilio.com" + it["uri"].replace(".json", ""), follow_redirects=True)
        if ct.startswith("audio/"):
            t = await asyncio.to_thread(voice.groq_transcribe, d.content, f"voice{EXT.get(ct, '.ogg')}", ct)
            if t:
                texts.append(t)
                continue
        folder = tools.workspace() / "Inbox"
        folder.mkdir(exist_ok=True)
        f = folder / f"{m['sid']}-{i}{EXT.get(ct, '.bin')}"
        f.write_bytes(d.content)
        paths.append(str(f))
    return paths, texts


async def _handle(h, m):
    body = (m.get("body") or "").strip()
    STATE["active_until"] = asyncio.get_running_loop().time() + 120
    if STATE["pending"] and body.lower() in ("yes", "y", "no", "n", "allow", "deny", "ok", "okay"):
        tools.resolve_approval(STATE["pending"], body.lower() in ("yes", "y", "allow", "ok", "okay"))
        return
    paths, texts = await _media(h, m)
    prompt = " ".join([body] + texts).strip()
    if paths:
        prompt += "\n\n[The user sent file(s), saved on the laptop at: " + ", ".join(paths) + "]"
    if not prompt:
        return
    if STATE["pending"]:
        await _send(h, "I'm waiting for your YES or NO on the action I asked about.")
        return
    await STATE["q"].put(prompt)


async def _worker(h):
    hist = []
    while True:
        text = await STATE["q"].get()
        files, reply = [], [None]

        async def emit(e):
            if e["type"] == "approval":
                STATE["pending"] = e["id"]
                what = ", ".join(str(v)[:80] for v in e["args"].values())
                await _send(h, f"JARVIS wants to use *{e['tool']}* ({what}).\nReply *YES* to allow or *NO* to decline.")
            elif e["type"] == "file": files.append(f"{e['name']}: {e['path']}")
            elif e["type"] == "final": reply[0] = e["text"]
            elif e["type"] == "error": reply[0] = "Something went wrong: " + e["text"]

        try:
            await brain.run(SimpleNamespace(message=text, history=hist[-10:], mode="whatsapp", team=False), emit)
        except Exception as ex:  # noqa
            reply[0] = f"Something went wrong: {ex}"
        STATE["pending"] = None
        body = reply[0] or "Done."
        hist += [{"role": "user", "content": text}, {"role": "assistant", "content": body}]
        if files:
            body += "\n\nSaved on your laptop:\n" + "\n".join(files)
        await _send(h, body)


async def _loop():
    c, tok = cfg(), core.get_key("twilio_token")
    started = datetime.now(timezone.utc) - timedelta(seconds=3)
    seen: set = set()
    loop = asyncio.get_running_loop()
    async with httpx.AsyncClient(timeout=30, auth=(c["twilio_sid"], tok)) as h:
        STATE["worker"] = asyncio.create_task(_worker(h))
        try:
            while True:
                try:
                    r = await h.get(f"{API}{c['twilio_sid']}/Messages.json", params={"To": wa(c["sandbox_number"]), "From": wa(c["owner_number"]), "PageSize": 20})
                    if r.status_code in (401, 403):
                        STATE["error"] = "Twilio rejected the Account SID or Auth Token."
                        break
                    for m in reversed(r.json().get("messages", [])):
                        if m["sid"] in seen: continue
                        seen.add(m["sid"])
                        sent = parsedate_to_datetime(m.get("date_sent") or m["date_created"])
                        if sent >= started and m.get("direction", "").startswith("inbound"):
                            await _handle(h, m)
                    if len(seen) > 500: seen.clear()
                    STATE["error"] = "" if not STATE["error"].startswith("Could not send") else STATE["error"]
                except (httpx.HTTPError, ValueError, KeyError) as e:
                    STATE["error"] = f"Connection problem, retrying: {type(e).__name__}"
                await asyncio.sleep(3 if loop.time() < STATE["active_until"] else 8)
        finally:
            if STATE["worker"]: STATE["worker"].cancel()
            STATE["running"] = False


async def start():
    if STATE["running"]: return
    c, tok = cfg(), core.get_key("twilio_token")
    missing = [n for n, v in [("Twilio Account SID", c["twilio_sid"]), ("Twilio Auth Token", tok), ("your WhatsApp number", c["owner_number"])] if not v]
    if missing:
        raise RuntimeError("Still needed: " + ", ".join(missing) + ".")
    async with httpx.AsyncClient(timeout=30, auth=(c["twilio_sid"], tok)) as h:
        r = await h.get(f"{API}{c['twilio_sid']}.json")
    if r.status_code in (401, 403):
        raise RuntimeError("Twilio rejected the Account SID or Auth Token. Check both.")
    STATE.update(running=True, error="", pending=None, q=asyncio.Queue(), active_until=0.0)
    STATE["task"] = asyncio.create_task(_loop())


async def stop():
    for k in ("task", "worker"):
        if STATE.get(k): STATE[k].cancel()
    STATE.update(running=False, pending=None)


def status():
    return {"running": STATE["running"], "error": STATE["error"]}
