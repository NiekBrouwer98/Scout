#!/usr/bin/env python3
"""
One-time setup: registers a Windows Task Scheduler job to run the paper
digest every Monday at 14:00 local time.

Run this script once from within your activated virtual environment:
    python setup_scheduler.py
"""

import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
BAT_FILE = BASE_DIR / "run.bat"
TASK_NAME = "Scout\\WeeklyDigest"


def create_bat_file():
    """Write run.bat — the script Task Scheduler will invoke."""
    python_exe = Path(sys.executable).resolve()

    bat_content = f"""@echo off
cd /d "{BASE_DIR}"
"{python_exe}" main.py >> "{BASE_DIR / "logs" / "run.log"}" 2>&1
"""
    BAT_FILE.write_text(bat_content, encoding="utf-8")
    print(f"Created {BAT_FILE}")


def register_task():
    """Register the task with Windows Task Scheduler."""
    cmd = [
        "schtasks", "/Create",
        "/TN", TASK_NAME,
        "/TR", f'"{BAT_FILE}"',
        "/SC", "WEEKLY",
        "/D", "MON",
        "/ST", "14:00",
        "/F",  # force overwrite if already exists
    ]

    print(f"Registering task: {TASK_NAME}")
    print(f"Command: {' '.join(cmd)}\n")

    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode == 0:
        print("Task registered successfully.")
        print(result.stdout.strip())
    else:
        print("ERROR: Failed to register task.")
        print(result.stderr.strip())
        print("\nIf you see an 'Access denied' error, try running this script")
        print("from an elevated (Administrator) Command Prompt.")
        sys.exit(1)


def verify_task():
    """Print the registered task details for confirmation."""
    result = subprocess.run(
        ["schtasks", "/Query", "/TN", TASK_NAME, "/FO", "LIST"],
        capture_output=True, text=True,
    )
    if result.returncode == 0:
        print("\nTask details:")
        print(result.stdout.strip())
    else:
        print("Could not query task details (this is non-fatal).")


if __name__ == "__main__":
    print("Scout — Scheduler Setup")
    print("=" * 40)

    (BASE_DIR / "logs").mkdir(exist_ok=True)

    create_bat_file()
    register_task()
    verify_task()

    print("\nSetup complete.")
    print("The digest will run every Monday at 14:00.")
    print("You can also run it manually at any time with:  python main.py")
