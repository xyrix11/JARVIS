#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::{net::TcpListener, path::PathBuf, process::{Child, Command}, sync::Mutex};
use tauri::{Manager, RunEvent, State};

struct Backend {
    port: u16,
    token: String,
    child: Mutex<Option<Child>>,
}

#[tauri::command]
fn backend_info(state: State<Backend>) -> serde_json::Value {
    serde_json::json!({ "port": state.port, "token": state.token })
}

fn free_port() -> u16 {
    TcpListener::bind("127.0.0.1:0")
        .map(|l| l.local_addr().unwrap().port())
        .unwrap_or(8765)
}

/// Release builds ship `bin/jarvis-backend.exe` (PyInstaller). Dev builds run backend/main.py with system Python.
fn spawn_backend(resource_dir: Option<PathBuf>, port: u16, token: &str) -> std::io::Result<Child> {
    let exe_dir = std::env::current_exe().ok().and_then(|p| p.parent().map(|d| d.to_path_buf()));
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Some(d) = resource_dir {
        candidates.push(d.join("bin").join("jarvis-backend.exe"));
        candidates.push(d.join("jarvis-backend.exe"));
    }
    if let Some(d) = exe_dir {
        candidates.push(d.join("bin").join("jarvis-backend.exe"));
        candidates.push(d.join("jarvis-backend.exe"));
    }
    let sidecar = candidates.into_iter().find(|p| p.exists());
    let mut cmd = match sidecar {
        Some(exe) => Command::new(exe),
        None => {
            let script = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..").join("backend").join("main.py");
            let mut c = Command::new(if cfg!(windows) { "python" } else { "python3" });
            c.arg(script);
            c
        }
    };
    cmd.env("JARVIS_PORT", port.to_string())
        .env("JARVIS_TOKEN", token)
        .env("JARVIS_PARENT_PID", std::process::id().to_string());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x08000000); // CREATE_NO_WINDOW
    }
    cmd.spawn()
}

fn main() {
    let port = free_port();
    let token = uuid::Uuid::new_v4().to_string();
    let t = token.clone();

    tauri::Builder::default()
        .setup(move |app| {
            let child = spawn_backend(app.path().resource_dir().ok(), port, &t)
                .map_err(|e| eprintln!("failed to start JARVIS backend: {e}"))
                .ok();
            app.manage(Backend { port, token: t.clone(), child: Mutex::new(child) });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![backend_info])
        .build(tauri::generate_context!())
        .expect("error while building JARVIS")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                if let Some(b) = app.try_state::<Backend>() {
                    if let Some(mut c) = b.child.lock().unwrap().take() {
                        let _ = c.kill();
                    }
                }
            }
        });
}
