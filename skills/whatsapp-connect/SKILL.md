---
name: whatsapp-connect
description: Link (pair) or re-link the user's WhatsApp account to the local bridge by showing the WhatsApp QR code, and restart the bridge if it is down. Use when the user runs /whatsapp-connect, or WhatsApp shows as disconnected / logged out.
allowed-tools: Bash(python *), Read
---

# /whatsapp-connect

Helper: `python "$HOME/.claude/whatsapp-calendar/wacal.py" <command>` (= `wacal`). Arguments: `$ARGUMENTS`

1. Run `wacal status`.
   - `connection.connected: true` and the user didn't pass `--restart` → tell them WhatsApp is already linked and working (show `last_message_in_db`). Done.
   - `bridge_binary_present: false` → dependencies aren't installed; run `/whatsapp-setup` (it runs the installer). Stop.

2. Get the QR: run `wacal connect --once` (add `--restart` if the user passed it, or if the status shows `pairing_phase` `error`/`timeout`).
   It (re)starts the bridge, writes the current QR to `qr.png`, and opens `qr.html` in the default browser — that page **refreshes itself every 3 seconds**, so it always shows the live code (WhatsApp rotates it every ~20 s).
   - Output `connected: true` → the stored session was still valid; it's connected. Done.
   - Output has `qr_png` → show it in the app too: SendUserFile with that path, `display: "render"`, caption "Scan within ~20 s — if it expired, use the browser tab that just opened (it auto-refreshes)".

3. Tell the user, in one short message:
   **WhatsApp on your phone → Settings → Linked devices → Link a device → scan the code.**

4. Wait for the scan: run `wacal connect --no-open --timeout 240` (Bash timeout ≥ 260000 ms). It keeps refreshing the QR page and returns when paired.
   - `connected: true` → confirm "WhatsApp linked ✓". History sync from the phone can take a few minutes; the first `/whatsapp-scan` works on what has arrived. If setup was never completed (`settings.setup_complete` false in status), offer `/whatsapp-setup`.
   - Timeout → say the code wasn't scanned and offer to try again. If it fails repeatedly, show the last ~30 lines of `bridge.log` (path in the output).

Notes:
- **Re-link / switch account:** if the phone unlinked this device, the bridge drops the session; `wacal connect --restart` brings up a fresh QR.
- The bridge only talks to localhost and requires its token; the QR page is a local file. Never paste the bridge token into chat.
