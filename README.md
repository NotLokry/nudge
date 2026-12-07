# Nudge

**Say it, and Nudge won't let you forget it.** A small, free, open-source reminder app for Windows
that lives in your tray. Speak or type a reminder, and Nudge gently nags you with a clean banner
until it's done. Speech recognition runs **on your PC**, and nothing about you is ever sent anywhere.

- 🎙️ **Voice or typing.** Press the mic and say *"call the dentist at 3"* or *"pay rent by Friday"*.
  Times are optional.
- 🔔 **Gentle, persistent nags.** Every 20–60 minutes (your choice), a banner lists what's still open.
  The longer you ignore something, the more often it comes back.
- ⏰ **On-time reminders, deadlines and repeats.** *"at 15:30"*, *"tomorrow morning"*,
  *"by Dec 20"*, *"every weekday"*, *"every 3 days"*.
- 🎮 **Polite.** It never pops up over full-screen games or videos, during quiet hours or (optionally)
  at weekends.
- ★ **Stars, streaks and links.** Pin what matters, see your 🔥 streak on habits, and click links
  inside reminders.
- 🎨 **Made to look good.** Apple-style design, dark or light, your accent colour, see-through or
  frosted glass, and nine banner positions with animations.
- 🔒 **Private by design.** No account, no cloud, no analytics, no ads. See the [Privacy Policy](PRIVACY.md).
- 📦 **Portable.** Unzip and run. Everything it saves stays in its own folder.

---

## Contents

- [Download and install](#download-and-install)
- [How to use](#how-to-use)
- [What you can say](#what-you-can-say)
- [Settings](#settings)
- [Your data](#your-data)
- [Updating](#updating)
- [Troubleshooting](#troubleshooting)
- [Reporting a problem](#reporting-a-problem)
- [Linux (experimental)](#linux-experimental)
- [Building from source](#building-from-source)
- [How it works](#how-it-works)
- [License and legal](#license-and-legal)

---

## Download and install

1. Go to **[Releases](https://github.com/NotLokry/nudge/releases/latest)** and download **one** file:

   | File | For | Size |
   |---|---|---|
   | `Nudge-<version>-windows-gpu.zip` | PCs with an **NVIDIA** graphics card (fastest voice input) | ~1.3 GB zip, 2 GB unzipped |
   | `Nudge-<version>-windows-cpu.zip` | **Every other PC** (voice input takes a second or two longer) | ~115 MB zip, ~280 MB unzipped |

2. **Unzip it somewhere permanent**, for example `Documents\Nudge`. Your reminders are saved inside
   this folder, so don't run it from inside the zip or from a temporary folder.
3. Double-click **`Nudge.exe`**. A coloured dot appears in the tray, next to the clock. If you don't
   see it, look under **^**. A short welcome guide opens the first time.

Nudge adds itself to the Start menu and starts with Windows. You can turn startup off in Settings.

**"Windows protected your PC"?** Nudge isn't code-signed (signing costs money every year), so
SmartScreen warns about it the first time. Click **More info → Run anyway**. You can check what Nudge
does by reading this repository or [building it yourself](#building-from-source).

**Requirements:** Windows 10 or 11 (64-bit). The Microsoft Edge WebView2 Runtime is built into
Windows 11; on Windows 10, install it from Microsoft if the window stays blank. You need a microphone
for voice input, and about 500 MB of free space for the speech model. The GPU download needs an
NVIDIA card with a recent driver.

## How to use

### Adding reminders
- Click the coloured dot in the tray to open Nudge.
- Click the **microphone**, say the reminder, then click it again (recording stops by itself after
  60 s). Or type in the **New reminder** box and press **Enter**.
- The first time, Nudge downloads its speech model (~480 MB, once) and shows the progress. Typing
  works meanwhile.
- New reminders show their time or deadline under the text. **Check it**, and click the text to fix
  anything that was misheard. The edit box shows the time as words, like *"Call mum tomorrow at
  18:00"*, and changing those words changes the time.

### Getting nudged
- A slim **banner** appears every so often, at the top of your screen by default, listing what's
  still open:
  - **○** next to an item marks it done.
  - **Snooze all 1h** quiets everything except ★ starred reminders.
  - **Dismiss** hides the banner until the next nag.
  - **Open** shows the main window.
- Reminders with a **time** get their own banner (with an optional sound) when they're due.
- Once a day, the first time Nudge runs after quiet hours, a **morning summary** lists the day.
- Nothing appears over **full-screen** games or videos, or during **quiet hours** (23:00–08:00 by
  default). Pending banners show up as soon as that ends.

### In the main window
- **○** marks a reminder done. Done items move to **Completed**; tick one there to bring it back.
- Hover a reminder for:
  - **☆ star:** sorts first, and Snooze all skips it;
  - **🕑 snooze:** 30 min, 1 h, 3 h, or until tomorrow morning;
  - **✏️ edit**, **clear time**, **✕ delete**.
- **Later** holds snoozed reminders and repeating ones waiting for their next day.
- Links in reminders (`https://…`) are clickable.
- Repeating reminders show your streak, e.g. *↻ daily · 🔥 6 days*.
- The **red ●** hides the window (Nudge keeps running), and the **yellow ●** minimises it. To quit
  for real, right-click the tray icon → **Quit**.
- The tray icon's right-click menu has **Open**, **Record**, **Pause nags 1h** and **Quit**.

## What you can say

Times, deadlines and repeats are recognised **in English**. Everything else becomes the reminder's
text. "Remind me to…" at the start is dropped.

| Kind | Examples | Result |
|---|---|---|
| A time today | *at 3*, *at 3pm*, *at 15:30*, *at 3.30*, *at 3 o'clock*, *at noon* | due at that time. 1–7 without am/pm means afternoon; a time that has passed means tomorrow |
| Relative | *in 20 minutes*, *in 2 hours*, *in an hour*, *in half an hour*, *in 5 mins* | due then |
| A day | *tomorrow*, *tonight*, *this evening*, *tomorrow morning*, *on Friday*, *next Tuesday*, *on 2026-12-20* | morning 09:00, afternoon 14:00, evening 19:00, tonight 20:00; a day without a time means 09:00 |
| Day and time | *tomorrow at 3*, *on Friday at 5*, *next Monday at 9am* | that day at that time |
| **Deadline** | *by Friday*, *by tomorrow*, *by 5pm*, *by Dec 20*, *by 20th of January*, *by Friday at 3* | shows *due Fri*. It nags as usual and more often within 3 days and 24 hours, turns amber on the day, then shows *overdue* |
| **Repeat** | *every day*, *daily*, *every weekday*, *every Monday*, *every Monday and Wednesday*, *every 3 days*, *every day at 9* | comes back after you tick it. A missed one stays as a single overdue item |

## Settings

Open them with the **gear** next to the title. Every change applies and saves immediately.

| Group | Setting | What it does |
|---|---|---|
| Banner | Test banner | shows a sample now, so you can watch your changes live |
| | Show over fullscreen apps | off (default) = wait until you leave a full-screen game or video |
| | Screen | main screen, the screen with the mouse, or a specific monitor |
| | Position | nine places: top, middle or bottom × left, centre or right |
| | Animation | slide in from the nearest edge, fade, or none |
| | Hide automatically | never, or after 10, 30 or 60 seconds |
| | Size / Reminders shown | regular or compact; 3, 5 or 8 items |
| Nagging | Remind me every | the random gap, e.g. 20–60 min (never below 10) |
| | Nag more when ignored | old reminders shrink the gap toward the shortest time |
| | Quiet hours / Quiet on weekends | no banners then; due reminders wait |
| | Morning summary | once a day, on or off |
| Sound | Play a sound | off, timed reminders only, or every banner |
| | Sound / Volume | any Windows sound, with a preview; Nudge's own volume |
| Look | Theme | dark, light, or match Windows |
| | Accent colour | your Windows accent, five presets, or any custom colour |
| | Transparency / Background tint | off, see-through (text stays solid) or frosted glass |
| General | Start with Windows | adds or removes Nudge's startup entry |
| | Check for updates automatically | once a day, anonymously (see [Privacy](PRIVACY.md)) |
| | Updates | check now, or update when a new version is out |
| | Intro guide / Report a problem | show the welcome again; open a pre-filled GitHub issue |

The bottom of Settings shows the version, where your data is (with an **Open** button), and links to
the Terms, Privacy Policy and this guide.

## Your data

Everything stays on your PC, in the **`data`** folder next to `Nudge.exe`:
`data.json` (reminders, history and settings), `data.json.bak` (the previous good copy),
`nudge.log` (technical log) and `models\` (the speech model). If that folder can't be written to,
Nudge uses `%APPDATA%\Nudge` instead.

- **Move Nudge:** quit it (tray → Quit) and move the whole folder; start it again from the new place.
- **Back up:** copy `data\data.json`.
- **Uninstall:** turn off *Start with Windows*, quit, delete the folder and the Start-menu shortcut.
  That's everything.
- **Coming from an older install:** on first start, Nudge copies reminders from `%APPDATA%\Nudge`.

Details: [Privacy Policy](PRIVACY.md).

## Updating

Nudge checks for a new version once a day. If there is one, a bar says *"Nudge X is available"*.
Click **Update**: Nudge downloads the right build (GPU or CPU), closes, replaces its files (your
`data` folder is never touched) and starts again. You can also check any time in *Settings → General →
Updates*, or download a release yourself and unzip it over the old folder.

## Troubleshooting

| Problem | Fix |
|---|---|
| **No tray icon** | Look under **^** next to the clock. To keep it visible, drag it onto the taskbar. |
| **"Windows is blocking the microphone"** | Click **Open settings** in the message, and turn on *Microphone access* and *Let desktop apps access your microphone*. |
| **"Didn't catch that"** | Speak a little longer and closer to the mic. Check the right microphone is the Windows default (*Sound settings → Input*). |
| **Voice input stuck "getting ready"** | The first start downloads ~480 MB. If it says it couldn't download, check your internet and press **Retry**. |
| **No banners** | Check quiet hours or weekend quiet, a full-screen app, *Pause nags*, or snoozed reminders (see *Later*). **Test banner** in Settings shows one right away. |
| **Banner on the wrong screen** | *Settings → Banner → Screen*. |
| **Blank window (Windows 10)** | Install the Microsoft Edge WebView2 Runtime. |
| **Antivirus quarantined Nudge** | Unsigned apps built with PyInstaller are sometimes flagged by mistake. Restore it and add an exception, or build it yourself. |
| **Something else** | [Report a problem](#reporting-a-problem). |

## Reporting a problem

*Settings → General → Report a problem* opens a **new GitHub issue** in your browser, already filled
with your Nudge version, Windows version and the last lines of the log (your user folder is replaced
by `%USERPROFILE%`). Describe what happened, check you're happy with what's included, and submit. You
need a free GitHub account, and **issues are public**, so don't include private information. You can
also [open an issue](https://github.com/NotLokry/nudge/issues/new) directly.

## Linux (experimental)

A first, rough port for **KDE Plasma**. It hasn't been tested on a real Plasma desktop yet:
reports are very welcome. There's no download for Linux; run it from source:

```bash
git clone https://github.com/NotLokry/nudge.git
cd nudge
./install-linux.sh       # makes .venv, installs Nudge, adds it to the application menu
```

Then start **Nudge** from the application menu. Needs Python 3.12+. The script lists any optional
system packages it couldn't find (PortAudio for voice input, `xprop`, `paplay`).

What's different from Windows:

- **Window positions:** Wayland doesn't let apps place their own windows, so Nudge runs through
  XWayland (`QT_QPA_PLATFORM=xcb`). Set `QT_QPA_PLATFORM` yourself to override this.
- **Fullscreen:** Nudge sees fullscreen X11/XWayland windows (most games) and holds banners while
  Plasma's **Do Not Disturb** is on. A native-Wayland fullscreen window isn't detected.
- **Screen with the mouse:** on Wayland this is KWin's *active screen*, which follows the mouse or
  the focused window (System Settings → Window Management).
- **Theme and accent** come from your Plasma colour scheme and accent colour, which can follow
  your wallpaper. **Sounds** are Plasma's and freedesktop's, played with `paplay`/`pw-play`.
- **Data** lives in `~/.local/share/nudge`. **Start when you log in** adds
  `~/.config/autostart/nudge.desktop`.
- **Voice input** uses the CPU unless CUDA is set up system-wide. There's no microphone privacy
  check, and auto-update only links to the release page (`git pull` updates a source install).

## Building from source

Requires Windows, Python 3.14 (3.12+ should work) and Git.

```powershell
git clone https://github.com/NotLokry/nudge.git
cd nudge
py -3.14 -m venv .venv
.venv\Scripts\pip install -e .[dev]
.venv\Scripts\pytest -q                 # run the tests
.venv\Scripts\pythonw -m nudge          # run the app (data in %APPDATA%\Nudge)
```

Building the portable downloads:

```powershell
.venv\Scripts\pip install pyinstaller
powershell -File build.ps1              # -> dist\Nudge-<version>-windows-gpu.zip and -cpu.zip
```

See [`packaging/README.md`](packaging/README.md) for details. For testing beside a running copy, set
`NUDGE_DATA` (a scratch data file) and `NUDGE_PORT` (e.g. 47999). Test copies never touch the
startup entry.

## How it works

| Part | File | Job |
|---|---|---|
| Parser | `nudge/parser.py` | turns *"pay rent by Friday"* into text plus a time, deadline or repeat rule |
| Store | `nudge/store.py` | the JSON data file (atomic writes, backup, recovery), repeats, streaks |
| Scheduler | `nudge/schedule.py` | when to nag, escalation, quiet hours, the morning summary |
| Speech | `nudge/speech.py` | microphone recording and local Whisper transcription (GPU, falling back to CPU) |
| Windows glue | `nudge/winsys.py` | full-screen detection, monitors, sounds, startup entry, microphone privacy |
| Updates | `nudge/update.py` | GitHub Releases check, download and in-place install |
| Bridge | `nudge/api.py` | what the windows can call; formats labels |
| App | `nudge/app.py` | tray icon, main window, banner window, the reminder loop |
| UI | `nudge/ui/` | HTML, CSS and JavaScript for the window, banner, settings and welcome guide |

Speech recognition uses [faster-whisper](https://github.com/SYSTRAN/faster-whisper) with the Whisper
*small* model. The windows use [pywebview](https://pywebview.flowrl.com/) (Edge WebView2), and the
tray uses [pystray](https://github.com/moses-palmer/pystray).

## License and legal

- Code: **[MIT License](LICENSE)**, free to use, change and share.
- [Terms of Use](TERMS.md) · [Privacy Policy](PRIVACY.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

Nudge is a convenience tool. **Don't rely on it alone for anything critical** (medication, safety,
legal deadlines). See the Terms.
