//! Plays a list of keystrokes on its own thread, with pause and stop.

use crate::plan::{Key, Step};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

/// Longest nap between checks of the stop button.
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
    Paused,
    Resumed,
    Finished,
    Stopped,
    Failed(String),
}

#[derive(Clone, Default)]
pub struct StopFlag(Arc<AtomicBool>);

impl StopFlag {
    pub fn stop(&self) {
        self.0.store(true, Ordering::Relaxed);
    }
    pub fn is_stopped(&self) -> bool {
        self.0.load(Ordering::Relaxed)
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

pub fn run(steps: &[Step], keys: &mut dyn Keyboard, stop: &StopFlag, mut report: impl FnMut(Event)) {
    let total = steps.iter().filter(|s| s.counts).count().max(1);
    let mut done = 0;
    let mut percent = 0;
    // Each key is due at a fixed time, so a late wake-up never adds up.
    let mut due = Instant::now();

    for step in steps {
        if stop.is_stopped() {
            return report(Event::Stopped);
        }
        if !keys.ready() {
            report(Event::Paused);
            loop {
                if !stop.sleep_until(Instant::now() + RESUME_DELAY) {
                    return report(Event::Stopped);
                }
                if keys.ready() {
                    break;
                }
            }
            report(Event::Resumed);
            due = Instant::now();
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
        due += Duration::from_secs_f32(step.wait_ms / 1000.0);
        if !stop.sleep_until(due) {
            return report(Event::Stopped);
        }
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
        stop_at: Option<(usize, StopFlag)>,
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

    fn play(fake: &mut Fake, stop: &StopFlag, text: &str) -> Vec<Event> {
        let mut events = Vec::new();
        run(&steps(text, 600), fake, stop, |e| events.push(e));
        events
    }

    #[test]
    fn types_everything_and_finishes() {
        let mut f = Fake::default();
        let events = play(&mut f, &StopFlag::default(), "hi there");
        assert_eq!(f.keys.len(), 8);
        assert_eq!(events.last(), Some(&Event::Finished));
        assert!(events.contains(&Event::Progress(100)));
    }

    #[test]
    fn pauses_while_another_window_is_in_front_and_loses_nothing() {
        let mut f = Fake { not_ready: 3..5, ..Default::default() };
        let events = play(&mut f, &StopFlag::default(), "abcdef");
        assert_eq!(f.keys.len(), 6);
        let paused = events.iter().position(|e| *e == Event::Paused).unwrap();
        assert!(events[paused..].contains(&Event::Resumed));
    }

    #[test]
    fn stop_takes_effect_before_the_next_key() {
        let stop = StopFlag::default();
        let mut f = Fake { stop_at: Some((2, stop.clone())), ..Default::default() };
        assert_eq!(play(&mut f, &stop, "abcdef").last(), Some(&Event::Stopped));
        assert_eq!(f.keys.len(), 2);
    }

    #[test]
    fn a_blocked_key_is_reported() {
        let mut f = Fake { fail_at: Some(1), ..Default::default() };
        assert_eq!(play(&mut f, &StopFlag::default(), "abc").last(), Some(&Event::Failed("blocked".into())));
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
                    run(&plan, &mut Fake::default(), &StopFlag::default(), |_| {});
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
        run(&plan, &mut f, &StopFlag::default(), |e| events.push(e));
        assert_eq!(f.keys.len(), text.chars().count());
        // Progress goes 1, 2, 3 ... 100, then the run ends.
        let expected: Vec<Event> = (1..=100).map(Event::Progress).chain([Event::Finished]).collect();
        assert_eq!(events, expected);
    }

    /// Presses Stop a moment after `during` happens. Returns how long the run took to end.
    fn stop_during(during: Event, mut f: Fake, plan: &[Step]) -> (Duration, usize, Vec<Event>) {
        let (stop, mut events) = (StopFlag::default(), Vec::new());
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
