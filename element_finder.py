"""
Adaptive Element Finder - Intelligently discovers page elements
when standard locators fail.

This module analyzes the actual page structure and suggests/uses
alternative selectors when primary ones don't work.
"""

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from bs4 import BeautifulSoup
import json
import time
from datetime import datetime
from logger import get_logger

logger = get_logger(__name__)

class AdaptiveElementFinder:
    """
    Intelligently finds page elements with fallback strategies.
    Logs discovered selectors for manual review and updates.
    """
    
    def __init__(self, driver):
        self.driver = driver
        self.discoveries = {
            'timestamp': datetime.now().isoformat(),
            'elements_found': {},
            'elements_failed': {},
            'suggested_selectors': {}
        }
    
    def get_page_soup(self):
        """Get BeautifulSoup representation of current page."""
        page_source = self.driver.page_source
        return BeautifulSoup(page_source, 'html.parser')
    
    def find_textarea(self, preferred_id=None, preferred_class=None, timeout=15):
        """
        Find textarea element with intelligent fallback strategies.
        
        Args:
            preferred_id: Try to find textarea with this ID first
            preferred_class: Try to find textarea with this class
            timeout: Maximum wait time in seconds
        
        Returns:
            WebElement or None
        """
        logger.info(f"[AdaptiveElementFinder] Finding textarea (ID: {preferred_id}, Class: {preferred_class})...")
        
        try:
            # Strategy 1: Try preferred ID
            if preferred_id:
                try:
                    element = WebDriverWait(self.driver, 5).until(
                        EC.presence_of_element_located((By.ID, preferred_id))
                    )
                    logger.info(f"✓ Found textarea by ID: {preferred_id}")
                    self.discoveries['elements_found']['textarea'] = {'method': 'id', 'value': preferred_id}
                    return element
                except TimeoutException:
                    logger.debug(f"ID '{preferred_id}' not found")
            
            # Strategy 2: Try preferred class
            if preferred_class:
                try:
                    element = WebDriverWait(self.driver, 5).until(
                        EC.presence_of_element_located((By.CLASS_NAME, preferred_class))
                    )
                    logger.info(f"✓ Found textarea by class: {preferred_class}")
                    self.discoveries['elements_found']['textarea'] = {'method': 'class', 'value': preferred_class}
                    return element
                except TimeoutException:
                    logger.debug(f"Class '{preferred_class}' not found")
            
            # Strategy 3: Analyze page structure and find textarea dynamically
            logger.info("Analyzing page structure for textarea...")
            soup = self.get_page_soup()
            textareas = soup.find_all('textarea')
            
            logger.info(f"Found {len(textareas)} textarea(s) on page")
            if textareas:
                textarea = textareas[0]
                ta_id = textarea.get('id')
                ta_class = textarea.get('class')
                ta_name = textarea.get('name')
                
                logger.info(f"Textarea attributes: id={ta_id}, class={ta_class}, name={ta_name}")
                
                # Try to find it in Selenium using discovered attributes
                if ta_id:
                    try:
                        element = WebDriverWait(self.driver, 5).until(
                            EC.presence_of_element_located((By.ID, ta_id))
                        )
                        logger.info(f"✓ Found textarea by discovered ID: {ta_id}")
                        self.discoveries['elements_found']['textarea'] = {
                            'method': 'discovered_id',
                            'value': ta_id,
                            'class': ta_class,
                            'name': ta_name
                        }
                        return element
                    except TimeoutException:
                        pass
                
                if ta_class and len(ta_class) > 0:
                    class_name = ta_class[0] if isinstance(ta_class, list) else ta_class
                    try:
                        element = WebDriverWait(self.driver, 5).until(
                            EC.presence_of_element_located((By.CLASS_NAME, class_name))
                        )
                        logger.info(f"✓ Found textarea by discovered class: {class_name}")
                        self.discoveries['elements_found']['textarea'] = {
                            'method': 'discovered_class',
                            'value': class_name,
                            'id': ta_id,
                            'name': ta_name
                        }
                        return element
                    except TimeoutException:
                        pass
            
            logger.warning("Could not find textarea using any strategy")
            self.discoveries['elements_failed']['textarea'] = 'Not found after all strategies'
            return None
            
        except Exception as e:
            logger.error(f"Error finding textarea: {e}")
            self.discoveries['elements_failed']['textarea'] = str(e)
            return None
    
    def find_save_button(self, timeout=10):
        """
        Find save button with intelligent fallback strategies.
        
        Returns:
            WebElement or None
        """
        logger.info("[AdaptiveElementFinder] Finding save button...")
        
        try:
            # Strategy 1: Look for button with aria-label="Save"
            try:
                element = WebDriverWait(self.driver, 5).until(
                    EC.element_to_be_clickable((By.XPATH, "//button[@aria-label='Save']"))
                )
                logger.info("✓ Found save button by aria-label")
                self.discoveries['elements_found']['save_button'] = {'method': 'aria_label_save'}
                return element
            except TimeoutException:
                pass
            
            # Strategy 2: Look for button with class 'btn-dark-ot' and 'Save' text
            try:
                element = WebDriverWait(self.driver, 5).until(
                    EC.element_to_be_clickable((By.XPATH, "//button[contains(@class, 'btn-dark-ot')]"))
                )
                logger.info("✓ Found save button by class btn-dark-ot")
                self.discoveries['elements_found']['save_button'] = {'method': 'class_btn_dark_ot'}
                return element
            except TimeoutException:
                pass
            
            # Strategy 3: Analyze page for button with 'Save' text
            logger.info("Analyzing page for save button...")
            soup = self.get_page_soup()
            
            # Find all buttons with text containing 'Save'
            buttons = soup.find_all('button', string=lambda s: s and 'Save' in s if isinstance(s, str) else False)
            logger.info(f"Found {len(buttons)} button(s) with 'Save' text")
            
            if buttons:
                btn = buttons[0]
                btn_class = btn.get('class')
                btn_id = btn.get('id')
                btn_type = btn.get('type')
                
                logger.info(f"Save button attributes: class={btn_class}, id={btn_id}, type={btn_type}")
                
                # Try to find it in Selenium
                if btn_class:
                    class_name = btn_class[0] if isinstance(btn_class, list) else btn_class
                    try:
                        element = WebDriverWait(self.driver, 5).until(
                            EC.element_to_be_clickable((By.CLASS_NAME, class_name))
                        )
                        logger.info(f"✓ Found save button by discovered class: {class_name}")
                        self.discoveries['elements_found']['save_button'] = {
                            'method': 'discovered_class',
                            'value': class_name
                        }
                        return element
                    except TimeoutException:
                        pass
            
            logger.warning("Could not find save button using any strategy")
            self.discoveries['elements_failed']['save_button'] = 'Not found after all strategies'
            return None
            
        except Exception as e:
            logger.error(f"Error finding save button: {e}")
            self.discoveries['elements_failed']['save_button'] = str(e)
            return None
    
    def analyze_page_structure(self, output_file=None):
        """
        Analyze entire page structure and suggest selectors for all key elements.
        
        Args:
            output_file: Optional path to save analysis results
        """
        logger.info("[AdaptiveElementFinder] Analyzing page structure...")
        
        soup = self.get_page_soup()
        analysis = {
            'timestamp': datetime.now().isoformat(),
            'forms': [],
            'textareas': [],
            'buttons': [],
            'modals': [],
            'suggested_updates': {}
        }
        
        # Find all forms
        for i, form in enumerate(soup.find_all('form')):
            analysis['forms'].append({
                'index': i,
                'id': form.get('id'),
                'name': form.get('name'),
                'class': form.get('class')
            })
        
        # Find all textareas
        for i, ta in enumerate(soup.find_all('textarea')):
            ta_info = {
                'index': i,
                'id': ta.get('id'),
                'name': ta.get('name'),
                'class': ta.get('class'),
                'placeholder': ta.get('placeholder', '')[:50] if ta.get('placeholder') else None
            }
            analysis['textareas'].append(ta_info)
            
            # Suggest selector
            if ta.get('id'):
                analysis['suggested_updates'][f'textarea_{i}'] = {
                    'type': 'id',
                    'value': ta.get('id')
                }
        
        # Find all buttons
        for i, btn in enumerate(soup.find_all('button')[:10]):  # Limit to first 10
            btn_info = {
                'index': i,
                'id': btn.get('id'),
                'class': btn.get('class'),
                'type': btn.get('type'),
                'aria_label': btn.get('aria-label'),
                'text': btn.text[:30] if btn.text else None
            }
            analysis['buttons'].append(btn_info)
        
        # Find modals/dialogs
        for i, modal in enumerate(soup.find_all('div', {'class': lambda x: x and 'modal' in str(x).lower() if x else False})):
            analysis['modals'].append({
                'index': i,
                'id': modal.get('id'),
                'class': modal.get('class')
            })
        
        logger.info(json.dumps(analysis, indent=2))
        
        if output_file:
            with open(output_file, 'w') as f:
                json.dump(analysis, f, indent=2)
            logger.info(f"✓ Analysis saved to {output_file}")
        
        return analysis
    
    def save_discoveries(self, output_file='/Users/santoshgorti/Automation/NKR/logs/element_discoveries.json'):
        """
        Save all discovered elements and suggestions for manual review.
        
        Args:
            output_file: Path to save discoveries
        """
        try:
            with open(output_file, 'w') as f:
                json.dump(self.discoveries, f, indent=2)
            logger.info(f"✓ Element discoveries saved to {output_file}")
        except Exception as e:
            logger.error(f"Error saving discoveries: {e}")
