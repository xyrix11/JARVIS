"""Everything JARVIS can *do*. Each tool belongs to a permission category (allow / ask / deny)."""
import asyncio, base64, difflib, inspect, ipaddress, json, os, platform, re, subprocess, sys, time, uuid
from dataclasses import dataclass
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


REGISTRY: dict = {}


def tool(name, category, doc):
    def deco(fn):
        REGISTRY[name] = {"category": category, "fn": fn, "doc": doc}
        return fn
    return deco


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
    return f"Created {p}."


@tool("generate_image", "create", "generate_image(prompt) - create an image with OpenAI (needs ChatGPT connected); saved to workspace/Images")
def generate_image(ctx, prompt):
    key = core.get_key("openai")
    if not key:
        return "Image generation needs the ChatGPT (OpenAI) key to be connected."
    r = httpx.post("https://api.openai.com/v1/images/generations", headers={"Authorization": f"Bearer {key}"},
                   json={"model": "gpt-image-1", "prompt": prompt, "size": "1024x1024"}, timeout=180)
    if r.status_code >= 400:
        return f"Image API error {r.status_code}: {r.text[:200]}"
    p = _safe("Images", f"image-{int(time.time())}.png")
    p.write_bytes(base64.b64decode(r.json()["data"][0]["b64_json"]))
    return f"Saved {p}."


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
