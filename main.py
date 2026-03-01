# -*- coding: utf-8 -*-
"""
Monster Arbitrage Bot - Point d'entrée principal
Bot d'arbitrage haute fréquence Vinted ↔ eBay

Usage:
    python main.py                  # Exécution unique
    python main.py --loop           # Exécution en boucle continue
    python main.py --keyword "PS5"  # Recherche personnalisée
"""
import argparse
import signal
import sys
import time
from datetime import datetime

from config import LOOP_CONFIG, SEARCH_CONFIG
from engine.arbitrage_engine import ArbitrageEngine
from notifications.discord_notifier import DiscordNotifier


# Flag pour arrêt gracieux
running = True


def signal_handler(signum, frame):
    """Gestionnaire de signal pour arrêt gracieux"""
    global running
    print("\n[!] Signal d'arrêt reçu. Fermeture en cours...")
    running = False


def print_banner():
    """Affiche la bannière du bot"""
    banner = """
    ╔══════════════════════════════════════════════════════════════╗
    ║                                                              ║
    ║   ███╗   ███╗ ██████╗ ███╗   ██╗███████╗████████╗███████╗   ║
    ║   ████╗ ████║██╔═══██╗████╗  ██║██╔════╝╚══██╔══╝██╔════╝   ║
    ║   ██╔████╔██║██║   ██║██╔██╗ ██║███████╗   ██║   █████╗     ║
    ║   ██║╚██╔╝██║██║   ██║██║╚██╗██║╚════██║   ██║   ██╔══╝     ║
    ║   ██║ ╚═╝ ██║╚██████╔╝██║ ╚████║███████║   ██║   ███████╗   ║
    ║   ╚═╝     ╚═╝ ╚═════╝ ╚═╝  ╚═══╝╚══════╝   ╚═╝   ╚══════╝   ║
    ║                                                              ║
    ║              🤖 ARBITRAGE BOT - Vinted ↔ eBay 🤖             ║
    ║                                                              ║
    ╚══════════════════════════════════════════════════════════════╝
    """
    print(banner)


def run_single(keyword: str = None, ebay_app_id: str = None):
    """
    Exécute un scan unique
    
    Args:
        keyword: Mot-clé de recherche
        ebay_app_id: ID de l'app eBay
    """
    print_banner()
    print(f"[*] Mode: Exécution unique")
    print(f"[*] Recherche: '{keyword or SEARCH_CONFIG['keyword']}'")
    print(f"[*] Heure: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    
    engine = ArbitrageEngine(ebay_app_id=ebay_app_id)
    result = engine.run_once(keyword)
    
    print("\n" + "="*60)
    print("📈 STATISTIQUES FINALES")
    print("="*60)
    print(f"   Annonces scannées: {result['stats']['scanned']}")
    print(f"   Correspondances: {result['stats']['matches']}")
    print(f"   Opportunités: {result['stats']['opportunities']}")
    print(f"   Alertes envoyées: {result['stats']['alerts_sent']}")
    print("="*60 + "\n")
    
    return result


def run_loop(keyword: str = None, interval_minutes: int = None, ebay_app_id: str = None):
    """
    Exécute le bot en boucle continue
    
    Args:
        keyword: Mot-clé de recherche
        interval_minutes: Intervalle entre les scans
        ebay_app_id: ID de l'app eBay
    """
    global running
    
    # Configuration des signaux pour arrêt gracieux
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    interval = (interval_minutes or LOOP_CONFIG["interval_minutes"]) * 60
    
    print_banner()
    print(f"[*] Mode: Boucle continue")
    print(f"[*] Recherche: '{keyword or SEARCH_CONFIG['keyword']}'")
    print(f"[*] Intervalle: {interval // 60} minutes")
    print(f"[*] Appuyez sur Ctrl+C pour arrêter\n")
    
    # Initialiser le moteur
    engine = ArbitrageEngine(ebay_app_id=ebay_app_id)
    discord = DiscordNotifier()
    
    # Notification de démarrage
    discord.send_status_update(
        f"🚀 Bot démarré en mode boucle\n"
        f"📍 Recherche: {keyword or SEARCH_CONFIG['keyword']}\n"
        f"⏰ Intervalle: {interval // 60} min",
        status="success"
    )
    
    scan_count = 0
    
    while running:
        try:
            scan_count += 1
            print(f"\n{'#'*60}")
            print(f"# SCAN #{scan_count} - {datetime.now().strftime('%H:%M:%S')}")
            print(f"{'#'*60}\n")
            
            result = engine.run_once(keyword)
            
            if running:
                print(f"\n[*] Prochain scan dans {interval // 60} minutes...")
                
                # Attente avec vérification du flag
                for _ in range(interval):
                    if not running:
                        break
                    time.sleep(1)
                    
        except Exception as e:
            print(f"[!] Erreur lors du scan: {e}")
            discord.send_status_update(f"❌ Erreur: {str(e)[:100]}", status="error")
            
            if running:
                print("[*] Nouvelle tentative dans 60 secondes...")
                time.sleep(60)
    
    # Notification d'arrêt
    discord.send_status_update(
        f"🛑 Bot arrêté après {scan_count} scans",
        status="warning"
    )
    
    print("\n[+] Bot arrêté proprement.")


def main():
    """Point d'entrée principal avec parsing des arguments"""
    parser = argparse.ArgumentParser(
        description="Monster Arbitrage Bot - Détection d'opportunités Vinted ↔ eBay",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    parser.add_argument(
        "--keyword", "-k",
        type=str,
        default=None,
        help=f"Mot-clé de recherche (défaut: {SEARCH_CONFIG['keyword']})"
    )
    
    parser.add_argument(
        "--loop", "-l",
        action="store_true",
        help="Exécute le bot en boucle continue"
    )
    
    parser.add_argument(
        "--interval", "-i",
        type=int,
        default=None,
        help=f"Intervalle entre les scans en minutes (défaut: {LOOP_CONFIG['interval_minutes']})"
    )
    
    parser.add_argument(
        "--ebay-app-id",
        type=str,
        default=None,
        help="ID de l'application eBay Developer"
    )
    
    parser.add_argument(
        "--test-discord",
        action="store_true",
        help="Envoie un message test sur Discord et quitte"
    )
    
    args = parser.parse_args()
    
    # Mode test Discord
    if args.test_discord:
        print("[*] Test du webhook Discord...")
        discord = DiscordNotifier()
        success = discord.send_status_update(
            "🧪 Test de connexion Discord réussi!",
            status="success"
        )
        print(f"[{'+'if success else '!'}] Test {'réussi' if success else 'échoué'}")
        return
    
    # Exécution
    if args.loop:
        run_loop(
            keyword=args.keyword,
            interval_minutes=args.interval,
            ebay_app_id=args.ebay_app_id
        )
    else:
        run_single(
            keyword=args.keyword,
            ebay_app_id=args.ebay_app_id
        )


if __name__ == "__main__":
    main()
