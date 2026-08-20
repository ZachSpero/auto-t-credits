"""Install the portable Rowdy Rewards calendar watcher for this operating system."""
from __future__ import annotations

import argparse
import json
import os
import plistlib
import shutil
import signal
import subprocess
import sys
from pathlib import Path


LABEL = "com.openai.rowdy-rewards-calendar-hook"
SERVICE_NAME = "rowdy-rewards-calendar-hook.service"
SKILL_DIR = Path(__file__).resolve().parent.parent
WATCHER = SKILL_DIR / "scripts" / "rowdy_rewards_calendar_hook.py"
DATA_DIR = Path(os.environ.get("ROWDY_REWARDS_HOME", Path.home() / ".rowdy-rewards"))
CONFIG_FILE = DATA_DIR / "config.json"
PID_FILE = DATA_DIR / "watcher.pid"
SERVICE_LOG = DATA_DIR / "service.log"
PLIST_FILE = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
SYSTEMD_FILE = Path.home() / ".config" / "systemd" / "user" / SERVICE_NAME


def startup_file() -> Path:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        raise RuntimeError("APPDATA is unavailable, so the Windows Startup folder cannot be found")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "RowdyRewardsCalendarHook.cmd"


def run(command: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, text=True, check=check)


def stop_pid() -> None:
    if not PID_FILE.exists():
        return
    try:
        pid = int(PID_FILE.read_text(encoding="utf-8").strip())
        os.kill(pid, signal.SIGTERM)
    except (ValueError, OSError):
        pass


def uninstall() -> None:
    if sys.platform == "darwin":
        domain = f"gui/{os.getuid()}"
        run(["launchctl", "bootout", domain, str(PLIST_FILE)], check=False)
        PLIST_FILE.unlink(missing_ok=True)
    elif sys.platform.startswith("linux"):
        run(["systemctl", "--user", "disable", "--now", SERVICE_NAME], check=False)
        SYSTEMD_FILE.unlink(missing_ok=True)
        run(["systemctl", "--user", "daemon-reload"], check=False)
    elif os.name == "nt":
        stop_pid()
        startup_file().unlink(missing_ok=True)
    else:
        stop_pid()
    print("Removed the Rowdy Rewards calendar watcher startup entry")


def python_for_background() -> Path:
    current = Path(sys.executable).resolve()
    if os.name == "nt":
        pythonw = current.with_name("pythonw.exe")
        if pythonw.exists():
            return pythonw
    return current


def install_macos(python: Path, interval: int) -> None:
    PLIST_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "Label": LABEL,
        "WorkingDirectory": str(SKILL_DIR),
        "ProgramArguments": [str(python), str(WATCHER), "--watch", "--interval", str(interval)],
        "KeepAlive": True,
        "RunAtLoad": True,
        "StandardOutPath": str(SERVICE_LOG),
        "StandardErrorPath": str(SERVICE_LOG),
    }
    with PLIST_FILE.open("wb") as handle:
        plistlib.dump(payload, handle)
    domain = f"gui/{os.getuid()}"
    run(["launchctl", "bootout", domain, str(PLIST_FILE)], check=False)
    result = run(["launchctl", "bootstrap", domain, str(PLIST_FILE)], check=False)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "launchctl bootstrap failed")
    run(["launchctl", "kickstart", f"{domain}/{LABEL}"], check=False)


def systemd_quote(value: Path | str) -> str:
    return str(value).replace("\\", "\\\\").replace(" ", "\\x20")


def install_linux(python: Path, interval: int) -> None:
    if shutil.which("systemctl") is None:
        raise RuntimeError("systemd user services are unavailable; run the watcher manually with --watch")
    SYSTEMD_FILE.parent.mkdir(parents=True, exist_ok=True)
    content = f"""[Unit]
Description=Rowdy Rewards calendar hook
After=network-online.target

[Service]
Type=simple
ExecStart={systemd_quote(python)} {systemd_quote(WATCHER)} --watch --interval {interval}
WorkingDirectory={systemd_quote(SKILL_DIR)}
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
"""
    SYSTEMD_FILE.write_text(content, encoding="utf-8")
    run(["systemctl", "--user", "daemon-reload"])
    result = run(["systemctl", "--user", "enable", "--now", SERVICE_NAME], check=False)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "systemctl --user enable failed")


def install_windows(python: Path, interval: int) -> None:
    target = startup_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    command = f'@echo off\r\nstart "" /B "{python}" "{WATCHER}" --watch --interval {interval}\r\n'
    target.write_text(command, encoding="utf-8")
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(
        [str(python), str(WATCHER), "--watch", "--interval", str(interval)],
        creationflags=flags,
        close_fds=True,
    )


def install(args: argparse.Namespace) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SERVICE_LOG.parent.mkdir(parents=True, exist_ok=True)
    config: dict[str, object] = {"agent": args.agent, "source": args.source}
    if args.agent_bin:
        config["agent_bin"] = str(Path(args.agent_bin).expanduser().resolve())
    if args.source_value:
        config["source_value"] = args.source_value
    if args.source in {"ics-url", "ics-file"} and not args.source_value:
        raise RuntimeError(f"--source-value is required when --source is {args.source}")
    CONFIG_FILE.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    if os.name != "nt":
        CONFIG_FILE.chmod(0o600)

    python = python_for_background()
    if sys.platform == "darwin":
        install_macos(python, args.interval)
        method = "LaunchAgent"
    elif sys.platform.startswith("linux"):
        install_linux(python, args.interval)
        method = "systemd user service"
    elif os.name == "nt":
        install_windows(python, args.interval)
        method = "Windows Startup folder"
    else:
        raise RuntimeError(f"Automatic startup is unsupported on {sys.platform}; run {WATCHER} --watch manually")
    print(f"Installed the Rowdy Rewards calendar watcher using {method}")
    print(f"Agent: {args.agent}; event source: {args.source}; interval: {args.interval} seconds")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", choices=["auto", "codex", "claude"], default="auto")
    parser.add_argument("--agent-bin", help="Optional path to the Codex or Claude executable")
    parser.add_argument("--source", choices=["registry", "ics-url", "ics-file"], default="registry")
    parser.add_argument("--source-value", help="Registry path, ICS URL, or ICS file path")
    parser.add_argument("--interval", type=int, default=30)
    parser.add_argument("--uninstall", action="store_true")
    args = parser.parse_args()
    if args.uninstall:
        uninstall()
        return
    if args.interval < 10:
        parser.error("--interval must be at least 10 seconds")
    try:
        install(args)
    except RuntimeError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
