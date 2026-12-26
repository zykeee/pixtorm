use std::fs;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

use base64::Engine as _;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};

#[derive(Debug, Clone, Serialize)]
pub struct StoragePaths {
    pub root: String,
    pub assets: String,
    pub objects: String,
    pub models: String,
    pub cache: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
#[serde(rename_all = "camelCase")]
pub struct ObjectAction {
    pub id: String,
    #[serde(default)]
    pub action: String,
    #[serde(default)]
    pub action_key: String,
    #[serde(default)]
    pub custom: bool,
    #[serde(default)]
    pub frames: u32,
    #[serde(default)]
    pub duration_ms: u32,
    #[serde(default)]
    pub frame_ms: u32,
    #[serde(default)]
    pub created_at: String,
    #[serde(default)]
    pub updated_at: String,
    #[serde(default)]
    pub files: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
#[serde(rename_all = "camelCase")]
pub struct ObjectMeta {
    pub id: String,
    #[serde(default)]
    pub name: String,
    #[serde(default)]
    pub prompt: String,
    #[serde(default)]
    pub sprite_id: String,
    #[serde(default)]
    pub category: String,
    #[serde(default)]
    pub view: String,
    #[serde(default)]
    pub created_at: String,
    #[serde(default)]
    pub updated_at: String,
    #[serde(default)]
    pub actions: Vec<ObjectAction>,
}

#[derive(Debug, Clone, Serialize)]
pub struct ObjectRow {
    #[serde(flatten)]
    pub meta: ObjectMeta,
    pub dir: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub thumb_b64: Option<String>,
}

#[derive(Debug, Default, Deserialize)]
pub struct SaveExportPayload {
    #[serde(default)]
    pub created_at: String,
    #[serde(default)]
    pub kind: String,
    #[serde(default)]
    pub sprite_id: String,
    #[serde(default)]
    pub object_id: String,
    #[serde(default)]
    pub category: String,
    #[serde(default)]
    pub view: String,
    #[serde(default)]
    pub prompt: String,
    #[serde(default)]
    pub action: String,
    #[serde(default)]
    pub action_key: String,
    #[serde(default)]
    pub frames: u32,
    #[serde(default)]
    pub duration_ms: u32,
    #[serde(default)]
    pub frame_ms: u32,
    #[serde(default)]
    pub custom: bool,
    #[serde(default)]
    pub source_png_b64: Option<String>,
    #[serde(default)]
    pub strip_png_b64: Option<String>,
    #[serde(default)]
    pub gif_b64: Option<String>,
    #[serde(default)]
    pub sheet_json: Option<Value>,
}

#[derive(Debug, Serialize)]
pub struct SaveExportResult {
    pub object_id: String,
    pub action_id: String,
    pub dir: String,
    pub files: Vec<String>,
    pub saved_file: String,
    pub message: String,
}

const ARTIFACT_ORDER: [&str; 3] = ["strip.png", "sheet.json", "preview.gif"];

fn file_rank(name: &str) -> usize {
    ARTIFACT_ORDER
        .iter()
        .position(|n| *n == name)
        .unwrap_or(ARTIFACT_ORDER.len())
}

#[derive(Debug, Clone)]
pub struct Storage {
    root: PathBuf,
}

const ROOT_DIR_NAME: &str = ".pixtorm";
const LEGACY_ROOT_DIR_NAME: &str = ".pixelcraft";

fn copy_dir_recursive(src: &Path, dst: &Path) -> std::io::Result<()> {
    fs::create_dir_all(dst)?;
    for entry in fs::read_dir(src)? {
        let entry = entry?;
        let ty = entry.file_type()?;
        let target = dst.join(entry.file_name());
        if ty.is_dir() {
            copy_dir_recursive(&entry.path(), &target)?;
        } else if ty.is_file() {
            fs::copy(entry.path(), target)?;
        } else if ty.is_symlink() {
            let link = fs::read_link(entry.path())?;
            #[cfg(unix)]
            std::os::unix::fs::symlink(link, target)?;
        }
    }
    Ok(())
}

fn migrate_legacy_root(home: &Path) -> PathBuf {
    let root = home.join(ROOT_DIR_NAME);
    let legacy = home.join(LEGACY_ROOT_DIR_NAME);
    if !root.exists() && legacy.is_dir() {
        if fs::rename(&legacy, &root).is_err()
            && copy_dir_recursive(&legacy, &root).is_ok()
        {
            let _ = fs::remove_dir_all(&legacy);
        }
    }
    root
}

impl Storage {
    /// Create `~/.pixtorm/{models,cache,assets/objects}` on startup.
    pub fn init() -> Result<Self, String> {
        let home = std::env::var_os("HOME")
            .or_else(|| std::env::var_os("USERPROFILE"))
            .map(PathBuf::from)
            .ok_or_else(|| "cannot resolve home directory".to_string())?;
        Self::with_root(migrate_legacy_root(&home))
    }

    /// Same as `init`, with an explicit root (used by tests and future `--data-dir`).
    pub fn with_root(root: PathBuf) -> Result<Self, String> {
        for sub in ["models", "cache", "assets/objects"] {
            fs::create_dir_all(root.join(sub))
                .map_err(|e| format!("Failed to create directory {}: {e}", root.join(sub).display()))?;
        }
        let storage = Self { root };
        storage.migrate_objects_dir()?;
        storage.migrate_legacy()?;
        Ok(storage)
    }

    pub fn root(&self) -> &Path {
        &self.root
    }

    fn objects_dir(&self) -> PathBuf {
        self.root.join("assets").join("objects")
    }

    pub fn paths(&self) -> StoragePaths {
        StoragePaths {
            root: self.root.to_string_lossy().to_string(),
            assets: self.root.join("assets").to_string_lossy().to_string(),
            objects: self.objects_dir().to_string_lossy().to_string(),
            models: self.root.join("models").to_string_lossy().to_string(),
            cache: self.root.join("cache").to_string_lossy().to_string(),
        }
    }

    pub fn list_objects(&self) -> Result<Vec<ObjectRow>, String> {
        let dir = self.objects_dir();
        if !dir.is_dir() {
            return Ok(Vec::new());
        }
        let mut rows: Vec<ObjectRow> = Vec::new();
        let rd = fs::read_dir(&dir).map_err(|e| format!("Failed to read {}: {e}", dir.display()))?;
        for entry in rd.flatten() {
            let obj_dir = entry.path();
            if !obj_dir.is_dir() {
                continue;
            }
            let meta_path = obj_dir.join("object.json");
            let Ok(raw) = fs::read_to_string(&meta_path) else { continue };
            let Ok(mut meta) = serde_json::from_str::<ObjectMeta>(&raw) else { continue };
            if meta.id.is_empty() {
                meta.id = entry.file_name().to_string_lossy().to_string();
            }
            if meta.name.is_empty() {
                meta.name = meta.id.clone();
            }
            meta.actions.sort_by(|a, b| b.updated_at.cmp(&a.updated_at).then(a.id.cmp(&b.id)));
            let thumb_b64 = fs::read(obj_dir.join("source.png"))
                .ok()
                .map(|bytes| base64::engine::general_purpose::STANDARD.encode(bytes));
            rows.push(ObjectRow {
                meta,
                dir: obj_dir.to_string_lossy().to_string(),
                thumb_b64,
            });
        }
        rows.sort_by(|a, b| b.meta.updated_at.cmp(&a.meta.updated_at).then(a.meta.id.cmp(&b.meta.id)));
        Ok(rows)
    }

    pub fn save_export(&self, payload: SaveExportPayload) -> Result<SaveExportResult, String> {
        let now = if payload.created_at.trim().is_empty() {
            unix_millis().to_string()
        } else {
            payload.created_at.trim().to_string()
        };
        let source_bytes = match &payload.source_png_b64 {
            Some(b64) => Some(decode_b64(b64, "source_png_b64")?),
            None => None,
        };
        let objects = self.objects_dir();
        let in_dir = payload.object_id.trim();
        let matched = if in_dir.is_empty() {
            None
        } else {
            self.find_object(&objects, |meta, dir| {
                meta.id == in_dir
                    || meta.name == in_dir
                    || dir.file_name().and_then(|name| name.to_str()) == Some(in_dir)
            })
        };
        let (obj_dir, mut meta) = match matched {
            Some(found) => found,
            None => self.resolve_object(
                &payload.sprite_id,
                &payload.prompt,
                source_bytes.as_deref(),
                &now,
            )?,
        };

        if let Some(bytes) = &source_bytes {
            fs::write(obj_dir.join("source.png"), bytes)
                .map_err(|e| format!("Failed to write source.png: {e}"))?;
        }
        if meta.sprite_id.is_empty() && !payload.sprite_id.trim().is_empty() {
            meta.sprite_id = payload.sprite_id.trim().to_string();
        }
        if meta.category.is_empty() && !payload.category.trim().is_empty() {
            meta.category = payload.category.trim().to_string();
        }
        if meta.view.is_empty() && !payload.view.trim().is_empty() {
            meta.view = payload.view.trim().to_string();
        }

        let action_id = action_id_for(&payload.action_key, &payload.action);
        let action_dir = obj_dir.join("actions").join(&action_id);
        fs::create_dir_all(&action_dir)
            .map_err(|e| format!("Failed to create action directory {}: {e}", action_dir.display()))?;

        let mut written: Vec<String> = Vec::new();
        if let Some(b64) = &payload.strip_png_b64 {
            fs::write(action_dir.join("strip.png"), decode_b64(b64, "strip_png_b64")?)
                .map_err(|e| format!("Failed to write strip.png: {e}"))?;
            written.push("strip.png".to_string());
        }
        if let Some(sheet) = &payload.sheet_json {
            let mut sheet = sheet.clone();
            if let Some(obj) = sheet.as_object_mut() {
                obj.remove("project_id");
                obj.insert("object".into(), json!(meta.name));
                obj.insert("action_id".into(), json!(action_id));
            }
            let body = serde_json::to_string_pretty(&sheet)
                .map_err(|e| format!("Failed to serialize sheet.json: {e}"))?;
            fs::write(action_dir.join("sheet.json"), format!("{body}\n"))
                .map_err(|e| format!("Failed to write sheet.json: {e}"))?;
            written.push("sheet.json".to_string());
        }
        if let Some(b64) = &payload.gif_b64 {
            fs::write(action_dir.join("preview.gif"), decode_b64(b64, "gif_b64")?)
                .map_err(|e| format!("Failed to write preview.gif: {e}"))?;
            written.push("preview.gif".to_string());
        }

        let saved_file = match payload.kind.as_str() {
            "strip" => "strip.png",
            "sheet" => "sheet.json",
            "gif" => "preview.gif",
            _ => "",
        }
        .to_string();

        let existing_idx = meta.actions.iter().position(|a| a.id == action_id);
        let existing = existing_idx.map(|i| meta.actions[i].clone());
        let mut files: Vec<String> = existing
            .as_ref()
            .map(|a| a.files.clone())
            .unwrap_or_default();
        for f in &written {
            if !files.contains(f) {
                files.push(f.clone());
            }
        }
        files.sort_by(|a, b| file_rank(a).cmp(&file_rank(b)).then(a.cmp(b)));

        let action_created = existing
            .as_ref()
            .map(|a| a.created_at.clone())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| now.clone());
        let action = ObjectAction {
            id: action_id.clone(),
            action: payload.action.clone(),
            action_key: payload.action_key.clone(),
            custom: payload.custom,
            frames: payload.frames,
            duration_ms: payload.duration_ms,
            frame_ms: payload.frame_ms,
            created_at: action_created,
            updated_at: now.clone(),
            files: files.clone(),
        };
        match existing_idx {
            Some(i) => meta.actions[i] = action,
            None => meta.actions.push(action),
        }
        meta.actions
            .sort_by(|a, b| b.updated_at.cmp(&a.updated_at).then(a.id.cmp(&b.id)));
        meta.updated_at = now;
        self.write_object(&obj_dir, &meta)?;

        let message = format!(
            "Saved to {} (updated {}/object.json)",
            action_dir.display(),
            meta.name
        );
        Ok(SaveExportResult {
            object_id: meta.name.clone(),
            action_id,
            dir: action_dir.to_string_lossy().to_string(),
            files,
            saved_file,
            message,
        })
    }

    fn write_object(&self, obj_dir: &Path, meta: &ObjectMeta) -> Result<(), String> {
        let body = serde_json::to_string_pretty(meta)
            .map_err(|e| format!("Failed to serialize object.json: {e}"))?;
        let path = obj_dir.join("object.json");
        let tmp = obj_dir.join("object.json.tmp");
        fs::write(&tmp, format!("{body}\n"))
            .map_err(|e| format!("Failed to write {}: {e}", tmp.display()))?;
        fs::rename(&tmp, &path).map_err(|e| format!("Failed to update {}: {e}", path.display()))?;
        Ok(())
    }

    fn read_object(&self, dir: &Path) -> Option<ObjectMeta> {
        let raw = fs::read_to_string(dir.join("object.json")).ok()?;
        serde_json::from_str::<ObjectMeta>(&raw).ok()
    }

    fn resolve_object(
        &self,
        sprite_id: &str,
        prompt: &str,
        source: Option<&[u8]>,
        now: &str,
    ) -> Result<(PathBuf, ObjectMeta), String> {
        let objects = self.objects_dir();
        let sprite_id = sprite_id.trim();
        if !sprite_id.is_empty() {
            if let Some(found) = self.find_object(&objects, |meta, _| meta.sprite_id == sprite_id) {
                return Ok(found);
            }
            // Adopt a legacy character (migrated without a sprite id) when the prompt and source match.
            if let Some(bytes) = source {
                let prompt = prompt.trim();
                if let Some(found) = self.find_object(&objects, |meta, dir| {
                    meta.sprite_id.is_empty()
                        && meta.prompt.trim() == prompt
                        && fs::read(dir.join("source.png")).ok().as_deref() == Some(bytes)
                }) {
                    return Ok(found);
                }
            }
        } else if let Some(bytes) = source {
            let prompt = prompt.trim();
            if let Some(found) = self.find_object(&objects, |meta, dir| {
                meta.prompt.trim() == prompt && fs::read(dir.join("source.png")).ok().as_deref() == Some(bytes)
            }) {
                return Ok(found);
            }
        }

        let mut seed = Vec::new();
        if !sprite_id.is_empty() {
            seed.extend_from_slice(sprite_id.as_bytes());
        } else {
            seed.extend_from_slice(prompt.trim().as_bytes());
            if let Some(bytes) = source {
                seed.extend_from_slice(bytes);
            }
        }
        let slug = slug_from_text(prompt, "character");
        let slug: String = slug.chars().take(40).collect();
        let base = format!("{slug}-{}", hash_hex(&seed, 6));
        let mut name = base.clone();
        let mut n = 2;
        while objects.join(&name).exists() {
            name = format!("{base}-{n}");
            n += 1;
        }
        let dir = objects.join(&name);
        fs::create_dir_all(dir.join("actions"))
            .map_err(|e| format!("Failed to create characters directory {}: {e}", dir.display()))?;
        let meta = ObjectMeta {
            id: name.clone(),
            name,
            prompt: prompt.trim().to_string(),
            sprite_id: sprite_id.to_string(),
            category: String::new(),
            view: String::new(),
            created_at: now.to_string(),
            updated_at: now.to_string(),
            actions: Vec::new(),
        };
        self.write_object(&dir, &meta)?;
        Ok((dir, meta))
    }

    fn find_object(
        &self,
        chars: &Path,
        pred: impl Fn(&ObjectMeta, &Path) -> bool,
    ) -> Option<(PathBuf, ObjectMeta)> {
        let rd = fs::read_dir(chars).ok()?;
        let mut dirs: Vec<PathBuf> = rd
            .flatten()
            .map(|e| e.path())
            .filter(|p| p.is_dir())
            .collect();
        dirs.sort();
        for dir in dirs {
            if let Some(meta) = self.read_object(&dir) {
                if pred(&meta, &dir) {
                    return Some((dir, meta));
                }
            }
        }
        None
    }

    /// Rename the previous `assets/characters/` layout to `assets/objects/` and
    /// `character.json` to `object.json`.
    fn migrate_objects_dir(&self) -> Result<(), String> {
        let assets = self.root.join("assets");
        let old = assets.join("characters");
        let new = assets.join("objects");
        if old.is_dir() {
            fs::create_dir_all(&new).map_err(|e| format!("Failed to create {}: {e}", new.display()))?;
            if let Ok(rd) = fs::read_dir(&old) {
                for entry in rd.flatten() {
                    let src = entry.path();
                    let dst = new.join(entry.file_name());
                    if src.is_dir() && !dst.exists() {
                        let _ = fs::rename(&src, &dst);
                    }
                }
            }
            let _ = fs::remove_dir(&old);
        }
        if let Ok(rd) = fs::read_dir(&new) {
            for entry in rd.flatten() {
                let dir = entry.path();
                if !dir.is_dir() {
                    continue;
                }
                let old_meta = dir.join("character.json");
                let new_meta = dir.join("object.json");
                if old_meta.is_file() && !new_meta.exists() {
                    let _ = fs::rename(&old_meta, &new_meta);
                }
            }
        }
        Ok(())
    }

    /// One-time import of the old `projects/<id>/` + `library.json` layout into
    /// `assets/objects/<object_name>/actions/<action_id>/`. Old folders are
    /// renamed to `*.migrated` so nothing is lost.
    fn migrate_legacy(&self) -> Result<(), String> {
        let legacy = self.root.join("projects");
        if !legacy.is_dir() {
            return Ok(());
        }
        let mut dirs: Vec<PathBuf> = fs::read_dir(&legacy)
            .map_err(|e| format!("Failed to read legacy projects directory {}: {e}", legacy.display()))?
            .flatten()
            .map(|e| e.path())
            .filter(|p| p.is_dir())
            .collect();
        dirs.sort();
        for proj_dir in dirs {
            let meta_path = proj_dir.join("project.json");
            let Ok(raw) = fs::read_to_string(&meta_path) else { continue };
            let Ok(v) = serde_json::from_str::<Value>(&raw) else { continue };
            let prompt = v["prompt"].as_str().unwrap_or("").to_string();
            let action = v["action"].as_str().unwrap_or("").to_string();
            let action_key = v["action_key"].as_str().unwrap_or("custom").to_string();
            let custom = v["custom"].as_bool().unwrap_or(false) || action_key == "custom";
            let created = v["created_at"].as_str().unwrap_or("").to_string();
            let created = if created.is_empty() {
                unix_millis().to_string()
            } else {
                created
            };
            let source = fs::read(proj_dir.join("source.png")).ok();
            let (obj_dir, mut meta) =
                self.resolve_object("", &prompt, source.as_deref(), &created)?;
            if let Some(bytes) = &source {
                let dst = obj_dir.join("source.png");
                if !dst.exists() {
                    let _ = fs::write(&dst, bytes);
                }
            }
            let action_id = action_id_for(&action_key, &action);
            let action_dir = obj_dir.join("actions").join(&action_id);
            fs::create_dir_all(&action_dir).map_err(|e| format!("Failed to migrate action directory: {e}"))?;
            let mut files = Vec::new();
            for name in ARTIFACT_ORDER {
                let src = proj_dir.join(name);
                if src.is_file() {
                    fs::copy(&src, action_dir.join(name))
                        .map_err(|e| format!("Failed to migrate {name}: {e}"))?;
                    files.push(name.to_string());
                }
            }
            files.sort_by(|a, b| file_rank(a).cmp(&file_rank(b)).then(a.cmp(b)));
            let frames = v["frames"].as_u64().unwrap_or(0) as u32;
            let duration_ms = v["duration_ms"].as_u64().unwrap_or(0) as u32;
            let frame_ms = v["frame_ms"].as_u64().unwrap_or(0) as u32;
            if let Some(i) = meta.actions.iter().position(|a| a.id == action_id) {
                for f in &files {
                    if !meta.actions[i].files.contains(f) {
                        meta.actions[i].files.push(f.clone());
                    }
                }
                if meta.actions[i].action.is_empty() {
                    meta.actions[i].action = action.clone();
                }
            } else {
                meta.actions.push(ObjectAction {
                    id: action_id,
                    action,
                    action_key,
                    custom,
                    frames,
                    duration_ms,
                    frame_ms,
                    created_at: created.clone(),
                    updated_at: created.clone(),
                    files,
                });
            }
            if meta.created_at.is_empty() {
                meta.created_at = created.clone();
            }
            if meta.updated_at < created {
                meta.updated_at = created.clone();
            }
            self.write_object(&obj_dir, &meta)?;
        }

        let backup = self.root.join("projects.migrated");
        if !backup.exists() {
            let _ = fs::rename(&legacy, &backup);
        }
        let legacy_lib = self.root.join("library.json");
        if legacy_lib.exists() {
            let backup_lib = self.root.join("library.json.migrated");
            if !backup_lib.exists() {
                let _ = fs::rename(&legacy_lib, &backup_lib);
            }
        }
        Ok(())
    }

    /// Remove a whole object asset directory (all actions, source and previews).
    pub fn rename_object(&self, object_id: &str, name: &str) -> Result<Vec<ObjectRow>, String> {
        let new_name = name.trim();
        if new_name.is_empty() {
            return Err("Name cannot be empty.".into());
        }
        if new_name.chars().count() > 80 {
            return Err("Name must be at most 80 characters.".into());
        }
        let objects = self.objects_dir();
        let found = self.find_object(&objects, |meta, dir| {
            meta.id == object_id
                || dir.file_name().and_then(|entry| entry.to_str()) == Some(object_id)
        });
        let Some((dir, mut meta)) = found else {
            return Err(format!("Object not found: {object_id}"));
        };
        meta.name = new_name.to_string();
        self.write_object(&dir, &meta)?;
        self.list_objects()
    }

    pub fn delete_object(&self, object_id: &str) -> Result<Vec<ObjectRow>, String> {
        let root = fs::canonicalize(self.objects_dir())
            .map_err(|e| format!("Failed to resolve objects directory: {e}"))?;
        let id = validate_component(object_id, "object name")?;
        let target = fs::canonicalize(root.join(id)).map_err(|e| format!("Object does not exist: {e}"))?;
        if !target.starts_with(&root) || target == root {
            return Err("Only objects under ~/.pixtorm/assets/objects/ can be cleared.".into());
        }
        fs::remove_dir_all(&target).map_err(|e| format!("Failed to clear object {id}: {e}"))?;
        self.list_objects()
    }

    /// Remove one action from an object. Removes the object itself when no actions remain.
    pub fn delete_action(&self, object_id: &str, action_id: &str) -> Result<Vec<ObjectRow>, String> {
        let root = fs::canonicalize(self.objects_dir())
            .map_err(|e| format!("Failed to resolve objects directory: {e}"))?;
        let id = validate_component(object_id, "object name")?;
        let action = validate_component(action_id, "action name")?;
        let obj_dir = fs::canonicalize(root.join(id)).map_err(|e| format!("Object does not exist: {e}"))?;
        if !obj_dir.starts_with(&root) {
            return Err("Only objects under ~/.pixtorm/assets/objects/ can be modified.".into());
        }
        let action_dir = obj_dir.join("actions").join(action);
        if !action_dir.is_dir() {
            return Err(format!("Action does not exist: {action}"));
        }
        fs::remove_dir_all(&action_dir).map_err(|e| format!("Failed to clear action {action}: {e}"))?;
        let mut meta = self.read_object(&obj_dir).unwrap_or_default();
        meta.actions.retain(|a| a.id != action);
        if meta.actions.is_empty() {
            fs::remove_dir_all(&obj_dir).map_err(|e| format!("Failed to remove empty object {id}: {e}"))?;
        } else {
            meta.updated_at = now_stamp();
            self.write_object(&obj_dir, &meta)?;
        }
        self.list_objects()
    }

    /// Read a preview asset (preview.gif / strip.png / source.png) for an object action,
    /// returned as base64. Restricted to files inside `assets/objects/`.
    pub fn read_object_asset(
        &self,
        object_id: &str,
        action_id: &str,
        file: &str,
    ) -> Result<String, String> {
        if !matches!(file, "preview.gif" | "strip.png" | "source.png") {
            return Err("Unsupported preview file type.".into());
        }
        let objects_root = fs::canonicalize(self.objects_dir())
            .map_err(|e| format!("Failed to resolve objects directory: {e}"))?;
        let obj_id = validate_component(object_id, "object name")?;
        let path = if file == "source.png" {
            objects_root.join(obj_id).join("source.png")
        } else {
            let action_id = validate_component(action_id, "action name")?;
            objects_root.join(obj_id).join("actions").join(action_id).join(file)
        };
        let target = fs::canonicalize(&path).map_err(|e| format!("Preview file does not exist: {e}"))?;
        if !target.starts_with(&objects_root) {
            return Err("Only files under ~/.pixtorm/assets/objects/ can be read.".into());
        }
        let bytes = fs::read(&target).map_err(|e| format!("Failed to read preview file: {e}"))?;
        Ok(base64::engine::general_purpose::STANDARD.encode(bytes))
    }

    /// Open the given path in the OS file manager. Restricted to paths under
    /// `~/.pixtorm/` so the WebView cannot ask Rust to open arbitrary files.
    pub fn reveal(&self, path: &str) -> Result<bool, String> {
        let root = fs::canonicalize(&self.root)
            .map_err(|e| format!("Failed to resolve storage root: {e}"))?;
        let target = fs::canonicalize(path).map_err(|e| format!("Path does not exist: {e}"))?;
        if !target.starts_with(&root) {
            return Err("Only folders under ~/.pixtorm/ can be opened.".into());
        }
        let mut command = if cfg!(target_os = "macos") {
            let mut c = std::process::Command::new("open");
            c.arg(&target);
            c
        } else if cfg!(target_os = "windows") {
            let mut c = std::process::Command::new("explorer");
            c.arg(&target);
            c
        } else {
            let mut c = std::process::Command::new("xdg-open");
            c.arg(&target);
            c
        };
        command
            .spawn()
            .map_err(|e| format!("Failed to open file manager: {e}"))?;
        Ok(true)
    }
}

fn action_id_for(action_key: &str, action: &str) -> String {
    let key = sanitize_id(action_key);
    if key.is_empty() || key.eq_ignore_ascii_case("custom") {
        let slug = slug_from_text(action, "action");
        let slug: String = slug.chars().take(32).collect();
        format!("custom-{slug}-{}", hash_hex(action.as_bytes(), 4))
    } else {
        key
    }
}

fn slug_from_text(text: &str, fallback: &str) -> String {
    let mut words: Vec<String> = Vec::new();
    let mut current = String::new();
    for ch in text.chars() {
        if ch.is_ascii_alphanumeric() {
            current.push(ch.to_ascii_lowercase());
        } else if !current.is_empty() {
            words.push(std::mem::take(&mut current));
            if words.len() >= 4 {
                break;
            }
        }
    }
    if words.len() < 4 && !current.is_empty() {
        words.push(current);
    }
    if words.is_empty() {
        fallback.to_string()
    } else {
        words.join("-")
    }
}

fn hash_hex(bytes: &[u8], len: usize) -> String {
    let mut hash: u32 = 2166136261;
    for b in bytes {
        hash ^= *b as u32;
        hash = hash.wrapping_mul(16777619);
    }
    let full = format!("{hash:08x}");
    full.chars().take(len).collect()
}

fn validate_component<'a>(raw: &'a str, label: &str) -> Result<&'a str, String> {
    let trimmed = raw.trim();
    if trimmed.is_empty()
        || trimmed == "."
        || trimmed == ".."
        || !trimmed
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_')
    {
        return Err(format!("Invalid {label}."));
    }
    Ok(trimmed)
}

fn sanitize_id(raw: &str) -> String {
    let cleaned: String = raw
        .chars()
        .filter(|c| c.is_ascii_alphanumeric() || *c == '-' || *c == '_')
        .take(80)
        .collect();
    cleaned.trim_matches('-').to_string()
}

fn now_stamp() -> String {
    unix_millis().to_string()
}

fn unix_millis() -> u128 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis())
        .unwrap_or(0)
}

fn decode_b64(input: &str, field: &str) -> Result<Vec<u8>, String> {
    base64::engine::general_purpose::STANDARD
        .decode(input)
        .map_err(|e| format!("{field} is not valid base64: {e}"))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn temp_storage(name: &str) -> Storage {
        let root = std::env::temp_dir().join(format!("pixtorm-test-{}-{}", name, unix_millis()));
        let _ = fs::remove_dir_all(&root);
        Storage::with_root(root).expect("temp storage")
    }

    fn b64(bytes: &[u8]) -> String {
        base64::engine::general_purpose::STANDARD.encode(bytes)
    }

    fn payload(sprite_id: &str, action_key: &str, action: &str, kind: &str) -> SaveExportPayload {
        SaveExportPayload {
            created_at: "2026-12-25T04:00:00.000Z".into(),
            kind: kind.into(),
            sprite_id: sprite_id.into(),
            object_id: String::new(),
            category: String::new(),
            view: String::new(),
            prompt: "a small knight in red armor".into(),
            action: action.into(),
            action_key: action_key.into(),
            frames: 10,
            duration_ms: 700,
            frame_ms: 70,
            custom: action_key == "custom",
            source_png_b64: Some(b64(b"source-bytes")),
            strip_png_b64: Some(b64(b"strip-bytes")),
            gif_b64: None,
            sheet_json: None,
        }
    }

    #[test]
    fn init_creates_object_asset_dirs() {
        let storage = temp_storage("init");
        assert!(storage.root.join("models").is_dir());
        assert!(storage.root.join("cache").is_dir());
        assert!(storage.root.join("assets/objects").is_dir());
        assert!(storage.list_objects().unwrap().is_empty());
        assert_eq!(storage.paths().objects, storage.objects_dir().to_string_lossy());
    }

    #[test]
    fn groups_actions_by_sprite_object() {
        let storage = temp_storage("characters");
        let first = storage.save_export(payload("sprite-abc-00", "run", "run", "strip")).unwrap();
        let second = storage.save_export(SaveExportPayload {
            sheet_json: Some(json!({"format": "pixtorm-sheet/v1", "frames": 10})),
            ..payload("sprite-abc-00", "dodge", "dodge", "sheet")
        }).unwrap();
        assert_eq!(first.object_id, second.object_id);
        assert_eq!(first.action_id, "run");
        assert_eq!(second.action_id, "dodge");
        assert_ne!(first.dir, second.dir);

        let obj_dir = PathBuf::from(&first.dir).parent().unwrap().parent().unwrap().to_path_buf();
        assert!(obj_dir.join("source.png").is_file());
        assert!(obj_dir.join("object.json").is_file());
        assert!(obj_dir.join("actions/run/strip.png").is_file());
        assert!(obj_dir.join("actions/dodge/sheet.json").is_file());
        let sheet = fs::read_to_string(obj_dir.join("actions/dodge/sheet.json")).unwrap();
        assert!(sheet.contains("\"object\""));
        assert!(!sheet.contains("project_id"));

        let rows = storage.list_objects().unwrap();
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0].meta.actions.len(), 2);
        assert_eq!(rows[0].meta.sprite_id, "sprite-abc-00");
        assert!(rows[0].thumb_b64.is_some());

        // re-exporting the same action merges files
        let again = storage.save_export(SaveExportPayload {
            gif_b64: Some(b64(b"gif-bytes")),
            ..payload("sprite-abc-00", "run", "run", "gif")
        }).unwrap();
        assert_eq!(again.files, vec!["strip.png", "preview.gif"]);
        assert!(PathBuf::from(&again.dir).join("preview.gif").is_file());
        let rows = storage.list_objects().unwrap();
        assert_eq!(rows[0].meta.actions.len(), 2);
    }

    #[test]
    fn rename_updates_display_name_only() {
        let storage = temp_storage("rename");
        let saved = storage.save_export(payload("sprite-ren-00", "idle", "idle", "library")).unwrap();
        let object_id = saved.object_id.clone();
        let rows = storage.rename_object(&object_id, "  Snowball  ").unwrap();
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0].meta.id, object_id);
        assert_eq!(rows[0].meta.name, "Snowball");
        let obj_dir = PathBuf::from(&saved.dir).parent().unwrap().parent().unwrap().to_path_buf();
        assert!(obj_dir.is_dir());
        assert!(storage.rename_object(&object_id, "   ").is_err());
        assert!(storage.rename_object("missing-object", "Nope").is_err());
    }

    #[test]
    fn saves_new_action_to_existing_object_via_object_id() {
        let storage = temp_storage("attach-object");
        let first = storage.save_export(SaveExportPayload {
            category: "character".into(),
            view: "side".into(),
            ..payload("sprite-orig-00", "idle", "idle", "library")
        }).unwrap();
        let object_id = first.object_id.clone();
        let rows = storage.list_objects().unwrap();
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0].meta.category, "character");
        assert_eq!(rows[0].meta.view, "side");

        let second = storage.save_export(SaveExportPayload {
            sprite_id: "library-new-id".into(),
            prompt: "edited prompt, side view".into(),
            object_id: object_id.clone(),
            ..payload("ignored", "walk", "walk", "library")
        }).unwrap();
        assert_eq!(second.object_id, object_id);
        let rows = storage.list_objects().unwrap();
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0].meta.actions.len(), 2);
        assert_eq!(rows[0].meta.sprite_id, "sprite-orig-00");
        assert_eq!(rows[0].meta.category, "character");
        assert_eq!(rows[0].meta.view, "side");
    }

    #[test]
    fn different_sprites_become_different_objects() {
        let storage = temp_storage("two-chars");
        let a = storage.save_export(payload("sprite-aaa-00", "run", "run", "strip")).unwrap();
        let b = storage.save_export(payload("sprite-bbb-00", "run", "run", "strip")).unwrap();
        assert_ne!(a.object_id, b.object_id);
        assert_eq!(storage.list_objects().unwrap().len(), 2);
    }

    #[test]
    fn custom_action_gets_stable_folder() {
        let storage = temp_storage("custom-action");
        let a = storage.save_export(payload("sprite-x-00", "custom", "spin kick", "strip")).unwrap();
        let b = storage.save_export(payload("sprite-x-00", "custom", "spin kick", "sheet")).unwrap();
        let c = storage.save_export(payload("sprite-x-00", "custom", "wave", "strip")).unwrap();
        assert_eq!(a.action_id, b.action_id);
        assert_ne!(a.action_id, c.action_id);
        assert!(a.action_id.starts_with("custom-spin-kick-"));
    }

    #[test]
    fn migrates_legacy_projects_into_objects() {
        let storage = temp_storage("migrate");
        let legacy_dir = storage.root.join("projects/20261225-120000-sprite-run");
        fs::create_dir_all(&legacy_dir).unwrap();
        fs::write(legacy_dir.join("source.png"), b"source-bytes").unwrap();
        fs::write(legacy_dir.join("strip.png"), b"strip-bytes").unwrap();
        fs::write(
            legacy_dir.join("project.json"),
            serde_json::to_string(&json!({
                "prompt": "a small knight in red armor",
                "action": "run",
                "action_key": "run",
                "created_at": "2026-12-25T04:00:00.000Z",
                "frames": 10,
                "duration_ms": 700,
                "frame_ms": 70,
                "custom": false
            })).unwrap(),
        ).unwrap();
        fs::write(storage.root.join("library.json"), "[]").unwrap();

        // Re-init triggers the one-time migration.
        let storage = Storage::with_root(storage.root.clone()).unwrap();
        let rows = storage.list_objects().unwrap();
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0].meta.actions.len(), 1);
        assert_eq!(rows[0].meta.actions[0].id, "run");
        assert!(PathBuf::from(&rows[0].dir).join("actions/run/strip.png").is_file());
        assert!(storage.root.join("projects.migrated").is_dir());
        assert!(storage.root.join("library.json.migrated").is_file());
    }

    #[test]
    fn migrates_characters_layout_to_objects() {
        let storage = temp_storage("objects-dir");
        let old_dir = storage.root.join("assets/characters/foo-123456");
        fs::create_dir_all(old_dir.join("actions/run")).unwrap();
        fs::write(old_dir.join("source.png"), b"source").unwrap();
        fs::write(old_dir.join("actions/run/strip.png"), b"strip").unwrap();
        fs::write(
            old_dir.join("character.json"),
            serde_json::to_string(&json!({
                "id": "foo-123456",
                "name": "foo-123456",
                "prompt": "a small rock",
                "spriteId": "sprite-1",
                "createdAt": "2026-12-25T04:00:00.000Z",
                "updatedAt": "2026-12-25T04:00:00.000Z",
                "actions": [{
                    "id": "run", "action": "run", "actionKey": "run", "custom": false,
                    "frames": 5, "durationMs": 350, "frameMs": 70,
                    "createdAt": "2026-12-25T04:00:00.000Z", "updatedAt": "2026-12-25T04:00:00.000Z",
                    "files": ["strip.png"]
                }]
            })).unwrap(),
        ).unwrap();

        let storage = Storage::with_root(storage.root.clone()).unwrap();
        assert!(!storage.root.join("assets/characters").exists());
        assert!(storage.root.join("assets/objects/foo-123456/object.json").is_file());
        let rows = storage.list_objects().unwrap();
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0].meta.actions[0].id, "run");
        assert!(storage.read_object_asset("foo-123456", "run", "strip.png").is_ok());
    }

    #[test]
    fn deletes_objects_and_actions() {
        let storage = temp_storage("delete");
        let a = storage.save_export(payload("sprite-del-00", "run", "run", "strip")).unwrap();
        let b = storage.save_export(payload("sprite-del-00", "jump", "jump", "strip")).unwrap();
        let obj_id = a.object_id.clone();
        let rows = storage.delete_action(&obj_id, "run").unwrap();
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0].meta.actions.len(), 1);
        assert_eq!(rows[0].meta.actions[0].id, "jump");
        assert!(!PathBuf::from(&a.dir).exists());
        let rows = storage.delete_action(&obj_id, "jump").unwrap();
        assert!(rows.is_empty());
        assert!(!PathBuf::from(&b.dir).parent().unwrap().parent().unwrap().exists());

        let c = storage.save_export(payload("sprite-del-01", "run", "run", "strip")).unwrap();
        let rows = storage.delete_object(&c.object_id).unwrap();
        assert!(rows.is_empty());
        assert!(storage.delete_object("../evil").is_err());
        assert!(storage.delete_action(&c.object_id, "run").is_err());
    }

    #[test]
    fn reads_object_assets_only_from_object_dirs() {
        let storage = temp_storage("asset");
        let saved = storage.save_export(payload("sprite-asset-00", "run", "run", "strip")).unwrap();
        let char_id = saved.object_id.clone();
        let b64_data = storage.read_object_asset(&char_id, "run", "strip.png").unwrap();
        assert_eq!(b64_data, b64(b"strip-bytes"));
        assert!(storage.read_object_asset(&char_id, "../run", "strip.png").is_err());
        assert!(storage.read_object_asset("../evil", "run", "strip.png").is_err());
        assert!(storage.read_object_asset(&char_id, "run", "sheet.json").is_err());
        assert!(storage.read_object_asset(&char_id, "missing", "strip.png").is_err());
    }

    #[test]
    fn reveal_rejects_paths_outside_root() {
        let storage = temp_storage("reveal");
        let outside = std::env::temp_dir();
        let err = storage.reveal(&outside.to_string_lossy()).unwrap_err();
        assert!(err.contains("~/.pixtorm"), "unexpected error: {err}");
    }

    #[test]
    fn migrates_legacy_root_dir() {
        let home = std::env::temp_dir().join(format!("pixtorm-root-{}", unix_millis()));
        let legacy = home.join(LEGACY_ROOT_DIR_NAME);
        fs::create_dir_all(legacy.join("models")).unwrap();
        fs::write(legacy.join("marker.txt"), b"moved").unwrap();
        let root = migrate_legacy_root(&home);
        assert_eq!(root, home.join(ROOT_DIR_NAME));
        assert!(root.join("marker.txt").is_file());
        assert!(!legacy.exists());
        let _ = fs::remove_dir_all(&home);
    }
}
