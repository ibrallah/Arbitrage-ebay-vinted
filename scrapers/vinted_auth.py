# -*- coding: utf-8 -*-
"""
VintedAuth - Authentification automatique Vinted via Playwright
Permet de récupérer les tokens de session automatiquement
"""
import json
import os
import time
from pathlib import Path
from typing import Optional, Dict
from datetime import datetime

try:
    from playwright.sync_api import sync_playwright, Browser, Page
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    print("[!] Playwright non installé. Run: pip install playwright && playwright install chromium")


class VintedAuth:
    """
    Gestionnaire d'authentification Vinted via Playwright.
    Lance un navigateur pour se connecter et récupère les tokens.
    """
    
    def __init__(self, headless: bool = False):
        """
        Initialise l'authentificateur
        
        Args:
            headless: True pour navigateur invisible (défaut: False pour debug)
        """
        self.headless = headless
        self.storage_path = Path(__file__).parent.parent / "vinted_session.json"
        self.tokens_path = Path(__file__).parent.parent / "tokens.json"
    
    def login_and_get_tokens(self, email: str = None, wait_for_manual_login: bool = True) -> Optional[Dict]:
        """
        Lance le navigateur, attend la connexion et récupère les tokens
        
        Args:
            email: Email pour pré-remplir (optionnel)
            wait_for_manual_login: Si True, attend que l'utilisateur se connecte manuellement
            
        Returns:
            Dict avec access_token, refresh_token, datadome ou None si échec
        """
        if not PLAYWRIGHT_AVAILABLE:
            print("[!] Playwright non disponible")
            return None
        
        print("[*] Lancement du navigateur pour authentification Vinted...")
        
        with sync_playwright() as p:
            # Lancer le navigateur
            browser = p.chromium.launch(
                headless=self.headless,
                args=['--disable-blink-features=AutomationControlled']
            )
            
            # Créer un contexte avec un user agent réaliste
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                viewport={"width": 1280, "height": 720},
                locale="fr-FR",
            )
            
            # Charger la session précédente si elle existe
            if self.storage_path.exists():
                try:
                    context.storage_state(path=str(self.storage_path))
                    print("[*] Session précédente chargée")
                except:
                    pass
            
            page = context.new_page()
            
            try:
                # Aller sur Vinted
                print("[*] Navigation vers Vinted...")
                page.goto("https://www.vinted.fr", wait_until="networkidle")
                
                # Accepter les cookies si demandé
                try:
                    accept_btn = page.locator('[data-testid="gdpr-banner-accept"]')
                    if accept_btn.is_visible(timeout=3000):
                        accept_btn.click()
                        print("[+] Cookies acceptés")
                except:
                    pass
                
                # Vérifier si déjà connecté
                if self._is_logged_in(page):
                    print("[+] Déjà connecté!")
                else:
                    if wait_for_manual_login:
                        print("\n" + "="*60)
                        print("👉 CONNECTE-TOI MANUELLEMENT DANS LE NAVIGATEUR")
                        print("   Le script attendra que tu sois connecté...")
                        print("="*60 + "\n")
                        
                        # Cliquer sur le bouton de connexion
                        try:
                            login_btn = page.locator('[data-testid="header--login-button"]')
                            if login_btn.is_visible(timeout=3000):
                                login_btn.click()
                                time.sleep(2)
                        except:
                            pass
                        
                        # Attendre que l'utilisateur soit connecté (max 5 min)
                        max_wait = 300  # 5 minutes
                        start_time = time.time()
                        
                        while time.time() - start_time < max_wait:
                            if self._is_logged_in(page):
                                print("[+] Connexion détectée!")
                                break
                            time.sleep(2)
                        else:
                            print("[!] Timeout - Connexion non détectée")
                            browser.close()
                            return None
                
                # Récupérer les cookies
                print("[*] Extraction des tokens...")
                time.sleep(2)  # Attendre que tous les cookies soient définis
                
                cookies = context.cookies()
                tokens = self._extract_tokens(cookies)
                
                if tokens:
                    # Sauvegarder la session pour réutilisation
                    context.storage_state(path=str(self.storage_path))
                    print(f"[+] Session sauvegardée dans {self.storage_path}")
                    
                    # Sauvegarder les tokens
                    self._save_tokens(tokens)
                    
                    browser.close()
                    return tokens
                else:
                    print("[!] Impossible d'extraire les tokens")
                    browser.close()
                    return None
                    
            except Exception as e:
                print(f"[!] Erreur: {e}")
                browser.close()
                return None
    
    def _is_logged_in(self, page: 'Page') -> bool:
        """Vérifie si l'utilisateur est connecté en cherchant le cookie access_token"""
        try:
            # Méthode 1: Chercher le cookie access_token_web
            context = page.context
            cookies = context.cookies()
            for cookie in cookies:
                if cookie.get("name") == "access_token_web" and cookie.get("value"):
                    return True
            
            # Méthode 2: Chercher des éléments UI qui indiquent une connexion
            user_indicators = [
                '[data-testid="header--user-menu-button"]',
                '[data-testid="user-menu"]',
                'a[href*="/member/"]',
                '.c-avatar',  # Avatar utilisateur
            ]
            
            for selector in user_indicators:
                try:
                    if page.locator(selector).is_visible(timeout=500):
                        return True
                except:
                    continue
            
            return False
        except Exception as e:
            print(f"[!] Erreur détection login: {e}")
            return False
    
    def _extract_tokens(self, cookies: list) -> Optional[Dict]:
        """Extrait les tokens des cookies"""
        tokens = {}
        
        for cookie in cookies:
            name = cookie.get("name", "")
            value = cookie.get("value", "")
            
            if name == "access_token_web":
                tokens["access_token"] = value
            elif name == "refresh_token_web":
                tokens["refresh_token"] = value
            elif name == "datadome":
                tokens["datadome"] = value
            elif name == "anon_id":
                tokens["anon_id"] = value
        
        if tokens.get("access_token"):
            tokens["extracted_at"] = datetime.now().isoformat()
            return tokens
        
        return None
    
    def _save_tokens(self, tokens: Dict):
        """Sauvegarde les tokens dans un fichier JSON"""
        try:
            with open(self.tokens_path, "w") as f:
                json.dump(tokens, f, indent=2)
            print(f"[+] Tokens sauvegardés dans {self.tokens_path}")
            
            # Afficher les tokens pour debug
            print("\n" + "="*60)
            print("📝 TOKENS EXTRAITS:")
            print("="*60)
            for key, value in tokens.items():
                if key in ["access_token", "refresh_token"]:
                    print(f"  {key}: {value[:50]}...")
                else:
                    print(f"  {key}: {value}")
            print("="*60 + "\n")
            
        except Exception as e:
            print(f"[!] Erreur sauvegarde tokens: {e}")
    
    def refresh_tokens(self) -> Optional[Dict]:
        """
        Rafraîchit les tokens en utilisant la session sauvegardée
        Ne nécessite pas de login manuel si la session est valide
        """
        if not self.storage_path.exists():
            print("[!] Pas de session sauvegardée - Login manuel requis")
            return self.login_and_get_tokens()
        
        print("[*] Tentative de refresh via session sauvegardée...")
        
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            
            try:
                # Charger la session
                context = browser.new_context(storage_state=str(self.storage_path))
                page = context.new_page()
                
                # Aller sur Vinted
                page.goto("https://www.vinted.fr", wait_until="networkidle")
                time.sleep(3)
                
                # Vérifier si toujours connecté
                if self._is_logged_in(page):
                    print("[+] Session toujours valide!")
                    cookies = context.cookies()
                    tokens = self._extract_tokens(cookies)
                    
                    if tokens:
                        self._save_tokens(tokens)
                        browser.close()
                        return tokens
                
                print("[!] Session expirée - Login manuel requis")
                browser.close()
                return None
                
            except Exception as e:
                print(f"[!] Erreur refresh: {e}")
                browser.close()
                return None


def update_config_with_tokens(tokens: Dict):
    """Met à jour le fichier config.py avec les nouveaux tokens"""
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import VINTED_CONFIG
    
    # Mettre à jour en mémoire
    if tokens.get("access_token"):
        VINTED_CONFIG["access_token"] = tokens["access_token"]
    if tokens.get("refresh_token"):
        VINTED_CONFIG["refresh_token"] = tokens["refresh_token"]
    if tokens.get("datadome"):
        VINTED_CONFIG["datadome"] = tokens["datadome"]
    
    print("[+] Config mise à jour en mémoire")


# Test si exécuté directement
if __name__ == "__main__":
    auth = VintedAuth(headless=False)
    tokens = auth.login_and_get_tokens()
    
    if tokens:
        print("\n✅ Tokens récupérés avec succès!")
        update_config_with_tokens(tokens)
    else:
        print("\n❌ Échec de récupération des tokens")
