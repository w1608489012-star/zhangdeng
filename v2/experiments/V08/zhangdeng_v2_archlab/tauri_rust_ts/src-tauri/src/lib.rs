// The command returns only bundled synthetic data. No host file operations.
#[tauri::command]
fn fixture() -> &'static str {
    include_str!("../../../common/fixture.json")
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![fixture])
        .run(tauri::generate_context!())
        .expect("Tauri archlab could not start");
}
