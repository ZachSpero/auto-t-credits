# Rowdy Rewards Test Package

This repository contains two portable agent skills for authorized testing of the Rowdy Rewards test environment:

- `test-site-geolocation` runs the location-aware event test in an authenticated Chromium browser.
- `schedule-rowdy-rewards` finds upcoming events, synchronizes them to a calendar and portable event registry, and runs the test skill when a physical event begins.

The package supports Codex and Claude Code on macOS, Windows, and Linux. It uses one persistent local watcher. It does not create cron jobs, recurring agent heartbeats, or one scheduled task per event.

## Compatibility

| Platform | Automatic startup | Codex | Claude Code |
| --- | --- | --- | --- |
| macOS | LaunchAgent | Supported when a connected browser is available | Supported with Claude in Chrome |
| Windows | Startup folder | Supported when a connected browser is available | Supported natively with Claude in Chrome |
| Linux | systemd user service | Supported when a connected browser is available | Supported with Claude in Chrome |

Claude in Chrome is not supported inside Windows Subsystem for Linux. Windows testers should run Claude Code natively.

## Requirements

- Python 3.9 or newer.
- Codex or Claude Code, installed and signed in.
- Chrome, Edge, or another supported Chromium browser.
- The browser integration for the selected agent.
- An authenticated Rowdy Rewards session in that browser.
- A writable calendar integration, an authenticated calendar web session, or permission to import an ICS file.
- Permission to run the workflow against the Rowdy Rewards test environment.

## 1. Download the package

```bash
git clone https://github.com/ZachSpero/auto-t-credits.git
cd auto-t-credits
```

You can instead download and extract the repository ZIP from GitHub.

## 2. Install both skills

Install the two folders for the agent that will run the workflow. Installing them for both agents is supported.

### Codex on macOS or Linux

```bash
mkdir -p "$HOME/.codex/skills"
rsync -a test-site-geolocation/ "$HOME/.codex/skills/test-site-geolocation/"
rsync -a schedule-rowdy-rewards/ "$HOME/.codex/skills/schedule-rowdy-rewards/"
```

### Claude Code on macOS or Linux

```bash
mkdir -p "$HOME/.claude/skills"
rsync -a test-site-geolocation/ "$HOME/.claude/skills/test-site-geolocation/"
rsync -a schedule-rowdy-rewards/ "$HOME/.claude/skills/schedule-rowdy-rewards/"
```

### Codex on Windows PowerShell

```powershell
New-Item -ItemType Directory -Force "$HOME\.codex\skills" | Out-Null
Copy-Item -Recurse -Force ".\test-site-geolocation" "$HOME\.codex\skills\test-site-geolocation"
Copy-Item -Recurse -Force ".\schedule-rowdy-rewards" "$HOME\.codex\skills\schedule-rowdy-rewards"
```

### Claude Code on Windows PowerShell

```powershell
New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
Copy-Item -Recurse -Force ".\test-site-geolocation" "$HOME\.claude\skills\test-site-geolocation"
Copy-Item -Recurse -Force ".\schedule-rowdy-rewards" "$HOME\.claude\skills\schedule-rowdy-rewards"
```

Restart the selected agent if its top-level skills directory did not already exist. Claude Code otherwise detects `SKILL.md` changes live.

## 3. Connect the browser

### Codex

1. Sign in to Codex.
2. Connect its supported browser integration.
3. Open `https://utrowdyrewards.com` and sign in.
4. Run `$test-site-geolocation` manually once to confirm browser permissions and DevTools control.

### Claude Code

1. Install Claude Code and sign in using a direct Anthropic account.
2. Install Claude in Chrome version 1.0.36 or newer.
3. Start `claude --chrome`.
4. Run `/chrome`, confirm the extension is connected, select the intended browser, and allow actions on `utrowdyrewards.com`.
5. Sign in to Rowdy Rewards in that browser.
6. Run `/test-site-geolocation` manually once to clear one-time browser prompts.

Claude browser integration requires a direct Anthropic plan and browser sign-in. API-key-only, Bedrock, Vertex AI, and Microsoft Foundry sessions cannot use Claude in Chrome.

Claude Agent SDK sessions can discover the same skills from user or project `.claude/skills` directories when user or project setting sources and skills are enabled. The timed watcher launches the Claude Code CLI, so Claude Code must still be installed on the machine that owns the calendar hook.

## 4. Synchronize the event schedule

Invoke the scheduling skill in the selected agent:

```text
Codex: $schedule-rowdy-rewards
Claude Code: /schedule-rowdy-rewards
```

The agent reads the authenticated Rowdy Rewards event and detail pages, deduplicates by source event ID, writes the calendar entries, and replaces the local portable registry at:

```text
~/.rowdy-rewards/events.json
```

When no writable calendar integration is available, the skill exports:

```text
~/.rowdy-rewards/rowdy-rewards.ics
```

Import that file into Google Calendar, Outlook, Apple Calendar, Thunderbird, or another calendar application that accepts ICS files.

## 5. Install the timed hook

The default setup reads the portable registry created by the scheduling skill.

### Codex on macOS or Linux

```bash
python3 "$HOME/.codex/skills/schedule-rowdy-rewards/scripts/install_hook.py" --agent codex
```

### Claude Code on macOS or Linux

```bash
python3 "$HOME/.claude/skills/schedule-rowdy-rewards/scripts/install_hook.py" --agent claude
```

### Codex on Windows PowerShell

```powershell
py -3 "$HOME\.codex\skills\schedule-rowdy-rewards\scripts\install_hook.py" --agent codex
```

### Claude Code on Windows PowerShell

```powershell
py -3 "$HOME\.claude\skills\schedule-rowdy-rewards\scripts\install_hook.py" --agent claude
```

If the selected CLI is outside the system path, add `--agent-bin "/absolute/path/to/executable"`.

## Optional direct calendar-feed mode

The default registry mode is simplest and works without calendar credentials. To make a standard ICS calendar feed the watcher’s direct source, reinstall with one of these options:

```bash
python3 path/to/install_hook.py \
  --agent claude \
  --source ics-url \
  --source-value "https://calendar.example/private-feed.ics"
```

```bash
python3 path/to/install_hook.py \
  --agent codex \
  --source ics-file \
  --source-value "/absolute/path/to/calendar.ics"
```

A private ICS feed URL is a credential. Do not paste it into chat, logs, screenshots, or the repository. The installer stores it locally in `~/.rowdy-rewards/config.json`.

## 6. Validate the installation

Use the script from the selected agent’s skill directory.

```bash
python3 path/to/rowdy_rewards_calendar_hook.py --self-test
python3 path/to/rowdy_rewards_calendar_hook.py --check
```

On Windows, replace `python3` with `py -3`.

The check reports the platform, source, selected agent, installed test skill, matched physical and online events, and watcher status.

## How triggering works

One native background process checks the synchronized source every 30 seconds:

- macOS uses a LaunchAgent.
- Linux uses a systemd user service.
- Windows uses a process launched from the current user’s Startup folder.

At the start of a matching physical event, the watcher launches the configured agent with the event ID, URL, title, venue, and scheduled time. The agent loads `test-site-geolocation`, verifies the live event details, runs the authorized test, reports the result, and restores browser geolocation to **No override**.

The machine must be awake, the selected agent must be signed in, and the authenticated browser must be available. The trigger window lasts three minutes after the scheduled start. Missed windows are not replayed later.

## Logs and local data

All platforms use:

- Configuration: `~/.rowdy-rewards/config.json`
- Portable event registry: `~/.rowdy-rewards/events.json`
- Exported calendar: `~/.rowdy-rewards/rowdy-rewards.ics`
- Hook log: `~/.rowdy-rewards/hook.log`
- Handled-event state: `~/.rowdy-rewards/state.json`
- Watcher PID: `~/.rowdy-rewards/watcher.pid`

## Updating

Pull or download the newest package, repeat the two skill-copy commands for the selected agent, and reinstall the hook. Running the scheduling skill again refreshes the calendar and local registry without duplicating source event IDs.

## Uninstalling

```bash
python3 path/to/install_hook.py --uninstall
```

On Windows, use `py -3`. Uninstalling removes the native startup entry. It leaves the skills, calendar entries, logs, registry, configuration, and handled-event state in place.

## Additional troubleshooting

See the [portable watcher guide](schedule-rowdy-rewards/README.md) for platform-specific service checks, direct ICS mode, agent authentication, browser connection issues, and manual watcher operation.
