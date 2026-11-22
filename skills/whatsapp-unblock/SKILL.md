---
name: whatsapp-unblock
description: Re-include a previously blocked WhatsApp contact or group (by name or phone number) in calendar scans. Use when the user runs /whatsapp-unblock <name|number> or asks to start scanning someone again.
argument-hint: "<name or phone number>"
allowed-tools: Bash(python *)
---

# /whatsapp-unblock

Helper: `python "$HOME/.claude/whatsapp-calendar/wacal.py"` (= `wacal`). Target: `$ARGUMENTS`

- No argument → `wacal blocklist`; if empty say nothing is blocked, otherwise AskUserQuestion with the blocked entries (max 4 per question) and unblock the chosen one with `wacal unblock --jid <jid>`.
- Otherwise run `wacal unblock "<argument>"`.
  - `ok: true` → "**<name>** will be scanned again from the next scan." (Older messages from them are only picked up by `/whatsapp-scan --full`.)
  - Exit 2 / `ambiguous: true` → ask which one (AskUserQuestion with the candidates), then `wacal unblock --jid <jid>`.
  - `ok: false` → say they're not on the block list and show the current list.
