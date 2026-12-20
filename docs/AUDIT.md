# Audit of NotchType v1.1.8

Audited at upstream commit `f3f60eaec7e1110c399e0de601f36167b97f06f5`, on 2026-12-19.

**Decision:** rewrite in Rust with a native UI. The UI library is not chosen yet.

## Baseline measurements

Windows 11, Ryzen 9 270 (16 threads), 15 GB RAM. CPU is a share of one core.
The scripts are in `benchmark/`.

| | From source | Original .exe |
|---|---|---|
| Startup to visible window (4 launches) | 1.58-1.87 s | 7.84 s first, then 4.09-4.21 s |
| Idle RAM, private / total | 53 / 126 MB | 50 / 128 MB |
| Idle CPU over 20 s | 0.0% | 0.0% |
| Typing at 95 WPM (one run) | 1.6% CPU, 53 / 120 MB | not measured |
| Typing at 300 WPM (one run) | 5.0% CPU, 51 / 116 MB | not measured |
| Typing at 300 WPM, hotkeys off (one run) | 3.5% CPU | not measured |

Download size is 48.6 MB, which unpacks to 120.6 MB in the temp folder on every launch.
That folder is left behind if the app is force-closed.

## Bugs confirmed by running the app

- Code mode, on by default, deletes line breaks in editors that do not auto-indent.
- Real speed is below the setting: 300 WPM gives 255, and 95 gives 79 with realism on.
- The text box does not grow: 10 lines still show as one.
- One sweep of the speed slider writes the settings file 57 times.
- A disabled plugin's code still runs at launch.

## Found by reading the code, not tested

- Typing follows the focus, so switching windows sends text and Enter to the new one.
- Pauses meant to follow punctuation are applied before it.
- Typing into an app running as administrator can fail silently.
- VM consoles that read hardware scan codes may ignore the Unicode key events used.
- F8 and Esc also reach the app being typed into.
- The clipboard is read on every run, even when no placeholder needs it.
- Plugins run in-process with full user access, and the .exe loads any `.py` file
  from a `plugins` folder beside it.
- Releases are unsigned and dependency versions are not pinned.
- macOS: Input Monitoring is never checked, and hotkeys start before permission is granted.

No telemetry or network calls were found.

## Requirements for the rewrite

1. Lower RAM and faster startup, with before/after numbers.
2. Per-app profiles: speed, error rate and plugins.
3. Customizable hotkeys and a settings UI.
4. Sandboxed plugins, or clear permission warnings.
5. Smooth animations, themes and a tray icon.
6. Non-technical onboarding, including macOS permissions.

Keep the original LICENSE and DISCLAIMER.md, credit the original author, add a
responsible-use section, and make no network calls.
