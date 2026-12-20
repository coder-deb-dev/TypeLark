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

impl Front {
    /// NotchType never types into its own windows, except the practice box in
    /// the welcome guide, and only when the user pressed the practice button.
    pub fn accepts_typing(&self, is_notch: bool, practice: bool) -> bool {
        !self.own || (practice && !is_notch)
    }
}

#[cfg(test)]
mod tests {
    use super::Front;

    #[test]
    fn own_windows_are_only_typed_into_for_practice() {
        let window = |own| Front { id: 1, app: "notchtype".into(), blocked: false, own };
        assert!(window(false).accepts_typing(false, false));
        assert!(!window(true).accepts_typing(false, false));
        assert!(window(true).accepts_typing(false, true));
        assert!(!window(true).accepts_typing(true, true));
    }
}
