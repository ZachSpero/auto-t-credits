---
name: schedule-rowdy-rewards
description: Scrape upcoming Rowdy Rewards events, synchronize them to a calendar, and maintain the portable local hook that invokes the Rowdy Rewards geolocation test at each physical event's start time. Use with Codex or Claude on macOS, Windows, or Linux when the user asks to sync, schedule, or refresh Rowdy Rewards events and test runs.
---

# Schedule Rowdy Rewards

Synchronize the authoritative schedule at `https://utrowdyrewards.com/events` in `America/New_York`. Use the current agent's connected Chromium browser to read the authenticated site. Use an available calendar connector or the signed-in calendar web interface for calendar records. Maintain the portable event registry for timed test execution.

## Dependencies

- Load and follow `test-site-geolocation` when the hook fires for a physical event. Codex invocation is `$test-site-geolocation`; Claude Code invocation is `/test-site-geolocation`.
- Use the primary Google Calendar unless the user supplies a writable secondary calendar. When a calendar connector is unavailable, use the authenticated calendar web interface or export the generated ICS file for manual import.
- Use `scripts/rowdy_rewards_calendar_hook.py` and `scripts/install_hook.py`. Never create cron jobs, per-event scheduled tasks, or recurring agent automations.

## Scrape

1. Open the events page and wait for the schedule to render.
2. Extract every event link whose path matches `/events/<id>`. Open each detail page and capture the source event ID, title, displayed date and start time, venue, points text, attendance mode, stay-late threshold or deadline, and detail URL.
3. Interpret dates in `America/New_York`. Infer the year from the schedule's displayed month and the current site calendar, not from an earlier run.
4. Deduplicate by source event ID. If the same event appears more than once, keep the record from its detail URL.
5. Classify venues containing `Online` as online events. Treat every other venue as physical unless the detail page says otherwise.

## Calendar and registry synchronization

For each scraped event, search the selected calendar within the event's day for `Rowdy Rewards <source-event-id>` in the description.

- If absent, create a solo event titled `Rowdy Rewards: <event title>`.
- Start it at the scraped start time and set the timezone to `America/New_York`.
- If the source publishes no end time, use a transparent 30-minute schedule marker and state that assumption in the description.
- Include the source event ID, venue, points text, detail URL, attendance mode, and every explicit timing requirement in the description. Preserve conflicting source times and label which came from the event header versus additional details. Include the marker `Rowdy Rewards <source-event-id>`.
- Use `attendees=[]`, `add_google_meet=false`, `self_attendance="accepted"`, and no recurrence.
- If an existing synced event has changed, read it and update only the changed title, time, location, or description. Never create a duplicate.

After scraping, replace the local registry through `scripts/rowdy_rewards_calendar_hook.py --sync-json <path>`. Pass a JSON list containing `id`, `title`, ISO 8601 `start` with UTC offset, `location`, `detail_url`, `description`, and `online` for every upcoming event. The script validates, deduplicates, and stores the portable schedule.

If no writable calendar integration is available, also run `--export-ics` and give the user the resulting `~/.rowdy-rewards/rowdy-rewards.ics` file for import. Keep the registry and calendar records sourced from the same normalized list.

## Portable calendar hook

The calendar entries and portable event registry represent the same schedule. Install one persistent local watcher with `scripts/install_hook.py`. It runs as a LaunchAgent on macOS, a systemd user service on Linux, or a Startup-folder process on Windows. It does not use cron or create one scheduled task per event. Read `README.md` before installing or troubleshooting the hook.

The default source is the local registry. A tester may instead configure a local ICS file or private ICS feed URL so the watcher reads a calendar directly. Treat a private ICS URL as a credential and never print or commit it.

The watcher launches the configured Codex or Claude Code CLI non-interactively with a prompt that must:

1. Invoke the installed `test-site-geolocation` skill for the exact source event ID and detail URL.
2. Verify the event title, venue, and start time against the live detail page before testing.
3. Run only in the user-authorized Rowdy Rewards test environment.
4. Report the observed result and any unmet prerequisite.
5. Restore Chrome Sensors to **No override** after the test.

The watcher skips online events. Keep their calendar entries and report that geolocation was inapplicable.

The hook is idempotent by event UID and records an event as handled only after the selected agent exits successfully. Run `--check` after calendar synchronization and `--self-test` after changing the script. Do not install a second watcher.

## Reconciliation report

Report counts and identify records in these groups:

- Scraped events.
- Calendar events created, updated, unchanged, or blocked.
- Registry and calendar synchronization status, hook status, matched physical events, skipped online events, and any blocked local prerequisite.

Keep scraped facts, scheduling assumptions, and external writes distinct. If the calendar connection or automation scheduler is unavailable, still save the normalized scrape and report the exact blocked layer.
