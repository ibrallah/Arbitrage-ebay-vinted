# -*- coding: utf-8 -*-
"""
VintedScraper - Récupération des annonces Vinted via l'API mobile simulée
"""
import time
import random
import requests
from typing import List, Dict, Optional
from dataclasses import dataclass
import json

import sys
sys.path.append('..')
from config import VINTED_CONFIG, SCRAPING_CONFIG, SEARCH_CONFIG


@dataclass
class VintedItem:
    """Représente une annonce Vinted"""
    id: int
    title: str
    description: str  # Description de l'annonce pour matching AI
    price: float
    currency: str
    shipping_cost: float
    protection_fee: float
    url: str
    image_url: str
    brand: Optional[str]
    size: Optional[str]
    condition: Optional[str]
    seller_id: int
    seller_name: str
    
    @property
    def total_cost(self) -> float:
        """Coût total d'achat (prix + port + protection)"""
        return self.price + self.shipping_cost + self.protection_fee


class VintedScraper:
    """
    Scraper pour récupérer les annonces Vinted via l'API JSON privée.
    Simule les requêtes de l'app mobile/web pour éviter la détection.
    """
    
    def __init__(self):
        self.session = requests.Session()
        self._load_tokens_from_file()  # Charger les tokens frais si disponibles
        self._setup_session()
        self.last_request_time = 0
    
    def _load_tokens_from_file(self):
        """Charge les tokens depuis tokens.json s'il existe et est plus récent"""
        import os
        tokens_file = os.path.join(os.path.dirname(__file__), "..", "tokens.json")
        
        if os.path.exists(tokens_file):
            try:
                with open(tokens_file, "r") as f:
                    tokens = json.load(f)
                
                if tokens.get("access_token"):
                    VINTED_CONFIG["access_token"] = tokens["access_token"]
                if tokens.get("refresh_token"):
                    VINTED_CONFIG["refresh_token"] = tokens["refresh_token"]
                if tokens.get("datadome"):
                    VINTED_CONFIG["datadome"] = tokens["datadome"]
                
                print(f"[+] Tokens chargés depuis tokens.json")
            except Exception as e:
                print(f"[!] Erreur chargement tokens: {e}")
    
    def _setup_session(self):
        """Configure la session avec les headers nécessaires"""
        # Headers complets imitant un navigateur réel
        self.session.headers.update({
            "User-Agent": VINTED_CONFIG["user_agent"],
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "fr-FR,fr;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept-Encoding": "gzip, deflate, br",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
            "Origin": VINTED_CONFIG["base_url"],
            "Referer": f"{VINTED_CONFIG['base_url']}/catalog?search_text=nintendo",
            "Sec-Ch-Ua": '"Google Chrome";v="143", "Chromium";v="143", "Not_A Brand";v="24"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"Windows"',
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-origin",
            # Header Authorization avec Bearer token
            "Authorization": f"Bearer {VINTED_CONFIG['access_token']}",
        })
        
        # Cookies complets
        cookies = {
            "anon_id": VINTED_CONFIG["anon_id"],
            "access_token_web": VINTED_CONFIG["access_token"],
            "datadome": VINTED_CONFIG["datadome"],
            "anonymous-locale": "fr",
            "domain_selected": "true",
            "_vinted_fr_session": f"f89686ab-1767205112",
            "v_sid": "f89686ab-1767205112",
            "v_uid": "30612475",
            "viewport_size": "295",
            "non_dot_com_www_domain_cookie_set": "1",
        }
        
        for name, value in cookies.items():
            self.session.cookies.set(name, value, domain=".vinted.fr")
    
    def _is_token_expired(self) -> bool:
        """Vérifie si le token JWT est expiré"""
        import base64
        try:
            token = VINTED_CONFIG.get("access_token", "")
            if not token or "." not in token:
                return True
            
            # Décoder le payload JWT
            parts = token.split(".")
            if len(parts) < 2:
                return True
            
            # Ajouter padding si nécessaire
            payload_b64 = parts[1]
            padding = 4 - len(payload_b64) % 4
            if padding != 4:
                payload_b64 += "=" * padding
            
            payload = json.loads(base64.b64decode(payload_b64))
            exp_timestamp = payload.get("exp", 0)
            
            # Expiration avec 5 minutes de marge
            from datetime import datetime
            return datetime.now().timestamp() > (exp_timestamp - 300)
        except Exception as e:
            print(f"[!] Erreur vérification token: {e}")
            return True
    
    def _refresh_token(self) -> bool:
        """Rafraîchit le token d'accès en utilisant le refresh_token"""
        refresh_token = VINTED_CONFIG.get("refresh_token", "")
        if not refresh_token:
            print("[!] Pas de refresh_token configuré")
            return False
        
        print("[*] Tentative de rafraîchissement du token...")
        
        try:
            # Endpoint de refresh Vinted
            url = f"{VINTED_CONFIG['base_url']}/oauth/token"
            
            # Headers pour la requête de refresh
            headers = {
                "User-Agent": VINTED_CONFIG["user_agent"],
                "Accept": "application/json",
                "Content-Type": "application/x-www-form-urlencoded",
                "Origin": VINTED_CONFIG["base_url"],
                "Referer": VINTED_CONFIG["base_url"],
            }
            
            # Payload de refresh
            data = {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": "web",
                "scope": "user",
            }
            
            response = requests.post(url, data=data, headers=headers, timeout=30)
            
            if response.status_code == 200:
                result = response.json()
                new_access_token = result.get("access_token")
                new_refresh_token = result.get("refresh_token")
                
                if new_access_token:
                    # Mettre à jour la config en mémoire
                    VINTED_CONFIG["access_token"] = new_access_token
                    if new_refresh_token:
                        VINTED_CONFIG["refresh_token"] = new_refresh_token
                    
                    # Mettre à jour les headers de session
                    self.session.headers.update({
                        "Authorization": f"Bearer {new_access_token}"
                    })
                    self.session.cookies.set(
                        "access_token_web", 
                        new_access_token, 
                        domain=".vinted.fr"
                    )
                    
                    print("[+] Token rafraîchi avec succès!")
                    
                    # Sauvegarder les nouveaux tokens dans un fichier
                    self._save_tokens(new_access_token, new_refresh_token)
                    
                    return True
                    
            print(f"[!] OAuth refresh échoué ({response.status_code}) - Tentative via Playwright...")
            return self._refresh_with_playwright()
            
        except Exception as e:
            print(f"[!] Erreur refresh token: {e}")
            return self._refresh_with_playwright()
    
    def _refresh_with_playwright(self) -> bool:
        """Utilise Playwright pour rafraîchir les tokens via la session navigateur"""
        try:
            from scrapers.vinted_auth import VintedAuth
            
            print("[*] Lancement de Playwright pour refresh automatique...")
            auth = VintedAuth(headless=True)  # Mode invisible
            tokens = auth.refresh_tokens()
            
            if tokens and tokens.get("access_token"):
                # Mettre à jour la config
                VINTED_CONFIG["access_token"] = tokens["access_token"]
                if tokens.get("refresh_token"):
                    VINTED_CONFIG["refresh_token"] = tokens["refresh_token"]
                if tokens.get("datadome"):
                    VINTED_CONFIG["datadome"] = tokens["datadome"]
                
                # Mettre à jour la session
                self.session.headers.update({
                    "Authorization": f"Bearer {tokens['access_token']}"
                })
                self.session.cookies.set(
                    "access_token_web",
                    tokens["access_token"],
                    domain=".vinted.fr"
                )
                
                print("[+] Token rafraîchi via Playwright!")
                return True
            else:
                print("[!] Playwright n'a pas pu rafraîchir - Session expirée?")
                print("[!] Lance manuellement: python scrapers/vinted_auth.py")
                return False
                
        except ImportError:
            print("[!] Playwright non disponible")
            return False
        except Exception as e:
            print(f"[!] Erreur Playwright: {e}")
            return False
    
    def _save_tokens(self, access_token: str, refresh_token: str = None):
        """Sauvegarde les tokens dans un fichier JSON pour persistance"""
        try:
            import os
            tokens_file = os.path.join(os.path.dirname(__file__), "..", "tokens.json")
            tokens = {
                "access_token": access_token,
                "refresh_token": refresh_token or VINTED_CONFIG.get("refresh_token", ""),
                "datadome": VINTED_CONFIG.get("datadome", ""),
                "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")
            }
            with open(tokens_file, "w") as f:
                json.dump(tokens, f, indent=2)
            print(f"[+] Tokens sauvegardés dans tokens.json")
        except Exception as e:
            print(f"[!] Impossible de sauvegarder les tokens: {e}")
    
    def _random_delay(self):
        """Applique un délai aléatoire entre les requêtes"""
        elapsed = time.time() - self.last_request_time
        min_wait = SCRAPING_CONFIG["min_delay"]
        
        if elapsed < min_wait:
            time.sleep(min_wait - elapsed)
        
        # Délai aléatoire supplémentaire
        delay = random.uniform(
            SCRAPING_CONFIG["min_delay"],
            SCRAPING_CONFIG["max_delay"]
        )
        time.sleep(delay)
        self.last_request_time = time.time()
    
    def _make_request(self, url: str, params: Dict = None) -> Optional[Dict]:
        """Effectue une requête avec gestion des erreurs et retries"""
        for attempt in range(SCRAPING_CONFIG["retry_count"]):
            try:
                self._random_delay()
                
                response = self.session.get(
                    url,
                    params=params,
                    timeout=SCRAPING_CONFIG["timeout"]
                )
                
                # Debug: afficher les premiers caractères de la réponse
                content_preview = response.text[:200] if response.text else "VIDE"
                
                if response.status_code == 200:
                    # Vérifier si c'est du JSON
                    content_type = response.headers.get("Content-Type", "")
                    if "application/json" in content_type:
                        return response.json()
                    elif "<html" in response.text.lower() or "<!doctype" in response.text.lower():
                        print(f"[!] Réponse HTML détectée (blocage DataDome probable)")
                        print(f"[!] Vérifiez que vos cookies sont à jour")
                        return None
                    else:
                        # Essayer de parser en JSON quand même
                        try:
                            return response.json()
                        except json.JSONDecodeError:
                            print(f"[!] Réponse non-JSON: {content_preview}")
                            return None
                elif response.status_code == 401:
                    print(f"[!] Token expiré - Tentative de rafraîchissement automatique...")
                    if self._refresh_token():
                        # Token rafraîchi, réessayer la requête
                        continue
                    else:
                        print(f"[!] Impossible de rafraîchir le token - Mettre à jour manuellement")
                        return None
                elif response.status_code == 403:
                    print(f"[!] Accès refusé - Possible détection bot (DataDome)")
                    return None
                elif response.status_code == 429:
                    print(f"[!] Rate limited - Attente prolongée...")
                    time.sleep(30 + random.uniform(5, 15))
                else:
                    print(f"[!] Erreur HTTP {response.status_code}")
                    
            except requests.exceptions.Timeout:
                print(f"[!] Timeout - Tentative {attempt + 1}/{SCRAPING_CONFIG['retry_count']}")
            except json.JSONDecodeError as e:
                print(f"[!] Erreur JSON: {e}")
            except requests.exceptions.RequestException as e:
                print(f"[!] Erreur requête: {e}")
            
            # Attente exponentielle entre les retries
            time.sleep(2 ** attempt)
        
        return None
    
    def search(self, keyword: str = None, max_results: int = None) -> List[VintedItem]:
        """
        Recherche des annonces sur Vinted AVEC PAGINATION
        
        Args:
            keyword: Mot-clé de recherche (défaut: config)
            max_results: Nombre max de résultats (défaut: config)
            
        Returns:
            Liste d'objets VintedItem
        """
        keyword = keyword or SEARCH_CONFIG["keyword"]
        max_results = max_results or SEARCH_CONFIG["max_results"]
        
        # Vérifier si le token est sur le point d'expirer
        if self._is_token_expired():
            print("[*] Token expiré ou proche expiration - Rafraîchissement proactif...")
            self._refresh_token()
        
        print(f"[*] Recherche Vinted: '{keyword}'...")
        
        # Endpoint de recherche Vinted
        url = f"{VINTED_CONFIG['api_url']}/catalog/items"
        
        items = []
        page = 1
        per_page = 96  # Max par page Vinted
        
        while len(items) < max_results:
            params = {
                "search_text": keyword,
                "order": "newest_first",
                "per_page": per_page,
                "page": page,
            }
            
            # Ajouter catégorie si spécifiée
            if SEARCH_CONFIG.get("category_id"):
                params["catalog_ids"] = SEARCH_CONFIG["category_id"]
            
            data = self._make_request(url, params)
            
            if not data:
                if page == 1:
                    print("[!] Échec de la recherche Vinted")
                break
            
            raw_items = data.get("items", [])
            
            if not raw_items:
                # Plus de résultats disponibles
                break
            
            if page == 1:
                print(f"[+] {len(raw_items)} annonces trouvées (page {page})")
            else:
                print(f"    + {len(raw_items)} annonces (page {page})")
            
            for item_data in raw_items:
                if len(items) >= max_results:
                    break
                try:
                    item = self._parse_item(item_data)
                    if item:
                        items.append(item)
                except Exception as e:
                    continue
            
            # Passer à la page suivante
            page += 1
            
            # Petit délai entre les pages
            if len(items) < max_results and raw_items:
                time.sleep(0.5)
        
        print(f"    → Total: {len(items)} annonces récupérées")
        return items
    
    def _parse_item(self, data: Dict) -> Optional[VintedItem]:
        """Parse les données brutes en VintedItem"""
        try:
            # Extraction du prix - format: {"amount": "68.0", "currency_code": "EUR"}
            price_data = data.get("price", {})
            if isinstance(price_data, dict):
                price = float(price_data.get("amount", 0))
            elif isinstance(price_data, (int, float)):
                price = float(price_data)
            elif isinstance(price_data, str):
                price = float(price_data.replace(",", ".").replace("€", "").strip())
            else:
                price = 0.0
            
            # URL de l'annonce
            item_id = data.get("id")
            item_url = data.get("url") or f"{VINTED_CONFIG['base_url']}/items/{item_id}"
            
            # Image principale
            photos = data.get("photos", []) or data.get("photo", {})
            if isinstance(photos, list) and photos:
                image_url = photos[0].get("url", "") or photos[0].get("full_size_url", "")
            elif isinstance(photos, dict):
                image_url = photos.get("url", "") or photos.get("full_size_url", "")
            else:
                image_url = ""
            
            # Service fee / shipping - peut aussi être un dict
            service_fee_data = data.get("service_fee", 0)
            if isinstance(service_fee_data, dict):
                shipping_cost = float(service_fee_data.get("amount", 0))
            elif isinstance(service_fee_data, (int, float)):
                shipping_cost = float(service_fee_data)
            elif isinstance(service_fee_data, str):
                shipping_cost = float(service_fee_data.replace(",", ".").replace("€", "").strip() or "0")
            else:
                shipping_cost = 0.0
            
            # Info vendeur
            user = data.get("user", {})
            
            # Description de l'annonce
            description = data.get("description", "") or ""
            
            return VintedItem(
                id=item_id,
                title=data.get("title", "Sans titre"),
                description=description,  # Pour matching AI
                price=price,
                currency=data.get("currency", "EUR"),
                shipping_cost=shipping_cost,
                protection_fee=0.70,  # Frais protection Vinted standard
                url=item_url,
                image_url=image_url,
                brand=data.get("brand_title") or data.get("brand", {}).get("title"),
                size=data.get("size_title") or data.get("size", {}).get("title"),
                condition=data.get("status"),
                seller_id=user.get("id", 0),
                seller_name=user.get("login", "Unknown"),
            )
        except Exception as e:
            print(f"[!] Erreur parsing: {e}")
            return None
    
    def get_item_details(self, item_id: int) -> Optional[VintedItem]:
        """Récupère les détails complets d'une annonce"""
        url = f"{VINTED_CONFIG['api_url']}/items/{item_id}"
        
        data = self._make_request(url)
        
        if not data:
            return None
        
        item_data = data.get("item", data)
        return self._parse_item(item_data)


# Test rapide si exécuté directement
if __name__ == "__main__":
    scraper = VintedScraper()
    items = scraper.search("Nintendo 3DS XL", max_results=10)
    
    for item in items:
        print(f"\n{'='*50}")
        print(f"Titre: {item.title}")
        print(f"Prix: {item.price}€")
        print(f"Coût total: {item.total_cost}€")
        print(f"URL: {item.url}")
