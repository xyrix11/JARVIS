"""JARVIS backend: local FastAPI server, bound to 127.0.0.1 and protected by a per-launch bearer token."""
import argparse, asyncio, json, os, secrets, threading, time
from pathlib import Path
import psutil, uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
import brain, core, learn, mailbox, notify, providers, telegram, tools, voice as voice_engine

PORT = int(os.getenv("JARVIS_PORT", 8765))
TOKEN = os.getenv("JARVIS_TOKEN", "dev-token")

app = FastAPI(title="JARVIS")
app.add_middleware(CORSMiddleware, allow_origins=["http://tauri.localhost", "https://tauri.localhost", "tauri://localhost", "http://localhost:1420"],
                   allow_methods=["*"], allow_headers=["*"])


def auth(authorization: str = Header(default="")):
    if not secrets.compare_digest(authorization, f"Bearer {TOKEN}"):
        raise HTTPException(401, "Unauthorized")


A = [Depends(auth)]


@app.get("/health")
def health(): return {"ok": True}


# ---- models & keys ----
@app.get("/models", dependencies=A)
def models():
    s = core.get_settings()
    return [{"id": p, "name": n, "connected": bool(core.get_key(p)), "masked": core.mask(core.get_key(p)), "model": s["models"][p]}
            for p, n in core.PROVIDERS.items()]


class KeyReq(BaseModel):
    provider: str
    key: str


@app.post("/keys", dependencies=A)
async def set_key(r: KeyReq):
    if r.provider not in core.PROVIDERS: raise HTTPException(400, "Unknown provider")
    core.set_key(r.provider, r.key)
    ok, err = await providers.test(r.provider)
    if not ok: core.del_key(r.provider)
    return {"ok": ok, "error": err}


@app.delete("/keys/{provider}", dependencies=A)
def del_key(provider: str):
    core.del_key(provider); return {"ok": True}


@app.get("/settings", dependencies=A)
def get_settings(): return core.get_settings()


@app.put("/settings", dependencies=A)
def put_settings(patch: dict): return core.save_settings(patch)


# ---- chat (NDJSON stream) ----
class ChatReq(BaseModel):
    message: str
    history: list[dict] = []
    mode: str = "chat"
    team: bool = False


@app.post("/chat", dependencies=A)
async def chat(req: ChatReq):
    queue: asyncio.Queue = asyncio.Queue()

    async def emit(e): await queue.put(e)

    async def worker():
        try: await brain.run(req, emit)
        except providers.ProviderError as e: await emit({"type": "error", "text": str(e)})
        except Exception as e: await emit({"type": "error", "text": f"Internal error: {e}"})
        finally: await queue.put(None)

    task = asyncio.create_task(worker())

    async def gen():
        try:
            while (e := await queue.get()) is not None:
                yield json.dumps(e) + "\n"
        finally:
            task.cancel()

    return StreamingResponse(gen(), media_type="application/x-ndjson")


class ApproveReq(BaseModel):
    id: str
    allow: bool


@app.post("/approve", dependencies=A)
def approve(r: ApproveReq):
    tools.resolve_approval(r.id, r.allow); return {"ok": True}


# ---- direct PC actions (user-initiated: "ask" is satisfied, "deny" still enforced) ----
class PcReq(BaseModel):
    tool: str
    args: dict = {}


@app.post("/pc/action", dependencies=A)
async def pc_action(r: PcReq):
    if r.tool not in ("open_app", "open_url", "open_path", "power"): raise HTTPException(400, "Not allowed")
    if r.tool == "power" and r.args.get("action") not in ("lock", "sleep", "cancel"): raise HTTPException(400, "Not allowed")
    async def noop(e): pass
    ctx = tools.Ctx(emit=noop, settings=core.get_settings(), primary="", user_initiated=True)
    return {"result": await tools.execute(r.tool, r.args, ctx)}


@app.get("/audit", dependencies=A)
def audit(): return core.q("select ts,tool,args,outcome from audit order by id desc limit 60")


@app.get("/system", dependencies=A)
def system():
    m = psutil.virtual_memory()
    return {"cpu": psutil.cpu_percent(), "mem_used": round(m.used / 2**30, 1), "mem_total": round(m.total / 2**30, 1)}


# ---- memory & tasks ----
class TextReq(BaseModel):
    text: str


@app.get("/memory", dependencies=A)
def mem_list(): return core.q("select id,text,created from memory order by id desc")


@app.post("/memory", dependencies=A)
def mem_add(r: TextReq): tools.remember(None, r.text); return {"ok": True}


@app.delete("/memory/{i}", dependencies=A)
def mem_del(i: int): core.q("delete from memory where id=?", (i,)); return {"ok": True}


@app.get("/tasks", dependencies=A)
def task_list(): return core.q("select id,text,done from tasks order by done, id desc")


@app.post("/tasks", dependencies=A)
def task_add(r: TextReq): tools.add_task(None, r.text); return {"ok": True}


@app.patch("/tasks/{i}", dependencies=A)
def task_toggle(i: int, body: dict): core.q("update tasks set done=? where id=?", (1 if body.get("done") else 0, i)); return {"ok": True}


@app.delete("/tasks/{i}", dependencies=A)
def task_del(i: int): core.q("delete from tasks where id=?", (i,)); return {"ok": True}


# ---- email & files ----
class EmailCfg(BaseModel):
    user: str = ""
    host: str = "imap.gmail.com"
    password: str = ""


def _email_view():
    c = core.get_settings()["email"]
    return {"user": c["user"], "host": c["host"], "has_password": bool(core.get_key("email_pw"))}


@app.get("/email/config", dependencies=A)
def email_get(): return _email_view()


@app.put("/email/config", dependencies=A)
def email_put(c: EmailCfg):
    core.save_settings({"email": {"user": c.user.strip(), "host": c.host.strip() or "imap.gmail.com"}})
    if c.password.strip(): core.set_key("email_pw", c.password)
    return _email_view()


@app.post("/email/test", dependencies=A)
async def email_test():
    try: return {"result": await asyncio.to_thread(tools.REGISTRY["check_email"]["fn"], None)}
    except Exception as e: raise HTTPException(400, f"{type(e).__name__}: {e}")


def _in_workspace(path: str) -> Path:
    ws, p = tools.workspace().resolve(), Path(path).expanduser().resolve()
    if ws != p and ws not in p.parents: raise HTTPException(403, "Only files in the JARVIS workspace can be previewed.")
    if not p.is_file(): raise HTTPException(404, "File not found")
    return p


@app.get("/file", dependencies=A)
def file_get(path: str): return FileResponse(_in_workspace(path))


@app.get("/file/text", dependencies=A)
def file_text(path: str): return {"text": _in_workspace(path).read_text(encoding="utf-8", errors="replace")[:6000]}


# ---- voice ----
@app.post("/voice/start", dependencies=A)
def voice_start():
    try: voice_engine.VOICE.start()
    except Exception as e: raise HTTPException(400, str(e))
    return {"ok": True}


@app.post("/voice/stop", dependencies=A)
def voice_stop(): voice_engine.VOICE.stop(); return {"ok": True}


@app.post("/voice/ptt", dependencies=A)
def voice_ptt():
    try: voice_engine.VOICE.ptt()
    except Exception as e: raise HTTPException(400, str(e))
    return {"ok": True}


@app.get("/voice/poll", dependencies=A)
def voice_poll(after: int = 0): return voice_engine.VOICE.poll(after)


@app.post("/voice/speak", dependencies=A)
def voice_speak(r: TextReq): voice_engine.VOICE.speak(r.text); return {"ok": True}


@app.post("/voice/stop_speaking", dependencies=A)
def voice_stop_speaking(): voice_engine.VOICE.stop_speaking(); return {"ok": True}


# ---- phone chat (Telegram) ----
class TgCfg(BaseModel):
    owner_phone: str = ""
    autostart: bool = True
    full_control: bool = False
    token: str = ""


def _tg_view():
    return {"cfg": core.get_settings()["telegram"], "has_token": bool(core.get_key("telegram_token")), "status": telegram.status()}


@app.get("/telegram/config", dependencies=A)
def tg_get(): return _tg_view()


@app.put("/telegram/config", dependencies=A)
def tg_put(c: TgCfg):
    prev = core.get_settings()["telegram"]
    patch = {"owner_phone": c.owner_phone.strip(), "autostart": c.autostart, "full_control": c.full_control}
    if telegram.digits(c.owner_phone) != telegram.digits(prev["owner_phone"]): patch.update(chat_id=0, name="")  # new number: pair again
    core.save_settings({"telegram": patch})
    if c.token.strip(): core.set_key("telegram_token", c.token.strip())
    return _tg_view()


@app.post("/telegram/start", dependencies=A)
async def tg_start():
    try: await telegram.start()
    except Exception as e:
        telegram.STATE["error"] = str(e)
        raise HTTPException(400, str(e))
    return telegram.status()


@app.post("/telegram/stop", dependencies=A)
async def tg_stop(): await telegram.stop(); return telegram.status()


@app.post("/telegram/test", dependencies=A)
async def tg_test():
    if not await telegram.push("JARVIS test message. Your phone is connected."):
        raise HTTPException(400, "Not connected or not paired yet. Message your bot in Telegram and tap Share my number.")
    return {"ok": True}


@app.get("/telegram/unpair", dependencies=A)
def tg_unpair(): core.save_settings({"telegram": {"chat_id": 0, "name": ""}}); return telegram.status()


# ---- notifications feed, lessons ----
@app.get("/feed", dependencies=A)
def feed(after: int = 0):
    items = [i for i in notify.FEED if i["id"] > after]
    return {"items": items, "last": max([i["id"] for i in items], default=after), "error": notify.ERR["msg"]}


class LessonReq(BaseModel):
    topic: str
    level: str = "Beginner"


@app.post("/learn", dependencies=A)
async def learn_make(r: LessonReq):
    try: return await learn.make_lesson(r.topic.strip()[:200], r.level)
    except providers.ProviderError as e: raise HTTPException(400, str(e))


@app.get("/lessons", dependencies=A)
def lessons(): return core.q("select id, topic, created from lessons order by id desc limit 30")


@app.get("/lessons/{i}", dependencies=A)
def lesson_get(i: int):
    row = core.q("select id, data from lessons where id=?", (i,), one=True)
    if not row: raise HTTPException(404, "Not found")
    return {**json.loads(row["data"]), "id": row["id"]}


@app.on_event("startup")
async def _background():
    asyncio.create_task(notify.watcher())
    t = core.get_settings()["telegram"]
    if t.get("autostart") and core.get_key("telegram_token") and telegram.digits(t["owner_phone"]):
        async def go():
            try: await telegram.start()
            except Exception as e: telegram.STATE["error"] = str(e)
        asyncio.create_task(go())


# ---- self-check ----
def _ps(script):
    import subprocess
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True, timeout=25,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return p.stdout.strip()
    except Exception:
        return ""


@app.get("/selfcheck", dependencies=A)
async def selfcheck():
    out = []
    add = lambda name, ok, hint="": out.append({"name": name, "ok": bool(ok), "hint": "" if ok else hint})
    conn = providers.connected()
    add("An AI model is connected", conn, "Open AI Models and add an API key.")
    try:
        tools.workspace().joinpath(".w").write_text("ok"); add("Workspace folder is writable", True)
    except Exception:
        add("Workspace folder is writable", False, "Choose a different workspace folder in Settings.")
    if os.name == "nt":
        rec = await asyncio.to_thread(_ps, "Add-Type -AssemblyName System.Speech; [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers() | ForEach-Object { $_.Culture.Name }")
        add("Windows speech recognizer installed (" + (rec.replace(chr(10), ", ") or "none") + ")", rec, "Windows Settings, Time & Language, Speech: add English (United States) and install its speech pack.")
        vs = await asyncio.to_thread(_ps, "Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name }")
        add("Spoken voice available (" + (vs.replace(chr(10), ", ") or "none") + ")", vs, "Windows Settings, Time & Language, Speech: add a voice.")
    add("Groq key (better voice accuracy)", core.get_key("groq"), "Optional: connect Groq in AI Models for more accurate voice commands.")
    add("Video tools ready (ffmpeg)", tools.ffmpeg_path(download=False), "Optional: it downloads itself the first time you edit a video.")
    em = core.get_settings()["email"]
    add("Email configured", em["user"] and core.get_key("email_pw"), "Optional: add it in Settings.")
    tg = core.get_settings()["telegram"]
    add("Phone chat (Telegram) paired", core.get_key("telegram_token") and tg["chat_id"], "Optional: Settings, Phone: add your number and bot token, then message the bot.")
    if os.name == "nt":
        try:
            await asyncio.to_thread(notify.read_after, 1 << 60); add("Windows notifications readable", True)
        except Exception as e:
            add("Windows notifications readable", False, f"Windows did not allow reading the notification log ({type(e).__name__}). Voice and phone still work.")
    return out


def watch_parent(pid):
    while True:
        time.sleep(3)
        if not psutil.pid_exists(pid): os._exit(0)


if __name__ == "__main__":
    core.init_db()
    if os.getenv("JARVIS_PARENT_PID"):
        threading.Thread(target=watch_parent, args=(int(os.environ["JARVIS_PARENT_PID"]),), daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
