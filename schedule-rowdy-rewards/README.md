# Portable Rowdy Rewards Calendar Hook

This skill synchronizes Rowdy Rewards events and runs `test-site-geolocation` when a physical event begins. It supports Codex and Claude Code on macOS, Windows, and Linux.

Read the repository’s main [setup guide](../README.md) first. This document covers advanced hook configuration and troubleshooting.

## Event sources

The watcher supports three sources:

- `registry`: reads `~/.rowdy-rewards/events.json`. This is the default and is refreshed by the scheduling skill.
- `ics-file`: reads a local standard ICS calendar file.
- `ics-url`: reads a standard ICS feed over HTTPS.

All sources must contain titles beginning with `Rowdy Rewards:` and the description marker `Rowdy Rewards <numeric-event-id>`. Online events remain visible but do not invoke geolocation testing.

## Registry JSON format

The scheduling skill passes a list like this to `--sync-json`:

```json
[
  {
    "id": "134436",
    "title": "Soccer vs. Milwaukee",
    "start": "2026-08-20T19:00:00-04:00",
    "location": "Regal Soccer Stadium",
    "detail_url": "https://utrowdyrewards.com/events/134436",
    "description": "Rowdy Rewards 134436",
    "online": false
  }
]
```

Import and export commands:

```bash
python3 rowdy_rewards_calendar_hook.py --sync-json /path/to/events.json
python3 rowdy_rewards_calendar_hook.py --export-ics
```

Use `py -3` instead of `python3` on Windows.

## Installer options

```text
--agent auto|codex|claude
--agent-bin /absolute/path/to/executable
--source registry|ics-url|ics-file
--source-value URL_OR_PATH
--interval SECONDS
--uninstall
```

`auto` prefers Codex when both CLIs are installed. Specify `--agent claude` when the watcher must launch Claude Code.

The minimum interval is ten seconds. The default is thirty seconds.

## Native service checks

### macOS

```bash
launchctl print "gui/$(id -u)/com.openai.rowdy-rewards-calendar-hook"
```

The LaunchAgent file is:

```text
~/Library/LaunchAgents/com.openai.rowdy-rewards-calendar-hook.plist
```

### Linux with systemd

```bash
systemctl --user status rowdy-rewards-calendar-hook.service
journalctl --user -u rowdy-rewards-calendar-hook.service
```

The user-service file is:

```text
~/.config/systemd/user/rowdy-rewards-calendar-hook.service
```

For Linux systems without systemd, start the watcher through the desktop environment’s login applications or run it manually:

```bash
python3 rowdy_rewards_calendar_hook.py --watch
```

### Windows

The installer places `RowdyRewardsCalendarHook.cmd` in the current user’s Startup folder. Confirm `pythonw.exe`, Codex or Claude Code, and the browser are available to that user.

Run a visible manual watcher for troubleshooting:

```powershell
py -3 .\rowdy_rewards_calendar_hook.py --watch
```

## Claude Code checks

Run these interactively before relying on an unattended trigger:

```text
claude --chrome
/chrome
/skills
/test-site-geolocation
```

Confirm Claude is signed in with a direct Anthropic account, the intended Chromium browser is selected, and site permissions for Rowdy Rewards are approved. Claude in Chrome does not work inside WSL.

The watcher uses `claude --chrome --permission-mode acceptEdits -p <prompt>`. If a browser or account prompt still needs human input, the run will not be marked handled and can be retried inside the three-minute window.

## Codex checks

Confirm `codex --version` succeeds and that the connected browser can run `$test-site-geolocation` interactively. If the CLI is not on the service process’s path, reinstall with `--agent-bin`.

## Direct ICS mode

Private ICS URLs often grant read access to the entire calendar. Treat them like passwords. Store one only through the local installer configuration and never commit it.

The parser supports folded ICS lines, UTC timestamps, local timestamps, `America/New_York` timestamps, escaped text, and the standard `UID`, `DTSTART`, `SUMMARY`, `LOCATION`, and `DESCRIPTION` fields. All-day events are ignored because they have no precise trigger time.

## Test and diagnosis

```bash
python3 rowdy_rewards_calendar_hook.py --self-test
python3 rowdy_rewards_calendar_hook.py --check
python3 rowdy_rewards_calendar_hook.py --dry-run
```

`--dry-run` prints prompts only for events currently inside the trigger window. It does not run an agent or mark events handled.

Inspect `~/.rowdy-rewards/hook.log` for watcher failures and agent output. The registry and state files are JSON and can be inspected with any text editor.

## Retesting one event

Remove only the relevant event UID from `~/.rowdy-rewards/state.json`, then place the event inside the three-minute trigger window. Preserve other handled entries.

## Uninstall

```bash
python3 install_hook.py --uninstall
```

Uninstalling removes the operating system startup entry and stops the known watcher process where supported. Local data and calendar records remain available.
