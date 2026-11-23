# Naukri Automation - Background Scheduling Guide

## ✅ Prerequisites
- Headless Mode: **ENABLED** (set in `.env`)
- Python 3 installed
- All dependencies installed: `pip install -r requirements.txt`

---

## 🎯 Method 1: macOS launchd (RECOMMENDED)

**Best for:** Persistent background automation on macOS.

### Setup (One-time)

```bash
# Load the automation job
launchctl load ~/Library/LaunchAgents/com.naukri.automation.plist

# Verify it loaded
launchctl list | grep naukri
```

### Usage

```bash
# Start automation
launchctl load ~/Library/LaunchAgents/com.naukri.automation.plist

# Stop automation
launchctl unload ~/Library/LaunchAgents/com.naukri.automation.plist

# Restart automation
launchctl unload ~/Library/LaunchAgents/com.naukri.automation.plist
launchctl load ~/Library/LaunchAgents/com.naukri.automation.plist

# View logs
tail -f ~/Documents/NKR/logs/launchd_stdout.log
tail -f ~/Documents/NKR/logs/launchd_stderr.log
```

### What It Does
- Runs `python3 main.py --once` **every hour**
- Runs in background (no window opens)
- Starts automatically on login
- Restarts automatically on failure
- Logs to `logs/launchd_stdout.log` and `logs/launchd_stderr.log`

**Edit `StartInterval`** in the plist to change frequency:
- `3600` = every hour (default)
- `1800` = every 30 minutes
- `7200` = every 2 hours
- `86400` = every 24 hours

---

## 🎯 Method 2: Using run_background.sh

**Best for:** Manual control or testing.

### Setup

```bash
cd ~/Documents/NKR

# Start in background
nohup ./run_background.sh &

# Or start with output visible
./run_background.sh

# View logs
tail -f logs/background_scheduler.log
```

### Stop

```bash
# Find the process
ps aux | grep "run_background"

# Kill it
kill -9 <PID>
```

---

## 🎯 Method 3: Cron Job

**Best for:** Simple scheduled runs.

### Setup

```bash
# Edit crontab
crontab -e

# Add this line (run every hour at minute 0):
0 * * * * cd /Users/santoshgorti/Documents/NKR && python3 main.py --once >> logs/cron.log 2>&1

# Run every 30 minutes:
*/30 * * * * cd /Users/santoshgorti/Documents/NKR && python3 main.py --once >> logs/cron.log 2>&1

# Run every 6 hours:
0 */6 * * * cd /Users/santoshgorti/Documents/NKR && python3 main.py --once >> logs/cron.log 2>&1
```

### Verify

```bash
# List your cron jobs
crontab -l

# View logs
tail -f logs/cron.log
```

---

## 🎯 Method 4: Manual Scheduled Mode

**Best for:** Testing or when you want full control.

```bash
cd ~/Documents/NKR

# Run scheduler (will run forever until Ctrl+C)
python3 main.py --schedule --hours 1

# Run with custom interval (every 2 hours)
python3 main.py --schedule --hours 2

# Run with custom interval (every 6 hours)
python3 main.py --schedule --hours 6
```

---

## 📊 Comparison

| Method | Setup Difficulty | Always Running | Auto-Restart | Best For |
|--------|------------------|-----------------|-------------|----------|
| launchd (✓ BEST) | Easy | Yes | Yes | Persistent automation |
| run_background.sh | Very Easy | Manual | No | Quick testing |
| Cron | Medium | Yes | No | Simple schedules |
| Manual Mode | Very Easy | Manual | No | Testing/debugging |

---

## ✅ Verification Steps

### 1. Check Headless Mode
```bash
cd ~/Documents/NKR
python3 -c "from config import HEADLESS_MODE; print(f'Headless: {HEADLESS_MODE}')"
# Should output: Headless: True
```

### 2. Test Single Run (Background)
```bash
cd ~/Documents/NKR
python3 main.py --once

# No browser window should appear
# Check logs for success:
tail -20 logs/naukri_automation.log
```

### 3. Check Status
```bash
cd ~/Documents/NKR
python3 check_status.py

# Should show recent execution
```

### 4. Verify No Processes Linger
```bash
# Should return nothing (no zombie processes)
pgrep -f chromedriver
```

---

## 🚨 Troubleshooting

### Problem: Browser still opens in headless mode

**Solution:**
```bash
# Verify HEADLESS_MODE setting
cat .env | grep HEADLESS_MODE
# Should show: HEADLESS_MODE=True

# Verify it's loaded
python3 -c "from config import HEADLESS_MODE; print(HEADLESS_MODE)"
# Should print: True
```

### Problem: launchd job not running

**Solution:**
```bash
# Check if it's loaded
launchctl list | grep naukri

# Reload it
launchctl unload ~/Library/LaunchAgents/com.naukri.automation.plist
launchctl load ~/Library/LaunchAgents/com.naukri.automation.plist

# Check logs
tail -50 ~/Documents/NKR/logs/launchd_stderr.log
```

### Problem: Jobs not executing at all

**Solution:**
```bash
# Check permissions
ls -lh ~/Library/LaunchAgents/com.naukri.automation.plist

# Should be readable by you. If not:
chmod 644 ~/Library/LaunchAgents/com.naukri.automation.plist

# Reload
launchctl unload ~/Library/LaunchAgents/com.naukri.automation.plist
launchctl load ~/Library/LaunchAgents/com.naukri.automation.plist
```

### Problem: Can't find Python 3

**Solution:**
```bash
# Find the correct Python path
which python3

# Edit the plist file and update:
# <string>/usr/local/bin/python3</string>
# (or whatever `which python3` returned)
```

---

## 🎊 Recommended Setup

### For Best Results:

1. **Enable Headless Mode** ✓ (Already done in `.env`)

2. **Use launchd** (macOS native):
   ```bash
   launchctl load ~/Library/LaunchAgents/com.naukri.automation.plist
   ```

3. **Monitor status** (optional):
   ```bash
   # Every 5 minutes, check status
   watch -n 300 'cd ~/Documents/NKR && python3 check_status.py'
   ```

4. **Review logs** (weekly):
   ```bash
   cat ~/Documents/NKR/logs/execution_log.json | python3 -m json.tool
   ```

---

## 📋 Current Configuration

**Headless Mode:** ✅ Enabled  
**Auto-Scheduling Method:** launchd (recommended)  
**Frequency:** Every hour  
**Logging:** Enabled  
**Status Tracking:** Enabled  

---

## ✨ What Happens When Running

✓ No browser window opens  
✓ Automation runs in background  
✓ Selects next headline from your list  
✓ Updates your Naukri profile  
✓ Logs result to `logs/execution_log.json`  
✓ Updates status file at `logs/status.json`  
✓ Cleans up resources automatically  

---

## 🚀 Start Automation Now

```bash
# Recommended: Use launchd (persistent)
launchctl load ~/Library/LaunchAgents/com.naukri.automation.plist

# Or test first with manual mode:
cd ~/Documents/NKR
python3 main.py --once
```

---

**Status:** ✅ Ready for Background Execution  
**Headlines:** Protected (your custom versions preserved)  
**Headless Mode:** Enabled  
**Scheduling:** Configured
