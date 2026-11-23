"""
Analyze Naukri profile page using requests and BeautifulSoup.
This extracts the page content after authentication to inspect the structure.
"""

import json
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
import time

from config import NAUKRI_PROFILE_URL, EXPLICIT_WAIT
from auth import NaukriAuthenticator
from logger import get_logger

logger = get_logger(__name__)

def analyze_page():
    """Analyze page content using BeautifulSoup."""
    
    driver = None
    try:
        # Login first using Selenium to get authenticated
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
        
        # Find and click the edit button FIRST
        logger.info("Finding and clicking Resume Headline edit button...")
        edit_buttons = driver.find_elements(By.XPATH, "//span[@aria-label='Edit Resume headline']")
        if edit_buttons:
            logger.info(f"✓ Found edit button, clicking it...")
            driver.execute_script("arguments[0].click();", edit_buttons[0])
            logger.info("Waiting for form to render...")
            time.sleep(4)
        else:
            logger.warning("Edit button not found!")
        
        # NOW get page source from Selenium AFTER form loads
        logger.info("Getting page source (after form loaded)...")
        page_source = driver.page_source
        
        # Parse with BeautifulSoup
        logger.info("Parsing with BeautifulSoup...")
        soup = BeautifulSoup(page_source, 'html.parser')
        
        logger.info(f"Page title: {soup.title.string if soup.title else 'No title'}")
        
        # Find all forms
        logger.info("\n=== FORMS ON PAGE ===")
        forms = soup.find_all('form')
        logger.info(f"Found {len(forms)} forms")
        for i, form in enumerate(forms):
            logger.info(f"\nForm {i}:")
            logger.info(f"  Name: {form.get('name')}")
            logger.info(f"  ID: {form.get('id')}")
            logger.info(f"  Class: {form.get('class')}")
            logger.info(f"  Action: {form.get('action')}")
            
        # Find all textareas
        logger.info("\n=== TEXTAREAS ON PAGE ===")
        textareas = soup.find_all('textarea')
        logger.info(f"Found {len(textareas)} textareas")
        for i, ta in enumerate(textareas):
            logger.info(f"\nTextarea {i}:")
            logger.info(f"  ID: {ta.get('id')}")
            logger.info(f"  Name: {ta.get('name')}")
            logger.info(f"  Class: {ta.get('class')}")
            logger.info(f"  Placeholder: {ta.get('placeholder')[:50] if ta.get('placeholder') else 'None'}")
            logger.info(f"  Text content: {ta.text[:50] if ta.text else 'Empty'}")
        
        # Find Resume Headline related elements
        logger.info("\n=== RESUME HEADLINE ELEMENTS ===")
        
        # Look for headline div
        headline_divs = soup.find_all('div', string=lambda s: s and 'Resume headline' in s if isinstance(s, str) else False)
        logger.info(f"Found {len(headline_divs)} divs with 'Resume headline' text")
        
        # Look for spans with edit
        edit_spans = soup.find_all('span', {'aria-label': lambda x: x and 'edit' in x.lower() if x else False})
        logger.info(f"Found {len(edit_spans)} spans with edit aria-label")
        for i, span in enumerate(edit_spans[:5]):
            logger.info(f"  Edit span {i}: aria-label={span.get('aria-label')}, class={span.get('class')}")
        
        # Look for specific IDs
        logger.info("\n=== SPECIFIC ELEMENT SEARCHES ===")
        
        elements_to_find = [
            ('id', 'resumeHeadlineTxt'),
            ('id', 'FIELD_GPT_TEXTAREA_EDIT'),
            ('class', 'fue__text-area'),
            ('class', 'textAreaField__control'),
            ('name', 'resumeHeadline'),
        ]
        
        for attr_type, attr_value in elements_to_find:
            kwargs = {attr_type: attr_value}
            element = soup.find('textarea', **kwargs)
            if element:
                logger.info(f"✓ Found textarea with {attr_type}='{attr_value}'")
                logger.info(f"   Full tag: {str(element)[:200]}")
            else:
                logger.info(f"✗ NOT found textarea with {attr_type}='{attr_value}'")
        
        # Look for buttons
        logger.info("\n=== SAVE BUTTONS ===")
        save_buttons = soup.find_all('button', {'aria-label': 'Save'})
        logger.info(f"Found {len(save_buttons)} buttons with aria-label='Save'")
        for i, btn in enumerate(save_buttons):
            logger.info(f"  Button {i}: class={btn.get('class')}, type={btn.get('type')}")
        
        # Look for modal/dialog containers
        logger.info("\n=== MODAL/DIALOG CONTAINERS ===")
        modals = soup.find_all('div', {'class': lambda x: x and ('modal' in str(x) or 'dialog' in str(x) or 'Modal' in str(x)) if x else False})
        logger.info(f"Found {len(modals)} potential modal divs")
        
        # Save page source to file for inspection
        logger.info("\n=== SAVING PAGE SOURCE ===")
        with open('/Users/santoshgorti/Automation/NKR/logs/page_source.html', 'w', encoding='utf-8') as f:
            f.write(page_source)
        logger.info("✓ Page source saved to logs/page_source.html")
        
        # Save analysis summary
        logger.info("\n=== ANALYSIS SUMMARY ===")
        summary = {
            'forms_count': len(forms),
            'textareas_count': len(textareas),
            'edit_spans': len(edit_spans),
            'page_length': len(page_source),
            'has_resumeHeadlineTxt': bool(soup.find('textarea', id='resumeHeadlineTxt')),
            'has_FIELD_GPT_TEXTAREA_EDIT': bool(soup.find('textarea', id='FIELD_GPT_TEXTAREA_EDIT')),
            'has_fue__text_area': bool(soup.find('textarea', {'class': 'fue__text-area'})),
            'has_textAreaField__control': bool(soup.find('textarea', {'class': 'textAreaField__control'})),
        }
        
        with open('/Users/santoshgorti/Automation/NKR/logs/page_analysis.json', 'w') as f:
            json.dump(summary, f, indent=2)
        logger.info(f"Analysis summary: {json.dumps(summary, indent=2)}")
        
        logger.info("\n✓ Analysis complete!")
        
    except Exception as e:
        logger.error(f"Error during analysis: {e}")
        import traceback
        logger.error(traceback.format_exc())
    
    finally:
        if driver:
            driver.quit()
            logger.info("✓ Driver closed")

if __name__ == "__main__":
    analyze_page()
