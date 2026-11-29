"""JARVIS backend: local FastAPI server, bound to 127.0.0.1 and protected by a per-launch bearer token."""
import argparse, asyncio, json, os, re, secrets, threading, time
import psutil, uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import brain, core, mailbox, phone, providers, tools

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
    if r.tool not in ("open_app", "open_url", "open_path"): raise HTTPException(400, "Not allowed")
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


# ---- phone & email ----
class PhoneCfg(BaseModel):
    twilio_sid: str = ""; twilio_number: str = ""; owner_number: str = ""; email_user: str = ""; email_host: str = "imap.gmail.com"
    voice: str = "Polly.Brian-Neural"; language: str = "en-IN"; watch_email: bool = False; autostart: bool = False
    twilio_token: str = ""; phone_pin: str = ""; email_pw: str = ""


def _phone_view():
    return {"cfg": core.get_settings()["phone"],
            "has": {k: bool(core.get_key(k)) for k in ("twilio_token", "phone_pin", "email_pw")},
            "status": phone.status()}


@app.get("/phone/config", dependencies=A)
def phone_get(): return _phone_view()


@app.put("/phone/config", dependencies=A)
def phone_put(c: PhoneCfg):
    d = c.model_dump()
    sec = {k: d.pop(k) for k in ("twilio_token", "phone_pin", "email_pw")}
    if sec["phone_pin"] and not re.fullmatch(r"\d{4,8}", sec["phone_pin"].strip()):
        raise HTTPException(400, "The PIN must be 4 to 8 digits.")
    for k, v in sec.items():
        if v.strip(): core.set_key(k, v)
    d["twilio_number"], d["owner_number"] = phone.norm(d["twilio_number"]), phone.norm(d["owner_number"])
    core.save_settings({"phone": d})
    return _phone_view()


@app.post("/phone/start", dependencies=A)
async def phone_start():
    try: await phone.start()
    except Exception as e:
        phone.STATE["error"] = str(e)
        raise HTTPException(400, str(e))
    return phone.status()


@app.post("/phone/stop", dependencies=A)
async def phone_stop():
    await phone.stop(); return phone.status()


@app.post("/phone/callme", dependencies=A)
async def phone_callme(body: dict):
    try: return {"result": await phone.place_call(body.get("message") or "This is a test call from JARVIS. All systems are online.")}
    except Exception as e: raise HTTPException(400, str(e))


@app.post("/email/test", dependencies=A)
async def email_test():
    try: return {"result": await asyncio.to_thread(tools.REGISTRY["check_email"]["fn"], None)}
    except Exception as e: raise HTTPException(400, f"{type(e).__name__}: {e}")


@app.on_event("startup")
async def _autostart():
    if core.get_settings()["phone"].get("autostart"):
        async def go():
            try: await phone.start()
            except Exception as e: phone.STATE["error"] = str(e)
        asyncio.create_task(go())


def watch_parent(pid):
    while True:
        time.sleep(3)
        if not psutil.pid_exists(pid): os._exit(0)


if __name__ == "__main__":
    core.init_db()
    if os.getenv("JARVIS_PARENT_PID"):
        threading.Thread(target=watch_parent, args=(int(os.environ["JARVIS_PARENT_PID"]),), daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
