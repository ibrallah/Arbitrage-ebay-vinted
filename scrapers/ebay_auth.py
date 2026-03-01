# -*- coding: utf-8 -*-
"""
eBay OAuth Token Generator
Utilise les credentials App ID et Cert ID pour obtenir un token d'accès
"""
import requests
import base64
import json
from datetime import datetime, timedelta

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import EBAY_CONFIG


class EbayAuth:
    """Gère l'authentification OAuth eBay"""
    
    TOKEN_FILE = os.path.join(os.path.dirname(__file__), "..", "ebay_token.json")
    
    # Endpoints OAuth
    AUTH_URL = "https://auth.ebay.com/oauth2/authorize"
    TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"
    
    # Scope de base pour Client Credentials (lecture seule)
    SCOPES = [
        "https://api.ebay.com/oauth/api_scope",
    ]
    
    def __init__(self):
        self.app_id = EBAY_CONFIG.get("app_id", "")
        self.cert_id = EBAY_CONFIG.get("cert_id", "")
        self.cached_token = None
        self.token_expiry = None
        self._load_cached_token()
    
    def _get_auth_header(self) -> str:
        """Génère le header Authorization Basic"""
        credentials = f"{self.app_id}:{self.cert_id}"
        encoded = base64.b64encode(credentials.encode()).decode()
        return f"Basic {encoded}"
    
    def _load_cached_token(self):
        """Charge le token depuis le cache"""
        try:
            if os.path.exists(self.TOKEN_FILE):
                with open(self.TOKEN_FILE, "r") as f:
                    data = json.load(f)
                    self.cached_token = data.get("access_token")
                    expiry_str = data.get("expiry")
                    if expiry_str:
                        self.token_expiry = datetime.fromisoformat(expiry_str)
        except Exception as e:
            print(f"[!] Erreur chargement token cache: {e}")
    
    def _save_token(self, token: str, expires_in: int):
        """Sauvegarde le token dans le cache"""
        expiry = datetime.now() + timedelta(seconds=expires_in - 60)  # Marge de sécurité
        try:
            with open(self.TOKEN_FILE, "w") as f:
                json.dump({
                    "access_token": token,
                    "expiry": expiry.isoformat(),
                    "obtained_at": datetime.now().isoformat(),
                }, f, indent=2)
        except Exception as e:
            print(f"[!] Erreur sauvegarde token: {e}")
    
    def get_client_credentials_token(self) -> str:
        """
        Obtient un token via Client Credentials Grant (pas besoin de login user)
        Ce token permet d'accéder à l'API Browse en lecture seule
        """
        # Vérifier si token en cache est valide
        if self.cached_token and self.token_expiry:
            if datetime.now() < self.token_expiry:
                print("[+] Token eBay en cache valide")
                return self.cached_token
        
        print("[*] Obtention nouveau token eBay (Client Credentials)...")
        
        headers = {
            "Authorization": self._get_auth_header(),
            "Content-Type": "application/x-www-form-urlencoded",
        }
        
        data = {
            "grant_type": "client_credentials",
            "scope": " ".join(self.SCOPES),
        }
        
        try:
            response = requests.post(
                self.TOKEN_URL,
                headers=headers,
                data=data,
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                token = result.get("access_token")
                expires_in = result.get("expires_in", 7200)
                
                print(f"[+] Token obtenu! Expire dans {expires_in // 3600}h")
                
                self._save_token(token, expires_in)
                self.cached_token = token
                self.token_expiry = datetime.now() + timedelta(seconds=expires_in - 60)
                
                return token
            else:
                print(f"[!] Erreur OAuth: {response.status_code}")
                print(f"    {response.text[:300]}")
                return None
                
        except Exception as e:
            print(f"[!] Erreur connexion OAuth: {e}")
            return None
    
    def get_token(self) -> str:
        """Obtient un token valide (depuis cache ou nouveau)"""
        return self.get_client_credentials_token()


# Test
if __name__ == "__main__":
    auth = EbayAuth()
    token = auth.get_token()
    
    if token:
        print(f"\n✅ Token obtenu avec succès!")
        print(f"Token (premiers 50 chars): {token[:50]}...")
    else:
        print("\n❌ Échec de l'obtention du token")
