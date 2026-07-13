//! Tauri shell for Voicely.
//!
//! Spawns the Python backend (`python -m app --sidecar`) and speaks its
//! newline-delimited JSON protocol over stdin/stdout. Global hotkeys are
//! registered here (Tauri global-shortcut plugin) and forwarded to the
//! sidecar; unsolicited sidecar events (status changes) are re-emitted to
//! the webview as `sidecar-event`.

use std::collections::HashMap;
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{mpsc, Arc, Mutex};
use std::time::Duration;

use serde_json::{json, Value};
use tauri::{AppHandle, Emitter, Manager, State};
use tauri_plugin_global_shortcut::{GlobalShortcutExt, ShortcutState};

/// How long a single request may take. Model loading and long meeting
/// transcriptions are the slow paths.
const REQUEST_TIMEOUT: Duration = Duration::from_secs(600);

struct Sidecar {
    stdin: Mutex<Option<ChildStdin>>,
    child: Mutex<Option<Child>>,
    pending: Arc<Mutex<HashMap<u64, mpsc::Sender<Value>>>>,
    next_id: AtomicU64,
}

impl Sidecar {
    fn new() -> Self {
        Self {
            stdin: Mutex::new(None),
            child: Mutex::new(None),
            pending: Arc::new(Mutex::new(HashMap::new())),
            next_id: AtomicU64::new(1),
        }
    }

    /// Send a request and block until its response arrives (call from a
    /// worker thread, never the main thread).
    fn request(&self, cmd: &str, args: Value) -> Result<Value, String> {
        let id = self.next_id.fetch_add(1, Ordering::SeqCst);
        let (tx, rx) = mpsc::channel();
        self.pending.lock().unwrap().insert(id, tx);

        let line = json!({"id": id, "cmd": cmd, "args": args}).to_string();
        {
            let mut guard = self.stdin.lock().unwrap();
            let stdin = guard.as_mut().ok_or("backend not running")?;
            writeln!(stdin, "{line}").map_err(|e| format!("backend write failed: {e}"))?;
        }

        let resp = rx
            .recv_timeout(REQUEST_TIMEOUT)
            .map_err(|_| "backend timed out".to_string());
        self.pending.lock().unwrap().remove(&id);
        let resp = resp?;
        if resp["ok"].as_bool().unwrap_or(false) {
            Ok(resp["result"].clone())
        } else {
            Err(resp["error"].as_str().unwrap_or("unknown backend error").to_string())
        }
    }

    /// Fire-and-forget for hotkey handlers; errors surface as status events.
    fn notify(&self, app: &AppHandle, cmd: &'static str) {
        let app = app.clone();
        let sidecar: State<SidecarHandle> = app.state();
        let handle = sidecar.0.clone();
        std::thread::spawn(move || {
            if let Err(err) = handle.request(cmd, json!({})) {
                let _ = app.emit(
                    "sidecar-event",
                    json!({"event": "status", "state": "error", "detail": err}),
                );
            }
        });
    }
}

/// Newtype so both Tauri state and threads can share one Sidecar.
struct SidecarHandle(Arc<Sidecar>);

/// Park the HUD bottom-center of its monitor, just above the taskbar.
fn position_hud(hud: &tauri::WebviewWindow) {
    let monitor = match hud.current_monitor() {
        Ok(Some(m)) => m,
        _ => match hud.primary_monitor() {
            Ok(Some(m)) => m,
            _ => return,
        },
    };
    let msize = monitor.size();
    let mpos = monitor.position();
    let wsize = hud
        .outer_size()
        .unwrap_or(tauri::PhysicalSize::new(320, 88));
    let margin = (96.0 * monitor.scale_factor()) as i32;
    let x = mpos.x + (msize.width as i32 - wsize.width as i32) / 2;
    let y = mpos.y + msize.height as i32 - wsize.height as i32 - margin;
    let _ = hud.set_position(tauri::PhysicalPosition::new(x, y));
}

/// Show the HUD while recording/transcribing; on any terminal state give the
/// webview ~1.1s to play its "done" flash before hiding. The generation
/// counter cancels a pending hide when a new capture starts inside that
/// window.
fn update_hud(app: &AppHandle, state: &str, hud_gen: &Arc<AtomicU64>) {
    let Some(hud) = app.get_webview_window("hud") else {
        return;
    };
    match state {
        "recording" | "transcribing" => {
            hud_gen.fetch_add(1, Ordering::SeqCst);
            if !hud.is_visible().unwrap_or(false) {
                position_hud(&hud);
                let _ = hud.show();
            }
        }
        _ => {
            let my_gen = hud_gen.fetch_add(1, Ordering::SeqCst) + 1;
            let hud_gen = hud_gen.clone();
            std::thread::spawn(move || {
                std::thread::sleep(Duration::from_millis(1100));
                if hud_gen.load(Ordering::SeqCst) == my_gen {
                    let _ = hud.hide();
                }
            });
        }
    }
}

/// Locate the repo/app root: VOICELY_ROOT, else the first ancestor of the
/// executable or CWD that contains config.json (the live config) or
/// config.example.json (the tracked template, present on a fresh clone before
/// the user has saved any settings).
fn find_root() -> Option<PathBuf> {
    if let Ok(root) = std::env::var("VOICELY_ROOT") {
        return Some(PathBuf::from(root));
    }
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(cwd) = std::env::current_dir() {
        candidates.push(cwd);
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            candidates.push(dir.to_path_buf());
        }
    }
    for base in candidates {
        let mut dir = Some(base.as_path());
        while let Some(d) = dir {
            if d.join("config.json").is_file() || d.join("config.example.json").is_file() {
                return Some(d.to_path_buf());
            }
            dir = d.parent();
        }
    }
    None
}

/// Python to run the backend with: VOICELY_PYTHON, else the repo venv,
/// else a packaged sidecar exe next to ours, else `python` on PATH.
fn find_python(root: &PathBuf) -> (PathBuf, Vec<String>) {
    if let Ok(python) = std::env::var("VOICELY_PYTHON") {
        return (PathBuf::from(python), vec!["-m".into(), "app".into(), "--sidecar".into()]);
    }
    let venv = root.join(".venv").join("Scripts").join("python.exe");
    if venv.is_file() {
        return (venv, vec!["-m".into(), "app".into(), "--sidecar".into()]);
    }
    let packaged = root.join("voicely").join("voicely.exe");
    if packaged.is_file() {
        return (packaged, vec!["--sidecar".into()]);
    }
    (PathBuf::from("python"), vec!["-m".into(), "app".into(), "--sidecar".into()])
}

fn spawn_sidecar(app: &AppHandle, sidecar: Arc<Sidecar>) -> Result<(), String> {
    let root = find_root().ok_or("could not locate Voicely root (config.json)")?;
    let (python, args) = find_python(&root);

    let mut command = Command::new(&python);
    command
        .args(&args)
        .current_dir(&root)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    let mut child = command
        .spawn()
        .map_err(|e| format!("failed to start backend ({}): {e}", python.display()))?;

    *sidecar.stdin.lock().unwrap() = child.stdin.take();
    let stdout = child.stdout.take().ok_or("backend stdout unavailable")?;
    let stderr = child.stderr.take().ok_or("backend stderr unavailable")?;
    *sidecar.child.lock().unwrap() = Some(child);

    // Keep the tail of stderr around so a native crash (segfault, unhandled
    // exception outside the JSON protocol) leaves a diagnosable trace instead
    // of a bare "backend exited".
    let stderr_tail = Arc::new(Mutex::new(Vec::<String>::new()));
    {
        let stderr_tail = stderr_tail.clone();
        std::thread::spawn(move || {
            for line in BufReader::new(stderr).lines() {
                let Ok(line) = line else { break };
                eprintln!("[backend] {line}");
                let mut tail = stderr_tail.lock().unwrap();
                tail.push(line);
                if tail.len() > 50 {
                    tail.remove(0);
                }
            }
        });
    }

    let pending = sidecar.pending.clone();
    let app = app.clone();
    let hud_gen = Arc::new(AtomicU64::new(0));
    std::thread::spawn(move || {
        for line in BufReader::new(stdout).lines() {
            let Ok(line) = line else { break };
            let Ok(value) = serde_json::from_str::<Value>(&line) else { continue };
            if let Some(id) = value["id"].as_u64() {
                if let Some(tx) = pending.lock().unwrap().remove(&id) {
                    let _ = tx.send(value);
                }
            } else {
                if value["event"] == "status" {
                    if let Some(state) = value["state"].as_str() {
                        update_hud(&app, state, &hud_gen);
                    }
                }
                let _ = app.emit("sidecar-event", value);
            }
        }
        let detail = match stderr_tail.lock().unwrap().last() {
            Some(last) => format!("backend exited: {last}"),
            None => "backend exited".to_string(),
        };
        let _ = app.emit(
            "sidecar-event",
            json!({"event": "status", "state": "error", "detail": detail}),
        );
    });
    Ok(())
}

/// "control + shift + space" (backend format) -> "Control+Shift+Space" (Tauri).
fn to_tauri_shortcut(hotkey: &str) -> String {
    hotkey
        .split('+')
        .map(|part| {
            let part = part.trim().to_lowercase();
            match part.as_str() {
                "control" | "ctrl" => "Control".to_string(),
                "shift" => "Shift".to_string(),
                "alt" => "Alt".to_string(),
                "window" | "win" | "super" => "Super".to_string(),
                other => {
                    let mut chars = other.chars();
                    match chars.next() {
                        Some(first) => first.to_uppercase().chain(chars).collect(),
                        None => String::new(),
                    }
                }
            }
        })
        .filter(|s| !s.is_empty())
        .collect::<Vec<_>>()
        .join("+")
}

fn register_hotkeys(app: &AppHandle, config: &Value) -> Result<Vec<String>, String> {
    let shortcuts = app.global_shortcut();
    shortcuts.unregister_all().map_err(|e| e.to_string())?;

    let mut registered = Vec::new();
    let bindings = [
        ("hotkey", "dictate_start", Some("dictate_stop")),
        ("note_hotkey", "note_start", Some("note_stop")),
        ("meeting_hotkey", "meeting_toggle", None),
    ];
    for (key, on_press, on_release) in bindings {
        let Some(raw) = config[key].as_str() else { continue };
        let accel = to_tauri_shortcut(raw);
        let press: &'static str = on_press;
        let release: Option<&'static str> = on_release;
        shortcuts
            .on_shortcut(accel.as_str(), move |app, _shortcut, event| {
                let sidecar: State<SidecarHandle> = app.state();
                let sidecar = sidecar.0.clone();
                match event.state() {
                    ShortcutState::Pressed => sidecar.notify(app, press),
                    ShortcutState::Released => {
                        if let Some(cmd) = release {
                            sidecar.notify(app, cmd);
                        }
                    }
                }
            })
            .map_err(|e| format!("hotkey {accel:?}: {e}"))?;
        registered.push(accel);
    }
    Ok(registered)
}

#[tauri::command]
async fn sidecar_request(
    app: AppHandle,
    cmd: String,
    args: Value,
) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let sidecar: State<SidecarHandle> = app.state();
        let sidecar = sidecar.0.clone();
        sidecar.request(&cmd, args)
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn reload_hotkeys(app: AppHandle) -> Result<Vec<String>, String> {
    let config = tauri::async_runtime::spawn_blocking({
        let app = app.clone();
        move || {
            let sidecar: State<SidecarHandle> = app.state();
            let sidecar = sidecar.0.clone();
            sidecar.request("get_config", json!({}))
        }
    })
    .await
    .map_err(|e| e.to_string())??;
    register_hotkeys(&app, &config["config"])
}

pub fn run() {
    let sidecar = Arc::new(Sidecar::new());

    tauri::Builder::default()
        .plugin(tauri_plugin_global_shortcut::Builder::new().build())
        .manage(SidecarHandle(sidecar.clone()))
        .invoke_handler(tauri::generate_handler![sidecar_request, reload_hotkeys])
        .setup(move |app| {
            let handle = app.handle().clone();
            // The HUD is display-only: clicks must fall through to the app
            // underneath.
            if let Some(hud) = app.get_webview_window("hud") {
                let _ = hud.set_ignore_cursor_events(true);
            }
            spawn_sidecar(&handle, sidecar.clone())?;
            // Register hotkeys once the backend reports its config.
            let sidecar = sidecar.clone();
            std::thread::spawn(move || {
                if let Ok(result) = sidecar.request("get_config", json!({})) {
                    if let Err(err) = register_hotkeys(&handle, &result["config"]) {
                        let _ = handle.emit(
                            "sidecar-event",
                            json!({"event": "status", "state": "error", "detail": err}),
                        );
                    }
                }
            });
            Ok(())
        })
        .on_window_event(|window, event| {
            // The hidden HUD window would keep the app alive after the main
            // window closes; tear everything down when "main" goes away.
            if window.label() != "main" {
                return;
            }
            if let tauri::WindowEvent::Destroyed = event {
                let sidecar: State<SidecarHandle> = window.app_handle().state();
                let sidecar = sidecar.0.clone();
                // Closing stdin lets the sidecar exit cleanly; kill as backstop.
                *sidecar.stdin.lock().unwrap() = None;
                let child = sidecar.child.lock().unwrap().take();
                if let Some(mut child) = child {
                    std::thread::sleep(Duration::from_millis(300));
                    let _ = child.kill();
                }
                window.app_handle().exit(0);
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running Voicely");
}
