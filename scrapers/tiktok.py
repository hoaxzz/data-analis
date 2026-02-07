import os
import time
import random
import logging
import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, StaleElementReferenceException
from config import SCRAPER_SETTINGS, ANTI_DETECTION
from utils import SmartSleeper, clean_text, parse_number, get_timestamp

class TikTokScraper:
    def __init__(self, headless=False):
        self.headless = headless
        self.driver = None
        self.logger = logging.getLogger(__name__)

    def setup_driver(self):
        """Initialize undetected_chromedriver with anti-detection options."""
        options = uc.ChromeOptions()
        if self.headless:
            options.add_argument('--headless')
        
        options.add_argument('--no-first-run')
        options.add_argument('--no-service-autorun')
        options.add_argument('--password-store=basic')
        options.add_argument('--lang=en-US')
        
        # Optimize for performance/stealth
        options.add_argument('--disable-gpu')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--mute-audio')
        
        # Proxy Setup
        from utils import get_proxy
        proxy = get_proxy()
        if proxy:
            options.add_argument(f'--proxy-server={proxy}')
            self.logger.info(f"Using proxy: {proxy}")

        try:
            self.driver = uc.Chrome(options=options, version_main=144)  # Pin to 144 to match installed Chrome
            self.driver.set_page_load_timeout(SCRAPER_SETTINGS.get("TIMEOUT", 30))
            self.logger.info("Browser initialized successfully.")
        except Exception as e:
            self.logger.error(f"Failed to initialize browser: {e}")
            raise

    def close_driver(self):
        if self.driver:
            try:
                self.driver.quit()
                self.logger.info("Browser closed.")
            except:
                pass

    def human_action(self):
        """Perform random small movements or delays."""
        SmartSleeper.sleep_random(
            ANTI_DETECTION.get("MIN_DELAY", 1), 
            ANTI_DETECTION.get("MAX_DELAY", 3)
        )

    def search_and_scrape(self, query):
        """Main workflow: Search -> Scroll -> Extract Links -> Visit & Scrape Details."""
        results = []
        search_url = f"https://www.tiktok.com/search?q={query}"
        
        try:
            if not self.driver:
                self.setup_driver()
            
            self.logger.info(f"Navigating to search: {query}")
            self.driver.get(search_url)
            self.human_action()

            # 1. Scroll to load videos
            video_links = self._scroll_and_collect_links()
            self.logger.info(f"Found {len(video_links)} videos for query '{query}'")

            # 2. Visit each video and scrape details
            target_links = list(video_links)[:SCRAPER_SETTINGS.get("MAX_VIDEOS_PER_QUERY", 10)]
            
            for index, link in enumerate(target_links):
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

    def _scroll_and_collect_links(self):
        """Scroll search page and collect video URLs."""
        video_links = set()
        scroll_count = 0
        limit = SCRAPER_SETTINGS.get("SCROLL_LIMIT", 3)
        
        while scroll_count < limit:
            elements = self.driver.find_elements(By.CSS_SELECTOR, "a[href*='/video/']")
            for el in elements:
                href = el.get_attribute('href')
                if href:
                    video_links.add(href)
            
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(random.uniform(2, 4))
            scroll_count += 1
            if len(video_links) >= SCRAPER_SETTINGS.get("MAX_VIDEOS_PER_QUERY", 10):
                break
        
        return video_links

    def scrape_video_details(self, url):
        """Extract metadata and comments from a video page."""
        self.driver.get(url)
        self.human_action()
        
        data = {
            "video_url": url,
            "scraped_at": get_timestamp()
        }

        # Extract Metadata with broader selectors
        try:
            # Caption
            caption_sels = ["[data-e2e='browse-video-desc']", "[class*='DivDescription']", "h1[class*='H1VideoDesc']", "div[class*='DivVideoCaption']"]
            for sel in caption_sels:
                try:
                    el = self.driver.find_element(By.CSS_SELECTOR, sel)
                    data['caption'] = clean_text(el.text)
                    if data['caption']: break
                except: continue
        except: data['caption'] = ""

        # Author Info
        try:
            author_sels = ["[data-e2e='browse-user-name']", "[class*='SpanNickName']", "h2[class*='H2AuthorName']", "span[class*='SpanNickName']"]
            username_sels = ["[data-e2e='browse-username']", "[class*='SpanUserName']", "span[class*='SpanUniqueId']", "p[class*='PUniqueId']"]
            
            data['author'] = {}
            for sel in username_sels:
                try:
                    el = self.driver.find_element(By.CSS_SELECTOR, sel)
                    data['author']['username'] = clean_text(el.text)
                    if data['author']['username']: break
                except: continue
                
            for sel in author_sels:
                try:
                    el = self.driver.find_element(By.CSS_SELECTOR, sel)
                    data['author']['display_name'] = clean_text(el.text)
                    if data['author']['display_name']: break
                except: continue
        except: data['author'] = {}

        # Metrics
        try:
            # Improved Metric Selectors
            def get_val(selectors):
                for sel in selectors:
                    try:
                        el = self.driver.find_element(By.CSS_SELECTOR, sel)
                        if el.is_displayed():
                            return parse_number(el.text)
                    except: continue
                return 0

            data['metrics'] = {
                "likes": get_val(["[data-e2e='like-count']", "strong[class*='StrongCount'][data-e2e*='like']"]),
                "comments": get_val(["[data-e2e='comment-count']", "strong[class*='StrongCount'][data-e2e*='comment']", "div[class*='DivCommentTitle']"]),
                "shares": get_val(["[data-e2e='share-count']", "strong[class*='StrongCount'][data-e2e*='share']"])
            }
        except: data['metrics'] = {}

        # Post Date
        try:
            date_sels = ["[data-e2e='browser-video-time']", "[class*='SpanOtherInfos']", "span[class*='SpanTime']", "div[class*='DivVideoTime']"]
            for sel in date_sels:
                try:
                    el = self.driver.find_element(By.CSS_SELECTOR, sel)
                    data['post_date'] = clean_text(el.text)
                    if data['post_date']: break
                except: continue
        except: data['post_date'] = ""

        # Extract Comments
        comment_count = data.get('metrics', {}).get('comments', 0)
        data['comments'] = self._extract_comments(expected_count=comment_count)

        return data

    def _extract_comments(self, expected_count=0):
        """Scroll and extract comments including replies with robust detection."""
        comments_data = []
        max_comments = SCRAPER_SETTINGS.get("MAX_COMMENTS", 50)
        
        # Section selectors (plural containers)
        comment_section_selectors = [
            "[data-e2e='comment-list']",
            "div[class*='CommentListContainer']",
            "div[class*='DivCommentListContainer']",
            "div[class*='DivCommentContainer']"
        ]
        
        container = None
        self.logger.info("Waiting for comments to load...")
        
        # Initial wait and modal bypass
        for wait_attempt in range(3):
            # Try to handle login modal
            try:
                modal_query = "[data-e2e='login-modal'], div[class*='DivLoginContainer'], div[class*='DivModalContainer'], div[id*='login-modal']"
                modals = self.driver.find_elements(By.CSS_SELECTOR, modal_query)
                if modals:
                    self.logger.info("Bypassing login modal...")
                    close_sels = ["[data-e2e='modal-close-inner']", "[data-e2e='login-modal-close']", "div[class*='ButtonClose']", "svg[class*='SvgClose']"]
                    for sel in close_sels:
                        try:
                            btn = self.driver.find_element(By.CSS_SELECTOR, sel)
                            if btn.is_displayed():
                                self.driver.execute_script("arguments[0].click();", btn)
                                time.sleep(1)
                                break
                        except: continue
                    from selenium.webdriver.common.keys import Keys
                    self.driver.find_element(By.TAG_NAME, 'body').send_keys(Keys.ESCAPE)
                    time.sleep(1)
            except: pass

            # Auto-click comments icon 
            try:
                icon_sels = ["[data-e2e='comment-icon']", "span[class*='SpanCommentIcon']", "div[class*='DivCommentIcon']"]
                for sel in icon_sels:
                    try:
                        icon = self.driver.find_element(By.CSS_SELECTOR, sel)
                        if icon.is_displayed():
                            self.driver.execute_script("arguments[0].click();", icon)
                            self.logger.info(f"Clicked comments icon: {sel}")
                            time.sleep(2)
                            break
                    except: continue
            except: pass

            # Look for comment section
            for selector in comment_section_selectors:
                try:
                    container = WebDriverWait(self.driver, 10).until(EC.presence_of_element_located((By.CSS_SELECTOR, selector)))
                    if container:
                        self.logger.info(f"Found comment section using: {selector}")
                        break
                except: continue
            
            if container: break
            self.driver.execute_script("window.scrollBy(0, 800);")
            time.sleep(2)

        # Sanity Check after interaction if metric was 0
        item_selectors = ["[data-e2e='comment-level-1']", "div[class*='DivCommentItemContainer']", "div[class*='DivCommentContentContainer']"]
        if expected_count == 0:
            self.logger.info("Metric says 0 comments, performing delayed sanity check...")
            time.sleep(2)
            has_elements = False
            for sel in item_selectors:
                if self.driver.find_elements(By.CSS_SELECTOR, sel):
                    has_elements = True
                    break
            if not has_elements:
                self.logger.info("Delayed sanity check confirmed 0 comments. Skipping.")
                return []
            else:
                self.logger.info("Found comments despite 0 metric! Proceeding.")
                expected_count = 10 # Optimization

        # Persistence and Extraction Settings
        collected_count = 0
        scroll_attempts = 0
        
        # Determine limits based on expected count and settings
        # max_comments is the user-defined cap (often huge), expected_count is from the UI
        target_count = min(max_comments, expected_count) if expected_count > 0 else max_comments
        
        # Scaling limits: more comments = more patience
        is_low_count = expected_count > 0 and expected_count <= 10
        max_scroll_limit = 10 if is_low_count else 1000 # High limit for large sections
        
        sleep_min = 1.0 if is_low_count else 2.5
        sleep_max = 2.0 if is_low_count else 5.0
        
        stop_threshold = 2 if is_low_count else 30 # Increased patience for slow loading

        while collected_count < max_comments and scroll_attempts < max_scroll_limit: # Increased from 15 to 50 for large counts
            try:
                list_el = None
                for sel in comment_section_selectors:
                    try:
                        list_el = self.driver.find_element(By.CSS_SELECTOR, sel)
                        break
                    except: continue
                if list_el:
                    # Targeted container scrolling - more aggressive for large lists
                    self.driver.execute_script("""
                        var el = arguments[0];
                        var scrollStep = 2000;
                        var curr = el;
                        var foundContainer = false;
                        while (curr && curr !== document.body) {
                            var overflow = window.getComputedStyle(curr).getPropertyValue('overflow-y');
                            if (overflow === 'auto' || overflow === 'scroll') {
                                curr.scrollTop += scrollStep;
                                foundContainer = true;
                                break;
                            }
                            curr = curr.parentElement;
                        }
                        if (!foundContainer) {
                            window.scrollBy(0, scrollStep);
                        }
                    """, list_el)
                else:
                    self.driver.execute_script("window.scrollBy(0, 1500);")
            except Exception as e:
                self.logger.debug(f"Error in container scrolling logic: {e}")
                self.driver.execute_script("window.scrollBy(0, 1500);")
            
            # Look for and click "View more" buttons (can appear at the bottom of the list)
            try:
                # Generalized selector to catch view-more-1, view-more-2, etc.
                view_more_sels = [
                    "[data-e2e^='view-more-']", 
                    "p[class*='PViewMoreText']", 
                    "div[class*='DivViewMoreContainer']"
                ]
                for sel in view_more_sels:
                    btns = self.driver.find_elements(By.CSS_SELECTOR, sel)
                    for btn in btns:
                        if btn.is_displayed():
                            btn_text = clean_text(btn.text)
                            self.logger.info(f"Clicking 'View more' comments: {sel} ({btn_text})")
                            self.driver.execute_script("arguments[0].click();", btn)
                            time.sleep(random.uniform(1.5, 3))
            except Exception as e:
                self.logger.debug(f"Error clicking 'View more' in main list: {e}")

            time.sleep(random.uniform(sleep_min, sleep_max))
            
            current_items = []
            item_selectors = ["[data-e2e='comment-level-1']", "div[class*='DivCommentItemContainer']", "div[class*='DivCommentContentContainer']"]
            for sel in item_selectors:
                items = self.driver.find_elements(By.CSS_SELECTOR, sel)
                if len(items) > len(current_items):
                    current_items = items
            
            if len(current_items) > collected_count:
                # We found new items, reset silence counter if we want, or just keep going
                pass
            elif len(current_items) == collected_count:
                # No new comments found after scroll/click
                self.logger.debug(f"No new items on attempt {scroll_attempts+1}")
                if scroll_attempts > stop_threshold: 
                    self.logger.info(f"Stopping expansion: reached persistence threshold ({stop_threshold} attempts without growth).")
                    break
            
            collected_count = len(current_items)
            scroll_attempts += 1
            if collected_count > 0:
                self.logger.info(f"Found {collected_count} comments so far (Attempt {scroll_attempts})...")
            if collected_count >= max_comments: break

        # Parse Items
        final_items = []
        for sel in item_selectors:
            items = self.driver.find_elements(By.CSS_SELECTOR, sel)
            if len(items) > len(final_items):
                final_items = items
        
        self.logger.info(f"Finalizing extraction for {len(final_items)} items...")
        for item in final_items[:max_comments]:
            try:
                c_data = self._parse_single_comment(item, level=1)
                if c_data:
                    if SCRAPER_SETTINGS.get("SCRAPE_REPLIES", True):
                        c_data['replies'] = self._extract_nested_replies(item, level=2)
                    comments_data.append(c_data)
            except Exception as e:
                self.logger.debug(f"Failed to parse item: {e}")
                
        return comments_data
    def _parse_single_comment(self, item, level=1):
        """Parse a single comment item using prioritized selectors."""
        try:
            c_data = {}
            item_text = clean_text(item.text)
            item_e2e = item.get_attribute("data-e2e")
            
            # Username - prioritize browser-nickname
            user_sels = ["[data-e2e='browser-nickname']", f"[data-e2e='comment-username-{level}']", "span[class*='SpanUserName']", "a[class*='StyledUserLinkName']"]
            
            # Text
            text_sels = [f"[data-e2e='comment-level-{level}-content']", f"[data-e2e='comment-level-{level}']", "p[class*='PCommentText']", "div[class*='DivCommentText']"]

            # Try to find text
            found_text = ""
            for sel in text_sels:
                try:
                    if item_e2e == sel.strip("[]").split("=")[-1].strip("'"):
                        found_text = clean_text(item.text)
                    else:
                        el = item.find_element(By.CSS_SELECTOR, sel)
                        found_text = clean_text(el.text)
                    if found_text: break
                except: continue
            
            if not found_text and item_text:
                found_text = item_text

            c_data['text'] = found_text

            # Try to find username
            found_user = ""
            for sel in user_sels:
                try:
                    if item_e2e == sel.strip("[]").split("=")[-1].strip("'"):
                        found_user = clean_text(item.text)
                    else:
                        el = item.find_element(By.CSS_SELECTOR, sel)
                        found_user = clean_text(el.text)
                except:
                    try:
                        parent = item.find_element(By.XPATH, "..")
                        el = parent.find_element(By.CSS_SELECTOR, sel)
                        found_user = clean_text(el.text)
                    except:
                        try:
                            grandparent = item.find_element(By.XPATH, "../..")
                            el = grandparent.find_element(By.CSS_SELECTOR, sel)
                            found_user = clean_text(el.text)
                        except: continue
                if found_user: break
            
            c_data['username'] = found_user

            if not c_data.get('username') and not c_data.get('text'):
                return None

            # Likes
            try:
                likes_el = item.find_element(By.CSS_SELECTOR, "[data-e2e='comment-like-count']")
                c_data['likes'] = parse_number(likes_el.text)
            except:
                try:
                    parent = item.find_element(By.XPATH, "..")
                    likes_el = parent.find_element(By.CSS_SELECTOR, "[data-e2e='comment-like-count']")
                    c_data['likes'] = parse_number(likes_el.text)
                except: c_data['likes'] = 0
            
            # Time
            time_sels = [f"[data-e2e='comment-time-{level}']", "[data-e2e='comment-time-1']", "span[class*='SpanTime']"]
            for sel in time_sels:
                try:
                    el = item.find_element(By.CSS_SELECTOR, sel)
                    c_data['timestamp'] = clean_text(el.text)
                    if c_data['timestamp']: break
                except:
                    try:
                        parent = item.find_element(By.XPATH, "..")
                        el = parent.find_element(By.CSS_SELECTOR, sel)
                        c_data['timestamp'] = clean_text(el.text)
                        if c_data['timestamp']: break
                    except: continue

            return c_data
        except:
            return None

    def _extract_nested_replies(self, parent_element, level=2):
        """Recursively/Iteratively extract replies from level-N."""
        replies_data = []
        try:
            try:
                # Dynamically look for view-more indicators for replies
                reply_selectors = [
                    f"[data-e2e='view-more-{level-1}']", 
                    "[data-e2e^='view-more-']",
                    "[data-e2e='comment-reply-click-element']", 
                    "div[class*='DivReplyActionContainer']",
                    "p[class*='PViewMoreText']",
                    "div[class*='DivViewMoreContainer']",
                    "span[class*='SpanViewMoreText']"
                ]
                
                # Multi-click expansion loop for a single parent
                max_expansion_clicks = 10 # Increased for very long threads
                for click_i in range(max_expansion_clicks):
                    found_and_clicked = False
                    
                    # Try specific selectors first
                    for sel in reply_selectors:
                        try:
                            reply_triggers = parent_element.find_elements(By.CSS_SELECTOR, sel)
                            for trigger in reply_triggers:
                                trigger_text = trigger.text.lower()
                                # Check for "view" and "reply" keywords in various languages
                                if trigger.is_displayed() and any(k in trigger_text for k in ["view", "reply", "more", "lihat", "balasan", "replies"]):
                                    self.logger.info(f"Clicking reply trigger (Level {level}, Click {click_i+1}): {sel} ('{trigger_text}')")
                                    # Ensure focus and click
                                    self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", trigger)
                                    time.sleep(0.5)
                                    self.driver.execute_script("arguments[0].click();", trigger)
                                    time.sleep(random.uniform(1.5, 3))
                                    found_and_clicked = True
                                    break 
                            if found_and_clicked: break
                        except: continue
                    
                    if not found_and_clicked:
                        # Fallback: look for ANY element with "view ... reply" text within parent
                        try:
                            all_p_elements = parent_element.find_elements(By.TAG_NAME, "p")
                            for p in all_p_elements:
                                p_text = p.text.lower()
                                if p.is_displayed() and "view" in p_text and "reply" in p_text:
                                    self.logger.info(f"Clicking fallback reply trigger: '{p_text}'")
                                    self.driver.execute_script("arguments[0].click();", p)
                                    time.sleep(random.uniform(1.5, 3))
                                    found_and_clicked = True
                                    break
                        except: pass

                    if not found_and_clicked:
                        break # No more view more buttons for this parent
            except Exception as e:
                self.logger.debug(f"Error expanded replies: {e}")
            
            reply_items = parent_element.find_elements(By.CSS_SELECTOR, f"[data-e2e='comment-level-{level}']")
            for reply in reply_items:
                r_data = self._parse_single_comment(reply, level=level)
                if r_data:
                    if level < 4: # Limit depth 
                        sub_replies = self._extract_nested_replies(reply, level=level+1)
                        if sub_replies: r_data['replies'] = sub_replies
                    replies_data.append(r_data)
        except Exception: pass 
        return replies_data
