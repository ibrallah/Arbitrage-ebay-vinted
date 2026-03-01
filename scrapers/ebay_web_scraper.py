# -*- coding: utf-8 -*-
"""
EbayWebScraper - Scrape les ventes eBay directement depuis le site web
Alternative à l'API officielle - utilise BeautifulSoup
"""
import re
import time
import random
import requests
from typing import List, Dict, Optional
from dataclasses import dataclass
from datetime import datetime
import statistics

try:
    from bs4 import BeautifulSoup
except ImportError:
    print("[!] BeautifulSoup non installé. Run: pip install beautifulsoup4")
    BeautifulSoup = None

import sys
sys.path.append('..')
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


class EbayWebScraper:
    """
    Scraper web pour récupérer l'historique des ventes eBay.
    Utilise la page de recherche avec filtre "Sold Items".
    """
    
    def __init__(self):
        self.session = requests.Session()
        self._setup_session()
        self.last_request_time = 0
    
    def _setup_session(self):
        """Configure la session avec les headers de navigateur complets"""
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "fr-FR,fr;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept-Encoding": "gzip, deflate, br",
            "Cache-Control": "max-age=0",
            "Connection": "keep-alive",
            "Sec-Ch-Ua": '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"Windows"',
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1",
            "Referer": "https://www.ebay.fr/",
        })
        
        # Cookies pour simuler une visite normale
        self.session.cookies.set("ebay", "%5Ejs%3D1%5Esbf%3D%23000000", domain=".ebay.fr")
        self.session.cookies.set("nonsession", "CgAAJgBnW4xwNGU3MDAxMGExZWMwMDY1MjQ2ODE4OGZmZmZlMTcxAMoAsWXJeTZmMzU0NWJjMTk0MGEwZTkyZWM5Zjlk", domain=".ebay.fr")
    
    def _random_delay(self):
        """Délai aléatoire pour éviter le blocage"""
        delay = random.uniform(
            SCRAPING_CONFIG["min_delay"],
            SCRAPING_CONFIG["max_delay"]
        )
        time.sleep(delay)
    
    def _build_search_url(self, keyword: str, page: int = 1) -> str:
        """Construit l'URL de recherche eBay Sold Items"""
        keyword_encoded = keyword.replace(" ", "+")
        # LH_Complete=1 = Ventes terminées, LH_Sold=1 = Vendu uniquement
        url = f"https://www.ebay.fr/sch/i.html?_nkw={keyword_encoded}&LH_Complete=1&LH_Sold=1&_sop=13"
        if page > 1:
            url += f"&_pgn={page}"
        return url
    
    def get_sold_history(self, keyword: str, max_results: int = 50) -> List[EbaySoldItem]:
        """
        Récupère l'historique des ventes pour un mot-clé avec pagination
        
        Args:
            keyword: Mot-clé de recherche
            max_results: Nombre max de résultats (pagination automatique)
            
        Returns:
            Liste d'articles vendus
        """
        print(f"[*] Recherche eBay Sold (web): '{keyword}'...")
        
        if not BeautifulSoup:
            print("[!] BeautifulSoup requis. Utilisation du mode simulation.")
            return self._get_simulated_data(keyword)
        
        all_items = []
        items_per_page = 60  # eBay affiche ~60 items par page
        pages_needed = (max_results // items_per_page) + 1
        
        for page in range(1, min(pages_needed + 1, 5)):  # Max 5 pages (300 items)
            self._random_delay()
            
            url = self._build_search_url(keyword, page)
            
            try:
                response = self.session.get(url, timeout=SCRAPING_CONFIG["timeout"])
                response.raise_for_status()
                
                items = self._parse_with_beautifulsoup(response.text, items_per_page)
                
                if not items:
                    items = self._parse_with_regex(response.text, items_per_page)
                
                if not items:
                    break  # Plus de résultats
                
                all_items.extend(items)
                
                if len(all_items) >= max_results:
                    break
                    
            except requests.exceptions.RequestException as e:
                print(f"[!] Erreur page {page}: {e}")
                break
        
        # Tronquer aux max_results demandés
        all_items = all_items[:max_results]
        print(f"[+] {len(all_items)} ventes eBay trouvées")
        return all_items
    
    def _parse_with_beautifulsoup(self, html: str, max_results: int) -> List[EbaySoldItem]:
        """Parse avec BeautifulSoup"""
        items = []
        soup = BeautifulSoup(html, 'html.parser')
        
        # Chercher les conteneurs d'items avec différents sélecteurs
        item_containers = (
            soup.select('li.s-item') or
            soup.select('div[data-view="mi:1686|iid"]') or
            soup.select('.srp-river-results li') or
            soup.select('[data-testid="listing-card"]')
        )
        
        # Si aucun trouvé, chercher dans le JSON embarqué
        if not item_containers:
            items = self._parse_json_data(html, max_results)
            if items:
                return items
        
        for container in item_containers[:max_results]:
            try:
                # Titre
                title_elem = (
                    container.select_one('.s-item__title span') or
                    container.select_one('[data-testid="listing-title"]') or
                    container.select_one('h3') or
                    container.select_one('.item-title')
                )
                if not title_elem:
                    continue
                title = title_elem.get_text(strip=True)
                if not title or "Shop on eBay" in title:
                    continue
                
                # Prix
                price_elem = (
                    container.select_one('.s-item__price') or
                    container.select_one('[data-testid="item-price"]') or
                    container.select_one('.item-price')
                )
                if not price_elem:
                    continue
                price_text = price_elem.get_text(strip=True)
                price = self._parse_price(price_text)
                if price <= 0:
                    continue
                
                # Lien
                link_elem = (
                    container.select_one('a.s-item__link') or
                    container.select_one('a[href*="/itm/"]')
                )
                url = link_elem.get('href', '') if link_elem else ''
                
                # ID
                item_id = ""
                if url:
                    id_match = re.search(r'/itm/(\d+)', url)
                    if id_match:
                        item_id = id_match.group(1)
                
                # Image
                img_elem = container.select_one('img')
                image_url = img_elem.get('src', '') if img_elem else ''
                
                items.append(EbaySoldItem(
                    id=item_id or f"ebay_{len(items)}",
                    title=title,
                    sold_price=price,
                    currency="EUR",
                    sold_date=datetime.now(),
                    condition="Occasion",
                    url=url,
                    image_url=image_url,
                ))
                
            except Exception as e:
                continue
        
        return items
    
    def _parse_json_data(self, html: str, max_results: int) -> List[EbaySoldItem]:
        """Extrait les données du JSON embarqué dans la page"""
        items = []
        
        # eBay embarque souvent les données en JSON
        json_pattern = r'<script[^>]*>\s*window\.__PRELOADED_STATE__\s*=\s*({.*?})\s*;?\s*</script>'
        match = re.search(json_pattern, html, re.DOTALL)
        
        if not match:
            # Essayer un autre pattern
            json_pattern = r'"itemSummaries"\s*:\s*\[(.*?)\]'
            match = re.search(json_pattern, html, re.DOTALL)
        
        if match:
            try:
                import json
                # On essaie de parser des morceaux
                text = match.group(1) if len(match.groups()) > 0 else match.group(0)
                # Chercher les items avec prix
                price_matches = re.findall(
                    r'"title"\s*:\s*"([^"]+)".*?"price"\s*:\s*\{[^}]*"value"\s*:\s*"?([0-9.,]+)"?', 
                    text, re.DOTALL
                )
                
                for title, price_str in price_matches[:max_results]:
                    price = self._parse_price(price_str)
                    if price > 0 and len(title) > 5:
                        items.append(EbaySoldItem(
                            id=f"ebay_{len(items)}",
                            title=title,
                            sold_price=price,
                            currency="EUR",
                            sold_date=datetime.now(),
                            condition="Occasion",
                            url="",
                            image_url="",
                        ))
            except:
                pass
        
        return items
    
    def _parse_with_regex(self, html: str, max_results: int) -> List[EbaySoldItem]:
        """Fallback: extraction par regex des prix EUR"""
        items = []
        
        # Pattern pour trouver titre + prix proches
        # Chercher les patterns prix en EUR
        price_pattern = r'([0-9]+[,\.][0-9]{2})\s*(?:EUR|€)'
        prices = re.findall(price_pattern, html)
        
        # Chercher les titres (texte entre balises avec certain pattern)
        title_pattern = r'(?:title|alt)="([^"]{10,80}(?:3DS|Nintendo|Console)[^"]{0,50})"'
        titles = re.findall(title_pattern, html, re.IGNORECASE)
        
        # Combiner (approximatif)
        for i, price_str in enumerate(prices[:max_results]):
            price = self._parse_price(price_str)
            if price > 0:
                title = titles[i] if i < len(titles) else f"Article eBay #{i+1}"
                items.append(EbaySoldItem(
                    id=f"ebay_{i}",
                    title=title,
                    sold_price=price,
                    currency="EUR",
                    sold_date=datetime.now(),
                    condition="Occasion",
                    url="",
                    image_url="",
                ))
        
        return items
    
    def _parse_price(self, price_text: str) -> float:
        """Parse un texte de prix en float"""
        if not price_text:
            return 0.0
        
        # Nettoyer
        price_str = re.sub(r'[^\d,\.]', '', price_text)
        
        if not price_str:
            return 0.0
        
        # Gérer format français (1.234,56) et anglais (1,234.56)
        if ',' in price_str and '.' in price_str:
            # Format avec les deux séparateurs
            if price_str.rfind(',') > price_str.rfind('.'):
                # Format français: 1.234,56
                price_str = price_str.replace('.', '').replace(',', '.')
            else:
                # Format anglais: 1,234.56
                price_str = price_str.replace(',', '')
        elif ',' in price_str:
            # Virgule comme séparateur décimal (français)
            price_str = price_str.replace(',', '.')
        
        try:
            return float(price_str)
        except ValueError:
            return 0.0
    
    def _get_simulated_data(self, keyword: str) -> List[EbaySoldItem]:
        """Données simulées de fallback"""
        print("[*] Mode simulation eBay")
        return [
            EbaySoldItem(id="sim_1", title=f"{keyword} - Console", sold_price=95.0,
                        currency="EUR", sold_date=datetime.now(), condition="Occasion",
                        url=self.get_search_url(keyword), image_url=""),
            EbaySoldItem(id="sim_2", title=f"{keyword} + Chargeur", sold_price=105.0,
                        currency="EUR", sold_date=datetime.now(), condition="Occasion",
                        url=self.get_search_url(keyword), image_url=""),
            EbaySoldItem(id="sim_3", title=f"{keyword} TBE", sold_price=120.0,
                        currency="EUR", sold_date=datetime.now(), condition="Très bon état",
                        url=self.get_search_url(keyword), image_url=""),
        ]
    
    def calculate_market_price(self, items: List[EbaySoldItem]) -> Dict:
        """Calcule les statistiques de prix du marché avec Sell-Through Rate"""
        if not items:
            return {"average": 0, "median": 0, "min": 0, "max": 0, "count": 0, "sell_through_rate": "N/A"}
        
        prices = [item.sold_price for item in items]
        
        # Filtrer les outliers (exclure les prix extrêmes)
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
            "filtered_count": len(filtered_prices),
        }
    
    def get_sell_through_rate(self, keyword: str) -> Dict:
        """
        Calcule le Sell-Through Rate en comparant ventes vs actives
        STR = Vendus / (Vendus + Actifs) × 100
        
        Returns:
            Dict avec sold_count, active_count, sell_through_rate, speed
        """
        print(f"[*] Calcul du Sell-Through Rate pour '{keyword}'...")
        
        # 1. Compter les annonces vendues
        sold_url = self._build_search_url(keyword)
        sold_count = 0
        
        try:
            self._random_delay()
            response = self.session.get(sold_url, timeout=SCRAPING_CONFIG["timeout"])
            
            # Chercher le nombre total de résultats
            count_match = re.search(r'([0-9\s,\.]+)\s*(?:résultats?|results?)', response.text, re.I)
            if count_match:
                sold_count = int(re.sub(r'[^\d]', '', count_match.group(1)))
        except:
            pass
        
        # 2. Compter les annonces actives (sans filtre Sold)
        active_url = f"https://www.ebay.fr/sch/i.html?_nkw={keyword.replace(' ', '+')}&_sop=12"
        active_count = 0
        
        try:
            self._random_delay()
            response = self.session.get(active_url, timeout=SCRAPING_CONFIG["timeout"])
            
            count_match = re.search(r'([0-9\s,\.]+)\s*(?:résultats?|results?)', response.text, re.I)
            if count_match:
                active_count = int(re.sub(r'[^\d]', '', count_match.group(1)))
        except:
            pass
        
        # 3. Calculer le STR
        if sold_count + active_count > 0:
            str_value = (sold_count / (sold_count + active_count)) * 100
        else:
            str_value = 0
        
        # 4. Interpréter la vitesse de vente
        if str_value >= 60:
            speed = "🔥 Très rapide"
        elif str_value >= 40:
            speed = "⚡ Rapide"
        elif str_value >= 20:
            speed = "📊 Normal"
        else:
            speed = "🐌 Lent"
        
        result = {
            "sold_count": sold_count,
            "active_count": active_count,
            "sell_through_rate": round(str_value, 1),
            "speed": speed,
        }
        
        print(f"    → STR: {result['sell_through_rate']}% ({result['speed']})")
        return result
    
    def get_search_url(self, keyword: str) -> str:
        """Génère l'URL de recherche eBay Sold pour vérification manuelle"""
        keyword_encoded = keyword.replace(" ", "+")
        return f"https://www.ebay.fr/sch/i.html?_nkw={keyword_encoded}&LH_Complete=1&LH_Sold=1"


# Test rapide
if __name__ == "__main__":
    scraper = EbayWebScraper()
    items = scraper.get_sold_history("Nintendo 3DS XL", max_results=15)
    
    if items:
        stats = scraper.calculate_market_price(items)
        print(f"\nStatistiques marché eBay:")
        print(f"  Prix moyen: {stats['average']}€")
        print(f"  Prix médian: {stats['median']}€")
        print(f"  Min-Max: {stats['min']}€ - {stats['max']}€")
        print(f"  Ventes: {stats['count']}")
        
        print(f"\nExemples de ventes:")
        for item in items[:5]:
            print(f"  - {item.title[:50]}... : {item.sold_price}€")
