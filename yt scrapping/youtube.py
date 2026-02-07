import os
import sys
import time
import random
import logging

# Add parent directory to sys.path to allow imports from root
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, StaleElementReferenceException
from config import SCRAPER_SETTINGS, ANTI_DETECTION
from utils import SmartSleeper, clean_text, parse_number, get_timestamp

class YouTubeScraper:
    def __init__(self, headless=False):
        self.headless = headless
        self.driver = None
        self.logger = logging.getLogger(__name__)

    def setup_driver(self):
        """Initialize undetected_chromedriver with anti-detection options."""
        try:
            options = uc.ChromeOptions()
            # Do NOT user --headless, it breaks undetected_chromedriver often
            # options.add_argument('--headless') 
            
            options.add_argument('--no-first-run')
            options.add_argument('--password-store=basic')
            options.add_argument('--lang=en-US')
            options.add_argument("--window-size=1920,1080")
            
            # Proxy Setup
            from utils import get_proxy
            proxy = get_proxy()
            if proxy:
                options.add_argument(f'--proxy-server={proxy}')
                self.logger.info(f"Using proxy: {proxy}")

            # Auto-detect version is safer than pinning if user upgraded chrome
            # BUT: If mismatch occurs (Driver 145 vs Chrome 144), force match:
            self.driver = uc.Chrome(options=options, version_main=144)
            self.driver.set_page_load_timeout(SCRAPER_SETTINGS.get("TIMEOUT", 90))
            self.logger.info("Browser initialized successfully.")
        except Exception as e:
            self.logger.error(f"Failed to initialize browser: {e}")
            try:
                # Fallback if 144 fails
                self.driver = uc.Chrome(options=options)
            except: raise e

    def close_driver(self):
        if self.driver:
            try:
                self.driver.quit()
                self.logger.info("Browser closed.")
            except:
                pass
            finally:
                self.driver = None

    def is_browser_alive(self):
        """Check if browser session is still active."""
        if not self.driver:
            return False
        try:
            _ = self.driver.current_url
            return True
        except Exception as e:
            self.logger.warning(f"Browser health check failed: {e}")
            return False

    def human_action(self):
        """Perform random small movements or delays."""
        SmartSleeper.sleep_random(
            ANTI_DETECTION.get("MIN_DELAY", 1), 
            ANTI_DETECTION.get("MAX_DELAY", 3)
        )

    def search_and_scrape(self, query):
        """Main workflow: Search -> Scroll -> Extract Links -> Visit & Scrape Details."""
        results = []
        # Prepare search URL
        search_query_url = f"https://www.youtube.com/results?search_query={query}"
        if SCRAPER_SETTINGS.get("SEARCH_SORT_BY_VIEWS", False):
           search_query_url += "&sp=CAMSAhAB"  # Sort by view count

        try:
            if not self.driver:
                self.setup_driver()
            
            self.logger.info(f"Navigating to search: {query} (Sorted: {'Views' if SCRAPER_SETTINGS.get('SEARCH_SORT_BY_VIEWS') else 'Default'})")
            self.driver.get(search_query_url)
            self.human_action()

            # 1. Scroll to load videos
            video_links = self._scroll_and_collect_links()
            self.logger.info(f"Found {len(video_links)} videos for query '{query}'")

            # 2. Visit each video and scrape details
            target_links = list(video_links)[:SCRAPER_SETTINGS.get("MAX_VIDEOS_PER_QUERY", 10)]
            
            for index, link in enumerate(target_links):
                # Check browser health before each video
                if not self.is_browser_alive():
                    self.logger.error(f"Browser crashed before video {index+1}. Attempting restart...")
                    try:
                        self.close_driver()
                        self.setup_driver()
                        self.logger.info("Browser restarted successfully.")
                    except Exception as e:
                        self.logger.error(f"Failed to restart browser: {e}")
                        break
                
                self.logger.info(f"Scraping video {index+1}/{len(target_links)}: {link}")
                try:
                    video_data = self.scrape_video_details(link)
                    video_data['search_query'] = query
                    results.append(video_data)
                except Exception as e:
                    self.logger.error(f"Error scraping video {link}: {e}")
                
                self.human_action()

        except Exception as e:
            self.logger.error(f"Critical error in search_and_scrape: {e}")
        
        return results

    def search_and_scrape_incremental(self, query, save_callback=None):
        """
        Main workflow with incremental saving: Search -> Scroll -> Extract Links -> Visit & Scrape Details.
        Each video is saved immediately via callback to prevent data loss.
        """
        results = []  # Initialize results list
        try:
            # Prepare search URL
            search_query_url = f"https://www.youtube.com/results?search_query={query}"
            if SCRAPER_SETTINGS.get("SEARCH_SORT_BY_VIEWS", False):
                search_query_url += "&sp=CAMSAhAB"  # Sort by view count

            if not self.driver:
                self.setup_driver()
            
            self.logger.info(f"Navigating to search: {query} (Sorted: {'Views' if SCRAPER_SETTINGS.get('SEARCH_SORT_BY_VIEWS') else 'Default'})")
            self.driver.get(search_query_url)
            self.human_action()

            # 1. Scroll to load videos
            video_links = self._scroll_and_collect_links()
            self.logger.info(f"Found {len(video_links)} videos for query '{query}'")

            # 2. Visit each video and scrape details
            target_links = list(video_links)[:SCRAPER_SETTINGS.get("MAX_VIDEOS_PER_QUERY", 10)]
            
            # RESUME LOGIC: Smart Deduplication via Video ID
            import hashlib
            import re
            from config import DATA_DIR
            
            def get_video_id(url):
                # Extract 'v' parameter using regex
                match = re.search(r"[?&]v=([^&]+)", url)
                return match.group(1) if match else None

            # Build set of already scraped Video IDs by reading existing JSONs
            # (Reading headers only if possible, but reading small JSONs is fast enough)
            finished_video_ids = set()
            try:
                self.logger.info("Indexing existing files to skip duplicates...")
                # We need to scan the directory
                for fname in os.listdir(DATA_DIR):
                    if fname.endswith(".json"):
                        fpath = os.path.join(DATA_DIR, fname)
                        try:
                            # Read file to get the real video URL/ID
                            with open(fpath, 'r', encoding='utf-8') as f:
                                # Read only beginning to find video_url if files are huge, 
                                # but standard json load is safer for now
                                data = json.load(f) 
                                if 'video_url' in data:
                                    vid = get_video_id(data['video_url'])
                                    if vid:
                                        finished_video_ids.add(vid)
                        except: pass
                self.logger.info(f"Found {len(finished_video_ids)} already scraped videos.")
            except Exception as e:
                self.logger.warning(f"Resume index failed: {e}")

            for index, link in enumerate(target_links):
                # Check if already scraped using ID
                vid_id = get_video_id(link)
                if vid_id and vid_id in finished_video_ids:
                    self.logger.info(f"Skipping video {index+1}/{len(target_links)} (ID: {vid_id} already scraped)")
                    continue

                # Check browser health before each video
                if not self.is_browser_alive():
                    self.logger.error(f"Browser crashed before video {index+1}. Attempting restart...")
                    try:
                        self.close_driver()
                        self.setup_driver()
                        self.logger.info("Browser restarted successfully.")
                    except Exception as e:
                        self.logger.error(f"Failed to restart browser: {e}")
                        break
                
                self.logger.info(f"Scraping video {index+1}/{len(target_links)}: {link}")
                try:
                    video_data = self.scrape_video_details(link)
                    video_data['search_query'] = query
                    results.append(video_data)
                    
                    # INCREMENTAL SAVE: Save immediately after scraping
                    if save_callback:
                        save_callback(video_data, query, index)
                        
                except Exception as e:
                    self.logger.error(f"Error scraping video {link}: {e}")
                
                self.human_action()
                
                # REMOVED FORCED RESTART as per user request to improve performance and consistency
                # self.logger.info("Forcing browser restart to ensure fresh session...")
                # try:
                #     self.close_driver()
                #     time.sleep(2)
                #     self.setup_driver()
                # except: pass

        except Exception as e:
            self.logger.error(f"Critical error in search_and_scrape_incremental: {e}")
        
        return results

    def _scroll_and_collect_links(self):
        """Scroll search page and collect video URLs with incremental scrolling."""
        video_links = set()
        scroll_count = 0
        limit = SCRAPER_SETTINGS.get("SCROLL_LIMIT", 1000)
        max_videos = SCRAPER_SETTINGS.get("MAX_VIDEOS_PER_QUERY", 50)
        
        self.logger.info(f"Collecting videos (Goal: {max_videos})...")
        
        no_new_items_count = 0
        last_total = 0
        
        # Start from top
        self.driver.execute_script("window.scrollTo(0, 0);")
        time.sleep(1)
        
        while scroll_count < limit and len(video_links) < max_videos:
            # multiple selectors for video links
            selectors = [
                 "a#video-title", 
                 "ytd-video-renderer #video-title", 
                 "a.ytd-video-renderer",
                 "a[id='video-title-link']"
            ]
            
            # Collect links
            for sel in selectors:
                elements = self.driver.find_elements(By.CSS_SELECTOR, sel)
                for el in elements:
                    try:
                        href = el.get_attribute('href')
                        if href and "/watch?v=" in href:
                            video_links.add(href)
                    except: continue
            
            count = len(video_links)
            self.logger.info(f"Scroll {scroll_count+1}/{limit}: Found {count} unique videos so far.")
            
            if count == last_total:
                no_new_items_count += 1
            else:
                no_new_items_count = 0
            
            last_total = count
            
            if no_new_items_count >= 15: # Even more patience (was 10)
                self.logger.warning(f"No new videos found after {no_new_items_count} attempts. Stopping collection.")
                break
            
            # SCROLL STRATEGY UPDATE: 
            # 1. Scroll to bottom to trigger load
            self.driver.execute_script("window.scrollTo(0, document.documentElement.scrollHeight);")
            time.sleep(2)
            
            # 2. Scroll up a bit (often triggers the 'IntersectionObserver')
            self.driver.execute_script("window.scrollBy(0, -400);")
            time.sleep(1)
            
            # 3. Check for specific "spinner" or loading element and wait
            try:
                spinner = self.driver.find_elements(By.CSS_SELECTOR, "ytd-continuation-item-renderer, paper-spinner, .ytd-continuation-item-renderer")
                if spinner:
                    self.logger.info("Loading spinner detected, waiting extra time...")
                    time.sleep(3)
            except: pass

            scroll_count += 1
            
        return video_links

    def _handle_popups(self):
        """Detect and dismiss common YouTube overlays (consent, sign-in, etc.)"""
        popups = [
            "button[aria-label='Accept the use of cookies and other data for the purposes described']",
            "button[aria-label='Accept all']",
            "button[aria-label='Agree']",
            "tp-yt-paper-button#button[aria-label='No thanks']",
            "#dismiss-button button",
            "yt-button-renderer#dismiss-button",
            "button.yt-spec-button-shape-next--filled[aria-label*='Accept']"
        ]
        
        for sel in popups:
            try:
                btns = self.driver.find_elements(By.CSS_SELECTOR, sel)
                for btn in btns:
                    if btn.is_displayed():
                        self.logger.info(f"Dismissing popup with selector: {sel}")
                        self.driver.execute_script("arguments[0].click();", btn)
                        time.sleep(1)
            except: pass

    def scrape_video_details(self, url):
        """Extract metadata and comments from a video page."""
        if not self.driver:
            self.setup_driver()
            
        # Page Load Retry Loop
        max_load_retries = 3
        for load_attempt in range(max_load_retries):
            try:
                self.driver.get(url)
                time.sleep(5)  # Initial wait
                
                # Check title to verify load
                wait_time = 0
                max_wait_title = 20
                while wait_time < max_wait_title:
                    if self.driver.title and self.driver.title != "YouTube":
                        break
                    time.sleep(1)
                    wait_time += 1
                
                if self.driver.title != "YouTube":
                    self.logger.info("Page loaded successfully.")
                    break # Success
                else:
                    self.logger.warning(f"Page load attempt {load_attempt+1} failed (Title is 'YouTube'). Refreshing...")
            except Exception as e:
                self.logger.warning(f"Page load error: {e}")
                
        self._handle_popups()
        self.human_action()
        
        data = {
            "video_url": url,
            "scraped_at": get_timestamp()
        }

        # Extract Metadata
        try:
            # Wait for any relevant container
            try:
                # Wait for core metadata or the comment section to exist (which implies page has loaded)
                # Increased timeout from 40s to 60s for slow pages
                WebDriverWait(self.driver, 60).until(lambda d: d.find_elements(By.CSS_SELECTOR, "ytd-watch-metadata, #title h1, h1.title, #video-title, #comments, ytd-comments-header-renderer"))
            except:
                self.logger.warning("Metadata container wait timed out after 60s. Page might be extremely slow or layout is unexpected.")
                # DUMP PAGE SOURCE FOR DEBUGGING
                try: 
                    with open(os.path.join(LOGS_DIR, f"debug_failed_meta_{int(time.time())}.html"), "w", encoding="utf-8") as f:
                        f.write(self.driver.page_source)
                    self.logger.info("Dumped page source to debug_failed_meta_*.html")
                except: pass

            # Title - Robust Detection
            title_found = False
            title_sels = [
                "h1.ytd-watch-metadata", 
                "h1.ytd-video-primary-info-renderer",
                "#title h1", 
                "yt-formatted-string.ytd-watch-metadata", 
                "yt-formatted-string.style-scope.ytd-watch-metadata",
                "#container.ytd-video-primary-info-renderer h1",
                "#video-title"
            ]
            
            for sel in title_sels:
                try:
                    el = self.driver.find_element(By.CSS_SELECTOR, sel)
                    txt = clean_text(el.text)
                    if txt:
                        data['title'] = txt
                        self.logger.info(f"Title found via selector '{sel}': {txt[:40]}...")
                        title_found = True
                        break
                except: continue
                
            if not title_found:
                # Absolute fallback: Page Title
                page_title = self.driver.title
                if page_title and "YouTube" in page_title:
                    data['title'] = page_title.replace(" - YouTube", "").strip()
                    self.logger.info(f"Title fallback to driver.title: {data['title']}")
                else:
                    data['title'] = "Unknown Title"
                    self.logger.warning("Could not extract title even with fallbacks.")

            # Author - Robust Detection
            author_sels = [
                "ytd-video-owner-renderer #channel-name a", 
                "ytd-video-owner-renderer #text-container a",
                "ytd-video-owner-renderer a.yt-formatted-string",
                "ytd-video-owner-renderer a",
                "#upload-info #channel-name a", 
                "#owner-text.ytd-video-owner-renderer a",
                "#text-container.ytd-channel-name a",
                "ytd-channel-name a",
                "a.ytd-video-owner-renderer"
            ]
            for sel in author_sels:
                try:
                    el = self.driver.find_element(By.CSS_SELECTOR, sel)
                    dn = clean_text(el.text)
                    if dn:
                        href = el.get_attribute("href")
                        data['author'] = {
                            "display_name": dn,
                            "username": href.split("/")[-1] if href else "unknown"
                        }
                        self.logger.info(f"Author found: {dn}")
                        break
                except: continue
            if not data.get('author'): 
                # Deep fallback for author
                try:
                    el = self.driver.find_element(By.CSS_SELECTOR, "link[itemprop='name']")
                    dn = el.get_attribute("content")
                    if dn:
                        data['author'] = {"display_name": dn, "username": "unknown"}
                        self.logger.info(f"Author found via meta: {dn}")
                except:
                    data['author'] = {}

            # Metrics
            data['metrics'] = {}
            
            # Views
            view_found = False
            view_sels = [
                "ytd-watch-metadata #description-inner #info span", # Verified working
                "ytd-watch-metadata #info span:first-child", 
                "#info-container span",
                "span.view-count", 
                "span.ytd-video-view-count-renderer",
                "yt-formatted-string.ytd-video-view-count-renderer",
                "yt-formatted-string[aria-label*='views']",
                "yt-formatted-string[aria-label*='tayangan']", # Indonesian
                "#count.ytd-video-primary-info-renderer span:first-child",
                "ytd-video-view-count-renderer span.view-count",
                "ytd-video-view-count-renderer",
                "#info-container #info span"
            ]
            for sel in view_sels:
                try:
                    el = self.driver.find_element(By.CSS_SELECTOR, sel)
                    txt = el.text or el.get_attribute("aria-label") or el.get_attribute("title")
                    if txt:
                        val = parse_number(txt)
                        if val >= 0:  # Allow 0 views
                            data['metrics']['views'] = val
                            self.logger.info(f"Views: {val} (via selector: {sel})")
                            view_found = True
                            break
                except Exception as e:
                    self.logger.debug(f"View selector '{sel}' failed: {e}")
                    continue
            
            if not view_found:
                self.logger.warning("Could not extract views from any selector")

            # Likes
            like_found = False
            like_sels = [
                "like-button-view-model button", # Verified working
                "segmented-like-dislike-button-view-model button[aria-label*='like']",
                "segmented-like-dislike-button-view-model button[aria-label*='suka']", # Indonesian
                "button[aria-label*='like this video']", 
                "button[aria-label*='likes']",
                "button[aria-label*='suka']",
                "segmented-like-dislike-button-view-model button",
                "#top-level-buttons-computed button[aria-label*='like']",
                "ytd-toggle-button-renderer button[aria-label*='like']"
            ]
            for sel in like_sels:
                try:
                    el = self.driver.find_element(By.CSS_SELECTOR, sel)
                    al = el.get_attribute("aria-label")
                    if al:
                        val = parse_number(al)
                        if val >= 0:  # Allow 0 likes
                            data['metrics']['likes'] = val
                            self.logger.info(f"Likes: {val} (via selector: {sel})")
                            like_found = True
                            break
                except Exception as e:
                    self.logger.debug(f"Like selector '{sel}' failed: {e}")
                    continue
            
            if not like_found:
                self.logger.warning("Could not extract likes from any selector")

            # Caption (Description)
            try:
                desc_sels = ["#description-inline-expander", "ytd-text-inline-expander", "#description-text", "#description yt-formatted-string"]
                for sel in desc_sels:
                    try:
                        el = self.driver.find_element(By.CSS_SELECTOR, sel)
                        txt = clean_text(el.text)
                        if txt:
                            data['caption'] = txt
                            break
                    except: continue
            except: data['caption'] = ""

        except Exception as e:
            self.logger.error(f"Broad metadata failure: {e}")

        # Extract Comments
        data['comments'] = self._extract_comments()

        return data

    def _extract_comments(self):
        """Scroll and extract comments including replies."""
        comments_data = []
        max_comments = SCRAPER_SETTINGS.get("MAX_COMMENTS", 100000000)
        
        self.logger.info("Waiting for comments to load...")
        
        # Removed zoom out as it may interfere with hydration
        # try:
        #     self.driver.execute_script("document.body.style.zoom='75%'")
        # except: pass
        
        # 1. Scroll down to trigger comment section load (INCREASED WAIT TIMES)
        # Use Keys instead of JS for more "human" behavior
        try:
            body = self.driver.find_element(By.TAG_NAME, 'body')
            body.send_keys(Keys.PAGE_DOWN)
            time.sleep(2)
            body.send_keys(Keys.PAGE_DOWN)
            time.sleep(2)
        except:
            self.driver.execute_script("window.scrollBy(0, 800);")
        
        # 2. Check for "Comments are turned off" or "0 Comments"
        try:
            # More specific check for turned off comments
            off_msg_els = self.driver.find_elements(By.CSS_SELECTOR, "ytd-message-renderer #message.ytd-message-renderer")
            for msg in off_msg_els:
                if "Comments are turned off" in msg.text:
                    self.logger.warning("Comments are turned off for this video (from ytd-message-renderer).")
                    return []
            
            # Check for specific "turned off" container
            if self.driver.find_elements(By.CSS_SELECTOR, "#message[label*='turned off']"):
                self.logger.warning("Comments are turned off (matched label).")
                return []
            
            # Check Comment Count Header
            count_header_sels = [
                "ytd-comments-header-renderer #title span:first-child",
                "ytd-item-section-renderer #header #count span",
                "yt-formatted-string.count-text",
                "#count span:first-child", 
                "#header-author #count",
                "ytd-comments-header-renderer #count"
            ]
            for sel in count_header_sels:
                try:
                    count_el = self.driver.find_element(By.CSS_SELECTOR, sel)
                    count_text = count_el.text
                    if not count_text: continue
                    
                    count_val = parse_number(count_text)
                    self.logger.info(f"Comment header text found via '{sel}': '{count_text}' -> parsed: {count_val}")
                    
                    if count_val == 0 and ("0" in count_text or "No" in count_text or "Tidak" in count_text):
                        self.logger.info("Video might have 0 comments based on header. Will still attempt to scroll and check.")
                        # Don't return [], just break the header check and try to scroll
                        break
                    
                    if count_val > 0:
                        break
                except: continue
        except Exception as e:
            self.logger.debug(f"Pre-check for comment count failed or timed out: {e}")

        # 3. Scroll to find comments container
        found_comments_section = False
        container_sels = [
            "ytd-comment-thread-renderer", 
            "ytd-comment-view-model",
            "ytd-comment-renderer",
            "#sections", 
            "#contents.ytd-item-section-renderer",
            "ytd-comments#comments",
            "#comments"
        ]
        
        self.logger.info("Step 3: Scrolling aggressively to trigger comment loading...")
        
        # Primary Strategy: Scroll to Header First
        try:
            header = self.driver.find_element(By.TAG_NAME, "ytd-comments-header-renderer")
            self.driver.execute_script("arguments[0].scrollIntoView();", header)
            self.logger.info("Scrolled to comment header.")
            time.sleep(3)
            found_comments_section = True
        except:
            # Fallback: Incremental Scroll
            try:
                body = self.driver.find_element(By.TAG_NAME, 'body')
                for i in range(5): 
                    body.send_keys(Keys.PAGE_DOWN)
                    time.sleep(1.5)
            except: pass
            
        # Secondary Strategy: Force Scroll to Bottom (often needed for full load)
        if not found_comments_section:
            self.logger.info("Comments not found yet. Forcing scroll to bottom...")
            try:
                body = self.driver.find_element(By.TAG_NAME, 'body')
                body.send_keys(Keys.END)
                time.sleep(5)
                body.send_keys(Keys.PAGE_UP) # Jiggle up
                time.sleep(2)
            except:
                self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(5)
            
            for sel in container_sels:
                if self.driver.find_elements(By.CSS_SELECTOR, sel):
                    found_comments_section = True
                    self.logger.info(f"Comments section found after bottom scroll via: {sel}")
                    break

        if not found_comments_section:
            self.logger.warning("Step 3: Comment section container not found. Trying specific triggers...")
            # Try to click the teaser if it exists (mobile-like layout)
            try:
                teaser = self.driver.find_element(By.CSS_SELECTOR, "ytd-item-section-renderer #teaser, ytd-comments-teaser-view-model")
                if teaser.is_displayed():
                    self.logger.info("Found comments teaser, clicking to expand...")
                    self.driver.execute_script("arguments[0].click();", teaser)
                    time.sleep(3)
                    found_comments_section = True
            except: pass
        
        if not found_comments_section:
            # Last ditch effort: jump to #comments and wait
            self.logger.info("Last ditch effort: Scrolling to #comments and waiting...")
            try:
                self.driver.execute_script("document.getElementById('comments').scrollIntoView();")
                time.sleep(5)
                if self.driver.find_elements(By.CSS_SELECTOR, "ytd-comment-thread-renderer, ytd-comment-view-model"):
                    found_comments_section = True
            except: pass
            
        if not found_comments_section:
            self.logger.error("COULD NOT FIND COMMENT SECTION. Returning empty list.")
            return []

        # 4. Collection loop
        collected_count = 0
        scroll_attempts = 0
        max_scroll_limit = 100 # Significantly increased for deep scraping
        last_count = 0
        no_new_count = 0
        
        while collected_count < max_comments and scroll_attempts < max_scroll_limit:
            try:
                body = self.driver.find_element(By.TAG_NAME, 'body')
                body.send_keys(Keys.END) # Use END key for infinite scrolling
            except:
                self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(random.uniform(3, 6)) 
            
            items = self.driver.find_elements(By.CSS_SELECTOR, "ytd-comment-thread-renderer, ytd-comment-view-model, ytd-comment-renderer")
            collected_count = len(items)
            
            if collected_count == 0 and scroll_attempts < 3:
                # Debug what is Actually there
                self.logger.info(f"Scroll {scroll_attempts}: No items yet. Page source snippet: {self.driver.page_source[:500]}...")
            
            if collected_count == last_count:
                no_new_count += 1
            else:
                no_new_count = 0
                last_count = collected_count
                self.logger.info(f"Collected {collected_count} comment threads...")

            stop_threshold = SCRAPER_SETTINGS.get("COMMENT_SCROLL_PATIENCE", 5)
            if no_new_count >= stop_threshold: 
                self.logger.info(f"Stopping scroll: No new comments after {no_new_count} attempts.")
                break
                
            scroll_attempts += 1

        # 5. Parse Items
        final_items = self.driver.find_elements(By.CSS_SELECTOR, "ytd-comment-thread-renderer, ytd-comment-view-model")
        self.logger.info(f"Found {len(final_items)} total comment threads. Will parse up to {max_comments}.")
        for item in final_items[:max_comments]:
            try:
                c_data = self._parse_single_comment(item)
                if c_data:
                    # Check if replies should be scraped
                    if SCRAPER_SETTINGS.get("SCRAPE_REPLIES", True):
                        replies = self._extract_nested_replies(item)
                        if replies:
                            c_data['replies'] = replies
                    comments_data.append(c_data)
            except Exception as e:
                self.logger.debug(f"Failed to parse item: {e}")
        
        self.logger.info(f"Successfully extracted {len(comments_data)} comments (including replies).")
        return comments_data

    def _parse_single_comment(self, item, is_reply=False):
        """Parse a single comment renderer."""
        try:
            # If item is ytd-comment-thread-renderer, find the actual comment part
            if not is_reply:
                try:
                    # New YouTube UI uses ytd-comment-view-model or ytd-comment-renderer
                    content_root = item.find_element(By.CSS_SELECTOR, "ytd-comment-view-model, ytd-comment-renderer, #body")
                except:
                    content_root = item
            else:
                content_root = item

            # Author - Robust selectors
            author_sels = [
                "#author-text", 
                "a#author-text", 
                "span.ytd-comment-renderer", 
                "#name",
                ".ytd-comment-view-model__author-text"
            ]
            author_name = ""
            for sel in author_sels:
                try:
                    el = content_root.find_element(By.CSS_SELECTOR, sel)
                    author_name = clean_text(el.text)
                    if author_name: break
                except: continue

            # Text - Robust selectors
            text_sels = [
                "#content-text", 
                "yt-formatted-string#content-text", 
                "div#content-text",
                "#comment-content",
                ".ytd-comment-view-model__content"
            ]
            text_content = ""
            for sel in text_sels:
                try:
                    el = content_root.find_element(By.CSS_SELECTOR, sel)
                    text_content = clean_text(el.text)
                    if text_content: break
                except: continue

            # Likes
            likes = 0
            try:
                likes_el = content_root.find_element(By.CSS_SELECTOR, "#vote-count-middle, #vote-count-left")
                likes = parse_number(likes_el.text)
            except: pass

            # Timestamp
            timestamp = ""
            try:
                time_el = content_root.find_element(By.CSS_SELECTOR, "yt-formatted-string.published-time-text, #published-time-text a, .ytd-comment-view-model__timestamp")
                timestamp = clean_text(time_el.text)
            except: pass

            if not author_name and not text_content:
                return None

            return {
                "username": author_name,
                "text": text_content,
                "likes": likes,
                "timestamp": timestamp
            }
        except Exception as e:
            return None

    def _extract_nested_replies(self, thread_element):
        """Extract replies by expanding 'View X replies' button."""
        replies_data = []
        try:
            # Look for "View X replies" button
            try:
                expander = thread_element.find_element(By.CSS_SELECTOR, "#expander-contents #more-replies")
                if expander.is_displayed():
                    self.logger.info("Expanding replies...")
                    self.driver.execute_script("arguments[0].click();", expander)
                    time.sleep(2)
            except: pass

            # Collect reply elements
            reply_elements = thread_element.find_elements(By.CSS_SELECTOR, "ytd-comment-replies-renderer ytd-comment-renderer")
            for reply in reply_elements:
                r_data = self._parse_single_comment(reply, is_reply=True)
                if r_data:
                    replies_data.append(r_data)
        except: pass
        return replies_data

if __name__ == "__main__":
    print("YouTube Scraper initialized. Use main_yt.py to run the full workflow.")
