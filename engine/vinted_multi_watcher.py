# -*- coding: utf-8 -*-
"""
VintedMultiWatcher - Surveillance de PLUSIEURS produits avec filtres différents
Tous les résultats vers le même webhook Discord
"""
import time
from datetime import datetime
from typing import List, Dict, Set
import threading

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine.vinted_watcher import VintedWatcher
from scrapers.vinted_scraper import VintedScraper


class VintedMultiWatcher:
    """
    Surveille plusieurs produits avec des filtres différents.
    Tous les résultats vers le même webhook.
    """
    
    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url
        self.watcher = VintedWatcher(webhook_url)
        self.scraper = VintedScraper()
        self.seen_ids: Set[int] = set()
        self.running = False
        
        # Liste des recherches à surveiller
        # Format: {"keyword": str, "min_price": float, "max_price": float, "size": str}
        self.watches: List[Dict] = []
    
    def add_watch(
        self, 
        keyword: str, 
        min_price: float = None, 
        max_price: float = None, 
        size: str = None
    ):
        """Ajoute une recherche à surveiller"""
        self.watches.append({
            "keyword": keyword,
            "min_price": min_price,
            "max_price": max_price,
            "size": size,
        })
        print(f"[+] Ajouté: {keyword} (prix: {min_price or 0}€-{max_price or '∞'}€, taille: {size or 'toutes'})")
    
    def start(self, interval_seconds: int = 45):
        """Lance la surveillance de tous les produits"""
        self.running = True
        
        print(f"\n{'='*60}")
        print(f"👁️ MULTI-WATCHER - Surveillance multi-produits")
        print(f"   {len(self.watches)} recherche(s) configurée(s)")
        print(f"   Intervalle: {interval_seconds}s par cycle")
        print(f"{'='*60}\n")
        
        for w in self.watches:
            price = f"{w['min_price'] or 0}€-{w['max_price'] or '∞'}€"
            print(f"   • {w['keyword']}: {price}, taille: {w['size'] or 'toutes'}")
        print()
        
        first_scan = True
        
        while self.running:
            cycle_new = 0
            
            for watch in self.watches:
                if not self.running:
                    break
                
                try:
                    now = datetime.now().strftime("%H:%M:%S")
                    keyword = watch["keyword"]
                    
                    # Rechercher
                    items = self.scraper.search(keyword, max_results=15)
                    
                    for item in items:
                        if item.id in self.seen_ids:
                            continue
                        
                        self.seen_ids.add(item.id)
                        
                        if first_scan:
                            continue
                        
                        # Filtrer par prix
                        if watch["min_price"] and item.price < watch["min_price"]:
                            continue
                        if watch["max_price"] and item.price > watch["max_price"]:
                            continue
                        
                        # Filtrer par taille
                        if watch["size"]:
                            item_size = (item.size or "").upper()
                            if watch["size"].upper() not in item_size:
                                continue
                        
                        # Envoyer l'alerte
                        cycle_new += 1
                        print(f"  🆕 [{keyword}] {item.title[:40]}... - {item.price}€")
                        self.watcher.send_vinted_alert(item)
                    
                    # Petit délai entre chaque recherche
                    time.sleep(2)
                    
                except Exception as e:
                    print(f"[!] Erreur {keyword}: {e}")
            
            if first_scan:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] ✅ Scan initial terminé")
                first_scan = False
            elif cycle_new > 0:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] 📢 {cycle_new} nouvelle(s) annonce(s)")
            else:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] Pas de nouvelle annonce")
            
            # Attendre avant le prochain cycle
            if self.running:
                for _ in range(interval_seconds):
                    if not self.running:
                        break
                    time.sleep(1)
        
        print("[*] Multi-watcher arrêté")
    
    def stop(self):
        self.running = False


# Exemple d'utilisation
if __name__ == "__main__":
    # TON WEBHOOK
    WEBHOOK = "https://discord.com/api/webhooks/1456075161232085124/1-FXX5mxXEv1wBYEGYCpDpOQ-bWYwFgsXEmSITXEJdfpRL7HqjppjIw449NsXIAp8xOP"
    
    watcher = VintedMultiWatcher(webhook_url=WEBHOOK)
    
    # === CONFIGURE TES RECHERCHES ICI ===
    watcher.add_watch("chaussures nike", max_price=15)
    watcher.add_watch("pull carhartt", max_price=5)
    watcher.add_watch("walkman sony", max_price=40)
    watcher.add_watch("nintendo 3ds", max_price=50)
    
    # Tu peux aussi filtrer par taille:
    # watcher.add_watch("nike tech fleece", max_price=30, size="L")
    
    try:
        watcher.start(interval_seconds=60)  # Un cycle complet toutes les 60s
    except KeyboardInterrupt:
        watcher.stop()
