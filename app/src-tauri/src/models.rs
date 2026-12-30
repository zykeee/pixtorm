use std::collections::HashMap;
use std::fs;
use std::io::{BufRead, BufReader, Read};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::{Mutex, OnceLock};

use serde::Serialize;

use crate::storage::Storage;

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ModelInfo {
    pub id: String,
    pub name: String,
    pub repo: String,
    pub size_label: String,
    pub license: String,
    pub installed: bool,
    pub active: bool,
}

#[derive(Debug, Clone, Serialize)]
pub struct ModelCategory {
    pub id: String,
    pub models: Vec<ModelInfo>,
}

struct Dependency {
    repo: &'static str,
    dest_rel: &'static str,
    patterns: Option<&'static [&'static str]>,
    required: &'static [&'static str],
}

struct CatalogModel {
    category: &'static str,
    id: &'static str,
    name: &'static str,
    repo: &'static str,
    size_label: &'static str,
    license: &'static str,
    patterns: Option<&'static [&'static str]>,
    required: &'static [&'static str],
    dependency: Option<Dependency>,
}

const SOLSTICE_PATTERNS: &[&str] = &[
    "pytorch/d62-1211/bf16/teacher.safetensors",
    "pytorch/d62-1211/bf16/student-20-step.safetensors",
    "LICENSE",
    "README.md",
];
const PRISM_PATTERNS: &[&str] = &[
    "config.json",
    "model.safetensors",
    "tokenizer.json",
    "tokenizer.model",
    "tokenizer_config.json",
    "NOTICE",
    "GEMMA_TERMS.md",
    "GEMMA_PROHIBITED_USE_POLICY.md",
];
const PLANNER_PATTERNS: &[&str] = &[
    "config.json",
    "model.safetensors",
    "tokenizer.json",
    "tokenizer_config.json",
    "added_tokens.json",
    "special_tokens_map.json",
    "generation_config.json",
    "chat_template.jinja",
];

fn solstice_dep() -> Dependency {
    Dependency {
        repo: "ThalisAI/solstice-prism-60m-t5gemma2b",
        dest_rel: "text/solstice-prism-60m",
        patterns: Some(PRISM_PATTERNS),
        required: &["config.json", "model.safetensors", "tokenizer_config.json"],
    }
}

fn minilm_dep() -> Dependency {
    Dependency {
        repo: "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        dest_rel: "text/minilm-l12-v2",
        patterns: None,
        required: &["config.json", "model.safetensors", "tokenizer_config.json"],
    }
}

fn catalog() -> Vec<CatalogModel> {
    vec![
        CatalogModel {
            category: "sprite",
            id: "solstice-62m-pixel-art",
            name: "Solstice 62M",
            repo: "ThalisAI/solstice-62m-pixel-art",
            size_label: "~520 MB",
            license: "Apache-2.0",
            patterns: Some(SOLSTICE_PATTERNS),
            required: &[
                "pytorch/d62-1211/bf16/teacher.safetensors",
                "pytorch/d62-1211/bf16/student-20-step.safetensors",
            ],
            dependency: Some(solstice_dep()),
        },
        CatalogModel {
            category: "sprite",
            id: "pixelsprite-canvas-v3",
            name: "Sprite Canvas v3",
            repo: "ihor-umanets/pixelsprite-canvas-v3",
            size_label: "875 MB",
            license: "CC BY-NC 4.0",
            patterns: None,
            required: &["config.json", "model.safetensors", "palette.json"],
            dependency: Some(minilm_dep()),
        },
        CatalogModel {
            category: "planner",
            id: "qwen3-4b-instruct-2507-4bit",
            name: "Qwen3 4B Instruct (MLX 4-bit)",
            repo: "mlx-community/Qwen3-4B-Instruct-2507-4bit",
            size_label: "~2.3 GB",
            license: "Apache-2.0",
            patterns: Some(PLANNER_PATTERNS),
            required: &["config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json"],
            dependency: None,
        },
    ]
}

fn active_lock() -> &'static Mutex<()> {
    static LOCK: OnceLock<Mutex<()>> = OnceLock::new();
    LOCK.get_or_init(|| Mutex::new(()))
}

fn dep_lock() -> &'static Mutex<()> {
    static LOCK: OnceLock<Mutex<()>> = OnceLock::new();
    LOCK.get_or_init(|| Mutex::new(()))
}

fn models_dir(storage: &Storage) -> PathBuf {
    storage.root().join("models")
}

fn model_dir(storage: &Storage, m: &CatalogModel) -> PathBuf {
    models_dir(storage).join(m.category).join(m.id)
}

fn dep_dir(storage: &Storage, dep: &Dependency) -> PathBuf {
    models_dir(storage).join(dep.dest_rel)
}

fn active_path(storage: &Storage) -> PathBuf {
    models_dir(storage).join("active.json")
}

fn read_active(storage: &Storage) -> HashMap<String, String> {
    fs::read_to_string(active_path(storage))
        .ok()
        .and_then(|s| serde_json::from_str::<HashMap<String, String>>(&s).ok())
        .unwrap_or_default()
}

fn write_active(storage: &Storage, active: &HashMap<String, String>) -> Result<(), String> {
    let dir = models_dir(storage);
    fs::create_dir_all(&dir).map_err(|e| format!("Failed to create models directory: {e}"))?;
    let body = serde_json::to_string_pretty(active).map_err(|e| e.to_string())?;
    let tmp = dir.join("active.json.tmp");
    fs::write(&tmp, format!("{body}\n")).map_err(|e| format!("Failed to write active.json: {e}"))?;
    fs::rename(&tmp, active_path(storage)).map_err(|e| format!("Failed to update active.json: {e}"))?;
    Ok(())
}

fn has_files(dir: &Path, required: &[&str]) -> bool {
    dir.is_dir() && required.iter().all(|name| dir.join(name).is_file())
}

fn dep_installed(storage: &Storage, dep: &Dependency) -> bool {
    has_files(&dep_dir(storage, dep), dep.required)
}

fn is_installed(storage: &Storage, m: &CatalogModel) -> bool {
    has_files(&model_dir(storage, m), m.required)
        && m.dependency.as_ref().map(|d| dep_installed(storage, d)).unwrap_or(true)
}

fn find_model(category: &str, id: &str) -> Option<CatalogModel> {
    catalog().into_iter().find(|m| m.category == category && m.id == id)
}

pub fn list_models(storage: &Storage) -> Vec<ModelCategory> {
    let active = read_active(storage);
    let all = catalog();
    let mut categories: Vec<ModelCategory> = Vec::new();
    for cat in ["sprite", "planner"] {
        let models = all
            .iter()
            .filter(|m| m.category == cat)
            .map(|m| {
                let installed = is_installed(storage, m);
                let active_here = installed && active.get(cat).map(String::as_str) == Some(m.id);
                ModelInfo {
                    id: m.id.to_string(),
                    name: m.name.to_string(),
                    repo: m.repo.to_string(),
                    size_label: m.size_label.to_string(),
                    license: m.license.to_string(),
                    installed,
                    active: active_here,
                }
            })
            .collect();
        categories.push(ModelCategory { id: cat.to_string(), models });
    }
    categories
}

pub fn activate_model(storage: &Storage, category: &str, id: &str) -> Result<Vec<ModelCategory>, String> {
    let model = find_model(category, id).ok_or_else(|| format!("Unknown model: {category}/{id}"))?;
    if !is_installed(storage, &model) {
        return Err("This model is not downloaded yet and cannot be enabled.".into());
    }
    let _guard = active_lock().lock().unwrap();
    let mut active = read_active(storage);
    active.insert(category.to_string(), id.to_string());
    write_active(storage, &active)?;
    Ok(list_models(storage))
}

/// Delete a downloaded model and any dependency no other installed model needs.
pub fn delete_model(storage: &Storage, category: &str, id: &str) -> Result<Vec<ModelCategory>, String> {
    let model = find_model(category, id).ok_or_else(|| format!("Unknown model: {category}/{id}"))?;
    let dir = model_dir(storage, &model);
    if dir.exists() {
        let root = fs::canonicalize(models_dir(storage)).map_err(|e| format!("Failed to resolve models directory: {e}"))?;
        let target = fs::canonicalize(&dir).map_err(|e| format!("Failed to resolve models directory: {e}"))?;
        if !target.starts_with(&root) || target == root {
            return Err("Only models under ~/.pixtorm/models/ can be deleted.".into());
        }
        fs::remove_dir_all(&target).map_err(|e| format!("Failed to delete model {id}: {e}"))?;
    }
    let all = catalog();
    let mut seen_deps: Vec<&str> = Vec::new();
    for dep in all.iter().filter_map(|m| m.dependency.as_ref()) {
        if seen_deps.contains(&dep.dest_rel) {
            continue;
        }
        seen_deps.push(dep.dest_rel);
        let still_needed = all.iter().any(|m| {
            m.id != id
                && m.dependency.as_ref().map(|d| d.dest_rel) == Some(dep.dest_rel)
                && is_installed(storage, m)
        });
        if !still_needed {
            let path = dep_dir(storage, dep);
            if path.exists() {
                let _ = fs::remove_dir_all(path);
            }
        }
    }
    let _guard = active_lock().lock().unwrap();
    let mut active = read_active(storage);
    if active.get(category).map(String::as_str) == Some(id) {
        let replacement = all
            .iter()
            .find(|m| m.category == category && m.id != id && is_installed(storage, m))
            .map(|m| m.id.to_string());
        match replacement {
            Some(next) => {
                active.insert(category.to_string(), next);
            }
            None => {
                active.remove(category);
            }
        }
        write_active(storage, &active)?;
    }
    Ok(list_models(storage))
}

/// Import already-downloaded Hugging Face cache snapshots into `~/.pixtorm/models/`
/// (hard links when possible, copies otherwise) and pick a default active model.
pub fn ensure_models(storage: &Storage) -> Result<(), String> {
    let root = models_dir(storage);
    for sub in ["sprite", "text", "planner"] {
        let _ = fs::create_dir_all(root.join(sub));
    }
    let all = catalog();
    for m in &all {
        if let Some(dep) = &m.dependency {
            if !dep_installed(storage, dep) {
                if let Some(snapshot) = hf_snapshot(dep.repo, dep.required) {
                    let _ = import_snapshot(&snapshot, &dep_dir(storage, dep), None);
                }
            }
        }
        if !is_installed(storage, m) {
            if let Some(snapshot) = hf_snapshot(m.repo, m.required) {
                let _ = import_snapshot(&snapshot, &model_dir(storage, m), m.patterns);
            }
        }
    }

    let _guard = active_lock().lock().unwrap();
    let mut active = read_active(storage);
    let mut changed = false;
    for cat in ["sprite", "planner"] {
        let current_ok = active
            .get(cat)
            .and_then(|id| find_model(cat, id))
            .map(|m| is_installed(storage, &m))
            .unwrap_or(false);
        if !current_ok {
            if let Some(first) = all.iter().find(|m| m.category == cat && is_installed(storage, m)) {
                active.insert(cat.to_string(), first.id.to_string());
                changed = true;
            }
        }
    }
    if changed || !active_path(storage).exists() {
        write_active(storage, &active)?;
    }
    Ok(())
}

pub fn download_model_with_progress<F: FnMut(u32)>(
    storage: &Storage,
    category: &str,
    id: &str,
    on_progress: &mut F,
) -> Result<Vec<ModelCategory>, String> {
    let model = find_model(category, id).ok_or_else(|| format!("Unknown model: {category}/{id}"))?;
    if is_installed(storage, &model) {
        on_progress(100);
        return Ok(list_models(storage));
    }
    let python = find_python().ok_or_else(|| "No Python interpreter with huggingface_hub was found.".to_string())?;
    let script = script_path()?;
    let dest = model_dir(storage, &model);
    fs::create_dir_all(&dest).map_err(|e| format!("Failed to create directory {}: {e}", dest.display()))?;
    let needs_dep = model.dependency.as_ref().map(|d| !dep_installed(storage, d)).unwrap_or(false);
    on_progress(0);
    if needs_dep {
        let dep = model.dependency.as_ref().unwrap();
        run_download(&python, &script, model.repo, &dest, model.patterns, &mut |p| on_progress(p * 70 / 100))?;
        let _dep_guard = dep_lock().lock().unwrap();
        if !dep_installed(storage, dep) {
            let dd = dep_dir(storage, dep);
            fs::create_dir_all(&dd).map_err(|e| format!("Failed to create directory {}: {e}", dd.display()))?;
            run_download(&python, &script, dep.repo, &dd, dep.patterns, &mut |p| on_progress(70 + p * 30 / 100))?;
        }
    } else {
        run_download(&python, &script, model.repo, &dest, model.patterns, &mut |p| on_progress(p))?;
    }
    if !is_installed(storage, &model) {
        return Err("Download finished, but model files are incomplete (missing model weights or text encoder).".into());
    }
    on_progress(100);

    let _guard = active_lock().lock().unwrap();
    let mut active = read_active(storage);
    let current_ok = active
        .get(category)
        .and_then(|a| find_model(category, a))
        .map(|m| is_installed(storage, &m))
        .unwrap_or(false);
    if !current_ok {
        active.insert(category.to_string(), id.to_string());
        write_active(storage, &active)?;
    }
    Ok(list_models(storage))
}

fn run_download(
    python: &Path,
    script: &Path,
    repo: &str,
    dest: &Path,
    patterns: Option<&[&str]>,
    on_progress: &mut dyn FnMut(u32),
) -> Result<(), String> {
    let mut cmd = Command::new(python);
    cmd.arg(script)
        .arg("download")
        .arg(repo)
        .arg(dest)
        .env("PYTHONUNBUFFERED", "1")
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    if let Some(patterns) = patterns {
        cmd.arg(serde_json::to_string(patterns).unwrap_or_else(|_| "[]".into()));
    }
    let mut child = cmd.spawn().map_err(|e| format!("Failed to start model downloader: {e}"))?;
    let stdout = child.stdout.take().ok_or_else(|| "Model downloader stdout is unavailable.".to_string())?;
    let stderr = child.stderr.take().ok_or_else(|| "Model downloader stderr is unavailable.".to_string())?;
    let stderr_thread = std::thread::spawn(move || {
        let mut text = String::new();
        let mut reader = BufReader::new(stderr);
        let _ = reader.read_to_string(&mut text);
        text
    });
    let reader = BufReader::new(stdout);
    for line in reader.lines().map_while(Result::ok) {
        if let Ok(value) = serde_json::from_str::<serde_json::Value>(line.trim()) {
            if value.get("event").and_then(|v| v.as_str()) == Some("progress") {
                if let Some(percent) = value.get("percent").and_then(|v| v.as_u64()) {
                    on_progress(percent.min(99) as u32);
                }
            }
        }
    }
    let status = child.wait().map_err(|e| format!("Failed while waiting for model downloader: {e}"))?;
    let stderr_text = stderr_thread.join().unwrap_or_default();
    if !status.success() {
        let detail = stderr_text.trim();
        let detail = if detail.is_empty() { "unknown error" } else { detail };
        return Err(format!("Failed to download {repo}: {detail}"));
    }
    Ok(())
}

fn find_python() -> Option<PathBuf> {
    for key in ["PIXTORM_SPRITE_PYTHON", "PIXTORM_SOLSTICE_PYTHON"] {
        if let Ok(p) = std::env::var(key) {
            let path = PathBuf::from(p);
            if path.exists() {
                return Some(path);
            }
        }
    }
    let repo_root = repo_root();
    let local = repo_root.join(".venv-sprite/bin/python");
    if local.exists() {
        return Some(local);
    }
    let home = std::env::var("HOME").unwrap_or_default();
    let home_local = PathBuf::from(&home).join(".pixtorm/.venv-sprite/bin/python");
    if home_local.exists() {
        return Some(home_local);
    }
    let comfy = PathBuf::from(&home).join("ComfyUI/.venv/bin/python");
    if comfy.exists() {
        return Some(comfy);
    }
    Some(PathBuf::from("python3"))
}

fn repo_root() -> PathBuf {
    let engine_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    engine_dir
        .parent()
        .and_then(|p| p.parent())
        .map(Path::to_path_buf)
        .unwrap_or(engine_dir)
}

fn bundled_engine_dir() -> Option<PathBuf> {
    let exe = std::env::current_exe().ok()?;
    let dir = exe.parent()?;
    let mut candidates = vec![dir.join("engine")];
    if let Some(parent) = dir.parent() {
        candidates.push(parent.join("Resources/engine"));
    }
    candidates.into_iter().find(|p| p.join("py/model_manager.py").is_file())
}

fn script_path() -> Result<PathBuf, String> {
    let repo_script = repo_root().join("engine/py/model_manager.py");
    if repo_script.is_file() {
        return Ok(repo_script);
    }
    if let Some(engine) = bundled_engine_dir() {
        let bundled = engine.join("py/model_manager.py");
        if bundled.is_file() {
            return Ok(bundled);
        }
    }
    Err(format!("Missing model download script: {}", repo_script.display()))
}

fn hf_cache_root() -> PathBuf {
    if let Ok(hf_home) = std::env::var("HF_HOME") {
        return PathBuf::from(hf_home).join("hub");
    }
    let home = std::env::var("HOME").unwrap_or_default();
    PathBuf::from(home).join(".cache/huggingface/hub")
}

fn hf_snapshot(repo: &str, required: &[&str]) -> Option<PathBuf> {
    let dir_name = format!("models--{}", repo.replace('/', "--"));
    let snapshots = hf_cache_root().join(dir_name).join("snapshots");
    let rd = fs::read_dir(&snapshots).ok()?;
    let mut dirs: Vec<PathBuf> = rd.flatten().map(|e| e.path()).filter(|p| p.is_dir()).collect();
    dirs.sort();
    dirs.reverse();
    dirs.into_iter().find(|d| has_files(d, required))
}

fn import_snapshot(snapshot: &Path, dest: &Path, patterns: Option<&[&str]>) -> Result<(), String> {
    fs::create_dir_all(dest).map_err(|e| format!("Failed to create directory {}: {e}", dest.display()))?;
    let rd = fs::read_dir(snapshot).map_err(|e| format!("Failed to read {}: {e}", snapshot.display()))?;
    for entry in rd.flatten() {
        let src = entry.path();
        let name = entry.file_name();
        let name_str = name.to_string_lossy().to_string();
        if name == ".cache" {
            continue;
        }
        if let Some(patterns) = patterns {
            if !patterns.contains(&name_str.as_str()) && !patterns.iter().any(|p| p.starts_with(&format!("{name_str}/"))) {
                continue;
            }
        }
        let dst = dest.join(&name);
        if src.is_dir() {
            // When a pattern selects files inside this directory, import only those.
            if let Some(patterns) = patterns {
                let sub_patterns: Option<Vec<&str>> = patterns
                    .iter()
                    .filter_map(|p| p.strip_prefix(&format!("{name_str}/")))
                    .collect::<Vec<_>>()
                    .into();
                let _ = import_snapshot(&src, &dst, sub_patterns.as_deref());
            } else {
                let _ = import_snapshot(&src, &dst, None);
            }
            continue;
        }
        if dst.exists() {
            continue;
        }
        let canonical = fs::canonicalize(&src).unwrap_or_else(|_| src.clone());
        if fs::hard_link(&canonical, &dst).is_err() {
            fs::copy(&canonical, &dst).map_err(|e| format!("Failed to copy model file {}: {e}", src.display()))?;
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn catalog_has_solstice_sprite_models() {
        let all = catalog();
        assert!(all.iter().any(|m| m.id == "solstice-62m-pixel-art"));
        assert!(all.iter().filter(|m| m.category == "sprite").count() >= 2);
        assert!(all.iter().any(|m| m.category == "planner" && m.id == "qwen3-4b-instruct-2507-4bit"));
    }

    #[test]
    fn list_models_reports_installed_from_models_dir() {
        let root = std::env::temp_dir().join(format!(
            "pixtorm-models-test-{}",
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map(|d| d.as_nanos())
                .unwrap_or(0)
        ));
        let storage = Storage::with_root(root.join("root")).unwrap();
        let m = find_model("sprite", "pixelsprite-canvas-v3").unwrap();
        let d = model_dir(&storage, &m);
        fs::create_dir_all(&d).unwrap();
        for f in m.required {
            let path = d.join(f);
            fs::create_dir_all(path.parent().unwrap()).unwrap();
            fs::write(path, b"x").unwrap();
        }
        let dep = m.dependency.as_ref().unwrap();
        let t = dep_dir(&storage, dep);
        fs::create_dir_all(&t).unwrap();
        for f in dep.required {
            fs::write(t.join(f), b"x").unwrap();
        }
        let cats = list_models(&storage);
        let sprite = cats.iter().find(|c| c.id == "sprite").unwrap();
        let v3 = sprite.models.iter().find(|m| m.id == "pixelsprite-canvas-v3").unwrap();
        assert!(v3.installed);
        let sol = sprite.models.iter().find(|m| m.id == "solstice-62m-pixel-art").unwrap();
        assert!(!sol.installed);

        activate_model(&storage, "sprite", "pixelsprite-canvas-v3").unwrap();
        let cats = activate_model(&storage, "sprite", "pixelsprite-canvas-v3").unwrap();
        let v3 = cats[0].models.iter().find(|m| m.id == "pixelsprite-canvas-v3").unwrap();
        assert!(v3.active);
        assert!(activate_model(&storage, "sprite", "solstice-62m-pixel-art").is_err());
        // deleting the only sprite model also removes its dependency
        let cats = delete_model(&storage, "sprite", "pixelsprite-canvas-v3").unwrap();
        let sprite = cats.iter().find(|c| c.id == "sprite").unwrap();
        assert!(sprite.models.iter().all(|m| !m.installed && !m.active));
        assert!(!d.exists());
        assert!(!t.exists());
        let _ = fs::remove_dir_all(&root);
    }
}
