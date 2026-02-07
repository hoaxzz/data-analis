import os
import sys
import logging
import json
import concurrent.futures

# Add parent directory to sys.path to allow imports from root
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from config import SEARCH_QUERIES, SCRAPER_SETTINGS, DATA_DIR, LOGS_DIR
from youtube import YouTubeScraper
from utils import get_timestamp
import hashlib

# Setup Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(LOGS_DIR, f"yt_scraper_{get_timestamp().replace(':', '-')}.log")),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("YT_Main")

def save_single_video(video_data, query, index):
    """Save a single video immediately to prevent data loss."""
    try:
        safe_query = query.replace(" ", "_").replace("/", "-")
        # Use video URL hash to create unique filename
        video_hash = hashlib.md5(video_data['video_url'].encode()).hexdigest()[:8]
        filename = os.path.join(DATA_DIR, f"yt_{safe_query}_{index}_{video_hash}.json")
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(video_data, f, ensure_ascii=False, indent=2)
        
        logger.info(f"✓ Saved video {index+1} to {os.path.basename(filename)}")
        return filename
    except Exception as e:
        logger.error(f"Failed to save video {index+1}: {e}")
        return None

def process_query(query):
    """Worker function to process a single search query."""
    scraper = None
    results = []
    try:
        logger.info(f"Starting YouTube job for query: {query}")
        scraper = YouTubeScraper(headless=SCRAPER_SETTINGS["HEADLESS"])
        
        # Modified to use incremental saving
        results = scraper.search_and_scrape_incremental(query, save_callback=save_single_video)
        
        if results:
            logger.info(f"Completed scraping {len(results)} videos for '{query}'")
        else:
            logger.warning(f"No results found/scraped for '{query}'")
            
    except Exception as e:
        logger.error(f"Job failed for '{query}': {e}")
    finally:
        if scraper:
            scraper.close_driver()
    return results

def main():
    logger.info("Starting YouTube Scraper orchestration...")
    logger.info(f"Total queries to process: {len(SEARCH_QUERIES)}")
    logger.info(f"Configuration: Threads={SCRAPER_SETTINGS['THREADS']}, Headless={SCRAPER_SETTINGS['HEADLESS']}")

    # Use ThreadPoolExecutor for concurrent browsers
    max_workers = SCRAPER_SETTINGS["THREADS"]
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_query = {executor.submit(process_query, q): q for q in SEARCH_QUERIES}
        
        for future in concurrent.futures.as_completed(future_to_query):
            query = future_to_query[future]
            try:
                data = future.result()
                logger.info(f"Completed query: {query} with {len(data) if data else 0} items.")
            except Exception as exc:
                logger.error(f"Query {query} generated an exception: {exc}")

    logger.info("All YouTube jobs completed.")

if __name__ == "__main__":
    main()
