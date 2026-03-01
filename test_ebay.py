# Test eBay web scraper
import sys
sys.path.insert(0, 'c:/xampp/htdocs/Monster')
from scrapers.ebay_web_scraper import EbayWebScraper

scraper = EbayWebScraper()
items = scraper.get_sold_history("Nintendo 3DS XL", max_results=15)

stats = scraper.calculate_market_price(items)
print(f"\nStats: avg={stats['average']}EUR, median={stats['median']}EUR, count={stats['count']}")

print("\nExemples:")
for item in items[:5]:
    print(f"  - {item.title[:45]}... : {item.sold_price}EUR")
