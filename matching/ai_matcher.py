# -*- coding: utf-8 -*-
"""
AI-Powered Smart Matcher using DeepSeek API
Compare les produits Vinted et eBay avec une compréhension sémantique
"""
import requests
import json
from typing import Dict, List, Optional, Tuple

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class DeepSeekMatcher:
    """
    Utilise DeepSeek pour comparer intelligemment les produits
    et déterminer s'ils sont vraiment identiques ou compatibles pour l'arbitrage
    """
    
    API_URL = "https://api.deepseek.com/v1/chat/completions"
    
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        })
    
    def compare_products(self, vinted_title: str, ebay_title: str, search_keyword: str, 
                         vinted_description: str = "") -> Dict:
        """
        Compare deux produits et retourne un score de similarité intelligent
        
        Returns:
            Dict avec:
            - is_match: bool - Les produits sont-ils identiques?
            - confidence: int - Score de confiance 0-100
            - reason: str - Explication
            - is_accessory: bool - Est-ce un accessoire du produit recherché?
        """
        
        # Inclure la description dans le prompt si disponible
        desc_section = ""
        if vinted_description:
            # Limiter à 200 caractères pour éviter trop de tokens
            desc_short = vinted_description[:200].replace('\n', ' ')
            desc_section = f'\nDESCRIPTION VINTED: "{desc_short}"'
        
        prompt = f"""Tu es un expert en identification de produits pour l'arbitrage e-commerce.

RECHERCHE: "{search_keyword}"

PRODUIT VINTED: "{vinted_title}"{desc_section}
PRODUIT EBAY: "{ebay_title}"

Analyse ces deux produits et réponds en JSON:
{{
  "is_match": true/false,  // Les deux produits sont-ils le MÊME article (ou très similaire)?
  "confidence": 0-100,     // Score de confiance
  "is_accessory": true/false,  // Le produit Vinted est-il un ACCESSOIRE (câble, housse, pièce détachée) plutôt que le produit principal?
  "reason": "explication courte"
}}

RÈGLES IMPORTANTES:
1. Si la recherche est "DualSense Edge" et le produit est une "Manette DualSense Edge", c'est un MATCH (pas un accessoire!)
2. Un accessoire = câble, chargeur, housse, coque, sticker, pièce de rechange
3. Le produit PRINCIPAL recherché n'est JAMAIS un accessoire
4. Compare les modèles exacts (ex: WM-F31 vs WM-F31 = match, WM-F31 vs WM-EX615 = pas match)
5. Utilise la DESCRIPTION si disponible pour vérifier le modèle exact, l'état, ou les détails techniques

Réponds UNIQUEMENT avec le JSON, rien d'autre."""

        try:
            response = self.session.post(
                self.API_URL,
                json={
                    "model": "deepseek-chat",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.1,
                    "max_tokens": 200,
                },
                timeout=10,
            )
            
            if response.status_code == 200:
                result = response.json()
                content = result["choices"][0]["message"]["content"]
                
                # Parser le JSON de la réponse
                try:
                    # Nettoyer le contenu (enlever les ```json si présent)
                    content = content.strip()
                    if content.startswith("```"):
                        content = content.split("```")[1]
                        if content.startswith("json"):
                            content = content[4:]
                    content = content.strip()
                    
                    parsed = json.loads(content)
                    return {
                        "is_match": parsed.get("is_match", False),
                        "confidence": parsed.get("confidence", 0),
                        "is_accessory": parsed.get("is_accessory", False),
                        "reason": parsed.get("reason", ""),
                        "ai_powered": True,
                    }
                except json.JSONDecodeError:
                    return self._fallback_match(vinted_title, ebay_title)
            else:
                print(f"[!] DeepSeek API error: {response.status_code}")
                return self._fallback_match(vinted_title, ebay_title)
                
        except Exception as e:
            print(f"[!] DeepSeek request failed: {e}")
            return self._fallback_match(vinted_title, ebay_title)
    
    def _fallback_match(self, vinted_title: str, ebay_title: str) -> Dict:
        """Fallback vers matching simple si l'API échoue"""
        from thefuzz import fuzz
        from matching.smart_matcher import normalize_title
        
        v_norm = normalize_title(vinted_title)
        e_norm = normalize_title(ebay_title)
        score = fuzz.token_sort_ratio(v_norm, e_norm)
        
        return {
            "is_match": score >= 65,
            "confidence": score,
            "is_accessory": False,
            "reason": "Fallback - fuzzy matching",
            "ai_powered": False,
        }
    
    def analyze_deal(self, title: str, description: str, vinted_price: float, 
                     median_ebay_price: float, search_keyword: str) -> Dict:
        """
        🔥 NOUVELLE APPROCHE: Analyser les BONNES AFFAIRES (prix bas)
        
        Vérifie si un article bon marché (20%+ sous le prix médian) est une vraie bonne affaire
        ou s'il y a des problèmes cachés dans la description.
        
        Args:
            title: Titre de l'annonce Vinted
            description: Description complète de l'annonce
            vinted_price: Prix Vinted
            median_ebay_price: Prix médian eBay
            search_keyword: Mot-clé de recherche
            
        Returns:
            Dict avec:
            - is_good_deal: bool - C'est une bonne affaire à revendre?
            - has_defects: bool - L'article a des défauts mentionnés?
            - defects_found: list - Liste des défauts trouvés
            - recommendation: str - Acheter/Éviter + explication
            - confidence: int - Score de confiance 0-100
        """
        
        # Calculer le % en dessous du prix médian
        discount_percent = round((1 - vinted_price / median_ebay_price) * 100, 1) if median_ebay_price > 0 else 0
        
        prompt = f"""Tu es un expert en arbitrage e-commerce. Analyse cette annonce Vinted pour voir si c'est potentiellement une bonne affaire.

PRODUIT RECHERCHÉ: "{search_keyword}"
TITRE ANNONCE: "{title}"
DESCRIPTION: "{description if description else '(pas de description)'}"

PRIX VINTED: {vinted_price}€
PRIX MÉDIAN EBAY: {median_ebay_price}€
RÉDUCTION: {discount_percent}% en dessous du prix médian

Réponds en JSON:
{{
  "is_good_deal": true/false,
  "has_defects": true/false,
  "defects_found": ["défaut1"],
  "is_right_product": true/false,
  "recommendation": "ACHETER/VÉRIFIER/ÉVITER - raison courte",
  "confidence": 0-100
}}

RÈGLES IMPORTANTES (SOIS INDULGENT):
1. DESCRIPTION VIDE = recommande "VÉRIFIER" (pas "ÉVITER") car beaucoup de vendeurs ne mettent pas de description
2. is_right_product = true SI le titre contient le produit recherché ou un équivalent (ex: "3DS XL" = OK pour "Nintendo 3DS XL")
3. is_good_deal = true SI le produit correspond ET pas de défauts ÉVIDENTS mentionnés
4. DÉFAUTS = SEULEMENT si explicitement mentionné: "cassé", "HS", "ne marche pas", "pour pièces", "pixels morts"
5. "hacké" ou "jeux inclus" = PAS un défaut, c'est un bonus
6. Sois INDULGENT sur le matching - "New 3DS XL", "3DS XL", "New Nintendo 3DS" = tous OK

Réponds UNIQUEMENT avec le JSON."""

        try:
            response = self.session.post(
                self.API_URL,
                json={
                    "model": "deepseek-chat",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.1,
                    "max_tokens": 300,
                },
                timeout=15,
            )
            
            if response.status_code == 200:
                result = response.json()
                content = result["choices"][0]["message"]["content"]
                
                # Parser le JSON
                try:
                    content = content.strip()
                    if content.startswith("```"):
                        content = content.split("```")[1]
                        if content.startswith("json"):
                            content = content[4:]
                    content = content.strip()
                    
                    parsed = json.loads(content)
                    return {
                        "is_good_deal": parsed.get("is_good_deal", False),
                        "has_defects": parsed.get("has_defects", False),
                        "defects_found": parsed.get("defects_found", []),
                        "is_right_product": parsed.get("is_right_product", True),
                        "recommendation": parsed.get("recommendation", ""),
                        "confidence": parsed.get("confidence", 0),
                        "discount_percent": discount_percent,
                        "ai_powered": True,
                    }
                except json.JSONDecodeError:
                    return self._fallback_deal_analysis(description, discount_percent)
            else:
                print(f"[!] DeepSeek API error: {response.status_code}")
                return self._fallback_deal_analysis(description, discount_percent)
                
        except Exception as e:
            print(f"[!] DeepSeek request failed: {e}")
            return self._fallback_deal_analysis(description, discount_percent)
    
    def _fallback_deal_analysis(self, description: str, discount_percent: float) -> Dict:
        """Fallback: analyse basique des mots-clés de défauts"""
        desc_lower = description.lower()
        
        defect_keywords = [
            "cassé", "casse", "hs", "ne fonctionne pas", "panne", "défaut",
            "pixel", "rayure", "fissure", "abîmé", "pour pièces", "défaillant",
            "ne marche pas", "bug", "freeze", "problème", "batterie gonflée"
        ]
        
        defects_found = [kw for kw in defect_keywords if kw in desc_lower]
        has_defects = len(defects_found) > 0
        
        return {
            "is_good_deal": discount_percent >= 30 and not has_defects,
            "has_defects": has_defects,
            "defects_found": defects_found,
            "is_right_product": True,
            "recommendation": "ÉVITER - défauts détectés" if has_defects else f"À VÉRIFIER - {discount_percent}% sous le prix médian",
            "confidence": 50,
            "discount_percent": discount_percent,
            "ai_powered": False,
        }
    
    def batch_compare(self, vinted_items: List, ebay_items: List, search_keyword: str, 
                      max_comparisons: int = 50) -> List[Tuple]:
        """
        Compare une liste d'items Vinted avec les items eBay
        Retourne les matches trouvés
        """
        matches = []
        comparisons_done = 0
        
        for v_item in vinted_items:
            if comparisons_done >= max_comparisons:
                break
                
            best_match = None
            best_score = 0
            
            # Trouver le meilleur match eBay pour cet item Vinted
            for e_item in ebay_items[:20]:  # Limiter pour rapidité
                result = self.compare_products(v_item.title, e_item.title, search_keyword)
                comparisons_done += 1
                
                if result["is_match"] and not result["is_accessory"]:
                    if result["confidence"] > best_score:
                        best_score = result["confidence"]
                        best_match = (v_item, e_item, result)
                
                if comparisons_done >= max_comparisons:
                    break
            
            if best_match:
                matches.append(best_match)
        
        return matches


# Test rapide
if __name__ == "__main__":
    api_key = "sk-1c55bfa1b3614ec8b9b09b0d73a1d18c"
    matcher = DeepSeekMatcher(api_key)
    
    # Test 1: Manette DualSense Edge
    result = matcher.compare_products(
        "Manette Sony DualSense Edge PS5",
        "SONY DualSense Edge Wireless Controller PS5",
        "DualSense Edge PS5"
    )
    print("Test 1 - Manette DualSense:")
    print(f"  Match: {result['is_match']}")
    print(f"  Accessoire: {result['is_accessory']}")
    print(f"  Raison: {result['reason']}")
    
    # Test 2: Câble (vrai accessoire)
    result2 = matcher.compare_products(
        "Câble USB pour DualSense Edge PS5",
        "SONY DualSense Edge Wireless Controller PS5",
        "DualSense Edge PS5"
    )
    print("\nTest 2 - Câble (accessoire):")
    print(f"  Match: {result2['is_match']}")
    print(f"  Accessoire: {result2['is_accessory']}")
    print(f"  Raison: {result2['reason']}")
