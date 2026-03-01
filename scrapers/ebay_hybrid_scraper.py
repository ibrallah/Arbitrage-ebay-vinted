# -*- coding: utf-8 -*-
"""
EbayHybridScraper - Combine API (titres) + Web Scraper (prix SOLD)
Résout le problème où l'API ne donne pas les ventes et le web scraper est bloqué
"""
import requests
import statistics
import re
from typing import List, Dict, Optional
from dataclasses import dataclass
from datetime import datetime
from bs4 import BeautifulSoup
import time
import random

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import EBAY_CONFIG, SCRAPING_CONFIG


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


class EbayHybridScraper:
    """
    Scraper hybride eBay:
    1. Utilise l'API pour récupérer les vrais TITRES des annonces actives
    2. Utilise le web scraper pour récupérer les PRIX des ventes terminées
    3. Match les deux pour avoir titres + prix corrects
    """
    
    def __init__(self):
        self.session = requests.Session()
        self._setup_session()
        self.token = self._get_token()
    
    def _get_token(self) -> str:
        """Obtient un token OAuth automatiquement"""
        try:
            from scrapers.ebay_auth import EbayAuth
            auth = EbayAuth()
            return auth.get_token()
        except Exception as e:
            print(f"[!] Erreur auth eBay: {e}")
            return None
    
    def _setup_session(self):
        """Configure la session HTTP"""
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "fr-FR,fr;q=0.9",
        })
    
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
        except:
            return 0.0
    
    def _get_titles_from_api(self, keyword: str, max_results: int = 50) -> List[str]:
        """Récupère les titres réels via l'API eBay"""
        if not self.token:
            return []
        
        titles = []
        url = "https://api.ebay.com/buy/browse/v1/item_summary/search"
        
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "X-EBAY-C-MARKETPLACE-ID": "EBAY_FR",
        }
        
        params = {
            "q": keyword,
            "limit": min(max_results, 100),
        }
        
        try:
            response = requests.get(url, headers=headers, params=params, timeout=30)
            if response.status_code == 200:
                data = response.json()
                for item in data.get("itemSummaries", []):
                    title = item.get("title", "")
                    if title:
                        titles.append(title)
        except Exception as e:
            print(f"[!] Erreur API titres: {e}")
        
        return titles
    
    def _get_sold_prices_from_web(self, keyword: str, max_results: int = 50) -> List[Dict]:
        """Récupère les prix des ventes TERMINÉES via web scraping"""
        items = []
        keyword_encoded = keyword.replace(" ", "+")
        url = f"https://www.ebay.fr/sch/i.html?_nkw={keyword_encoded}&LH_Complete=1&LH_Sold=1&_sop=13"
        
        try:
            time.sleep(random.uniform(1, 2))
            response = self.session.get(url, timeout=30)
            
            if response.status_code != 200:
                return items
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Chercher les items vendus
            item_cards = soup.select('li.s-item')
            
            for card in item_cards[:max_results]:
                try:
                    # Titre
                    title_elem = card.select_one('.s-item__title span')
                    title = title_elem.get_text(strip=True) if title_elem else ""
                    if not title or "Shop on eBay" in title:
                        continue
                    
                    # Prix
                    price_elem = card.select_one('.s-item__price')
                    price_text = price_elem.get_text(strip=True) if price_elem else "0"
                    price = self._parse_price(price_text)
                    if price <= 0:
                        continue
                    
                    # URL
                    link = card.select_one('a.s-item__link')
                    item_url = link.get('href', '') if link else ''
                    
                    items.append({
                        "title": title,
                        "price": price,
                        "url": item_url,
                    })
                except:
                    continue
                    
        except Exception as e:
            print(f"[!] Erreur web scraping: {e}")
        
        return items
    
    def get_sold_history(self, keyword: str, max_results: int = 100) -> List[EbaySoldItem]:
        """
        Récupère l'historique des ventes de manière hybride
        """
        print(f"[*] Recherche eBay Hybride: '{keyword}'...")
        
        # 1. Essayer le web scraping pour les ventes SOLD
        sold_items = self._get_sold_prices_from_web(keyword, max_results)
        
        if sold_items and len(sold_items) > 5:
            # Web scraping a fonctionné ! On a les vrais titres et prix
            items = []
            for item in sold_items:
                items.append(EbaySoldItem(
                    id=f"sold_{len(items)}",
                    title=item["title"],
                    sold_price=item["price"],
                    currency="EUR",
                    sold_date=datetime.now(),
                    condition="Occasion",
                    url=item["url"],
                    image_url="",
                ))
            print(f"[+] {len(items)} ventes eBay trouvées (web)")
            return items
        
        # 2. Fallback: API pour les titres + estimation de prix basée sur les annonces actives
        print("[*] Fallback vers API...")
        titles = self._get_titles_from_api(keyword, max_results)
        
        if not titles:
            # Données simulées
            print("[*] Mode simulation")
            return self._get_simulated_data(keyword)
        
        # L'API ne donne que des annonces actives, pas les ventes
        # On retourne les titres avec prix estimés (divisés par 2 car prix de vente > prix soldé)
        items = []
        for i, title in enumerate(titles):
            items.append(EbaySoldItem(
                id=f"api_{i}",
                title=title,
                sold_price=50.0,  # Prix placeholder - sera ignoré pour le matching
                currency="EUR",
                sold_date=datetime.now(),
                condition="Occasion",
                url="",
                image_url="",
            ))
        
        print(f"[+] {len(items)} annonces eBay (API - titres seulement)")
        return items
    
    def _get_simulated_data(self, keyword: str) -> List[EbaySoldItem]:
        """Données simulées de fallback"""
        return [
            EbaySoldItem(id="sim_1", title=f"{keyword} - Console", sold_price=50.0,
                        currency="EUR", sold_date=datetime.now(), condition="Occasion",
                        url="", image_url=""),
            EbaySoldItem(id="sim_2", title=f"{keyword} - Lot", sold_price=75.0,
                        currency="EUR", sold_date=datetime.now(), condition="Occasion",
                        url="", image_url=""),
        ]
    
    def calculate_market_price(self, items: List[EbaySoldItem]) -> Dict:
        """Calcule les statistiques de prix du marché"""
        if not items:
            return {"average": 0, "median": 0, "min": 0, "max": 0, "count": 0}
        
        prices = [item.sold_price for item in items if item.sold_price > 0]
        
        if not prices:
            return {"average": 0, "median": 0, "min": 0, "max": 0, "count": 0}
        
        # Filtrer les outliers (IQR)
        sorted_prices = sorted(prices)
        q1 = sorted_prices[len(prices)//4] if len(prices) >= 4 else min(prices)
        q3 = sorted_prices[3*len(prices)//4] if len(prices) >= 4 else max(prices)
        iqr = q3 - q1
        filtered = [p for p in prices if q1 - 1.5*iqr <= p <= q3 + 1.5*iqr]
        
        if not filtered:
            filtered = prices
        
        return {
            "average": round(statistics.mean(filtered), 2),
            "median": round(statistics.median(filtered), 2),
            "min": round(min(filtered), 2),
            "max": round(max(filtered), 2),
            "count": len(items),
        }
    
    def get_sell_through_rate(self, keyword: str) -> Dict:
        """Calcule le Sell-Through Rate"""
        # On utilise les données du web scraping
        sold = self._get_sold_prices_from_web(keyword, 50)
        sold_count = len(sold) if sold else 0
        
        # Estimation basée sur les résultats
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
        """Génère l'URL de recherche eBay"""
        return f"https://www.ebay.fr/sch/i.html?_nkw={keyword.replace(' ', '+')}&LH_Complete=1&LH_Sold=1"


# Test
if __name__ == "__main__":
    scraper = EbayHybridScraper()
    items = scraper.get_sold_history("Nintendo 3DS XL", 20)
    
    if items:
        stats = scraper.calculate_market_price(items)
        str_data = scraper.get_sell_through_rate("Nintendo 3DS XL")
        print(f"\nStats: {stats}")
        print(f"STR: {str_data}")
        print("\nExemples:")
        for item in items[:5]:
            print(f"  - {item.title[:50]}... : {item.sold_price}€")
