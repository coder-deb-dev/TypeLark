# TypeLark

A small notch at the top of your screen that types text for you, one key at a time, into any app. For **Windows** and **macOS**.

Useful for live demos and recorded tutorials, for virtual machines and remote desktops where pasting doesn't work, and for people who find typing hard or painful.

This is a rewrite in Rust of the original [NotchType by ShawonPaul7](https://github.com/ShawonPaul7/NotchType). The idea, the look and the typing rhythm come from that project.

<a href="https://slint.dev">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/MadeWithSlint-dark.svg">
    <img src="docs/MadeWithSlint-light.svg" alt="#MadeWithSlint" height="64">
  </picture>
</a>

## Features

- **The notch.** Click it, paste your text, press `F8`, and click where the text should go. Press `Esc` to stop before the next letter.
- **Your own shortcuts.** Change every key in Settings. `Esc` and `F9` are only taken while TypeLark is typing.
- **Type what you copied.** Press `Shift+F8` in any window and TypeLark types your clipboard there after a short countdown.
- **Snippets.** Save texts you use often, each with its own shortcut if you like. They are stored as plain text, so don't save passwords in them.
- **You stay in control.** While it types, the notch shows the time left, a **Pause** button (or press `F9`) and **Finish now**, which types the rest at top speed.
- **Settings for each app.** Type slowly with the odd corrected typo in a chat app, and fast without any in a code editor.
- **Pauses by itself** when you switch windows or hold Ctrl, Alt, Shift or the Windows key, and continues when you come back.
- **Code editor mode** for editors that indent new lines by themselves, and **virtual machine mode** for windows that only understand real key codes.
- **Placeholders:** `{{date}}`, `{{time}}`, `{{day}}`, `{{clipboard}}` and `{{rand4}}` (four random digits).
- **Restricted plugins.** Small scripts that can change the text or its rhythm, but can't open files, go online or read your clipboard. None runs until you allow it. See [Writing a plugin](docs/PLUGINS.md).
- **Four themes** with previews, smooth animations you can turn off, and an icon near the clock.
- **Private.** No accounts, no tracking, no internet access at all. The text you paste or copy is never saved to disk; only the snippets you choose to save are.

## Install

Get the latest version from the [Releases page](../../releases).

**Windows:** download `TypeLark-Windows.exe` and open it. There is nothing to install. Windows may warn about an unknown publisher, because the program isn't signed with a paid certificate. Choose **More info**, then **Run anyway**.

**macOS (experimental):** this version passes its automatic tests on a Mac, but nobody has used it on one yet. If you try it, [this checklist](docs/MAC-TEST-CHECKLIST.md) shows what to look for. Open `TypeLark-macOS.dmg` and drag TypeLark to Applications. If your Mac refuses to open it, go to **System Settings > Privacy & Security** and choose **Open Anyway**. The welcome guide then helps you switch on **Accessibility**, which macOS requires for any app that types. Input Monitoring is no longer needed.

To remove it, delete the program and its settings folder: `%APPDATA%\TypeLark` on Windows, `~/Library/Application Support/TypeLark` on a Mac.

[The guide](docs/GUIDE.md) explains every feature in more detail.

## Compared with the original

Measured on one Windows 11 laptop, comparing the released programs. "First start" is the first launch after the file is new to the computer, when Windows checks it for viruses.

| | Original 1.1.8 | This version |
|---|---|---|
| First start | 7.84 s | 0.76 s |
| Later starts | 4.1-4.2 s | 0.1 s |
| Memory, its own / in total | 50 / 128 MB | 3.6 / 21.6 MB |
| Processor use while waiting | 0.0% | 0.0% |
| Program size | 48.6 MB, unpacks 120.6 MB at every start | 10.8 MB, unpacks nothing |
| Real speed when set to 300 words per minute* | 255 | 304 |
| Processor use while typing at 300* | 5.0% of one core | 4.4-4.8% of one core |

\* The original was measured running from its source code. Processor use while typing is about the same in both: most of it is the cost of sending keys. Each typing figure comes from only one or two short runs.

The scripts are in [`benchmark/`](benchmark), and the full notes on the original are in [docs/AUDIT.md](docs/AUDIT.md). The Mac version has not been measured. The figures come from a build made shortly before version 2.0.0.

## Build it yourself

Install [Rust](https://rustup.rs), then:

```
cargo test
cargo build --release
```

The program appears in `target/release`. `docs/AUDIT.md` describes what was measured and changed, and `legacy/` holds the original Python version.

## Responsible use

Please follow the rules of your school, workplace and the websites you use; some don't allow automated typing. TypeLark is not made for cheating or for getting around systems that check whether a person is typing. [DISCLAIMER.md](DISCLAIMER.md) has the details.

## Credits and license

Original NotchType by [ShawonPaul7](https://github.com/ShawonPaul7) and the NotchType contributors. This version by Coder-DEB. Both are under the [MIT License](LICENSE).

The interface is [made with Slint](https://slint.dev), used under its royalty-free license. The #MadeWithSlint logo is by SixtyFPS GmbH, under [CC BY-ND 4.0](https://creativecommons.org/licenses/by-nd/4.0/).
