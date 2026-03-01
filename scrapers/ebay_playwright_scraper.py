# -*- coding: utf-8 -*-
"""
EbayPlaywrightScraper - Scrape eBay avec Playwright (évite les blocages)
"""
import re
import time
import random
from typing import List, Dict, Optional
from dataclasses import dataclass
from datetime import datetime
import statistics

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import SCRAPING_CONFIG


@dataclass
class EbaySoldItem:
    """Représente un article vendu sur eBay"""
    id: str
    title: str
    sold_price: float
    currency: str
    sold_date: datetime
    condition: str
    url: str
    image_url: str


class EbayPlaywrightScraper:
    """
    Scraper eBay utilisant Playwright pour contourner les protections anti-bot.
    """
    
    def __init__(self, headless: bool = True):
        self.headless = headless
    
    def _parse_price(self, price_text: str) -> float:
        """Parse un texte de prix en float"""
        if not price_text:
            return 0.0
        price_str = re.sub(r'[^\d,\.]', '', price_text)
        if not price_str:
            return 0.0
        if ',' in price_str and '.' in price_str:
            if price_str.rfind(',') > price_str.rfind('.'):
                price_str = price_str.replace('.', '').replace(',', '.')
            else:
                price_str = price_str.replace(',', '')
        elif ',' in price_str:
            price_str = price_str.replace(',', '.')
        try:
            return float(price_str)
        except ValueError:
            return 0.0
    
    def get_sold_history(self, keyword: str, max_results: int = 50) -> List[EbaySoldItem]:
        """Récupère l'historique des ventes avec Playwright OPTIMISÉ"""
        if not PLAYWRIGHT_AVAILABLE:
            print("[!] Playwright non disponible")
            return []
        
        print(f"[*] Recherche eBay Sold (Playwright): '{keyword}'...")
        
        items = []
        keyword_encoded = keyword.replace(" ", "+")
        url = f"https://www.ebay.fr/sch/i.html?_nkw={keyword_encoded}&LH_Complete=1&LH_Sold=1&_sop=13"
        
        with sync_playwright() as p:
            # Browser lancé en mode optimisé
            browser = p.chromium.launch(
                headless=self.headless,
                args=[
                    '--disable-gpu',
                    '--disable-dev-shm-usage',
                    '--no-sandbox',
                    '--disable-setuid-sandbox',
                ]
            )
            
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                viewport={"width": 1280, "height": 800},
                locale="fr-FR",
                java_script_enabled=True,
            )
            
            page = context.new_page()
            
            # BLOQUER LES RESSOURCES INUTILES (images, css, fonts) pour accélérer
            def block_resources(route):
                if route.request.resource_type in ["image", "stylesheet", "font", "media"]:
                    route.abort()
                else:
                    route.continue_()
            
            page.route("**/*", block_resources)
            
            try:
                # domcontentloaded est BEAUCOUP plus rapide que networkidle
                page.goto(url, wait_until="domcontentloaded", timeout=15000)
                
                # Attendre juste que les items soient visibles
                page.wait_for_selector(".srp-results", timeout=5000)
                
                # Extraire les items avec les nouveaux sélecteurs eBay
                item_cards = page.locator('.srp-results li').all()
                
                for card in item_cards[:max_results]:
                    try:
                        # Titre - avec timeout pour éviter blocage
                        title_elem = card.locator("[class*='title']").first
                        title = title_elem.text_content(timeout=2000) if title_elem.count() > 0 else ""
                        if not title or len(title) < 5 or "Shop on eBay" in title:
                            continue
                        # Nettoyer le titre
                        title = title.replace("La page s'ouvre dans une nouvelle fenêtre ou un nouvel onglet", "").strip()
                        
                        # Prix - avec timeout
                        price_elem = card.locator("[class*='price']").first
                        price_text = price_elem.text_content(timeout=2000) if price_elem.count() > 0 else "0"
                        price = self._parse_price(price_text)
                        if price <= 0:
                            continue
                        
                        # URL - avec timeout
                        link_elem = card.locator('a').first
                        item_url = link_elem.get_attribute('href', timeout=2000) if link_elem.count() > 0 else ""
                        
                        # ID
                        item_id = ""
                        if item_url:
                            id_match = re.search(r'/itm/(\d+)', item_url)
                            if id_match:
                                item_id = id_match.group(1)
                        
                        # Image - optionnel, skip si erreur
                        image_url = ""
                        try:
                            img_elem = card.locator('img').first
                            if img_elem.count() > 0:
                                image_url = img_elem.get_attribute('src', timeout=1000) or ""
                        except:
                            pass
                        
                        items.append(EbaySoldItem(
                            id=item_id or f"ebay_{len(items)}",
                            title=title[:100],
                            sold_price=price,
                            currency="EUR",
                            sold_date=datetime.now(),
                            condition="Occasion",
                            url=item_url,
                            image_url=image_url,
                        ))
                        
                    except Exception as e:
                        continue
                
                browser.close()
                
            except Exception as e:
                print(f"[!] Erreur Playwright eBay: {e}")
                browser.close()
        
        print(f"[+] {len(items)} ventes eBay trouvées")
        return items
    
    def calculate_market_price(self, items: List[EbaySoldItem]) -> Dict:
        """Calcule les statistiques de prix du marché"""
        if not items:
            return {"average": 0, "median": 0, "min": 0, "max": 0, "count": 0}
        
        prices = [item.sold_price for item in items]
        
        # Filtrer les outliers (IQR)
        q1 = sorted(prices)[len(prices)//4] if len(prices) >= 4 else min(prices)
        q3 = sorted(prices)[3*len(prices)//4] if len(prices) >= 4 else max(prices)
        iqr = q3 - q1
        filtered_prices = [p for p in prices if q1 - 1.5*iqr <= p <= q3 + 1.5*iqr]
        
        if not filtered_prices:
            filtered_prices = prices
        
        return {
            "average": round(statistics.mean(filtered_prices), 2),
            "median": round(statistics.median(filtered_prices), 2),
            "min": round(min(filtered_prices), 2),
            "max": round(max(filtered_prices), 2),
            "count": len(items),
        }
    
    def get_sell_through_rate(self, keyword: str) -> Dict:
        """Calcule le Sell-Through Rate basé sur le nombre de ventes trouvées"""
        # Récupérer les ventes pour estimer le STR
        items = self.get_sold_history(keyword, max_results=50)
        sold_count = len(items)
        
        if sold_count > 30:
            speed = "🔥 Très rapide"
            str_pct = 70
        elif sold_count > 15:
            speed = "⚡ Rapide" 
            str_pct = 50
        elif sold_count > 5:
            speed = "📊 Normal"
            str_pct = 30
        else:
            speed = "🐌 Lent"
            str_pct = 10
        
        return {
            "sold_count": sold_count,
            "active_count": 0,
            "sell_through_rate": str_pct,
            "speed": speed,
        }
    
    def get_search_url(self, keyword: str) -> str:
        """Génère l'URL de recherche eBay Sold"""
        keyword_encoded = keyword.replace(" ", "+")
        return f"https://www.ebay.fr/sch/i.html?_nkw={keyword_encoded}&LH_Complete=1&LH_Sold=1"


# Test rapide
if __name__ == "__main__":
    scraper = EbayPlaywrightScraper(headless=True)
    items = scraper.get_sold_history("walkman sony", max_results=20)
    
    if items:
        stats = scraper.calculate_market_price(items)
        print(f"\nStats: {stats}")
        print("\nExemples:")
        for item in items[:5]:
            print(f"  - {item.title[:50]}... : {item.sold_price}€")
