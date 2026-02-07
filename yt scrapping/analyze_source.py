import json
import re

def find_comments_in_html(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Search for common comment patterns or text
    # Indonesian for 'reply' is 'balas'
    # Look for text like 'ago' or 'yang lalu' (time)
    
    patterns = [
        r'ytd-comment-thread-renderer',
        r'ytd-comment-view-model',
        r'comment-text',
        r'yang lalu',
        r'ago',
        r'balas'
    ]
    
    for p in patterns:
        matches = list(re.finditer(p, content, re.IGNORECASE))
        print(f"Pattern '{p}' found {len(matches)} times.")
        if matches and p == 'ago': 
            for m in matches[:10]:
                start = max(0, m.start() - 100)
                end = min(len(content), m.end() + 100)
                print(f"  Snippet for '{p}': ...{content[start:end]}...")

if __name__ == "__main__":
    find_comments_in_html('debug_source.html')
