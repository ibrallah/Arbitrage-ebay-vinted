# Debug Playwright - analyser structure d'un item
from playwright.sync_api import sync_playwright
import time

url = "https://www.ebay.fr/sch/i.html?_nkw=Nintendo+3DS+XL&LH_Complete=1&LH_Sold=1"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        viewport={"width": 1280, "height": 800},
        locale="fr-FR",
    )
    page = context.new_page()
    
    page.goto(url, wait_until="networkidle", timeout=30000)
    time.sleep(3)
    
    # Accepter cookies
    try:
        accept = page.locator("#gdpr-banner-accept")
        if accept.is_visible(timeout=2000):
            accept.click()
            time.sleep(1)
    except:
        pass
    
    # Prendre les items
    items = page.locator(".srp-results li").all()
    print(f"Items trouvés: {len(items)}")
    
    # Analyser les 5 premiers
    for i, item in enumerate(items[:5]):
        print(f"\n=== Item {i+1} ===")
        html = item.inner_html()
        
        # Essayer différents sélecteurs pour le titre
        title_selectors = [".s-item__title", "[class*='title']", "h3", "span[role='heading']"]
        for sel in title_selectors:
            try:
                t = item.locator(sel).first.text_content()
                if t and len(t) > 5:
                    print(f"  Titre ({sel}): {t[:50]}")
                    break
            except:
                pass
        
        # Essayer différents sélecteurs pour le prix
        price_selectors = [".s-item__price", "[class*='price']", ".s-item__detail"]
        for sel in price_selectors:
            try:
                p = item.locator(sel).first.text_content()
                if p and ("EUR" in p or "€" in p):
                    print(f"  Prix ({sel}): {p}")
                    break
            except:
                pass
    
    browser.close()
