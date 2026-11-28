# JARVIS — your personal AI operating system

Tauri 2 (Rust shell) · React + TypeScript (UI) · Python/FastAPI (brain & tools).

```
React UI ──HTTP (127.0.0.1 + per-launch token)──▶ Python backend ──▶ ChatGPT / Claude / Gemini
   │                                                  ├─ web search & page reading
Tauri (spawns/kills backend, window chrome)           ├─ PC control (apps, games, files, shell) behind permissions
                                                      ├─ SQLite memory + tasks + audit log
                                                      └─ API keys in Windows Credential Manager
```

## Get the desktop app (installer)

**Easiest, on your Windows PC:** install [Node](https://nodejs.org), [Rust](https://rustup.rs) and [Python](https://python.org) (tick *Add to PATH*), then double-click **`build.bat`**. It builds everything and opens the folder containing `JARVIS_1.0.0_x64-setup.exe`. Run that to install JARVIS like any other app.

**No tools on your PC:** push this folder to a GitHub repo, open *Actions → Build JARVIS for Windows → Run workflow*, and download the installer from the run's artifacts.

## Run it (development)

Double-click `run-dev.bat`, or:

Prerequisites: Windows 10/11 (WebView2 is preinstalled on 11), [Node 18+](https://nodejs.org), [Rust](https://rustup.rs), Python 3.10+.

```powershell
pip install -r backend/requirements.txt
npm install
npx tauri icon icon-source.png      # optional: regenerate icons from any 1024px PNG
npm run tauri dev
```

Then open **AI Models**, paste at least one API key, and say hello. With two or more connected, switch on **Team mode** in Chat or Create.

## Build an installer

```powershell
pip install pyinstaller
pyinstaller --onefile --name jarvis-backend --collect-all ddgs --hidden-import keyring.backends.Windows backend/main.py
copy dist\jarvis-backend.exe src-tauri\bin\
npm run tauri build                 # installer lands in src-tauri/target/release/bundle/nsis
```

## What's where

| Feature | Where |
|---|---|
| Model APIs (key test, per-model name) | `backend/providers.py`, `src/pages/Models.tsx` |
| JARVIS Brain (persona, memory, tool loop) | `backend/brain.py` |
| All abilities + permission gate | `backend/tools.py` |
| Multi-model collaboration | `collaborate` in `tools.py` (draft → parallel peer review → merge) |
| Voice, wake word, spoken replies | `src/voice.ts` |
| Add a new ability | decorate a function with `@tool(name, category, doc)` in `tools.py` |

## Security model

- Keys live in the OS credential vault; the UI only ever sees the last 4 characters.
- The backend binds to 127.0.0.1 and requires a random bearer token generated at each launch.
- Each category (apps, links, file read/write, shell, creation, web) is **Allow / Ask / Deny** in *PC Control*. "Ask" pops an approval dialog (2 min timeout = decline). Defaults: files and shell ask.
- Destructive shell patterns (recursive deletes, formatting, shutdown, registry deletes, encoded commands…) are always blocked. Programs/scripts can't be launched through `open_path`.
- Web pages and command output are treated as untrusted data to blunt prompt injection; risky actions still need your approval.
- Every action is written to the audit log.

## Known limits

- **Voice** uses the WebView's Web Speech API (cloud-based recognition). If your WebView2 build doesn't expose it, JARVIS says so and typing still works; swapping in local Whisper means replacing `Voice` in `src/voice.ts`.
- **Images** use OpenAI's image API (needs the ChatGPT key).
- Model names are editable defaults; update them in *AI Models* as providers release new ones.
- Not yet covered: mouse/keyboard automation and screen reading.
