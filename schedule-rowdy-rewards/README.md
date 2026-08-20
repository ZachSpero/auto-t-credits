# Schedule Rowdy Rewards

This Codex skill reads upcoming Rowdy Rewards events, adds or updates them on Google Calendar, and installs a local Calendar.app hook that runs `$test-site-geolocation` when each physical event starts.

The calendar entry is the schedule. The hook does not create cron jobs or one automation per event.

## Requirements

- macOS with Calendar.app.
- Codex Desktop or the Codex CLI installed and signed in.
- Google Chrome with the Codex browser extension connected.
- An authenticated Rowdy Rewards session in Chrome.
- The [`test-site-geolocation`](https://github.com/ZachSpero/auto-t-credits/tree/main/test-site-geolocation) skill installed at `~/.codex/skills/test-site-geolocation`.
- A Google Calendar account connected to both Codex and Calendar.app.

## 1. Install the skills

Place this folder at:

```text
~/.codex/skills/schedule-rowdy-rewards
```

Install the required test skill at:

```text
~/.codex/skills/test-site-geolocation
```

Each folder must contain its own `SKILL.md` at the shown root.

## 2. Connect the accounts

1. Sign in to Rowdy Rewards in Google Chrome.
2. Confirm the Codex Chrome extension is connected.
3. Connect Google Calendar to Codex.
4. Add the same Google account to macOS under **System Settings > Internet Accounts** and enable **Calendars**.
5. Open Calendar.app once and wait for the Google calendar to synchronize.

The calendar name used by Calendar.app is often the Google email address, but it can differ.

## 3. Find the Calendar.app name

Run:

```bash
/usr/bin/python3 ~/.codex/skills/schedule-rowdy-rewards/scripts/rowdy_rewards_calendar_hook.py --list-calendars
```

Copy the exact name of the calendar where the Rowdy Rewards entries will appear.

macOS may ask whether Terminal or Python can control Calendar.app. Allow access. The installed hook cannot read events until this permission is granted.

## 4. Install the calendar hook

Replace the example calendar name with the exact value from the previous step:

```bash
/usr/bin/python3 ~/.codex/skills/schedule-rowdy-rewards/scripts/install_hook.py --calendar "you@example.com"
```

The installer:

- Stores the selected calendar name under `~/.codex/config/`.
- Installs one LaunchAgent under `~/Library/LaunchAgents/`.
- Checks Calendar.app every 30 seconds.
- Runs only events whose title begins with `Rowdy Rewards:` and whose description contains `Rowdy Rewards <event-id>`.
- Skips online events.
- Records a Calendar event UID only after the Codex test finishes successfully.

If Codex is installed somewhere unusual, pass its executable explicitly:

```bash
/usr/bin/python3 ~/.codex/skills/schedule-rowdy-rewards/scripts/install_hook.py \
  --calendar "you@example.com" \
  --codex-bin "/absolute/path/to/codex"
```

## 5. Validate the installation

Run the deterministic self-test:

```bash
/usr/bin/python3 ~/.codex/skills/schedule-rowdy-rewards/scripts/rowdy_rewards_calendar_hook.py --self-test
```

Then verify the live configuration and synchronized events:

```bash
/usr/bin/python3 ~/.codex/skills/schedule-rowdy-rewards/scripts/rowdy_rewards_calendar_hook.py --check
```

The check should show the selected calendar and matched Rowdy Rewards events. If it reports zero events immediately after a sync, open Calendar.app and allow the Google account time to refresh.

Confirm the LaunchAgent is loaded:

```bash
launchctl print "gui/$(id -u)/com.openai.rowdy-rewards-calendar-hook"
```

## 6. Sync the Rowdy Rewards schedule

In Codex, invoke:

```text
$schedule-rowdy-rewards
```

The skill reads `https://utrowdyrewards.com/events`, deduplicates by source event ID, and synchronizes the upcoming events to the selected Google Calendar. Physical events become eligible for the calendar hook. Online events remain calendar-only.

When Rowdy Rewards adds or changes events, invoke the skill again. Existing records are updated by source event ID instead of duplicated.

## How triggering works

At the start time of a matching physical event, the local watcher launches Codex with the exact event ID, detail URL, title, venue, and scheduled time. Codex invokes `$test-site-geolocation`, verifies the live event details, performs the authorized test, reports the result, and restores Chrome Sensors to **No override**.

The Mac must be awake, Calendar.app must be synchronized, Codex must be signed in, and Chrome must be available. A missed trigger window is not replayed later.

## Logs and state

- Hook log: `~/.codex/logs/rowdy_rewards_calendar_hook.log`
- LaunchAgent log: `~/.codex/logs/rowdy_rewards_calendar_hook.launchd.log`
- Handled-event state: `~/.codex/state/rowdy_rewards_calendar_hook.json`
- Configuration: `~/.codex/config/rowdy_rewards_calendar_hook.json`

## Troubleshooting

### Calendar access fails

Open **System Settings > Privacy & Security > Automation** and allow the relevant terminal or Python process to control Calendar.app. Then rerun `--check`.

### The calendar contains events, but `--check` reports zero

- Confirm the configured Calendar.app calendar name is exact.
- Open Calendar.app and verify the events are visible there.
- Confirm titles begin with `Rowdy Rewards:`.
- Confirm descriptions contain `Rowdy Rewards <numeric-event-id>`.

### Codex does not start

Run `codex --version`. If that fails, reinstall or update Codex. If the executable is outside the usual path, reinstall the hook with `--codex-bin`.

### Chrome testing cannot begin

Open Chrome, sign in to Rowdy Rewards, and confirm the Codex browser extension is connected. The watcher does not store browser credentials.

### A physical event should run again during testing

Remove only that event UID from `~/.codex/state/rowdy_rewards_calendar_hook.json`, then place a matching test event inside the three-minute trigger window. Do not delete the entire state file when other events must remain handled.

## Uninstall

```bash
/usr/bin/python3 ~/.codex/skills/schedule-rowdy-rewards/scripts/install_hook.py --uninstall
```

Uninstalling removes the LaunchAgent. It leaves logs, configuration, state, calendar events, and both skills in place.
