"""
Debug script to inspect the profile page structure.
"""

import time
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By

from config import NAUKRI_PROFILE_URL, EXPLICIT_WAIT
from auth import NaukriAuthenticator
from logger import get_logger, take_screenshot

logger = get_logger(__name__)

def debug_profile_page():
    """Debug the profile page structure."""
    
    driver = None
    try:
        # Login
        logger.info("Logging in to Naukri...")
        authenticator = NaukriAuthenticator()
        if not authenticator.login():
            logger.error("Login failed")
            return
        
        driver = authenticator.driver
        logger.info("✓ Logged in successfully")
        
        # Navigate to profile
        logger.info("Navigating to profile page...")
        driver.get(NAUKRI_PROFILE_URL)
        time.sleep(3)
        
        # Wait for page to load
        WebDriverWait(driver, EXPLICIT_WAIT).until(
            lambda driver: driver.execute_script("return document.readyState") == "complete"
        )
        time.sleep(2)
        
        logger.info("Scrolling down to find edit button...")
        
        # Scroll down and look for edit buttons
        for i in range(15):
            logger.info(f"Scroll {i+1}/15")
            
            # Look for all possible edit button patterns
            try:
                # Pattern 1: span with edit class
                edit_buttons_1 = driver.find_elements(By.XPATH, "//span[@class='edit icon' and @role='button']")
                logger.info(f"  Pattern 1 (span.edit.icon): {len(edit_buttons_1)} found")
                
                # Pattern 2: any span with edit in class
                edit_buttons_2 = driver.find_elements(By.XPATH, "//span[contains(@class, 'edit')]")
                logger.info(f"  Pattern 2 (span with edit): {len(edit_buttons_2)} found")
                
                # Pattern 3: any button-like element
                edit_buttons_3 = driver.find_elements(By.XPATH, "//*[@role='button']")
                logger.info(f"  Pattern 3 (role=button): {len(edit_buttons_3)} found")
                
                # Pattern 4: look for SVG edit icons
                edit_buttons_4 = driver.find_elements(By.XPATH, "//svg[contains(@class, 'edit')]")
                logger.info(f"  Pattern 4 (svg edit): {len(edit_buttons_4)} found")
                
                if len(edit_buttons_2) > 0:
                    logger.info(f"Found edit button! Classes: {edit_buttons_2[0].get_attribute('class')}")
                    driver.execute_script("arguments[0].scrollIntoView(true);", edit_buttons_2[0])
                    time.sleep(1)
                    break
            except Exception as e:
                logger.debug(f"Error searching: {e}")
            
            driver.execute_script("window.scrollBy(0, 400);")
            time.sleep(1)
        
        logger.info("Taking screenshot of current page...")
        take_screenshot(driver, "debug_profile_page")
        
        # Print page source snippet
        page_source = driver.page_source
        logger.info(f"Page source length: {len(page_source)}")
        
        # Try to find any text mentioning "headline" in the page
        if "headline" in page_source.lower():
            logger.info("✓ Found 'headline' in page source")
        if "resume" in page_source.lower():
            logger.info("✓ Found 'resume' in page source")
        if "edit" in page_source.lower():
            logger.info("✓ Found 'edit' in page source")
        
        # Look for textarea
        textareas = driver.find_elements(By.XPATH, "//textarea")
        logger.info(f"Found {len(textareas)} textareas on page")
        for i, ta in enumerate(textareas):
            logger.info(f"  Textarea {i}: id={ta.get_attribute('id')}, name={ta.get_attribute('name')}, placeholder={ta.get_attribute('placeholder')}")
        
        logger.info("Debug complete. Screenshot saved to screenshots/debug_profile_page_*.png")
        
    except Exception as e:
        logger.error(f"Error during debug: {e}")
        if driver:
            take_screenshot(driver, "debug_error")
    
    finally:
        if driver:
            driver.quit()
            logger.info("✓ Driver closed")

if __name__ == "__main__":
    debug_profile_page()
