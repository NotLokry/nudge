# Nudge — Privacy Policy

**Effective date:** 5 December 2026 · **Applies to:** Nudge 1.0.0 and later, for Windows

Nudge is a free, open-source reminder app that runs entirely on your own computer. This policy
explains, in plain words, what information Nudge handles, where it goes, and what control you have.
The short version: **your reminders and your voice never leave your PC, the developer collects
nothing, and there are no accounts, ads, analytics or tracking of any kind.**

---

## 1. Who is responsible

Nudge is developed by **NotLokry** (the "developer", "we") and published at
<https://github.com/NotLokry/nudge>. For any privacy question or request, open an issue there
(see section 12). Because Nudge does not send us any personal data, we do not act as a data
controller for the information you keep in the app — you do.

## 2. What Nudge stores, and where

Everything is stored **only on your computer**, in plain files you can open, back up or delete:

| What | Contents | Location |
|---|---|---|
| Reminders | the text you typed or said, times, deadlines, repeat rules, stars, snoozes | `data\data.json` |
| History | completed reminders (text and time completed), used for the Completed list and streaks | `data\data.json` |
| Settings | your choices in Settings (theme, sounds, quiet hours, banner position, etc.) | `data\data.json` |
| Backup | the previous good copy of the file above | `data\data.json.bak` |
| Log | technical events and errors (start-up, failures); it can contain file paths, which include your Windows user name | `data\nudge.log` |
| Speech model | the Whisper speech-recognition model files (no personal data) | `data\models\` |

`data\` is the folder next to `Nudge.exe` (the portable app). If that folder can't be written to
(for example inside *Program Files*), or if you run Nudge from its source code, the same files are
kept in `%APPDATA%\Nudge` instead.

Nudge also makes these changes to your Windows user account, all of which you control:

- a **"start with Windows" entry** (`HKEY_CURRENT_USER\…\CurrentVersion\Run`, value `Nudge`) while
  *Settings → General → Start with Windows* is on; turning it off removes it;
- a **Start-menu shortcut** (`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Nudge.lnk`);
- a per-app **volume level** for Nudge's own sounds (set by Windows' audio mixer).

Nothing is stored in the cloud. We have no copy of any of it.

## 3. Your voice

When you press the microphone button, Nudge records audio from your default microphone **only
until you press it again** (at most 60 seconds). The recording:

- is kept **in memory only** — it is never written to disk and never sent anywhere;
- is turned into text **on your computer** by the Whisper speech model (on your graphics card or
  processor);
- is **discarded immediately** after transcription. Only the resulting text is saved, as a reminder.

Nudge never listens in the background, has no wake word, and cannot record while the microphone
button isn't active. Windows shows its microphone-in-use indicator whenever Nudge records.

## 4. Network connections

Nudge works offline. It connects to the internet **only** in the cases below, and never sends your
reminders, recordings, settings or any identifier we could link to you.

| When | To whom | What is sent | Why |
|---|---|---|---|
| First use of voice input (once), and if the model is missing | **Hugging Face** (huggingface.co) | a standard download request for the public model `Systran/faster-whisper-small` | to download the speech model (~480 MB) |
| Once a day, if *Check for updates automatically* is on, or when you press *Check now* | **GitHub** (api.github.com) | an anonymous request for the latest release; the request header says `Nudge/<version>` | to tell you a new version exists |
| When you press *Update* | **GitHub** (github.com and its download servers) | a standard download request | to download the new version |
| When you click a link in a reminder, *Report a problem*, or *Terms / Privacy / User guide* | the website you chose, opened in **your web browser** | whatever your browser normally sends | you asked to open it |

As with any internet connection, the servers you connect to see your **IP address** and basic
technical details (such as the time of the request). Hugging Face and GitHub handle that information
under their own privacy policies:
[Hugging Face](https://huggingface.co/privacy) · [GitHub](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement).
We do not receive it.

You can avoid update checks entirely by turning off *Settings → General → Check for updates
automatically*. The speech-model download is needed only for voice input; typing works without it.

## 5. Reporting a problem

*Settings → General → Report a problem* opens a **pre-filled GitHub issue in your browser**. It
contains the Nudge version, your Windows version, the build type and the last lines of the log,
with your Windows home folder replaced by `%USERPROFILE%`. **Nothing is sent until you choose to
submit it**, and you can read and edit everything first — please remove anything you don't want to
share. Submitting requires a GitHub account, and **issues on a public repository are visible to
everyone**. GitHub's privacy statement applies to what you post there.

## 6. What we never do

- no accounts or sign-in;
- no analytics, telemetry, crash reporting, usage statistics or "phone home";
- no advertising, advertising IDs or tracking;
- no selling, renting or sharing of data — we don't have any to share;
- no access to your files, contacts, location, camera or other apps' data;
- no artificial-intelligence service in the cloud: speech recognition runs locally.

## 7. Legal bases (for users in the EU/EEA and UK)

Nudge processes your data on your own device, under your control, for the purpose you use it for
(reminding you). To the extent data-protection law applies to the developer at all:

- update checks rely on **legitimate interest** (keeping the app secure and working), and you can
  switch them off at any time;
- the model download and problem reports happen only at **your request**.

## 8. Your rights and choices

Because all data lives on your computer, you exercise your rights directly:

- **see** your data — open `data\data.json` in any text editor, or click *Open* next to "Data" at the
  bottom of Settings;
- **correct** it — edit or delete reminders in the app;
- **delete** it — delete individual reminders, or quit Nudge and delete its folder (or
  `%APPDATA%\Nudge`); remove the shortcut and startup entry as described in section 10;
- **take it with you** — copy `data.json`; it's plain JSON;
- **object / opt out** — turn off update checks; never press *Report a problem*.

If you live in the EU/EEA you may also lodge a complaint with your local data-protection authority.

## 9. Security

Your data is as safe as your Windows account. Nudge stores it unencrypted, in your user folder or
the portable folder, so anyone who can sign in to your Windows account or open that folder can
read it. Don't keep passwords, card numbers or other secrets in reminders. Nudge listens only on
your own PC (`127.0.0.1`): one local port stops it from running twice, and a small local web server
shows its window; neither is reachable from other computers. Links in reminders open only if they
start with `http://` or `https://`. Downloads use encrypted HTTPS connections.

## 10. Keeping and removing data

Data is kept until you delete it. Completed reminders stay in the history until you delete the data
file. To remove Nudge completely:

1. *Settings → General → Start with Windows* off (removes the startup entry), then quit Nudge from
   the tray icon;
2. delete the Nudge folder (and `%APPDATA%\Nudge`, if it exists);
3. delete the Start-menu shortcut `Nudge`.

The speech model downloaded with an older version may also be in
`%USERPROFILE%\.cache\huggingface` — you can delete it if no other app uses it.

## 11. Children

Nudge is a general-purpose tool and is not aimed at children. It collects no personal data from
anyone, including children.

## 12. Contact and changes

Questions, requests or concerns: open an issue at <https://github.com/NotLokry/nudge/issues>
(please don't post private information there — say you'd like a private reply and we'll arrange
one). If this policy changes, the new version will be published in the repository with a new
effective date and noted in the release notes; the version in the repository is the current one.
Because Nudge collects nothing, changes can't affect data we already hold — we hold none.
