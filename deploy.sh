#!/bin/bash
#
# Naukri Automation - Deployment Helper
# Sets up launchd scheduler for hourly execution
#

set -e

PROJECT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
USERNAME=$(whoami)
HOME_DIR=$(eval echo ~$USERNAME)

echo "=================================================="
echo "Naukri Automation - Production Deployment"
echo "=================================================="
echo ""

# Color codes
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Step 1: Verify environment
echo "Step 1: Verifying environment..."
if [ ! -f "$PROJECT_DIR/.env" ]; then
    echo -e "${RED}✗ FAILED${NC}: .env file not found"
    echo "  Create .env with NAUKRI_EMAIL and NAUKRI_PASSWORD"
    exit 1
fi
echo -e "${GREEN}✓${NC} .env file found"

if [ ! -f "$PROJECT_DIR/headlines.json" ]; then
    echo -e "${RED}✗ FAILED${NC}: headlines.json not found"
    exit 1
fi
echo -e "${GREEN}✓${NC} headlines.json found"

# Step 2: Test single execution
echo ""
echo "Step 2: Running test execution..."
if python3 "$PROJECT_DIR/main.py" --once > /tmp/naukri_test.log 2>&1; then
    if grep -q "SUCCESS\|PARTIAL_SUCCESS" /tmp/naukri_test.log; then
        echo -e "${GREEN}✓${NC} Test execution successful"
    else
        echo -e "${YELLOW}⚠${NC} Test execution completed but status unclear"
        tail -20 /tmp/naukri_test.log
    fi
else
    echo -e "${RED}✗ FAILED${NC}: Test execution failed"
    tail -50 /tmp/naukri_test.log
    exit 1
fi

# Step 3: Check status display
echo ""
echo "Step 3: Testing status display..."
python3 "$PROJECT_DIR/check_status.py" > /dev/null 2>&1
if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓${NC} Status display working"
else
    echo -e "${RED}✗ FAILED${NC}: Status display not working"
    exit 1
fi

# Step 4: Deploy launchd agent
echo ""
echo "Step 4: Setting up launchd scheduler..."

PLIST_FILE="$HOME_DIR/Library/LaunchAgents/com.naukri.automation.plist"
PLIST_DIR="$HOME_DIR/Library/LaunchAgents"

# Create LaunchAgents directory if it doesn't exist
mkdir -p "$PLIST_DIR"

# Create the plist file
cat > "$PLIST_FILE" << EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.naukri.automation</string>
    
    <key>ProgramArguments</key>
    <array>
        <string>/usr/bin/python3</string>
        <string>$PROJECT_DIR/main.py</string>
        <string>--once</string>
    </array>
    
    <key>WorkingDirectory</key>
    <string>$PROJECT_DIR</string>
    
    <key>StandardOutPath</key>
    <string>$PROJECT_DIR/logs/scheduler.log</string>
    
    <key>StandardErrorPath</key>
    <string>$PROJECT_DIR/logs/scheduler.err</string>
    
    <key>StartCalendarInterval</key>
    <array>
        <dict>
            <key>Minute</key>
            <integer>0</integer>
        </dict>
    </array>
    
    <key>RunAtLoad</key>
    <false/>
</dict>
</plist>
EOF

echo -e "${GREEN}✓${NC} plist file created at $PLIST_FILE"

# Check if already loaded and unload if necessary
if launchctl list | grep -q "com.naukri.automation"; then
    echo "  Unloading existing agent..."
    launchctl unload "$PLIST_FILE" 2>/dev/null || true
    sleep 1
fi

# Load the new agent
launchctl load "$PLIST_FILE"
sleep 1

if launchctl list | grep -q "com.naukri.automation"; then
    echo -e "${GREEN}✓${NC} launchd agent loaded successfully"
else
    echo -e "${RED}✗ FAILED${NC}: Could not load launchd agent"
    exit 1
fi

# Step 5: Verify scheduler
echo ""
echo "Step 5: Verifying scheduler configuration..."
echo -e "${GREEN}✓${NC} Automation will run at the start of each hour (HH:00)"
echo -e "${GREEN}✓${NC} Logs will be written to: $PROJECT_DIR/logs/"
echo -e "${GREEN}✓${NC} Status can be checked with: python3 $PROJECT_DIR/check_status.py"

# Summary
echo ""
echo "=================================================="
echo -e "${GREEN}✓ DEPLOYMENT COMPLETE${NC}"
echo "=================================================="
echo ""
echo "Next steps:"
echo "  1. Check status: python3 $PROJECT_DIR/check_status.py"
echo "  2. View logs: tail -f $PROJECT_DIR/logs/naukri_automation.*.log"
echo "  3. Monitor: launchctl list | grep naukri"
echo ""
echo "To stop the automation:"
echo "  launchctl unload $PLIST_FILE"
echo ""
echo "To restart the automation:"
echo "  launchctl unload $PLIST_FILE"
echo "  launchctl load $PLIST_FILE"
echo ""
