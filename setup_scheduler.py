#!/usr/bin/env python3
"""
One-time setup: registers a Windows Task Scheduler job to run the Scout
digest every Monday at 14:00 local time.

Run this script once from within your activated virtual environment:
    python setup_scheduler.py
"""

import subprocess
import sys
import tempfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
BAT_FILE = BASE_DIR / "run.bat"
TASK_NAME = "Scout\\WeeklyDigest"
OLD_TASK_NAME = "PaperAgent\\WeeklyDigest"  # legacy name — removed on re-run

TASK_XML = """\
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Scout — weekly academic paper digest</Description>
  </RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>2026-03-24T14:00:00</StartBoundary>
      <ExecutionTimeLimit>PT3H</ExecutionTimeLimit>
      <Enabled>true</Enabled>
      <ScheduleByWeek>
        <WeeksInterval>1</WeeksInterval>
        <DaysOfWeek>
          <Monday/>
        </DaysOfWeek>
      </ScheduleByWeek>
    </CalendarTrigger>
  </Triggers>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT72H</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>"{bat_file}"</Command>
    </Exec>
  </Actions>
</Task>
"""


def create_bat_file():
    """Write run.bat — the script Task Scheduler will invoke."""
    python_exe = Path(sys.executable).resolve()
    bat_content = (
        f"@echo off\n"
        f'cd /d "{BASE_DIR}"\n'
        f'"{python_exe}" main.py >> "{BASE_DIR / "logs" / "run.log"}" 2>&1\n'
    )
    BAT_FILE.write_text(bat_content, encoding="utf-8")
    print(f"Created {BAT_FILE}")


def remove_old_task():
    """Delete the legacy PaperAgent task if it exists."""
    result = subprocess.run(
        ["schtasks", "/Delete", "/TN", OLD_TASK_NAME, "/F"],
        capture_output=True, text=True,
    )
    if result.returncode == 0:
        print(f"Removed legacy task: {OLD_TASK_NAME}")


def register_task():
    """Register the task via XML so all settings are applied correctly."""
    xml_content = TASK_XML.format(bat_file=BAT_FILE)

    # schtasks /Create /XML requires UTF-16 LE encoding
    with tempfile.NamedTemporaryFile(
        suffix=".xml", delete=False, mode="w", encoding="utf-16"
    ) as f:
        f.write(xml_content)
        tmp_path = f.name

    print(f"Registering task: {TASK_NAME}")
    result = subprocess.run(
        ["schtasks", "/Create", "/TN", TASK_NAME, "/XML", tmp_path, "/F"],
        capture_output=True, text=True,
    )
    Path(tmp_path).unlink(missing_ok=True)

    if result.returncode == 0:
        print("Task registered successfully.")
        print(result.stdout.strip())
    else:
        print("ERROR: Failed to register task.")
        print(result.stderr.strip())
        print(
            "\nIf you see an 'Access denied' error, re-run this script from an "
            "elevated (Administrator) Command Prompt."
        )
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


if __name__ == "__main__":
    print("Scout — Scheduler Setup")
    print("=" * 40)

    (BASE_DIR / "logs").mkdir(exist_ok=True)

    create_bat_file()
    remove_old_task()
    register_task()
    verify_task()

    print("\nSetup complete.")
    print("The digest will run every Monday at 14:00.")
    print("If the machine is off at 14:00, it will run as soon as it wakes up.")
    print("You can also run it manually at any time with:  python main.py")
