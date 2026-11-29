"""Phone line. Twilio calls webhooks on a small separate web server (the only thing exposed to the internet,
through a Cloudflare quick tunnel). Every call is checked three ways: Twilio signature, your own phone number, and a keypad PIN."""
import asyncio, base64, hashlib, hmac, json, re, secrets, shutil, socket, subprocess, sys, threading, time
from pathlib import Path
from types import SimpleNamespace
from xml.sax.saxutils import escape
import httpx, uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import Response
import brain, core, mailbox, providers, tools

phone_app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
STATE = {"running": False, "public_url": "", "error": "", "port": 0, "server": None, "tunnel": None}
CALLS: dict = {}
BRIEFINGS: dict = {}


class Call:
    def __init__(self):
        self.authed = False; self.fails = 0; self.idle = 0; self.history = []
        self.task = None; self.reply = None; self.approval = None; self.briefing = None; self.t = time.time()


def cfg(): return core.get_settings()["phone"]
def pub(): return STATE["public_url"]
def norm(n): return re.sub(r"[^\d+]", "", n or "")


def clean(t):
    t = re.sub(r"```.*?```", " ", t, flags=re.S)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"https?://\S+", "link", t)
    return re.sub(r"[*_`#>|]", " ", t).strip()[:900]


def say(t): return f'<Say voice="{cfg()["voice"]}">{escape(clean(t))}</Say>'


def twiml(*parts):
    return Response('<?xml version="1.0" encoding="UTF-8"?><Response>' + "".join(parts) + "</Response>", media_type="text/xml")


def redirect(path): return f'<Redirect method="POST">{pub()}{path}</Redirect>'


def pin_prompt():
    return (f'<Gather input="dtmf" finishOnKey="#" timeout="10" action="{pub()}/phone/pin" method="POST">'
            f'{say("JARVIS here. Please enter your PIN on the keypad, then press hash.")}</Gather>'
            f'{say("I did not receive a PIN. Goodbye.")}<Hangup/>')


def listen(prompt):
    return (f'<Gather input="speech" language="{cfg()["language"]}" speechTimeout="auto" timeout="7" '
            f'action="{pub()}/phone/listen" method="POST">{say(prompt)}</Gather>{redirect("/phone/idle")}')


def _valid(request: Request, form: dict) -> bool:
    token = core.get_key("twilio_token") or ""
    url = pub() + request.url.path + (("?" + request.url.query) if request.url.query else "")
    data = url + "".join(k + str(v) for k, v in sorted(form.items()))
    mac = base64.b64encode(hmac.new(token.encode(), data.encode(), hashlib.sha1).digest()).decode()
    return bool(token) and hmac.compare_digest(mac, request.headers.get("X-Twilio-Signature", ""))


async def _guard(request: Request, need_auth=True):
    form = dict(await request.form())
    if not _valid(request, form):
        return None, None, Response("Forbidden", status_code=403)
    c = CALLS.get(form.get("CallSid", ""))
    if need_auth and not (c and c.authed):
        return form, c, twiml(say("Authentication required. Goodbye."), "<Hangup/>")
    return form, c, None


# ───────────── inbound & outbound entry points ─────────────
@phone_app.post("/phone/voice")
async def voice(request: Request):
    form, _, bad = await _guard(request, need_auth=False)
    if bad: return bad
    for k in [k for k, v in CALLS.items() if time.time() - v.t > 3600]: CALLS.pop(k, None)
    if norm(form.get("From")) != norm(cfg()["owner_number"]):
        return twiml("<Reject/>")
    CALLS[form["CallSid"]] = Call()
    return twiml(pin_prompt())


@phone_app.post("/phone/outbound")
async def outbound(request: Request):
    form, _, bad = await _guard(request, need_auth=False)
    if bad: return bad
    c = Call()
    c.briefing = BRIEFINGS.pop(request.query_params.get("t", ""), None)
    CALLS[form["CallSid"]] = c
    return twiml(pin_prompt())


@phone_app.post("/phone/pin")
async def pin(request: Request):
    form, c, bad = await _guard(request, need_auth=False)
    if bad: return bad
    if not c: return twiml("<Hangup/>")
    if secrets.compare_digest(form.get("Digits", "").rstrip("#"), core.get_key("phone_pin") or "no-pin-set"):
        c.authed = True
        intro = "Good to hear from you. " + (f"I have an update. {c.briefing} Anything else?" if c.briefing else "How can I help?")
        return twiml(listen(intro))
    c.fails += 1
    if c.fails >= 3:
        return twiml(say("Too many wrong attempts. Goodbye."), "<Hangup/>")
    return twiml(say("That PIN was incorrect."), pin_prompt())


# ───────────── conversation ─────────────
async def _run(c: Call, text: str):
    async def emit(e):
        if e["type"] == "approval": c.approval = e
        elif e["type"] == "final": c.reply = e["text"]
        elif e["type"] == "error": c.reply = "Sorry, something went wrong. " + e["text"][:150]
    req = SimpleNamespace(message=text, history=c.history[-10:], mode="phone", team=False)
    try:
        await brain.run(req, emit)
    except Exception as e:  # noqa
        c.reply = f"Sorry, I hit an error. {e}"[:200]
    if c.reply is None: c.reply = "Done."
    c.history += [{"role": "user", "content": text}, {"role": "assistant", "content": c.reply}]


@phone_app.post("/phone/listen")
async def listen_ep(request: Request):
    form, c, bad = await _guard(request)
    if bad: return bad
    text = (form.get("SpeechResult") or "").strip()
    if not text:
        return twiml(redirect("/phone/idle"))
    c.idle = 0
    if re.search(r"\b(goodbye|bye|hang up|that'?s all|disconnect)\b", text, re.I):
        return twiml(say("Goodbye. Call any time."), "<Hangup/>")
    c.reply = None
    c.task = asyncio.create_task(_run(c, text))
    return twiml(redirect("/phone/wait"))


@phone_app.post("/phone/wait")
async def wait(request: Request):
    form, c, bad = await _guard(request)
    if bad: return bad
    if c.approval and c.approval["id"] not in tools.PENDING:
        c.approval = None
    if c.approval:
        a = c.approval
        what = ", ".join(str(v)[:60] for v in a["args"].values())
        ask = "I would like to use " + a["tool"] + " with " + what + ". Say yes or press 1 to allow. Say no or press 2 to decline."
        return twiml('<Gather input="speech dtmf" numDigits="1" language="' + cfg()["language"] + '" speechTimeout="auto" timeout="8" '
                     'action="' + pub() + '/phone/approve" method="POST">' + say(ask) + '</Gather>' + redirect("/phone/approve"))
    if c.reply is not None:
        r, c.reply, c.task = c.reply, None, None
        return twiml(listen(r))
    return twiml('<Pause length="2"/>', redirect("/phone/wait"))


@phone_app.post("/phone/approve")
async def approve(request: Request):
    form, c, bad = await _guard(request)
    if bad: return bad
    a, c.approval = c.approval, None
    said = form.get("SpeechResult", "") or ""
    yes = form.get("Digits") == "1" or re.search(r"\b(yes|yeah|yep|allow|go ahead|do it|sure|okay)\b", said, re.I)
    if a: tools.resolve_approval(a["id"], bool(yes))
    return twiml(redirect("/phone/wait"))


@phone_app.post("/phone/idle")
async def idle(request: Request):
    form, c, bad = await _guard(request)
    if bad: return bad
    c.idle += 1
    if c.idle >= 2:
        return twiml(say("I will let you go. Goodbye."), "<Hangup/>")
    return twiml(listen("Are you still there?"))


# ───────────── calling you ─────────────
async def place_call(briefing: str):
    c = cfg(); sid = c["twilio_sid"]; tok = core.get_key("twilio_token")
    if not STATE["running"]:
        raise RuntimeError("The phone line isn't started. Open the Phone page and press Start.")
    t = secrets.token_urlsafe(8)
    BRIEFINGS[t] = briefing
    async with httpx.AsyncClient(timeout=30) as h:
        r = await h.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls.json", auth=(sid, tok),
                         data={"To": c["owner_number"], "From": c["twilio_number"], "Url": f"{pub()}/phone/outbound?t={t}", "Method": "POST"})
    if r.status_code >= 400:
        raise RuntimeError(f"Twilio refused the call ({r.status_code}): {r.text[:250]}")
    return "Calling you now."


@tools.tool("call_me", "phone", "call_me(message) - phone the user and read them a short message (they must enter their PIN first)")
async def call_me(ctx, message):
    return await place_call(str(message))


async def _watch():
    last, last_call = None, 0.0
    while True:
        try:
            if cfg()["watch_email"] and STATE["running"]:
                if last is None:
                    last = await asyncio.to_thread(mailbox.latest_uid)
                else:
                    rows = await asyncio.to_thread(mailbox.fetch_headers, False, 10, last)
                    if rows:
                        last = max(r["uid"] for r in rows)
                        conn = providers.connected()
                        if conn and time.time() - last_call > 900:
                            s = core.get_settings()
                            primary = s["primary"] if s["primary"] in conn else conn[0]
                            listing = "\n".join(f"- {r['from']}: {r['subject']}" for r in rows)
                            raw = await providers.chat(primary, [{"role": "user", "content":
                                f"New emails:\n{listing}\n\nIs any urgent or personally important (not newsletters, promotions or automated notices)? "
                                'Reply ONLY with JSON: {"urgent": true or false, "summary": "one or two spoken sentences"}'}], "You triage email for a busy person.")
                            m = re.search(r"\{.*\}", raw, re.S)
                            data = json.loads(m.group(0)) if m else {}
                            if data.get("urgent"):
                                last_call = time.time()
                                await place_call("New important email. " + str(data.get("summary", "")))
        except Exception as e:  # noqa
            STATE["error"] = f"Email watcher: {e}"[:200]
        await asyncio.sleep(300)


@phone_app.on_event("startup")
async def _startup():
    asyncio.create_task(_watch())


# ───────────── start / stop ─────────────
def _cloudflared():
    c = []
    if getattr(sys, "frozen", False): c.append(Path(sys.executable).parent / "cloudflared.exe")
    c += [Path(__file__).parent / "cloudflared.exe", core.APP_DIR / "cloudflared.exe"]
    for p in c:
        if p.exists(): return str(p)
    found = shutil.which("cloudflared")
    if found: return found
    # first run: download the small tunnel helper once
    dest = core.APP_DIR / "cloudflared.exe"
    url = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
    try:
        with httpx.stream("GET", url, follow_redirects=True, timeout=120) as r:
            r.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in r.iter_bytes():
                    f.write(chunk)
        return str(dest)
    except Exception as e:  # noqa
        dest.unlink(missing_ok=True)
        raise RuntimeError(f"Could not download the tunnel helper ({e}). Check your internet connection.")


def _open_tunnel(port):
    exe = _cloudflared()
    if not exe:
        raise RuntimeError("The tunnel helper is missing.")
    p = subprocess.Popen([exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"], stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    deadline = time.time() + 45
    while time.time() < deadline:
        line = p.stdout.readline()
        m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line or "")
        if m:
            STATE["tunnel"] = p
            threading.Thread(target=lambda: [None for _ in p.stdout], daemon=True).start()  # keep the pipe drained
            return m.group(0)
        if p.poll() is not None: break
    p.kill()
    raise RuntimeError("Could not open the secure tunnel. Check your internet connection and try again.")


async def _point_twilio(url):
    c = cfg(); sid = c["twilio_sid"]; tok = core.get_key("twilio_token")
    base = f"https://api.twilio.com/2010-04-01/Accounts/{sid}"
    async with httpx.AsyncClient(timeout=30, auth=(sid, tok)) as h:
        r = await h.get(f"{base}/IncomingPhoneNumbers.json", params={"PhoneNumber": c["twilio_number"]})
        if r.status_code >= 400:
            raise RuntimeError(f"Twilio rejected the login ({r.status_code}). Check the Account SID and Auth Token.")
        items = r.json().get("incoming_phone_numbers", [])
        if not items:
            raise RuntimeError("That Twilio phone number isn't in your Twilio account. Check the number, including the + and country code.")
        r = await h.post(f"{base}/IncomingPhoneNumbers/{items[0]['sid']}.json", data={"VoiceUrl": f"{url}/phone/voice", "VoiceMethod": "POST"})
        if r.status_code >= 400:
            raise RuntimeError(f"Could not update the phone number's settings ({r.status_code}).")


async def start():
    if STATE["running"]: return
    c = cfg()
    missing = [n for n, v in [("Twilio Account SID", c["twilio_sid"]), ("Twilio Auth Token", core.get_key("twilio_token")),
                              ("Twilio phone number", c["twilio_number"]), ("your mobile number", c["owner_number"]),
                              ("PIN", core.get_key("phone_pin"))] if not v]
    if missing:
        raise RuntimeError("Still needed: " + ", ".join(missing) + ".")
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    server = uvicorn.Server(uvicorn.Config(phone_app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(50):
        if server.started: break
        await asyncio.sleep(0.1)
    STATE.update(server=server, port=port)
    try:
        url = await asyncio.to_thread(_open_tunnel, port)
        STATE["public_url"] = url
        await _point_twilio(url)
    except Exception:
        await stop()
        raise
    STATE.update(running=True, error="")


async def stop():
    if STATE["tunnel"]:
        try: STATE["tunnel"].kill()
        except Exception: pass
    if STATE["server"]: STATE["server"].should_exit = True
    STATE.update(running=False, public_url="", tunnel=None, server=None)


def status():
    return {"running": STATE["running"], "public_url": STATE["public_url"], "error": STATE["error"]}
