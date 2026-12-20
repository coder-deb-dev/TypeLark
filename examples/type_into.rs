//! Test tool: types a file into one window, using the real keyboard code.
//! It only ever types while exactly that window is in front.
//!
//! cargo run --example type_into -- WINDOW_HANDLE FILE WPM [code] [vm] [natural]

#[allow(dead_code)]
#[path = "../src/platform/mod.rs"]
mod platform;

use notchtype::{plan, typer};

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let has = |name: &str| args.iter().any(|a| a == name);
    let target = args[0].parse().expect("a window handle");
    let text = plan::clean_text(&std::fs::read_to_string(&args[1]).expect("a text file"));
    let options = plan::TypingOptions {
        wpm: args[2].parse().expect("a speed"),
        error_rate: if has("natural") { 4 } else { 0 },
        realism: has("natural"),
        code_mode: has("code"),
        vm_keys: has("vm"),
        ..Default::default()
    };
    let steps = plan::build(&text, &options, &mut fastrand::Rng::new(), |_, _| 0.0);
    let stop = typer::StopFlag::default();
    let limit = stop.clone();
    std::thread::spawn(move || {
        std::thread::sleep(std::time::Duration::from_secs(40));
        limit.stop();
    });
    typer::run(&steps, &mut platform::SystemKeyboard::new(target, options.vm_keys), &stop, |e| {
        if !matches!(e, typer::Event::Progress(_)) {
            println!("{e:?}");
        }
    });
}
