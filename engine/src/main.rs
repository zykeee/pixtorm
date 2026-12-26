mod sidecars;

use serde_json::{json, Value};
use sidecars::{Kind, Sidecars};
use std::io::{self, BufRead, Write};
use std::path::PathBuf;
use std::time::{SystemTime, UNIX_EPOCH};

fn home_dir() -> PathBuf {
    std::env::var("PIXTORM_HOME").map(PathBuf::from).unwrap_or_else(|_| {
        let h = std::env::var("HOME").unwrap_or_else(|_| ".".into());
        PathBuf::from(h).join(".pixtorm")
    })
}

fn safe_name(raw: &str) -> String {
    let s: String = raw
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() || c == '-' || c == '_' { c } else { '_' })
        .collect();
    if s.is_empty() || s == "." || s == ".." { "job".into() } else { s }
}

fn stamp() -> u128 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_nanos()).unwrap_or(0)
}

fn job_id_of(params: &Value, id: &Value) -> String {
    params
        .get("job_id")
        .and_then(|v| v.as_str())
        .map(String::from)
        .unwrap_or_else(|| match id {
            Value::Null => format!("{}", stamp()),
            v => v.to_string(),
        })
}

fn models_dir() -> PathBuf {
    home_dir().join("models")
}

fn active_model_dir(category: &str) -> Option<PathBuf> {
    let root = models_dir();
    if let Ok(raw) = std::fs::read_to_string(root.join("active.json")) {
        if let Ok(v) = serde_json::from_str::<Value>(&raw) {
            if let Some(id) = v.get(category).and_then(|x| x.as_str()) {
                let dir = root.join(category).join(safe_name(id));
                if dir.is_dir() {
                    return Some(dir);
                }
            }
        }
    }
    let cat = root.join(category);
    let rd = std::fs::read_dir(&cat).ok()?;
    let mut dirs: Vec<PathBuf> = rd.flatten().map(|e| e.path()).filter(|p| p.is_dir()).collect();
    dirs.sort();
    dirs.into_iter().next()
}

fn active_model_id(category: &str) -> Option<String> {
    let raw = std::fs::read_to_string(models_dir().join("active.json")).ok()?;
    let v: Value = serde_json::from_str(&raw).ok()?;
    v.get(category).and_then(|x| x.as_str()).map(String::from)
}

fn solstice_model_dir() -> Option<PathBuf> {
    let dir = models_dir().join("sprite").join("solstice-62m-pixel-art");
    dir.is_dir().then_some(dir)
}

fn solstice_text_dir() -> Option<PathBuf> {
    let dir = models_dir().join("text").join("solstice-prism-60m");
    dir.join("config.json").is_file().then_some(dir)
}

fn text_model_dir() -> Option<PathBuf> {
    let dir = models_dir().join("text").join("minilm-l12-v2");
    dir.is_dir().then_some(dir)
}

fn resolve_sprite(params: &Value) -> Result<PathBuf, (i64, String)> {
    if let Some(p) = params.get("sprite_path").and_then(|v| v.as_str()) {
        return Ok(PathBuf::from(p));
    }
    if let Some(id) = params.get("sprite_id").and_then(|v| v.as_str()) {
        let name = if id.ends_with(".png") {
            safe_name(id.trim_end_matches(".png")) + ".png"
        } else {
            safe_name(id) + ".png"
        };
        return Ok(home_dir().join("cache").join("sprites").join(name));
    }
    Err((-32602, "sprite_path or sprite_id required".into()))
}

fn model_status(available: bool) -> &'static str {
    if available { "ready" } else { "missing" }
}

fn status_json() -> Value {
    let home = home_dir();
    json!({
        "connected": true,
        "kind": "worker",
        "label": "Pixtorm Engine · Rust Worker",
        "version": env!("CARGO_PKG_VERSION"),
        "protocol": "JSON-RPC 2.0 / line-delimited stdio",
        "transport": "Rust worker + Python model sidecars",
        "models": [
            { "slot": "Static sprite generation", "id": "Solstice 62M + Prism 60M", "status": model_status(solstice_model_dir().is_some() && solstice_text_dir().is_some()) }
        ],
        "notes": "Pixtorm generates sprites and motion locally; VFX emitters are not wired yet.",
        "name": "pixtorm-engine",
        "runtime": "rust",
        "deterministic_core": true,
        "platform": std::env::consts::OS,
        "arch": std::env::consts::ARCH,
        "storage": home.to_string_lossy()
    })
}

fn emit_sidecar_progress(out: &mut impl Write, job_id: &str, notify: &Value) {
    let stage = notify.get("stage").and_then(|v| v.as_str()).unwrap_or("Generating candidates");
    let percent = notify.get("percent").and_then(|v| v.as_u64()).unwrap_or(0).min(100) as u32;
    let message = notify.get("message").and_then(|v| v.as_str());
    let _ = writeln!(
        out,
        "{}",
        job_event("job.progress", job_id, Some(stage), Some(percent), message, None, None)
    );
    let _ = out.flush();
}

fn handle(
    method: &str,
    params: &Value,
    job_id: &str,
    sidecars: &mut Sidecars,
    out: &mut impl Write,
) -> Result<Value, (i64, String)> {
    match method {
        "engine.status" => Ok(status_json()),
        "sprite.generate" => {
            let prompt = params.get("prompt").and_then(|v| v.as_str()).unwrap_or("").trim().to_string();
            if prompt.is_empty() {
                return Err((-32602, "prompt required".into()));
            }
            let n = params.get("n").and_then(|v| v.as_u64()).unwrap_or(8).clamp(1, 16);
            let seed = params
                .get("seed")
                .and_then(|v| v.as_u64())
                .unwrap_or_else(|| (stamp() % 1_000_000) as u64);
            let out_dir = home_dir().join("cache").join("sprites");
            std::fs::create_dir_all(&out_dir).map_err(|e| (-32001, format!("mkdir: {e}")))?;
            let prefix = format!("{}-{}", safe_name(job_id), seed % 100000);
            let mut sprite_params = json!({
                "prompt": prompt,
                "n": n,
                "seed": seed,
                "out_dir": out_dir.to_string_lossy(),
                "id_prefix": prefix,
            });
            if let Some(category) = params.get("category").and_then(|v| v.as_str()) {
                if matches!(category, "character" | "item" | "scene" | "background") {
                    sprite_params["category"] = json!(category);
                }
            }
            if let Some(view) = params.get("view").and_then(|v| v.as_str()) {
                if matches!(view, "front" | "side" | "back" | "top-down" | "side-scroll") {
                    sprite_params["view"] = json!(view);
                }
            }
            let active = active_model_id("sprite");
            let sol_dir = solstice_model_dir();
            let use_solstice = active.as_deref() == Some("solstice-62m-pixel-art")
                || (active.is_none() && sol_dir.is_some());
            if use_solstice {
                let dir = sol_dir
                    .ok_or_else(|| (-32001, "Solstice 62M is not installed. Download it from the Models page.".to_string()))?;
                let text = solstice_text_dir()
                    .ok_or_else(|| (-32001, "Solstice Prism 60M text encoder is not installed.".to_string()))?;
                sprite_params["model_dir"] = json!(dir.to_string_lossy());
                sprite_params["text_dir"] = json!(text.to_string_lossy());
                sidecars.call(
                    Kind::Solstice,
                    "sprite.generate",
                    sprite_params,
                    |notify| emit_sidecar_progress(out, job_id, notify),
                )
            } else {
                if let Some(dir) = active_model_dir("sprite") {
                    sprite_params["model_dir"] = json!(dir.to_string_lossy());
                }
                if let Some(dir) = text_model_dir() {
                    sprite_params["text_dir"] = json!(dir.to_string_lossy());
                }
                sidecars.call(
                    Kind::Sprite,
                    "sprite.generate",
                    sprite_params,
                    |notify| emit_sidecar_progress(out, job_id, notify),
                )
            }
        }
        "solstice.animate" => {
            let sp = resolve_sprite(params)?;
            if !sp.exists() {
                return Err((-32000, format!("sprite not found: {}", sp.display())));
            }
            let model_dir = solstice_model_dir()
                .ok_or_else(|| (-32001, "Solstice 62M is not installed. Download it from the Models page.".to_string()))?;
            let text_dir = solstice_text_dir()
                .ok_or_else(|| (-32001, "Solstice Prism 60M text encoder is not installed.".to_string()))?;
            let out_dir = params
                .get("out_dir")
                .and_then(|v| v.as_str())
                .map(PathBuf::from)
                .unwrap_or_else(|| home_dir().join("cache").join("render").join(safe_name(job_id)));
            let anim_params = json!({
                "sprite_path": sp.to_string_lossy(),
                "prompt": params.get("prompt").and_then(|v| v.as_str()).unwrap_or(""),
                "motion": params.get("motion").and_then(|v| v.as_str()).unwrap_or("idle"),
                "view": params.get("view").and_then(|v| v.as_str()).unwrap_or("front"),
                "category": params.get("category").and_then(|v| v.as_str()).unwrap_or("character"),
                "frames": params.get("frames").cloned().unwrap_or(Value::Null),
                "facing": params.get("facing").and_then(|v| v.as_str()).unwrap_or("right"),
                "method": params.get("method").and_then(|v| v.as_str()).unwrap_or("shear"),
                "kind": params.get("kind").and_then(|v| v.as_str()).unwrap_or("auto"),
                "idle_mode": params.get("idle_mode").and_then(|v| v.as_str()).unwrap_or("auto"),
                "seed": params.get("seed").and_then(|v| v.as_u64()).unwrap_or_else(|| (stamp() % 100000) as u64),
                "out_dir": out_dir.to_string_lossy(),
                "model_dir": model_dir.to_string_lossy(),
                "text_dir": text_dir.to_string_lossy(),
            });
            let mut res = sidecars.call(
                Kind::Solstice,
                "solstice.animate",
                anim_params,
                |notify| emit_sidecar_progress(out, job_id, notify),
            )?;
            if let Some(map) = res.as_object_mut() {
                map.insert("sprite_path".into(), json!(sp.to_string_lossy()));
            }
            Ok(res)
        }
        "job.cancel" => Ok(json!({
            "cancelled": false,
            "note": "sidecar model calls are synchronous; cancellation is not supported yet"
        })),
        _ => Err((-32601, format!("method not found: {method}"))),
    }
}

fn job_event(
    event: &str,
    job_id: &str,
    stage: Option<&str>,
    percent: Option<u32>,
    message: Option<&str>,
    error: Option<&str>,
    result: Option<Value>,
) -> Value {
    let mut params = json!({ "event": event, "job_id": job_id });
    if let Some(v) = stage {
        params["stage"] = json!(v);
    }
    if let Some(v) = percent {
        params["percent"] = json!(v);
    }
    if let Some(v) = message {
        params["message"] = json!(v);
    }
    if let Some(v) = error {
        params["error"] = json!(v);
    }
    if let Some(v) = result {
        params["result"] = v;
    }
    json!({ "jsonrpc": "2.0", "method": event, "params": params })
}

fn progress_meta(method: &str) -> Option<(&'static str, &'static str)> {
    match method {
        "sprite.generate" => Some(("Generating candidates", "Sprite generation")),
        "solstice.animate" => Some(("Generating motion", "Solstice 62M")),
        _ => None,
    }
}

fn main() {
    // stdio line-delimited JSON-RPC 2.0 server
    let mut sidecars = Sidecars::new();
    let stdin = io::stdin();
    let stdout = io::stdout();
    let mut out = io::BufWriter::new(stdout.lock());
    for line in stdin.lock().lines() {
        let line = match line {
            Ok(l) => l,
            Err(_) => break,
        };
        if line.trim().is_empty() {
            continue;
        }
        let req: Value = match serde_json::from_str(&line) {
            Ok(v) => v,
            Err(e) => {
                let _ = writeln!(
                    out,
                    "{}",
                    json!({"jsonrpc":"2.0","id":Value::Null,"error":{"code":-32700,"message":format!("parse error: {e}")}})
                );
                let _ = out.flush();
                continue;
            }
        };
        let id = req.get("id").cloned().unwrap_or(Value::Null);
        let method = req.get("method").and_then(|v| v.as_str()).unwrap_or("");
        let params = req.get("params").cloned().unwrap_or(json!({}));
        let job_id = job_id_of(&params, &id);
        if let Some((stage, message)) = progress_meta(method) {
            let _ = writeln!(
                out,
                "{}",
                job_event("job.progress", &job_id, Some(stage), Some(0), Some(message), None, None)
            );
            let _ = out.flush();
        }
        let resp = match handle(method, &params, &job_id, &mut sidecars, &mut out) {
            Ok(result) => {
                if let Some((stage, message)) = progress_meta(method) {
                    let _ = writeln!(
                        out,
                        "{}",
                        job_event("job.progress", &job_id, Some(stage), Some(100), Some(message), None, None)
                    );
                    let _ = writeln!(out, "{}", job_event("job.done", &job_id, None, None, None, None, None));
                }
                json!({"jsonrpc":"2.0","id":id,"result":result})
            }
            Err((code, message)) => {
                if progress_meta(method).is_some() {
                    let _ = writeln!(
                        out,
                        "{}",
                        job_event("job.error", &job_id, None, None, Some(&message), Some(&message), None)
                    );
                }
                json!({"jsonrpc":"2.0","id":id,"error":{"code":code,"message":message}})
            }
        };
        let _ = writeln!(out, "{}", resp);
        let _ = out.flush();
    }
}
