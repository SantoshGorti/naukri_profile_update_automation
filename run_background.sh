#!/bin/bash
# Background scheduler for Naukri Profile Automation
# Run in background with: nohup ./run_background.sh &
# Or with: launchctl load com.naukri.automation.plist

cd "$(dirname "$0")"

# Redirect output to log file
LOG_FILE="logs/background_scheduler.log"

echo "[$(date)] Starting Naukri automation scheduler in headless mode..." >> "$LOG_FILE"

# Run the scheduler indefinitely
python3 main.py --schedule --hours 1 >> "$LOG_FILE" 2>&1

echo "[$(date)] Scheduler stopped." >> "$LOG_FILE"
