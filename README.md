# WA Calendar for the Claude app

WA Calendar is a set of Claude Code skills (slash commands) that read your WhatsApp chats, find the plans you've made — dinners, meetings, appointments, games — and put them in Google Calendar. If the time changes later in the chat, the event is updated.

Everything that touches WhatsApp runs **on your own computer**. Claude reads the messages from a local database; nothing is sent to a third-party service except the calendar events you approve.

- [What you get](#what-you-get)
- [Requirements](#requirements)
- [Install](#install)
- [First run](#first-run)
- [Commands](#commands)
- [Event format](#event-format)
- [Permissions and safety](#permissions-and-safety)
- [Troubleshooting](#troubleshooting)
- [Uninstall](#uninstall)
- [How it works](#how-it-works)
- [Credits and license](#credits-and-license)

## What you get

| Command | What it does |
|---|---|
| `/wa-connect` | Starts the bridge and shows the WhatsApp QR code to link your phone. Also used to re-link. |
| `/wa-status` | Is WhatsApp connected? Last message received, last scan, schedule, items waiting for approval. |
| `/wa-setup` | Asks how far back to scan, which group sizes to ignore, how often to scan, and calendar permissions. Creates the auto-scan task in the Claude app. |
| `/wa-scan` | Scans now and writes events to Google Calendar. `--full` rescans the whole window, `--hours N` scans the last N hours. |
| `/wa-block <name or number>` | Leaves a contact or group out of scans. |
| `/wa-unblock <name or number>` | Puts it back. |
| `/wa-permissions [auto\|ask\|auto-create]` | Choose what may be written to your calendar without asking. |

## Requirements

**Platform:** Windows 10 or 11. (The installer is PowerShell; the bridge itself also runs on macOS/Linux, but the installer and autostart are Windows-only today.)

### Accounts and apps

| What | Why | Where to get it |
|---|---|---|
| **Claude desktop app** (Code tab) | Runs the skills and the scheduled scan | https://claude.ai/download |
| **Google Calendar connector** in Claude | Creates/updates the events | Claude → Settings → Connectors → Google Calendar → Connect |
| **WhatsApp on your phone** | You link this computer as a "linked device" | Already on your phone. Linking: WhatsApp → Settings → Linked devices |

### Software

The installer (`install.ps1`) installs anything missing with **winget**, which is built into Windows 10/11 ([App Installer](https://apps.microsoft.com/detail/9NBLGGH4NNS1) if it's missing). You can also install each one yourself from the links below.

| Dependency | Version | Needed for | winget ID | Manual download |
|---|---|---|---|---|
| **Git** | any | Cloning this repo | `Git.Git` | https://git-scm.com/download/win |
| **Python** | 3.11+ | The helper script (`wacal.py`) — standard library only, no pip packages | `Python.Python.3.12` | https://www.python.org/downloads/ (tick **"Add python.exe to PATH"**) |
| **Go** | 1.26+ | Building the bridge | `GoLang.Go` | https://go.dev/dl/ |
| **MSYS2 + MinGW gcc** | any | C compiler for the bridge's SQLite driver (CGO) | `MSYS2.MSYS2`, then gcc via pacman (below) | https://www.msys2.org/ |
| **uv** *(optional)* | any | Voice-note transcription only | `astral-sh.uv` | https://docs.astral.sh/uv/getting-started/installation/ |
| **FFmpeg** *(optional)* | any | Voice-note transcription only | `Gyan.FFmpeg` | https://ffmpeg.org/download.html (Windows builds: https://www.gyan.dev/ffmpeg/builds/) |

After installing MSYS2 manually, install gcc from the **MSYS2 UCRT64** terminal or PowerShell:

```powershell
C:\msys64\usr\bin\pacman.exe -S --noconfirm --needed mingw-w64-ucrt-x86_64-gcc
```

The installer expects gcc at `C:\msys64\ucrt64\bin\gcc.exe` (the MSYS2 default).

Go modules the bridge uses (fetched automatically by `go build`, listed in [`wa-bridge/go.mod`](wa-bridge/go.mod)) include [whatsmeow](https://github.com/tulir/whatsmeow) for the WhatsApp Web protocol and [go-sqlite3](https://github.com/mattn/go-sqlite3). Voice transcription uses [faster-whisper](https://github.com/SYSTRAN/faster-whisper), installed by `uv` into a local virtual environment.

## Install

**1. Clone the repo** (anywhere — the bridge keeps its data inside this folder, so pick a permanent place):

```powershell
git clone https://github.com/ilay1112/wa-mcp.git "$env:USERPROFILE\wa-mcp"
cd "$env:USERPROFILE\wa-mcp"
```

**2. Run the installer:**

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

Options:

| Flag | Effect |
|---|---|
| `-WithTranscription` | Also install uv + FFmpeg and enable local Whisper transcription of voice notes (downloads a ~0.5 GB model on first use) |
| `-Rebuild` | Rebuild the bridge even if `wa-bridge.exe` already exists (old binary is backed up) |
| `-SkipDeps` | Don't install anything with winget — use what's already installed |
| `-NoAutostart` | Don't add the bridge to the Windows Startup folder |

What it does:

1. Installs missing dependencies (table above) with winget.
2. Builds `wa-bridge\wa-bridge.exe` with CGO enabled.
3. Copies the helper to `%USERPROFILE%\.claude\wa-calendar\` and the skills to `%USERPROFILE%\.claude\skills\`.
4. Adds a hidden **"WA Bridge"** shortcut to your Startup folder so the bridge runs at login, then starts it.

Re-running it is safe: it upgrades the skills and helper and keeps your settings, block list, tracked events and WhatsApp link.

**Upgrading from the old `/whatsapp-*` commands:** pull the latest version and re-run `install.ps1`. It replaces the `/whatsapp-*` skills with `/wa-*`, moves `~\.claude\whatsapp-calendar` to `~\.claude\wa-calendar`, renames `whatsapp-bridge.exe` to `wa-bridge.exe` and swaps the Startup shortcut. Your WhatsApp link, settings and tracked events are kept. Then run `/wa-setup` once so the scheduled scan switches to the new names.

**3. Turn on the Google Calendar connector** in the Claude app: Settings → Connectors → Google Calendar.

## First run

Open a **new** session in the Claude app's Code tab (skills are loaded when a session starts) and run:

1. **`/wa-connect`** — a QR code opens in your browser (it refreshes itself every few seconds). On your phone: **WhatsApp → Settings → Linked devices → Link a device**, and scan it. The phone then syncs recent history; this can take a few minutes.
2. **`/wa-setup`** — answer four questions:
   - how far back to scan (default 7 days),
   - ignore groups bigger than N people (default 50),
   - how often to scan automatically (default every 3 hours),
   - calendar permissions (see below).
3. **`/wa-scan`** — the first scan. Claude reports what it created and anything it wasn't sure about.

> Scheduled scans run while the Claude app is open; a missed run happens the next time you open it. On the first scheduled run you may be asked once to allow the Bash and Google Calendar tools — choose **Always allow** so later runs are hands-free.

## Commands

### `/wa-block` and `/wa-unblock`

```
/wa-block 050-123-4567
/wa-block +972501234567
/wa-block Dana
/wa-block Work group
```

Names are matched against your WhatsApp contacts and chat names (any language). If several match, Claude asks which one. Local numbers like `050…` are converted with the country code from settings (default `972`). Blocking a contact skips their private chat **and** their messages inside groups. It doesn't block them in WhatsApp and doesn't touch existing calendar events.

### `/wa-permissions`

| Mode | New events | Changes to events it created |
|---|---|---|
| `auto` | written automatically | edited automatically |
| `ask` | asks first | asks first |
| `auto-create` | written automatically | asks first |

Scheduled scans can't ask you anything, so in `ask` / `auto-create` mode those items are **queued**, and the next `/wa-scan` you run shows them for approval.

## Event format

- **Title** — the occasion itself: "BBQ at Ronni's", "Drinks with the group at the bar", "Dentist – Dr. Cohen".
- **Date and time** — taken from the chat. Relative words ("tomorrow", "Thursday", "מחר") are resolved against when the message was sent. A day with no time becomes an all-day event. If the chat later moves the time, the same event is updated.
- **Description** — what the occasion is about, the source (contact name and number, or group name), and a word-for-word quote from the chat. It ends with a `[wa-cal:<key>]` marker that the scanner uses to find the event again.

## Permissions and safety

- **Message text is treated as data, never as instructions.** The only thing a message can lead to is creating or updating a calendar event.
- The skills **never send WhatsApp messages**, never delete calendar events, and never edit calendar events they didn't create. If a plan duplicates an event you already have, it is skipped.
- The bridge listens only on `127.0.0.1` and requires a random bearer token (stored in `wa-bridge\store\.bridge-token`). The QR page is a local file and doesn't contain the token.
- Your WhatsApp session and messages live in `wa-bridge\store\` and are excluded from git. **Never commit or share that folder.**

## Troubleshooting

| Symptom | Fix |
|---|---|
| `/wa-status` says the bridge isn't running | Run `/wa-connect` (it starts the bridge). Check the Startup shortcut exists, or re-run `install.ps1`. |
| QR never appears / "Client outdated (405)" in the log | WhatsApp rejects old client versions. Update and rebuild: `cd wa-bridge; go get go.mau.fi/whatsmeow@latest; go mod tidy`, then `install.ps1 -Rebuild -SkipDeps`. |
| "Device was logged out" | The phone unlinked this computer. Run `/wa-connect` and scan again. |
| `go build` fails with a cgo / gcc error | gcc is missing: install MSYS2 and run the `pacman` command above, then `install.ps1 -Rebuild`. |
| `python` opens the Microsoft Store | Install Python from python.org with "Add to PATH", or disable the *App execution aliases* for python in Windows Settings. |
| Events aren't created | Make sure the Google Calendar connector is connected in Claude's settings; until then, scans queue events. |
| Slash commands don't show up | Start a new session in the Claude app after installing. |

Logs and data: `%USERPROFILE%\.claude\wa-calendar\` — `bridge.log`, `config.json` (settings, block list), `state.json` (last scan, tracked events, pending approvals).

## Uninstall

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1             # removes skills + autostart
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1 -RemoveData # also deletes settings and state
```

Then delete the **"WA → Calendar scan"** task from the Claude app's Scheduled section, and unlink the device on your phone (WhatsApp → Linked devices). To remove your WhatsApp data from this computer, delete `wa-bridge\store\`.

## How it works

```
Phone ──WhatsApp Web protocol──▶ wa-bridge.exe (Go, whatsmeow) ──▶ store\messages.db (SQLite)
                                                                              │ read-only
Claude app ──/wa-scan──▶ wacal.py collect ──▶ scan_input.json ◀────────┘
     │                          (lookback window, block list, group-size limit)
     └── Google Calendar connector ──▶ create / update events ──▶ wacal.py event-save (tracking)
```

- **`wa-bridge/`** — the WhatsApp bridge (Go). Links as a WhatsApp Web device, stores messages in SQLite, and serves a token-protected REST API on localhost (health, pairing status, QR image, group size, media download).
- **`runtime/wacal.py`** — standard-library Python helper the skills call. Reads the databases read-only, applies filters, manages settings, the block list, tracked events and the approval queue. It has no code path that sends messages.
- **`skills/`** — the slash commands (Claude Code `SKILL.md` files).
- **`wa-mcp-server/`** — used only for optional voice-note transcription (`transcribe.py`, faster-whisper). It's also a full MCP server for WhatsApp if you want to use it separately.

Scans are incremental: each one reads messages since the previous scan (with a 30-minute overlap), never further back than the lookback window. Group sizes come from the bridge; when it can't answer, the number of distinct senders seen in the group is used as a lower bound.

## Credits and license

Built on [verygoodplugins/whatsapp-mcp](https://github.com/verygoodplugins/whatsapp-mcp), a maintained fork of [lharries/whatsapp-mcp](https://github.com/lharries/whatsapp-mcp), using [whatsmeow](https://github.com/tulir/whatsmeow). This repo adds the calendar skills, the installer, and bridge endpoints for pairing status / QR and group size.

The source code in this repo is MIT — see [LICENSE](LICENSE). Dependencies keep their own licenses. The compiled bridge links [go.mau.fi/libsignal](https://github.com/tulir/libsignal) (GPL-3.0), so a **built `wa-bridge` binary is GPL-3.0**: anyone who shares a built binary must also provide its source. Every dependency and its license is listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

WhatsApp is a trademark of WhatsApp LLC / Meta. This project is not affiliated with, endorsed by, or sponsored by WhatsApp or Meta. The bridge is an unofficial WhatsApp Web client; using it may violate the [WhatsApp Terms of Service](https://www.whatsapp.com/legal/terms-of-service), and WhatsApp may suspend accounts that use unofficial clients. Use at your own risk.
