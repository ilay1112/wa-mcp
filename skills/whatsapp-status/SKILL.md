---
name: whatsapp-status
description: Check whether WhatsApp is connected to the local bridge, plus scan settings, last scan, scheduled-scan state and pending calendar approvals. Use when the user runs /whatsapp-status or asks if WhatsApp is connected / working.
allowed-tools: Bash(python *)
---

# /whatsapp-status

1. Run `python "$HOME/.claude/whatsapp-calendar/wacal.py" status`.
2. If the scheduled task id is set, load `mcp__scheduled-tasks__list_scheduled_tasks` (ToolSearch `select:` it) and find that task for enabled / next run / last run.
3. Reply with a compact table:

| | |
|---|---|
| WhatsApp | ✅ Connected / ⚠️ Bridge running, not linked (`pairing_phase`) / ❌ Bridge not running |
| Last message received | `last_message_in_db` (flag it if older than a day while "connected" is false) |
| Last scan | `last_scan` or "never" |
| Auto-scan | every N min / manual · next run … |
| Permissions | auto / auto-create / ask |
| Lookback · group limit | N days · ignore groups > N (0 = none) |
| Blocked contacts | N |
| Waiting for approval | N (→ run /whatsapp-scan to review) |
| Tracked upcoming events | N |

Then one line of advice only if something is wrong:
- bridge not running → `/whatsapp-connect` (it starts the bridge); also if `autostart_installed` is false, mention re-running install.ps1 to start it at login.
- not linked / `pairing_phase` error or timeout → `/whatsapp-connect`.
- `api_reachable` with a 401 error → token mismatch: restart with `wacal bridge-restart`.
- setup never completed → `/whatsapp-setup`.
