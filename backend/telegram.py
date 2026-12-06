"""Control JARVIS from your phone through your own Telegram bot: official, free, no Twilio, no tunnel, no open ports.
Pairing: you enter your phone number in JARVIS, message the bot, and tap "Share my number". Telegram itself vouches for
the number, and JARVIS only pairs if it matches. After that only your account is obeyed."""
import asyncio, json, os, re, time
from pathlib import Path
from types import SimpleNamespace
import httpx
import brain, core, remote, tools, voice

STATE = {"watch": {}, "remote": {}, "running": False, "error": "", "task": None, "worker": None, "q": None, "pending": None, "bot": "", "client": None, "fails": {}}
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


# ───────────── screen view and remote control ─────────────
REMOTE_HELP = ("Remote control. Type a cell to click it, e.g. c3. Add a sub-cell for precision: c3-b2.\n"
               "dbl c3 · right c3 · zoom c3 · drag c3 f5 · type hello · key ctrl+c · scroll down 5\n/stop to end.")
RC = {"up": "up", "down": "down", "left": "left", "right": "right", "enter": "enter", "esc": "esc", "tab": "tab",
      "back": "backspace", "alttab": "alt+tab", "win": "win"}


def _rkb(grid=True):
    b = lambda t, d: {"text": t, "callback_data": "rc:" + d}
    return {"inline_keyboard": [
        [b("↑", "up"), b("↓", "down"), b("←", "left"), b("→", "right")],
        [b("Enter", "enter"), b("Esc", "esc"), b("Tab", "tab"), b("Backspace", "back")],
        [b("Alt+Tab", "alttab"), b("Win", "win"), b("Scroll ↑", "scrollup"), b("Scroll ↓", "scrolldown")],
        [b("Refresh", "refresh"), b("Grid " + ("off" if grid else "on"), "grid"), b("Close", "close")]]}


async def _send_photo(h, chat, jpg, caption="", kb=None):
    data = {"chat_id": str(chat), "caption": caption[:1000]}
    if kb: data["reply_markup"] = json.dumps(kb)
    r = await h.post(API.format(_tok(), "sendPhoto"), data=data, files={"photo": ("screen.jpg", jpg, "image/jpeg")}, timeout=90)
    j = r.json()
    if not j.get("ok"): raise RuntimeError(j.get("description", "Could not send the picture"))
    return j["result"]["message_id"]


async def _edit_photo(h, chat, mid, jpg, caption="", kb=None):
    data = {"chat_id": str(chat), "message_id": str(mid), "media": json.dumps({"type": "photo", "media": "attach://shot", "caption": caption[:1000]})}
    if kb: data["reply_markup"] = json.dumps(kb)
    r = await h.post(API.format(_tok(), "editMessageMedia"), data=data, files={"shot": ("screen.jpg", jpg, "image/jpeg")}, timeout=90)
    j = r.json()
    if not j.get("ok") and "not modified" not in str(j.get("description", "")):
        raise RuntimeError(j.get("description", "Could not update the picture"))


def _stop_sessions(chat):
    t = STATE["watch"].pop(chat, None)
    if t: t.cancel()
    STATE["remote"].pop(chat, None)


async def _watch(h, chat, secs):
    mid, end = None, time.time() + 600
    try:
        while time.time() < end:
            jpg = await asyncio.to_thread(remote.screenshot_jpeg, False)
            cap = f"Live view {time.strftime('%H:%M:%S')}  ·  /stop to end"
            if mid is None: mid = await _send_photo(h, chat, jpg, cap)
            else: await _edit_photo(h, chat, mid, jpg, cap)
            await asyncio.sleep(secs)
        await _say(h, chat, "Live view ended after 10 minutes. Send /watch to start it again.")
    except asyncio.CancelledError:
        pass
    except Exception as e:  # noqa
        await _say(h, chat, f"Live view stopped: {e}")
    finally:
        STATE["watch"].pop(chat, None)


def _full_control():
    return bool(cfg().get("full_control"))


async def _remote_open(h, chat):
    if not _full_control():
        await _say(h, chat, "Remote control is off. On your laptop open JARVIS, Settings, Phone, and tick “Full control from my phone”.")
        return
    jpg = await asyncio.to_thread(remote.screenshot_jpeg, True)
    STATE["remote"][chat] = {"msg": await _send_photo(h, chat, jpg, REMOTE_HELP, _rkb(True)), "grid": True}


async def _remote_refresh(h, chat, delay=0.7):
    st = STATE["remote"].get(chat)
    if not st: return
    await asyncio.sleep(delay)
    jpg = await asyncio.to_thread(remote.screenshot_jpeg, st["grid"])
    await _edit_photo(h, chat, st["msg"], jpg, REMOTE_HELP + f"\n{time.strftime('%H:%M:%S')}", _rkb(st["grid"]))


async def _remote_act(h, chat, cmd):
    if cmd["kind"] == "zoom":
        jpg = await asyncio.to_thread(remote.zoom_jpeg, cmd["a"])
        await _send_photo(h, chat, jpg, f"Zoom on {cmd['a'].upper()}. Click inside it with e.g. {cmd['a'].lower()}-b2")
        return
    res = await asyncio.to_thread(remote.perform, cmd)
    if res.startswith(("DENIED", "Could not", "Unknown")): await _say(h, chat, res)
    await _remote_refresh(h, chat)


async def _on_remote_button(h, cq, name):
    chat = cq["message"]["chat"]["id"]
    if name == "cancelpower":
        await asyncio.to_thread(tools.REGISTRY["power"]["fn"], None, "cancel")
        await _api(h, "answerCallbackQuery", callback_query_id=cq["id"], text="Cancelled")
        return
    st = STATE["remote"].get(chat)
    if not (_full_control() and st):
        await _api(h, "answerCallbackQuery", callback_query_id=cq["id"], text="Remote control is not active. Send /remote.")
        return
    await _api(h, "answerCallbackQuery", callback_query_id=cq["id"])
    if name == "close":
        STATE["remote"].pop(chat, None)
        await _say(h, chat, "Remote control closed.")
    elif name == "refresh": await _remote_refresh(h, chat, 0)
    elif name == "grid":
        st["grid"] = not st["grid"]
        await _remote_refresh(h, chat, 0)
    elif name in ("scrollup", "scrolldown"): await _remote_act(h, chat, {"kind": "scroll", "dir": "up" if name == "scrollup" else "down", "n": 5})
    elif name in RC: await _remote_act(h, chat, {"kind": "key", "keys": RC[name]})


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
        data = str(cq.get("data", ""))
        if cq["from"]["id"] == c["chat_id"]:
            if data.startswith("ap:"):
                _, aid, val = data.split(":")
                tools.resolve_approval(aid, val == "1")
                await _api(h, "answerCallbackQuery", callback_query_id=cq["id"], text="Allowed" if val == "1" else "Declined")
            elif data.startswith("rc:"):
                await _on_remote_button(h, cq, data[3:])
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
    low = text.lower()
    if low.startswith("/start") or low.startswith("/help"):
        await _say(h, chat, "JARVIS is online. Tell me what to do (open YouTube, lock my laptop, edit this photo, check my email).\n"
                            "/screen  one screenshot\n/watch  live view, refreshed every few seconds\n/remote  tap-to-click remote control\n/stop  end live view or remote")
        return
    if low.startswith("/stop"):
        _stop_sessions(chat)
        await _say(h, chat, "Stopped.")
        return
    if low.startswith("/watch"):
        _stop_sessions(chat)
        m2 = re.search(r"\d+", low)
        STATE["watch"][chat] = asyncio.create_task(_watch(h, chat, max(2, min(30, int(m2.group()))) if m2 else 4))
        return
    if low.startswith("/remote"):
        _stop_sessions(chat)
        await _remote_open(h, chat)
        return
    if low.startswith("/screen"): text = "take a screenshot"
    if chat in STATE["remote"] and _full_control():
        cmd = remote.parse_command(text)
        if cmd:
            await _remote_act(h, chat, cmd)
            return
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
        files, reply, power = [], [None], [False]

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
            elif e["type"] == "tool" and e["name"] == "power" and str(e["args"].get("action")) in ("shutdown", "restart"): power[0] = True
            elif e["type"] == "final": reply[0] = e["text"]
            elif e["type"] == "error": reply[0] = "Something went wrong: " + e["text"]

        ty = asyncio.create_task(typing())
        try:
            await brain.run(SimpleNamespace(message=text, history=hist[-10:], mode="phone", team=False, trusted=_full_control()), emit)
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
            if power[0]:
                await _api(h, "sendMessage", chat_id=chat, text="Your laptop will shut down or restart in about 20 seconds.", reply_markup={"inline_keyboard": [[{"text": "Cancel", "callback_data": "rc:cancelpower"}]]})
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
    try:
        await _api(h, "setMyCommands", commands=[{"command": "screen", "description": "One screenshot of the laptop"}, {"command": "watch", "description": "Live view of the laptop screen"},
                                                {"command": "remote", "description": "Tap-to-click remote control"}, {"command": "stop", "description": "End live view or remote"}, {"command": "help", "description": "What I can do"}])
    except Exception: pass
    STATE.update(running=True, error="", bot=me.get("username", ""), client=h, q=asyncio.Queue(), pending=None, fails={})
    STATE["task"] = asyncio.create_task(_loop())


async def stop():
    for k in ("task", "worker"):
        if STATE.get(k): STATE[k].cancel()
    if STATE.get("client"): await STATE["client"].aclose()
    for ch in list(STATE["watch"]): _stop_sessions(ch)
    STATE.update(running=False, client=None)


def status():
    c = cfg()
    return {"running": STATE["running"], "error": STATE["error"], "bot": STATE["bot"], "paired": bool(c["chat_id"]), "name": c["name"]}
