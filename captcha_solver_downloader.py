# captcha_solver_downloader.py
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.support.ui import Select
from PIL import Image
import pytesseract
import requests
from io import BytesIO
import time
import re
import os
from pathlib import Path
import logging
from datetime import datetime

# Point to your Tesseract installation
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

def setup_logging():
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = log_dir / f"download_{timestamp}.log"
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(message)s',
        handlers=[logging.FileHandler(log_file, encoding='utf-8'), logging.StreamHandler()]
    )
    return log_file

def solve_captcha_from_image(img_data):
    """Extract text from CAPTCHA image using Tesseract"""
    try:
        # Open image
        img = Image.open(BytesIO(img_data))
        
        # Save for debugging
        img.save("captcha_debug.png")
        
        # Convert to grayscale
        img = img.convert('L')
        
        # Apply threshold
        img = img.point(lambda x: 0 if x < 128 else 255, '1')
        
        # Extract text
        captcha_text = pytesseract.image_to_string(
            img, 
            config='--psm 8 -c tessedit_char_whitelist=0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
        )
        
        # Clean up
        captcha_text = re.sub(r'[^A-Za-z0-9]', '', captcha_text).strip()
        
        return captcha_text
    except Exception as e:
        logging.error(f"CAPTCHA processing error: {e}")
        return None

def solve_math_captcha(text):
    """Solve math CAPTCHA like '5+3' or '12 - 4'"""
    # Remove spaces
    text = text.replace(' ', '')
    
    # Look for patterns
    patterns = [
        r'(\d+)[+加](\d+)',  # addition
        r'(\d+)[-减](\d+)',  # subtraction
        r'(\d+)[*xX乘](\d+)', # multiplication
    ]
    
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            num1 = int(match.group(1))
            num2 = int(match.group(2))
            if '+' in pattern or '加' in pattern:
                return str(num1 + num2)
            elif '-' in pattern or '减' in pattern:
                return str(num1 - num2)
            elif '*' in pattern or 'x' in pattern or 'X' in pattern or '乘' in pattern:
                return str(num1 * num2)
    
    return None

def download_court9_pdf():
    """Main function to download Court 9 PDF"""
    
    log_file = setup_logging()
    logging.info("="*60)
    logging.info("COURT 9 PDF DOWNLOADER WITH CAPTCHA SOLVING")
    logging.info("="*60)
    
    # Setup download directory
    download_dir = Path.cwd() / "downloads"
    download_dir.mkdir(exist_ok=True)
    logging.info(f"📁 Download folder: {download_dir}")
    
    # Configure Firefox
    options = Options()
    options.set_preference("browser.download.folderList", 2)
    options.set_preference("browser.download.dir", str(download_dir.absolute()))
    options.set_preference("browser.download.useDownloadDir", True)
    options.set_preference("browser.helperApps.neverAsk.saveToDisk", "application/pdf")
    options.set_preference("pdfjs.disabled", True)
    
    driver = webdriver.Firefox(options=options)
    
    try:
        # Step 1: Go to the website
        logging.info("🌐 Opening website...")
        driver.get("https://hcraj.nic.in/hcraj/causelist_jaipur.php")
        time.sleep(3)
        
        # Step 2: Select Jaipur Bench if dropdown exists
        try:
            bench_select = driver.find_element(By.NAME, "bench")
            Select(bench_select).select_by_visible_text("Jaipur")
            logging.info("✅ Selected Jaipur Bench")
        except:
            logging.info("ℹ️ No bench selection needed")
        
        # Step 3: Enter date
        logging.info("📅 Entering date...")
        date_input = driver.find_element(By.NAME, "date")
        date_input.clear()
        date_input.send_keys("01/04/2026")
        
        # Step 4: Find and solve CAPTCHA
        logging.info("🔐 Looking for CAPTCHA...")
        
        # Try multiple ways to find CAPTCHA image
        captcha_img = None
        for selector in ["//img[contains(@src, 'captcha')]", "//img[@id='captcha']", "//img[@name='captcha']"]:
            try:
                captcha_img = driver.find_element(By.XPATH, selector)
                break
            except:
                continue
        
        if captcha_img:
            # Get CAPTCHA image
            captcha_url = captcha_img.get_attribute("src")
            logging.info(f"📸 CAPTCHA URL: {captcha_url[:100]}...")
            
            # Download image
            response = requests.get(captcha_url)
            captcha_text = solve_captcha_from_image(response.content)
            
            if captcha_text:
                logging.info(f"🤖 OCR Result: {captcha_text}")
                
                # Check if it's math
                math_result = solve_math_captcha(captcha_text)
                if math_result:
                    captcha_text = math_result
                    logging.info(f"🧮 Math result: {captcha_text}")
                
                # Enter CAPTCHA
                captcha_input = driver.find_element(By.NAME, "captcha_code")
                captcha_input.clear()
                captcha_input.send_keys(captcha_text)
                logging.info("✅ CAPTCHA entered")
            else:
                logging.error("❌ Could not read CAPTCHA")
        else:
            logging.warning("⚠️ No CAPTCHA image found")
        
        # Step 5: Submit the form
        logging.info("🔄 Submitting form...")
        submit_btn = driver.find_element(By.XPATH, "//input[@type='submit']")
        submit_btn.click()
        
        # Wait for results
        time.sleep(5)
        
        # Step 6: Find and click Court 9
        logging.info("🔍 Searching for Court 9...")
        
        # Try multiple ways to find Court 9
        court_9_found = False
        for selector in [
            "//a[contains(text(), 'Court No. 9')]",
            "//a[contains(text(), 'COURT NO. 9')]",
            "//a[contains(text(), 'Court 9')]",
            "//td[contains(text(), '9')]/following-sibling::td/a"
        ]:
            try:
                court_9_link = driver.find_element(By.XPATH, selector)
                pdf_url = court_9_link.get_attribute("href")
                logging.info(f"📄 Found Court 9: {pdf_url}")
                court_9_link.click()
                logging.info("✅ Clicked Court 9 - PDF downloading...")
                court_9_found = True
                break
            except:
                continue
        
        if not court_9_found:
            # Save screenshot for debugging
            driver.save_screenshot("court9_not_found.png")
            logging.error("❌ Court 9 not found - screenshot saved as 'court9_not_found.png'")
        
        # Wait for download
        time.sleep(5)
        
        # Check downloaded files
        pdf_files = list(download_dir.glob("*.pdf"))
        if pdf_files:
            latest_pdf = max(pdf_files, key=lambda x: x.stat().st_mtime)
            size_kb = latest_pdf.stat().st_size / 1024
            logging.info(f"✅ SUCCESS! PDF saved: {latest_pdf.name} ({size_kb:.1f} KB)")
            
            # Open the downloads folder
            os.startfile(download_dir)
        else:
            logging.warning("⚠️ No PDF found. Check browser downloads manually.")
        
    except Exception as e:
        logging.error(f"❌ Error: {e}")
        driver.save_screenshot("error.png")
        logging.info("📸 Error screenshot saved as 'error.png'")
    
    finally:
        input("\nPress Enter to close browser...")
        driver.quit()

if __name__ == "__main__":
    print("""
    ╔════════════════════════════════════════════════════════════════╗
    ║     COURT 9 PDF DOWNLOADER - AUTOMATIC CAPTCHA SOLVER          ║
    ╚════════════════════════════════════════════════════════════════╝
    
    ✅ Tesseract found at: C:\\Program Files\\Tesseract-OCR\\tesseract.exe
    
    """)
    
    download_court9_pdf()