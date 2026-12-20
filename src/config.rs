//! Everything the app remembers, stored as one readable JSON file.

use crate::plan::TypingOptions;
use crate::shortcut::{self, Slot};
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

pub const MAX_START_DELAY: u32 = 10;
pub const MAX_CLIPBOARD_DELAY: u32 = 5;

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Profile {
    pub name: String,
    /// Program name without ".exe", in lower case. Empty for the default profile.
    pub app: String,
    pub typing: TypingOptions,
    /// File names of the plugins that run for this app.
    pub plugins: Vec<String>,
}

impl Default for Profile {
    fn default() -> Self {
        Self { name: "Everywhere else".into(), app: String::new(), typing: TypingOptions::default(), plugins: Vec::new() }
    }
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Config {
    pub default_profile: Profile,
    pub app_profiles: Vec<Profile>,
    pub start_hotkey: String,
    pub stop_hotkey: String,
    /// Empty when the user doesn't want one.
    pub pause_hotkey: String,
    /// Types the clipboard. Empty when the user doesn't want it.
    pub clipboard_hotkey: String,
    /// Countdown in seconds before clipboard text is typed.
    pub clipboard_delay: u32,
    pub start_delay: u32,
    pub theme: String,
    pub animations: bool,
    pub hide_notch: bool,
    /// Plugin file name to fingerprint of the exact version the user allowed.
    pub allowed_plugins: BTreeMap<String, String>,
    pub welcomed: bool,
}

impl Default for Config {
    fn default() -> Self {
        Self {
            default_profile: Profile::default(),
            app_profiles: Vec::new(),
            start_hotkey: "F8".into(),
            stop_hotkey: "Escape".into(),
            pause_hotkey: "F9".into(),
            clipboard_hotkey: "Shift+F8".into(),
            clipboard_delay: 2,
            start_delay: 3,
            theme: "Midnight".into(),
            animations: true,
            hide_notch: false,
            allowed_plugins: BTreeMap::new(),
            welcomed: false,
        }
    }
}

/// "C:\Apps\Code.exe" and "Code" both become "code".
pub fn app_key(name: &str) -> String {
    let file = name.trim().rsplit(['\\', '/']).next().unwrap_or("").to_lowercase();
    file.trim_end_matches(".exe").trim_end_matches(".app").to_string()
}

impl Config {
    /// The profile for an app, or the default one when it has none.
    pub fn profile_for(&self, app: &str) -> &Profile {
        let key = app_key(app);
        self.app_profiles.iter().find(|p| !key.is_empty() && p.app == key).unwrap_or(&self.default_profile)
    }

    /// Index 0 is the default profile; app profiles follow.
    pub fn profile(&self, index: usize) -> &Profile {
        index.checked_sub(1).and_then(|i| self.app_profiles.get(i)).unwrap_or(&self.default_profile)
    }

    pub fn profile_mut(&mut self, index: usize) -> &mut Profile {
        match index.checked_sub(1) {
            Some(i) if i < self.app_profiles.len() => &mut self.app_profiles[i],
            _ => &mut self.default_profile,
        }
    }

    /// Adds a profile that starts as a copy of the default. Returns its index.
    pub fn add_profile(&mut self, app: &str) -> Option<usize> {
        let key = app_key(app);
        if key.is_empty() {
            return None;
        }
        if let Some(i) = self.app_profiles.iter().position(|p| p.app == key) {
            return Some(i + 1);
        }
        let mut name = key.clone();
        if let Some(first) = name.get_mut(0..1) {
            first.make_ascii_uppercase();
        }
        self.app_profiles.push(Profile { name, app: key, ..self.default_profile.clone() });
        Some(self.app_profiles.len())
    }

    pub fn remove_profile(&mut self, index: usize) {
        if index >= 1 && index <= self.app_profiles.len() {
            self.app_profiles.remove(index - 1);
        }
    }

    /// Every shortcut that is set, the most important first.
    pub fn shortcuts(&self) -> Vec<(Slot, &str)> {
        let all = [
            (Slot::Start, &self.start_hotkey),
            (Slot::Stop, &self.stop_hotkey),
            (Slot::Pause, &self.pause_hotkey),
            (Slot::Clipboard, &self.clipboard_hotkey),
        ];
        all.into_iter().map(|(slot, key)| (slot, key.as_str())).filter(|(_, key)| !key.is_empty()).collect()
    }

    pub fn set_shortcut(&mut self, slot: Slot, key: String) {
        match slot {
            Slot::Start => self.start_hotkey = key,
            Slot::Stop => self.stop_hotkey = key,
            Slot::Pause => self.pause_hotkey = key,
            Slot::Clipboard => self.clipboard_hotkey = key,
        }
    }

    /// Says what already uses `key`, if it isn't `slot` itself.
    pub fn conflict(&self, slot: Slot, key: &str) -> Option<String> {
        let (other, _) = self.shortcuts().into_iter().find(|(s, k)| *s != slot && shortcut::same(k, key))?;
        let job = match other {
            Slot::Start => "starts typing",
            Slot::Stop => "stops typing",
            Slot::Pause => "pauses typing",
            Slot::Clipboard => "types your clipboard",
        };
        Some(format!("{} already {job}. Choose a different shortcut.", shortcut::label(key)))
    }

    fn tidy(mut self) -> Self {
        // A shortcut added in a new version must not break one the user already chose.
        if self.conflict(Slot::Pause, &self.pause_hotkey).is_some() {
            self.pause_hotkey.clear();
        }
        if self.conflict(Slot::Clipboard, &self.clipboard_hotkey).is_some() {
            self.clipboard_hotkey.clear();
        }
        self.clipboard_delay = self.clipboard_delay.min(MAX_CLIPBOARD_DELAY);
        self.start_delay = self.start_delay.min(MAX_START_DELAY);
        self.default_profile.typing = self.default_profile.typing.clamped();
        for p in &mut self.app_profiles {
            p.app = app_key(&p.app);
            p.typing = p.typing.clone().clamped();
        }
        self.app_profiles.retain(|p| !p.app.is_empty());
        self
    }

    pub fn load(dir: &Path) -> Self {
        let path = dir.join("config.json");
        match std::fs::read_to_string(&path) {
            Ok(text) => match serde_json::from_str::<Config>(&text) {
                Ok(config) => config.tidy(),
                Err(_) => {
                    // Keep the unreadable file so nothing the user set up is lost.
                    let _ = std::fs::rename(&path, dir.join("config.broken.json"));
                    Self::default()
                }
            },
            Err(_) => std::fs::read_to_string(dir.join("settings.ini")).map(|ini| Self::from_version_1(&ini)).unwrap_or_default(),
        }
    }

    /// Brings over the settings of the original Python version.
    fn from_version_1(ini: &str) -> Self {
        let mut c = Self::default();
        let t = &mut c.default_profile.typing;
        let mut boost = (false, 2);
        for line in ini.lines() {
            let Some((key, value)) = line.split_once('=') else { continue };
            let (value, yes) = (value.trim(), value.trim() == "true");
            let number = value.parse::<f32>().unwrap_or(0.0).max(0.0) as u32;
            match key.trim() {
                "wpm" => t.wpm = number,
                "error_rate" => t.error_rate = number,
                "realism" => t.realism = yes,
                "start_delay" => c.start_delay = number,
                "speed_ramp_enabled" => boost.0 = yes,
                "speed_ramp_wpm" => boost.1 = number,
                "speed_ramp_interval_sec" => t.boost_every_secs = number,
                // Code mode was on by default and broke line breaks, so it is not copied.
                _ => {}
            }
        }
        t.boost_wpm = if boost.0 { boost.1 } else { 0 };
        c.tidy()
    }

    /// Writes to a temporary file first, so a crash can't leave half a file.
    pub fn save(&self, dir: &Path) -> std::io::Result<()> {
        std::fs::create_dir_all(dir)?;
        let temp = dir.join("config.json.tmp");
        std::fs::write(&temp, serde_json::to_string_pretty(self)?)?;
        std::fs::rename(temp, dir.join("config.json"))
    }
}

pub fn data_dir() -> PathBuf {
    let var = |name: &str| std::env::var_os(name).map(PathBuf::from);
    // Lets tests and portable copies keep their settings somewhere else.
    if let Some(dir) = var("TYPELARK_DIR") {
        return dir;
    }
    let base = if cfg!(target_os = "windows") {
        var("APPDATA")
    } else if cfg!(target_os = "macos") {
        var("HOME").map(|h| h.join("Library/Application Support"))
    } else {
        var("HOME").map(|h| h.join(".local/share"))
    };
    base.unwrap_or_else(std::env::temp_dir).join("TypeLark")
}

#[cfg(test)]
pub fn temp_dir(name: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!("typelark-test-{name}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn profiles_match_the_program_name() {
        let mut c = Config::default();
        let i = c.add_profile("C:\\Apps\\Code.exe").unwrap();
        c.profile_mut(i).typing.wpm = 200;
        assert_eq!(c.profile_for("CODE").typing.wpm, 200);
        assert_eq!(c.profile_for("notepad").typing.wpm, 95);
        assert_eq!(c.profile_for("").typing.wpm, 95);
        assert_eq!(c.add_profile("code"), Some(i), "adding twice reuses the profile");
        c.remove_profile(i);
        assert_eq!(c.profile_for("code").typing.wpm, 95);
    }

    #[test]
    fn settings_survive_a_save_and_load() {
        let dir = temp_dir("roundtrip");
        let mut c = Config::default();
        c.add_profile("slack");
        c.start_hotkey = "Ctrl+Alt+T".into();
        c.save(&dir).unwrap();
        c.save(&dir).unwrap();
        assert_eq!(Config::load(&dir), c);
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn a_damaged_file_is_kept_aside() {
        let dir = temp_dir("broken");
        std::fs::write(dir.join("config.json"), "{ nope").unwrap();
        assert_eq!(Config::load(&dir), Config::default());
        assert!(dir.join("config.broken.json").exists());
        std::fs::remove_dir_all(dir).unwrap();
    }

    fn load_text(name: &str, json: &str) -> Config {
        let dir = temp_dir(name);
        std::fs::write(dir.join("config.json"), json).unwrap();
        let c = Config::load(&dir);
        assert!(!dir.join("config.broken.json").exists());
        std::fs::remove_dir_all(dir).unwrap();
        c
    }

    #[test]
    fn two_shortcuts_never_share_a_key() {
        let mut c = Config::default();
        assert!(c.conflict(Slot::Pause, "F8").unwrap().contains("starts typing"));
        assert!(c.conflict(Slot::Start, "Escape").unwrap().contains("stops typing"));
        assert!(c.conflict(Slot::Stop, "F9").unwrap().contains("pauses typing"));
        assert_eq!(c.conflict(Slot::Pause, "F9"), None, "its own key is fine");
        c.set_shortcut(Slot::Pause, String::new());
        assert_eq!(c.conflict(Slot::Stop, "F9"), None);
    }

    #[test]
    fn the_clipboard_shortcut_is_checked_too() {
        let c = Config::default();
        for (slot, key) in c.shortcuts() {
            assert_eq!(c.conflict(slot, key), None, "the normal shortcuts don't clash");
        }
        assert!(c.conflict(Slot::Start, "Shift+F8").unwrap().contains("clipboard"));
        assert!(c.conflict(Slot::Clipboard, "F8").unwrap().contains("starts typing"));
        let old = load_text("old-clipboard", r#"{"start_hotkey":"Shift+F8"}"#);
        assert_eq!((old.start_hotkey.as_str(), old.clipboard_hotkey.as_str(), old.clipboard_delay), ("Shift+F8", "", 2));
        assert_eq!(load_text("long-delay", r#"{"clipboard_delay":60}"#).clipboard_delay, MAX_CLIPBOARD_DELAY);
    }

    #[test]
    fn the_new_pause_key_gives_way_to_shortcuts_from_an_older_version() {
        let c = load_text("old-keys", r#"{"start_hotkey":"F9","stop_hotkey":"Escape","welcomed":true}"#);
        assert_eq!((c.start_hotkey.as_str(), c.pause_hotkey.as_str(), c.welcomed), ("F9", "", true));
        assert_eq!(load_text("old-default", r#"{"start_hotkey":"F8"}"#).pause_hotkey, "F9");
    }

    #[test]
    fn out_of_range_values_are_fixed() {
        let dir = temp_dir("range");
        std::fs::write(dir.join("config.json"), r#"{"start_delay":99,"default_profile":{"typing":{"wpm":9999}}}"#).unwrap();
        let c = Config::load(&dir);
        assert_eq!((c.start_delay, c.default_profile.typing.wpm), (MAX_START_DELAY, crate::plan::MAX_WPM));
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn version_1_settings_are_imported_without_code_mode() {
        let c = Config::from_version_1(
            "[typing]\nwpm=65\nstart_delay=3\nspeed_ramp_enabled=true\nspeed_ramp_wpm=2\nspeed_ramp_interval_sec=15\n[style]\ncode=true\n",
        );
        let t = &c.default_profile.typing;
        assert_eq!((t.wpm, t.boost_wpm, t.boost_every_secs, t.code_mode), (65, 2, 15, false));
    }
}
