// Don't open a console window next to the app.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod app;
mod platform;

slint::include_modules!();

fn main() -> Result<(), slint::PlatformError> {
    let dir = notchtype::config::data_dir();
    let _ = std::fs::create_dir_all(&dir);
    // Holding this lock means "already running". Windows and macOS release it
    // by themselves if the app crashes.
    let lock = std::fs::File::create(dir.join("running.lock"));
    if let Ok(file) = &lock {
        if matches!(file.try_lock(), Err(std::fs::TryLockError::WouldBlock)) {
            platform::show_running_copy();
            return Ok(());
        }
    }
    app::start(dir)?;
    slint::run_event_loop_until_quit()?;
    app::shut_down();
    Ok(())
}
