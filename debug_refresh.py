# Debug script pour tester le refresh token Vinted
import requests
import json
import sys
sys.path.insert(0, '.')
from config import VINTED_CONFIG

print("[*] Test refresh token Vinted...")
print(f"[*] Refresh token (premiers 50 chars): {VINTED_CONFIG['refresh_token'][:50]}...")

# Essayer différents endpoints
endpoints_to_try = [
    # Endpoint OAuth standard
    ("POST", "https://www.vinted.fr/oauth/token", {
        "grant_type": "refresh_token",
        "refresh_token": VINTED_CONFIG["refresh_token"],
        "client_id": "web",
    }),
    # Endpoint API interne
    ("POST", "https://www.vinted.fr/api/v2/oauth/token", {
        "grant_type": "refresh_token",
        "refresh_token": VINTED_CONFIG["refresh_token"],
    }),
    # Endpoint avec Authorization header
    ("POST", "https://www.vinted.fr/api/v2/sessions/refresh", {}),
]

headers = {
    "User-Agent": VINTED_CONFIG["user_agent"],
    "Accept": "application/json",
    "Content-Type": "application/x-www-form-urlencoded",
    "Origin": "https://www.vinted.fr",
    "Referer": "https://www.vinted.fr/",
    "Authorization": f"Bearer {VINTED_CONFIG['refresh_token']}",
}

for method, url, data in endpoints_to_try:
    print(f"\n[*] Trying: {method} {url}")
    try:
        if method == "POST":
            r = requests.post(url, data=data, headers=headers, timeout=30)
        else:
            r = requests.get(url, headers=headers, timeout=30)
        
        print(f"    Status: {r.status_code}")
        print(f"    Content-Type: {r.headers.get('Content-Type', 'N/A')}")
        print(f"    Body (200 chars): {r.text[:200]}")
        
        if r.status_code == 200:
            try:
                data = r.json()
                if "access_token" in data:
                    print(f"    ✅ FOUND access_token!")
                    break
            except:
                pass
    except Exception as e:
        print(f"    Error: {e}")
