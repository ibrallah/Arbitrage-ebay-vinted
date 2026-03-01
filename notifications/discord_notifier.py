# -*- coding: utf-8 -*-
"""
DiscordNotifier - Envoi de notifications Discord via Webhook
"""
import requests
from typing import Dict, Optional
from datetime import datetime

import sys
sys.path.append('..')
from config import DISCORD_CONFIG


class DiscordNotifier:
    """
    Gestionnaire de notifications Discord via Webhook.
    Envoie des embeds riches avec les opportunités d'arbitrage.
    """
    
    def __init__(self, webhook_url: str = None):
        """
        Initialise le notifier
        
        Args:
            webhook_url: URL du webhook Discord (défaut: config)
        """
        self.webhook_url = webhook_url or DISCORD_CONFIG.get("webhook_url", "")
    
    def _get_color_from_margin(self, margin: float) -> int:
        """Retourne une couleur selon la marge"""
        if margin >= 50:
            return 0x00FF00  # Vert vif (excellente opportunité)
        elif margin >= 35:
            return 0x7CFC00  # Vert clair
        elif margin >= 25:
            return 0xFFD700  # Or
        else:
            return 0xFFA500  # Orange
    
    def _get_confidence_emoji(self, score: int) -> str:
        """Retourne un emoji selon le score de confiance"""
        if score >= 95:
            return "🎯"
        elif score >= 90:
            return "✅"
        elif score >= 85:
            return "👍"
        else:
            return "⚠️"
    
    def send_opportunity_alert(
        self,
        title: str,
        vinted_price: float,
        ebay_avg_price: float,
        estimated_profit: float,
        confidence_score: int,
        vinted_url: str,
        ebay_search_url: str,
        vinted_image_url: str = None,
        additional_info: Dict = None
    ) -> bool:
        """
        Envoie une alerte d'opportunité d'arbitrage
        
        Args:
            title: Titre du produit
            vinted_price: Prix d'achat sur Vinted
            ebay_avg_price: Prix moyen de vente sur eBay
            estimated_profit: Bénéfice net estimé
            confidence_score: Score de similarité (0-100)
            vinted_url: Lien vers l'annonce Vinted
            ebay_search_url: Lien vers la recherche eBay Sold
            vinted_image_url: URL de l'image (optionnel)
            additional_info: Infos supplémentaires (optionnel)
            
        Returns:
            True si envoi réussi
        """
        emoji = self._get_confidence_emoji(confidence_score)
        color = self._get_color_from_margin(estimated_profit)
        
        # Construction de l'embed
        embed = {
            "title": f"💰 OPPORTUNITÉ D'ARBITRAGE",
            "description": f"**{title}**",
            "color": color,
            "fields": [
                {
                    "name": "🏷️ Prix Vinted (Achat)",
                    "value": f"**{vinted_price:.2f}€**",
                    "inline": True
                },
                {
                    "name": "📊 Prix Médian eBay (Vente)",
                    "value": f"**{ebay_avg_price:.2f}€**",
                    "inline": True
                },
                {
                    "name": "💸 Bénéfice Net Estimé",
                    "value": f"**+{estimated_profit:.2f}€**",
                    "inline": True
                },
                {
                    "name": f"{emoji} Score de Confiance",
                    "value": f"**{confidence_score}%**",
                    "inline": True
                },
                {
                    "name": "📐 ROI",
                    "value": f"**{(estimated_profit/vinted_price*100):.1f}%**",
                    "inline": True
                },
                {
                    "name": "⏰ Détecté",
                    "value": f"<t:{int(datetime.now().timestamp())}:R>",
                    "inline": True
                },
                {
                    "name": "🔗 Liens",
                    "value": f"[📱 Voir sur Vinted]({vinted_url})\n[🔍 Vérifier sur eBay]({ebay_search_url})",
                    "inline": False
                },
            ],
            "footer": {
                "text": "🤖 Monster Arbitrage Bot | Achat Vinted → Revente eBay"
            },
            "timestamp": datetime.utcnow().isoformat()
        }
        
        # Ajouter l'image si disponible
        if vinted_image_url:
            embed["thumbnail"] = {"url": vinted_image_url}
        
        # Ajouter infos supplémentaires
        if additional_info:
            info_text = "\n".join([f"• **{k}**: {v}" for k, v in additional_info.items()])
            embed["fields"].insert(-1, {
                "name": "ℹ️ Détails",
                "value": info_text,
                "inline": False
            })
        
        # Payload Discord
        payload = {
            "username": "Monster Bot 🤖",
            "avatar_url": "https://i.imgur.com/AfFp7pu.png",
            "embeds": [embed]
        }
        
        try:
            response = requests.post(
                self.webhook_url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=10
            )
            
            if response.status_code == 204:
                print(f"[+] Alert Discord envoyée: {title}")
                return True
            else:
                print(f"[!] Erreur Discord: {response.status_code} - {response.text}")
                return False
                
        except requests.exceptions.RequestException as e:
            print(f"[!] Erreur envoi Discord: {e}")
            return False
    
    def send_status_update(self, message: str, status: str = "info") -> bool:
        """
        Envoie un message de statut simple
        
        Args:
            message: Message à envoyer
            status: Type (info, success, warning, error)
        """
        colors = {
            "info": 0x3498DB,
            "success": 0x2ECC71,
            "warning": 0xF39C12,
            "error": 0xE74C3C,
        }
        
        icons = {
            "info": "ℹ️",
            "success": "✅",
            "warning": "⚠️",
            "error": "❌",
        }
        
        embed = {
            "title": f"{icons.get(status, 'ℹ️')} Statut Bot",
            "description": message,
            "color": colors.get(status, 0x3498DB),
            "timestamp": datetime.utcnow().isoformat()
        }
        
        payload = {
            "username": "Monster Bot 🤖",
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
        except:
            return False
    
    def send_summary(self, scanned: int, matches: int, opportunities: int) -> bool:
        """Envoie un résumé de scan"""
        embed = {
            "title": "📊 Résumé du Scan",
            "color": 0x9B59B6,
            "fields": [
                {"name": "🔍 Annonces scannées", "value": str(scanned), "inline": True},
                {"name": "🔗 Matches trouvés", "value": str(matches), "inline": True},
                {"name": "💰 Opportunités", "value": str(opportunities), "inline": True},
            ],
            "timestamp": datetime.utcnow().isoformat()
        }
        
        payload = {
            "username": "Monster Bot 🤖",
            "embeds": [embed]
        }
        
        try:
            response = requests.post(self.webhook_url, json=payload, timeout=10)
            return response.status_code == 204
        except:
            return False


# Test rapide si exécuté directement
if __name__ == "__main__":
    notifier = DiscordNotifier()
    
    # Test d'envoi
    success = notifier.send_opportunity_alert(
        title="Nintendo 3DS XL Bleu - Test",
        vinted_price=45.00,
        ebay_avg_price=95.00,
        estimated_profit=32.65,
        confidence_score=87,
        vinted_url="https://www.vinted.fr/items/12345",
        ebay_search_url="https://www.ebay.fr/sch/i.html?_nkw=nintendo+3ds+xl&LH_Sold=1",
        additional_info={"Marque": "Nintendo", "État": "Bon état"}
    )
    
    print(f"Test envoi: {'Réussi' if success else 'Échec'}")
