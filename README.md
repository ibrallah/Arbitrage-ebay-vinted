# Arbitrage Engine

Arbitrage Engine est un outil d'automatisation conçu pour identifier des opportunités d'arbitrage entre différentes plateformes de revente, ciblant principalement l'achat sur Vinted et la revente sur eBay.

## Fonctionnement

Le système est structuré autour d'un pipeline de traitement en plusieurs étapes :

1. Extraction des données : Scrape les nouvelles annonces sur Vinted en fonction de mots-clés prédéfinis.
2. Analyse du marché cible : Récupère l'historique des ventes complétées sur eBay (via Playwright) afin de calculer le prix de vente médian réel et la vélocité de vente (Sell-Through Rate).
3. Mise en correspondance et calculs financiers : Compare les annonces et calcule le profit net estimé. Le calcul prend en considération le prix d'achat, les frais de port, la protection acheteur Vinted et les commissions eBay (environ 13%).
4. Validation par IA : Fait appel à un algorithme de vérification (DeepSeek) pour lire les descriptions, s'assurer que les deux produits sont parfaitement identiques, exclure les pièces détachées ou accessoires, et confirmer qu'il ne s'agit pas d'annonces trompeuses.
5. Distribution des alertes : Transmet les opportunités qualifiées directement sur un canal Discord. Chaque alerte contient les liens vers les annonces, le score de confiance, ainsi que le retour sur investissement (ROI) estimé.

## Composants de l'application

- engine/ : Le moteur central qui coordonne les différentes étapes du processus.
- scrapers/ : Les scripts d'extraction de données pour Vinted et eBay.
- matching/ : Les fonctions de filtrage de qualité et l'intégration de la validation par IA.
- notifications/ : L'interface de communication textuelle (actuellement via Discord).

## Installation et configuration

Le système s'attend à lire un fichier config.py à la racine du projet qui doit contenir :
- Les mots-clés de recherche
- Le pourcentage de rentabilité minimum attendu
- Les accès API (pour DeepSeek)
- L'URL du webhook Discord pour la réception des alertes
