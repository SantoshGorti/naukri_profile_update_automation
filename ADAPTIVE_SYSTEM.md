# Adaptive Element Discovery System

## Overview

The Naukri Profile Automation now includes an **Adaptive Element Discovery System** that automatically detects and adapts to page structure changes. This eliminates the need for manual updates when Naukri changes their UI.

## How It Works

### 1. **AdaptiveElementFinder** (`element_finder.py`)

The core of the adaptive system. It uses multiple strategies to locate elements:

**Strategies (in order):**
1. **Preferred ID** - Try the primary ID first
2. **Preferred Class** - Try the primary class second
3. **Page Analysis** - If standard locators fail, analyze the actual HTML using BeautifulSoup
4. **Discovery** - Extract element attributes (id, class, name) from the live page
5. **Fallback** - Use discovered attributes to find elements in Selenium

**Example:**
```python
from element_finder import AdaptiveElementFinder

finder = AdaptiveElementFinder(driver)

# Finds textarea with multiple fallback strategies
textarea = finder.find_textarea(
    preferred_id='FIELD_GPT_TEXTAREA_EDIT',
    preferred_class='textAreaField__control'
)

# Finds save button intelligently
save_button = finder.find_save_button()
```

### 2. **Profile Manager Integration** (`profile.py`)

The profile update workflow now uses AdaptiveElementFinder:

```
Edit Button Click
    ↓
Modal Appears
    ↓
[AdaptiveElementFinder] Find Textarea
    ├─ Try preferred ID → Success? Use it
    ├─ Try preferred class → Success? Use it
    └─ Analyze HTML → Extract new selectors → Use them
    ↓
Update Headline
    ↓
[AdaptiveElementFinder] Find Save Button
    ├─ Try aria-label='Save' → Success? Use it
    ├─ Try class 'btn-dark-ot' → Success? Use it
    └─ Analyze HTML → Extract new selectors → Use them
    ↓
Click & Save
    ↓
Success!
```

### 3. **Page Monitor** (`monitor_page_changes.py`)

Periodically checks for page structure changes and logs them for manual review.

**What it does:**
- Logs in to Naukri
- Navigates to profile page
- Analyzes page BEFORE edit button click
- Clicks edit button
- Analyzes page AFTER edit button click
- Detects changes (new elements, changed selectors)
- Saves detailed analysis to JSON files
- Suggests configuration updates

**Run it:**
```bash
python monitor_page_changes.py
```

**Output files created in `logs/`:**
- `page_monitor_before.json` - Page structure before edit
- `page_monitor_after.json` - Page structure after edit
- `page_monitor_changes.json` - Detected changes and recommendations
- `page_monitor_discoveries.json` - Element discovery details

**Example output:**
```json
{
  "timestamp": "2026-11-19T22:49:32.123456",
  "forms_before": 0,
  "forms_after": 1,
  "textareas_before": 0,
  "textareas_after": 1,
  "changes": [
    {
      "type": "new_textarea",
      "id": "FIELD_GPT_TEXTAREA_EDIT",
      "class": ["textAreaField__control"],
      "recommendation": "Update config to use ID 'FIELD_GPT_TEXTAREA_EDIT'"
    },
    {
      "type": "new_button",
      "aria_label": "Save",
      "recommendation": "Update save button selector for aria_label='Save'"
    }
  ]
}
```

## Features

### ✅ Automatic Fallback
When a primary locator fails, the system:
1. Automatically analyzes the page HTML
2. Discovers new element attributes
3. Uses the discovered attributes to find the element
4. Logs everything for your review

### ✅ Logging & Discovery
All discoveries are logged to:
- `logs/element_discoveries.json` - Discovered elements and methods
- `logs/page_structure_failed.json` - Full page structure when discovery fails

### ✅ Monitoring & Alerts
The monitor script tracks:
- Form structure changes
- New textareas
- New buttons
- Element attribute changes
- Provides recommendations for config updates

### ✅ Smart Waiting
The adaptive finder includes intelligent waits:
- Waits for elements to be present
- Waits for visibility
- Waits for clickability
- Handles dynamic content rendering

## Setup

### Installation

BeautifulSoup4 is already installed (or run):
```bash
pip install beautifulsoup4
```

### Automatic Monitoring (Optional)

Set up the monitor as a scheduled job. Examples:

**Via Cron (Linux/Mac):**
```bash
# Run every 6 hours
0 */6 * * * cd /Users/santoshgorti/Automation/NKR && /usr/bin/python3 monitor_page_changes.py >> logs/monitor.log 2>&1
```

**Via Launchd (Mac):**
Create `~/Library/LaunchAgents/com.naukri.monitor.plist` and load it with `launchctl load`.

## Troubleshooting

### If Element Discovery Fails

1. **Check the logs:**
   ```bash
   tail logs/element_discoveries.json
   tail logs/page_structure_failed.json
   ```

2. **Run the monitor to see current page structure:**
   ```bash
   python monitor_page_changes.py
   ```

3. **Manually inspect:**
   ```bash
   # Check discovered elements
   cat logs/page_monitor_after.json | grep -A 5 "textarea"
   ```

4. **Update config.py** with recommendations from the monitor

### If Adaptive Finder Still Fails

The system falls back to standard locators defined in `config.py`. If both fail:

1. Element discovery logs are saved
2. Page structure analysis is saved
3. Script logs recommendations
4. You can manually update `config.py`

## Configuration

### Current Selectors (`config.py`)

```python
LOCATORS = {
    "edit_headline_button": ("xpath", "//span[@aria-label='Edit Resume headline']"),
    "resume_headline_textarea": ("id", "FIELD_GPT_TEXTAREA_EDIT"),
    "save_button": ("xpath", "//button[@aria-label='Save' and contains(@class, 'btn')]"),
}
```

### Updating Selectors

When page structure changes:

1. Run the monitor:
   ```bash
   python monitor_page_changes.py
   ```

2. Check the recommendations in:
   ```bash
   cat logs/page_monitor_changes.json
   ```

3. Update `config.py` with new selectors

4. Commit changes:
   ```bash
   git add config.py && git commit -m "Update selectors for Naukri UI changes"
   ```

## Example: Handling a Page Change

**Scenario:** Naukri changes the textarea ID from `FIELD_GPT_TEXTAREA_EDIT` to `resume_textarea_v2`

**Process:**

1. **Automation runs:** Adaptive finder can't find `FIELD_GPT_TEXTAREA_EDIT`
2. **Fallback kicks in:** Analyzes page, finds new textarea with id `resume_textarea_v2`
3. **Success:** Uses the new ID to continue
4. **Discovery logged:** Saved to `logs/element_discoveries.json`
5. **Next run of monitor:** Detects the change
6. **Alert logged:** Recommendation to update config
7. **You update:** Edit `config.py` with new ID
8. **Future runs:** Use the new ID directly

## Files

| File | Purpose |
|------|---------|
| `element_finder.py` | Core adaptive element discovery |
| `profile.py` | Updated to use AdaptiveElementFinder |
| `monitor_page_changes.py` | Periodically checks for page changes |
| `config.py` | Element locators (updated when needed) |
| `logs/element_discoveries.json` | Discovered elements (debugging) |
| `logs/page_monitor_*.json` | Change detection results |

## Benefits

1. **No manual updates needed** when Naukri changes their UI (most of the time)
2. **Automatic detection** of breaking changes
3. **Detailed logging** for manual review and updates
4. **Graceful degradation** - falls back to manual locators if needed
5. **Monitoring system** alerts you to changes for manual review

## Future Enhancements

- [ ] Auto-update `config.py` when changes detected (with approval)
- [ ] Slack/Email notifications when page changes detected
- [ ] Machine learning to predict element locations
- [ ] Version control for element selectors
- [ ] Dashboard to visualize page structure changes over time

---

**Last Updated:** 2026-11-19
**Status:** ✅ Active and working
