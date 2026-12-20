//! Turns a key press from the settings window into a shortcut such as "Ctrl+Alt+T".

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
    let command = if cfg!(target_os = "macos") { "Cmd" } else { "Win" };
    shortcut.replace("Super", command).replace("Escape", "Esc")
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
            assert!(s.parse::<global_hotkey::hotkey::HotKey>().is_ok(), "{s}");
        }
    }
}
