//! Plays a list of keystrokes on its own thread, with pause, stop and finish.

use crate::plan::{self, Key, Step};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

/// Longest nap between checks of the buttons.
const SLICE: Duration = Duration::from_millis(15);
const RESUME_DELAY: Duration = Duration::from_millis(350);

/// Somewhere keystrokes can go. The tests use a fake one.
pub trait Keyboard {
    fn press(&mut self, key: Key) -> Result<(), String>;
    /// False while typing would be unsafe: another window is in front, or the
    /// user is holding Ctrl, Alt or the Windows key.
    fn ready(&mut self) -> bool;
}

#[derive(Clone, Debug, PartialEq)]
pub enum Event {
    Progress(u8),
    /// Whole seconds until the last key, sent when the number changes.
    TimeLeft(u32),
    /// Another window is in front, or a key such as Ctrl is held.
    Paused,
    /// The user pressed Pause.
    Held,
    Resumed,
    Finished,
    Stopped,
    Failed(String),
}

#[derive(Default)]
struct Flags {
    stop: AtomicBool,
    pause: AtomicBool,
    finish: AtomicBool,
}

/// The buttons the user can press while typing. Copies share the same buttons.
#[derive(Clone, Default)]
pub struct Controls(Arc<Flags>);

impl Controls {
    pub fn stop(&self) {
        self.0.stop.store(true, Ordering::Relaxed);
    }
    pub fn is_stopped(&self) -> bool {
        self.0.stop.load(Ordering::Relaxed)
    }
    pub fn pause(&self, on: bool) {
        self.0.pause.store(on, Ordering::Relaxed);
    }
    pub fn is_paused(&self) -> bool {
        self.0.pause.load(Ordering::Relaxed)
    }
    /// Types the rest as fast as possible. Also ends a pause.
    pub fn finish_now(&self) {
        self.0.finish.store(true, Ordering::Relaxed);
        self.pause(false);
    }
    pub fn is_finishing(&self) -> bool {
        self.0.finish.load(Ordering::Relaxed)
    }
    /// Sleeps until `deadline`. Returns false as soon as stop is pressed.
    fn sleep_until(&self, deadline: Instant) -> bool {
        loop {
            if self.is_stopped() {
                return false;
            }
            let left = deadline.saturating_duration_since(Instant::now());
            if left.is_zero() {
                return true;
            }
            std::thread::sleep(left.min(SLICE));
        }
    }
}

/// Waits while the user paused or the window isn't ready. Returns None when
/// stopped, otherwise whether there was anything to wait for.
fn clear_to_type(keys: &mut dyn Keyboard, controls: &Controls, report: &mut impl FnMut(Event)) -> Option<bool> {
    let mut shown = None;
    loop {
        if controls.is_stopped() {
            return None;
        }
        let (why, nap) = if controls.is_paused() {
            (Event::Held, SLICE)
        } else if !keys.ready() {
            (Event::Paused, RESUME_DELAY)
        } else {
            if shown.is_some() {
                report(Event::Resumed);
            }
            return Some(shown.is_some());
        };
        if shown.as_ref() != Some(&why) {
            report(why.clone());
            shown = Some(why);
        }
        if !controls.sleep_until(Instant::now() + nap) {
            return None;
        }
    }
}

fn ms(value: f32) -> Duration {
    Duration::from_secs_f32(value / 1000.0)
}

/// How much waiting is left, shown to the user in whole seconds.
struct Clock {
    left_ms: f64,
    shown: u32,
}

impl Clock {
    fn show(&mut self, report: &mut impl FnMut(Event)) {
        let seconds = (self.left_ms.max(0.0) / 1000.0).ceil() as u32;
        if seconds != self.shown {
            self.shown = seconds;
            report(Event::TimeLeft(seconds));
        }
    }
}

pub fn run(steps: &[Step], keys: &mut dyn Keyboard, controls: &Controls, mut report: impl FnMut(Event)) {
    let total = steps.iter().filter(|s| s.counts).count().max(1);
    let mut done = 0;
    let mut percent = 0;
    let mut finishing = false;
    let mut skipped_mistake = false;
    let mut clock = Clock { left_ms: steps.iter().map(|s| s.wait_ms as f64).sum(), shown: 0 };
    clock.show(&mut report);
    // Each key is due at a fixed time, so a late wake-up never adds up.
    let mut due = Instant::now();

    for (i, step) in steps.iter().enumerate() {
        match clear_to_type(keys, controls, &mut report) {
            None => return report(Event::Stopped),
            Some(true) => due = Instant::now(),
            Some(false) => {}
        }
        // A mistake and its correction are skipped together, never just one of them.
        if finishing && step.is_mistake() {
            skipped_mistake = true;
            continue;
        }
        if std::mem::take(&mut skipped_mistake) {
            continue;
        }
        if let Err(message) = keys.press(step.key) {
            return report(Event::Failed(message));
        }
        if step.counts {
            done += 1;
            let now = (done * 100 / total) as u8;
            if now != percent {
                percent = now;
                report(Event::Progress(now));
            }
        }
        let mut pressed = due;
        due += ms(if finishing { plan::finish_ms(steps, i) } else { step.wait_ms });
        loop {
            if controls.is_stopped() {
                return report(Event::Stopped);
            }
            if controls.is_finishing() && !finishing {
                finishing = true;
                clock.left_ms = (i..steps.len()).map(|n| plan::finish_ms(steps, n) as f64).sum();
                due = due.min(pressed + ms(plan::finish_ms(steps, i)));
                clock.show(&mut report);
            }
            if controls.is_paused() {
                let began = Instant::now();
                if clear_to_type(keys, controls, &mut report).is_none() {
                    return report(Event::Stopped);
                }
                pressed += began.elapsed();
                due += began.elapsed();
                continue;
            }
            let left = due.saturating_duration_since(Instant::now());
            if left.is_zero() {
                break;
            }
            std::thread::sleep(left.min(SLICE));
        }
        clock.left_ms -= if finishing { plan::finish_ms(steps, i) } else { step.wait_ms } as f64;
        clock.show(&mut report);
    }
    report(Event::Finished);
}
#[cfg(test)]
mod tests {
    use super::*;
    use crate::plan::{TypingOptions, build};

    #[derive(Default)]
    struct Fake {
        keys: Vec<Key>,
        not_ready: std::ops::Range<usize>,
        checks: usize,
        fail_at: Option<usize>,
        stop_at: Option<(usize, Controls)>,
        finish_at: Option<(usize, Controls)>,
    }

    impl Keyboard for Fake {
        fn press(&mut self, key: Key) -> Result<(), String> {
            if self.fail_at == Some(self.keys.len()) {
                return Err("blocked".into());
            }
            self.keys.push(key);
            if let Some((n, flag)) = &self.stop_at
                && self.keys.len() == *n
            {
                flag.stop();
            }
            if let Some((n, flag)) = &self.finish_at
                && self.keys.len() == *n
            {
                flag.finish_now();
            }
            Ok(())
        }
        fn ready(&mut self) -> bool {
            self.checks += 1;
            !self.not_ready.contains(&self.checks)
        }
    }

    fn steps(text: &str, wpm: u32) -> Vec<Step> {
        let o = TypingOptions { wpm, realism: false, error_rate: 0, ..Default::default() };
        build(text, &o, &mut fastrand::Rng::with_seed(1), |_, _| 0.0)
    }

    fn play(fake: &mut Fake, stop: &Controls, text: &str) -> Vec<Event> {
        let mut events = Vec::new();
        run(&steps(text, 600), fake, stop, |e| events.push(e));
        events
    }

    #[test]
    fn types_everything_and_finishes() {
        let mut f = Fake::default();
        let events = play(&mut f, &Controls::default(), "hi there");
        assert_eq!(f.keys.len(), 8);
        assert_eq!(events.last(), Some(&Event::Finished));
        assert!(events.contains(&Event::Progress(100)));
    }

    #[test]
    fn pauses_while_another_window_is_in_front_and_loses_nothing() {
        let mut f = Fake { not_ready: 3..5, ..Default::default() };
        let events = play(&mut f, &Controls::default(), "abcdef");
        assert_eq!(f.keys.len(), 6);
        let paused = events.iter().position(|e| *e == Event::Paused).unwrap();
        assert!(events[paused..].contains(&Event::Resumed));
    }

    #[test]
    fn stop_takes_effect_before_the_next_key() {
        let stop = Controls::default();
        let mut f = Fake { stop_at: Some((2, stop.clone())), ..Default::default() };
        assert_eq!(play(&mut f, &stop, "abcdef").last(), Some(&Event::Stopped));
        assert_eq!(f.keys.len(), 2);
    }

    #[test]
    fn a_blocked_key_is_reported() {
        let mut f = Fake { fail_at: Some(1), ..Default::default() };
        assert_eq!(play(&mut f, &Controls::default(), "abc").last(), Some(&Event::Failed("blocked".into())));
    }

    /// Types for a few seconds at each speed. The runs overlap to save time.
    #[test]
    fn real_time_is_within_3_percent_of_the_chosen_speed() {
        let sentence = "The quick brown fox jumps, then it naps. ";
        std::thread::scope(|scope| {
            for (wpm, natural) in [60, 120, 300].into_iter().flat_map(|w| [(w, false), (w, true)]) {
                scope.spawn(move || {
                    // Eight seconds of typing: long enough for the natural pauses to even out.
                    let text: String = sentence.chars().cycle().take(wpm as usize * 5 * 8 / 60).collect();
                    let o = TypingOptions { wpm, realism: natural, error_rate: if natural { 4 } else { 0 }, ..Default::default() };
                    let plan = build(&text, &o, &mut fastrand::Rng::with_seed(1), |_, _| 0.0);
                    let start = Instant::now();
                    run(&plan, &mut Fake::default(), &Controls::default(), |_| {});
                    let real = text.len() as f32 / 5.0 / (start.elapsed().as_secs_f32() / 60.0);
                    println!("set {wpm}, natural {natural}: {real:.1}");
                    assert!((real / wpm as f32 - 1.0).abs() < 0.03, "{wpm} words per minute (natural: {natural}) gave {real}");
                });
            }
        });
    }

    #[test]
    fn very_long_text_is_typed_to_the_end() {
        let text = "The quick brown fox.\n".repeat(5_000);
        let mut plan = steps(&text, 600);
        plan.iter_mut().for_each(|s| s.wait_ms = 0.0);
        let (mut f, mut events) = (Fake::default(), Vec::new());
        run(&plan, &mut f, &Controls::default(), |e| events.push(e));
        assert_eq!(f.keys.len(), text.chars().count());
        // Progress goes 1, 2, 3 ... 100, then the run ends.
        let expected: Vec<Event> = (1..=100).map(Event::Progress).chain([Event::Finished]).collect();
        assert_eq!(events, expected);
    }

    /// Presses Stop a moment after `during` happens. Returns how long the run took to end.
    fn stop_during(during: Event, mut f: Fake, plan: &[Step]) -> (Duration, usize, Vec<Event>) {
        let (stop, mut events) = (Controls::default(), Vec::new());
        let button = stop.clone();
        let (happened, wait) = std::sync::mpsc::channel();
        let presser = std::thread::spawn(move || {
            wait.recv().unwrap();
            std::thread::sleep(Duration::from_millis(60));
            let pressed = Instant::now();
            button.stop();
            pressed
        });
        run(plan, &mut f, &stop, |e| {
            if e == during {
                happened.send(()).unwrap();
            }
            events.push(e);
        });
        drop(happened);
        let ended = Instant::now();
        (ended.saturating_duration_since(presser.join().unwrap()), f.keys.len(), events)
    }

    /// Runs a plan and lets `act` press buttons when events arrive.
    fn run_with(plan: &[Step], f: &mut Fake, mut act: impl FnMut(&Event, &Controls)) -> Vec<Event> {
        let (controls, mut events) = (Controls::default(), Vec::new());
        run(plan, f, &controls.clone(), |e| {
            act(&e, &controls);
            events.push(e);
        });
        events
    }

    fn later(controls: &Controls, ms: u64, press: fn(&Controls)) {
        let controls = controls.clone();
        std::thread::spawn(move || {
            std::thread::sleep(Duration::from_millis(ms));
            press(&controls);
        });
    }

    fn typed(f: &Fake) -> String {
        let mut out = String::new();
        for k in &f.keys {
            match k {
                Key::Char(c) => out.push(*c),
                Key::Enter => out.push('\n'),
                Key::Backspace => drop(out.pop()),
                Key::ClearIndent => {}
            }
        }
        out
    }

    #[test]
    fn pause_holds_the_next_key_and_resume_carries_on() {
        let (mut f, start) = (Fake::default(), Instant::now());
        let events = run_with(&steps("abcdef", 600), &mut f, |e, c| match e {
            Event::Progress(50) => c.pause(true),
            Event::Held => later(c, 300, |c| c.pause(false)),
            _ => {}
        });
        assert_eq!(typed(&f), "abcdef");
        assert!(start.elapsed() >= Duration::from_millis(300));
        let held = events.iter().position(|e| *e == Event::Held).unwrap();
        assert_eq!(events[held + 1], Event::Resumed, "no key is pressed during the pause");
        assert!(!events[..held].contains(&Event::Progress(66)));
        assert_eq!(events.last(), Some(&Event::Finished));
    }

    #[test]
    fn pause_works_in_the_middle_of_a_long_wait_and_keeps_the_rest_of_it() {
        let mut plan = steps("ab", 600);
        plan[0].wait_ms = 400.0;
        let start = Instant::now();
        let events = run_with(&plan, &mut Fake::default(), |e, c| match e {
            Event::Progress(50) => later(c, 100, |c| c.pause(true)),
            Event::Held => later(c, 300, |c| c.pause(false)),
            _ => {}
        });
        assert_eq!(events.last(), Some(&Event::Finished));
        assert!(start.elapsed() >= Duration::from_millis(700), "took {:?}", start.elapsed());
    }

    #[test]
    fn a_resumed_run_still_waits_for_the_right_window() {
        let mut f = Fake { not_ready: 4..6, ..Default::default() };
        let events = run_with(&steps("abcdef", 600), &mut f, |e, c| match e {
            Event::Progress(50) => c.pause(true),
            Event::Held => later(c, 50, |c| c.pause(false)),
            _ => {}
        });
        let waits: Vec<_> = events.iter().filter(|e| matches!(e, Event::Held | Event::Paused | Event::Resumed)).collect();
        assert_eq!(waits, [&Event::Held, &Event::Paused, &Event::Resumed]);
        assert_eq!(typed(&f), "abcdef");
    }

    #[test]
    fn stop_works_while_the_user_paused() {
        let (controls, mut f) = (Controls::default(), Fake::default());
        controls.pause(true);
        let button = controls.clone();
        let mut events = Vec::new();
        let start = Instant::now();
        run(&steps("abc", 600), &mut f, &controls, |e| {
            if e == Event::Held {
                later(&button, 50, Controls::stop);
            }
            events.push(e);
        });
        assert!(start.elapsed() < Duration::from_millis(300));
        assert!(f.keys.is_empty());
        assert_eq!(events[events.len() - 2..], [Event::Held, Event::Stopped]);
    }

    #[test]
    fn finish_now_types_the_rest_quickly_and_correctly() {
        let text = "The quick brown fox jumps, then naps. ".repeat(4);
        let o = TypingOptions { wpm: 60, error_rate: 15, ..Default::default() };
        // Pressing it after any key must be safe, even between a mistake and its correction.
        for seed in 0..4 {
            let plan = build(&text, &o, &mut fastrand::Rng::with_seed(seed), |_, _| 0.0);
            for press_at in [1, plan.iter().position(Step::is_mistake).unwrap() + 1] {
                let (controls, mut f) = (Controls::default(), Fake::default());
                f.finish_at = Some((press_at, controls.clone()));
                let (start, mut events) = (Instant::now(), Vec::new());
                let mut quick = plan.clone();
                quick[..press_at].iter_mut().for_each(|s| s.wait_ms = s.wait_ms.min(5.0));
                run(&quick, &mut f, &controls, |e| events.push(e));
                assert_eq!(typed(&f), text);
                assert!(f.keys.iter().filter(|k| **k == Key::Backspace).count() <= press_at, "no new mistakes");
                assert!(start.elapsed() < Duration::from_secs(6), "took {:?}", start.elapsed());
                assert_eq!(events.last(), Some(&Event::Finished));
            }
        }
    }

    #[test]
    fn finish_now_ends_a_pause_and_cuts_a_long_wait_short() {
        let mut plan = steps("abc", 600);
        plan[0].wait_ms = 30_000.0;
        plan[1].wait_ms = 30_000.0;
        let start = Instant::now();
        let events = run_with(&plan, &mut Fake::default(), |e, c| match e {
            Event::Progress(33) => later(c, 50, |c| c.pause(true)),
            Event::Held => later(c, 50, Controls::finish_now),
            _ => {}
        });
        assert!(start.elapsed() < Duration::from_secs(2), "took {:?}", start.elapsed());
        assert!(events.contains(&Event::Resumed));
        assert_eq!(events.last(), Some(&Event::Finished));
    }

    #[test]
    fn stop_wins_over_finish_now() {
        let mut f = Fake::default();
        let events = run_with(&steps(&"a".repeat(200), 60), &mut f, |e, c| {
            if *e == Event::Progress(1) {
                c.finish_now();
                later(c, 100, Controls::stop);
            }
        });
        assert_eq!(events.last(), Some(&Event::Stopped));
        assert!(f.keys.len() < 100, "typed {}", f.keys.len());
    }

    #[test]
    fn the_time_left_counts_down_and_drops_when_finishing() {
        let left = |events: &[Event]| -> Vec<u32> {
            events.iter().filter_map(|e| if let Event::TimeLeft(s) = e { Some(*s) } else { None }).collect()
        };
        // 30 characters at 120 words per minute take 3 seconds.
        let events = run_with(&steps(&"a".repeat(30), 120), &mut Fake::default(), |_, _| {});
        assert_eq!(left(&events), [3, 2, 1, 0]);
        let events = run_with(&steps(&"a".repeat(100), 60), &mut Fake::default(), |e, c| {
            if *e == Event::Progress(1) {
                c.finish_now();
            }
        });
        assert_eq!(left(&events), [20, 2, 1, 0]);
    }

    #[test]
    fn stop_works_in_the_middle_of_a_long_pause() {
        let mut plan = steps("ab", 600);
        plan[0].wait_ms = 30_000.0;
        let (delay, keys, events) = stop_during(Event::Progress(50), Fake::default(), &plan);
        assert!(delay < Duration::from_millis(250), "took {delay:?}");
        assert_eq!(keys, 1);
        assert_eq!(events.last(), Some(&Event::Stopped));
    }

    #[test]
    fn stop_works_while_paused_for_another_window() {
        let away = Fake { not_ready: 2..usize::MAX, ..Default::default() };
        let (delay, keys, events) = stop_during(Event::Paused, away, &steps("abc", 600));
        assert!(delay < Duration::from_millis(250), "took {delay:?}");
        assert_eq!(keys, 1);
        assert_eq!(events[events.len() - 2..], [Event::Paused, Event::Stopped]);
    }
}
