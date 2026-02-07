import time
import random
import re
import logging
from datetime import datetime
from fp.fp import FreeProxy
from config import ANTI_DETECTION

logger = logging.getLogger("Utils")

def get_proxy():
    """Get a proxy based on configuration."""
    if not ANTI_DETECTION.get("USE_PROXY", False):
        return None

    source = ANTI_DETECTION.get("PROXY_SOURCE", "free-proxy")
    
    if source == "file":
        proxy_file = ANTI_DETECTION.get("PROXY_FILE", "proxies.txt")
        try:
            with open(proxy_file, 'r') as f:
                proxies = [line.strip() for line in f if line.strip()]
            if proxies:
                return random.choice(proxies)
        except Exception as e:
            logger.error(f"Failed to read proxy file: {e}")
            
    # Fallback or default to FreeProxy
    try:
        logger.info("Fetching free proxy...")
        # https: True is usually required for TikTok
        return FreeProxy(https=True, rand=True).get()
    except Exception as e:
        logger.error(f"Failed to get free proxy: {e}")
        return None


class SmartSleeper:
    @staticmethod
    def sleep_random(min_seconds=1, max_seconds=3):
        """Sleep for a random amount of time."""
        sleep_time = random.uniform(min_seconds, max_seconds)
        time.sleep(sleep_time)

    @staticmethod
    def human_typing_delay(text_length):
        """Simulate typing delay based on text length."""
        # Not strictly needed for scraping, but good for interactions if added later
        base_delay = text_length * 0.05
        time.sleep(random.uniform(base_delay * 0.8, base_delay * 1.2))

def clean_text(text):
    """Clean extracted text."""
    if not text:
        return ""
    return text.strip()

def parse_number(text):
    """Parse K/M/B suffixes to integers, handling separators and decimals."""
    if not text:
        return 0
    text = text.lower().strip()
    
    # Handle Indonesian variants before cleaning text
    text = text.replace('ribu', 'k').replace('jt', 'm').replace('juta', 'm').replace('miliar', 'b')
    
    # Detect multiplier
    multiplier = 1
    if re.search(r'\d\s*k', text): multiplier = 1000
    elif re.search(r'\d\s*m', text): multiplier = 1000000
    elif re.search(r'\d\s*b', text): multiplier = 1000000000
    
    # Clean text to keep only digits and potential decimal points/separators
    # If a multiplier is present, the separator is likely a decimal point
    if multiplier > 1:
        # 1,2k or 1.2k -> both should become 1.2
        text = text.replace(',', '.')
        # Keep only the last dot if multiple exist (unlikely but safe)
        parts = re.findall(r'\d+', text)
        if len(parts) > 1:
            # Reconstruct as decimal: 1.2
            num_str = parts[0] + "." + parts[1]
        else:
            num_str = parts[0] if parts else "0"
    else:
        # No multiplier: 58,503 or 58.503 -> remove separator
        num_str = re.sub(r'[^\d]', '', text)
        
    try:
        return int(float(num_str) * multiplier)
    except (ValueError, TypeError, IndexError):
        return 0

def save_batch_json(data_list, filename):
    """Save a batch of data to JSON."""
    import json
    # Simple append logic could becomplex with JSON, 
    # so we might assume this is called for new files or we handle lists carefully.
    # For now, let's just write/overwrite or append to a list if we read it first.
    # Simpler: Write separate batch files or handle aggregation in main.
    
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(data_list, f, ensure_ascii=False, indent=2)

def get_timestamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
