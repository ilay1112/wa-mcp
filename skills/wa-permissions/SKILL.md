---
name: wa-permissions
description: Choose how the WA Calendar scanner may write to Google Calendar - fully automatic, ask before everything, or create automatically but ask before editing. Use when the user runs /wa-permissions or asks to change calendar write permissions for WA Calendar scans.
argument-hint: "[auto | ask | auto-create]"
allowed-tools: Bash(python *)
---

# /wa-permissions

Helper: `python "$HOME/.claude/wa-calendar/wacal.py"` (= `wacal`). Argument: `$ARGUMENTS`

The three modes:

| # | mode | new events | changes to events it created |
|---|---|---|---|
| 1 | `auto` | written automatically | edited automatically |
| 2 | `ask` | asks first | asks first |
| 3 | `auto-create` | written automatically | asks first |

1. If the argument is one of `auto`, `ask`, `auto-create` (or `1`/`2`/`3` in the table's order) → use it.
   Otherwise run `wacal config`, and ask with AskUserQuestion (header "Permissions"), current mode first and marked "(current)":
   - "Write & edit automatically" — creates and updates events with no questions
   - "Ask before writing or editing" — every new event and every change needs your OK
   - "Write automatically, ask before editing" — new events go straight in; time changes wait for your OK
2. `wacal config --set permission_mode=<mode>`.
3. Confirm in one line, and explain what "ask" means for scheduled scans: unattended runs can't ask, so those items are **queued** and shown for approval the next time you run `/wa-scan` (or `/wa-status` shows how many are waiting).

The scanner never deletes calendar events and never edits events it didn't create, in any mode.
