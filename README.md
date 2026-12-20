# NotchType

A small notch at the top of your screen that types text for you, one key at a time, into any app. For **Windows** and **macOS**.

Useful for live demos and recorded tutorials, for virtual machines and remote desktops where pasting doesn't work, and for people who find typing hard or painful.

This is a rewrite in Rust of the original [NotchType by ShawonPaul7](https://github.com/ShawonPaul7/NotchType). The idea, the look and the typing rhythm come from that project.

## Features

- **The notch.** Click it, paste your text, press `F8`, and click where the text should go. Press `Esc` to stop before the next letter.
- **Your own shortcuts.** Change both keys in Settings. `Esc` is only taken while NotchType is typing.
- **Settings for each app.** Type slowly with the odd corrected typo in a chat app, and fast without any in a code editor.
- **Pauses by itself** when you switch windows or hold Ctrl, Alt, Shift or the Windows key, and continues when you come back.
- **Code editor mode** for editors that indent new lines by themselves, and **virtual machine mode** for windows that only understand real key codes.
- **Placeholders:** `{{date}}`, `{{time}}`, `{{day}}`, `{{clipboard}}` and `{{rand4}}` (four random digits).
- **Restricted plugins.** Small scripts that can change the text or its rhythm, but can't open files, go online or read your clipboard. None runs until you allow it. See [Writing a plugin](docs/PLUGINS.md).
- **Four themes**, smooth animations you can turn off, and an icon near the clock.
- **Private.** No accounts, no tracking, no internet access at all. The text you paste is never saved to disk.

## Install

Get the latest version from the [Releases page](../../releases).

**Windows:** download `NotchType-Windows.exe` and open it. There is nothing to install. Windows may warn about an unknown publisher, because the program isn't signed with a paid certificate. Choose **More info**, then **Run anyway**.

**macOS:** open `NotchType-macOS.dmg` and drag NotchType to Applications. If your Mac refuses to open it, go to **System Settings > Privacy & Security** and choose **Open Anyway**. The welcome guide then helps you switch on **Accessibility**, which macOS requires for any app that types. Input Monitoring is no longer needed.

To remove it, delete the program and its settings folder: `%APPDATA%\NotchType` on Windows, `~/Library/Application Support/NotchType` on a Mac.

## Compared with the original

<!-- BENCHMARK -->

## Build it yourself

Install [Rust](https://rustup.rs), then:

```
cargo test
cargo build --release
```

The program appears in `target/release`. `docs/AUDIT.md` describes what was measured and changed, and `legacy/` holds the original Python version.

## Responsible use

Please follow the rules of your school, workplace and the websites you use; some don't allow automated typing. NotchType is not made for cheating or for getting around systems that check whether a person is typing. [DISCLAIMER.md](DISCLAIMER.md) has the details.

## Credits and license

Original NotchType by [ShawonPaul7](https://github.com/ShawonPaul7) and the NotchType contributors. This version by Coder-DEB. Both are under the [MIT License](LICENSE).

The interface is [made with Slint](https://slint.dev), used under its royalty-free license.
