# -*- coding: utf-8 -*-
"""
ArbitrageEngine - Moteur principal d'orchestration de l'arbitrage
Coordonne le scraping, le matching et les notifications
"""
import time
import statistics
from typing import List, Dict, Optional
from dataclasses import dataclass

import sys
sys.path.append('..')

from config import ARBITRAGE_CONFIG, SEARCH_CONFIG, DEEPSEEK_CONFIG
from scrapers.vinted_scraper import VintedScraper, VintedItem
from scrapers.ebay_playwright_scraper import EbayPlaywrightScraper, EbaySoldItem  # Playwright pour SOLD
from matching.smart_matcher import find_all_matches, normalize_title
from matching.quality_filters import filter_item, is_accessory, is_bad_condition
from matching.ai_matcher import DeepSeekMatcher  # Matching AI intelligent
from notifications.discord_notifier import DiscordNotifier


@dataclass
class ArbitrageOpportunity:
    """Représente une opportunité d'arbitrage détectée"""
    vinted_item: VintedItem
    matched_ebay_items: List[EbaySoldItem]
    similarity_score: int
    vinted_price: float
    ebay_avg_price: float
    estimated_profit: float
    roi_percent: float


class ArbitrageEngine:
    """
    Moteur d'arbitrage principal.
    Orchestre le workflow complet: Scrape → Match → Calculate → Alert
    """
    
    def __init__(self, ebay_app_id: str = None):
        """
        Initialise le moteur d'arbitrage
        
        Args:
            ebay_app_id: Non utilisé (token OAuth dans config)
        """
        print("[*] Initialisation du Moteur d'Arbitrage...")
        
        self.vinted_scraper = VintedScraper()
        self.ebay_scraper = EbayPlaywrightScraper()  # Playwright pour ventes SOLD avec vrais titres/prix
        self.discord = DiscordNotifier()
        
        # Configuration
        self.similarity_threshold = ARBITRAGE_CONFIG["similarity_threshold"]
        self.min_profit = ARBITRAGE_CONFIG["min_profit_margin"]
        self.ebay_fee_rate = ARBITRAGE_CONFIG["ebay_fee_rate"]
        
        # Matcher AI DeepSeek pour vérification précise des produits
        if DEEPSEEK_CONFIG.get("enabled", False):
            self.ai_matcher = DeepSeekMatcher(DEEPSEEK_CONFIG["api_key"])
            print("[+] Matcher AI DeepSeek activé")
        else:
            self.ai_matcher = None
        
        # Statistiques de session
        self.stats = {
            "scanned": 0,
            "matches": 0,
            "filtered_out": 0,
            "opportunities": 0,
            "alerts_sent": 0,
        }
        
        print("[+] Moteur initialisé avec succès")
    
    def calculate_profit(
        self,
        vinted_price: float,
        shipping_cost: float,
        protection_fee: float,
        ebay_sell_price: float
    ) -> float:
        """
        Calcule le bénéfice net d'une opportunité
        
        Formule: (Prix_eBay × 0.87) - (Prix_Vinted + Frais_Port + Protection)
        
        Args:
            vinted_price: Prix d'achat sur Vinted
            shipping_cost: Frais de livraison
            protection_fee: Frais de protection Vinted
            ebay_sell_price: Prix de vente moyen sur eBay
            
        Returns:
            Bénéfice net estimé en euros
        """
        # Revenu net après frais eBay (~13%)
        ebay_net = ebay_sell_price * self.ebay_fee_rate
        
        # Coût total d'acquisition
        total_cost = vinted_price + shipping_cost + protection_fee
        
        # Bénéfice net
        profit = ebay_net - total_cost
        
        return round(profit, 2)
    
    def analyze_opportunity(
        self,
        vinted_item: VintedItem,
        matched_ebay: List[Dict]
    ) -> Optional[ArbitrageOpportunity]:
        """
        Analyse une correspondance pour déterminer si c'est une opportunité
        
        Args:
            vinted_item: Article Vinted
            matched_ebay: Liste des articles eBay matchés avec scores
            
        Returns:
            ArbitrageOpportunity si profitable, None sinon
        """
        if not matched_ebay:
            return None
        
        # Récupérer les prix eBay
        ebay_prices = [m["ebay_item"].sold_price for m in matched_ebay]
        
        # Prix MÉDIAN de vente eBay (plus fiable que la moyenne)
        median_ebay_price = statistics.median(ebay_prices)
        
        # ========== FILTRES DE QUALITÉ ==========
        # Vérifier si c'est un accessoire, mauvais état, ou prix incohérent
        is_valid, filter_reason = filter_item(
            title=vinted_item.title,
            condition=vinted_item.condition or "",
            vinted_price=vinted_item.price,
            ebay_avg_price=median_ebay_price  # Utilise le prix médian
        )
        
        if not is_valid:
            self.stats["filtered_out"] += 1
            print(f"    [FILTRÉ] {vinted_item.title[:35]}... → {filter_reason}")
            return None
        # ==========================================
        
        # ========== VÉRIFICATION AI DEEPSEEK ==========
        # Vérifier avec l'IA si les produits correspondent vraiment
        if self.ai_matcher and hasattr(self, 'current_keyword'):
            best_ebay = matched_ebay[0]["ebay_item"]
            ai_result = self.ai_matcher.compare_products(
                vinted_title=vinted_item.title,
                ebay_title=best_ebay.title,
                search_keyword=self.current_keyword,
                vinted_description=getattr(vinted_item, 'description', '')  # Pass description for better matching
            )
            
            if not ai_result.get("is_match", False):
                self.stats["filtered_out"] += 1
                print(f"    [AI] {vinted_item.title[:35]}... → Produits différents ({ai_result.get('reason', 'non match')})")
                return None
            
            if ai_result.get("is_accessory", False):
                self.stats["filtered_out"] += 1
                print(f"    [AI] {vinted_item.title[:35]}... → Accessoire détecté par AI")
                return None
        # ==============================================
        
        # Meilleur score de similarité
        best_score = matched_ebay[0]["score"]
        
        # Calculer le profit
        profit = self.calculate_profit(
            vinted_price=vinted_item.price,
            shipping_cost=vinted_item.shipping_cost,
            protection_fee=vinted_item.protection_fee,
            ebay_sell_price=median_ebay_price  # Prix médian eBay
        )
        
        # Vérifier les critères
        if profit < self.min_profit:
            return None
        
        if best_score < self.similarity_threshold:
            return None
        
        # ROI
        roi = (profit / vinted_item.total_cost) * 100
        
        return ArbitrageOpportunity(
            vinted_item=vinted_item,
            matched_ebay_items=[m["ebay_item"] for m in matched_ebay],
            similarity_score=best_score,
            vinted_price=vinted_item.price,
            ebay_avg_price=round(median_ebay_price, 2),  # Affiche le prix médian
            estimated_profit=profit,
            roi_percent=round(roi, 1),
        )
    
    def run_scan(self, keyword: str = None, max_results: int = None) -> List[ArbitrageOpportunity]:
        """
        Exécute un scan complet pour détecter les opportunités
        
        Args:
            keyword: Mot-clé de recherche (défaut: config)
            max_results: Nombre max de résultats par plateforme
            
        Returns:
            Liste des opportunités détectées
        """
        keyword = keyword or SEARCH_CONFIG["keyword"]
        max_results = max_results or SEARCH_CONFIG["max_results"]
        
        # Sauvegarder le mot-clé pour le matcher AI
        self.current_keyword = keyword
        
        print(f"\n{'='*60}")
        print(f"🔍 SCAN ARBITRAGE: '{keyword}'")
        print(f"{'='*60}\n")
        
        opportunities = []
        
        # Étape 1: Scraper Vinted
        print("[ÉTAPE 1/4] Récupération des annonces Vinted...")
        vinted_items = self.vinted_scraper.search(keyword, max_results)
        self.stats["scanned"] += len(vinted_items)
        
        if not vinted_items:
            print("[!] Aucune annonce Vinted trouvée")
            return []
        
        print(f"    → {len(vinted_items)} annonces récupérées\n")
        
        # Étape 2: Analyser eBay Sold
        print("[ÉTAPE 2/4] Analyse des ventes eBay...")
        ebay_items = self.ebay_scraper.get_sold_history(keyword, max_results)
        ebay_stats = self.ebay_scraper.calculate_market_price(ebay_items)
        
        if not ebay_items:
            print("[!] Aucune vente eBay trouvée")
            return []
        
        # Calculer le Sell-Through Rate basé sur les items déjà récupérés (évite 2ème appel Playwright)
        sold_count = len(ebay_items)
        if sold_count > 30:
            speed = "🔥 Très rapide"
            str_pct = 70
        elif sold_count > 15:
            speed = "⚡ Rapide"
            str_pct = 50
        elif sold_count > 5:
            speed = "📊 Normal"
            str_pct = 30
        else:
            speed = "🐌 Lent"
            str_pct = 10
        
        str_data = {"sold_count": sold_count, "sell_through_rate": str_pct, "speed": speed}
        
        print(f"    → {ebay_stats['count']} ventes analysées")
        print(f"    → Prix médian: {ebay_stats['median']}€ (moyenne: {ebay_stats['average']}€)")
        print(f"    → Fourchette: {ebay_stats['min']}€ - {ebay_stats['max']}€")
        print(f"    → Sell-Through Rate: {str_data['sell_through_rate']}% {str_data['speed']}\n")
        
        # Sauvegarder le STR pour les alertes
        self.last_str_data = str_data
        self.last_ebay_stats = ebay_stats
        
        # Étape 3: Matching intelligent
        print("[ÉTAPE 3/4] Matching des produits identiques...")
        matches = find_all_matches(vinted_items, ebay_items, self.similarity_threshold)
        self.stats["matches"] += len(matches)
        
        print(f"    → {len(matches)} correspondances trouvées (seuil: {self.similarity_threshold}%)\n")
        
        # 🔥 ÉTAPE 4: NOUVELLE APPROCHE - Trouver les BONNES AFFAIRES (20-70% sous le prix médian)
        print("[ÉTAPE 4/4] Recherche des bonnes affaires (20-70% sous le prix médian)...")
        
        median_price = self.last_ebay_stats.get('median', 0) if hasattr(self, 'last_ebay_stats') else 0
        MIN_DISCOUNT_PERCENT = 20  # Minimum 20% en dessous du prix médian
        MAX_DISCOUNT_PERCENT = 70  # Maximum 70% (sinon trop suspect - arnaque ou accessoire)
        MAX_AI_CHECKS = 200  # Limiter les appels API
        
        if median_price <= 0:
            print("    [!] Prix médian eBay non disponible - skip analyse")
            return opportunities
        
        print(f"    📊 Prix médian eBay: {median_price}€")
        print(f"    🎯 Seuil: {median_price * (1 - MIN_DISCOUNT_PERCENT/100):.2f}€ à {median_price * (1 - MAX_DISCOUNT_PERCENT/100):.2f}€ ({MIN_DISCOUNT_PERCENT}-{MAX_DISCOUNT_PERCENT}% off)\n")
        
        # Trouver les articles Vinted BIEN EN DESSOUS du prix médian (mais pas trop suspect)
        ai_checks_done = 0
        deals_found = []
        
        for vinted_item in vinted_items:
            # Calculer le % en dessous du prix médian
            discount = (1 - vinted_item.price / median_price) * 100 if median_price > 0 else 0
            
            # Garder seulement les articles entre 20% et 70% en dessous du prix médian
            # Trop cher = pas rentable, trop pas cher = suspect (arnaque ou accessoire)
            if MIN_DISCOUNT_PERCENT <= discount <= MAX_DISCOUNT_PERCENT:
                deals_found.append({
                    "item": vinted_item,
                    "discount": round(discount, 1)
                })
        
        # Trier par discount décroissant (meilleures affaires en premier)
        deals_found.sort(key=lambda x: x["discount"], reverse=True)
        
        print(f"    💰 {len(deals_found)} articles potentiels trouvés ({MIN_DISCOUNT_PERCENT}-{MAX_DISCOUNT_PERCENT}% sous le médian)\n")
        
        # Analyser les meilleures affaires avec l'IA (max 30)
        for deal in deals_found[:MAX_AI_CHECKS]:
            vinted_item = deal["item"]
            discount = deal["discount"]
            
            # 🤖 Utiliser l'IA pour vérifier si c'est une VRAIE bonne affaire
            if self.ai_matcher:
                ai_checks_done += 1
                ai_result = self.ai_matcher.analyze_deal(
                    title=vinted_item.title,
                    description=getattr(vinted_item, 'description', '') or '',
                    vinted_price=vinted_item.price,
                    median_ebay_price=median_price,
                    search_keyword=self.current_keyword if hasattr(self, 'current_keyword') else ''
                )
                
                # Afficher le résultat de l'analyse
                if ai_result.get("has_defects"):
                    defects = ", ".join(ai_result.get("defects_found", []))[:50]
                    print(f"    ⚠️ [{discount}% off] {vinted_item.title[:35]}...")
                    print(f"       → DÉFAUTS: {defects}")
                    print(f"       → {ai_result.get('recommendation', 'À vérifier')}\n")
                    continue  # Passer au suivant si défauts détectés
                
                if not ai_result.get("is_right_product", True):
                    print(f"    ❌ [{discount}% off] {vinted_item.title[:35]}... → Mauvais produit\n")
                    continue
                
                if not ai_result.get("is_good_deal", False):
                    print(f"    ⏭️ [{discount}% off] {vinted_item.title[:35]}... → Pas recommandé\n")
                    continue
            
            # 🎉 C'est une VRAIE bonne affaire !
            profit = round(median_price * 0.87 - vinted_item.price - vinted_item.shipping_cost, 2)  # -13% frais eBay
            roi = round((profit / vinted_item.total_cost) * 100, 1) if vinted_item.total_cost > 0 else 0
            
            print(f"    💎 BONNE AFFAIRE: {vinted_item.title[:40]}...")
            print(f"       Prix: {vinted_item.price}€ ({discount}% sous médian {median_price}€)")
            print(f"       Profit estimé: +{profit}€ (ROI: {roi}%)")
            if self.ai_matcher:
                print(f"       AI: {ai_result.get('recommendation', 'OK')}")
            
            # Créer l'opportunité
            opportunity = ArbitrageOpportunity(
                vinted_item=vinted_item,
                matched_ebay_items=[],  # Pas de match direct
                similarity_score=int(ai_result.get("confidence", 80)) if self.ai_matcher else 75,
                vinted_price=vinted_item.price,
                ebay_avg_price=median_price,
                estimated_profit=profit,
                roi_percent=roi,
            )
            opportunities.append(opportunity)
            self.stats["opportunities"] += 1
            
            # 🚀 ENVOI IMMÉDIAT DE L'ALERTE DISCORD
            try:
                ebay_search_url = self.ebay_scraper.get_search_url(
                    self.current_keyword if hasattr(self, 'current_keyword') else vinted_item.title[:20]
                )
                self.discord.send_opportunity(
                    title=vinted_item.title,
                    vinted_price=vinted_item.price,
                    ebay_avg_price=median_price,
                    estimated_profit=profit,
                    vinted_url=vinted_item.url,
                    ebay_search_url=ebay_search_url,
                    image_url=vinted_item.image_url,
                    confidence_score=opportunity.similarity_score,
                    brand=vinted_item.brand,
                    condition=vinted_item.condition,
                    str_data=self.last_str_data if hasattr(self, 'last_str_data') else None,
                    median_price=median_price,
                )
                self.stats["alerts_sent"] += 1
                print(f"       ✅ Alerte Discord envoyée !\n")
            except Exception as e:
                print(f"       ⚠️ Erreur Discord: {e}\n")
        
        if ai_checks_done > 0:
            print(f"    [INFO] {ai_checks_done} analyses AI effectuées")
        
        print(f"\n{'='*60}")
        print(f"📊 RÉSUMÉ: {len(opportunities)} opportunités détectées")
        print(f"{'='*60}\n")
        
        return opportunities
    
    def send_alerts(self, opportunities: List[ArbitrageOpportunity]) -> int:
        """
        Envoie des alertes Discord pour les opportunités
        
        Returns:
            Nombre d'alertes envoyées
        """
        sent = 0
        
        for opp in opportunities:
            # Construire l'URL de recherche eBay
            ebay_search_url = self.ebay_scraper.get_search_url(
                normalize_title(opp.vinted_item.title)[:50]
            )
            
            # Infos additionnelles
            additional_info = {}
            if opp.vinted_item.brand:
                additional_info["Marque"] = opp.vinted_item.brand
            if opp.vinted_item.condition:
                additional_info["État"] = opp.vinted_item.condition
            if opp.vinted_item.size:
                additional_info["Taille"] = opp.vinted_item.size
            
            # Ajouter STR si disponible
            if hasattr(self, 'last_str_data') and self.last_str_data:
                additional_info["📈 Vitesse vente"] = f"{self.last_str_data['sell_through_rate']}% {self.last_str_data['speed']}"
            if hasattr(self, 'last_ebay_stats') and self.last_ebay_stats:
                additional_info["💰 Prix médian eBay"] = f"{self.last_ebay_stats['median']}€"
            
            success = self.discord.send_opportunity_alert(
                title=opp.vinted_item.title,
                vinted_price=opp.vinted_price,
                ebay_avg_price=opp.ebay_avg_price,
                estimated_profit=opp.estimated_profit,
                confidence_score=opp.similarity_score,
                vinted_url=opp.vinted_item.url,
                ebay_search_url=ebay_search_url,
                vinted_image_url=opp.vinted_item.image_url,
                additional_info=additional_info if additional_info else None
            )
            
            if success:
                sent += 1
                self.stats["alerts_sent"] += 1
            
            # Petit délai entre les alertes
            time.sleep(0.5)
        
        return sent
    
    def run_once(self, keyword: str = None) -> Dict:
        """
        Exécute un scan unique et envoie les alertes
        
        Returns:
            Statistiques du scan
        """
        opportunities = self.run_scan(keyword)
        
        if opportunities:
            alerts_sent = self.send_alerts(opportunities)
            print(f"[+] {alerts_sent} alertes Discord envoyées")
        else:
            print("[*] Aucune opportunité d'arbitrage détectée ce scan")
        
        # Envoyer résumé Discord
        self.discord.send_summary(
            scanned=self.stats["scanned"],
            matches=self.stats["matches"],
            opportunities=self.stats["opportunities"]
        )
        
        return {
            "opportunities_found": len(opportunities),
            "alerts_sent": self.stats["alerts_sent"],
            "stats": self.stats.copy()
        }


# Test rapide si exécuté directement
if __name__ == "__main__":
    engine = ArbitrageEngine()
    result = engine.run_once("Nintendo 3DS XL")
    print(f"\nRésultat: {result}")
