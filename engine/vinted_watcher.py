# -*- coding: utf-8 -*-
"""
VintedWatcher - Surveillance simple des nouvelles annonces Vinted
Envoie les nouvelles annonces vers un webhook Discord dédié (sans analyse eBay)
"""
import requests
import time
from datetime import datetime
from typing import Set, List, Optional
from dataclasses import dataclass

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import VINTED_CONFIG
from scrapers.vinted_scraper import VintedScraper, VintedItem


class VintedWatcher:
    """
    Surveillance simple des nouvelles annonces Vinted.
    Envoie directement vers Discord sans analyse eBay.
    """
    
    def __init__(self, webhook_url: str):
        """
        Args:
            webhook_url: URL du webhook Discord pour les alertes
        """
        self.webhook_url = webhook_url
        self.scraper = VintedScraper()
        self.seen_ids: Set[int] = set()
        self.running = False
    
    def send_vinted_alert(self, item: VintedItem) -> bool:
        """Envoie une alerte Discord avec tous les détails de l'annonce"""
        
        # Emoji selon l'état
        condition_emojis = {
            "Neuf avec étiquette": "🏷️",
            "Neuf sans étiquette": "✨",
            "Très bon état": "👍",
            "Bon état": "👌",
            "Satisfaisant": "⚠️",
        }
        condition_emoji = condition_emojis.get(item.condition, "📦")
        
        embed = {
            "title": f"🆕 {item.title[:100]}",
            "color": 0x09B1BA,  # Couleur Vinted
            "thumbnail": {"url": item.image_url} if item.image_url else None,
            "fields": [
                {
                    "name": "💰 Prix",
                    "value": f"**{item.price:.2f}€**",
                    "inline": True
                },
                {
                    "name": "📦 Frais de port",
                    "value": f"{item.shipping_cost:.2f}€",
                    "inline": True
                },
                {
                    "name": "💳 Total",
                    "value": f"**{item.total_cost:.2f}€**",
                    "inline": True
                },
            ],
            "footer": {
                "text": f"Monster Vinted Watcher • {datetime.now().strftime('%H:%M:%S')}"
            },
            "timestamp": datetime.utcnow().isoformat()
        }
        
        # Ajouter l'état
        if item.condition:
            embed["fields"].append({
                "name": f"{condition_emoji} État",
                "value": item.condition,
                "inline": True
            })
        
        # Ajouter la marque
        if item.brand:
            embed["fields"].append({
                "name": "🏷️ Marque",
                "value": item.brand,
                "inline": True
            })
        
        # Ajouter la taille
        if item.size:
            embed["fields"].append({
                "name": "📐 Taille",
                "value": item.size,
                "inline": True
            })
        
        # Ajouter le vendeur
        embed["fields"].append({
            "name": "👤 Vendeur",
            "value": item.seller_name,
            "inline": True
        })
        
        # Ajouter le lien
        embed["fields"].append({
            "name": "🔗 Lien",
            "value": f"[Voir sur Vinted]({item.url})",
            "inline": False
        })
        
        payload = {
            "username": "Vinted Watcher 👁️",
            "avatar_url": "https://upload.wikimedia.org/wikipedia/commons/2/29/Vinted_logo.png",
            "embeds": [embed]
        }
        
        try:
            response = requests.post(
                self.webhook_url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=10
            )
            return response.status_code == 204
        except Exception as e:
            print(f"[!] Erreur Discord: {e}")
            return False
    
    def watch(
        self, 
        keyword: str, 
        interval_seconds: int = 30, 
        max_per_scan: int = 10,
        min_price: float = None,
        max_price: float = None,
        size_filter: str = None
    ):
        """
        Lance la surveillance en continu
        
        Args:
            keyword: Mot-clé à surveiller
            interval_seconds: Intervalle entre les scans
            max_per_scan: Nombre max d'annonces à afficher par scan
            min_price: Prix minimum (optionnel)
            max_price: Prix maximum (optionnel)
            size_filter: Taille recherchée (optionnel, ex: "M", "L", "42")
        """
        self.running = True
        
        print(f"\n{'='*60}")
        print(f"👁️ VINTED WATCHER - Mode surveillance")
        print(f"   Mot-clé: '{keyword}'")
        print(f"   Intervalle: {interval_seconds}s")
        if min_price or max_price:
            price_range = f"{min_price or 0}€ - {max_price or '∞'}€"
            print(f"   💰 Prix: {price_range}")
        if size_filter:
            print(f"   📐 Taille: {size_filter}")
        print(f"   Webhook: {self.webhook_url[:50]}...")
        print(f"{'='*60}\n")
        
        first_scan = True
        
        while self.running:
            try:
                now = datetime.now().strftime("%H:%M:%S")
                print(f"[{now}] Recherche '{keyword}'...")
                
                # Récupérer les dernières annonces
                items = self.scraper.search(keyword, max_results=max_per_scan)
                
                if not items:
                    print(f"[{now}] Aucune annonce trouvée")
                else:
                    new_count = 0
                    
                    for item in items:
                        if item.id not in self.seen_ids:
                            self.seen_ids.add(item.id)
                            
                            # Au premier scan, on ne notifie pas
                            if first_scan:
                                continue
                            
                            # Filtrer par prix
                            if min_price and item.price < min_price:
                                continue
                            if max_price and item.price > max_price:
                                continue
                            
                            # Filtrer par taille
                            if size_filter:
                                item_size = (item.size or "").upper()
                                if size_filter.upper() not in item_size:
                                    continue
                            
                            new_count += 1
                            print(f"  🆕 {item.title[:50]}... - {item.price}€")
                            self.send_vinted_alert(item)
                    
                    if first_scan:
                        print(f"  ✅ {len(items)} annonces initiales chargées")
                        first_scan = False
                    elif new_count > 0:
                        print(f"  📢 {new_count} nouvelle(s) annonce(s) envoyée(s)")
                    else:
                        print(f"  Pas de nouvelle annonce")
                
            except Exception as e:
                print(f"[!] Erreur: {e}")
            
            # Attendre avant le prochain scan
            if self.running:
                for _ in range(interval_seconds):
                    if not self.running:
                        break
                    time.sleep(1)
        
        print("[*] Surveillance arrêtée")
    
    def stop(self):
        """Arrête la surveillance"""
        self.running = False


# Test si exécuté directement
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Vinted Watcher - Surveillance simple")
    parser.add_argument("keyword", help="Mot-clé à surveiller")
    parser.add_argument("--webhook", "-w", required=True, help="URL du webhook Discord")
    parser.add_argument("--interval", "-i", type=int, default=30, help="Intervalle en secondes (défaut: 30)")
    parser.add_argument("--min-price", type=float, help="Prix minimum (optionnel)")
    parser.add_argument("--max-price", type=float, help="Prix maximum (optionnel)")
    parser.add_argument("--size", "-s", type=str, help="Taille recherchée (optionnel, ex: M, L, 42)")
    
    args = parser.parse_args()
    
    watcher = VintedWatcher(webhook_url=args.webhook)
    
    try:
        watcher.watch(
            args.keyword, 
            interval_seconds=args.interval,
            min_price=args.min_price,
            max_price=args.max_price,
            size_filter=args.size
        )
    except KeyboardInterrupt:
        watcher.stop()
