import os
import sys
import logging
import json

# Add parent directory to sys.path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from youtube import YouTubeScraper
from config import SCRAPER_SETTINGS

# Setup Logging
logging.basicConfig(level=logging.INFO)

def test_single_video():
    url = "https://www.youtube.com/watch?v=bn3ayuS0euc"
    print(f"Testing scraper on: {url}")
    
    scraper = YouTubeScraper(headless=False) # Keep headful for debugging if possible
    try:
        data = scraper.scrape_video_details(url)
        print("\n--- RESULTS ---")
        print(f"Title: {data.get('title')}")
        print(f"Author: {data.get('author')}")
        print(f"Metrics: {data.get('metrics')}")
        print(f"Comments Found: {len(data.get('comments', []))}")
        
        if data.get('comments'):
            print("\nFirst Comment Sample:")
            print(json.dumps(data['comments'][0], indent=2))
        else:
            print("\nNO COMMENTS FOUND. Saving page source to debug_source.html")
            with open("debug_source.html", "w", encoding="utf-8") as f:
                f.write(scraper.driver.page_source)
            
        with open("test_yt_output.json", "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            
    except Exception as e:
        print(f"Test failed: {e}")
    finally:
        scraper.close_driver()

if __name__ == "__main__":
    # Temporarily override settings for fast test
    SCRAPER_SETTINGS["MAX_COMMENTS"] = 5
    test_single_video()
