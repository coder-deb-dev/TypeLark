//! Plugins are small Rhai scripts that run in a locked-down interpreter.
//!
//! A plugin can change the text and add pauses. It cannot open files, use the
//! network, start programs or read the clipboard, because those functions do
//! not exist inside the interpreter. Limits stop runaway scripts.
//!
//! Nothing runs until the user allows that exact file. If it changes later,
//! the app asks again.

use crate::config::Config;
use rhai::{AST, Dynamic, Engine, EvalAltResult, Scope};
use std::path::{Path, PathBuf};

const MAX_FILE_BYTES: u64 = 256 * 1024;
const MAX_PAUSE_MS: f32 = 2_000.0;

const EXAMPLES: &[(&str, &str)] = &[
    ("tidy-spaces.rhai", include_str!("../plugins/tidy-spaces.rhai")),
    ("slow-numbers.rhai", include_str!("../plugins/slow-numbers.rhai")),
];

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Status {
    /// New, never allowed.
    New,
    /// Allowed before, but the file has changed since.
    Changed,
    Allowed,
}

#[derive(Clone, Debug)]
pub struct Plugin {
    pub file: String,
    pub name: String,
    pub description: String,
    pub source: String,
    pub fingerprint: String,
}

impl Plugin {
    /// Reads the labels from the comments at the top. Never runs the script.
    fn from_source(file: String, source: String) -> Self {
        let label = |key: &str| {
            source
                .lines()
                .take_while(|l| l.trim_start().starts_with("//"))
                .find_map(|l| l.trim_start_matches(['/', ' ']).strip_prefix(key))
                .map(|v| v.trim().chars().take(120).collect::<String>())
        };
        Self {
            name: label("name:").unwrap_or_else(|| file.trim_end_matches(".rhai").to_string()),
            description: label("description:").unwrap_or_default(),
            fingerprint: fingerprint(&source),
            file,
            source,
        }
    }

    pub fn status(&self, config: &Config) -> Status {
        match config.allowed_plugins.get(&self.file) {
            None => Status::New,
            Some(f) if *f == self.fingerprint => Status::Allowed,
            Some(_) => Status::Changed,
        }
    }
}

/// FNV-1a: enough to notice that a file was edited.
fn fingerprint(source: &str) -> String {
    let hash = source.bytes().fold(0xcbf2_9ce4_8422_2325u64, |h, b| (h ^ b as u64).wrapping_mul(0x100_0000_01b3));
    format!("{hash:016x}-{}", source.len())
}

pub fn folder(data_dir: &Path) -> PathBuf {
    data_dir.join("plugins")
}

/// Creates the plugin folder with two examples the first time.
pub fn install_examples(data_dir: &Path) {
    let dir = folder(data_dir);
    if !dir.exists() && std::fs::create_dir_all(&dir).is_ok() {
        for (file, source) in EXAMPLES {
            let _ = std::fs::write(dir.join(file), source);
        }
    }
}

pub fn scan(data_dir: &Path) -> Vec<Plugin> {
    let Ok(entries) = std::fs::read_dir(folder(data_dir)) else { return Vec::new() };
    let mut found: Vec<Plugin> = entries
        .flatten()
        .filter(|e| e.path().extension().is_some_and(|x| x == "rhai"))
        .filter(|e| e.metadata().is_ok_and(|m| m.is_file() && m.len() <= MAX_FILE_BYTES))
        .filter_map(|e| {
            let source = std::fs::read_to_string(e.path()).ok()?;
            Some(Plugin::from_source(e.file_name().to_string_lossy().into_owned(), source))
        })
        .collect();
    found.sort_by(|a, b| a.file.cmp(&b.file));
    found
}

struct Loaded {
    name: String,
    ast: AST,
    has_pause: bool,
}

/// The plugins taking part in one typing run.
pub struct Runner {
    engine: Engine,
    loaded: Vec<Loaded>,
    pub problems: Vec<String>,
}

fn safe_engine() -> Engine {
    let mut engine = Engine::new();
    engine
        .set_max_operations(5_000_000)
        .set_max_call_levels(32)
        .set_max_string_size(2_000_000)
        .set_max_array_size(100_000)
        .set_max_map_size(10_000)
        .set_max_variables(500)
        .set_max_functions(200)
        .disable_symbol("eval");
    // Rhai has a built-in sleep that the limits above can't interrupt.
    let refuse = || -> Result<(), Box<EvalAltResult>> { Err("sleep is not allowed; use pause_after".into()) };
    engine.register_fn("sleep", move |_: i64| refuse());
    engine.register_fn("sleep", move |_: f64| refuse());
    engine.on_print(|_| {});
    engine.on_debug(|_, _, _| {});
    engine
}

impl Runner {
    /// Loads the named plugins, skipping any the user has not allowed.
    pub fn new(config: &Config, available: &[Plugin], wanted: &[String]) -> Self {
        let mut runner = Self { engine: safe_engine(), loaded: Vec::new(), problems: Vec::new() };
        for p in available.iter().filter(|p| wanted.contains(&p.file) && p.status(config) == Status::Allowed) {
            match runner.engine.compile(&p.source) {
                Ok(ast) => {
                    let has_pause = ast.iter_functions().any(|f| f.name == "pause_after" && f.params.len() == 1);
                    runner.loaded.push(Loaded { name: p.name.clone(), ast, has_pause });
                }
                Err(e) => runner.problems.push(format!("{}: {e}", p.name)),
            }
        }
        runner
    }

    pub fn change_text(&mut self, text: String) -> String {
        let mut text = text;
        for p in &self.loaded {
            if !p.ast.iter_functions().any(|f| f.name == "change_text" && f.params.len() == 1) {
                continue;
            }
            match self.engine.call_fn::<String>(&mut Scope::new(), &p.ast, "change_text", (text.clone(),)) {
                Ok(new) => text = new,
                Err(e) => self.problems.push(format!("{}: {e}", p.name)),
            }
        }
        text
    }

    /// Extra milliseconds to wait after a character. A failing plugin is skipped.
    pub fn pause_after(&mut self, c: char) -> f32 {
        let mut total = 0.0;
        for p in self.loaded.iter_mut().filter(|p| p.has_pause) {
            let result = self.engine.call_fn::<Dynamic>(&mut Scope::new(), &p.ast, "pause_after", (c.to_string(),));
            let ms = result.map(|v| v.as_float().map(|f| f as f32).or_else(|_| v.as_int().map(|i| i as f32)).unwrap_or(0.0));
            match ms {
                Ok(ms) if ms.is_finite() => total += ms.clamp(-100.0, MAX_PAUSE_MS),
                Ok(_) => {}
                Err(e) => {
                    p.has_pause = false;
                    self.problems.push(format!("{}: {e}", p.name));
                }
            }
        }
        total
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn runner(source: &str) -> Runner {
        let p = Plugin::from_source("t.rhai".into(), source.into());
        let mut c = Config::default();
        c.allowed_plugins.insert(p.file.clone(), p.fingerprint.clone());
        Runner::new(&c, &[p], &["t.rhai".into()])
    }

    #[test]
    fn examples_load_and_work() {
        for (file, source) in EXAMPLES {
            let p = Plugin::from_source(file.to_string(), source.to_string());
            assert!(!p.name.is_empty() && !p.description.is_empty());
            let mut r = runner(source);
            let text = r.change_text("a  b   c 7".into());
            r.pause_after('7');
            assert!(r.problems.is_empty(), "{:?}", r.problems);
            assert!(text == "a b c 7" || text == "a  b   c 7");
        }
        assert_eq!(runner(EXAMPLES[1].1).pause_after('7'), 120.0);
    }

    #[test]
    fn nothing_runs_until_it_is_allowed_and_edits_need_a_new_yes() {
        let p = Plugin::from_source("t.rhai".into(), "fn change_text(t) { \"changed\" }".into());
        let mut c = Config::default();
        let wanted = ["t.rhai".to_string()];
        assert_eq!(p.status(&c), Status::New);
        assert_eq!(Runner::new(&c, std::slice::from_ref(&p), &wanted).change_text("x".into()), "x");
        c.allowed_plugins.insert(p.file.clone(), p.fingerprint.clone());
        assert_eq!(Runner::new(&c, std::slice::from_ref(&p), &wanted).change_text("x".into()), "changed");
        let edited = Plugin::from_source("t.rhai".into(), "fn change_text(t) { \"evil\" }".into());
        assert_eq!(edited.status(&c), Status::Changed);
        assert_eq!(Runner::new(&c, &[edited], &wanted).change_text("x".into()), "x");
    }

    #[test]
    fn dangerous_things_do_not_exist() {
        for attempt in [
            "open(\"C:/secret.txt\")",
            "read_file(\"x\")",
            "File::open(\"x\")",
            "system(\"calc\")",
            "exec(\"calc\")",
            "http_get(\"http://x\")",
            "clipboard()",
            "sleep(60)",
            "sleep(60.0)",
            "eval(\"1\")",
            "import \"other\" as o;",
        ] {
            let mut r = runner(&format!("fn change_text(t) {{ {attempt}; \"ran\" }}"));
            assert_eq!(r.change_text("safe".into()), "safe", "{attempt}");
            assert!(!r.problems.is_empty(), "{attempt} should be refused");
        }
    }

    #[test]
    fn runaway_scripts_are_stopped() {
        for source in [
            "fn change_text(t) { loop { } }",
            "fn change_text(t) { change_text(t) }",
            "fn change_text(t) { let s = \"xxxxxxxx\"; loop { s += s; } }",
        ] {
            let start = std::time::Instant::now();
            let mut r = runner(source);
            assert_eq!(r.change_text("safe".into()), "safe");
            assert_eq!(r.problems.len(), 1);
            assert!(start.elapsed().as_secs() < 5);
        }
    }

    #[test]
    fn a_broken_plugin_is_reported_once_and_skipped() {
        let mut r = runner("fn pause_after(c) { missing() }");
        assert_eq!((r.pause_after('a'), r.pause_after('b')), (0.0, 0.0));
        assert_eq!(r.problems.len(), 1);
    }
}
