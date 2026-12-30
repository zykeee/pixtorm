use std::collections::{HashMap, HashSet};
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::mpsc::{self, Sender};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Duration;

use base64::Engine as _;
use serde_json::{json, Value};

use super::protocol::{
    EngineEvent, METHOD_ANIMATE, METHOD_COPYANIM_ANIMATE, METHOD_EXPRESSION, METHOD_JOB_CANCEL,
    METHOD_PACK_GENERATE, METHOD_SPRITE_GENERATE, METHOD_STATUS, METHOD_TURNAROUND,
};
use super::{EngineClient, EngineError, EngineStatus, EventSink};

struct WorkerShared {
    child: Mutex<Child>,
    stdin: Mutex<Option<ChildStdin>>,
    pending: Mutex<HashMap<u64, Sender<Value>>>,
    events: Mutex<HashMap<String, Vec<Sender<EngineEvent>>>>,
    next_id: AtomicU64,
    alive: AtomicBool,
}

pub struct StdioWorkerClient {
    bin: PathBuf,
    shared: Mutex<Option<Arc<WorkerShared>>>,
}

impl StdioWorkerClient {
    pub fn new() -> Self {
        Self { bin: resolve_worker_bin(), shared: Mutex::new(None) }
    }

    fn spawn_shared(&self) -> Result<Arc<WorkerShared>, EngineError> {
        if !self.bin.exists() {
            return Err(EngineError::new(
                "worker_missing",
                format!(
                    "pixtorm-engine binary not found at {}; build it with `cd engine && cargo build --release` or set PIXTORM_ENGINE_BIN",
                    self.bin.display()
                ),
            ));
        }
        let mut cmd = Command::new(&self.bin);
        cmd.stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit());
        if let Some(parent) = self.bin.parent() {
            if parent.join("py").is_dir() {
                cmd.env("PIXTORM_ENGINE_ROOT", parent);
            }
        }
        let mut child = cmd
            .spawn()
            .map_err(|e| EngineError::new("worker_spawn", format!("failed to start {}: {e}", self.bin.display())))?;
        let stdin = child.stdin.take().ok_or_else(|| EngineError::new("worker_spawn", "worker stdin unavailable"))?;
        let stdout = child.stdout.take().ok_or_else(|| EngineError::new("worker_spawn", "worker stdout unavailable"))?;
        let shared = Arc::new(WorkerShared {
            child: Mutex::new(child),
            stdin: Mutex::new(Some(stdin)),
            pending: Mutex::new(HashMap::new()),
            events: Mutex::new(HashMap::new()),
            next_id: AtomicU64::new(1),
            alive: AtomicBool::new(true),
        });
        let reader_shared = Arc::clone(&shared);
        thread::spawn(move || reader_loop(BufReader::new(stdout), reader_shared));
        Ok(shared)
    }

    fn shared(&self) -> Result<Arc<WorkerShared>, EngineError> {
        let mut guard = self.shared.lock().unwrap();
        if let Some(existing) = guard.as_ref() {
            if existing.alive.load(Ordering::SeqCst) {
                return Ok(Arc::clone(existing));
            }
        }
        let fresh = self.spawn_shared()?;
        *guard = Some(Arc::clone(&fresh));
        Ok(fresh)
    }

    fn request(&self, method: &str, params: Value, emit: Option<EventSink<'_>>) -> Result<Value, EngineError> {
        let mut retried = false;
        loop {
            let shared = self.shared()?;
            match self.request_once(&shared, method, params.clone(), emit) {
                Ok(value) => return Ok(value),
                Err(err) if !retried && err.message.starts_with("method not found:") => {
                    // A long-lived app can outlive a rebuilt worker binary; restart once and retry.
                    retried = true;
                    self.discard_worker(&shared);
                }
                Err(err) => return Err(err),
            }
        }
    }

    fn discard_worker(&self, shared: &Arc<WorkerShared>) {
        if let Ok(mut stdin) = shared.stdin.lock() {
            stdin.take();
        }
        shared.alive.store(false, Ordering::SeqCst);
        for _ in 0..25 {
            let exited = shared
                .child
                .lock()
                .ok()
                .and_then(|mut c| c.try_wait().ok())
                .flatten()
                .is_some();
            if exited {
                break;
            }
            thread::sleep(Duration::from_millis(10));
        }
        if let Ok(mut child) = shared.child.lock() {
            let _ = child.kill();
            let _ = child.wait();
        }
        if let Ok(mut guard) = self.shared.lock() {
            if let Some(current) = guard.as_ref() {
                if Arc::ptr_eq(current, shared) {
                    *guard = None;
                }
            }
        }
    }

    fn request_once(&self, shared: &Arc<WorkerShared>, method: &str, params: Value, emit: Option<EventSink<'_>>) -> Result<Value, EngineError> {
        let id = shared.next_id.fetch_add(1, Ordering::SeqCst);
        let job_id = params.get("job_id").and_then(|v| v.as_str()).map(String::from);

        let (resp_tx, resp_rx) = mpsc::channel::<Value>();
        shared.pending.lock().unwrap().insert(id, resp_tx);
        let (ev_tx, ev_rx) = mpsc::channel::<EngineEvent>();
        if let Some(job) = &job_id {
            shared.events.lock().unwrap().entry(job.clone()).or_default().push(ev_tx);
        }

        let request = json!({
            "jsonrpc": "2.0",
            "id": id,
            "method": method,
            "params": params,
        });
        let write_result = {
            let mut guard = shared.stdin.lock().unwrap();
            match guard.as_mut() {
                Some(stdin) => writeln!(stdin, "{}", request).and_then(|_| stdin.flush()),
                None => return Err(EngineError::new("worker_closed", "worker stdin is closed")),
            }
        };
        if let Err(e) = write_result {
            shared.pending.lock().unwrap().remove(&id);
            shared.alive.store(false, Ordering::SeqCst);
            return Err(EngineError::new("worker_io", format!("failed to write to worker: {e}")));
        }

        let cleanup = || {
            shared.pending.lock().unwrap().remove(&id);
            if let Some(job) = &job_id {
                if let Some(list) = shared.events.lock().unwrap().get_mut(job) {
                    list.clear();
                }
            }
        };

        loop {
            while let Ok(ev) = ev_rx.try_recv() {
                if let Some(sink) = emit {
                    sink(ev);
                }
            }
            match resp_rx.recv_timeout(Duration::from_millis(20)) {
                Ok(msg) => {
                    while let Ok(ev) = ev_rx.try_recv() {
                        if let Some(sink) = emit {
                            sink(ev);
                        }
                    }
                    cleanup();
                    if let Some(err) = msg.get("error") {
                        let code = err.get("code").and_then(|v| v.as_i64()).unwrap_or(-32000);
                        let message = err
                            .get("message")
                            .and_then(|v| v.as_str())
                            .unwrap_or("unknown worker error");
                        return Err(EngineError::new(&format!("worker_{code}"), message));
                    }
                    return Ok(msg.get("result").cloned().unwrap_or(Value::Null));
                }
                Err(mpsc::RecvTimeoutError::Timeout) => {
                    if !shared.alive.load(Ordering::SeqCst) {
                        cleanup();
                        return Err(EngineError::new("worker_exited", "Pixtorm Engine worker exited unexpectedly"));
                    }
                }
                Err(mpsc::RecvTimeoutError::Disconnected) => {
                    cleanup();
                    return Err(EngineError::new("worker_exited", "Pixtorm Engine worker exited unexpectedly"));
                }
            }
        }
    }
}

impl Default for StdioWorkerClient {
    fn default() -> Self {
        Self::new()
    }
}

impl Drop for StdioWorkerClient {
    fn drop(&mut self) {
        if let Ok(mut guard) = self.shared.lock() {
            if let Some(shared) = guard.take() {
                if let Ok(mut stdin) = shared.stdin.lock() {
                    stdin.take();
                }
                for _ in 0..60 {
                    if !shared.alive.load(Ordering::SeqCst) {
                        break;
                    }
                    thread::sleep(Duration::from_millis(20));
                }
                if shared.alive.load(Ordering::SeqCst) {
                    if let Ok(mut child) = shared.child.lock() {
                        let _ = child.kill();
                        let _ = child.wait();
                    }
                }
            }
        }
    }
}

fn resolve_worker_bin() -> PathBuf {
    if let Ok(path) = std::env::var("PIXTORM_ENGINE_BIN") {
        return PathBuf::from(path);
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            let mut candidates = vec![dir.join("engine/pixtorm-engine")];
            if let Some(parent) = dir.parent() {
                candidates.push(parent.join("Resources/engine/pixtorm-engine"));
            }
            for candidate in candidates {
                if candidate.exists() {
                    return candidate.canonicalize().unwrap_or(candidate);
                }
            }
        }
    }
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    for rel in ["../../engine/target/release/pixtorm-engine", "../../engine/target/debug/pixtorm-engine"] {
        let candidate = manifest.join(rel);
        if candidate.exists() {
            return candidate.canonicalize().unwrap_or(candidate);
        }
    }
    manifest.join("../../engine/target/release/pixtorm-engine")
}

fn reader_loop(stdout: BufReader<ChildStdout>, shared: Arc<WorkerShared>) {
    for line in stdout.lines() {
        let Ok(line) = line else { break };
        let Ok(msg) = serde_json::from_str::<Value>(&line) else { continue };
        if let Some(id) = msg.get("id").and_then(|v| v.as_u64()) {
            if let Some(tx) = shared.pending.lock().unwrap().remove(&id) {
                let _ = tx.send(msg);
            }
        } else if msg.get("method").is_some() {
            let params = msg.get("params").cloned().unwrap_or(Value::Null);
            let Ok(event) = serde_json::from_value::<EngineEvent>(params) else { continue };
            let mut map = shared.events.lock().unwrap();
            if let Some(list) = map.get_mut(&event.job_id) {
                list.retain(|tx| tx.send(event.clone()).is_ok());
            }
        }
    }
    shared.alive.store(false, Ordering::SeqCst);
    shared.pending.lock().unwrap().clear();
}

fn data_url(path: &str, mime: &str) -> Result<String, EngineError> {
    let bytes = std::fs::read(path).map_err(|e| EngineError::new("worker_io", format!("failed to read {path}: {e}")))?;
    Ok(format!("data:{mime};base64,{}", base64::engine::general_purpose::STANDARD.encode(bytes)))
}

fn worker_error(message: impl Into<String>) -> EngineError {
    EngineError::new("worker_shape", message)
}

fn map_sprite_generate(params: &Value, result: Value) -> Result<Value, EngineError> {
    let prompt = params.get("prompt").and_then(|v| v.as_str()).unwrap_or("");
    let caption: String = prompt.chars().take(60).collect();
    let raw = result.get("candidates").and_then(|v| v.as_array()).cloned().unwrap_or_default();
    let mut candidates = Vec::with_capacity(raw.len());
    for (index, c) in raw.iter().enumerate() {
        let id = c.get("id").and_then(|v| v.as_str()).ok_or_else(|| worker_error("candidate missing id"))?;
        let path = c.get("path").and_then(|v| v.as_str()).ok_or_else(|| worker_error("candidate missing path"))?;
        candidates.push(json!({
            "id": id,
            "index": c.get("index").and_then(|v| v.as_u64()).unwrap_or(index as u64),
            "objectId": c.get("category").and_then(|v| v.as_str()).or_else(|| params.get("category").and_then(|v| v.as_str())).unwrap_or("character"),
            "seed": c.get("seed").cloned().unwrap_or(json!(0)),
            "label": format!("sprite-{:02}", index + 1),
            "caption": caption,
            "src": data_url(path, "image/png")?,
        }));
    }
    Ok(Value::Array(candidates))
}

fn map_pack_generate(params: &Value, result: Value) -> Result<Value, EngineError> {
    let request_assets = params.get("assets").and_then(|v| v.as_array()).cloned().unwrap_or_default();
    let raw_assets = result.get("assets").and_then(|v| v.as_array()).cloned().unwrap_or_default();
    let mut assets = Vec::with_capacity(raw_assets.len());
    for (asset_index, raw) in raw_assets.iter().enumerate() {
        let id = raw
            .get("id")
            .and_then(|v| v.as_str())
            .map(String::from)
            .unwrap_or_else(|| format!("asset-{}", asset_index + 1));
        let status = raw.get("status").and_then(|v| v.as_str()).unwrap_or("error").to_string();
        let request = request_assets
            .iter()
            .find(|item| item.get("id").and_then(|v| v.as_str()) == Some(id.as_str()));
        let prompt = request
            .and_then(|item| item.get("prompt"))
            .and_then(|v| v.as_str())
            .unwrap_or("");
        let category = request
            .and_then(|item| item.get("category"))
            .and_then(|v| v.as_str())
            .unwrap_or("character");
        let caption: String = prompt.chars().take(60).collect();
        let mut candidates = Vec::new();
        if let Some(list) = raw.get("candidates").and_then(|v| v.as_array()) {
            for (index, c) in list.iter().enumerate() {
                let cid = c
                    .get("id")
                    .and_then(|v| v.as_str())
                    .ok_or_else(|| worker_error("pack candidate missing id"))?;
                let path = c
                    .get("path")
                    .and_then(|v| v.as_str())
                    .ok_or_else(|| worker_error("pack candidate missing path"))?;
                candidates.push(json!({
                    "id": cid,
                    "index": c.get("index").and_then(|v| v.as_u64()).unwrap_or(index as u64),
                    "objectId": c.get("category").and_then(|v| v.as_str()).unwrap_or(category),
                    "seed": c.get("seed").cloned().unwrap_or(json!(0)),
                    "label": format!("sprite-{:02}", index + 1),
                    "caption": caption,
                    "src": data_url(path, "image/png")?,
                }));
            }
        }
        let mut item = json!({
            "id": id,
            "status": status,
            "candidates": candidates,
        });
        if let Some(error) = raw.get("error").and_then(|v| v.as_str()) {
            item["error"] = json!(error);
        }
        assets.push(item);
    }
    Ok(json!({
        "assets": assets,
        "model": result.get("model").cloned().unwrap_or(Value::Null),
        "timingMs": result.get("timing_ms").cloned().unwrap_or(json!(0)),
        "parallel": result.get("parallel").cloned().unwrap_or(json!(false)),
        "batchSize": result.get("batch_size").cloned().unwrap_or(json!(1)),
        "batches": result.get("batches").cloned().unwrap_or(json!(0)),
    }))
}

fn map_animate(params: &Value, result: &Value) -> Result<Value, EngineError> {
    let str_of = |key: &str| -> Option<&str> { result.get(key).and_then(|v| v.as_str()) };
    let sprite_path = str_of("sprite_path").ok_or_else(|| worker_error("animate result missing sprite_path"))?;
    let strip_path = str_of("strip_path").ok_or_else(|| worker_error("animate result missing strip_path"))?;
    let gif_path = str_of("gif_path").ok_or_else(|| worker_error("animate result missing gif_path"))?;
    let motion_owned = result
        .get("motion")
        .and_then(|v| v.as_str())
        .or_else(|| params.get("motion").and_then(|v| v.as_str()))
        .unwrap_or("idle")
        .to_string();
    let motion = motion_owned.as_str();
    let is_custom = motion == "custom";
    let custom_label = result
        .get("label")
        .and_then(|v| v.as_str())
        .or_else(|| params.get("pose_plan").and_then(|p| p.get("label")).and_then(|v| v.as_str()))
        .unwrap_or("Custom Motion")
        .to_string();
    let action_label = if is_custom { custom_label.clone() } else { motion.to_string() };
    let action_key = if is_custom { "custom".to_string() } else { motion.to_string() };
    let category = params.get("category").and_then(|v| v.as_str()).unwrap_or("character");
    let view = params.get("view").and_then(|v| v.as_str()).unwrap_or("front");
    let prompt = params.get("prompt").cloned().unwrap_or(json!(""));
    let frames = result.get("frame_count").and_then(|v| v.as_u64()).unwrap_or(0);
    let frame_ms = result.get("frame_ms").and_then(|v| v.as_u64()).unwrap_or(120);
    let duration_ms = result.get("duration_ms").and_then(|v| v.as_u64()).unwrap_or(frame_ms * frames);
    let unique = result
        .get("frames")
        .and_then(|v| v.as_array())
        .map(|arr| {
            let mut set = HashSet::new();
            for p in arr {
                if let Some(path) = p.as_str() {
                    if let Ok(bytes) = std::fs::read(path) {
                        set.insert(bytes);
                    }
                }
            }
            set.len() as u64
        })
        .unwrap_or(frames);
    let info = result.get("info").and_then(|v| v.as_str()).unwrap_or(motion).to_string();
    let mode_used = result.get("mode").and_then(|v| v.as_str()).unwrap_or("").to_string();
    let timing_ms = result.get("timing_ms").and_then(|v| v.as_f64()).unwrap_or(0.0);
    let qa = json!({
        "frames": frames,
        "durationMs": duration_ms,
        "frameMs": frame_ms,
        "uniqueFrames": unique,
        "planAttempts": 0,
        "planSecs": (timing_ms / 100.0).round() / 10.0,
    });
    let loop_flag = result.get("loop").and_then(|v| v.as_bool()).unwrap_or(true);
    let experimental = result.get("experimental").and_then(|v| v.as_bool()).unwrap_or(false);
    let palette_lock = result.get("palette_lock").cloned().unwrap_or(json!(true));
    let recipe_meta = result.get("recipe").cloned().unwrap_or(Value::Null);
    let inbetween = result.get("inbetween").cloned().unwrap_or(Value::Null);
    let views = result.get("views").cloned().unwrap_or(Value::Null);
    let expressions = result.get("expressions").cloned().unwrap_or(Value::Null);
    let options = json!({
        "frames": params.get("frames").cloned().unwrap_or(Value::Null),
        "facing": params.get("facing").cloned().unwrap_or(Value::Null),
        "method": params.get("method").cloned().unwrap_or(Value::Null),
        "kind": params.get("kind").cloned().unwrap_or(Value::Null),
        "idle_mode": params.get("idle_mode").cloned().unwrap_or(Value::Null),
        "palette_lock": palette_lock,
        "expression": params.get("expression").cloned().unwrap_or(Value::Null),
        "smear": params.get("smear").cloned().unwrap_or(Value::Null),
    });
    let mut plan = json!({
        "name": action_label,
        "backend": "solstice",
        "category": category,
        "view": view,
        "motion": motion,
        "options": options,
        "info": info,
        "mode": mode_used,
        "prompt": prompt,
        "frame_ms": frame_ms,
        "duration_ms": duration_ms,
        "loop": loop_flag,
        "experimental": experimental,
        "palette_lock": palette_lock,
        "recipe": recipe_meta,
        "mask_source": result.get("mask_source").cloned().unwrap_or(Value::Null),
        "mask_pixels": result.get("mask_pixels").cloned().unwrap_or(Value::Null),
        "pivot": result.get("pivot").cloned().unwrap_or(Value::Null),
    });
    if is_custom {
        plan["label"] = json!(action_label);
        plan["custom_plan"] = result.get("custom_plan").cloned().unwrap_or(Value::Null);
    }
    if !inbetween.is_null() {
        plan["inbetween"] = inbetween.clone();
    }
    let mut bundle = json!({
        "backend": "solstice",
        "motion": motion,
        "info": info,
        "mode": mode_used,
        "options": options,
        "prompt": prompt,
        "loop": loop_flag,
        "experimental": experimental,
        "palette_lock": palette_lock,
        "recipe": recipe_meta,
        "qa": qa,
        "note": Value::Null,
        "mock": false,
    });
    if !views.is_null() {
        plan["views"] = views.clone();
        bundle["views"] = views;
    }
    if !expressions.is_null() {
        plan["expressions"] = expressions.clone();
        bundle["expressions"] = expressions;
    }
    bundle["plan"] = plan.clone();
    let job_id = params.get("job_id").and_then(|v| v.as_str()).unwrap_or("job");
    let sprite_id = params.get("sprite_id").and_then(|v| v.as_str()).unwrap_or("sprite");
    Ok(json!({
        "jobId": job_id,
        "objectId": category,
        "spriteId": sprite_id,
        "action": action_label,
        "actionKey": action_key,
        "custom": is_custom,
        "sourceSrc": data_url(sprite_path, "image/png")?,
        "stripSrc": data_url(strip_path, "image/png")?,
        "gifSrc": data_url(gif_path, "image/gif")?,
        "plan": plan,
        "planBundle": bundle,
        "events": [],
        "qa": qa,
    }))
}

impl EngineClient for StdioWorkerClient {
    fn status(&self) -> EngineStatus {
        match self.request(METHOD_STATUS, json!({}), None) {
            Ok(value) => serde_json::from_value::<EngineStatus>(value).unwrap_or_else(|e| offline_status(&format!("invalid status payload: {e}"))),
            Err(e) => offline_status(&e.message),
        }
    }

    fn call(&self, method: &str, params: Value, emit: EventSink<'_>) -> Result<Value, EngineError> {
        let result = self.request(method, params.clone(), Some(emit))?;
        match method {
            METHOD_SPRITE_GENERATE => map_sprite_generate(&params, result),
            METHOD_PACK_GENERATE => map_pack_generate(&params, result),
            METHOD_ANIMATE | METHOD_TURNAROUND | METHOD_EXPRESSION | METHOD_COPYANIM_ANIMATE => map_animate(&params, &result),
            _ => Ok(result),
        }
    }

    fn cancel(&self, job_id: &str) -> bool {
        let shared = match self.shared() {
            Ok(s) => s,
            Err(_) => return false,
        };
        let id = shared.next_id.fetch_add(1, Ordering::SeqCst);
        let req = json!({
            "jsonrpc": "2.0",
            "id": id,
            "method": METHOD_JOB_CANCEL,
            "params": {"job_id": job_id},
        });
        if let Some(stdin) = shared.stdin.lock().unwrap().as_mut() {
            let _ = writeln!(stdin, "{}", req).and_then(|_| stdin.flush());
        }
        false
    }
}

fn offline_status(error: &str) -> EngineStatus {
    EngineStatus {
        connected: false,
        kind: "worker".into(),
        label: "Pixtorm Engine · offline".into(),
        version: String::new(),
        protocol: "JSON-RPC 2.0 / line-delimited stdio".into(),
        transport: "Rust worker".into(),
        models: vec![],
        notes: error.to_string(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::{Arc, Mutex};

    #[test]
    fn map_animate_carries_recipe_metadata_and_sheet_fields() {
        let dir = std::env::temp_dir().join(format!("pixtorm-map-test-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let sprite = dir.join("source.png");
        let strip = dir.join("strip.png");
        let gif = dir.join("preview.gif");
        std::fs::write(&sprite, b"src").unwrap();
        std::fs::write(&strip, b"strip").unwrap();
        std::fs::write(&gif, b"gif").unwrap();
        let result = json!({
            "sprite_path": sprite.to_string_lossy(),
            "strip_path": strip.to_string_lossy(),
            "gif_path": gif.to_string_lossy(),
            "frames": [strip.to_string_lossy()],
            "frame_count": 5,
            "frame_ms": 350,
            "duration_ms": 1750,
            "motion": "turnaround",
            "info": "front, left, right, back, three-quarter",
            "mode": "turnaround",
            "loop": true,
            "experimental": false,
            "palette_lock": false,
            "timing_ms": 1234.5,
            "views": ["front", "left", "right", "back", "three-quarter"],
            "recipe": {"id": "turnaround", "strategy": "turnaround"},
        });
        let params = json!({
            "sprite_id": "spr-00",
            "prompt": "a knight",
            "category": "character",
            "view": "front",
            "job_id": "job-1",
        });
        let mapped = map_animate(&params, &result).unwrap();
        assert_eq!(mapped["actionKey"], "turnaround");
        assert_eq!(mapped["action"], "turnaround");
        assert_eq!(mapped["plan"]["loop"], true);
        assert_eq!(mapped["plan"]["experimental"], false);
        assert_eq!(mapped["plan"]["palette_lock"], false);
        assert_eq!(mapped["plan"]["recipe"]["strategy"], "turnaround");
        assert_eq!(mapped["plan"]["views"].as_array().unwrap().len(), 5);
        assert_eq!(mapped["planBundle"]["views"].as_array().unwrap().len(), 5);
        assert!(mapped["stripSrc"].as_str().unwrap().starts_with("data:image/png;base64,"));

        let expr = json!({
            "sprite_path": sprite.to_string_lossy(),
            "strip_path": strip.to_string_lossy(),
            "gif_path": gif.to_string_lossy(),
            "frames": [strip.to_string_lossy()],
            "frame_count": 2,
            "frame_ms": 350,
            "duration_ms": 700,
            "motion": "expression",
            "info": "happy, sad",
            "mode": "expression",
            "loop": true,
            "experimental": true,
            "palette_lock": true,
            "timing_ms": 500.0,
            "expressions": ["happy", "sad"],
            "recipe": {"id": "expression", "strategy": "expression_sheet"},
        });
        let mapped_expr = map_animate(&params, &expr).unwrap();
        assert_eq!(mapped_expr["actionKey"], "expression");
        assert_eq!(mapped_expr["plan"]["experimental"], true);
        assert_eq!(mapped_expr["plan"]["expressions"].as_array().unwrap().len(), 2);

        let custom = json!({
            "sprite_path": sprite.to_string_lossy(),
            "strip_path": strip.to_string_lossy(),
            "gif_path": gif.to_string_lossy(),
            "frames": [strip.to_string_lossy()],
            "frame_count": 4,
            "frame_ms": 110,
            "duration_ms": 440,
            "motion": "custom",
            "label": "Pounce",
            "custom": true,
            "info": "side, Pounce",
            "mode": "Pounce",
            "loop": false,
            "experimental": false,
            "palette_lock": true,
            "timing_ms": 800.0,
            "custom_plan": {"id": "pounce", "label": "Pounce", "poses": ["crouching low"], "sequence": ["base", 1, "base"], "frameMs": 110, "loop": false},
            "inbetween": {"method": "deterministic", "model": "deterministic", "inserted": 2, "transitions": 2},
            "recipe": {"id": "custom", "strategy": "custom"},
        });
        let mapped_custom = map_animate(&params, &custom).unwrap();
        assert_eq!(mapped_custom["actionKey"], "custom");
        assert_eq!(mapped_custom["action"], "Pounce");
        assert_eq!(mapped_custom["custom"], true);
        assert_eq!(mapped_custom["plan"]["name"], "Pounce");
        assert_eq!(mapped_custom["plan"]["motion"], "custom");
        assert_eq!(mapped_custom["plan"]["custom_plan"]["label"], "Pounce");
        assert_eq!(mapped_custom["plan"]["inbetween"]["method"], "deterministic");
        assert_eq!(mapped_custom["plan"]["inbetween"]["inserted"], 2);
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn map_pack_generate_maps_partial_errors_and_candidates() {
        let dir = std::env::temp_dir().join(format!("pixtorm-pack-map-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let png = dir.join("pack-01-00.png");
        std::fs::write(&png, b"png-bytes").unwrap();
        let params = json!({
            "assets": [
                {"id": "frost-ranger", "prompt": "a hooded ranger, front view", "category": "character", "view": "front"},
                {"id": "broken-axe", "prompt": "a bone axe, front view", "category": "item", "view": "front"}
            ]
        });
        let result = json!({
            "assets": [
                {
                    "id": "frost-ranger", "status": "done",
                    "candidates": [{"id": "pack-01-00", "index": 0, "seed": 120, "path": png.to_string_lossy(), "category": "character"}],
                    "error": null
                },
                {"id": "broken-axe", "status": "error", "candidates": [], "error": "RuntimeError: boom"}
            ],
            "model": "solstice-62m-pixel-art",
            "timing_ms": 4200.5,
            "parallel": true,
            "batch_size": 8,
            "batches": 2
        });
        let mapped = map_pack_generate(&params, result).unwrap();
        let assets = mapped["assets"].as_array().unwrap();
        assert_eq!(assets.len(), 2);
        assert_eq!(assets[0]["status"], "done");
        assert_eq!(assets[0]["candidates"][0]["id"], "pack-01-00");
        assert_eq!(assets[0]["candidates"][0]["objectId"], "character");
        assert_eq!(assets[0]["candidates"][0]["caption"], "a hooded ranger, front view");
        assert!(assets[0]["candidates"][0]["src"].as_str().unwrap().starts_with("data:image/png;base64,"));
        assert_eq!(assets[1]["status"], "error");
        assert_eq!(assets[1]["error"], "RuntimeError: boom");
        assert_eq!(assets[1]["candidates"].as_array().unwrap().len(), 0);
        assert_eq!(mapped["parallel"], true);
        assert_eq!(mapped["batchSize"], 8);
        assert_eq!(mapped["timingMs"], 4200.5);
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    #[ignore = "requires local Solstice 62M + Prism models and the release pixtorm-engine binary"]
    fn real_solstice_end_to_end() {
        let client = StdioWorkerClient::new();
        let events = Arc::new(Mutex::new(Vec::new()));
        let sink = events.clone();
        let emit = move |ev: EngineEvent| {
            sink.lock().unwrap().push(ev);
        };
        let candidates = client
            .call(
                METHOD_SPRITE_GENERATE,
                json!({"prompt": "a red knight in silver armor, side view", "n": 1, "seed": 55, "category": "character", "view": "side", "job_id": "sol-gen"}),
                &emit,
            )
            .unwrap();
        let list = candidates.as_array().unwrap();
        assert_eq!(list.len(), 1);
        let sprite_id = list[0]["id"].as_str().unwrap().to_string();
        assert_eq!(list[0]["objectId"], "character");
        assert!(list[0]["src"].as_str().unwrap().starts_with("data:image/png;base64,"));
        let rendered = client
            .call(
                METHOD_ANIMATE,
                json!({
                    "sprite_id": sprite_id, "prompt": "a red knight in silver armor, side view",
                    "category": "character", "view": "side", "motion": "walk",
                    "frames": 4, "facing": "right", "method": "shear", "kind": "auto", "job_id": "sol-anim"
                }),
                &emit,
            )
            .unwrap();
        assert_eq!(rendered["objectId"], "character");
        assert_eq!(rendered["actionKey"], "walk");
        assert!(rendered["stripSrc"].as_str().unwrap().starts_with("data:image/png;base64,"));
        assert!(rendered["gifSrc"].as_str().unwrap().starts_with("data:image/gif;base64,"));
        assert!(rendered["qa"]["frames"].as_u64().unwrap() >= 2);
        let captured = events.lock().unwrap();
        assert!(captured.iter().any(|e| e.event == "job.progress" && e.job_id == "sol-anim"));
        assert!(captured.iter().any(|e| e.event == "job.done" && e.job_id == "sol-anim"));
    }

}
