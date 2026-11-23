"""
Page Change Monitor - Periodically checks for page structure changes.

This script runs periodically to detect when Naukri updates their page structure,
logs the changes, and suggests updates to the element locators.

Usage:
    python monitor_page_changes.py
    
Alternatively, set up as a scheduled job via cron or launchd.
"""

import json
import time
from datetime import datetime
from auth import NaukriAuthenticator
from element_finder import AdaptiveElementFinder
from logger import get_logger

logger = get_logger(__name__)

def monitor_page_structure():
    """
    Monitor page structure changes and log them for review.
    """
    logger.info("=" * 70)
    logger.info("PAGE STRUCTURE MONITOR STARTED")
    logger.info("=" * 70)
    
    driver = None
    try:
        # Login
        logger.info("Logging in to Naukri...")
        authenticator = NaukriAuthenticator()
        if not authenticator.login():
            logger.error("Login failed")
            return False
        
        driver = authenticator.driver
        logger.info("✓ Logged in successfully")
        
        # Navigate to profile
        from config import NAUKRI_PROFILE_URL, EXPLICIT_WAIT
        from selenium.webdriver.support.ui import WebDriverWait
        
        logger.info("Navigating to profile page...")
        driver.get(NAUKRI_PROFILE_URL)
        time.sleep(3)
        
        WebDriverWait(driver, EXPLICIT_WAIT).until(
            lambda driver: driver.execute_script("return document.readyState") == "complete"
        )
        time.sleep(2)
        
        # Initialize finder
        finder = AdaptiveElementFinder(driver)
        
        # Analyze initial page (before edit)
        logger.info("\n[PHASE 1] Analyzing page BEFORE edit button click...")
        analysis_before = finder.analyze_page_structure()
        
        logger.info(f"  - Forms: {len(analysis_before['forms'])}")
        logger.info(f"  - Textareas: {len(analysis_before['textareas'])}")
        logger.info(f"  - Buttons: {len(analysis_before['buttons'])}")
        
        # Click edit button
        logger.info("\n[PHASE 2] Clicking edit button...")
        from selenium.webdriver.common.by import By
        edit_buttons = driver.find_elements(By.XPATH, "//span[@aria-label='Edit Resume headline']")
        if edit_buttons:
            logger.info(f"Found {len(edit_buttons)} edit button(s), clicking...")
            driver.execute_script("arguments[0].click();", edit_buttons[0])
            time.sleep(4)
        else:
            logger.warning("Edit button not found!")
        
        # Analyze after edit
        logger.info("\n[PHASE 2] Analyzing page AFTER edit button click...")
        analysis_after = finder.analyze_page_structure()
        
        logger.info(f"  - Forms: {len(analysis_after['forms'])}")
        logger.info(f"  - Textareas: {len(analysis_after['textareas'])}")
        logger.info(f"  - Buttons: {len(analysis_after['buttons'])}")
        
        # Check for changes
        logger.info("\n[PHASE 3] Detecting changes...")
        changes = {
            'timestamp': datetime.now().isoformat(),
            'forms_before': len(analysis_before['forms']),
            'forms_after': len(analysis_after['forms']),
            'textareas_before': len(analysis_before['textareas']),
            'textareas_after': len(analysis_after['textareas']),
            'buttons_before': len(analysis_before['buttons']),
            'buttons_after': len(analysis_after['buttons']),
            'changes': []
        }
        
        if len(analysis_after['textareas']) > len(analysis_before['textareas']):
            new_textareas = analysis_after['textareas'][len(analysis_before['textareas']):]
            for ta in new_textareas:
                changes['changes'].append({
                    'type': 'new_textarea',
                    'id': ta['id'],
                    'class': ta['class'],
                    'name': ta['name'],
                    'recommendation': f"Update config to use ID '{ta['id']}' or class '{ta['class'][0] if ta['class'] else 'N/A'}'"
                })
                logger.info(f"  ⚠ NEW TEXTAREA: id={ta['id']}, class={ta['class']}")
        
        if len(analysis_after['buttons']) > len(analysis_before['buttons']):
            new_buttons = analysis_after['buttons'][len(analysis_before['buttons']):]
            for btn in new_buttons:
                changes['changes'].append({
                    'type': 'new_button',
                    'id': btn['id'],
                    'class': btn['class'],
                    'aria_label': btn['aria_label'],
                    'text': btn['text'],
                    'recommendation': f"Update save button selector for aria_label='{btn['aria_label']}'"
                })
                logger.info(f"  ⚠ NEW BUTTON: aria_label={btn['aria_label']}, text={btn['text']}")
        
        # Save monitoring results
        logger.info("\n[PHASE 4] Saving analysis results...")
        
        with open('/Users/santoshgorti/Automation/NKR/logs/page_monitor_before.json', 'w') as f:
            json.dump(analysis_before, f, indent=2)
        logger.info("✓ Saved: page_monitor_before.json")
        
        with open('/Users/santoshgorti/Automation/NKR/logs/page_monitor_after.json', 'w') as f:
            json.dump(analysis_after, f, indent=2)
        logger.info("✓ Saved: page_monitor_after.json")
        
        with open('/Users/santoshgorti/Automation/NKR/logs/page_monitor_changes.json', 'w') as f:
            json.dump(changes, f, indent=2)
        logger.info("✓ Saved: page_monitor_changes.json")
        
        finder.save_discoveries('/Users/santoshgorti/Automation/NKR/logs/page_monitor_discoveries.json')
        
        # Summary
        if changes['changes']:
            logger.info("\n⚠ PAGE STRUCTURE CHANGES DETECTED!")
            logger.info(f"  Total changes: {len(changes['changes'])}")
            for change in changes['changes']:
                logger.info(f"  - {change['type']}: {change.get('recommendation', 'N/A')}")
        else:
            logger.info("\n✓ No page structure changes detected")
        
        logger.info("=" * 70)
        logger.info("PAGE STRUCTURE MONITOR COMPLETED")
        logger.info("=" * 70)
        
        return True
        
    except Exception as e:
        logger.error(f"Error during monitoring: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return False
    
    finally:
        if driver:
            driver.quit()
            logger.info("✓ Driver closed")

if __name__ == "__main__":
    success = monitor_page_structure()
    exit(0 if success else 1)
