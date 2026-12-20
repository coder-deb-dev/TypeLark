//! Replaces {{date}}, {{time}}, {{day}}, {{clipboard}} and {{rand4}} in the text.

/// True when the text asks for the clipboard. It is never read otherwise.
pub fn wants_clipboard(text: &str) -> bool {
    tokens(text).any(|(_, _, name)| name == "clipboard")
}

fn tokens(text: &str) -> impl Iterator<Item = (usize, usize, String)> + '_ {
    let mut from = 0;
    std::iter::from_fn(move || {
        let start = from + text[from..].find("{{")?;
        let end = start + text[start..].find("}}")? + 2;
        from = start + 2;
        Some((start, end, text[start + 2..end - 2].trim().to_lowercase()))
    })
}

pub fn expand(text: &str, now: chrono::NaiveDateTime, clipboard: &str, rng: &mut fastrand::Rng) -> String {
    let mut out = String::with_capacity(text.len());
    let mut copied = 0;
    for (start, end, name) in tokens(text) {
        if start < copied {
            continue;
        }
        let value = match name.as_str() {
            "date" => now.format("%Y-%m-%d").to_string(),
            "time" => now.format("%H:%M").to_string(),
            "day" => now.format("%A").to_string(),
            "clipboard" => clipboard.to_string(),
            "rand4" => format!("{:04}", rng.u32(..10_000)),
            _ => continue,
        };
        out.push_str(&text[copied..start]);
        out.push_str(&value);
        copied = end;
    }
    out.push_str(&text[copied..]);
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn go(text: &str) -> String {
        let now = chrono::NaiveDate::from_ymd_opt(2026, 12, 19).unwrap().and_hms_opt(9, 5, 0).unwrap();
        expand(text, now, "{{date}}", &mut fastrand::Rng::with_seed(1))
    }

    #[test]
    fn known_names_are_replaced() {
        assert_eq!(go("{{date}} {{ TIME }} {{day}}!"), "2026-12-19 09:05 Saturday!");
        assert_eq!(go("{{rand4}}").len(), 4);
    }

    #[test]
    fn everything_else_is_left_alone() {
        for text in ["{{name}} {x}", "{{", "}} {{date", "é {{ünknown}} ü"] {
            assert_eq!(go(text), text);
        }
        assert_eq!(go("{{oops {{date}}"), "{{oops 2026-12-19");
    }

    #[test]
    fn clipboard_text_is_not_expanded_again() {
        assert_eq!(go("<{{clipboard}}>"), "<{{date}}>");
        assert!(wants_clipboard("a {{ Clipboard }}"));
        assert!(!wants_clipboard("my clipboard {{date}}"));
    }
}
