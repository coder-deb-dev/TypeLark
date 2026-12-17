# NotchType

A floating, always-on-top notch auto-typer for **Windows** and **macOS** with realistic human typing rhythm, customizable notch colors, hover-to-open animations, and a built-in Python plugin system.

## Features

- **Floating Top-Center Notch** — Rests as a sleek blank pill at the top center of your screen and smoothly expands when hovered.
- **Customizable Notch Color** — Defaults to obsidian black (`#0A0A0C`) with preset swatches and a full custom color picker.
- **Humanized & High-Speed Typing** — Adjustable WPM, typo/error rate, realistic punctuation pauses, and start delay, plus presets (`Human`, `Robot`, `Turbo`).
- **Global Hotkeys** — Press `F8` to start typing into any focused window and `Esc` to stop immediately.
- **Python Plugin System** — Includes built-in plugins (*Smart IDE Code Typer*, *Dynamic Variables*, *Natural Essay Rhythm*) and an in-app editor for custom plugins.

## Download & Install (Windows & macOS)

Download the latest release from the **[Releases](https://github.com/ShawonPaul7/NotchType/releases)** page:

- **Windows:** Download `NotchType-Windows.exe` and double-click to run (no installer required).
- **macOS (Recommended — 1-line install, no Gatekeeper warning):** Run in Terminal:
  ```bash
  curl -fsSL https://raw.githubusercontent.com/ShawonPaul7/NotchType/main/install_macos.sh | bash
  ```
- **macOS (Manual download):** Download `NotchType-macOS.dmg`, open it, and drag **NotchType** into **Applications**.
  - **First launch (Gatekeeper warning):** Because NotchType is an open-source build without paid Apple Developer notarization, macOS may say it cannot verify the app is free of malware when downloaded through a browser. Open **System Settings → Privacy & Security**, scroll down, and click **Open Anyway** next to NotchType — or run `xattr -cr /Applications/NotchType.app` once in Terminal.
  - On first launch, macOS requires **Accessibility** and **Input Monitoring** permissions (*System Settings → Privacy & Security*) so global hotkeys and typing work across apps.

## Run from Source

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
python main.py
```

## Build Locally

- **Windows:** Run `build_windows.bat` (outputs `dist/NotchType.exe`)
- **macOS:** Run `./build_macos.sh` (outputs `dist/NotchType.app`)

## Disclaimer

NotchType is provided **"as is"** with no warranties of any kind. The owner and contributors are **not responsible or liable** for anything you do with this application, any modifications you make to it, any custom or third-party plugins you add or run, or any damages, losses, or consequences arising from its use. See [DISCLAIMER.md](DISCLAIMER.md) for full details.

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
