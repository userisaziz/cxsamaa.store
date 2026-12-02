//! Samaa admin desktop shell.
//!
//! The UI is a thin client over the FastAPI admin endpoints (decision D21).
//! No business logic lives here. The shell only hosts the web UI.

#[tauri::command]
fn app_version() -> &'static str {
    env!("CARGO_PKG_VERSION")
}

pub fn run() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![app_version])
        .run(tauri::generate_context!())
        .expect("error while running Samaa Admin");
}
