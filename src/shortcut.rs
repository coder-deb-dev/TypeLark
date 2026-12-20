//! Turns a key press from the settings window into a shortcut such as "Ctrl+Alt+T".

use global_hotkey::hotkey::HotKey;

/// What a shortcut does.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Slot {
    Start,
    Stop,
    Pause,
    Clipboard,
    /// Types the saved snippet with this index.
    Snippet(usize),
}

impl Slot {
    /// Whether the key is taken from other apps all the time, or only while typing.
    pub fn always_on(self) -> bool {
        !matches!(self, Slot::Stop | Slot::Pause)
    }
}

/// True when two saved shortcuts are the same keys, in whatever order they are written.
pub fn same(a: &str, b: &str) -> bool {
    let parse = |s: &str| s.parse::<HotKey>().ok();
    parse(a).is_some_and(|k| Some(k) == parse(b))
}

/// Explains why a key is a bad choice, even if no other app uses it.
pub fn unsuitable(slot: Slot, shortcut: &str) -> Option<&'static str> {
    if same(shortcut, "Shift+Home") {
        // Code editor mode presses these itself.
        return Some("TypeLark presses those keys itself. Try a different one.");
    }
    (slot.always_on() && matches!(shortcut, "Escape" | "Home" | "End" | "PageUp" | "PageDown"))
        .then_some("Other apps need that key. Try F1 to F12, or add Ctrl or Alt.")
}

#[derive(Clone, Copy, Default)]
pub struct Held {
    pub ctrl: bool,
    pub alt: bool,
    pub shift: bool,
    /// The Windows key, or Command on a Mac.
    pub command: bool,
}

/// `text` is what Slint reports for the key. Special keys use private characters.
/// Ok(None) means only Ctrl, Alt or Shift is down so far, so keep waiting.
pub fn from_key(text: &str, held: Held) -> Result<Option<String>, &'static str> {
    let Some(c) = text.chars().next() else { return Ok(None) };
    let (name, special) = match c {
        '\u{F704}'..='\u{F71B}' => (format!("F{}", c as u32 - 0xF704 + 1), true),
        '\u{1b}' => ("Escape".into(), true),
        '\u{F727}' => ("Insert".into(), true),
        '\u{F729}' => ("Home".into(), true),
        '\u{F72B}' => ("End".into(), true),
        '\u{F72C}' => ("PageUp".into(), true),
        '\u{F72D}' => ("PageDown".into(), true),
        '\u{F730}' => ("Pause".into(), true),
        ' ' => ("Space".into(), false),
        // Shift, Ctrl, Alt and friends arrive as low control characters.
        '\u{10}'..='\u{18}' => return Ok(None),
        c if c.is_ascii_alphanumeric() => (c.to_ascii_uppercase().to_string(), false),
        _ => return Err("That key can't be used. Try a letter, a number or F1 to F12."),
    };
    if !special && !(held.ctrl || held.alt || held.command) {
        return Err("Add Ctrl or Alt, so normal typing still works.");
    }
    let mut parts = Vec::new();
    for (on, label) in [(held.ctrl, "Ctrl"), (held.alt, "Alt"), (held.shift, "Shift"), (held.command, "Super")] {
        if on {
            parts.push(label.to_string());
        }
    }
    parts.push(name);
    Ok(Some(parts.join("+")))
}

/// How a saved shortcut is shown to people.
pub fn label(shortcut: &str) -> String {
    if shortcut.is_empty() {
        return "None".into();
    }
    let command = if cfg!(target_os = "macos") { "Cmd" } else { "Win" };
    shortcut.replace("Super", command).replace("Escape", "Esc")
}

/// The label for Settings. On most Macs, F1 to F12 control the screen and
/// music unless Fn is held, so pressing F8 alone would seem to do nothing.
pub fn label_with_help(shortcut: &str, mac: bool) -> String {
    let name = label(shortcut);
    let last = shortcut.rsplit('+').next().unwrap_or("");
    let function_key = last.strip_prefix('F').is_some_and(|n| n.parse::<u8>().is_ok());
    if mac && function_key { format!("{name} (or Fn+{name})") } else { name }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn keys_become_readable_shortcuts() {
        let ctrl_alt = Held { ctrl: true, alt: true, ..Default::default() };
        assert_eq!(from_key("t", ctrl_alt), Ok(Some("Ctrl+Alt+T".into())));
        assert_eq!(from_key("\u{F70B}", Held::default()), Ok(Some("F8".into())));
        assert_eq!(from_key("\u{1b}", Held::default()), Ok(Some("Escape".into())));
        assert_eq!(from_key("\u{11}", Held::default()), Ok(None));
        assert_eq!(label("Ctrl+Escape"), "Ctrl+Esc");
    }

    #[test]
    fn macs_explain_the_fn_key() {
        assert_eq!(label_with_help("F8", true), "F8 (or Fn+F8)");
        assert_eq!(label_with_help("F8", false), "F8");
        assert_eq!(label_with_help("Escape", true), "Esc");
        assert_eq!(label_with_help("Ctrl+F", true), "Ctrl+F");
    }

    #[test]
    fn the_same_keys_are_recognised_in_any_order() {
        assert!(same("Ctrl+Alt+T", "alt+ctrl+t"));
        assert!(!same("Ctrl+T", "Ctrl+Shift+T"));
        assert!(!same("", ""), "no shortcut never clashes");
    }

    #[test]
    fn keys_other_apps_need_are_refused_unless_only_taken_while_typing() {
        assert!(unsuitable(Slot::Start, "Escape").is_some());
        assert!(unsuitable(Slot::Pause, "Escape").is_none());
        assert!(unsuitable(Slot::Start, "Ctrl+Home").is_none());
        assert!(unsuitable(Slot::Pause, "Shift+Home").is_some());
    }

    #[test]
    fn plain_letters_are_refused() {
        assert!(from_key("a", Held::default()).is_err());
        assert!(from_key("a", Held { shift: true, ..Default::default() }).is_err());
        assert!(from_key("é", Held { ctrl: true, ..Default::default() }).is_err());
    }

    #[test]
    fn every_shortcut_we_make_is_accepted_by_the_hotkey_library() {
        let held = Held { ctrl: true, alt: true, shift: true, command: true };
        let special = ['\u{1b}', ' ', '\u{F727}', '\u{F729}', '\u{F72B}', '\u{F72C}', '\u{F72D}', '\u{F730}'];
        for c in ('\u{F704}'..='\u{F71B}').chain('a'..='z').chain('0'..='9').chain(special) {
            let s = from_key(&c.to_string(), held).unwrap().unwrap();
            assert!(s.parse::<HotKey>().is_ok(), "{s}");
        }
    }
}
