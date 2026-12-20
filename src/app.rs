//! Connects the windows, shortcuts and tray icon to the typing engine.
//! Everything here runs on the main thread; only the typing itself does not.

use crate::platform::{self, SystemKeyboard};
use crate::{NotchWindow, PluginRow, SettingsWindow, SnippetRow, Theme};
use global_hotkey::{GlobalHotKeyEvent, GlobalHotKeyManager, HotKeyState, hotkey::HotKey};
use slint::{CloseRequestResponse, ComponentHandle, Global, ModelRc, SharedString, Timer, TimerMode, VecModel};
use std::cell::RefCell;
use std::path::PathBuf;
use std::time::{Duration, Instant};
use tray_icon::menu::{Menu, MenuEvent, MenuItem};
use tray_icon::{Icon, MouseButton, MouseButtonState, TrayIcon, TrayIconBuilder, TrayIconEvent};
use typelark::config::{Config, Profile, Snippet};
use typelark::pending::{Next, Pending};
use typelark::plugins::{self, Plugin, Runner, Status};
use typelark::shortcut::{self, Held, Slot};
use typelark::typer::{self, Controls, Event};
use typelark::{placeholders, plan};

const THEMES: [&str; 4] = ["Midnight", "Paper", "Ocean", "Forest"];
const PILL: (f32, f32) = (180.0, 32.0);
/// Room for the Pause and Finish buttons.
const PILL_BUTTONS: f32 = 160.0;
const PANEL: (f32, f32) = (600.0, 250.0);
/// How long to wait for the user to click into a window after the countdown.
const CHOOSE_WINDOW: Duration = Duration::from_secs(15);
/// A second press of the clipboard shortcut only means yes after this long,
/// so a double press can't answer a question nobody has read.
const READING_TIME: Duration = Duration::from_secs(1);
/// How long after opening the Mac settings to suggest a fix.
const PERMISSION_PATIENCE: Duration = Duration::from_secs(40);
const GROW: Duration = Duration::from_millis(170);
const IDLE: &str = "TypeLark";
const BLOCKED: &str = "That app runs as administrator, so Windows won't let TypeLark type in it.";
const WELCOME_PAGE: i32 = 5;
/// The settings window numbers snippet shortcuts from here.
const SNIPPETS_FROM: i32 = 10;

thread_local! {
    static APP: RefCell<Option<App>> = const { RefCell::new(None) };
}

/// Runs `f` on the app, if it has started.
fn with(f: impl FnOnce(&mut App)) {
    APP.with(|a| {
        if let Some(app) = a.borrow_mut().as_mut() {
            f(app);
        }
    });
}

/// Same, from any thread.
fn post(f: impl FnOnce(&mut App) + Send + 'static) {
    let _ = slint::invoke_from_event_loop(move || with(f));
}

/// Where the text of a run comes from.
#[derive(Clone, PartialEq)]
enum Source {
    Notch,
    /// The practice button in the welcome guide.
    Practice,
    Clipboard,
    /// Its name.
    Snippet(String),
}

struct Run {
    controls: Controls,
    percent: u8,
    time_left: u32,
    pending: Pending,
    source: Source,
    /// The window to type into, when it is known before the countdown.
    chosen: Option<platform::Front>,
    /// When TypeLark began waiting for a window or an answer.
    waiting_since: Option<Instant>,
    /// Set once the typing thread has started.
    app: Option<String>,
    /// The chosen window, or 0.
    target: isize,
}

pub struct App {
    dir: PathBuf,
    config: Config,
    notch: NotchWindow,
    notch_id: Option<isize>,
    /// What the user was working in before the notch took the keyboard.
    previous: Option<isize>,
    settings: Option<SettingsWindow>,
    profile: usize,
    /// The snippet that is open in the settings window.
    snippet: Option<usize>,
    plugins: Vec<Plugin>,
    listening: i32,
    hotkeys: Option<GlobalHotKeyManager>,
    /// Taken from other apps the whole time.
    keys: Vec<(Slot, HotKey)>,
    /// Only taken during a run.
    run_keys: Vec<(Slot, HotKey)>,
    _tray: Option<TrayIcon>,
    run: Option<Run>,
    size: (f32, f32),
    save_timer: Timer,
    grow_timer: Timer,
    focus_timer: Timer,
    run_timer: Timer,
    status_timer: Timer,
    permission_timer: Timer,
    /// When the user pressed "Open Mac settings", until the advice was shown.
    permission_asked: Option<Instant>,
    /// Another app holds the stop shortcut, so it can't stop this run.
    stop_key_taken: bool,
}

pub fn start(dir: PathBuf) -> Result<(), slint::PlatformError> {
    let config = Config::load(&dir);
    let notch = NotchWindow::new()?;
    notch.set_see_through(platform::SEE_THROUGH);
    notch.set_top_inset(platform::TOP_INSET);
    notch.set_open_width(PANEL.0);
    notch.set_open_height(PANEL.1 + platform::TOP_INSET);
    notch.on_pill_clicked(|| with(App::pill_clicked));
    notch.on_pause(|| with(App::toggle_pause));
    notch.on_confirm(|| with(App::confirm));
    notch.on_finish_now(|| with(App::finish_now));
    notch.on_collapse(|| with(App::close_panel));
    notch.on_start(|| with(App::start_from_notch));
    notch.on_settings(|| with(|a| a.open_settings(0)));
    notch.on_edited(|| with(App::describe_text));
    notch.on_wpm_edited(|| {
        with(|a| {
            a.config.default_profile.typing.wpm = a.notch.get_wpm() as u32;
            a.describe_text();
            a.fill_profile();
            a.save_soon();
        })
    });

    let app = App {
        dir,
        config,
        notch,
        notch_id: None,
        previous: platform::front().map(|f| f.id),
        settings: None,
        profile: 0,
        snippet: None,
        plugins: Vec::new(),
        listening: 0,
        hotkeys: None,
        keys: Vec::new(),
        run_keys: Vec::new(),
        _tray: None,
        run: None,
        size: PILL,
        save_timer: Timer::default(),
        grow_timer: Timer::default(),
        focus_timer: Timer::default(),
        run_timer: Timer::default(),
        status_timer: Timer::default(),
        permission_timer: Timer::default(),
        permission_asked: None,
        stop_key_taken: false,
    };
    app.apply_look();
    let (left, top, width) = platform::screen(1.0);
    app.notch.window().set_position(slint::PhysicalPosition::new((left + width / 2.0) as i32 - 130, top as i32));
    app.notch.show()?;
    APP.with(|a| *a.borrow_mut() = Some(app));
    // The real window is only created once the event loop is running.
    Timer::single_shot(Duration::ZERO, || with(App::finish_start));
    Ok(())
}

pub fn shut_down() {
    with(|a| {
        if let Some(run) = &a.run {
            run.controls.stop();
        }
        let _ = a.config.save(&a.dir);
    });
    APP.with(|a| a.borrow_mut().take());
}

impl App {
    fn finish_start(&mut self) {
        self.notch_id = platform::window_id(self.notch.window());
        let Some(id) = self.notch_id else {
            // Not there yet, so look again in a moment.
            return Timer::single_shot(Duration::from_millis(5), || with(App::finish_start));
        };
        platform::style_notch(id);
        platform::set_passive(id, true);
        platform::ignore_raw_input();
        self.give_back_focus();
        self.place(self.size);

        GlobalHotKeyEvent::set_event_handler(Some(|e: GlobalHotKeyEvent| {
            if e.state() == HotKeyState::Pressed {
                let id = e.id();
                post(move |a| a.hotkey(id));
            }
        }));
        self.hotkeys = GlobalHotKeyManager::new().ok();
        self.register_keys();
        self._tray = make_tray();
        if let Some(problem) = platform::location_problem() {
            self.announce(problem, true);
        } else if self.hotkeys.is_none() {
            self.announce("Shortcuts don't work right now. Click the notch instead", true);
        } else if self._tray.is_none() {
            let key = shortcut::label(&self.config.start_hotkey);
            self.announce(&format!("TypeLark's icon could not be shown. Press {key} to open it"), true);
        }

        if !self.config.welcomed {
            plugins::install_examples(&self.dir);
            self.open_settings(WELCOME_PAGE);
        } else if self.config.hide_notch && !self.status_timer.running() {
            let _ = self.notch.hide();
        }
    }

    // ---- The notch -------------------------------------------------------

    fn place(&mut self, (w, h): (f32, f32)) {
        self.size = (w, h);
        let Some(id) = self.notch_id else { return };
        let window = self.notch.window();
        let scale = window.scale_factor();
        let (left, top, width) = platform::screen(scale);
        let (w, h) = ((w * scale).round(), ((h + platform::TOP_INSET) * scale).round());
        let x = left + (width - w) / 2.0;
        platform::place(window, id, x, top - (platform::TOP_INSET * scale).round(), w, h);
    }

    fn resize(&mut self, to: (f32, f32)) {
        if !self.config.animations {
            self.grow_timer.stop();
            return self.place(to);
        }
        let (from, began) = (self.size, Instant::now());
        self.grow_timer.start(TimerMode::Repeated, Duration::from_millis(8), move || {
            with(|a| {
                let t = (began.elapsed().as_secs_f32() / GROW.as_secs_f32()).min(1.0);
                let eased = 1.0 - (1.0 - t).powi(3);
                a.place((from.0 + (to.0 - from.0) * eased, from.1 + (to.1 - from.1) * eased));
                if t >= 1.0 {
                    a.grow_timer.stop();
                }
            })
        });
    }

    fn show_notch(&mut self) {
        if !self.notch.window().is_visible() {
            let _ = self.notch.show();
            self.place(self.size);
        }
    }

    fn set_status(&mut self, text: &str) {
        self.notch.set_status(text.into());
        if !self.notch.get_expanded() {
            let buttons = if self.notch.get_typing() || self.notch.get_asking() { PILL_BUTTONS } else { 0.0 };
            let wanted = (text.chars().count() as f32 * 6.6 + 48.0).clamp(PILL.0, 460.0) + buttons;
            // Ignore tiny changes so the pill doesn't wobble while counting.
            if (wanted - self.size.0).abs() > 12.0 || self.size.1 != PILL.1 {
                self.resize((wanted, PILL.1));
            }
        }
    }

    /// Shows a message for a few seconds, then goes back to normal.
    fn announce(&mut self, text: &str, problem: bool) {
        self.show_notch();
        self.notch.set_problem(problem);
        self.set_status(text);
        self.notch.set_message(text.into());
        let time = Duration::from_secs(if problem { 7 } else { 3 });
        self.status_timer.start(TimerMode::SingleShot, time, || {
            with(|a| {
                if a.run.is_none() {
                    a.notch.set_problem(false);
                    a.set_status(IDLE);
                    a.describe_text();
                    if a.config.hide_notch && !a.notch.get_expanded() {
                        let _ = a.notch.hide();
                    }
                }
            })
        });
    }

    fn pill_clicked(&mut self) {
        if self.run.is_some() { self.stop() } else { self.expand() }
    }

    fn expand(&mut self) {
        self.show_notch();
        if let Some(f) = platform::front().filter(|f| !self.is_notch(f)) {
            self.previous = Some(f.id);
        }
        if let Some(id) = self.notch_id {
            platform::set_passive(id, false);
            platform::focus(id);
        }
        self.notch.set_wpm(self.config.default_profile.typing.wpm as i32);
        self.notch.set_expanded(true);
        self.describe_text();
        self.resize(PANEL);
        self.notch.invoke_focus_editor();
        // Close again when the user goes back to another app. Their text is kept.
        let mut was_in_front = false;
        self.focus_timer.start(TimerMode::Repeated, Duration::from_millis(400), move || {
            with(|a| {
                let in_front = platform::front().is_some_and(|f| a.is_notch(&f));
                if was_in_front && !in_front {
                    a.close_panel();
                }
                was_in_front |= in_front;
            })
        });
    }

    fn give_back_focus(&mut self) {
        if let Some(id) = self.previous.take() {
            platform::focus(id);
        }
    }

    /// Closes the panel and returns to the app the user came from.
    fn close_panel(&mut self) {
        // If they already clicked into another window, that is where they want to be.
        let in_front = platform::front().is_some_and(|f| self.is_notch(&f));
        self.collapse();
        if in_front {
            self.give_back_focus();
        } else {
            self.previous = None;
        }
    }

    fn collapse(&mut self) {
        self.focus_timer.stop();
        if let Some(id) = self.notch_id {
            platform::set_passive(id, true);
        }
        self.notch.invoke_leave_editor();
        self.notch.set_expanded(false);
        let status = self.notch.get_status();
        self.set_status(&status);
        if self.config.hide_notch && self.run.is_none() {
            let _ = self.notch.hide();
        }
    }

    fn is_notch(&self, front: &platform::Front) -> bool {
        if cfg!(target_os = "macos") {
            front.id == std::process::id() as isize && self.settings.is_none()
        } else {
            Some(front.id) == self.notch_id
        }
    }

    /// "324 characters, about 1 min 10 s"
    fn describe_text(&mut self) {
        let count = self.notch.get_text().chars().count();
        let message = if count == 0 {
            "You can use {{date}}, {{time}}, {{day}}, {{clipboard}} and {{rand4}} in your text.".to_string()
        } else {
            let secs = (count as f32 * self.config.default_profile.typing.base_ms() / 1000.0).ceil() as u32;
            format!("{count} character{}, about {}", if count == 1 { "" } else { "s" }, plan::time_text(secs))
        };
        self.notch.set_problem(false);
        self.notch.set_message(message.into());
    }

    // ---- Typing ----------------------------------------------------------

    fn hotkey(&mut self, id: u32) {
        let Some((slot, _)) = self.run_keys.iter().chain(&self.keys).find(|(_, k)| k.id() == id) else { return };
        match slot {
            Slot::Stop => self.stop(),
            Slot::Start if self.run.is_some() => self.stop(),
            Slot::Start => self.start_from_notch(),
            Slot::Pause => self.toggle_pause(),
            Slot::Clipboard => self.type_clipboard(),
            Slot::Snippet(i) => self.type_snippet(*i, true),
        }
    }

    fn start_from_notch(&mut self) {
        let text = self.notch.get_text().to_string();
        if text.is_empty() {
            self.expand();
            self.notch.set_message("Paste or type some text first.".into());
            self.notch.set_problem(true);
            return;
        }
        self.begin(Pending::new(text, self.config.start_delay), Source::Notch, None);
    }

    fn type_clipboard(&mut self) {
        if let Some(run) = &self.run {
            if run.pending.is_asking() && run.waiting_since.is_some_and(|t| t.elapsed() > READING_TIME) {
                self.confirm();
            }
            return;
        }
        // The text stays in memory: it is never saved, shown or logged.
        let text = arboard::Clipboard::new().and_then(|mut c| c.get_text()).ok();
        match Pending::from_clipboard(text, self.config.clipboard_delay) {
            Ok(pending) => self.begin_here(pending, Source::Clipboard),
            Err(message) => self.announce(message, true),
        }
    }

    /// `here` means the window in front; otherwise the user still has to click into one.
    fn type_snippet(&mut self, index: usize, here: bool) {
        let Some(s) = self.config.snippets.get(index) else { return };
        if self.run.is_some() {
            return;
        }
        if s.text.trim().is_empty() {
            return self.announce("This snippet is empty", true);
        }
        let (text, source) = (s.text.clone(), Source::Snippet(s.title()));
        if here {
            self.begin_here(Pending::new(text, self.config.clipboard_delay), source);
        } else {
            self.begin(Pending::new(text, self.config.start_delay), source, None);
        }
    }

    /// Types into the window that is in front right now. If the user leaves it
    /// during the countdown, typing starts paused instead of following them.
    fn begin_here(&mut self, pending: Pending, source: Source) {
        let front = platform::front();
        if front.as_ref().is_some_and(|f| f.blocked) {
            return self.announce(BLOCKED, true);
        }
        let chosen = front.filter(|f| f.accepts_typing(self.is_notch(f), false));
        self.begin(pending, source, chosen);
    }

    /// The user wants the long clipboard text typed.
    fn confirm(&mut self) {
        let Some(run) = self.run.as_mut().filter(|r| r.pending.is_asking()) else { return };
        run.pending.confirm();
        run.waiting_since = None;
        self.notch.set_asking(false);
        self.return_to_target();
        self.tick();
    }

    fn begin(&mut self, pending: Pending, source: Source, chosen: Option<platform::Front>) {
        if self.run.is_some() {
            return;
        }
        if !platform::can_type() {
            self.open_settings(WELCOME_PAGE);
            return self.announce("TypeLark needs your permission first. See its window", true);
        }
        self.status_timer.stop();
        self.show_notch();
        self.notch.set_problem(false);
        self.notch.set_progress(0.0);
        self.notch.set_busy(true);
        self.run = Some(Run {
            controls: Controls::default(),
            percent: 0,
            time_left: 0,
            pending,
            source,
            target: chosen.as_ref().map_or(0, |f| f.id),
            chosen,
            waiting_since: None,
            app: None,
        });
        if self.notch.get_expanded() {
            self.close_panel();
        }
        let failed = self.take_keys(false);
        self.stop_key_taken = failed.contains(&Slot::Stop);
        self.tick();
    }

    /// Counts down, then waits until another app's window is in front.
    fn tick(&mut self) {
        let Some(run) = &mut self.run else { return };
        match run.pending.step() {
            Next::Cancelled => return self.finish("Stopped", false),
            Next::Ask(count) => {
                if run.waiting_since.get_or_insert_with(Instant::now).elapsed() > CHOOSE_WINDOW {
                    return self.finish("Nothing was typed", false);
                }
                self.notch.set_asking(true);
                self.set_status(&format!("Type all {count} characters from your clipboard?"));
                self.run_timer.start(TimerMode::SingleShot, Duration::from_millis(400), || with(App::tick));
                return;
            }
            Next::Wait(seconds) => {
                let status = match &run.source {
                    Source::Clipboard if run.chosen.is_some() => format!("Typing your clipboard in {seconds}…"),
                    Source::Snippet(name) if run.chosen.is_some() => format!("Typing \"{name}\" in {seconds}…"),
                    _ => format!("Click where to type… {seconds}"),
                };
                self.set_status(&self.with_stop_help(status));
                self.run_timer.start(TimerMode::SingleShot, Duration::from_secs(1), || with(App::tick));
                return;
            }
            Next::Go => {}
        }
        if let Some(front) = run.chosen.take() {
            return self.launch(front);
        }
        match platform::front() {
            Some(f) if f.blocked => self.finish(BLOCKED, true),
            Some(f) if self.run.as_ref().is_some_and(|r| f.accepts_typing(self.is_notch(&f), r.source == Source::Practice)) => {
                self.launch(f)
            }
            _ => {
                // Giving up matters: otherwise a click much later would start the typing.
                let Some(run) = &mut self.run else { return };
                if run.waiting_since.get_or_insert_with(Instant::now).elapsed() > CHOOSE_WINDOW {
                    return self.finish("Stopped. Click into an app after pressing Start", false);
                }
                self.set_status("Click where to type…");
                self.run_timer.start(TimerMode::SingleShot, Duration::from_millis(400), || with(App::tick));
            }
        }
    }

    fn launch(&mut self, front: platform::Front) {
        let Some(run) = &mut self.run else { return };
        let Some(text) = run.pending.take() else { return };
        let copied = run.source == Source::Clipboard;
        let profile = if copied { &self.config.default_profile } else { self.config.profile_for(&front.app) }.clone();
        run.app = Some(front.app.clone());
        run.target = front.id;
        let controls = run.controls.clone();
        let (config, dir) = (self.config.clone(), self.dir.clone());
        let nameless = !copied && front.app.is_empty() && !config.app_profiles.is_empty();
        self.notch.set_paused(false);
        self.notch.set_finishing(false);
        self.notch.set_typing(true);
        self.show_progress();
        std::thread::spawn(move || {
            let mut rng = fastrand::Rng::new();
            let clipboard = if !copied && placeholders::wants_clipboard(&text) {
                arboard::Clipboard::new().and_then(|mut c| c.get_text()).unwrap_or_default()
            } else {
                String::new()
            };
            // Copied text is typed exactly as it is, even if it contains {{date}}.
            let mut text =
                if copied { text } else { placeholders::expand(&text, chrono::Local::now().naive_local(), &clipboard, &mut rng) };
            let mut runner = (!profile.plugins.is_empty()).then(|| Runner::new(&config, &plugins::scan(&dir), &profile.plugins));
            if let Some(r) = &mut runner {
                text = r.change_text(text);
            }
            let text = plan::clean_text(&text);
            let steps = plan::build(&text, &profile.typing, &mut rng, |c, _| runner.as_mut().map_or(0.0, |r| r.pause_after(c)));
            let problem = runner
                .and_then(|r| r.problems.into_iter().next())
                .map(|p| format!("Done, but a plugin had a problem: {}", p.chars().take(80).collect::<String>()))
                .or_else(|| platform::typing_note(&text, profile.typing.vm_keys))
                .or_else(|| nameless.then(|| "Done with your usual settings: this app has no name".into()));
            let mut keyboard = SystemKeyboard::new(front.id, profile.typing.vm_keys);
            typer::run(&steps, &mut keyboard, &controls, |event| {
                let problem = problem.clone();
                post(move |a| a.typing_event(event, problem));
            });
        });
    }

    fn typing_event(&mut self, event: Event, problem: Option<String>) {
        if event != Event::Paused {
            self.run_timer.stop();
        }
        match event {
            Event::Progress(p) => {
                self.notch.set_progress(p as f32 / 100.0);
                if let Some(run) = &mut self.run {
                    run.percent = p;
                }
                self.show_progress();
            }
            Event::TimeLeft(seconds) => {
                if let Some(run) = &mut self.run {
                    run.time_left = seconds;
                }
                self.show_progress();
            }
            Event::Paused => self.explain_pause(),
            Event::Held | Event::Resumed => self.show_progress(),
            Event::Finished => match problem {
                Some(p) => self.finish(&p, true),
                None => self.finish("Done", false),
            },
            Event::Stopped => self.finish("Stopped", false),
            Event::Failed(message) => self.finish(&message, true),
        }
    }

    /// "Typing 45%, 12 s left"
    fn show_progress(&mut self) {
        let Some(run) = &self.run else { return };
        let paused = run.controls.is_paused();
        let time = plan::time_text(run.time_left);
        let status =
            if paused { format!("Paused at {}%, {time} left", run.percent) } else { format!("Typing {}%, {time} left", run.percent) };
        self.notch.set_paused(paused);
        self.set_status(&self.with_stop_help(status));
    }

    fn toggle_pause(&mut self) {
        let Some(run) = self.run.as_ref().filter(|r| r.app.is_some()) else { return };
        run.controls.pause(!run.controls.is_paused());
        self.notch.set_paused(run.controls.is_paused());
        self.return_to_target();
    }

    fn finish_now(&mut self) {
        let Some(run) = self.run.as_ref().filter(|r| r.app.is_some()) else { return };
        run.controls.finish_now();
        self.notch.set_paused(false);
        self.notch.set_finishing(true);
        self.return_to_target();
    }

    /// Clicking the notch brings TypeLark forward on a Mac, which would pause the typing.
    fn return_to_target(&self) {
        if let Some(run) = self.run.as_ref().filter(|r| r.target != 0)
            && platform::front().is_some_and(|f| self.is_notch(&f))
        {
            platform::focus(run.target);
        }
    }

    /// Says why typing is paused. The reason can change while the user fixes it.
    fn explain_pause(&mut self) {
        let Some(run) = &self.run else { return };
        let reason = platform::why_paused(run.target).unwrap_or("Paused. Go back to your text to continue");
        if self.notch.get_status() != reason {
            self.set_status(reason);
        }
        self.run_timer.start(TimerMode::SingleShot, Duration::from_millis(500), || with(App::explain_pause));
    }

    fn with_stop_help(&self, status: String) -> String {
        if !self.stop_key_taken {
            return status;
        }
        format!("{status}. {} is taken, click here to stop", shortcut::label(&self.config.stop_hotkey))
    }

    fn stop(&mut self) {
        let Some(run) = &mut self.run else { return };
        run.controls.stop();
        run.pending.cancel();
        // Once the thread runs, it reports back when it has really stopped.
        if run.app.is_none() {
            self.finish("Stopped", false);
        }
    }

    fn finish(&mut self, message: &str, problem: bool) {
        self.run = None;
        self.stop_key_taken = false;
        self.run_timer.stop();
        let keys = std::mem::take(&mut self.run_keys);
        self.release(keys);
        self.notch.set_typing(false);
        self.notch.set_asking(false);
        self.notch.set_busy(false);
        self.announce(message, problem);
    }

    // ---- Shortcuts -------------------------------------------------------

    /// Takes the shortcuts that are always on, or the ones for a run. Returns those that failed.
    fn take_keys(&mut self, always_on: bool) -> Vec<Slot> {
        let Some(manager) = &self.hotkeys else { return Vec::new() };
        let (mut taken, mut failed) = (Vec::new(), Vec::new());
        let wanted = self.config.shortcuts().into_iter();
        for (slot, text) in wanted.filter(|(s, key)| s.always_on() == always_on && self.config.problem(*s, key).is_none()) {
            match text.parse::<HotKey>().ok().filter(|k| manager.register(*k).is_ok()) {
                Some(key) => taken.push((slot, key)),
                None => failed.push(slot),
            }
        }
        if always_on {
            self.keys = taken
        } else {
            self.run_keys = taken
        }
        failed
    }

    fn release(&self, keys: Vec<(Slot, HotKey)>) {
        if let Some(m) = &self.hotkeys {
            for (_, key) in keys {
                let _ = m.unregister(key);
            }
        }
    }

    fn register_keys(&mut self) {
        self.unregister_keys();
        self.notch.set_start_key(shortcut::label(&self.config.start_hotkey).into());
        let failed = self.take_keys(true);
        let shortcuts = self.config.shortcuts();
        let taken = shortcuts.iter().find(|(s, _)| failed.contains(s)).map(|(_, key)| shortcut::label(key));
        let problem = shortcuts.iter().find_map(|(slot, key)| self.config.problem(*slot, key));
        if let Some(key) = taken {
            self.announce(&format!("Another app uses {key}. Choose a different shortcut in Settings."), true);
        } else if let Some(problem) = problem {
            self.announce(&problem, true);
        }
    }

    fn unregister_keys(&mut self) {
        let keys = std::mem::take(&mut self.keys);
        self.release(keys);
    }

    fn listen(&mut self, which: i32) {
        self.listening = which;
        if which > 0 {
            self.unregister_keys();
            self.shortcut_message("");
        } else {
            self.register_keys();
        }
        self.fill_shortcuts();
    }

    fn shortcut_message(&self, text: &str) {
        if let Some(s) = &self.settings {
            s.set_shortcut_message(text.into());
        }
    }

    fn shortcut_pressed(&mut self, text: &str, held: Held) {
        let chosen = match shortcut::from_key(text, held) {
            Ok(Some(s)) => s,
            Ok(None) => return,
            Err(message) => return self.shortcut_message(message),
        };
        let Some(slot) = slot(self.listening) else { return };
        if let Some(problem) = self.config.conflict(slot, &chosen) {
            return self.shortcut_message(&problem);
        }
        if let Some(problem) = shortcut::unsuitable(slot, &chosen) {
            return self.shortcut_message(problem);
        }
        let free =
            chosen.parse::<HotKey>().is_ok_and(|k| self.hotkeys.as_ref().is_none_or(|m| m.register(k).is_ok() && m.unregister(k).is_ok()));
        if !free {
            return self.shortcut_message(&format!("Another app already uses {}. Try a different one.", shortcut::label(&chosen)));
        }
        self.config.set_shortcut(slot, chosen);
        self.shortcut_message("");
        self.listen(0);
        self.save_soon();
    }

    fn remove_shortcut(&mut self, which: i32) {
        let Some(slot) = slot(which) else { return };
        self.config.set_shortcut(slot, String::new());
        self.shortcut_message("");
        self.listen(0);
        self.save_soon();
    }

    // ---- Snippets --------------------------------------------------------

    fn select_snippet(&mut self, index: Option<usize>) {
        if self.listening > 0 {
            self.listen(0);
        }
        self.snippet = index.filter(|i| *i < self.config.snippets.len());
        if let Some(s) = &self.settings {
            let snippet = self.snippet.map(|i| self.config.snippets[i].clone()).unwrap_or_default();
            s.set_snippet_name(snippet.name.into());
            s.set_snippet_text(snippet.text.into());
            s.set_removing_snippet(false);
        }
        self.fill_snippets();
        // Explains a clash that was written into the settings file by hand.
        let problem = self.snippet.and_then(|i| self.config.problem(Slot::Snippet(i), &self.config.snippets[i].hotkey));
        self.shortcut_message(&problem.unwrap_or_default());
    }

    fn add_snippet(&mut self) {
        let name = format!("Snippet {}", self.config.snippets.len() + 1);
        self.config.snippets.push(Snippet { name, ..Default::default() });
        self.select_snippet(Some(self.config.snippets.len() - 1));
        self.save_soon();
    }

    fn remove_snippet(&mut self) {
        let Some(index) = self.snippet.take() else { return };
        self.config.snippets.remove(index);
        // The ones after it have moved up, so their shortcuts need their new places.
        self.register_keys();
        self.select_snippet(None);
        self.save_soon();
    }

    fn read_snippet(&mut self) {
        let (Some(s), Some(i)) = (&self.settings, self.snippet) else { return };
        self.config.snippets[i].name = s.get_snippet_name().into();
        self.config.snippets[i].text = s.get_snippet_text().into();
        s.set_removing_snippet(false);
        self.fill_snippets();
        self.save_soon();
    }

    fn fill_snippets(&self) {
        let Some(s) = &self.settings else { return };
        let row = |(i, x): (usize, &Snippet)| SnippetRow {
            title: x.title().into(),
            shortcut: if x.hotkey.is_empty() { "".into() } else { shortcut::label(&x.hotkey).into() },
            problem: self.config.problem(Slot::Snippet(i), &x.hotkey).is_some(),
        };
        let rows: Vec<SnippetRow> = self.config.snippets.iter().enumerate().map(row).collect();
        s.set_snippets(ModelRc::new(VecModel::from(rows)));
        s.set_snippet_index(self.snippet.map_or(-1, |i| i as i32));
        let key = self.snippet.map_or("", |i| &self.config.snippets[i].hotkey);
        s.set_snippet_key(shortcut::label_with_help(key, cfg!(target_os = "macos")).into());
    }

    // ---- Settings window -------------------------------------------------

    fn open_settings(&mut self, page: i32) {
        if self.notch.get_expanded() {
            self.collapse();
        }
        if let Some(s) = &self.settings {
            s.set_page(page);
            s.set_needs_permission(!platform::can_type());
            let _ = s.show();
            return self.watch_permission();
        }
        let Ok(s) = SettingsWindow::new() else {
            return self.announce("The settings window could not be opened", true);
        };
        s.set_version(env!("CARGO_PKG_VERSION").into());
        s.set_page(page);
        s.set_app_icon(slint::Image::from_rgba8(slint::SharedPixelBuffer::clone_from_slice(&draw_icon(), ICON as u32, ICON as u32)));
        s.on_page_changed(|| with(App::page_changed));
        s.on_edited(|| with(App::read_settings));
        s.on_select_profile(|i| {
            with(|a| {
                a.profile = i as usize;
                a.fill_profile();
            })
        });
        s.on_add_profile(|app| {
            with(|a| {
                if let Some(i) = a.config.add_profile(&app) {
                    a.profile = i;
                    a.fill_profile();
                    a.save_soon();
                }
            })
        });
        s.on_remove_profile(|| {
            with(|a| {
                a.config.remove_profile(a.profile);
                a.profile = 0;
                a.fill_profile();
                a.save_soon();
            })
        });
        s.on_listen(|which| with(|a| a.listen(which)));
        s.on_add_snippet(|| with(App::add_snippet));
        s.on_select_snippet(|i| with(|a| a.select_snippet(usize::try_from(i).ok())));
        s.on_remove_snippet(|| with(App::remove_snippet));
        s.on_snippet_edited(|| with(App::read_snippet));
        s.on_type_snippet(|| {
            with(|a| {
                if let Some(i) = a.snippet {
                    a.type_snippet(i, false);
                }
            })
        });
        s.on_remove_shortcut(|which| with(|a| a.remove_shortcut(which)));
        s.on_key(|e| {
            // On a Mac, Slint reports Command as "control" and Control as "meta".
            let mac = cfg!(target_os = "macos");
            let m = &e.modifiers;
            let (ctrl, command) = if mac { (m.meta, m.control) } else { (m.control, m.meta) };
            with(|a| a.shortcut_pressed(&e.text, Held { ctrl, alt: m.alt, shift: m.shift, command }));
        });
        s.on_allow_plugin(|file, allow| with(|a| a.allow_plugin(&file, allow)));
        s.on_use_plugin(|file, on| {
            with(|a| {
                let list = &mut a.config.profile_mut(a.profile).plugins;
                list.retain(|f| f != file.as_str());
                if on {
                    list.push(file.into());
                }
                a.fill_profile();
                a.save_soon();
            })
        });
        s.on_open_plugin_folder(|| {
            with(|a| {
                let folder = plugins::folder(&a.dir);
                let _ = std::fs::create_dir_all(&folder);
                if !platform::open_folder(&folder) {
                    a.announce("The plugin folder could not be opened", true);
                }
            })
        });
        s.on_reload_plugins(|| with(App::reload_plugins));
        s.on_ask_permission(|| {
            let opened = platform::ask_permission();
            with(|a| {
                a.permission_asked = Some(Instant::now());
                a.watch_permission();
                if let Some(problem) = platform::location_problem() {
                    a.announce(problem, true);
                } else if !opened {
                    a.announce("Open System Settings > Privacy & Security > Accessibility", true);
                }
            });
        });
        s.on_practice(|| {
            let text = "Hello! This is TypeLark typing for you, with small pauses and the odd typo that gets fixed.";
            with(|a| a.begin(Pending::new(text.into(), a.config.start_delay), Source::Practice, None))
        });
        s.on_finish_welcome(close_settings);
        s.window().on_close_requested(|| {
            close_settings();
            CloseRequestResponse::HideWindow
        });
        self.settings = Some(s);
        self.profile = 0;
        self.snippet = None;
        self.apply_look();
        self.reload_plugins();
        self.fill_shortcuts();
        self.page_changed();
        if let Some(s) = &self.settings {
            s.set_needs_permission(!platform::can_type());
            let _ = s.show();
        }
        self.watch_permission();
    }

    fn page_changed(&mut self) {
        if self.listening > 0 {
            self.listen(0);
        }
        self.shortcut_message("");
        if let Some(s) = &self.settings {
            s.set_removing_snippet(false);
            let apps: Vec<SharedString> = platform::open_apps().into_iter().map(Into::into).collect();
            s.set_open_apps(ModelRc::new(VecModel::from(apps)));
        }
    }

    fn fill_profile(&mut self) {
        let Some(s) = &self.settings else { return };
        let names: Vec<SharedString> = std::iter::once(&self.config.default_profile)
            .chain(&self.config.app_profiles)
            .map(|p: &Profile| p.name.as_str().into())
            .collect();
        let p = self.config.profile(self.profile);
        s.set_profiles(ModelRc::new(VecModel::from(names)));
        s.set_profile_index(self.profile as i32);
        s.set_wpm(p.typing.wpm as i32);
        s.set_errors(p.typing.error_rate as i32);
        s.set_natural(p.typing.realism);
        s.set_code(p.typing.code_mode);
        s.set_vm(p.typing.vm_keys);
        s.set_boost(p.typing.boost_wpm as i32);
        let rows: Vec<PluginRow> = self
            .plugins
            .iter()
            .map(|x| PluginRow {
                file: x.file.as_str().into(),
                name: x.name.as_str().into(),
                description: x.description.as_str().into(),
                state: match x.status(&self.config) {
                    Status::New => 0,
                    Status::Changed => 1,
                    Status::Allowed => 2,
                },
                on: p.plugins.contains(&x.file),
            })
            .collect();
        s.set_plugins(ModelRc::new(VecModel::from(rows)));
    }

    fn fill_shortcuts(&self) {
        let Some(s) = &self.settings else { return };
        let label = |key: &str| SharedString::from(shortcut::label_with_help(key, cfg!(target_os = "macos")));
        s.set_start_key(label(&self.config.start_hotkey));
        s.set_stop_key(label(&self.config.stop_hotkey));
        s.set_pause_key(label(&self.config.pause_hotkey));
        s.set_clipboard_key(label(&self.config.clipboard_hotkey));
        s.set_start_delay(self.config.start_delay as i32);
        s.set_clipboard_delay(self.config.clipboard_delay as i32);
        s.set_listening(self.listening);
        self.fill_snippets();
    }

    /// Copies what the user changed in the settings window.
    fn read_settings(&mut self) {
        let Some(s) = &self.settings else { return };
        let t = &mut self.config.profile_mut(self.profile).typing;
        t.wpm = s.get_wpm() as u32;
        t.error_rate = s.get_errors() as u32;
        t.realism = s.get_natural();
        t.code_mode = s.get_code();
        t.vm_keys = s.get_vm();
        t.boost_wpm = s.get_boost() as u32;
        self.config.start_delay = s.get_start_delay() as u32;
        self.config.clipboard_delay = s.get_clipboard_delay() as u32;
        self.config.animations = s.get_animations();
        self.config.hide_notch = s.get_hide_notch();
        self.config.theme = THEMES[(s.get_theme() as usize).min(THEMES.len() - 1)].into();
        self.apply_look();
        if self.config.hide_notch && self.run.is_none() {
            let _ = self.notch.hide();
        } else {
            self.show_notch();
        }
        self.save_soon();
    }

    fn apply_look(&self) {
        let index = THEMES.iter().position(|t| *t == self.config.theme).unwrap_or(0) as i32;
        let notch = Theme::get(&self.notch);
        notch.set_index(index);
        notch.set_animations(self.config.animations);
        if let Some(s) = &self.settings {
            let theme = Theme::get(s);
            theme.set_index(index);
            theme.set_animations(self.config.animations);
            s.set_theme(index);
            s.set_animations(self.config.animations);
            s.set_hide_notch(self.config.hide_notch);
        }
    }

    fn reload_plugins(&mut self) {
        self.plugins = plugins::scan(&self.dir);
        self.fill_profile();
    }

    fn allow_plugin(&mut self, file: &str, allow: bool) {
        // Read the file again, so the version allowed is the one on disk right now.
        self.plugins = plugins::scan(&self.dir);
        match self.plugins.iter().find(|p| p.file == file) {
            Some(p) if allow => {
                self.config.allowed_plugins.insert(p.file.clone(), p.fingerprint.clone());
            }
            _ => {
                self.config.allowed_plugins.remove(file);
            }
        }
        self.fill_profile();
        self.save_soon();
    }

    /// Keeps the welcome guide's permission box up to date while it is needed.
    fn watch_permission(&mut self) {
        if platform::can_type() {
            return;
        }
        self.permission_timer.start(TimerMode::Repeated, Duration::from_secs(1), || {
            with(|a| {
                let allowed = platform::can_type();
                if let Some(s) = &a.settings {
                    s.set_needs_permission(!allowed);
                }
                if allowed || a.settings.is_none() {
                    a.permission_asked = None;
                    a.permission_timer.stop();
                } else if a.permission_asked.is_some_and(|t| t.elapsed() > PERMISSION_PATIENCE) {
                    // After an update, macOS can show the switch as on for the old copy only.
                    a.permission_asked = None;
                    a.announce("Still off? Remove TypeLark from the list, then add it again", true);
                }
            })
        });
    }

    /// Waits until the user stops dragging a slider before writing the file.
    fn save_soon(&mut self) {
        self.save_timer.start(TimerMode::SingleShot, Duration::from_millis(600), || {
            with(|a| {
                if a.config.save(&a.dir).is_err() {
                    a.announce("Your settings could not be saved.", true);
                }
            })
        });
    }
}

/// The numbers the settings window uses for each shortcut.
fn slot(number: i32) -> Option<Slot> {
    match number {
        1 => Some(Slot::Start),
        2 => Some(Slot::Stop),
        3 => Some(Slot::Pause),
        4 => Some(Slot::Clipboard),
        n => usize::try_from(n - SNIPPETS_FROM).ok().map(Slot::Snippet),
    }
}

/// Closes the settings window and frees its memory.
fn close_settings() {
    // Not right away: the window may still be handling the click that closed it.
    Timer::single_shot(Duration::ZERO, || {
        with(|a| {
            if a.listening > 0 {
                a.listen(0);
            }
            if let Some(s) = a.settings.take() {
                let _ = s.hide();
            }
            a.plugins = Vec::new();
            if !a.config.welcomed {
                a.config.welcomed = true;
                a.save_soon();
            }
        })
    });
}

fn make_tray() -> Option<TrayIcon> {
    let menu = Menu::new();
    let open = MenuItem::with_id("open", "Open TypeLark", true, None);
    let settings = MenuItem::with_id("settings", "Settings", true, None);
    let quit = MenuItem::with_id("quit", "Quit", true, None);
    menu.append_items(&[&open, &settings, &quit]).ok()?;
    MenuEvent::set_event_handler(Some(std::sync::Arc::new(|e: MenuEvent| match e.id.0.as_str() {
        "open" => post(App::expand),
        "settings" => post(|a| a.open_settings(0)),
        _ => {
            let _ = slint::quit_event_loop();
        }
    })));
    TrayIconEvent::set_event_handler(Some(|e: TrayIconEvent| {
        if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = e {
            post(App::expand);
        }
    }));
    TrayIconBuilder::new()
        .with_menu(Box::new(menu))
        .with_menu_on_left_click(false)
        .with_tooltip("TypeLark")
        .with_icon(Icon::from_rgba(draw_icon(), ICON as u32, ICON as u32).ok()?)
        .build()
        .ok()
}

const ICON: usize = 32;

/// A light tile with the dark notch hanging from its top edge and a typing cursor.
fn draw_icon() -> Vec<u8> {
    let mut pixels = Vec::with_capacity(ICON * ICON * 4);
    for y in 0..ICON {
        for x in 0..ICON {
            let corner = |v: usize| if v < 6 { 6 - v } else { v.saturating_sub(25) };
            let outside = corner(x).pow(2) + corner(y).pow(2) > 42;
            pixels.extend_from_slice(&match () {
                _ if outside => [0, 0, 0, 0],
                _ if y < 10 && (7..25).contains(&x) => [10, 10, 12, 255],
                _ if (14..26).contains(&y) && (14..18).contains(&x) => [10, 10, 12, 255],
                _ => [240, 112, 90, 255],
            });
        }
    }
    pixels
}
