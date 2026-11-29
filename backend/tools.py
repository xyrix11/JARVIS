"""Everything JARVIS can *do*. Each tool belongs to a permission category (allow / ask / deny)."""
import asyncio, base64, difflib, inspect, ipaddress, json, os, platform, re, subprocess, sys, time, uuid
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse
import httpx
import core, providers


@dataclass
class Ctx:
    emit: object
    settings: dict
    primary: str
    user_initiated: bool = False
    files: list = field(default_factory=list)


REGISTRY: dict = {}


def tool(name, category, doc):
    def deco(fn):
        REGISTRY[name] = {"category": category, "fn": fn, "doc": doc}
        return fn
    return deco


IMG_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
CODE_EXT = {".py", ".js", ".css", ".ts", ".tsx", ".json", ".md", ".txt", ".csv", ".java", ".c", ".cpp", ".rs", ".go", ".sh", ".bat", ".ps1", ".xml", ".yml", ".yaml"}


def _fileinfo(p):
    pp = Path(p)
    ext = pp.suffix.lower()
    kind = ("image" if ext in IMG_EXT else "html" if ext in (".html", ".htm") else
            "doc" if ext in (".docx", ".pdf", ".xlsx", ".pptx") else "code" if ext in CODE_EXT else "other")
    return {"name": pp.name, "path": str(pp), "kind": kind, "size": pp.stat().st_size if pp.exists() else 0}


def _note(ctx, p):
    """Register a created file so it appears as a card in the chat."""
    if ctx is not None:
        ctx.files.append(str(p))


def workspace() -> Path:
    p = Path(core.get_settings()["workspace"]).expanduser()
    p.mkdir(parents=True, exist_ok=True)
    return p


def _safe(project, rel):
    proj = re.sub(r"[^\w\- ]", "_", project).strip() or "untitled"
    base = (workspace() / proj).resolve()
    p = (base / rel).resolve()
    if p != base and base not in p.parents:
        raise ValueError("Path escapes the project folder")
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _launch(target):
    if sys.platform.startswith("win"):
        os.startfile(target)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", target])
    else:
        subprocess.Popen(["xdg-open", target])


# ───────────── permission gate ─────────────
PENDING: dict = {}
DANGEROUS = re.compile(
    r"(rm\s+-rf|del\s+/[sfq]|rmdir\s+/s|format\s+[a-z]:|diskpart|shutdown|restart-computer|stop-computer|"
    r"reg\s+delete|bcdedit|cipher\s+/w|remove-item.*-recurse|vssadmin|net\s+user|schtasks\s+/create|"
    r"invoke-expression|\biex\b|downloadstring|-enc\b|-encodedcommand|invoke-webrequest.*\|)", re.I)


def resolve_approval(aid, allow):
    fut = PENDING.get(aid)
    if fut and not fut.done():
        fut.set_result(bool(allow))


async def _ask(ctx, name, args, cat):
    aid = uuid.uuid4().hex[:8]
    fut = asyncio.get_running_loop().create_future()
    PENDING[aid] = fut
    await ctx.emit({"type": "approval", "id": aid, "tool": name, "args": args, "category": cat})
    try:
        return await asyncio.wait_for(fut, 120)
    except asyncio.TimeoutError:
        return False
    finally:
        PENDING.pop(aid, None)


async def execute(name, args, ctx):
    t = REGISTRY[name]
    cat = t["category"]
    mode = ctx.settings["permissions"].get(cat, "ask")
    if mode == "deny":
        core.audit(name, args, "denied (policy)")
        return f"DENIED: the user's policy forbids '{cat}' actions."
    if name == "run_command" and DANGEROUS.search(str(args.get("command", ""))):
        core.audit(name, args, "blocked (destructive pattern)")
        return "BLOCKED: that command matches a destructive pattern and will not be run."
    if mode == "ask" and not ctx.user_initiated:
        if not await _ask(ctx, name, args, cat):
            core.audit(name, args, "declined by user")
            return "DENIED: the user declined this action."
    await ctx.emit({"type": "tool", "name": name, "args": args})
    try:
        fn = t["fn"]
        res = await fn(ctx, **args) if inspect.iscoroutinefunction(fn) else await asyncio.to_thread(fn, ctx, **args)
        res = str(res)
        ok = True
    except TypeError as e:
        res, ok = f"Bad arguments for {name}: {e}", False
    except Exception as e:  # noqa
        res, ok = f"{type(e).__name__}: {e}", False
    core.audit(name, args, ("ok: " if ok else "failed: ") + res)
    await ctx.emit({"type": "tool_result", "name": name, "ok": ok})
    for p in list(ctx.files):
        await ctx.emit({"type": "file", **_fileinfo(p)})
    ctx.files.clear()
    return res[:8000]


# ───────────── research ─────────────
@tool("web_search", "web", "web_search(query) - search the internet; returns titles, URLs, snippets")
def web_search(ctx, query):
    try:
        from ddgs import DDGS
    except ImportError:
        from duckduckgo_search import DDGS
    rs = DDGS().text(query, max_results=7)
    if not rs:
        return "No results."
    return "\n".join(f"- {r.get('title')} | {r.get('href')}\n  {(r.get('body') or '')[:300]}" for r in rs)


@tool("fetch_url", "web", "fetch_url(url) - download a public web page and return its readable text")
def fetch_url(ctx, url):
    from bs4 import BeautifulSoup
    u = urlparse(url)
    host = u.hostname or ""
    try:
        if ipaddress.ip_address(host).is_private:
            return "Refused: private address."
    except ValueError:
        pass
    if u.scheme not in ("http", "https") or host in ("localhost", "0.0.0.0"):
        return "Refused: only public http(s) URLs."
    r = httpx.get(url, follow_redirects=True, timeout=20, headers={"User-Agent": "Mozilla/5.0 JARVIS"})
    soup = BeautifulSoup(r.text, "html.parser")
    for t in soup(["script", "style", "nav", "footer", "header", "noscript"]):
        t.decompose()
    return re.sub(r"\n{3,}", "\n\n", soup.get_text("\n", strip=True))[:7000]


# ───────────── PC control ─────────────
SCHEMES = {"http", "https", "steam", "ms-settings", "mailto", "spotify"}
ALIASES = {"settings": "ms-settings:", "calculator": "calc", "paint": "mspaint", "task manager": "taskmgr",
           "terminal": "wt", "edge": "msedge", "vscode": "code", "file explorer": "explorer", "explorer": "explorer"}
BAD_EXT = {".exe", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".msi", ".scr", ".com", ".lnk", ".reg"}
_index: dict = {}


def _build_index():
    _index.clear()
    roots = [Path(os.environ.get("ProgramData", "")) / "Microsoft/Windows/Start Menu/Programs",
             Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
             Path.home() / "Desktop", Path(os.environ.get("PUBLIC", "C:/Users/Public")) / "Desktop"]
    for r in roots:
        if r.exists():
            for pat in ("*.lnk", "*.url"):
                for p in r.rglob(pat):
                    _index.setdefault(p.stem.lower(), p)


@tool("open_app", "open_app", "open_app(name) - launch an installed app or game by name (searches Start Menu/Desktop shortcuts)")
def open_app(ctx, name):
    key = name.lower().strip()
    if not _index:
        _build_index()
    hits = [k for k in _index if key in k]
    match = _index.get(key) or (_index[min(hits, key=len)] if hits else None)
    if not match:
        close = difflib.get_close_matches(key, list(_index), n=1, cutoff=0.6)
        match = _index[close[0]] if close else None
    if match:
        _launch(str(match))
        return f"Launched {match.stem}."
    try:
        _launch(ALIASES.get(key, key))
        return f"Launched {name}."
    except Exception as e:
        return f"No app or game called '{name}' was found. ({e})"


@tool("open_url", "open_url", "open_url(url) - open a website or URI (http, https, steam://, ms-settings:, mailto:, spotify:)")
def open_url(ctx, url):
    scheme = url.split(":", 1)[0].lower()
    if scheme not in SCHEMES:
        return f"Refused: '{scheme}' links are not allowed."
    if scheme in ("http", "https"):
        import webbrowser
        webbrowser.open(url)
    else:
        _launch(url)
    return f"Opened {url}."


@tool("open_path", "files_read", "open_path(path) - open a document, folder or media file with its default app (not programs/scripts)")
def open_path(ctx, path):
    p = Path(path).expanduser()
    if not p.exists():
        return "Path does not exist."
    if p.suffix.lower() in BAD_EXT:
        return "Refused: use open_app for programs; scripts are not opened this way."
    _launch(str(p))
    return f"Opened {p}."


@tool("list_dir", "files_read", "list_dir(path) - list a folder")
def list_dir(ctx, path):
    p = Path(path).expanduser()
    return "\n".join(f"{'[dir] ' if c.is_dir() else ''}{c.name}" for c in sorted(p.iterdir())[:200]) or "(empty)"


@tool("read_file", "files_read", "read_file(path) - read a text file (first 20k chars)")
def read_file(ctx, path):
    return Path(path).expanduser().read_text(encoding="utf-8", errors="replace")[:20000]


@tool("write_file", "files_write", "write_file(path, content) - write a file anywhere on disk (prefer create_files for projects)")
def write_file(ctx, path, content):
    p = Path(path).expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    _note(ctx, p)
    return f"Wrote {p}."


@tool("run_command", "shell", "run_command(command) - run a PowerShell command (45s timeout, working dir = workspace)")
def run_command(ctx, command):
    cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command", command] if os.name == "nt" else ["bash", "-lc", command]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=45, cwd=str(workspace()),
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return f"exit {p.returncode}\n{(p.stdout + p.stderr).strip()[:5000]}"


@tool("system_info", "web", "system_info() - CPU, memory, disk, battery, OS")
def system_info(ctx):
    import psutil
    m, d, b = psutil.virtual_memory(), psutil.disk_usage(os.path.abspath(os.sep)), psutil.sensors_battery()
    return (f"{platform.platform()} | CPU {psutil.cpu_percent(interval=0.3)}% | RAM {m.used/2**30:.1f}/{m.total/2**30:.1f} GB | "
            f"Disk free {d.free/2**30:.0f} GB | Battery {b.percent if b else 'n/a'}%")


# ───────────── memory & tasks ─────────────
@tool("remember", "web", "remember(text) - store a durable fact about the user: preferences, projects, people")
def remember(ctx, text):
    if not core.q("select 1 from memory where text=?", (text,)):
        core.q("insert into memory(text,created) values(?,?)", (text, time.time()))
    return "Remembered."


@tool("recall", "web", "recall(query) - search long-term memory")
def recall(ctx, query):
    rows = core.q("select id,text from memory where text like ? order by id desc limit 10", (f"%{query}%",))
    return "\n".join(f"[{r['id']}] {r['text']}" for r in rows) or "Nothing found."


@tool("forget", "web", "forget(id) - delete a memory by id")
def forget(ctx, id):
    core.q("delete from memory where id=?", (int(id),))
    return "Forgotten."


@tool("add_task", "web", "add_task(text) - add an item to the user's task list")
def add_task(ctx, text):
    core.q("insert into tasks(text,created) values(?,?)", (text, time.time()))
    return "Task added."


# ───────────── creation ─────────────
@tool("create_files", "create", 'create_files(project, files=[{"path","content"}]) - write source files (websites, apps, scripts) into workspace/<project>')
def create_files(ctx, project, files):
    out = []
    for f in files:
        p = _safe(project, f["path"])
        p.write_text(f["content"], encoding="utf-8")
        _note(ctx, p)
        out.append(str(p))
    return "Created:\n" + "\n".join(out)


@tool("create_document", "create", "create_document(project, filename, markdown) - make a Word .docx from simple markdown")
def create_document(ctx, project, filename, markdown):
    from docx import Document
    d = Document()
    for line in markdown.splitlines():
        s = line.rstrip()
        m = re.match(r"(#{1,3}) (.*)", s)
        if m:
            d.add_heading(m.group(2), len(m.group(1)))
        elif s.startswith(("- ", "* ")):
            d.add_paragraph(s[2:], style="List Bullet")
        elif re.match(r"\d+\. ", s):
            d.add_paragraph(re.sub(r"^\d+\. ", "", s), style="List Number")
        elif s:
            d.add_paragraph(s)
    p = _safe(project, filename if filename.endswith(".docx") else filename + ".docx")
    d.save(p)
    _note(ctx, p)
    return f"Created {p}."


@tool("generate_image", "create", "generate_image(prompt) - create an image and show it in the chat (OpenAI if connected, otherwise a free service that is slow and rate-limited)")
def generate_image(ctx, prompt):
    from urllib.parse import quote
    data, note = None, ""
    key = core.get_key("openai")
    if key:
        try:
            r = httpx.post("https://api.openai.com/v1/images/generations", headers={"Authorization": f"Bearer {key}"},
                           json={"model": "gpt-image-1", "prompt": prompt, "size": "1024x1024"}, timeout=180)
            if r.status_code < 400:
                data = base64.b64decode(r.json()["data"][0]["b64_json"])
            else:
                note = f"(OpenAI image API said {r.status_code}, so I used the free service.) "
        except Exception as e:  # noqa
            note = f"(OpenAI image call failed: {e}. Used the free service.) "
    if data is None:
        url = f"https://image.pollinations.ai/prompt/{quote(prompt)}?width=1024&height=1024&nologo=true"
        for _ in range(3):  # the free tier allows roughly one image per 15 seconds
            r = httpx.get(url, timeout=180, follow_redirects=True)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
                data = r.content
                break
            if r.status_code == 429:
                time.sleep(16)
                continue
            break
    if data is None:
        return "Image generation failed. The free service may be busy, so try again in a minute, or connect an OpenAI key."
    ext = ".jpg" if data[:3] == b"\xff\xd8\xff" else ".png"
    p = _safe("Images", f"image-{int(time.time())}{ext}")
    p.write_bytes(data)
    _note(ctx, p)
    return f"{note}Image created and shown in the chat: {p}"


# ───────────── multi-model collaboration ─────────────
@tool("collaborate", "web", "collaborate(task) - have ChatGPT, Claude and Gemini work on it together (draft → peer review → merge); returns the final deliverable")
async def collaborate(ctx, task):
    conn, lead = providers.connected(), ctx.primary
    nm = core.PROVIDERS
    say = lambda t: ctx.emit({"type": "status", "text": t})
    await say(f"{nm[lead]} is drafting…")
    draft = await providers.chat(lead, [{"role": "user", "content": task}],
                                 "You are the lead author of a collaborative project. Produce a complete, high-quality draft.")
    others = [p for p in conn if p != lead]
    if not others:
        return draft
    await say(" and ".join(nm[p] for p in others) + " reviewing…")
    rev_prompt = f"TASK:\n{task}\n\nDRAFT:\n{draft}\n\nCritique rigorously: errors, gaps, risks, better approaches. Be specific and concise."
    reviews = await asyncio.gather(*[providers.chat(p, [{"role": "user", "content": rev_prompt}], "You are a senior reviewer.") for p in others],
                                   return_exceptions=True)
    notes = "\n\n".join(f"## {nm[p]}\n{r}" for p, r in zip(others, reviews) if isinstance(r, str))
    await say(f"{nm[lead]} is merging the feedback…")
    return await providers.chat(lead, [{"role": "user", "content":
        f"TASK:\n{task}\n\nYOUR DRAFT:\n{draft}\n\nPEER REVIEWS:\n{notes}\n\nProduce the final improved deliverable, keeping valid feedback only. Output just the deliverable."}],
        "You are the lead author finalising a collaborative project.")


# ───────────── ChatGPT in the browser ─────────────
@tool("ask_chatgpt", "open_url", "ask_chatgpt(prompt) - open chatgpt.com in the browser with the prompt typed in, using the user's own ChatGPT account (use when they say to do it in ChatGPT, e.g. create an image there)")
def ask_chatgpt(ctx, prompt):
    import webbrowser
    from urllib.parse import quote
    webbrowser.open("https://chatgpt.com/?q=" + quote(str(prompt)))
    return "Opened ChatGPT with the request filled in. If it does not send by itself, the user can press Enter."


# ───────────── power, volume, apps, keyboard & mouse (Windows) ─────────────
def _win_only():
    return None if os.name == "nt" else "This only works on Windows."


@tool("power", "power", "power(action) - one of: shutdown, restart, sleep, lock, signout, cancel. shutdown and restart wait 20 seconds so they can be cancelled with action=cancel")
def power(ctx, action):
    if _win_only(): return _win_only()
    a = str(action).lower().strip()
    cmds = {"shutdown": ["shutdown", "/s", "/t", "20"], "restart": ["shutdown", "/r", "/t", "20"], "cancel": ["shutdown", "/a"],
            "signout": ["shutdown", "/l"], "lock": ["rundll32.exe", "user32.dll,LockWorkStation"],
            "sleep": ["rundll32.exe", "powrprof.dll,SetSuspendState", "0", "1", "0"]}
    if a not in cmds:
        return "Unknown action. Use shutdown, restart, sleep, lock, signout or cancel."
    subprocess.Popen(cmds[a], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return {"shutdown": "Shutting down in 20 seconds (can be cancelled).", "restart": "Restarting in 20 seconds (can be cancelled).",
            "cancel": "Pending shutdown or restart cancelled."}.get(a, f"Done: {a}.")


def _tap(vk):
    import ctypes
    u = ctypes.windll.user32  # type: ignore[attr-defined]
    u.keybd_event(vk, 0, 0, 0)
    u.keybd_event(vk, 0, 2, 0)


@tool("volume", "system", "volume(action, steps=5) - action is up, down or mute; each step is about 2 percent")
def volume(ctx, action, steps=5):
    if _win_only(): return _win_only()
    a = str(action).lower()
    if a == "mute":
        _tap(0xAD)
    elif a in ("up", "down"):
        for _ in range(max(1, min(int(steps), 50))):
            _tap(0xAF if a == "up" else 0xAE)
    else:
        return "Use up, down or mute."
    return f"Volume {a}."


@tool("media", "system", "media(action) - play_pause, next, previous or stop for whatever is playing")
def media(ctx, action):
    if _win_only(): return _win_only()
    vk = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1, "stop": 0xB2}.get(str(action).lower())
    if not vk: return "Use play_pause, next, previous or stop."
    _tap(vk)
    return f"Media: {action}."


@tool("screenshot", "system", "screenshot() - capture the screen and show it in the chat")
def screenshot(ctx):
    from PIL import ImageGrab
    p = _safe("Screenshots", f"screen-{int(time.time())}.png")
    ImageGrab.grab().save(p)
    _note(ctx, p)
    return f"Screenshot saved: {p}"


@tool("close_app", "system", "close_app(name, force=false) - close a running program by name, e.g. chrome or notepad; force=true kills it without saving")
def close_app(ctx, name, force=False):
    if _win_only(): return _win_only()
    n = str(name).strip().lower()
    n = {"edge": "msedge", "chatgpt": "chatgpt"}.get(n, n)
    exe = n if n.endswith(".exe") else n + ".exe"
    cmd = ["taskkill", "/IM", exe, "/T"] + (["/F"] if str(force).lower() in ("true", "1", "yes") else [])
    p = subprocess.run(cmd, capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return (p.stdout + p.stderr).strip()[:300] or "Done."


@tool("list_processes", "system", "list_processes() - the programs using the most memory right now")
def list_processes(ctx):
    import psutil
    agg = {}
    for pr in psutil.process_iter(["name", "memory_info"]):
        try:
            agg[pr.info["name"]] = agg.get(pr.info["name"], 0) + pr.info["memory_info"].rss
        except Exception:
            pass
    top = sorted(agg.items(), key=lambda kv: -kv[1])[:15]
    return "\n".join(f"{n}: {b / 2**20:.0f} MB" for n, b in top)


NAMED_KEYS = {"enter": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "space": 0x20, "backspace": 0x08, "delete": 0x2E,
              "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
              "ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B, "windows": 0x5B}


def _parse_keys(spec):
    out = []
    for tok in str(spec).lower().replace(" ", "").split("+"):
        if tok in NAMED_KEYS: out.append(NAMED_KEYS[tok])
        elif re.fullmatch(r"f([1-9]|1[0-2])", tok): out.append(0x70 + int(tok[1:]) - 1)
        elif len(tok) == 1 and tok.isalnum(): out.append(ord(tok.upper()))
        else: raise ValueError(f"Unknown key '{tok}'")
    if not out: raise ValueError("No keys given")
    return out


@tool("press_keys", "input", "press_keys(keys) - press a shortcut like ctrl+c, alt+tab, win+d, enter or f5")
def press_keys(ctx, keys):
    if _win_only(): return _win_only()
    import ctypes
    u = ctypes.windll.user32  # type: ignore[attr-defined]
    vks = _parse_keys(keys)
    for v in vks: u.keybd_event(v, 0, 0, 0)
    for v in reversed(vks): u.keybd_event(v, 0, 2, 0)
    return f"Pressed {keys}."


@tool("type_text", "input", "type_text(text) - type text into whatever window is focused (letters, digits and common symbols)")
def type_text(ctx, text):
    if _win_only(): return _win_only()
    import ctypes
    u = ctypes.windll.user32  # type: ignore[attr-defined]
    for ch in str(text)[:500]:
        vk = u.VkKeyScanW(ord(ch))
        if vk == -1: continue
        shift, code = (vk >> 8) & 1, vk & 0xFF
        if shift: u.keybd_event(0x10, 0, 0, 0)
        u.keybd_event(code, 0, 0, 0)
        u.keybd_event(code, 0, 2, 0)
        if shift: u.keybd_event(0x10, 0, 2, 0)
        time.sleep(0.01)
    return "Typed."


@tool("click", "input", "click(x, y, button=left, double=false) - click at screen coordinates (only useful when the user gives coordinates)")
def click(ctx, x, y, button="left", double=False):
    if _win_only(): return _win_only()
    import ctypes
    u = ctypes.windll.user32  # type: ignore[attr-defined]
    u.SetCursorPos(int(x), int(y))
    down, up = (0x0008, 0x0010) if str(button).lower() == "right" else (0x0002, 0x0004)
    for _ in range(2 if str(double).lower() in ("true", "1", "yes") else 1):
        u.mouse_event(down, 0, 0, 0, 0)
        u.mouse_event(up, 0, 0, 0, 0)
    return f"Clicked at {x},{y}."
