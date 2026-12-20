//! Turns text into a list of keystrokes with a pause after each one.
//!
//! Working the whole run out in advance keeps the typing loop tiny and lets us
//! scale the pauses so the real speed matches the speed the user picked.

use serde::{Deserialize, Serialize};

pub const MIN_WPM: u32 = 20;
pub const MAX_WPM: u32 = 600;
pub const MAX_ERROR_RATE: u32 = 15;

/// The speed of "Finish now": the fastest the app types.
pub const FINISH_WPM: u32 = MAX_WPM;

/// Editors need a moment to add their own indentation after Enter.
const ENTER_SETTLE_MS: f32 = 40.0;
const INDENT_SPACE_MS: f32 = 4.0;

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Key {
    Char(char),
    Enter,
    Backspace,
    /// Remove whatever indentation the editor added to the new line.
    ClearIndent,
}

#[derive(Clone, Copy, Debug)]
pub struct Step {
    pub key: Key,
    pub wait_ms: f32,
    /// True when this step finishes one character of the user's text.
    pub counts: bool,
    /// Fixed waits are not scaled to hit the target speed.
    fixed: bool,
}

impl Step {
    /// A wrong letter typed on purpose. The next step is the Backspace that removes it.
    pub fn is_mistake(&self) -> bool {
        matches!(self.key, Key::Char(_)) && !self.counts
    }
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct TypingOptions {
    pub wpm: u32,
    /// Percent of letters and digits typed wrong, then corrected.
    pub error_rate: u32,
    pub realism: bool,
    pub code_mode: bool,
    /// Send hardware key codes, which virtual machine windows understand.
    pub vm_keys: bool,
    pub boost_wpm: u32,
    pub boost_every_secs: u32,
}

impl Default for TypingOptions {
    fn default() -> Self {
        Self { wpm: 95, error_rate: 4, realism: true, code_mode: false, vm_keys: false, boost_wpm: 0, boost_every_secs: 40 }
    }
}

impl TypingOptions {
    pub fn clamped(mut self) -> Self {
        self.wpm = self.wpm.clamp(MIN_WPM, MAX_WPM);
        self.error_rate = self.error_rate.min(MAX_ERROR_RATE);
        self.boost_wpm = self.boost_wpm.min(50);
        self.boost_every_secs = self.boost_every_secs.clamp(5, 3600);
        self
    }

    /// Milliseconds per character (five characters count as one word).
    pub fn base_ms(&self) -> f32 {
        60_000.0 / (self.wpm as f32 * 5.0)
    }
}

pub fn clean_text(text: &str) -> String {
    text.replace("\r\n", "\n").replace('\r', "\n").replace('\t', "    ")
}

fn neighbours(c: char) -> &'static str {
    match c {
        'a' => "qwsz",
        'b' => "vghn",
        'c' => "xdfv",
        'd' => "serfcx",
        'e' => "wsdr",
        'f' => "dgrtcv",
        'g' => "fhtybv",
        'h' => "gjyubn",
        'i' => "uojk",
        'j' => "hukinm",
        'k' => "jilom",
        'l' => "kop",
        'm' => "njk",
        'n' => "bhjm",
        'o' => "ipkl",
        'p' => "ol",
        'q' => "wa",
        'r' => "etdf",
        's' => "awedxz",
        't' => "ryfg",
        'u' => "yihj",
        'v' => "cfgb",
        'w' => "qeas",
        'x' => "zsdc",
        'y' => "tuhg",
        'z' => "asx",
        '0' => "9",
        '1' => "2",
        '2' => "13",
        '3' => "24",
        '4' => "35",
        '5' => "46",
        '6' => "57",
        '7' => "68",
        '8' => "79",
        '9' => "80",
        _ => "",
    }
}

/// A key next to `c` on the keyboard, or None when `c` is never mistyped.
pub fn typo_for(c: char, rng: &mut fastrand::Rng) -> Option<char> {
    let options = neighbours(c.to_ascii_lowercase()).as_bytes();
    if options.is_empty() {
        return None;
    }
    let wrong = options[rng.usize(..options.len())] as char;
    Some(if c.is_ascii_uppercase() { wrong.to_ascii_uppercase() } else { wrong })
}

const COMMON_WORDS: &[&str] = &[
    "a", "i", "is", "it", "to", "of", "in", "on", "at", "by", "or", "be", "do", "so", "if", "as", "we", "he", "my", "no", "up", "the",
    "and", "for", "are", "but", "not", "you", "all", "can", "has", "had", "was", "one", "our", "out", "his", "her", "who", "how", "that",
    "this", "with", "have", "from", "they", "will", "your", "when", "what", "than", "them", "then",
];

fn between(rng: &mut fastrand::Rng, lo: f32, hi: f32) -> f32 {
    lo + rng.f32() * (hi - lo)
}

/// The natural pause after a character, in milliseconds.
fn pause_after(chars: &[char], i: usize, rng: &mut fastrand::Rng) -> f32 {
    let at_end = chars.get(i + 1).is_none_or(|c| c.is_whitespace());
    match chars[i] {
        '\n' if i > 0 && chars[i - 1] == '\n' => between(rng, 280.0, 420.0),
        '\n' => between(rng, 50.0, 90.0),
        '.' | '!' | '?' if at_end => between(rng, 160.0, 260.0),
        ',' => between(rng, 55.0, 100.0),
        ';' | ':' => between(rng, 75.0, 120.0),
        '\u{2013}' | '\u{2014}' => between(rng, 70.0, 110.0),
        _ => 0.0,
    }
}

/// Marks every character that belongs to a short, familiar word.
fn familiar(chars: &[char]) -> Vec<bool> {
    let mut out = vec![false; chars.len()];
    let mut start = 0;
    for i in 0..=chars.len() {
        if i < chars.len() && chars[i].is_alphabetic() {
            continue;
        }
        if i > start && i - start <= 4 {
            let word: String = chars[start..i].iter().flat_map(|c| c.to_lowercase()).collect();
            if COMMON_WORDS.contains(&word.as_str()) {
                out[start..i].fill(true);
            }
        }
        start = i + 1;
    }
    out
}

/// Builds the keystrokes for `text`. `extra` returns added milliseconds from plugins.
pub fn build(text: &str, opts: &TypingOptions, rng: &mut fastrand::Rng, mut extra: impl FnMut(char, usize) -> f32) -> Vec<Step> {
    let chars: Vec<char> = text.chars().collect();
    let base = opts.base_ms();
    let known = if opts.realism { familiar(&chars) } else { Vec::new() };
    let mut steps = Vec::with_capacity(chars.len() + chars.len() / 8);
    let mut added: Vec<(usize, f32)> = Vec::new();
    let mut in_indent = false;

    for (i, &c) in chars.iter().enumerate() {
        if in_indent && c == ' ' {
            steps.push(Step { key: Key::Char(' '), wait_ms: INDENT_SPACE_MS, counts: true, fixed: true });
            continue;
        }
        in_indent = false;

        if opts.error_rate > 0
            && rng.f32() * 100.0 < opts.error_rate as f32
            && let Some(wrong) = typo_for(c, rng)
        {
            let notice = between(rng, 50.0, 110.0);
            let fix = between(rng, 35.0, 70.0);
            steps.push(Step { key: Key::Char(wrong), wait_ms: notice, counts: false, fixed: false });
            steps.push(Step { key: Key::Backspace, wait_ms: fix, counts: false, fixed: false });
        }

        let mut wait = base;
        if opts.realism {
            // Two random numbers averaged: mostly near 1, sometimes faster or slower.
            wait *= 0.55 + rng.f32() * 0.45 + rng.f32() * 0.45;
            if known[i] {
                wait *= 0.85;
            }
            wait += pause_after(&chars, i, rng);
        }
        let key = if c == '\n' { Key::Enter } else { Key::Char(c) };
        steps.push(Step { key, wait_ms: wait, counts: true, fixed: false });
        let more = extra(c, i);
        if more != 0.0 {
            added.push((steps.len() - 1, more));
        }

        if c == '\n' && opts.code_mode {
            steps.push(Step { key: Key::ClearIndent, wait_ms: ENTER_SETTLE_MS / 2.0, counts: false, fixed: true });
            in_indent = true;
        }
    }

    scale_to_speed(&mut steps, base);
    for i in 0..steps.len() {
        if steps[i].key == Key::Enter && steps.get(i + 1).is_some_and(|s| s.key == Key::ClearIndent) {
            steps[i].wait_ms = steps[i].wait_ms.max(ENTER_SETTLE_MS);
        }
    }
    for (i, ms) in added {
        steps[i].wait_ms = (steps[i].wait_ms + ms).clamp(0.0, 5_000.0);
    }
    if opts.boost_wpm > 0 {
        boost(&mut steps, opts);
    }
    steps
}

/// Shrinks or stretches the pauses so the whole run averages the chosen speed.
fn scale_to_speed(steps: &mut [Step], base: f32) {
    let count = steps.iter().filter(|s| s.counts && !s.fixed).count() as f32;
    let total: f32 = steps.iter().filter(|s| !s.fixed).map(|s| s.wait_ms).sum();
    if total <= 0.0 {
        return;
    }
    // Very short texts are mostly pauses; don't rush the letters to make up for it.
    let factor = (count * base / total).clamp(0.6, 1.5);
    for s in steps.iter_mut().filter(|s| !s.fixed) {
        s.wait_ms *= factor;
    }
}

/// The pause after a step once the user pressed "Finish now". Waits that an
/// editor needs to keep up are kept, or lines would come out wrong.
pub fn finish_ms(steps: &[Step], i: usize) -> f32 {
    let step = &steps[i];
    let settles = step.key == Key::Enter && steps.get(i + 1).is_some_and(|s| s.key == Key::ClearIndent);
    let shortest = if settles { ENTER_SETTLE_MS } else { 60_000.0 / (FINISH_WPM as f32 * 5.0) };
    match () {
        _ if step.fixed => step.wait_ms,
        _ if step.is_mistake() || step.key == Key::Backspace => 0.0,
        _ => step.wait_ms.min(shortest),
    }
}

/// "45 s" or "1 min 10 s"
pub fn time_text(seconds: u32) -> String {
    if seconds < 60 { format!("{seconds} s") } else { format!("{} min {} s", seconds / 60, seconds % 60) }
}

/// Alternates between the normal speed and a slightly faster one.
fn boost(steps: &mut [Step], opts: &TypingOptions) {
    let period = opts.boost_every_secs as f32 * 1000.0;
    let factor = opts.wpm as f32 / (opts.wpm + opts.boost_wpm) as f32;
    let mut elapsed = 0.0;
    for s in steps {
        if (elapsed / period) as u32 % 2 == 1 && !s.fixed {
            s.wait_ms *= factor;
        }
        elapsed += s.wait_ms;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn plain() -> TypingOptions {
        TypingOptions { error_rate: 0, realism: false, ..Default::default() }
    }

    fn plan(text: &str, o: &TypingOptions) -> Vec<Step> {
        build(text, o, &mut fastrand::Rng::with_seed(7), |_, _| 0.0)
    }

    /// Replays a plan into a simple text editor that indents like an IDE.
    pub fn replay(steps: &[Step], auto_indent: bool) -> String {
        let mut out = String::new();
        for s in steps {
            match s.key {
                Key::Char(c) => out.push(c),
                Key::Backspace => {
                    out.pop();
                }
                Key::Enter => {
                    let line = out.rsplit('\n').next().unwrap_or("").to_string();
                    out.push('\n');
                    if auto_indent {
                        out.extend(line.chars().take_while(|c| *c == ' '));
                    }
                }
                Key::ClearIndent => {
                    // Space, Shift+Home, Backspace: always has something selected.
                    out.push(' ');
                    let keep = out.rfind('\n').map_or(0, |p| p + 1);
                    out.truncate(keep);
                }
            }
        }
        out
    }

    const CODE: &str = "fn main() {\n    let a = 1;\n\n    b();\n}\nend";

    #[test]
    fn line_breaks_survive_code_mode_in_every_editor() {
        let o = TypingOptions { code_mode: true, ..plain() };
        assert_eq!(replay(&plan(CODE, &o), false), CODE);
        assert_eq!(replay(&plan(CODE, &o), true), CODE);
    }

    #[test]
    fn typos_are_always_corrected() {
        let o = TypingOptions { error_rate: 15, ..Default::default() };
        let text = "The quick brown Fox, 123 times. ".repeat(30);
        let steps = plan(&text, &o);
        assert!(steps.iter().any(|s| s.key == Key::Backspace));
        assert_eq!(replay(&steps, false), text);
    }

    #[test]
    fn real_speed_matches_the_setting() {
        let text = "The quick brown fox jumps, then it naps. ".repeat(40);
        for wpm in [40, 95, 300, 600] {
            for realism in [false, true] {
                let o = TypingOptions { wpm, realism, ..plain() };
                let ms: f32 = plan(&text, &o).iter().map(|s| s.wait_ms).sum();
                let real = text.len() as f32 / 5.0 / (ms / 60_000.0);
                assert!((real / wpm as f32 - 1.0).abs() < 0.02 || (realism && wpm == 600), "{wpm} gave {real}");
            }
        }
    }

    /// Every option that changes which keys are pressed, at its most extreme.
    fn busy() -> TypingOptions {
        TypingOptions { error_rate: MAX_ERROR_RATE, realism: true, ..Default::default() }
    }

    #[test]
    fn very_long_text_arrives_complete() {
        let text = "The quick brown fox, aged 7, jumps.\n    It naps afterwards!\n\n".repeat(4_000);
        for code_mode in [false, true] {
            let steps = plan(&text, &TypingOptions { code_mode, ..busy() });
            assert!(replay(&steps, code_mode) == text, "code mode {code_mode} changed the text");
            assert_eq!(steps.iter().filter(|s| s.counts).count(), text.chars().count());
        }
    }

    #[test]
    fn unusual_characters_arrive_unchanged() {
        for text in [
            "...!!!???,,,;;;:::",
            "(){}[]<>\"'`~@#$%^&*-_=+|\\/",
            "— – … « » „ “ ” ¿ ¡",
            "😀 👍🏽 👨‍👩‍👧‍👦 🇧🇩 ❤️",
            "আমি বাংলায় লিখি।",
            "Привет, мир! Γειά σου.",
            "こんにちは、世界。你好，世界！안녕하세요",
            "مرحبا بالعالم، שלום עולם",
            "e\u{301} is not é",
        ] {
            for o in [plain(), busy()] {
                let steps = plan(text, &o);
                assert_eq!(replay(&steps, false), text);
                assert!(steps.iter().all(|s| s.wait_ms.is_finite() && s.wait_ms >= 0.0), "{text}");
            }
        }
    }

    #[test]
    fn finishing_is_fast_but_keeps_the_waits_editors_need() {
        let steps = plan(CODE, &TypingOptions { wpm: 40, code_mode: true, error_rate: MAX_ERROR_RATE, ..Default::default() });
        for (i, s) in steps.iter().enumerate() {
            let ms = finish_ms(&steps, i);
            assert!(ms <= s.wait_ms, "never slower than before");
            match s.key {
                Key::Enter => assert_eq!(ms, ENTER_SETTLE_MS),
                Key::ClearIndent => assert_eq!(ms, s.wait_ms),
                _ => assert!(ms <= 20.0),
            }
        }
    }

    #[test]
    fn times_are_readable() {
        assert_eq!((time_text(0), time_text(59), time_text(70)), ("0 s".into(), "59 s".into(), "1 min 10 s".into()));
    }

    #[test]
    fn empty_text_presses_nothing() {
        assert!(plan("", &busy()).is_empty());
    }

    #[test]
    fn the_pause_comes_after_the_full_stop() {
        let o = TypingOptions { realism: true, ..plain() };
        let steps = plan("Hello there. Next", &o);
        let dot = steps.iter().position(|s| s.key == Key::Char('.')).unwrap();
        assert!(steps[dot].wait_ms > steps[dot - 1].wait_ms * 1.5);
    }

    #[test]
    fn typos_stay_on_neighbouring_keys_and_keep_case() {
        let mut rng = fastrand::Rng::with_seed(1);
        assert!("QWSZ".contains(typo_for('A', &mut rng).unwrap()));
        assert_eq!(typo_for('é', &mut rng), None);
        assert_eq!(typo_for(' ', &mut rng), None);
    }

    #[test]
    fn plugin_delay_is_added_after_scaling() {
        let a: f32 = plan("abc", &plain()).iter().map(|s| s.wait_ms).sum();
        let steps = build("abc", &plain(), &mut fastrand::Rng::with_seed(7), |c, _| if c == 'b' { 100.0 } else { 0.0 });
        let b: f32 = steps.iter().map(|s| s.wait_ms).sum();
        assert!((b - a - 100.0).abs() < 0.1);
    }

    #[test]
    fn boost_makes_long_runs_faster() {
        let text = "word ".repeat(400);
        let sum = |o: &TypingOptions| plan(&text, o).iter().map(|s| s.wait_ms).sum::<f32>();
        let fast = TypingOptions { boost_wpm: 20, boost_every_secs: 5, ..plain() };
        assert!(sum(&fast) < sum(&plain()));
    }

    #[test]
    fn windows_line_endings_and_tabs_are_normalised() {
        assert_eq!(clean_text("a\r\n\tb\rc"), "a\n    b\nc");
    }
}
