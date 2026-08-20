"""Run the Rowdy Rewards test agent when a portable calendar event starts.

The watcher can read a local normalized event registry, a local ICS file, or an
ICS feed URL. One persistent background process checks the event source. It
does not create cron jobs, per-event tasks, or recurring agent automations.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator


SUMMARY_PREFIX = "Rowdy Rewards:"
TRIGGER_WINDOW_MINUTES = 3
DEFAULT_INTERVAL_SECONDS = 30
SKILL_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("ROWDY_REWARDS_HOME", Path.home() / ".rowdy-rewards"))
CONFIG_FILE = DATA_DIR / "config.json"
EVENTS_FILE = DATA_DIR / "events.json"
ICS_FILE = DATA_DIR / "rowdy-rewards.ics"
STATE_FILE = DATA_DIR / "state.json"
LOCK_FILE = DATA_DIR / "run.lock"
PID_FILE = DATA_DIR / "watcher.pid"
LOG_FILE = DATA_DIR / "hook.log"


def log(message: str) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as handle:
        handle.write(f"{datetime.now().astimezone().isoformat(timespec='seconds')} {message}\n")


def read_json(path: Path, fallback: object) -> object:
    if not path.exists():
        return fallback
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return fallback


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)


def load_config() -> dict[str, object]:
    value = read_json(CONFIG_FILE, {})
    return value if isinstance(value, dict) else {}


def source_event_id(text: str) -> str | None:
    marker = re.search(r"\bRowdy Rewards\s+(\d+)\b", text)
    if marker:
        return marker.group(1)
    url = re.search(r"utrowdyrewards\.com/events/(\d+)", text)
    return url.group(1) if url else None


def detail_url(event_id: str, text: str = "") -> str:
    match = re.search(r"https://utrowdyrewards\.com/events/\d+", text)
    return match.group(0) if match else f"https://utrowdyrewards.com/events/{event_id}"


def is_online(location: str, summary: str, explicit: object = False) -> bool:
    return bool(explicit) or "online" in f"{location} {summary}".lower()


def parse_iso_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=datetime.now().astimezone().tzinfo)
    return parsed


def eastern_offset_for(local_value: datetime) -> timezone:
    year = local_value.year
    march_first = datetime(year, 3, 1)
    first_sunday = 1 + (6 - march_first.weekday()) % 7
    dst_start = datetime(year, 3, first_sunday + 7, 2)
    november_first = datetime(year, 11, 1)
    dst_end = datetime(year, 11, 1 + (6 - november_first.weekday()) % 7, 2)
    offset = -4 if dst_start <= local_value < dst_end else -5
    return timezone(timedelta(hours=offset), name="America/New_York")


def unfold_ics(text: str) -> list[str]:
    unfolded: list[str] = []
    for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw_line.startswith((" ", "\t")) and unfolded:
            unfolded[-1] += raw_line[1:]
        else:
            unfolded.append(raw_line)
    return unfolded


def parse_ics_property(line: str) -> tuple[str, dict[str, str], str] | None:
    if ":" not in line:
        return None
    left, value = line.split(":", 1)
    pieces = left.split(";")
    name = pieces[0].upper()
    params: dict[str, str] = {}
    for piece in pieces[1:]:
        if "=" in piece:
            key, param_value = piece.split("=", 1)
            params[key.upper()] = param_value.strip('"')
    return name, params, value


def unescape_ics(value: str) -> str:
    return (
        value.replace("\\n", "\n")
        .replace("\\N", "\n")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
    )


def parse_ics_datetime(value: str, params: dict[str, str]) -> datetime | None:
    if params.get("VALUE", "").upper() == "DATE" or len(value) == 8:
        return None
    utc = value.endswith("Z")
    clean = value[:-1] if utc else value
    date_format = "%Y%m%dT%H%M%S" if len(clean) >= 15 else "%Y%m%dT%H%M"
    try:
        parsed = datetime.strptime(clean, date_format)
    except ValueError:
        return None
    if utc:
        return parsed.replace(tzinfo=timezone.utc)
    if params.get("TZID") == "America/New_York":
        return parsed.replace(tzinfo=eastern_offset_for(parsed))
    return parsed.replace(tzinfo=datetime.now().astimezone().tzinfo)


def parse_ics_events(text: str) -> list[dict[str, object]]:
    events: list[dict[str, object]] = []
    current: dict[str, tuple[dict[str, str], str]] | None = None
    for line in unfold_ics(text):
        upper = line.upper()
        if upper == "BEGIN:VEVENT":
            current = {}
            continue
        if upper == "END:VEVENT":
            if current is not None:
                summary = unescape_ics(current.get("SUMMARY", ({}, ""))[1])
                description = unescape_ics(current.get("DESCRIPTION", ({}, ""))[1])
                location = unescape_ics(current.get("LOCATION", ({}, ""))[1])
                start_property = current.get("DTSTART")
                event_id = source_event_id(f"{description} {summary}")
                if summary.startswith(SUMMARY_PREFIX) and start_property and event_id:
                    start = parse_ics_datetime(start_property[1], start_property[0])
                    if start is not None:
                        events.append(
                            {
                                "uid": current.get("UID", ({}, f"rowdy-rewards-{event_id}"))[1],
                                "id": event_id,
                                "title": summary.removeprefix(SUMMARY_PREFIX).strip(),
                                "summary": summary,
                                "start": start,
                                "location": location,
                                "description": description,
                                "detail_url": detail_url(event_id, description),
                                "online": is_online(location, summary),
                            }
                        )
            current = None
            continue
        if current is None:
            continue
        parsed_property = parse_ics_property(line)
        if parsed_property:
            name, params, value = parsed_property
            if name in {"UID", "DTSTART", "SUMMARY", "LOCATION", "DESCRIPTION"}:
                current[name] = (params, value)
    return events


def load_registry_events(path: Path = EVENTS_FILE) -> list[dict[str, object]]:
    payload = read_json(path, [])
    raw_events = payload.get("events", []) if isinstance(payload, dict) else payload
    if not isinstance(raw_events, list):
        raise ValueError(f"Event registry must contain a JSON list: {path}")
    events: list[dict[str, object]] = []
    for raw in raw_events:
        if not isinstance(raw, dict):
            continue
        event_id = str(raw.get("id") or source_event_id(str(raw.get("description", ""))) or "")
        start_value = str(raw.get("start", ""))
        if not event_id or not start_value:
            continue
        title = str(raw.get("title") or raw.get("summary") or f"Event {event_id}")
        summary = str(raw.get("summary") or f"{SUMMARY_PREFIX} {title}")
        location = str(raw.get("location", ""))
        description = str(raw.get("description", f"Rowdy Rewards {event_id}"))
        events.append(
            {
                "uid": str(raw.get("uid") or f"rowdy-rewards-{event_id}"),
                "id": event_id,
                "title": title.removeprefix(SUMMARY_PREFIX).strip(),
                "summary": summary,
                "start": parse_iso_datetime(start_value),
                "location": location,
                "description": description,
                "detail_url": str(raw.get("detail_url") or detail_url(event_id, description)),
                "online": is_online(location, summary, raw.get("online", False)),
            }
        )
    return events


def fetch_ics_url(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "RowdyRewardsCalendarHook/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8-sig")


def load_events(config: dict[str, object]) -> list[dict[str, object]]:
    source = str(config.get("source", "registry"))
    value = str(config.get("source_value", ""))
    if source == "registry":
        return load_registry_events(Path(value).expanduser() if value else EVENTS_FILE)
    if source == "ics-file":
        if not value:
            raise ValueError("source_value is required for an ICS file")
        return parse_ics_events(Path(value).expanduser().read_text(encoding="utf-8-sig"))
    if source == "ics-url":
        if not value:
            raise ValueError("source_value is required for an ICS URL")
        return parse_ics_events(fetch_ics_url(value))
    raise ValueError(f"Unsupported event source: {source}")


def normalized_registry_payload(raw_payload: object) -> dict[str, object]:
    raw_events = raw_payload.get("events", []) if isinstance(raw_payload, dict) else raw_payload
    if not isinstance(raw_events, list):
        raise ValueError("Input must be a JSON list or an object containing an events list")
    normalized: list[dict[str, object]] = []
    seen: set[str] = set()
    for raw in raw_events:
        if not isinstance(raw, dict):
            raise ValueError("Every event must be a JSON object")
        event_id = str(raw.get("id", "")).strip()
        title = str(raw.get("title", "")).strip()
        start = str(raw.get("start", "")).strip()
        if not event_id.isdigit() or not title or not start:
            raise ValueError("Every event requires a numeric id, title, and ISO 8601 start")
        parse_iso_datetime(start)
        if event_id in seen:
            continue
        seen.add(event_id)
        location = str(raw.get("location", "")).strip()
        description = str(raw.get("description", "")).strip()
        marker = f"Rowdy Rewards {event_id}"
        if marker not in description:
            description = f"{marker}\n{description}".strip()
        normalized.append(
            {
                "uid": str(raw.get("uid") or f"rowdy-rewards-{event_id}"),
                "id": event_id,
                "title": title,
                "summary": f"{SUMMARY_PREFIX} {title}",
                "start": parse_iso_datetime(start).isoformat(),
                "location": location,
                "description": description,
                "detail_url": str(raw.get("detail_url") or detail_url(event_id)),
                "online": is_online(location, title, raw.get("online", False)),
            }
        )
    normalized.sort(key=lambda item: str(item["start"]))
    return {"timezone": "America/New_York", "events": normalized}


def escape_ics(value: object) -> str:
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace("\n", "\\n")
        .replace(",", "\\,")
        .replace(";", "\\;")
    )


def registry_to_ics(events: list[dict[str, object]]) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Rowdy Rewards Test Package//EN"]
    now_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for event in events:
        start = event["start"]
        assert isinstance(start, datetime)
        end = start + timedelta(minutes=30)
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{escape_ics(event['uid'])}",
                f"DTSTAMP:{now_stamp}",
                f"DTSTART:{start.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
                f"DTEND:{end.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
                f"SUMMARY:{escape_ics(event['summary'])}",
                f"LOCATION:{escape_ics(event['location'])}",
                f"DESCRIPTION:{escape_ics(event['description'])}",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def load_state() -> dict[str, str]:
    value = read_json(STATE_FILE, {})
    return value if isinstance(value, dict) else {}


def prune_state(state: dict[str, str]) -> dict[str, str]:
    cutoff = datetime.now().astimezone() - timedelta(days=30)
    kept: dict[str, str] = {}
    for uid, handled_at in state.items():
        try:
            if parse_iso_datetime(handled_at) > cutoff:
                kept[uid] = handled_at
        except ValueError:
            continue
    return kept


def due_events(
    events: list[dict[str, object]], now: datetime | None = None
) -> list[dict[str, object]]:
    current = now or datetime.now().astimezone()
    window_start = current - timedelta(minutes=TRIGGER_WINDOW_MINUTES)
    due: list[dict[str, object]] = []
    for event in events:
        start = event.get("start")
        if isinstance(start, datetime) and window_start <= start <= current:
            due.append(event)
    return due


def find_agent(config: dict[str, object]) -> tuple[str, Path] | None:
    requested = str(config.get("agent", "auto")).lower()
    explicit = str(config.get("agent_bin", "")).strip()
    if explicit:
        path = Path(explicit).expanduser()
        if path.exists():
            name = requested if requested in {"codex", "claude"} else path.stem.lower()
            return ("claude" if "claude" in name else "codex", path)
    candidates: list[tuple[str, str | None]] = []
    if requested in {"auto", "codex"}:
        candidates.extend(
            [
                ("codex", os.environ.get("CODEX_BIN")),
                ("codex", shutil.which("codex")),
                ("codex", "/Applications/ChatGPT.app/Contents/Resources/codex"),
            ]
        )
    if requested in {"auto", "claude"}:
        candidates.extend(
            [("claude", os.environ.get("CLAUDE_BIN")), ("claude", shutil.which("claude"))]
        )
    for name, candidate in candidates:
        if candidate and Path(candidate).exists():
            return name, Path(candidate)
    return None


def installed_skill_file(agent: str) -> Path:
    root = ".claude" if agent == "claude" else ".codex"
    return Path.home() / root / "skills" / "test-site-geolocation" / "SKILL.md"


def command_prefix(executable: Path) -> list[str]:
    if os.name == "nt" and executable.suffix.lower() in {".cmd", ".bat"}:
        return [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/s", "/c", str(executable)]
    return [str(executable)]


def build_prompt(event: dict[str, object], agent: str) -> str:
    invocation = "/test-site-geolocation" if agent == "claude" else "$test-site-geolocation"
    return (
        f"Use {invocation} to test Rowdy Rewards source event {event['id']} at "
        f"{event['detail_url']}. Calendar title: {event['summary']}. Calendar venue: "
        f"{event['location']}. Scheduled start: {event['start']}. Verify those values "
        "against the live detail page before testing. Run only in the user-authorized "
        "Rowdy Rewards test environment. Report the observed result and any unmet "
        "prerequisite. Restore browser geolocation to No override afterward."
    )


def build_agent_command(prompt: str, agent: str, executable: Path) -> list[str]:
    prefix = command_prefix(executable)
    if agent == "claude":
        return prefix + ["--chrome", "--permission-mode", "acceptEdits", "-p", prompt]
    return prefix + [
        "exec",
        "--skip-git-repo-check",
        "-C",
        str(Path.home()),
        "-s",
        "danger-full-access",
        "-c",
        'approval_policy="never"',
        prompt,
    ]


def run_agent(prompt: str, agent: str, executable: Path) -> bool:
    command = build_agent_command(prompt, agent, executable)
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=1800)
    except subprocess.TimeoutExpired:
        log(f"{agent} test timed out after 30 minutes")
        return False
    output = (result.stdout or result.stderr).strip()
    if output:
        log(f"{agent} output: {output[-4000:]}")
    if result.returncode != 0:
        log(f"{agent} exited with status {result.returncode}")
        return False
    return True


@contextmanager
def exclusive_run() -> Iterator[bool]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    descriptor: int | None = None
    acquired = False
    try:
        try:
            descriptor = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                stale = time.time() - LOCK_FILE.stat().st_mtime > 3600
            except OSError:
                stale = False
            if stale:
                LOCK_FILE.unlink(missing_ok=True)
                descriptor = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            else:
                yield False
                return
        os.write(descriptor, str(os.getpid()).encode())
        os.close(descriptor)
        descriptor = None
        acquired = True
        yield True
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if acquired:
            LOCK_FILE.unlink(missing_ok=True)


def run_once(config: dict[str, object], dry_run: bool = False) -> None:
    found_agent = find_agent(config)
    if found_agent is None:
        raise RuntimeError("Configured Codex or Claude executable was not found")
    agent, executable = found_agent
    skill_file = installed_skill_file(agent)
    if not skill_file.exists():
        raise RuntimeError(f"Required {agent} skill is not installed: {skill_file}")
    events = load_events(config)
    with exclusive_run() as acquired:
        if not acquired:
            return
        state = prune_state(load_state())
        for event in due_events(events):
            uid = str(event["uid"])
            if uid in state:
                continue
            if bool(event["online"]):
                log(f"Skipping online event: {event['summary']}")
                state[uid] = datetime.now().astimezone().isoformat(timespec="seconds")
                continue
            prompt = build_prompt(event, agent)
            if dry_run:
                print(prompt)
                continue
            log(f"Triggering {agent} for {event['summary']} at {event['start']}")
            if run_agent(prompt, agent, executable):
                state[uid] = datetime.now().astimezone().isoformat(timespec="seconds")
        if not dry_run:
            write_json(STATE_FILE, state)


def watcher_running() -> bool:
    if not PID_FILE.exists():
        return False
    try:
        pid = int(PID_FILE.read_text(encoding="utf-8").strip())
        os.kill(pid, 0)
        return True
    except (ValueError, OSError):
        PID_FILE.unlink(missing_ok=True)
        return False


def watch(config: dict[str, object], interval: int) -> None:
    if watcher_running():
        raise RuntimeError(f"A watcher is already running with PID {PID_FILE.read_text().strip()}")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(str(os.getpid()), encoding="utf-8")

    def stop_watcher(_signum: int, _frame: object) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop_watcher)
    signal.signal(signal.SIGINT, stop_watcher)
    log(f"Watcher started on {sys.platform} with a {interval}-second interval")
    try:
        while True:
            try:
                run_once(config)
            except Exception as error:
                log(f"Watcher check failed: {error}")
            time.sleep(interval)
    except KeyboardInterrupt:
        log("Watcher stopped")
    finally:
        PID_FILE.unlink(missing_ok=True)


def configuration_report(config: dict[str, object]) -> int:
    found_agent = find_agent(config)
    print(f"Platform: {sys.platform}")
    print(f"Event source: {config.get('source', 'registry')}")
    if found_agent:
        agent, executable = found_agent
        print(f"Agent: {agent} ({executable})")
        print(f"Skill: {installed_skill_file(agent)}")
    else:
        print("Agent: not found")
    try:
        events = load_events(config)
    except Exception as error:
        print(f"ERROR: {error}")
        return 1
    physical = [event for event in events if not bool(event["online"])]
    online = [event for event in events if bool(event["online"])]
    print(f"Matched events: {len(events)} ({len(physical)} physical, {len(online)} online)")
    print(f"Watcher running: {'yes' if watcher_running() else 'no'}")
    return 0 if found_agent and installed_skill_file(found_agent[0]).exists() else 1


def self_test() -> None:
    assert source_event_id("Rowdy Rewards 134436 Points: 1") == "134436"
    assert source_event_id("https://utrowdyrewards.com/events/138019") == "138019"
    assert source_event_id("no marker") is None
    sample = """BEGIN:VCALENDAR
BEGIN:VEVENT
UID:test-134436
DTSTART;TZID=America/New_York:20260820T190000
SUMMARY:Rowdy Rewards: Soccer vs. Milwaukee
LOCATION:Regal Soccer Stadium
DESCRIPTION:Rowdy Rewards 134436\\nhttps://utrowdyrewards.com/events/134436
END:VEVENT
END:VCALENDAR
"""
    events = parse_ics_events(sample)
    assert len(events) == 1
    assert events[0]["id"] == "134436"
    start = events[0]["start"]
    assert isinstance(start, datetime)
    assert start.utcoffset() == timedelta(hours=-4)
    assert due_events(events, start + timedelta(minutes=1)) == events
    assert due_events(events, start + timedelta(minutes=4)) == []
    payload = normalized_registry_payload(
        [{"id": "134436", "title": "Soccer", "start": "2026-08-20T19:00:00-04:00"}]
    )
    assert payload["events"][0]["description"] == "Rowdy Rewards 134436"
    assert "/test-site-geolocation" in build_prompt(events[0], "claude")
    assert "$test-site-geolocation" in build_prompt(events[0], "codex")
    codex_command = build_agent_command("test prompt", "codex", Path("/usr/bin/codex"))
    assert "-a" not in codex_command
    assert 'approval_policy="never"' in codex_command
    print("Self-test passed")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--watch", action="store_true")
    parser.add_argument("--interval", type=int, default=DEFAULT_INTERVAL_SECONDS)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--sync-json", metavar="PATH", help="Replace the local registry from JSON, or use - for stdin")
    parser.add_argument("--export-ics", nargs="?", const=str(ICS_FILE), metavar="PATH")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return
    config = load_config()
    configured_registry = (
        Path(str(config.get("source_value"))).expanduser()
        if config.get("source") == "registry" and config.get("source_value")
        else EVENTS_FILE
    )
    if args.sync_json:
        text = sys.stdin.read() if args.sync_json == "-" else Path(args.sync_json).read_text(encoding="utf-8")
        payload = normalized_registry_payload(json.loads(text))
        write_json(configured_registry, payload)
        print(f"Synchronized {len(payload['events'])} events to {configured_registry}")
    if args.export_ics:
        events = load_registry_events(configured_registry)
        output = Path(args.export_ics).expanduser()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(registry_to_ics(events), encoding="utf-8")
        print(f"Exported {len(events)} events to {output}")
    if args.sync_json or args.export_ics:
        return

    if args.check:
        raise SystemExit(configuration_report(config))
    if args.watch:
        if args.interval < 10:
            parser.error("--interval must be at least 10 seconds")
        watch(config, args.interval)
        return
    run_once(config, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
