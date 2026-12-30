use std::sync::Arc;

use serde_json::{json, Value};
use tauri::{AppHandle, Emitter, Manager, State};

use crate::engine::{EngineClient, EngineEvent, EngineStatus};
use crate::models::{self, ModelCategory};
use crate::storage::{
    ObjectRow, PackRow, SaveExportPayload, SaveExportResult, SavePackPayload, SavePackResult,
    Storage, StoragePaths, UpdateObjectSourcePayload,
};

pub struct AppState {
    pub storage: Storage,
    pub engine: Arc<dyn EngineClient>,
}

#[tauri::command]
pub fn storage_paths(state: State<'_, AppState>) -> StoragePaths {
    state.storage.paths()
}

#[tauri::command]
pub fn list_objects(state: State<'_, AppState>) -> Result<Vec<ObjectRow>, String> {
    state.storage.list_objects()
}

#[tauri::command]
pub fn rename_object(
    state: State<'_, AppState>,
    object_id: String,
    name: String,
) -> Result<Vec<ObjectRow>, String> {
    state.storage.rename_object(&object_id, &name)
}

#[tauri::command]
pub fn delete_object(state: State<'_, AppState>, object_id: String) -> Result<Vec<ObjectRow>, String> {
    state.storage.delete_object(&object_id)
}

#[tauri::command]
pub fn delete_action(
    state: State<'_, AppState>,
    object_id: String,
    action_id: String,
) -> Result<Vec<ObjectRow>, String> {
    state.storage.delete_action(&object_id, &action_id)
}

#[tauri::command]
pub fn list_models(state: State<'_, AppState>) -> Vec<ModelCategory> {
    models::list_models(&state.storage)
}

#[tauri::command]
pub async fn download_model(
    app: AppHandle,
    state: State<'_, AppState>,
    category: String,
    id: String,
) -> Result<Vec<ModelCategory>, String> {
    let storage = state.storage.clone();
    tauri::async_runtime::spawn_blocking(move || {
        let emit_app = app.clone();
        let emit_category = category.clone();
        let emit_id = id.clone();
        models::download_model_with_progress(&storage, &category, &id, &mut |percent| {
            let _ = emit_app.emit(
                "model://progress",
                json!({ "category": emit_category, "id": emit_id, "percent": percent }),
            );
        })
    })
    .await
    .map_err(|e| format!("model task failed: {e}"))?
}

#[tauri::command]
pub fn delete_model(
    state: State<'_, AppState>,
    category: String,
    id: String,
) -> Result<Vec<ModelCategory>, String> {
    models::delete_model(&state.storage, &category, &id)
}

#[tauri::command]
pub fn activate_model(
    state: State<'_, AppState>,
    category: String,
    id: String,
) -> Result<Vec<ModelCategory>, String> {
    models::activate_model(&state.storage, &category, &id)
}

#[tauri::command]
pub fn save_export(
    state: State<'_, AppState>,
    payload: SaveExportPayload,
) -> Result<SaveExportResult, String> {
    state.storage.save_export(payload)
}

#[tauri::command]
pub fn save_pack(
    state: State<'_, AppState>,
    payload: SavePackPayload,
) -> Result<SavePackResult, String> {
    state.storage.save_pack(payload)
}

#[tauri::command]
pub fn list_packs(state: State<'_, AppState>) -> Result<Vec<PackRow>, String> {
    state.storage.list_packs()
}

#[tauri::command]
pub fn update_object_source(
    state: State<'_, AppState>,
    payload: UpdateObjectSourcePayload,
) -> Result<Vec<ObjectRow>, String> {
    state.storage.update_object_source(payload)
}

#[tauri::command]
pub fn reveal_path(state: State<'_, AppState>, path: String) -> Result<bool, String> {
    state.storage.reveal(&path)
}

#[tauri::command]
pub fn read_object_asset(
    state: State<'_, AppState>,
    object_id: String,
    action_id: String,
    file: String,
) -> Result<String, String> {
    state
        .storage
        .read_object_asset(&object_id, &action_id, &file)
}

#[tauri::command]
pub fn set_window_title(app: AppHandle, title: String) -> Result<(), String> {
    let window = app
        .get_webview_window("main")
        .ok_or_else(|| "main window not found".to_string())?;
    window.set_title(&title).map_err(|e| e.to_string())
}

#[tauri::command]
pub fn engine_status(state: State<'_, AppState>) -> EngineStatus {
    state.engine.status()
}

#[tauri::command]
pub async fn engine_call(
    app: AppHandle,
    state: State<'_, AppState>,
    method: String,
    params: Value,
) -> Result<Value, String> {
    let engine = state.engine.clone();
    tauri::async_runtime::spawn_blocking(move || {
        let emit = move |event: EngineEvent| {
            let _ = app.emit("engine://event", &event);
        };
        engine
            .call(&method, params, &emit)
            .map_err(|e| e.message)
    })
    .await
    .map_err(|e| format!("engine task failed: {e}"))?
}

#[tauri::command]
pub fn engine_cancel(state: State<'_, AppState>, job_id: String) -> bool {
    state.engine.cancel(&job_id)
}
