---
name: whatsapp-block
description: Exclude a WhatsApp contact or group (by name or phone number) from calendar scans. Use when the user runs /whatsapp-block <name|number> or asks to ignore/stop scanning someone.
argument-hint: "<name or phone number>"
allowed-tools: Bash(python *)
---

# /whatsapp-block

Helper: `python "$HOME/.claude/whatsapp-calendar/wacal.py"` (= `wacal`). Target: `$ARGUMENTS`

- No argument → run `wacal blocklist`, show it, and ask who to block.
- Otherwise run `wacal block "<argument>"` (quote it; Hebrew names are fine; numbers may be local `050-1234567` or international `+972…`).
  - `ok: true` → confirm: "Blocked **<name>** (<phone or 'group'>). Their chat and their messages in groups won't be scanned." (`already_blocked` → say it already was.)
  - Exit 2 / `ambiguous: true` → AskUserQuestion with the candidates (label = name, description = phone or "group"; max 4 — if there are more, show the list and ask the user to be more specific). Then `wacal block --jid <chosen jid>`.
  - `ok: false` with no candidates → say nothing matched and suggest a phone number instead.

Blocking only affects scanning. It does not block the person in WhatsApp and does not touch events already in the calendar.
