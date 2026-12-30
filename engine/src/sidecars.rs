use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};

use serde_json::{json, Value};

#[derive(Clone, Copy)]
pub enum Kind {
    Sprite,
    Solstice,
    Planner,
    CopyAnim,
}

impl Kind {
    fn label(self) -> &'static str {
        match self {
            Kind::Sprite => "sprite",
            Kind::Solstice => "solstice",
            Kind::Planner => "planner",
            Kind::CopyAnim => "copyanim",
        }
    }
    fn script(self) -> &'static str {
        match self {
            Kind::Sprite => "sprite_sidecar.py",
            Kind::Solstice => "solstice_sidecar.py",
            Kind::Planner => "planner_sidecar.py",
            Kind::CopyAnim => "copyanim_sidecar.py",
        }
    }
    fn env_var(self) -> &'static str {
        match self {
            Kind::Sprite => "PIXTORM_SPRITE_PYTHON",
            Kind::Solstice => "PIXTORM_SOLSTICE_PYTHON",
            Kind::Planner => "PIXTORM_PLANNER_PYTHON",
            Kind::CopyAnim => "PIXTORM_COPYANIM_PYTHON",
        }
    }
}

enum CallError {
    Rpc(String),
    Io(String),
}

struct Sidecar {
    child: Child,
    stdin: ChildStdin,
    stdout: BufReader<ChildStdout>,
    next_id: u64,
    label: &'static str,
}

impl Sidecar {
    fn spawn(kind: Kind, python: &Path, script: &Path, cwd: &Path) -> Result<Self, String> {
        let mut child = Command::new(python)
            .arg(script)
            .current_dir(cwd)
            .env("PYTHONUNBUFFERED", "1")
            .env("HF_HUB_OFFLINE", "1")
            .env("TRANSFORMERS_OFFLINE", "1")
            .env("TOKENIZERS_PARALLELISM", "false")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit())
            .spawn()
            .map_err(|e| format!("Failed to start {} sidecar ({:?}): {e}", kind.label(), python))?;
        let stdin = child.stdin.take().ok_or("sidecar stdin unavailable")?;
        let stdout = child.stdout.take().ok_or("sidecar stdout unavailable")?;
        Ok(Self {
            child,
            stdin,
            stdout: BufReader::new(stdout),
            next_id: 1,
            label: kind.label(),
        })
    }

    fn call<F: FnMut(&Value)>(&mut self, method: &str, params: Value, on_notify: &mut F) -> Result<Value, CallError> {
        let id = self.next_id;
        self.next_id += 1;
        let req = json!({ "id": id, "method": method, "params": params });
        let line = serde_json::to_string(&req).map_err(|e| CallError::Io(e.to_string()))?;
        self.stdin
            .write_all(line.as_bytes())
            .and_then(|_| self.stdin.write_all(b"\n"))
            .and_then(|_| self.stdin.flush())
            .map_err(|e| CallError::Io(format!("{} sidecar write failed: {e}", self.label)))?;

        let mut buf = String::new();
        loop {
            buf.clear();
            let n = self
                .stdout
                .read_line(&mut buf)
                .map_err(|e| CallError::Io(format!("{} sidecar read failed: {e}", self.label)))?;
            if n == 0 {
                return Err(CallError::Io(format!("{} sidecar exited unexpectedly", self.label)));
            }
            let trimmed = buf.trim();
            if trimmed.is_empty() {
                continue;
            }
            let msg: Value = match serde_json::from_str(trimmed) {
                Ok(v) => v,
                Err(_) => continue,
            };
            if let Some(notify) = msg.get("notify") {
                on_notify(notify);
                continue;
            }
            if msg.get("id").and_then(|v| v.as_u64()) != Some(id) {
                continue;
            }
            if let Some(err) = msg.get("error") {
                let text = err
                    .get("message")
                    .and_then(|v| v.as_str())
                    .unwrap_or("unknown sidecar error");
                return Err(CallError::Rpc(text.to_string()));
            }
            return Ok(msg.get("result").cloned().unwrap_or(Value::Null));
        }
    }
}

impl Drop for Sidecar {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

pub struct Sidecars {
    root: PathBuf,
    py_dir: PathBuf,
    sprite: Option<Sidecar>,
    solstice: Option<Sidecar>,
    planner: Option<Sidecar>,
    copyanim: Option<Sidecar>,
}

impl Sidecars {
    pub fn new() -> Self {
        let engine_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
        if let Ok(root) = std::env::var("PIXTORM_ENGINE_ROOT") {
            let root = PathBuf::from(root);
            let py_dir = root.join("py");
            if py_dir.is_dir() {
                return Self { root, py_dir, sprite: None, solstice: None, planner: None, copyanim: None };
            }
        }
        let root = engine_dir.parent().map(Path::to_path_buf).unwrap_or(engine_dir.clone());
        Self { root, py_dir: engine_dir.join("py"), sprite: None, solstice: None, planner: None, copyanim: None }
    }

    fn script_for(&self, kind: Kind) -> PathBuf {
        self.py_dir.join(kind.script())
    }

    fn python_for(&self, kind: Kind) -> Option<PathBuf> {
        if let Ok(p) = std::env::var(kind.env_var()) {
            let path = PathBuf::from(p);
            if path.exists() {
                return Some(path);
            }
        }
        let local = self.root.join(".venv-sprite").join("bin").join("python");
        if local.exists() {
            return Some(local);
        }
        let home = std::env::var("HOME").unwrap_or_default();
        let home_venv = PathBuf::from(&home).join(".pixtorm").join(".venv-sprite").join("bin").join("python");
        if home_venv.exists() {
            return Some(home_venv);
        }
        let comfy = PathBuf::from(&home).join("ComfyUI").join(".venv").join("bin").join("python");
        if comfy.exists() {
            return Some(comfy);
        }
        Some(PathBuf::from("python3"))
    }

    pub fn call<F: FnMut(&Value)>(&mut self, kind: Kind, method: &str, params: Value, mut on_notify: F) -> Result<Value, (i64, String)> {
        let python = self.python_for(kind).ok_or_else(|| {
            (
                -32001,
                format!("{} adapter python interpreter unavailable; set {}", kind.label(), kind.env_var()),
            )
        })?;
        let script = self.script_for(kind);
        if !script.exists() {
            return Err((-32001, format!("{} adapter script missing: {}", kind.label(), script.display())));
        }
        let slot = match kind {
            Kind::Sprite => &mut self.sprite,
            Kind::Solstice => &mut self.solstice,
            Kind::Planner => &mut self.planner,
            Kind::CopyAnim => &mut self.copyanim,
        };
        if slot.is_none() {
            match Sidecar::spawn(kind, &python, &script, &self.root) {
                Ok(s) => *slot = Some(s),
                Err(e) => return Err((-32001, e)),
            }
        }
        match slot.as_mut().unwrap().call(method, params, &mut on_notify) {
            Ok(v) => Ok(v),
            Err(CallError::Rpc(m)) => Err((-32001, m)),
            Err(CallError::Io(m)) => {
                *slot = None;
                Err((-32001, m))
            }
        }
    }
}
