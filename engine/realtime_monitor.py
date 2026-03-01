# -*- coding: utf-8 -*-
"""
RealTimeMonitor - Surveillance temps réel des nouvelles annonces Vinted
Détecte uniquement les NOUVELLES annonces publiées
"""
import asyncio
import time
from datetime import datetime
from typing import Set, List, Dict, Callable
from threading import Thread

import sys
sys.path.append('..')
from config import MONITORING_CONFIG, SEARCH_CONFIG
from scrapers.vinted_scraper import VintedScraper, VintedItem
from scrapers.ebay_web_scraper import EbayWebScraper
from matching.smart_matcher import find_all_matches
from matching.quality_filters import filter_item


class RealTimeMonitor:
    """
    Moniteur temps réel pour les nouvelles annonces Vinted.
    Compare les IDs pour ne détecter que les NOUVELLES annonces.
    """
    
    def __init__(self, on_opportunity_callback: Callable = None):
        """
        Initialise le moniteur
        
        Args:
            on_opportunity_callback: Fonction appelée quand une opportunité est trouvée
        """
        self.vinted = VintedScraper()
        self.ebay = EbayWebScraper()
        self.seen_ids: Set[int] = set()  # IDs déjà vus
        self.running = False
        self.callback = on_opportunity_callback
        self.stats = {
            "scans": 0,
            "new_items": 0,
            "opportunities": 0,
        }
        
        # Cache des prix eBay (rechargé toutes les 30 min)
        self.ebay_cache: Dict[str, Dict] = {}
        self.ebay_cache_time: Dict[str, float] = {}
    
    def start(self, keywords: List[str], interval_seconds: int = 60):
        """
        Démarre la surveillance temps réel
        
        Args:
            keywords: Liste des mots-clés à surveiller
            interval_seconds: Intervalle entre les scans
        """
        self.running = True
        print(f"\n{'='*60}")
        print(f"🔴 SURVEILLANCE TEMPS RÉEL ACTIVÉE")
        print(f"   Mots-clés: {', '.join(keywords)}")
        print(f"   Intervalle: {interval_seconds}s")
        print(f"{'='*60}\n")
        
        while self.running:
            for keyword in keywords:
                if not self.running:
                    break
                    
                try:
                    self._scan_for_new(keyword)
                except Exception as e:
                    print(f"[!] Erreur scan {keyword}: {e}")
            
            if self.running:
                # Attente avant prochain scan
                for _ in range(interval_seconds):
                    if not self.running:
                        break
                    time.sleep(1)
    
    def stop(self):
        """Arrête la surveillance"""
        self.running = False
        print("\n[*] Surveillance arrêtée")
    
    def _scan_for_new(self, keyword: str):
        """Scanne et compare avec les annonces connues"""
        self.stats["scans"] += 1
        
        # Récupérer les annonces (triées par nouveauté)
        items = self.vinted.search(keyword, max_results=30)
        
        if not items:
            return
        
        # Filtrer pour ne garder que les NOUVELLES
        new_items = []
        for item in items:
            if item.id not in self.seen_ids:
                self.seen_ids.add(item.id)
                new_items.append(item)
        
        if not new_items:
            now = datetime.now().strftime("%H:%M:%S")
            print(f"[{now}] {keyword}: Pas de nouvelle annonce")
            return
        
        self.stats["new_items"] += len(new_items)
        print(f"\n🆕 {len(new_items)} nouvelle(s) annonce(s) pour '{keyword}'!")
        
        # Obtenir les prix eBay (avec cache)
        ebay_data = self._get_ebay_data(keyword)
        
        if not ebay_data:
            return
        
        # Analyser chaque nouvelle annonce
        for item in new_items:
            opportunity = self._analyze_item(item, ebay_data)
            
            if opportunity:
                self.stats["opportunities"] += 1
                print(f"\n💰 OPPORTUNITÉ EN TEMPS RÉEL!")
                print(f"   📦 {item.title[:50]}...")
                print(f"   💵 Achat: {item.price}€ → Vente: {ebay_data['median']}€")
                print(f"   📈 Profit: +{opportunity['profit']:.2f}€")
                print(f"   🔗 {item.url}\n")
                
                if self.callback:
                    self.callback(opportunity)
    
    def _get_ebay_data(self, keyword: str) -> Dict:
        """Récupère les données eBay avec cache de 30 min"""
        cache_duration = 30 * 60  # 30 minutes
        
        if keyword in self.ebay_cache:
            if time.time() - self.ebay_cache_time[keyword] < cache_duration:
                return self.ebay_cache[keyword]
        
        # Rafraîchir le cache
        ebay_items = self.ebay.get_sold_history(keyword, max_results=50)
        stats = self.ebay.calculate_market_price(ebay_items)
        
        self.ebay_cache[keyword] = stats
        self.ebay_cache_time[keyword] = time.time()
        
        return stats
    
    def _analyze_item(self, item: VintedItem, ebay_data: Dict) -> Dict:
        """Analyse si une annonce est une opportunité"""
        
        # Appliquer les filtres de qualité
        is_valid, reason = filter_item(
            title=item.title,
            condition=item.condition or "",
            vinted_price=item.price,
            ebay_avg_price=ebay_data.get("median", 0)
        )
        
        if not is_valid:
            return None
        
        # Calculer le profit
        ebay_sell_price = ebay_data.get("median", 0)
        if ebay_sell_price <= 0:
            return None
        
        ebay_net = ebay_sell_price * 0.87  # Après frais eBay
        total_cost = item.price + item.shipping_cost + item.protection_fee
        profit = ebay_net - total_cost
        
        if profit < 20:  # Minimum 20€ de profit
            return None
        
        return {
            "item": item,
            "ebay_price": ebay_sell_price,
            "profit": profit,
            "roi": (profit / total_cost) * 100,
        }


# Test rapide
if __name__ == "__main__":
    def on_opportunity(opp):
        print(f"[CALLBACK] Opportunité: {opp['item'].title} - Profit: {opp['profit']:.2f}€")
    
    monitor = RealTimeMonitor(on_opportunity_callback=on_opportunity)
    
    try:
        monitor.start(
            keywords=["Nintendo 3DS XL"],
            interval_seconds=30
        )
    except KeyboardInterrupt:
        monitor.stop()
