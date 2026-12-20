//! The few things that differ between Windows and macOS.

#[cfg(target_os = "macos")]
#[path = "macos.rs"]
mod imp;
#[cfg(windows)]
#[path = "windows.rs"]
mod imp;

pub use imp::*;

/// The window or app the user is working in.
#[derive(Clone, Debug)]
pub struct Front {
    /// Window handle on Windows, process id on macOS.
    pub id: isize,
    pub app: String,
    /// Windows silently ignores keys sent to programs running as administrator.
    pub blocked: bool,
    /// One of NotchType's own windows, which it never types into.
    pub own: bool,
}
