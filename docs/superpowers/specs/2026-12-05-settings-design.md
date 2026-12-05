# Nudge — Settings page design

Date: 2026-12-05 · Status: awaiting approval

## Intent
Let people tune Nudge to how they work: some want reminders over fullscreen apps or on the screen
they're using; some want more/less nagging, sound, or a different look. The user picked all 16
settings offered.

## Where it lives
A gear icon next to the "Reminders" title switches the main window to a **Settings** view (same window,
back arrow to return). Grouped rounded cards like iOS Settings. Every change applies and saves
immediately — no Save button. Quiet hours move from the footer into Settings.

## Settings (defaults = today's behaviour)

| Group | Setting | Values | Default |
|---|---|---|---|
| Banner | Show over fullscreen apps | on / off | off (wait) |
| Banner | Screen | Main screen / Screen with mouse / each monitor by name | Main screen |
| Banner | Position | Top centre / Top right / Bottom right | Top centre |
| Banner | Hide automatically | Never / 10 s / 30 s / 60 s | Never |
| Banner | Size | Compact / Regular | Regular |
| Banner | Items shown | 3 / 5 / 8 | 5 |
| Nagging | Remind me every | min–max minutes, two number fields, floor 10, max ≥ min + 5 | 20–60 |
| Nagging | Nag more when ignored | on / off | on |
| Nagging | Quiet hours | start–end | 23:00–08:00 |
| Nagging | Quiet on weekends | on / off | off |
| Nagging | Morning summary | on / off | on |
| Sound | Play a sound | Off / Timed reminders only / Every banner | Timed only |
| Sound | Sound | Windows sounds from C:\Windows\Media, with a Play button | Windows Notify |
| Sound | Volume | slider 0–100 | 80 |
| Look | Theme | Dark / Light / Match Windows | Dark |
| Look | Accent colour | Coral, Blue, Green, Purple, Pink + custom picker | Coral #F26B3A |
| General | Start with Windows | on / off (respected; no longer re-enabled on every launch) | on |

## How (builder's notes)
- `Settings` dataclass gains the fields above with defaults, so existing data files load unchanged.
- Escalation floor stays 10 min below the user's min only as far as min itself; nag range =
  (min, max) shrinking toward (min, min+10) when escalation is on.
- "Quiet on weekends" = Saturday and Sunday are quiet all day (timed reminders held to Monday day start).
- "Screen with mouse" = the monitor under the cursor when the banner appears.
- Volume via `waveOutSetVolume` for Nudge's own audio (stdlib ctypes; Windows keeps it per-app).
- Theme/accent are CSS variables set from settings on both the main window and the banner; light theme
  is a matching Apple-style light palette.
- Start with Windows off → Nudge removes its Run entry; on → writes it.
- Over fullscreen on → banners skip the fullscreen hold (quiet hours still apply).

## Non-goals
Global hotkey (declined earlier), multiple sound files per reminder, per-reminder settings, language.
