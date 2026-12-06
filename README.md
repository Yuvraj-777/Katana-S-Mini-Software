# Katana S Mini Companion

A small Windows desktop app for controlling the lighting on the **EvoFox Katana S Mini** over its wired USB connection. It also provides optional Windows keyboard shortcuts and host-side Windows-key/layout controls in the same scrollable window.

> **Unofficial fan-made software. This project is not affiliated with or endorsed by EvoFox/Amkette.**
>
> **Wired USB mode only. Wireless/Bluetooth/2.4 GHz control is not currently supported.**

## What it can do

- Send the keyboard's 18 built-in lighting effect modes.
- Turn the backlight on or off from the app and restore the selected effect when turning it on.
- Adjust effect speed and brightness across five levels each.
- Save the last selected effect, speed, brightness, and light state locally.
- Provide Windows shortcut buttons for Search, Copilot, the emoji picker, screenshot capture, media playback, volume, and Display Settings.
- Temporarily block the Windows key or swap the Windows and Alt keys in software.
- Show a vertical scrollbar for the full controls page; the mouse wheel also scrolls the page.

The effect patterns and colors are built into the keyboard firmware. The app selects those modes; it does not provide per-key RGB editing or a custom solid-color picker.

## Compatibility and connection

- **Keyboard:** EvoFox Katana S Mini, USB VID/PID `1A2C:7F70`.
- **Connection:** wired USB only. Wireless/Bluetooth/2.4 GHz control is not currently supported.
- **Computer:** Windows 10 or 11.
- **Runtime:** Python 3.10 or newer with Tkinter. No third-party Python packages are required.

Connect the keyboard directly by USB before changing its lighting. The app uses the keyboard's vendor HID lighting interface (report ID 7). If Windows cannot find that interface, reconnect the keyboard and try again.

## Setup and launch

1. Install Python 3 for Windows from [python.org](https://www.python.org/downloads/windows/) and make sure the Python launcher (`py`) or `python` command is available. The standard Windows Python installer includes Tkinter.
2. Clone or download this repository:

   ```powershell
   git clone https://github.com/Yuvraj-777/Katana-S-Mini-Software.git
   cd Katana-S-Mini-Software
   ```

3. Connect the Katana S Mini with its USB cable.
4. Double-click **Launch Katana Companion.bat**, or run:

   ```powershell
   py -3 katana_companion.py
   ```

   If the `py` command is unavailable, use `python katana_companion.py`.

No installation, administrator access, or internet connection is needed after Python is installed.

## Using the app

### Lighting

- Click **LIGHT ON** or **LIGHT OFF** to control the backlight from the app.
- Click one of the 18 effect buttons to select and apply that firmware effect.
- Move **Effect speed** or **Brightness** to one of five levels. Changes apply automatically; **Apply speed and brightness** is also available.
- The selected controls and power state are saved to `katana_settings.json` beside the app. That file is local configuration and is intentionally excluded from Git.

### Software shortcuts and keyboard options

- **Lock Windows key** temporarily blocks physical Windows-key presses at the Windows software level. Click **Unlock Windows key** to restore them.
- **Windows layout** passes the normal Windows/Alt key layout through.
- **macOS layout** swaps the Windows and Alt keys in software to approximate the common Mac modifier positions.
- Shortcut buttons request the named Windows action. Copilot opens only if a compatible Copilot app/URI handler is installed.

The Windows-key lock and macOS layout use a temporary low-level Windows keyboard hook. Keep the app open while either mode is active. Closing the app releases the hook and restores the default Windows key behavior. These controls do not change keyboard firmware settings.

The app can show the state of **its own** Windows-key lock. The keyboard's Fn key and Fn+Win indicator are handled internally by keyboard firmware and do not report their lock-light state to this app over USB. For that reason, the app cannot mirror a lock change made directly with Fn+Win or turn on the keyboard's physical lock indicator.

## Known limitations

- Lighting control requires the wired USB HID interface; wireless modes are unsupported.
- The app selects firmware-provided effects. Custom per-key colors and an arbitrary single-color mode are not exposed by the interface used here.
- Firmware-only actions such as a factory reset or physical connection-mode switch must be done on the keyboard itself.
- The Windows-key lock/layout features affect the computer while this app is open; they are not written to the keyboard.
- This has been exercised with the available keyboard and USB report captures, but other hardware revisions may behave differently.

## Troubleshooting

- **Keyboard not found:** connect it by USB, close other keyboard-control software, then reopen this app.
- **Lighting changes are not visible:** try another effect and a higher brightness level, then use **LIGHT ON**. Some keyboard revisions may ignore unsupported USB report types.
- **Windows-key lock/layout does not take effect:** make sure the app is still open and its status shows the requested mode. Windows may restrict a low-level hook when interacting with an elevated application.
- **No keyboard lock light appears:** this app cannot read or control the firmware-owned Fn+Win indicator; use the on-screen app status for the software lock it controls.
- **Launch fails:** install Python 3 with Tkinter, then run `py -3 katana_companion.py` from this folder to see the error.

## Repository contents

- `katana_companion.py` — application and USB HID/Windows shortcut implementation.
- `Launch Katana Companion.bat` — Windows launcher.
- `README.md` — setup, controls, compatibility, and troubleshooting.
- `.gitignore` — excludes local settings and generated Python files.

## License

This project is licensed under the MIT License; see [`LICENSE`](LICENSE).
