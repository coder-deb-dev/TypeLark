use super::Front;
use notchtype::config::app_key;
use notchtype::plan::Key;
use notchtype::typer::Keyboard;
use objc2::MainThreadMarker;
use objc2_app_kit::{NSApplicationActivationOptions, NSApplicationActivationPolicy, NSRunningApplication, NSScreen, NSWorkspace};
use std::ffi::c_void;

pub const TOP_INSET: f32 = 0.0;
pub const SEE_THROUGH: bool = true;

const SHIFT: u64 = 0x2_0000;
const HELD: u64 = SHIFT | 0x4_0000 | 0x8_0000 | 0x10_0000;

#[link(name = "ApplicationServices", kind = "framework")]
unsafe extern "C" {
    fn CGEventCreateKeyboardEvent(source: *const c_void, key: u16, down: bool) -> *mut c_void;
    fn CGEventKeyboardSetUnicodeString(event: *mut c_void, len: usize, text: *const u16);
    fn CGEventSetFlags(event: *mut c_void, flags: u64);
    fn CGEventPost(tap: u32, event: *mut c_void);
    fn CGEventSourceFlagsState(state: i32) -> u64;
    fn CGRequestPostEventAccess() -> bool;
    fn AXIsProcessTrusted() -> bool;
}

#[link(name = "CoreFoundation", kind = "framework")]
unsafe extern "C" {
    fn CFRelease(object: *const c_void);
}

pub fn front() -> Option<Front> {
    let app = NSWorkspace::sharedWorkspace().frontmostApplication()?;
    let name = app.localizedName().map(|n| n.to_string()).unwrap_or_default();
    let pid = app.processIdentifier();
    Some(Front { id: pid as isize, app: app_key(&name), blocked: false, own: pid as u32 == std::process::id() })
}

pub fn open_apps() -> Vec<String> {
    let mut names: Vec<String> = NSWorkspace::sharedWorkspace()
        .runningApplications()
        .iter()
        .filter(|a| a.activationPolicy() == NSApplicationActivationPolicy::Regular)
        .filter(|a| a.processIdentifier() as u32 != std::process::id())
        .filter_map(|a| a.localizedName().map(|n| app_key(&n.to_string())))
        .collect();
    names.sort();
    names.dedup();
    names
}

/// On macOS a window is never compared by itself, only by its app.
pub fn window_id(_window: &slint::Window) -> Option<isize> {
    Some(0)
}

pub fn style_notch(_id: isize) {}

pub fn set_passive(_id: isize, _passive: bool) {}

pub fn ignore_raw_input() {}

/// Brings an app to the front. Zero, the notch's own id, means this app.
pub fn focus(id: isize) {
    let pid = if id == 0 { std::process::id() as i32 } else { id as i32 };
    if let Some(app) = NSRunningApplication::runningApplicationWithProcessIdentifier(pid) {
        app.activateWithOptions(NSApplicationActivationOptions::empty());
    }
}

/// Left edge, top edge (just under the menu bar) and width of the main screen, in pixels.
pub fn screen(scale: f32) -> (f32, f32, f32) {
    let Some(main) = MainThreadMarker::new().and_then(NSScreen::mainScreen) else { return (0.0, 0.0, 1280.0 * scale) };
    let (all, usable) = (main.frame(), main.visibleFrame());
    let menu_bar = all.origin.y + all.size.height - usable.origin.y - usable.size.height;
    (0.0, menu_bar as f32 * scale, all.size.width as f32 * scale)
}

pub fn place(window: &slint::Window, _id: isize, x: f32, y: f32, w: f32, h: f32) {
    window.set_size(slint::PhysicalSize::new(w as u32, h as u32));
    window.set_position(slint::PhysicalPosition::new(x as i32, y as i32));
}

/// macOS brings a running app forward by itself.
pub fn show_running_copy() {}

/// True once the user has turned on Accessibility for NotchType.
pub fn can_type() -> bool {
    unsafe { AXIsProcessTrusted() }
}

/// Shows Apple's own prompt and opens the right page of System Settings.
/// Returns false if the page could not be opened.
pub fn ask_permission() -> bool {
    unsafe { CGRequestPostEventAccess() };
    let page = "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility";
    open(page.as_ref())
}

/// Returns false if the folder could not be opened.
pub fn open_folder(path: &std::path::Path) -> bool {
    open(path.as_ref())
}

fn open(what: &std::ffi::OsStr) -> bool {
    std::process::Command::new("open").arg(what).status().is_ok_and(|s| s.success())
}

/// A copy run from the dmg, or from a hidden folder macOS moved it to, can't
/// keep its Accessibility permission.
pub fn location_problem() -> Option<&'static str> {
    let path = std::env::current_exe().ok()?;
    is_temporary_copy(&path.to_string_lossy()).then_some("Move NotchType into Applications, then open it there")
}

fn is_temporary_copy(path: &str) -> bool {
    path.contains("/AppTranslocation/") || path.starts_with("/Volumes/NotchType")
}

/// Why typing is paused, when it isn't simply because another app is in front.
pub fn why_paused(target: isize) -> Option<&'static str> {
    let flags = unsafe { CGEventSourceFlagsState(1) };
    pause_reason(can_type(), flags, front().is_some_and(|f| f.id == target))
}

fn pause_reason(trusted: bool, flags: u64, in_front: bool) -> Option<&'static str> {
    if !trusted {
        Some("Paused. Turn on Accessibility for NotchType to continue")
    } else if in_front && keys_held(flags) {
        Some("Paused. Let go of Shift, Control, Option and Command")
    } else {
        None
    }
}

fn keys_held(flags: u64) -> bool {
    flags & HELD != 0
}

fn may_press(trusted: bool, flags: u64, in_front: bool) -> bool {
    trusted && !keys_held(flags) && in_front
}

/// Virtual machines only see real keys, so characters without one can get lost.
pub fn typing_note(text: &str, vm_keys: bool) -> Option<String> {
    let lost = text.chars().filter(|c| *c != '\n' && us_key(*c).is_none()).count();
    (vm_keys && lost > 0).then(|| format!("Done. Check the text: {lost} of its characters aren't on a US keyboard"))
}

pub struct SystemKeyboard {
    target: isize,
    hardware: bool,
}

/// Hardware key and Shift state for a character on a US keyboard.
fn us_key(c: char) -> Option<(u16, bool)> {
    const PLAIN: &str = "asdfhgzxcv\0bqweryt123465=97-80]ou[ip\0lj'k;\\,/nm.\0 `";
    const SHIFTED: &str = "ASDFHGZXCV\0BQWERYT!@#$^%+(&_*)}OU{IP\0LJ\"K:|<?NM>\0\0~";
    let find = |row: &str| row.chars().position(|k| k == c && c != '\0').map(|i| i as u16);
    find(PLAIN).map(|k| (k, false)).or_else(|| find(SHIFTED).map(|k| (k, true)))
}

impl SystemKeyboard {
    pub fn new(target: isize, hardware: bool) -> Self {
        Self { target, hardware }
    }

    fn tap(&self, code: u16, flags: u64, text: Option<char>) -> Result<(), String> {
        for down in [true, false] {
            unsafe {
                let event = CGEventCreateKeyboardEvent(std::ptr::null(), code, down);
                if event.is_null() {
                    return Err("macOS refused to create a key press.".into());
                }
                if let Some(c) = text {
                    let mut units = [0u16; 2];
                    let units = c.encode_utf16(&mut units);
                    CGEventKeyboardSetUnicodeString(event, units.len(), units.as_ptr());
                }
                CGEventSetFlags(event, flags);
                CGEventPost(0, event);
                CFRelease(event);
            }
        }
        Ok(())
    }
}

impl Keyboard for SystemKeyboard {
    fn press(&mut self, key: Key) -> Result<(), String> {
        const RETURN: u16 = 36;
        const BACKSPACE: u16 = 51;
        const LEFT: u16 = 123;
        const COMMAND: u64 = 0x10_0000;
        match key {
            Key::Enter => self.tap(RETURN, 0, None),
            Key::Backspace => self.tap(BACKSPACE, 0, None),
            Key::Char(c) => match us_key(c).filter(|_| self.hardware) {
                Some((code, shift)) => self.tap(code, if shift { SHIFT } else { 0 }, None),
                None => self.tap(0, 0, Some(c)),
            },
            // The space guarantees there is something to select (see the Windows version).
            Key::ClearIndent => {
                self.tap(49, 0, None)?;
                self.tap(LEFT, SHIFT | COMMAND, None)?;
                self.tap(BACKSPACE, 0, None)
            }
        }
    }

    fn ready(&mut self) -> bool {
        let flags = unsafe { CGEventSourceFlagsState(1) };
        may_press(can_type(), flags, front().is_some_and(|f| f.id == self.target))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use notchtype::config::Config;

    #[test]
    fn us_keys_match_apple_key_codes() {
        for (c, code, shift) in
            [('a', 0, false), ('b', 11, false), ('1', 18, false), ('L', 37, true), ('?', 44, true), (' ', 49, false), ('~', 50, true)]
        {
            assert_eq!(us_key(c), Some((code, shift)), "{c}");
        }
        assert_eq!(us_key('é'), None);
    }

    #[test]
    fn every_printable_us_character_has_its_own_key() {
        let all: Vec<_> = (' '..='~').map(|c| us_key(c).unwrap_or_else(|| panic!("no key for {c:?}"))).collect();
        let different: std::collections::HashSet<_> = all.iter().collect();
        assert_eq!(different.len(), all.len());
        // The gaps in Apple's key table must never match a character.
        assert_eq!(us_key('\0'), None);
    }

    #[test]
    fn shifted_letters_use_the_same_key_as_small_ones() {
        for c in 'a'..='z' {
            let (code, _) = us_key(c).unwrap();
            assert_eq!(us_key(c.to_ascii_uppercase()), Some((code, true)), "{c}");
        }
    }

    #[test]
    fn nothing_is_pressed_without_permission_or_in_the_wrong_app() {
        assert!(may_press(true, 0, true));
        assert!(!may_press(false, 0, true));
        assert!(!may_press(true, 0, false));
        for held in [SHIFT, 0x4_0000, 0x8_0000, 0x10_0000] {
            assert!(!may_press(true, held, true), "{held:#x}");
        }
        // Caps Lock and the Fn key are fine.
        assert!(may_press(true, 0x1_0000 | 0x80_0000, true));
    }

    #[test]
    fn a_pause_says_what_to_do() {
        assert!(pause_reason(false, 0, true).unwrap().contains("Accessibility"));
        assert!(pause_reason(false, SHIFT, false).unwrap().contains("Accessibility"));
        assert!(pause_reason(true, SHIFT, true).unwrap().contains("Let go"));
        // Another app is in front: the usual "go back to your text" is right.
        assert_eq!(pause_reason(true, 0, false), None);
        assert_eq!(pause_reason(true, SHIFT, false), None);
    }

    #[test]
    fn copies_that_lose_their_permission_are_recognised() {
        assert!(is_temporary_copy("/Volumes/NotchType/NotchType.app/Contents/MacOS/notchtype"));
        assert!(is_temporary_copy("/private/var/folders/x/AppTranslocation/1/d/NotchType.app/Contents/MacOS/notchtype"));
        assert!(!is_temporary_copy("/Applications/NotchType.app/Contents/MacOS/notchtype"));
        assert!(!is_temporary_copy("/Volumes/Work/Applications/NotchType.app/Contents/MacOS/notchtype"));
    }

    #[test]
    fn characters_a_virtual_machine_may_lose_are_counted() {
        assert_eq!(typing_note("plain text\nonly", true), None);
        assert_eq!(typing_note("café 😀", false), None);
        assert!(typing_note("café 😀", true).unwrap().contains('2'));
    }

    #[test]
    fn app_profiles_match_mac_app_names() {
        let mut config = Config::default();
        for app in ["TextEdit", "Visual Studio Code", "Éditeur"] {
            let index = config.add_profile(app).unwrap();
            config.profile_mut(index).typing.wpm = 100 + index as u32;
        }
        // macOS reports the name with or without ".app", in any mix of capitals.
        assert_eq!(config.profile_for("textedit").typing.wpm, 101);
        assert_eq!(config.profile_for("TextEdit.app").typing.wpm, 101);
        assert_eq!(config.profile_for("Visual Studio Code").typing.wpm, 102);
        assert_eq!(config.profile_for("éditeur").typing.wpm, 103);
        assert_eq!(config.profile_for("Code"), &config.default_profile);
        assert_eq!(config.profile_for(""), &config.default_profile);
    }
}
