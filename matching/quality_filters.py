# -*- coding: utf-8 -*-
"""
QualityFilters - Filtres de qualité pour éviter les faux positifs
Exclut les accessoires, mauvais états, et vérifie la cohérence des prix
"""
import re
from typing import Optional


# =============================================================================
# MOTS-CLÉS D'ACCESSOIRES À EXCLURE
# =============================================================================
ACCESSORY_KEYWORDS = {
    # Housses et protections
    "housse", "funda", "coque", "case", "cover", "etui", "pochette", "sacoche",
    "protection", "protecteur", "bumper", "sleeve", "pouch", "carrying",
    
    # Supports et stands
    "stand", "support", "dock", "socle", "holder", "station", "base",
    
    # Films et écrans
    "film", "vitre", "verre", "trempe", "screen", "protector", "tempered",
    
    # Stickers et skins
    "skin", "sticker", "autocollant", "decal", "vinyl", "wrap",
    
    # Accessoires divers (NOTE: manette/controller sont des produits principaux, pas des accessoires)
    "stylet", "stylus", "pen", "grip", "poignee",
    "cable", "chargeur", "charger", "adaptateur", "adapter", "batterie",
    "battery", "alimentation", "power", "cord",
    
    # Pièces détachées
    "ecran", "lcd", "digitizer", "tactile", "shell", "bouton",
    "button", "gachette", "trigger", "joystick", "analog", "flex",
    "nappe", "ribbon", "speaker", "haut-parleur", "slot", "lecteur",
    
    # Boîtes et emballages (seuls)
    "boite seule", "box only", "emballage seul", "insert", "manuel seul", "notice seule",
}

# Mots qui DOIVENT être présents pour une console
CONSOLE_REQUIRED_KEYWORDS = {
    "console", "3ds", "ds", "switch", "gameboy", "game boy", "psp", "vita",
    "playstation", "ps1", "ps2", "ps3", "ps4", "ps5", "xbox", "wii", "gamecube",
    "nintendo", "sega", "megadrive", "dreamcast", "saturn", "n64",
}

# =============================================================================
# ÉTATS VINTED À EXCLURE (mauvais état)
# =============================================================================
BAD_CONDITIONS = {
    "satisfaisant",      # Peut être cassé/abîmé
    "acceptable",        # Dégradé
    "mauvais",
    "pour pièces",
    "pour pieces",
    "hs",                # Hors service
    "ne fonctionne pas",
    "casse", "cassé", "cassee",
    "defectueux", "défectueux",
    "panne", "en panne",
}

# États OK
GOOD_CONDITIONS = {
    "neuf avec étiquette",
    "neuf avec etiquette",
    "neuf sans étiquette",
    "neuf sans etiquette",
    "très bon état",
    "tres bon etat",
    "bon état",
    "bon etat",
}


def is_accessory(title: str) -> bool:
    """
    Vérifie si le titre correspond à un accessoire plutôt qu'au produit principal
    
    Args:
        title: Titre de l'annonce
        
    Returns:
        True si c'est un accessoire
    """
    title_lower = title.lower()
    
    # Vérifier si des mots-clés d'accessoires sont présents
    for keyword in ACCESSORY_KEYWORDS:
        # Recherche du mot entier (pas comme partie d'un autre mot)
        pattern = r'\b' + re.escape(keyword) + r'\b'
        if re.search(pattern, title_lower):
            return True
    
    return False


def is_bad_condition(condition: str, title: str = "", description: str = "") -> bool:
    """
    Vérifie si l'état de l'article est mauvais
    
    Args:
        condition: État Vinted (ex: "Satisfaisant", "Très bon état")
        title: Titre de l'annonce (pour détecter "cassé", "hs" etc.)
        description: Description (optionnel)
        
    Returns:
        True si l'état est mauvais
    """
    # Vérifier l'état officiel Vinted
    condition_lower = (condition or "").lower()
    for bad in BAD_CONDITIONS:
        if bad in condition_lower:
            return True
    
    # Vérifier le titre pour des indices
    title_lower = title.lower()
    for bad in BAD_CONDITIONS:
        if bad in title_lower:
            return True
    
    # Vérifier la description si fournie
    if description:
        desc_lower = description.lower()
        for bad in BAD_CONDITIONS:
            if bad in desc_lower:
                return True
    
    return False


def is_price_coherent(vinted_price: float, ebay_avg_price: float, 
                      min_ratio: float = 0.10) -> bool:
    """
    Vérifie si le prix Vinted est cohérent avec le prix eBay.
    Un article à 3€ ne peut pas être le même qu'une console à 100€.
    
    Args:
        vinted_price: Prix sur Vinted
        ebay_avg_price: Prix moyen sur eBay
        min_ratio: Ratio minimum acceptable (défaut: 10%)
        
    Returns:
        True si le prix est cohérent
    """
    if ebay_avg_price <= 0:
        return False
    
    ratio = vinted_price / ebay_avg_price
    
    # Le prix Vinted doit être au moins 10% du prix eBay
    # (sinon c'est probablement un accessoire ou une pièce)
    if ratio < min_ratio:
        return False
    
    # Note: on ne filtre pas les prix élevés car le calcul de profit s'en charge
    return True


def filter_item(
    title: str,
    condition: str = "",
    vinted_price: float = 0,
    ebay_avg_price: float = 0,
    description: str = ""
) -> tuple[bool, str]:
    """
    Filtre un article en appliquant toutes les vérifications
    
    Args:
        title: Titre de l'annonce
        condition: État de l'article
        vinted_price: Prix Vinted
        ebay_avg_price: Prix moyen eBay (pour vérification cohérence)
        description: Description (optionnel)
        
    Returns:
        Tuple (is_valid, reason) - True si l'article passe les filtres
    """
    # 1. Vérifier si c'est un accessoire
    if is_accessory(title):
        return False, "Accessoire détecté (pas le produit principal)"
    
    # 2. Vérifier l'état
    if is_bad_condition(condition, title, description):
        return False, "Mauvais état détecté"
    
    # 3. Vérifier la cohérence de prix (si prix eBay disponible)
    if ebay_avg_price > 0 and vinted_price > 0:
        if not is_price_coherent(vinted_price, ebay_avg_price):
            ratio = (vinted_price / ebay_avg_price) * 100
            return False, f"Prix incohérent ({ratio:.0f}% du prix eBay)"
    
    return True, "OK"


# Test si exécuté directement
if __name__ == "__main__":
    test_cases = [
        ("Nintendo 3DS XL Bleu - Console", "Très bon état", 75.0, 100.0),
        ("Funda Nintendo 3DS XL", "Très bon état", 3.0, 100.0),
        ("Stand Nintendo 3DS XL", "Très bon état", 10.0, 100.0),
        ("Housse pour Nintendo 3DS", "Neuf", 5.0, 100.0),
        ("Nintendo 3DS XL Bleu", "Satisfaisant", 45.0, 100.0),
        ("Nintendo 3DS XL Rouge", "Bon état", 80.0, 100.0),
        ("Chargeur Nintendo 3DS", "Neuf", 8.0, 100.0),
        ("Console Nintendo Switch", "Très bon état", 180.0, 250.0),
    ]
    
    print("Tests de filtrage de qualité:\n")
    for title, condition, vinted_price, ebay_price in test_cases:
        is_valid, reason = filter_item(title, condition, vinted_price, ebay_price)
        status = "✅" if is_valid else "❌"
        print(f"{status} {title}")
        print(f"   État: {condition}, Prix V: {vinted_price}€, Prix eBay: {ebay_price}€")
        print(f"   → {reason}\n")
