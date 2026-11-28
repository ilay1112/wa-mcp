---
name: wa-setup
description: Configure the WA → Google Calendar scanner - how far back to scan, which group sizes to ignore, how often to scan automatically (creates the Claude app scheduled task), and calendar write permissions. Use when the user runs /wa-setup or asks to set up / reconfigure the WA Calendar scan.
allowed-tools: Bash(python *), Bash(powershell *), Read
---

# /wa-setup

Helper: `python "$HOME/.claude/wa-calendar/wacal.py" <command>` (= `wacal`). Arguments: `$ARGUMENTS`

## 1. Make sure it's installed and connected
Run `wacal status`.
- Command not found / `bridge_binary_present: false` → the dependencies aren't installed. Find `install.ps1` at the root of the cloned `wa-mcp` repo (`bridge_dir` in the status output points at `<repo>/wa-bridge`, so it is `<repo>/install.ps1`; if the user hasn't cloned it yet, it's at https://github.com/ilay1112/wa-mcp). Tell the user it installs Go, gcc (MSYS2), Python via winget and builds the bridge, then run it with `powershell -ExecutionPolicy Bypass -File "<path>\install.ps1"` (long-running: run it in the background and wait for it). Re-run `wacal status` afterwards.
- `connection.connected` false → follow the `/wa-connect` procedure (invoke the `wa-connect` skill) before continuing. Settings can still be saved if the user wants to pair later.

## 2. Ask the scan questions
Show the current values from `wacal config` in one line, then ask everything in **one** AskUserQuestion call (4 questions; first option = current value or recommended default):

1. **How far back** should scans look (first scan, and the max window for any scan)? — `1 day`, `3 days`, `7 days (Recommended)`, `14 days`. → `lookback_days`
2. **Ignore groups bigger than…** — `20 people`, `50 people (Recommended)`, `100 people`, `Don't ignore any`. → `max_group_size` (`0` = no limit)
3. **How often** to scan automatically? — `Every hour`, `Every 3 hours (Recommended)`, `Twice a day (08:00, 20:00)`, `Manual only`. → `scan_interval_minutes` (60 / 180 / 720 / 0)
4. **Calendar permissions** — `Create automatically, ask before editing (Recommended)` (`auto-create`), `Create and edit automatically` (`auto`), `Ask before creating or editing` (`ask`). → `permission_mode`

"Other" answers: parse free text ("2 weeks" → 14, "every 30 min" → 30, "30 people" → 30). If unclear, ask once more for that item only.

Save: `wacal config --set lookback_days=<n> max_group_size=<n> scan_interval_minutes=<n> permission_mode=<mode>`.

Phone numbers in /wa-block are normalized with `default_country_code` (default `972`). If the user's own number in WhatsApp clearly isn't Israeli, ask for their country code and set it.

## 3. Scheduled auto-scan (Claude app scheduled task)
Load the scheduled-task tools (ToolSearch `select:mcp__scheduled-tasks__list_scheduled_tasks,mcp__scheduled-tasks__create_scheduled_task,mcp__scheduled-tasks__update_scheduled_task`).

Cron (local time): 30 → `*/30 * * * *`, 60 → `0 * * * *`, 180 → `0 */3 * * *`, 360 → `0 */6 * * *`, 720 → `0 8,20 * * *`, 1440 → `0 8 * * *`; other N minutes → nearest sensible cron.

- `config.scheduled_task_id` set and it exists in `list_scheduled_tasks` → `update_scheduled_task` (new cron, `enabled: true`), or `enabled: false` if the user chose Manual only. Always also send the current `title`, `description` and `prompt` below, so a task created before the rename (title "WhatsApp → Calendar scan", prompt using skill "whatsapp-scan") switches to the new names.
- No `scheduled_task_id`, but `list_scheduled_tasks` has a task whose id starts with `whatsapp-calendar-scan` or whose prompt mentions skill "whatsapp-scan" → that's the pre-rename task: update it as above and save its id with `wacal config --set scheduled_task_id=<id>` instead of creating a second one.
- Otherwise, unless Manual only → `create_scheduled_task` with:
  - `taskId`: `wa-calendar-scan`, `title`: `WA → Calendar scan`
  - `description`: `Scan WhatsApp chats for plans and sync them to Google Calendar`
  - `cronExpression`: as above
  - `prompt`:
    ```
    Run the WA Calendar scan in unattended mode: invoke the Skill tool with skill "wa-scan" and args "--scheduled", and follow it exactly. Do not ask the user any questions — anything that needs approval is queued by the skill. Never send WhatsApp messages. Finish with the skill's short report (events created/updated, items waiting for approval, connection problems).
    ```
  Then `wacal config --set scheduled_task_id=<taskId returned>`.

Tell the user: scheduled tasks run while the Claude app is open (a missed run happens on next launch), and on the first run they may need to approve the Bash and Google Calendar tools once ("always allow") so later runs are hands-free.

## 4. Check the Google Calendar connector
ToolSearch for `google calendar create_event`. If there is no Google Calendar tool, tell the user to enable the Google Calendar connector (Claude → Settings → Connectors) — scans will queue events until it's connected.

## 5. Finish
`wacal config --set setup_complete=true`, then summarize the settings in a short table (lookback, group limit, schedule + next run, permission mode, blocked contacts count) and offer to run `/wa-scan` now.
