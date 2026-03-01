# -*- coding: utf-8 -*-
"""Script de debug complet pour tester la connexion Vinted"""
import requests
import json
import importlib
import sys
sys.path.append('.')
import config
importlib.reload(config)
from config import VINTED_CONFIG

session = requests.Session()

session.headers.update({
    "User-Agent": VINTED_CONFIG["user_agent"],
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "fr-FR,fr;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Origin": "https://www.vinted.fr",
    "Referer": "https://www.vinted.fr/catalog",
    "Authorization": f"Bearer {VINTED_CONFIG['access_token']}",
})

cookies = {
    "access_token_web": VINTED_CONFIG["access_token"],
    "datadome": VINTED_CONFIG["datadome"],
}
for name, value in cookies.items():
    session.cookies.set(name, value, domain=".vinted.fr")

print("[*] Test Vinted API...")

url = "https://www.vinted.fr/api/v2/catalog/items"
params = {"search_text": "Nintendo", "per_page": 3}

r = session.get(url, params=params, timeout=30)

print(f"Status: {r.status_code}")
print(f"Content-Type: {r.headers.get('Content-Type')}")
print(f"Encoding: {r.encoding}")

# Afficher le contenu brut
raw = r.content
print(f"Raw bytes (first 200): {raw[:200]}")

# Essayer de décoder
try:
    text = r.text
    print(f"\nText (first 300): {text[:300]}")
    
    if text.strip():
        data = json.loads(text)
        print(f"\n✅ JSON parsed successfully!")
        print(f"Keys: {list(data.keys())}")
        items = data.get("items", [])
        print(f"Items count: {len(items)}")
        for item in items[:3]:
            print(f"  - {item.get('title', 'N/A')[:50]} : {item.get('price', 'N/A')}")
    else:
        print("\n❌ Empty response body")
except Exception as e:
    print(f"\n[ERROR] {type(e).__name__}: {e}")
