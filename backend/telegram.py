"""Control JARVIS from your phone through your own Telegram bot: official, free, no Twilio, no tunnel, no open ports.
Pairing: you enter your phone number in JARVIS, message the bot, and tap "Share my number". Telegram itself vouches for
the number, and JARVIS only pairs if it matches. After that only your account is obeyed."""
import asyncio, re, time
from pathlib import Path
from types import SimpleNamespace
import httpx
import brain, core, tools, voice

STATE = {"running": False, "error": "", "task": None, "worker": None, "q": None, "pending": None, "bot": "", "client": None, "fails": {}}
API = "https://api.telegram.org/bot{}/{}"
MEDIA_EXT = {".png", ".jpg", ".jpeg", ".webp"}


def cfg(): return core.get_settings()["telegram"]
def _tok(): return core.get_key("telegram_token") or ""
def digits(n): return re.sub(r"\D", "", n or "")
def same_number(a, b):
    a, b = digits(a), digits(b)
    return bool(a and b and (a == b or a[-10:] == b[-10:]))


def plain(t):
    t = re.sub(r"```(?:\w+)?\n?(.*?)```", r"\1", t, flags=re.S)
    t = re.sub(r"\*\*(.+?)\*\*", r"\1", t)
    t = re.sub(r"^#{1,6}\s*", "", t, flags=re.M)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1 (\2)", t)
    return t.strip() or "Done."


def chunks(t, n=3800):
    out, cur = [], ""
    for line in t.split("\n"):
        while len(line) > n:
            if cur: out.append(cur); cur = ""
            out.append(line[:n]); line = line[n:]
        if len(cur) + len(line) + 1 > n: out.append(cur); cur = line
        else: cur = (cur + "\n" + line) if cur else line
    if cur: out.append(cur)
    return out or ["Done."]


async def _api(h, method, **params):
    r = await h.post(API.format(_tok(), method), json=params)
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(data.get("description", "Telegram error"))
    return data["result"]


async def _say(h, chat, text, **kw):
    for part in chunks(plain(text)):
        await _api(h, "sendMessage", chat_id=chat, text=part, **kw)


async def _send_file(h, chat, path):
    p = Path(path)
    if not p.exists(): return
    size = p.stat().st_size
    if size > 49 * 2**20:
        await _say(h, chat, f"{p.name} is too big to send ({size // 2**20} MB). It is saved on your laptop: {p}")
        return
    ext = p.suffix.lower()
    method, field = (("sendPhoto", "photo") if ext in MEDIA_EXT and size < 10 * 2**20 else ("sendVideo", "video") if ext in (".mp4", ".mov", ".mkv", ".webm")
                     else ("sendAudio", "audio") if ext in (".mp3", ".m4a", ".wav") else ("sendDocument", "document"))
    data = await asyncio.to_thread(p.read_bytes)
    r = await h.post(API.format(_tok(), method), data={"chat_id": chat}, files={field: (p.name, data)}, timeout=180)
    if not r.json().get("ok"):
        await _say(h, chat, f"Could not send {p.name}: {r.json().get('description', '')}. It is saved on your laptop: {p}")


async def _download(h, file_id, name):
    info = await _api(h, "getFile", file_id=file_id)
    r = await h.get(f"https://api.telegram.org/file/bot{_tok()}/{info['file_path']}", timeout=120)
    folder = tools.workspace() / "Inbox"
    folder.mkdir(exist_ok=True)
    f = folder / f"{int(time.time())}-{re.sub(r'[^A-Za-z0-9._-]', '_', name)}"
    f.write_bytes(r.content)
    return f


async def push(text):
    """Send a notification to the paired phone."""
    h, chat = STATE["client"], cfg()["chat_id"]
    if not (STATE["running"] and h and chat): return False
    try:
        await _say(h, chat, text)
        return True
    except Exception:
        return False


@tools.tool("send_to_phone", "system", "send_to_phone(text='', path='') - send a message and/or a file (photo, video, document) to the user's phone through Telegram")
async def send_to_phone(ctx, text="", path=""):
    h, chat = STATE["client"], cfg()["chat_id"]
    if not (STATE["running"] and h and chat):
        return "The phone chat is not connected. Set it up in Settings, Phone."
    if text: await _say(h, chat, text)
    if path: await _send_file(h, chat, path)
    return "Sent to your phone."


# ───────────── pairing and message handling ─────────────
async def _pair(h, m):
    chat, uid = m["chat"]["id"], m["from"]["id"]
    if STATE["fails"].get(uid, 0) >= 5: return
    ct = m.get("contact")
    if ct and ct.get("user_id") == uid:
        if same_number(ct.get("phone_number"), cfg()["owner_phone"]):
            core.save_settings({"telegram": {"chat_id": uid, "name": m["from"].get("first_name", "")}})
            await _say(h, chat, "Paired. I'm JARVIS. Send me a message, a voice note, a photo or a video, and I'll act on your laptop.", reply_markup={"remove_keyboard": True})
        else:
            STATE["fails"][uid] = STATE["fails"].get(uid, 0) + 1
            await _say(h, chat, "That number doesn't match the number set in JARVIS, so I can't pair with you.", reply_markup={"remove_keyboard": True})
        return
    await _say(h, chat, "Hello. To make sure it's really you, tap the button below to share your phone number.",
               reply_markup={"keyboard": [[{"text": "Share my number", "request_contact": True}]], "resize_keyboard": True, "one_time_keyboard": True})


async def _on_update(h, u):
    c = cfg()
    cq = u.get("callback_query")
    if cq:
        if cq["from"]["id"] == c["chat_id"] and str(cq.get("data", "")).startswith("ap:"):
            _, aid, val = cq["data"].split(":")
            tools.resolve_approval(aid, val == "1")
            await _api(h, "answerCallbackQuery", callback_query_id=cq["id"], text="Allowed" if val == "1" else "Declined")
        return
    m = u.get("message")
    if not m or m["chat"].get("type") != "private": return
    if not c["chat_id"]:
        await _pair(h, m)
        return
    if m["from"]["id"] != c["chat_id"]:
        await _say(h, m["chat"]["id"], "This is a private assistant.")
        return
    chat = m["chat"]["id"]
    text = (m.get("text") or m.get("caption") or "").strip()
    if text.startswith("/start") or text.startswith("/help"):
        await _say(h, chat, "JARVIS is online. Just tell me what to do, for example: open YouTube, lock my laptop, edit this photo, check my email. Say screenshot to see your screen.")
        return
    if text.startswith("/screen"): text = "take a screenshot"
    notes, extra = [], []
    try:
        if m.get("photo"): notes.append(str(await _download(h, m["photo"][-1]["file_id"], "photo.jpg")))
        for key, nm in (("video", "video.mp4"), ("document", "file")):
            if m.get(key): notes.append(str(await _download(h, m[key]["file_id"], m[key].get("file_name") or nm)))
        for key in ("voice", "audio", "video_note"):
            if m.get(key):
                f = await _download(h, m[key]["file_id"], "voice.ogg" if key == "voice" else "audio.mp3")
                t = await asyncio.to_thread(voice.groq_transcribe, f.read_bytes(), f.name, "audio/ogg")
                if t: extra.append(t)
                else:
                    await _say(h, chat, "I can't understand voice notes yet. Connect a free Groq key in AI Models and I will.")
                    return
    except RuntimeError as e:
        await _say(h, chat, f"I couldn't download that file ({e}). Telegram bots can receive files up to 20 MB.")
        return
    prompt = " ".join([text] + extra).strip()
    if notes: prompt += "\n\n[The user sent file(s), saved on the laptop at: " + ", ".join(notes) + "]"
    if prompt: await STATE["q"].put((chat, prompt))


async def _worker(h):
    hist = []
    while True:
        chat, text = await STATE["q"].get()
        files, reply = [], [None]

        async def typing():
            while True:
                try: await _api(h, "sendChatAction", chat_id=chat, action="typing")
                except Exception: pass
                await asyncio.sleep(4)

        async def emit(e):
            if e["type"] == "approval":
                STATE["pending"] = e["id"]
                what = ", ".join(str(v)[:80] for v in e["args"].values())
                await _api(h, "sendMessage", chat_id=chat, text=f"JARVIS wants to use {e['tool']}: {what}",
                           reply_markup={"inline_keyboard": [[{"text": "Allow", "callback_data": f"ap:{e['id']}:1"}, {"text": "Decline", "callback_data": f"ap:{e['id']}:0"}]]})
            elif e["type"] == "file": files.append(e["path"])
            elif e["type"] == "final": reply[0] = e["text"]
            elif e["type"] == "error": reply[0] = "Something went wrong: " + e["text"]

        ty = asyncio.create_task(typing())
        try:
            await brain.run(SimpleNamespace(message=text, history=hist[-10:], mode="phone", team=False), emit)
        except Exception as ex:  # noqa
            reply[0] = f"Something went wrong: {ex}"
        finally:
            ty.cancel()
        STATE["pending"] = None
        body = reply[0] or "Done."
        hist += [{"role": "user", "content": text}, {"role": "assistant", "content": body}]
        try:
            await _say(h, chat, body)
            for f in files: await _send_file(h, chat, f)
        except Exception as ex:  # noqa
            STATE["error"] = f"Could not send reply: {ex}"


async def _loop():
    h = STATE["client"]
    STATE["worker"] = asyncio.create_task(_worker(h))
    offset = 0
    try:
        while True:
            try:
                for u in await _api(h, "getUpdates", offset=offset, timeout=25, allowed_updates=["message", "callback_query"]):
                    offset = u["update_id"] + 1
                    try: await _on_update(h, u)
                    except Exception as e:  # noqa
                        STATE["error"] = f"Message problem: {e}"[:200]
                if STATE["error"].startswith("Connection"): STATE["error"] = ""
            except httpx.HTTPError:
                STATE["error"] = "Connection problem, retrying…"
                await asyncio.sleep(3)
            except RuntimeError as e:
                STATE["error"] = str(e)
                if "Unauthorized" in str(e): break
                await asyncio.sleep(5)
    finally:
        if STATE["worker"]: STATE["worker"].cancel()
        STATE["running"] = False


async def start():
    if STATE["running"]: return
    if not _tok(): raise RuntimeError("Paste your bot token first.")
    if not digits(cfg()["owner_phone"]): raise RuntimeError("Enter your phone number first.")
    h = httpx.AsyncClient(timeout=40)
    try:
        me = await _api(h, "getMe")
    except Exception as e:
        await h.aclose()
        raise RuntimeError(f"Telegram rejected the bot token ({e}).")
    try: await _api(h, "deleteWebhook")
    except Exception: pass
    STATE.update(running=True, error="", bot=me.get("username", ""), client=h, q=asyncio.Queue(), pending=None, fails={})
    STATE["task"] = asyncio.create_task(_loop())


async def stop():
    for k in ("task", "worker"):
        if STATE.get(k): STATE[k].cancel()
    if STATE.get("client"): await STATE["client"].aclose()
    STATE.update(running=False, client=None)


def status():
    c = cfg()
    return {"running": STATE["running"], "error": STATE["error"], "bot": STATE["bot"], "paired": bool(c["chat_id"]), "name": c["name"]}
