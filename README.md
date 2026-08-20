# Rowdy Rewards Test Package

This repository contains two Codex skills for authorized testing of the Rowdy Rewards test site:

- `test-site-geolocation` runs the location-aware event test in an authenticated Chrome session.
- `schedule-rowdy-rewards` finds upcoming events, synchronizes them to Google Calendar, and installs a Calendar.app hook that invokes the test skill when a physical event begins.

The calendar event is the schedule. The package does not create cron jobs, recurring Codex heartbeats, or one automation per event.

## Requirements

- macOS with Calendar.app.
- Codex Desktop or the Codex CLI, signed in.
- Google Chrome with the Codex browser extension connected.
- An authenticated Rowdy Rewards session in Chrome.
- A Google Calendar account connected to Codex and Calendar.app.
- Permission to run the workflow against the Rowdy Rewards test environment.

## 1. Download the package

Clone the repository:

```bash
git clone https://github.com/ZachSpero/test-site-geolocation.git
cd test-site-geolocation
```

Alternatively, download the repository ZIP from GitHub and extract it.

## 2. Install both skills

Create the Codex skills directory and copy both skill folders into it:

```bash
mkdir -p "$HOME/.codex/skills"
rsync -a test-site-geolocation/ "$HOME/.codex/skills/test-site-geolocation/"
rsync -a schedule-rowdy-rewards/ "$HOME/.codex/skills/schedule-rowdy-rewards/"
```

Verify that these files exist:

```text
~/.codex/skills/test-site-geolocation/SKILL.md
~/.codex/skills/schedule-rowdy-rewards/SKILL.md
```

Restart Codex after installing or updating the skills so they are rediscovered.

## 3. Connect Chrome and Rowdy Rewards

1. Open Google Chrome.
2. Sign in to Rowdy Rewards at `https://utrowdyrewards.com`.
3. Confirm the Codex browser extension is installed and connected.
4. Keep Chrome available when a scheduled physical event begins.

The package does not store Rowdy Rewards credentials.

## 4. Connect Google Calendar

1. Connect the tester's Google Calendar account to Codex.
2. Open **System Settings > Internet Accounts** on the Mac.
3. Add the same Google account and enable **Calendars**.
4. Open Calendar.app once and wait for synchronization to finish.

## 5. Find the Calendar.app calendar name

Run:

```bash
/usr/bin/python3 "$HOME/.codex/skills/schedule-rowdy-rewards/scripts/rowdy_rewards_calendar_hook.py" --list-calendars
```

Copy the exact name of the calendar that will contain the Rowdy Rewards events. It is often the Google email address, but it may differ.

macOS may ask whether Terminal or Python can control Calendar.app. Approve the request. The hook cannot read synchronized events without this permission.

## 6. Install the calendar hook

Replace the example with the exact Calendar.app name from the previous step:

```bash
/usr/bin/python3 "$HOME/.codex/skills/schedule-rowdy-rewards/scripts/install_hook.py" \
  --calendar "you@example.com"
```

This installs one local LaunchAgent that checks the selected Calendar.app calendar every 30 seconds. It only triggers physical events created by the scheduling skill and records an event as handled after Codex exits successfully.

If Codex is installed in a nonstandard location, provide its executable:

```bash
/usr/bin/python3 "$HOME/.codex/skills/schedule-rowdy-rewards/scripts/install_hook.py" \
  --calendar "you@example.com" \
  --codex-bin "/absolute/path/to/codex"
```

## 7. Validate the installation

Run the deterministic self-test:

```bash
/usr/bin/python3 "$HOME/.codex/skills/schedule-rowdy-rewards/scripts/rowdy_rewards_calendar_hook.py" --self-test
```

Check the selected calendar and synchronized events:

```bash
/usr/bin/python3 "$HOME/.codex/skills/schedule-rowdy-rewards/scripts/rowdy_rewards_calendar_hook.py" --check
```

Confirm the LaunchAgent is loaded:

```bash
launchctl print "gui/$(id -u)/com.openai.rowdy-rewards-calendar-hook"
```

## 8. Synchronize upcoming events

In Codex, invoke:

```text
$schedule-rowdy-rewards
```

The skill reads upcoming Rowdy Rewards event and detail pages, deduplicates events by source ID, and creates or updates the corresponding Google Calendar entries. Run it again whenever the source schedule changes.

Online events remain calendar-only. Physical events are eligible for the local calendar hook.

## 9. Run a manual test

To test a specific event without waiting for its calendar time, invoke:

```text
$test-site-geolocation
```

Name the event when prompted or include it in the same request. The skill reports the source event, venue, resolved coordinates, displayed prerequisites, and observed result. It restores Chrome Sensors to **No override** after testing.

## Scheduled-trigger behavior

At the start of a matching physical event, the local hook launches Codex with the event ID, detail URL, title, venue, and scheduled time. The Mac must be awake, Calendar.app must be synchronized, Codex must be signed in, and Chrome must be available.

The trigger window lasts three minutes after the scheduled start. Missed trigger windows are not replayed later.

## Logs and state

- Hook log: `~/.codex/logs/rowdy_rewards_calendar_hook.log`
- LaunchAgent log: `~/.codex/logs/rowdy_rewards_calendar_hook.launchd.log`
- Handled-event state: `~/.codex/state/rowdy_rewards_calendar_hook.json`
- Configuration: `~/.codex/config/rowdy_rewards_calendar_hook.json`

## Updating the package

Pull or download the latest repository version, repeat the two `rsync` commands, restart Codex, and reinstall the hook if its scripts or configuration format changed.

## Troubleshooting and uninstalling

See the detailed [schedule and calendar-hook guide](schedule-rowdy-rewards/README.md) for Calendar.app permissions, calendar matching, Codex executable discovery, test reruns, logs, and uninstall instructions.
