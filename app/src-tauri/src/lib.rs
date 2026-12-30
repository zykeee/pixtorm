mod commands;
mod engine;
mod models;
mod storage;

use std::sync::Arc;

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let storage = storage::Storage::init().expect("failed to initialize ~/.pixtorm storage");
    let _ = models::ensure_models(&storage);
    let engine: Arc<dyn engine::EngineClient> = Arc::new(engine::worker::StdioWorkerClient::new());

    tauri::Builder::default()
        .manage(commands::AppState { storage, engine })
        .invoke_handler(tauri::generate_handler![
            commands::storage_paths,
            commands::list_objects,
            commands::rename_object,
            commands::delete_object,
            commands::delete_action,
            commands::save_export,
            commands::save_pack,
            commands::list_packs,
            commands::update_object_source,
            commands::reveal_path,
            commands::read_object_asset,
            commands::list_models,
            commands::download_model,
            commands::activate_model,
            commands::delete_model,
            commands::set_window_title,
            commands::engine_status,
            commands::engine_call,
            commands::engine_cancel,
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
