import os

# Base Paths
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
DATA_DIR = os.path.join(OUTPUT_DIR, "DataYt new v6")
LOGS_DIR = os.path.join(OUTPUT_DIR, "logs")

# Create directories if not exist
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(LOGS_DIR, exist_ok=True)

# Search Keywords
SKILLS = [
    "digital skills", "data science", "programming", "coding", 
    "data analytics", "cloud computing", "UI/UX design", 
    "digital marketing", "artificial intelligence"
]

POSITIONS = [
    "Content Creator", "Social Media Specialist", "Data Analyst", 
    "Software Engineer", "TikTok/YouTube Strategist"
]

# SKILLS = [
#     "digital skills"
# ]

# POSITIONS = [
#     "Content Creator"
# ]

# Generate combinations
SEARCH_QUERIES = [f"{skill} {position}" for skill in SKILLS for position in POSITIONS]

# Scraper Settings
SCRAPER_SETTINGS = {
    "THREADS": 6,  # Increased to 6 to aim for 6-hour completion
    "HEADLESS": False,  # False for reliability with undetected_chromedriver
    "SCROLL_LIMIT": 100,  # Increased significantly to allow finding 50+ videos
    "MAX_VIDEOS_PER_QUERY": 50, # Max videos to scrape per search query
    "MAX_COMMENTS": 5000,  # Max parent comments to extract per video. Avoids memory issues.
    "BATCH_SIZE": 5,  # Save data every N videos (used if processing large lists)
    "TIMEOUT": 60,  # Reduced from 90s to 60s to fail faster on stuck pages
    "RETRY_ATTEMPTS": 3,
    "SEARCH_SORT_BY_VIEWS": True, # If True, will sort search results by view count (approx. "FYP" equivalent)
    "COMMENT_SCROLL_PATIENCE": 3 # Stop scrolling after N attempts with no new comments
}

# Anti-Detection Settings
ANTI_DETECTION = {
    "MIN_DELAY": 2,
    "MAX_DELAY": 5,
    "MOUSE_MOVE_VARIANCE": 10,
    "USE_PROXY": False,
    "PROXY_SOURCE": "free-proxy", # Options: "free-proxy", "file"
    "PROXY_FILE": "proxies.txt" # Path to proxy list file (ip:port per line) if PROXY_SOURCE is "file"
}
