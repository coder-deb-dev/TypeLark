//! What happens between asking for some typing and its first key: a question
//! when the clipboard holds a lot of text, then a countdown.

/// Clipboard text longer than this is only typed after the user says yes. It
/// takes about ten minutes at the normal speed.
pub const LARGE: usize = 5_000;

#[derive(Debug, PartialEq)]
pub enum Next {
    /// Ask the user whether to type this many characters.
    Ask(usize),
    /// Show this number, then look again in a second.
    Wait(u32),
    Go,
    Cancelled,
}

/// Text that is waiting to be typed. It only ever lives in memory, and it has
/// no Debug output so that it can't end up in a message or a log.
pub struct Pending {
    text: Option<String>,
    ask: bool,
    seconds: u32,
}

impl Pending {
    /// Text the user wrote or chose in TypeLark itself.
    pub fn new(text: String, seconds: u32) -> Self {
        Self { text: Some(text), ask: false, seconds }
    }

    /// Text from the clipboard, which the user may not have looked at.
    /// The error says why there is nothing to type.
    pub fn from_clipboard(text: Option<String>, seconds: u32) -> Result<Self, &'static str> {
        let text = text.ok_or("There is no text on your clipboard")?;
        if text.trim().is_empty() {
            return Err("Your clipboard is empty");
        }
        let ask = text.chars().count() > LARGE;
        Ok(Self { text: Some(text), ask, seconds })
    }

    pub fn step(&mut self) -> Next {
        match &self.text {
            None => Next::Cancelled,
            Some(text) if self.ask => Next::Ask(text.chars().count()),
            Some(_) if self.seconds > 0 => {
                self.seconds -= 1;
                Next::Wait(self.seconds + 1)
            }
            Some(_) => Next::Go,
        }
    }

    /// True while the question is on the screen.
    pub fn is_asking(&self) -> bool {
        self.ask && self.text.is_some()
    }

    /// The user said yes to a long text.
    pub fn confirm(&mut self) {
        self.ask = false;
    }

    /// Forgets the text. Nothing can be typed after this.
    pub fn cancel(&mut self) {
        self.text = None;
    }

    /// Hands over the text, but not before the question and the countdown are done.
    pub fn take(&mut self) -> Option<String> {
        if self.ask || self.seconds > 0 { None } else { self.text.take() }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn clipboard(text: &str, seconds: u32) -> Result<Pending, &'static str> {
        Pending::from_clipboard(Some(text.into()), seconds)
    }

    #[test]
    fn an_empty_clipboard_is_skipped() {
        for text in ["", " ", "\r\n\t \n"] {
            assert_eq!(clipboard(text, 2).err(), Some("Your clipboard is empty"), "{text:?}");
        }
        // A picture or a file, for example.
        assert_eq!(Pending::from_clipboard(None, 2).err(), Some("There is no text on your clipboard"));
    }

    #[test]
    fn the_countdown_comes_before_the_first_key() {
        let mut p = clipboard("hello", 2).ok().unwrap();
        assert_eq!(p.take(), None);
        assert_eq!(p.step(), Next::Wait(2));
        assert_eq!(p.step(), Next::Wait(1));
        assert_eq!(p.step(), Next::Go);
        assert_eq!(p.take().as_deref(), Some("hello"));
        assert_eq!(p.take(), None, "it is typed only once");
    }

    #[test]
    fn no_countdown_starts_right_away() {
        assert_eq!(clipboard("hello", 0).ok().unwrap().step(), Next::Go);
    }

    #[test]
    fn a_long_clipboard_needs_a_yes_and_then_still_counts_down() {
        // Counted in characters, not bytes.
        assert!(!clipboard(&"é".repeat(LARGE), 2).ok().unwrap().is_asking());
        let mut p = clipboard(&"é".repeat(LARGE + 1), 1).ok().unwrap();
        for _ in 0..3 {
            assert_eq!(p.step(), Next::Ask(LARGE + 1), "waiting never counts as a yes");
            assert_eq!(p.take(), None);
        }
        p.confirm();
        assert_eq!(p.step(), Next::Wait(1));
        assert_eq!(p.step(), Next::Go);
        assert_eq!(p.take().unwrap().chars().count(), LARGE + 1);
    }

    #[test]
    fn cancelling_forgets_the_text_at_every_stage() {
        for steps in 0..4 {
            let mut p = clipboard("secret", 2).ok().unwrap();
            for _ in 0..steps {
                p.step();
            }
            p.cancel();
            assert_eq!((p.step(), p.take()), (Next::Cancelled, None));
        }
        let mut p = clipboard(&"a".repeat(LARGE + 1), 0).ok().unwrap();
        p.cancel();
        p.confirm();
        assert!(!p.is_asking());
        assert_eq!((p.step(), p.take()), (Next::Cancelled, None), "a late yes changes nothing");
    }

    #[test]
    fn text_from_the_notch_is_never_questioned() {
        assert_eq!(Pending::new("a".repeat(LARGE * 2), 0).step(), Next::Go);
    }
}
