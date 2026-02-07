import os
import logging
import json
import concurrent.futures
from config import SEARCH_QUERIES, SCRAPER_SETTINGS, OUTPUT_DIR, DATA_DIR, LOGS_DIR
from scrapers.tiktok import TikTokScraper
from utils import get_timestamp

# Setup Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(LOGS_DIR, f"scraper_{get_timestamp().replace(':', '-')}.log")),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("Main")

def process_query(query):
    """Worker function to process a single search query."""
    scraper = None
    results = []
    try:
        logger.info(f"Starting job for query: {query}")
        scraper = TikTokScraper(headless=SCRAPER_SETTINGS["HEADLESS"])
        results = scraper.search_and_scrape(query)
        
        # Save results immediately for this query (Incremental Saving)
        if results:
            safe_query = query.replace(" ", "_").replace("/", "-")
            filename = os.path.join(DATA_DIR, f"data_{safe_query}_{int(os.getpid())}.json")
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(results, f, ensure_ascii=False, indent=2)
            logger.info(f"Saved {len(results)} videos for '{query}' to {filename}")
        else:
            logger.warning(f"No results found/scraped for '{query}'")
            
    except Exception as e:
        logger.error(f"Job failed for '{query}': {e}")
    finally:
        if scraper:
            scraper.close_driver()
    return results

def main():
    logger.info("Starting TikTok Scraper orchestration...")
    logger.info(f"Total queries to process: {len(SEARCH_QUERIES)}")
    logger.info(f"Configuration: Threads={SCRAPER_SETTINGS['THREADS']}, Headless={SCRAPER_SETTINGS['HEADLESS']}")

    # Use ThreadPoolExecutor for concurrent browsers
    # Note: Too many Chrome instances will kill the machine. Keep default low in config.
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

    logger.info("All jobs completed.")

if __name__ == "__main__":
    main()
