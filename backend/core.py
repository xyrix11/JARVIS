"""Storage: settings, SQLite (memory/tasks/audit) and API keys in the OS credential vault."""
import json, os, sqlite3, time
from pathlib import Path
import keyring

APP_DIR = Path(os.getenv("APPDATA") or Path.home() / ".config") / "JARVIS"
APP_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = APP_DIR / "jarvis.db"
SERVICE = "JARVIS"
PROVIDERS = {"openai": "ChatGPT", "anthropic": "Claude", "google": "Gemini",
             "groq": "Groq", "openrouter": "OpenRouter", "mistral": "Mistral"}

DEFAULT_SETTINGS = {
    "user_title": "Sir",
    "humour": 2,
    "primary": "groq",
    "models": {"openai": "gpt-4o", "anthropic": "claude-sonnet-5-5", "google": "gemini-2.5-flash",
               "groq": "openai/gpt-oss-120b", "openrouter": "openrouter/free",
               "mistral": "mistral-small-latest"},
    "permissions": {  # allow | ask | deny
        "web": "allow", "open_url": "allow", "open_app": "allow",
        "files_read": "ask", "files_write": "ask", "shell": "ask", "create": "allow", "email": "allow",
        "power": "ask", "input": "ask", "system": "allow",
    },
    "email": {"user": "", "host": "imap.gmail.com"},
    "core_notes": "",
    "full_control_chat": False,
    "vision_models": {},
    "telegram": {"owner_phone": "", "chat_id": 0, "name": "", "autostart": True, "full_control": False},
    "notify": {"enabled": False, "announce": False, "forward": False, "emails": False, "filter": ""},
    "whatsapp": {"twilio_sid": "", "sandbox_number": "+14155238886", "owner_number": "", "autostart": False},
    "wake_word": True,
    "speak": True,
    "workspace": str(Path.home() / "JARVIS"),
}


def q(sql, args=(), one=False):
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        cur = c.execute(sql, args)
        rows = [dict(r) for r in cur.fetchall()]
        c.commit()
        return (rows[0] if rows else None) if one else rows
    finally:
        c.close()


def init_db():
    c = sqlite3.connect(DB_PATH)
    c.executescript("""
    create table if not exists memory(id integer primary key, text text not null, created real);
    create table if not exists tasks(id integer primary key, text text not null, done integer default 0, created real);
    create table if not exists audit(id integer primary key, ts real, tool text, args text, outcome text);
    create table if not exists kv(k text primary key, v text);
    create table if not exists lessons(id integer primary key, topic text, data text, created real);
    """)
    c.commit(); c.close()


# ---- API keys (Windows Credential Manager / macOS Keychain / Secret Service) ----
def set_key(p, k): keyring.set_password(SERVICE, p, k.strip())
def get_key(p):
    try: return keyring.get_password(SERVICE, p)
    except Exception: return None
def del_key(p):
    try: keyring.delete_password(SERVICE, p)
    except Exception: pass
def mask(k): return ("•" * 8 + k[-4:]) if k else ""


# ---- settings ----
def _merge(base, patch):
    out = dict(base)
    for k, v in patch.items():
        out[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


def get_settings():
    row = q("select v from kv where k='settings'", one=True)
    return _merge(DEFAULT_SETTINGS, json.loads(row["v"]) if row else {})


def save_settings(patch):
    s = _merge(get_settings(), patch)
    q("insert into kv(k,v) values('settings',?) on conflict(k) do update set v=excluded.v", (json.dumps(s),))
    return s


def audit(tool, args, outcome):
    q("insert into audit(ts,tool,args,outcome) values(?,?,?,?)", (time.time(), tool, json.dumps(args)[:400], outcome[:200]))
