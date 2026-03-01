# -*- coding: utf-8 -*-
"""
EbayAnalyzer - Analyse des ventes eBay via l'API Finding (Sold Items)
"""
import requests
from typing import List, Dict, Optional
from dataclasses import dataclass
from datetime import datetime
import statistics

import sys
sys.path.append('..')
from config import EBAY_CONFIG, SEARCH_CONFIG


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
    

class EbayAnalyzer:
    """
    Analyseur pour récupérer l'historique des ventes eBay.
    Utilise l'API Finding avec le filtre SoldItemsOnly.
    """
    
    def __init__(self, app_id: str = None):
        """
        Initialise l'analyseur eBay
        
        Args:
            app_id: eBay App ID (si non fourni, utilise la config)
        """
        self.app_id = app_id or EBAY_CONFIG["app_id"]
        self.base_url = "https://svcs.ebay.com/services/search/FindingService/v1"
        
        if not self.app_id:
            print("[!] ATTENTION: eBay App ID non configuré - Utilisation du mode simulation")
    
    def _build_request_params(self, keyword: str, page: int = 1, entries_per_page: int = 50) -> Dict:
        """Construit les paramètres de requête pour l'API Finding"""
        return {
            "OPERATION-NAME": "findCompletedItems",
            "SERVICE-VERSION": "1.13.0",
            "SECURITY-APPNAME": self.app_id,
            "RESPONSE-DATA-FORMAT": "JSON",
            "REST-PAYLOAD": "",
            "keywords": keyword,
            "itemFilter(0).name": "SoldItemsOnly",
            "itemFilter(0).value": "true",
            "itemFilter(1).name": "ListingType",
            "itemFilter(1).value(0)": "FixedPrice",
            "itemFilter(1).value(1)": "AuctionWithBIN",
            "itemFilter(1).value(2)": "Auction",
            "sortOrder": "EndTimeSoonest",
            "paginationInput.entriesPerPage": entries_per_page,
            "paginationInput.pageNumber": page,
            # Focus sur eBay France et Europe
            "GLOBAL-ID": "EBAY-FR",
        }
    
    def get_sold_history(self, keyword: str = None, max_results: int = 50) -> List[EbaySoldItem]:
        """
        Récupère l'historique des ventes pour un mot-clé
        
        Args:
            keyword: Mot-clé de recherche
            max_results: Nombre max de résultats
            
        Returns:
            Liste d'articles vendus
        """
        keyword = keyword or SEARCH_CONFIG["keyword"]
        
        print(f"[*] Recherche eBay Sold: '{keyword}'...")
        
        # Si pas d'App ID, utiliser le mode simulation
        if not self.app_id:
            return self._get_simulated_data(keyword)
        
        params = self._build_request_params(keyword, entries_per_page=min(max_results, 100))
        
        try:
            response = requests.get(self.base_url, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()
            
            return self._parse_response(data)
            
        except requests.exceptions.RequestException as e:
            print(f"[!] Erreur API eBay: {e}")
            return []
    
    def _parse_response(self, data: Dict) -> List[EbaySoldItem]:
        """Parse la réponse JSON de l'API eBay"""
        items = []
        
        try:
            response = data.get("findCompletedItemsResponse", [{}])[0]
            search_result = response.get("searchResult", [{}])[0]
            raw_items = search_result.get("item", [])
            
            print(f"[+] {len(raw_items)} ventes eBay trouvées")
            
            for item_data in raw_items:
                try:
                    # Prix de vente
                    selling_status = item_data.get("sellingStatus", [{}])[0]
                    price_data = selling_status.get("convertedCurrentPrice", [{}])[0]
                    sold_price = float(price_data.get("__value__", 0))
                    currency = price_data.get("@currencyId", "EUR")
                    
                    # Date de vente
                    end_time = item_data.get("listingInfo", [{}])[0].get("endTime", [""])[0]
                    try:
                        sold_date = datetime.fromisoformat(end_time.replace("Z", "+00:00"))
                    except:
                        sold_date = datetime.now()
                    
                    # Condition
                    condition = item_data.get("condition", [{}])[0].get("conditionDisplayName", ["Unknown"])[0]
                    
                    # URL et image
                    url = item_data.get("viewItemURL", [""])[0]
                    image_url = item_data.get("galleryURL", [""])[0]
                    
                    items.append(EbaySoldItem(
                        id=item_data.get("itemId", [""])[0],
                        title=item_data.get("title", ["Sans titre"])[0],
                        sold_price=sold_price,
                        currency=currency,
                        sold_date=sold_date,
                        condition=condition,
                        url=url,
                        image_url=image_url,
                    ))
                except Exception as e:
                    continue
                    
        except Exception as e:
            print(f"[!] Erreur parsing eBay: {e}")
        
        return items
    
    def _get_simulated_data(self, keyword: str) -> List[EbaySoldItem]:
        """
        Données simulées pour tester sans API key.
        Basées sur des recherches réelles de Nintendo 3DS XL.
        """
        print("[*] Mode simulation eBay (pas d'API key)")
        
        # Prix moyens observés pour Nintendo 3DS XL sur eBay FR
        simulated_items = [
            EbaySoldItem(
                id="sim_001", title="Nintendo 3DS XL Bleu + Chargeur",
                sold_price=95.00, currency="EUR",
                sold_date=datetime.now(), condition="Occasion",
                url="https://www.ebay.fr/sch/i.html?_nkw=nintendo+3ds+xl&LH_Complete=1&LH_Sold=1",
                image_url=""
            ),
            EbaySoldItem(
                id="sim_002", title="Console Nintendo 3DS XL Rouge",
                sold_price=89.99, currency="EUR",
                sold_date=datetime.now(), condition="Occasion",
                url="https://www.ebay.fr/sch/i.html?_nkw=nintendo+3ds+xl&LH_Complete=1&LH_Sold=1",
                image_url=""
            ),
            EbaySoldItem(
                id="sim_003", title="Nintendo 3DS XL Noir + 3 Jeux",
                sold_price=120.00, currency="EUR",
                sold_date=datetime.now(), condition="Occasion",
                url="https://www.ebay.fr/sch/i.html?_nkw=nintendo+3ds+xl&LH_Complete=1&LH_Sold=1",
                image_url=""
            ),
            EbaySoldItem(
                id="sim_004", title="3DS XL Console Seule",
                sold_price=75.00, currency="EUR",
                sold_date=datetime.now(), condition="Occasion - Acceptable",
                url="https://www.ebay.fr/sch/i.html?_nkw=nintendo+3ds+xl&LH_Complete=1&LH_Sold=1",
                image_url=""
            ),
            EbaySoldItem(
                id="sim_005", title="Nintendo 3DS XL Edition Limitée Zelda",
                sold_price=180.00, currency="EUR",
                sold_date=datetime.now(), condition="Très bon état",
                url="https://www.ebay.fr/sch/i.html?_nkw=nintendo+3ds+xl&LH_Complete=1&LH_Sold=1",
                image_url=""
            ),
        ]
        
        print(f"[+] {len(simulated_items)} ventes simulées générées")
        return simulated_items
    
    def calculate_market_price(self, items: List[EbaySoldItem]) -> Dict:
        """
        Calcule les statistiques de prix du marché
        
        Returns:
            Dict avec average, median, min, max prices
        """
        if not items:
            return {"average": 0, "median": 0, "min": 0, "max": 0, "count": 0}
        
        prices = [item.sold_price for item in items]
        
        return {
            "average": round(statistics.mean(prices), 2),
            "median": round(statistics.median(prices), 2),
            "min": round(min(prices), 2),
            "max": round(max(prices), 2),
            "count": len(prices),
        }
    
    def get_search_url(self, keyword: str) -> str:
        """Génère l'URL de recherche eBay Sold pour vérification manuelle"""
        keyword_encoded = keyword.replace(" ", "+")
        return f"https://www.ebay.fr/sch/i.html?_nkw={keyword_encoded}&LH_Complete=1&LH_Sold=1"


# Test rapide si exécuté directement
if __name__ == "__main__":
    analyzer = EbayAnalyzer()
    items = analyzer.get_sold_history("Nintendo 3DS XL")
    
    stats = analyzer.calculate_market_price(items)
    print(f"\n{'='*50}")
    print(f"Statistiques marché eBay:")
    print(f"  Prix moyen: {stats['average']}€")
    print(f"  Prix médian: {stats['median']}€")
    print(f"  Min-Max: {stats['min']}€ - {stats['max']}€")
    print(f"  Nombre de ventes: {stats['count']}")
