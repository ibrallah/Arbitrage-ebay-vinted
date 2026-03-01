# -*- coding: utf-8 -*-
"""
SmartMatcher - Algorithme de matching intelligent entre annonces Vinted et eBay
Utilise la normalisation de titres + distance de Levenshtein
"""
import re
import unicodedata
from typing import List, Tuple, Optional
from dataclasses import dataclass
from thefuzz import fuzz

import sys
sys.path.append('..')
from config import ARBITRAGE_CONFIG


# Mots à supprimer lors de la normalisation (bruit)
NOISE_WORDS = {
    # Français
    "vends", "vend", "à vendre", "urgent", "urgente", "occasion", "neuf", "neuve",
    "très", "bon", "état", "excellent", "parfait", "comme", "quasi",
    "envoi", "rapide", "possible", "négociable", "faire", "offre",
    "livraison", "gratuite", "incluse", "inclus", "avec", "sans",
    "vendu", "réservé", "dispo", "disponible",
    "tbe", "ttbe", "etat", "super", "mega", "top",
    
    # Anglais
    "for", "sale", "selling", "sold", "brand", "new", "used",
    "good", "condition", "great", "excellent", "like", "fast",
    "shipping", "free", "included", "with", "without",
    
    # Articles et prépositions
    "le", "la", "les", "un", "une", "des", "de", "du", "au", "aux",
    "et", "ou", "the", "a", "an", "of", "to", "in", "on",
}

# Pattern pour détecter les emojis
EMOJI_PATTERN = re.compile(
    "["
    "\U0001F600-\U0001F64F"  # emoticons
    "\U0001F300-\U0001F5FF"  # symbols & pictographs
    "\U0001F680-\U0001F6FF"  # transport & map symbols
    "\U0001F1E0-\U0001F1FF"  # flags
    "\U00002702-\U000027B0"
    "\U000024C2-\U0001F251"
    "]+",
    flags=re.UNICODE
)


@dataclass
class MatchResult:
    """Résultat d'un matching entre Vinted et eBay"""
    vinted_title: str
    ebay_title: str
    similarity_score: int
    normalized_vinted: str
    normalized_ebay: str


def remove_accents(text: str) -> str:
    """Supprime les accents d'un texte"""
    nfkd = unicodedata.normalize('NFKD', text)
    return ''.join(c for c in nfkd if not unicodedata.combining(c))


def remove_emojis(text: str) -> str:
    """Supprime les emojis d'un texte"""
    return EMOJI_PATTERN.sub('', text)


def normalize_title(title: str) -> str:
    """
    Normalise un titre pour la comparaison:
    - Minuscules
    - Suppression des accents
    - Suppression des emojis
    - Suppression des caractères spéciaux
    - Suppression des mots vides/bruit
    - Normalisation des espaces
    
    Args:
        title: Titre original
        
    Returns:
        Titre normalisé
    """
    if not title:
        return ""
    
    # Minuscules
    text = title.lower()
    
    # Suppression des emojis
    text = remove_emojis(text)
    
    # Suppression des accents
    text = remove_accents(text)
    
    # Suppression des caractères spéciaux (garder lettres, chiffres, espaces)
    text = re.sub(r'[^a-z0-9\s]', ' ', text)
    
    # Tokenization
    words = text.split()
    
    # Suppression des mots vides
    words = [w for w in words if w not in NOISE_WORDS and len(w) > 1]
    
    # Normalisation des espaces
    return ' '.join(words)


def calculate_similarity(title1: str, title2: str, use_normalization: bool = True) -> int:
    """
    Calcule le score de similarité entre deux titres (0-100)
    
    Args:
        title1: Premier titre
        title2: Deuxième titre  
        use_normalization: Appliquer la normalisation avant comparaison
        
    Returns:
        Score de similarité (0-100)
    """
    if use_normalization:
        title1 = normalize_title(title1)
        title2 = normalize_title(title2)
    
    if not title1 or not title2:
        return 0
    
    # Utilise plusieurs métriques de thefuzz et prend le meilleur score
    scores = [
        fuzz.ratio(title1, title2),
        fuzz.partial_ratio(title1, title2),
        fuzz.token_sort_ratio(title1, title2),
        fuzz.token_set_ratio(title1, title2),
    ]
    
    # On prend le score le plus élevé (meilleure chance de match)
    # Mais on pondère pour éviter les faux positifs
    max_score = max(scores)
    avg_score = sum(scores) / len(scores)
    
    # Score final = moyenne pondérée (favorise légèrement le max)
    final_score = int(0.6 * max_score + 0.4 * avg_score)
    
    return min(100, final_score)


def find_best_match(vinted_title: str, ebay_titles: List[str], 
                    threshold: int = None) -> Optional[Tuple[str, int]]:
    """
    Trouve le meilleur match pour un titre Vinted parmi les titres eBay
    
    Args:
        vinted_title: Titre de l'annonce Vinted
        ebay_titles: Liste des titres eBay à comparer
        threshold: Score minimum (défaut: config)
        
    Returns:
        Tuple (meilleur_titre_ebay, score) ou None si aucun match
    """
    threshold = threshold or ARBITRAGE_CONFIG["similarity_threshold"]
    
    best_match = None
    best_score = 0
    
    normalized_vinted = normalize_title(vinted_title)
    
    for ebay_title in ebay_titles:
        normalized_ebay = normalize_title(ebay_title)
        score = calculate_similarity(normalized_vinted, normalized_ebay, use_normalization=False)
        
        if score > best_score:
            best_score = score
            best_match = ebay_title
    
    if best_score >= threshold:
        return (best_match, best_score)
    
    return None


def find_all_matches(vinted_items: List, ebay_items: List, 
                     threshold: int = None) -> List[dict]:
    """
    Trouve tous les matches entre les listes Vinted et eBay
    
    Args:
        vinted_items: Liste d'objets VintedItem
        ebay_items: Liste d'objets EbaySoldItem
        threshold: Score minimum de similarité
        
    Returns:
        Liste de dicts avec vinted_item, matched_ebay_items, score
    """
    threshold = threshold or ARBITRAGE_CONFIG["similarity_threshold"]
    matches = []
    
    ebay_titles = [item.title for item in ebay_items]
    
    for vinted_item in vinted_items:
        normalized_vinted = normalize_title(vinted_item.title)
        matched_ebay = []
        
        for ebay_item in ebay_items:
            normalized_ebay = normalize_title(ebay_item.title)
            score = calculate_similarity(normalized_vinted, normalized_ebay, use_normalization=False)
            
            if score >= threshold:
                matched_ebay.append({
                    "ebay_item": ebay_item,
                    "score": score,
                })
        
        if matched_ebay:
            # Trier par score décroissant
            matched_ebay.sort(key=lambda x: x["score"], reverse=True)
            best_score = matched_ebay[0]["score"]
            
            matches.append({
                "vinted_item": vinted_item,
                "matched_ebay": matched_ebay,
                "best_score": best_score,
            })
    
    # Trier les résultats par meilleur score
    matches.sort(key=lambda x: x["best_score"], reverse=True)
    
    return matches


# Test rapide si exécuté directement
if __name__ == "__main__":
    # Tests de normalisation
    test_titles = [
        "🎮 VENDS Nintendo 3DS XL Bleu - Très Bon État !!!",
        "Nintendo 3DS XL console bleue occasion TBE",
        "3DS XL Bleu + chargeur + jeux",
        "Console Nintendo 3DS XL Rouge - État neuf",
    ]
    
    print("Tests de normalisation:")
    for title in test_titles:
        normalized = normalize_title(title)
        print(f"  '{title}' -> '{normalized}'")
    
    print("\n" + "="*50)
    print("Tests de similarité:")
    
    vinted = "Nintendo 3DS XL Bleu Très Bon État"
    ebay_titles = [
        "Nintendo 3DS XL Bleu + Chargeur",
        "Console Nintendo 3DS XL Rouge",
        "Nintendo Switch Lite",
        "3DS XL Bleue Bon État",
    ]
    
    for ebay in ebay_titles:
        score = calculate_similarity(vinted, ebay)
        print(f"  '{vinted}' vs '{ebay}' = {score}%")
