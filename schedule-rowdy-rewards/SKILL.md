---
name: schedule-rowdy-rewards
description: Scrape upcoming Rowdy Rewards events from the authenticated events page, synchronize them to Google Calendar, and maintain the local Calendar.app hook that invokes the Rowdy Rewards geolocation test at each physical event's start time. Use when the user asks to sync, schedule, or refresh Rowdy Rewards events and test runs.
---

# Schedule Rowdy Rewards

Synchronize the authoritative schedule at `https://utrowdyrewards.com/events` in `America/New_York`. Use the user's authenticated Chrome session to read the site, Google Calendar for calendar records, and the installed Calendar.app watcher for timed test execution.

## Dependencies

- Load and follow `$test-site-geolocation` when the Calendar.app hook fires for a physical event.
- Use the primary Google Calendar unless the user supplies a writable secondary `calendar_id`.
- Use `scripts/rowdy_rewards_calendar_hook.py` and its `launchd` agent. Never create Codex cron or heartbeat automations for individual events.

## Scrape

1. Open the events page and wait for the schedule to render.
2. Extract every event link whose path matches `/events/<id>`. Open each detail page and capture the source event ID, title, displayed date and start time, venue, points text, attendance mode, stay-late threshold or deadline, and detail URL.
3. Interpret dates in `America/New_York`. Infer the year from the schedule's displayed month and the current site calendar, not from an earlier run.
4. Deduplicate by source event ID. If the same event appears more than once, keep the record from its detail URL.
5. Classify venues containing `Online` as online events. Treat every other venue as physical unless the detail page says otherwise.

## Calendar synchronization

For each scraped event, search the selected calendar within the event's day for `Rowdy Rewards <source-event-id>` in the description.

- If absent, create a solo event titled `Rowdy Rewards: <event title>`.
- Start it at the scraped start time and set the timezone to `America/New_York`.
- If the source publishes no end time, use a transparent 30-minute schedule marker and state that assumption in the description.
- Include the source event ID, venue, points text, detail URL, attendance mode, and every explicit timing requirement in the description. Preserve conflicting source times and label which came from the event header versus additional details. Include the marker `Rowdy Rewards <source-event-id>`.
- Use `attendees=[]`, `add_google_meet=false`, `self_attendance="accepted"`, and no recurrence.
- If an existing synced event has changed, read it and update only the changed title, time, location, or description. Never create a duplicate.

## Calendar hook

The calendar entries are the schedule. Install one local watcher with `scripts/install_hook.py` using the tester's exact Calendar.app calendar name. The watcher polls that synced calendar, matches the `Rowdy Rewards <source-event-id>` description marker, and fires once when a physical event reaches its start time. Read `README.md` before installing or troubleshooting the hook.

The watcher launches Codex non-interactively with a prompt that must:

1. Invoke `$test-site-geolocation` for the exact source event ID and detail URL.
2. Verify the event title, venue, and start time against the live detail page before testing.
3. Run only in the user-authorized Rowdy Rewards test environment.
4. Report the observed result and any unmet prerequisite.
5. Restore Chrome Sensors to **No override** after the test.

The watcher skips online events. Keep their calendar entries and report that geolocation was inapplicable.

The hook is idempotent by Calendar event UID and records an event as handled only after Codex exits successfully. Run `--check` after calendar synchronization and `--self-test` after changing the script. Do not install a second watcher.

## Reconciliation report

Report counts and identify records in these groups:

- Scraped events.
- Calendar events created, updated, unchanged, or blocked.
- Calendar hook status, matched physical events, skipped online events, and any blocked local prerequisite.

Keep scraped facts, scheduling assumptions, and external writes distinct. If the calendar connection or automation scheduler is unavailable, still save the normalized scrape and report the exact blocked layer.
