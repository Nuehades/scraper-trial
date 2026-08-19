import os
import time
from datetime import datetime
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin
from pydantic import BaseModel, field_validator, ValidationError
from typing import Optional
import json

# --- Configuration ---
BASE_URL = "https://books.toscrape.com"
CACHE_DIR = "cache"
OUTPUT_DIR = "output"
os.makedirs(CACHE_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

HEADERS = {
    'User-Agent': 'FlyRankInternship-A9/1.0 (https://github.com/Nuehades/scraper-trial)'
}

# --- Helper Functions ---

def get_cached_or_fetch(url):
    """ Fetch or serve from cache """
    filename = url.replace("/", "_").replace(":", "_").replace("?", "_").replace("=", "_") + ".html"
    cache_path = os.path.join(CACHE_DIR, filename)

    if os.path.exists(cache_path):
        print(f" CACHE HIT: {filename}")
        with open(cache_path, "r", encoding="utf-8") as f:
            return f.read()
    
    print(f"... FETCHING: {url}")
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        if resp.status_code == 200:
            with open(cache_path, "w", encoding="utf-8") as f:
                f.write(resp.text)
            return resp.text
        else:
            print(f" Error: Status {resp.status_code}")
            return None
    except Exception as e:
        print(f" Request failed: {e}")
        return None

def check_robots_txt():
    robots_url = f"{BASE_URL}/robots.txt"
    print(f"Checking {robots_url}...")
    try:
        resp = requests.get(robots_url, timeout=5)
        if resp.status_code == 200:
            print(f"✅ Robots.txt found (Status 200)")
        elif resp.status_code == 404:
            print(f"ℹ️ Robots.txt not found (Status 404) - Expected for sandbox")
        else:
            print(f"⚠️ Unexpected status code: {resp.status_code}")
    except Exception as e:
        print(f" Error checking robots.txt: {e}")

def get_next_page_link(soup):
    """Find the 'Next' button link"""
    next_link = soup.select_one('.next a')
    if next_link:
        return urljoin(BASE_URL, next_link['href'])
    return None

def get_book_links(soup):
    """Extract all book detail page links"""
    books = soup.select('.product_pod a')
    links = []
    for book in books:
        href = book.get('href')
        if href:
            links.append(urljoin(BASE_URL, href))
    return links

# --- Pydantic Model ---

class Book(BaseModel):
    title: str
    product_url: str
    price_text: str
    price_gbp: float
    availability_text: str
    rating_text: str
    description: Optional[str]
    source_page: str
    fetched_at: str

    @field_validator('price_gbp', mode='before')
    @classmethod
    def clean_price(cls, v):
        if isinstance(v, str):
            return float(v.replace('£', '').strip())
        return v

def extract_book_data(url, source_page):
    """Extract raw data from a book page and validate"""
    html = get_cached_or_fetch(url)
    if not html:
        return None
    
    soup = BeautifulSoup(html, 'html.parser')
    
    try:
        title = soup.select_one('h1').text.strip()
        price_text = soup.select_one('.price_color').text.strip()
        
        # Availability
        avail_div = soup.select_one('.availability')
        availability_text = avail_div.find(string=True).strip() if avail_div else "Unknown"
        
        # Rating
        rating_div = soup.select_one('.star-rating')
        rating_text = rating_div['class'][1] if rating_div and len(rating_div['class']) > 1 else "N/A"
        
        # Description
        paras = soup.select('.product_page p')
        description = paras[1].text.strip() if len(paras) > 1 else None
        
        raw_record = {
            'title': title,
            'product_url': url,
            'price_text': price_text,
            'availability_text': availability_text,
            'rating_text': rating_text,
            'description': description,
            'source_page': source_page,
            'fetched_at': datetime.now().isoformat()
        }
        
        try:
            book = Book(**raw_record)
            return book.model_dump()
        except ValidationError as e:
            print(f" Validation failed for {url}: {e}")
            return None

    except Exception as e:
        print(f"⚠️ Extraction error for {url}: {e}")
        return None

# --- Main Execution ---

def main():
    print(" Starting Polite Scraper (Stages 0-4)...")
    check_robots_txt()
    
    # Stage 2: Collect links from first 3 pages
    current_url = BASE_URL
    all_book_links = set()
    pages_visited = 0
    max_pages = 3

    while current_url and pages_visited < max_pages:
        print(f"\n--- Processing Page {pages_visited + 1}: {current_url} ---")
        html = get_cached_or_fetch(current_url)
        if not html:
            break
            
        soup = BeautifulSoup(html, 'html.parser')
        books = get_book_links(soup)
        for link in books:
            all_book_links.add(link)
        
        current_url = get_next_page_link(soup)
        pages_visited += 1
        time.sleep(0.5)

    print(f"\n✅ Collected {len(all_book_links)} unique book links.")
    
    # Stage 3 & 4: Extract and validate each book
    valid_books = []
    invalid_count = 0

    print(f"📥 Processing {len(all_book_links)} books...")
    for i, url in enumerate(all_book_links):
        book_data = extract_book_data(url, BASE_URL)
        
        if book_data:
            valid_books.append(book_data)
        else:
            invalid_count += 1
        
        if (i + 1) % 10 == 0:
            print(f"  Processed {i+1}/{len(all_book_links)}...")
        
        time.sleep(0.2)

    # Save output
    output_file = os.path.join(OUTPUT_DIR, 'books.json')
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(valid_books, f, indent=2)
    
    print(f"\n✅ Done! {len(valid_books)} valid books saved to {output_file}")
    print(f"❌ {invalid_count} records failed or were skipped.")

if __name__ == "__main__":
    main()
