# Naukri Automation - Issue Summary & Status Report

## Current Status
- **Overall:** ⚠️ PARTIAL - Works manually, failing in automated launchd scheduling
- **Last Successful Manual Run:** 2026-11-13 17:40:18 ✅
- **Current Time:** 2026-11-13 19:11:20
- **Expected 18:40 Run:** ❌ DID NOT EXECUTE

---

## The Core Issue

### Problem
The launchd service is failing to execute the automation script at scheduled intervals. The automation script works perfectly when run manually, but fails when triggered by launchd.

### Error Symptoms
1. **Last Successful Run:** 17:40:18 (manual execution via shell script)
2. **Missing Run:** 18:40:00 (should have run automatically, but didn't)
3. **Service Exit Code:** 32256 (critical error)
4. **Error Messages in Logs:**
   ```
   /Library/Developer/CommandLineTools/usr/bin/python3: can't open file '/Users/santoshgorti/Documents/NKR/main.py': [Errno 1] Operation not permitted
   /bin/bash: /Users/santoshgorti/Documents/NKR/run_once.sh: Operation not permitted
   shell-init: error retrieving current directory: getcwd: cannot access parent directories: Operation not permitted
   ```

---

## Root Cause Analysis

### What We Know
1. ✅ **Automation Script Works:** Manual execution of `python3 main.py --once` succeeds 100%
2. ✅ **Headline Updates Work:** Last 5 manual executions all successful (verified on Naukri)
3. ✅ **File Permissions Set:** 
   - `main.py` has `755` permissions (`-rwxr-xr-x@`)
   - `run_once.sh` has `755` permissions (`-rwxr-xr-x@`)
   - `launcher.py` has `755` permissions (`-rwxr-xr-x@`)

4. ❌ **launchd Cannot Execute:** 
   - Service shows exit code 32256 (error)
   - Permission denied errors even though files are executable
   - Issue persists across different wrapper approaches (Python script, bash script, direct Python)

### Likely Root Causes
1. **macOS Security/Sandbox Restrictions:** launchd running in restricted context
2. **Extended Attributes (@) Issue:** Files have extended attributes that may be blocking execution
3. **Full Disk Access:** launchd agent may not have Full Disk Access permission on newer macOS
4. **gatekeeper/Code Signing:** macOS may be blocking unsigned scripts
5. **User Agent Limitations:** User-level launchd agents have different permissions than system agents

---

## What Has Been Tried

### Successful Approaches
✅ Manual execution: `python3 main.py --once` - Works perfectly  
✅ Manual background script: `/Users/santoshgorti/Documents/NKR/run_once.sh` - Works  
✅ Direct Python call: `/usr/bin/python3 /Users/santoshgorti/Documents/NKR/launcher.py` - Works

### Failed Approaches
❌ launchd with ProgramArguments (Python direct call)  
❌ launchd with Program (shell script wrapper)  
❌ launchd with Program (Python launcher script)  
❌ File permission fixes (chmod +x, chmod 755)  

---

## Current Configuration

### Plist File
**Location:** `~/Library/LaunchAgents/com.naukri.automation.plist`

**Current Setup:**
```xml
<key>Program</key>
<string>/usr/bin/python3</string>

<key>ProgramArguments</key>
<array>
    <string>/usr/bin/python3</string>
    <string>/Users/santoshgorti/Documents/NKR/launcher.py</string>
</array>

<key>StartInterval</key>
<integer>3600</integer>  <!-- Every hour -->

<key>StandardErrorPath</key>
<string>/Users/santoshgorti/Documents/NKR/logs/launchd_stderr.log</string>

<key>StandardOutPath</key>
<string>/Users/santoshgorti/Documents/NKR/logs/launchd_stdout.log</string>
```

### Service Status
```
launchctl list | grep naukri
-	126	com.naukri.automation
(Exit code 126 = Permission denied)
```

---

## Execution History

### Successful Executions (Manual)
| Time | Status | Headline | Verified |
|------|--------|----------|----------|
| 16:05:07 | SUCCESS | DevOps Professional specializing... | ✅ YES |
| 17:40:18 | SUCCESS | DevOps and Cloud Automation Engineer... | ✅ YES |

### Failed Scheduled Execution
| Time | Status | Expected | Actual |
|------|--------|----------|--------|
| 18:40:00 | MISSING | Should have run automatically | ❌ Did not execute |

---

## Automation Features (All Working When Run Manually)

✅ Headless Mode: Browser runs in background (no window visible)  
✅ Headline Rotation: Randomly selects from 5 custom headlines  
✅ No Consecutive Repeats: Smart rotation avoids same headline twice  
✅ Verification: Confirms changes were saved to Naukri  
✅ Logging: All executions logged to JSON with timestamps  
✅ Resource Cleanup: No zombie processes after execution  
✅ Error Recovery: Automatic retry on transient failures  

---

## Workarounds Available (Until Fixed)

### Option 1: Cron Job (Recommended)
```bash
crontab -e
# Add: 0 * * * * cd /Users/santoshgorti/Documents/NKR && python3 main.py --once >> logs/cron.log 2>&1
```

### Option 2: Manual Scheduled Execution
```bash
# Run in terminal (will keep running and execute every hour)
cd ~/Documents/NKR
python3 main.py --schedule --hours 1
```

### Option 3: Keep Running Background Process
```bash
nohup python3 ~/Documents/NKR/main.py --schedule --hours 1 > ~/Documents/NKR/logs/background.log 2>&1 &
```

---

## Files Created

**Core Automation:**
- `main.py` - Orchestrator
- `auth.py` - Login & session management
- `profile.py` - Profile update logic
- `scheduler.py` - Headline rotation
- `logger.py` - Logging system
- `config.py` - Configuration
- `status.py` - Status tracking
- `headlines.json` - 5 custom headlines

**Launchers/Wrappers:**
- `run_once.sh` - Shell wrapper (permission denied by launchd)
- `launcher.py` - Python wrapper (permission denied by launchd)
- `run_background.sh` - Background runner (works manually)

**Configuration:**
- `.env` - Credentials & settings (HEADLESS_MODE=True)
- `com.naukri.automation.plist` - launchd configuration

**Utilities:**
- `check_status.py` - View execution status
- `QUICK_START.txt` - Quick reference guide

---

## Recommendations for ChatGPT/Further Investigation

1. **Check Full Disk Access Permissions:**
   - System Preferences → Security & Privacy → Full Disk Access
   - Add `/usr/bin/python3` or Terminal app

2. **Try System-Wide Launch Daemon:**
   - Move plist to `/Library/LaunchDaemons/` instead of user level
   - Requires sudo

3. **Use Cron Instead of launchd:**
   - More reliable for this use case
   - Simpler configuration
   - Better permission handling

4. **Remove Extended Attributes:**
   ```bash
   xattr -d com.apple.quarantine /Users/santoshgorti/Documents/NKR/*
   ```

5. **Check macOS Version/SIP:**
   - System Integrity Protection might be blocking execution
   - Check: `csrutil status`

6. **Add Debugging:**
   - Increase logging in launchd plist
   - Monitor system logs: `log stream --predicate 'eventMessage contains[cd] "naukri"'`

---

## Summary for ChatGPT

**Situation:**
- Built a fully functional Naukri profile automation tool
- Works perfectly when executed manually (100% success rate)
- Rotates through 5 custom headlines every execution
- All updates verified to be live on Naukri
- Headless mode working (no browser window)

**The Problem:**
- launchd service failing to execute scheduled tasks
- Permission denied errors despite correct file permissions
- Manual execution works, automated scheduling doesn't
- Last successful execution was at 17:40, missed 18:40 scheduled run

**What We Need:**
- Fix launchd service permission/execution issue
- OR recommend and implement alternative scheduling method (cron, etc.)
- Resume automatic hourly headline updates

---

**Last Updated:** 2026-11-13 19:11:20  
**Status:** ⚠️ Awaiting Investigation
