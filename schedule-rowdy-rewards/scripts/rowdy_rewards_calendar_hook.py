"""Run the Rowdy Rewards test skill when a synced calendar event starts.

This mirrors the local pre-meeting opener pattern: launchd polls Calendar.app,
Python filters a narrow trigger window, and a UID state file prevents duplicate
runs. Calendar events are the schedule. No Codex cron or heartbeat is created.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timedelta
from pathlib import Path


SUMMARY_PREFIX = "Rowdy Rewards:"
TRIGGER_WINDOW_MINUTES = 3
SKILL_DIR = Path(__file__).resolve().parent.parent
CONFIG_FILE = Path.home() / ".codex" / "config" / "rowdy_rewards_calendar_hook.json"
SKILL_FILE = SKILL_DIR.parent / "test-site-geolocation" / "SKILL.md"
STATE_FILE = Path.home() / ".codex" / "state" / "rowdy_rewards_calendar_hook.json"
LOCK_FILE = Path.home() / ".codex" / "state" / "rowdy_rewards_calendar_hook.lock"
LOG_FILE = Path.home() / ".codex" / "logs" / "rowdy_rewards_calendar_hook.log"

FETCH_EVENTS = r'''
on replace_text(find_text, replace_text, source_text)
    set AppleScript's text item delimiters to find_text
    set text_items to every text item of source_text
    set AppleScript's text item delimiters to replace_text
    set source_text to text_items as string
    set AppleScript's text item delimiters to ""
    return source_text
end replace_text

set winStart to (current date) - ({window_minutes} * minutes)
tell application "Calendar"
    set theCal to calendar "{calendar_name}"
    set theEvents to (every event of theCal whose start date is greater than or equal to winStart)
    set output to ""
    repeat with e in theEvents
        set eventSummary to summary of e
        if eventSummary starts with "{summary_prefix}" then
            set eventDescription to description of e
            if eventDescription is missing value then set eventDescription to ""
            set eventDescription to my replace_text(return, " ", eventDescription)
            set eventDescription to my replace_text(linefeed, " ", eventDescription)
            set eventLocation to location of e
            if eventLocation is missing value then set eventLocation to ""
            set output to output & (uid of e) & "|||" & ((start date of e) as string) & "|||" & eventSummary & "|||" & eventLocation & "|||" & eventDescription & linefeed
        end if
    end repeat
    return output
end tell
'''


def log(message: str) -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a") as handle:
        handle.write(f"{datetime.now().isoformat(timespec='seconds')} {message}\n")


def parse_applescript_date(value: str) -> datetime | None:
    try:
        return datetime.strptime(value, "%A, %B %d, %Y at %I:%M:%S %p")
    except ValueError:
        return None


def source_event_id(description: str) -> str | None:
    match = re.search(r"\bRowdy Rewards\s+(\d+)\b", description)
    return match.group(1) if match else None


def is_online(location: str, summary: str) -> bool:
    return "online" in f"{location} {summary}".lower()


def load_config() -> dict[str, str]:
    if not CONFIG_FILE.exists():
        return {}
    try:
        value = json.loads(CONFIG_FILE.read_text())
    except (json.JSONDecodeError, OSError):
        return {}
    return value if isinstance(value, dict) else {}


def applescript_string(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def find_codex_bin(config: dict[str, str]) -> Path | None:
    candidates = [
        config.get("codex_bin"),
        os.environ.get("CODEX_BIN"),
        shutil.which("codex"),
        "/Applications/ChatGPT.app/Contents/Resources/codex",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return None


def list_calendars() -> list[str]:
    result = subprocess.run(
        ["osascript", "-e", 'tell application "Calendar" to get name of every calendar'],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "Could not read Calendar.app")
    return [item.strip() for item in result.stdout.strip().split(",") if item.strip()]


def fetch_events(calendar_name: str) -> list[dict[str, str]]:
    script = FETCH_EVENTS.format(
        calendar_name=applescript_string(calendar_name),
        summary_prefix=SUMMARY_PREFIX,
        window_minutes=TRIGGER_WINDOW_MINUTES,
    )
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except subprocess.TimeoutExpired:
        log("Calendar.app query timed out")
        return []
    if result.returncode != 0:
        log(f"Calendar.app query failed: {result.stderr.strip()}")
        return []

    events = []
    for line in result.stdout.splitlines():
        parts = line.split("|||", 4)
        if len(parts) != 5:
            continue
        uid, start_text, summary, location, description = parts
        events.append(
            {
                "uid": uid,
                "start_text": start_text,
                "summary": summary,
                "location": location,
                "description": description,
            }
        )
    return events


def due_events(events: list[dict[str, str]], now: datetime | None = None) -> list[dict[str, str]]:
    now = now or datetime.now()
    window_start = now - timedelta(minutes=TRIGGER_WINDOW_MINUTES)
    due = []
    for event in events:
        start = parse_applescript_date(event["start_text"])
        if start is None:
            log(f"Could not parse start time for {event['summary']}: {event['start_text']}")
            continue
        if window_start <= start <= now:
            due.append(event)
    return due


def load_state() -> dict[str, str]:
    if not STATE_FILE.exists():
        return {}
    try:
        return json.loads(STATE_FILE.read_text())
    except (json.JSONDecodeError, OSError):
        return {}


def save_state(state: dict[str, str]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, sort_keys=True))


def prune_state(state: dict[str, str]) -> dict[str, str]:
    cutoff = datetime.now() - timedelta(days=30)
    kept = {}
    for uid, handled_at in state.items():
        try:
            if datetime.fromisoformat(handled_at) > cutoff:
                kept[uid] = handled_at
        except ValueError:
            continue
    return kept


def build_prompt(event: dict[str, str]) -> str | None:
    event_id = source_event_id(event["description"])
    if event_id is None:
        return None
    detail_url = f"https://utrowdyrewards.com/events/{event_id}"
    return (
        f"Use $test-site-geolocation to test Rowdy Rewards source event {event_id} "
        f"at {detail_url}. Calendar title: {event['summary']}. "
        f"Calendar venue: {event['location']}. Scheduled start: {event['start_text']}. "
        "Verify those values against the live detail page before testing. Run only in "
        "the user-authorized Rowdy Rewards test environment. Report the observed result "
        "and any unmet prerequisite. Restore Chrome Sensors to No override afterward."
    )


def run_codex(prompt: str, codex_bin: Path) -> bool:
    command = [
        str(codex_bin),
        "exec",
        "--skip-git-repo-check",
        "-C",
        str(Path.home()),
        "-s",
        "danger-full-access",
        "-a",
        "never",
        prompt,
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=1800)
    except subprocess.TimeoutExpired:
        log("Codex test timed out after 30 minutes")
        return False
    output = (result.stdout or result.stderr).strip()
    if output:
        log(f"Codex output: {output[-2000:]}")
    if result.returncode != 0:
        log(f"Codex exited with status {result.returncode}")
        return False
    return True


def configuration_errors(config: dict[str, str], codex_bin: Path | None) -> list[str]:
    errors = []
    if not config.get("calendar_name"):
        errors.append(f"calendar_name is missing from {CONFIG_FILE}")
    if codex_bin is None:
        errors.append("Codex executable not found")
    if not SKILL_FILE.exists():
        errors.append(f"test skill not found: {SKILL_FILE}")
    return errors


def self_test() -> None:
    assert source_event_id("Rowdy Rewards 134436 Points: 1") == "134436"
    assert source_event_id("no marker") is None
    assert is_online("Online - Canva", "Rowdy Rewards: Module")
    assert not is_online("Food City Center", "Rowdy Rewards: Volleyball")
    start = "Thursday, August 20, 2026 at 7:00:00 PM"
    event = {"start_text": start, "summary": "Rowdy Rewards: Test"}
    assert due_events([event], datetime(2026, 8, 20, 19, 1)) == [event]
    assert due_events([event], datetime(2026, 8, 20, 19, 4)) == []
    print("Self-test passed")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--list-calendars", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return

    if args.list_calendars:
        for calendar in list_calendars():
            print(calendar)
        return

    config = load_config()
    codex_bin = find_codex_bin(config)
    errors = configuration_errors(config, codex_bin)
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        raise SystemExit(1)

    calendar_name = config["calendar_name"]
    events = fetch_events(calendar_name)
    if args.check:
        physical = [e for e in events if not is_online(e["location"], e["summary"])]
        online = [e for e in events if is_online(e["location"], e["summary"])]
        missing_ids = [e["summary"] for e in events if source_event_id(e["description"]) is None]
        print(f"Calendar: {calendar_name}")
        print(f"Matched events: {len(events)} ({len(physical)} physical, {len(online)} online)")
        if missing_ids:
            print("Missing Rowdy Rewards event ID marker:")
            for summary in missing_ids:
                print(f"- {summary}")
            raise SystemExit(1)
        return

    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOCK_FILE.open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return

        state = prune_state(load_state())
        for event in due_events(events):
            if event["uid"] in state:
                continue
            if is_online(event["location"], event["summary"]):
                log(f"Skipping online event: {event['summary']}")
                state[event["uid"]] = datetime.now().isoformat(timespec="seconds")
                continue
            prompt = build_prompt(event)
            if prompt is None:
                log(f"Missing source event ID marker: {event['summary']}")
                continue
            if args.dry_run:
                print(prompt)
                continue
            log(f"Triggering test for {event['summary']} ({event['start_text']})")
            if run_codex(prompt, codex_bin):
                state[event["uid"]] = datetime.now().isoformat(timespec="seconds")
        if not args.dry_run:
            save_state(state)


if __name__ == "__main__":
    main()
