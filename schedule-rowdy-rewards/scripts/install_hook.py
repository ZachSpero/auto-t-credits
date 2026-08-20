"""Install or remove the Rowdy Rewards Calendar.app launchd hook."""
from __future__ import annotations

import argparse
import json
import os
import plistlib
import subprocess
from pathlib import Path


LABEL = "com.openai.rowdy-rewards-calendar-hook"
SKILL_DIR = Path(__file__).resolve().parent.parent
WATCHER = SKILL_DIR / "scripts" / "rowdy_rewards_calendar_hook.py"
CONFIG_FILE = Path.home() / ".codex" / "config" / "rowdy_rewards_calendar_hook.json"
PLIST_FILE = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
LOG_FILE = Path.home() / ".codex" / "logs" / "rowdy_rewards_calendar_hook.launchd.log"


def launchctl(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["launchctl", *args],
        capture_output=True,
        text=True,
        check=check,
    )


def uninstall() -> None:
    domain = f"gui/{os.getuid()}"
    launchctl("bootout", domain, str(PLIST_FILE), check=False)
    if PLIST_FILE.exists():
        PLIST_FILE.unlink()
    print(f"Removed {LABEL}")


def install(calendar_name: str, codex_bin: str | None) -> None:
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    PLIST_FILE.parent.mkdir(parents=True, exist_ok=True)
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

    config = {"calendar_name": calendar_name}
    if codex_bin:
        config["codex_bin"] = str(Path(codex_bin).expanduser().resolve())
    CONFIG_FILE.write_text(json.dumps(config, indent=2) + "\n")

    payload = {
        "Label": LABEL,
        "WorkingDirectory": str(SKILL_DIR),
        "ProgramArguments": ["/usr/bin/python3", str(WATCHER)],
        "StartInterval": 30,
        "RunAtLoad": True,
        "StandardOutPath": str(LOG_FILE),
        "StandardErrorPath": str(LOG_FILE),
    }
    with PLIST_FILE.open("wb") as handle:
        plistlib.dump(payload, handle)

    domain = f"gui/{os.getuid()}"
    launchctl("bootout", domain, str(PLIST_FILE), check=False)
    result = launchctl("bootstrap", domain, str(PLIST_FILE), check=False)
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or "launchctl bootstrap failed")
    launchctl("kickstart", f"{domain}/{LABEL}", check=False)
    print(f"Installed {LABEL} for Calendar.app calendar: {calendar_name}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--calendar", help="Exact Calendar.app calendar name")
    parser.add_argument("--codex-bin", help="Optional absolute path to the Codex executable")
    parser.add_argument("--uninstall", action="store_true")
    args = parser.parse_args()

    if args.uninstall:
        uninstall()
        return
    if not args.calendar:
        parser.error("--calendar is required unless --uninstall is used")
    install(args.calendar, args.codex_bin)


if __name__ == "__main__":
    main()
