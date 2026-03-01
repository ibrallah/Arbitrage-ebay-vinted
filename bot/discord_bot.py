# -*- coding: utf-8 -*-
"""
Monster Discord Bot - Bot interactif pour l'arbitrage Vinted ↔ eBay
Commandes slash pour scanner, surveiller et analyser les opportunités
"""
import discord
from discord import app_commands
from discord.ext import commands, tasks
import asyncio
import sys
import os
from datetime import datetime
from typing import Optional, Dict, List

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import DISCORD_CONFIG, VINTED_CONFIG
from engine.arbitrage_engine import ArbitrageEngine
from notifications.discord_notifier import DiscordNotifier


class MonsterBot(commands.Bot):
    """Bot Discord Monster pour l'arbitrage"""
    
    def __init__(self):
        intents = discord.Intents.default()
        # Note: message_content intent n'est pas nécessaire pour les slash commands
        
        super().__init__(
            command_prefix="!",
            intents=intents,
            description="Monster Bot - Arbitrage Vinted ↔ eBay"
        )
        
        # État du bot
        self.watching: Dict[str, asyncio.Task] = {}  # keyword -> task
        self.engine = None
        self.scan_channel = None
        self.log_channel = None
        
    async def setup_hook(self):
        """Configuration initiale du bot"""
        # Ajouter les commandes
        self.tree.add_command(scan_command)
        self.tree.add_command(watch_command)
        self.tree.add_command(stop_command)
        self.tree.add_command(status_command)
        self.tree.add_command(keywords_command)
        self.tree.add_command(monitor_command)  # Surveillance temps réel
        self.tree.add_command(vinted_command)   # Vinted Watcher simple
        
        # Sync les commandes avec Discord
        await self.tree.sync()
        print("[+] Commandes slash synchronisées")
        
    async def on_ready(self):
        """Appelé quand le bot est connecté"""
        print(f"\n{'='*50}")
        print(f"🤖 Monster Bot connecté!")
        print(f"   Nom: {self.user.name}")
        print(f"   ID: {self.user.id}")
        print(f"   Serveurs: {len(self.guilds)}")
        print(f"{'='*50}\n")
        
        # Initialiser le moteur d'arbitrage
        self.engine = ArbitrageEngine()
        
        # Changer le statut
        await self.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="les opportunités 💰"
            )
        )


# Instance globale du bot
bot = MonsterBot()


# =============================================================================
# COMMANDES SLASH
# =============================================================================

@app_commands.command(name="scan", description="Lance un scan d'arbitrage pour un produit")
@app_commands.describe(keyword="Mot-clé de recherche (ex: Nintendo 3DS XL)")
async def scan_command(interaction: discord.Interaction, keyword: str):
    """Lance un scan unique d'arbitrage"""
    try:
        await interaction.response.defer(thinking=True)
    except discord.errors.NotFound:
        # Interaction déjà expirée, ignorer
        return
    
    try:
        # Réinitialiser les stats du moteur
        if bot.engine:
            bot.engine.stats = {
                "scanned": 0, "matches": 0, "filtered_out": 0,
                "opportunities": 0, "alerts_sent": 0
            }
        
        embed = discord.Embed(
            title="🔍 Scan en cours...",
            description=f"Recherche: **{keyword}**\nCela peut prendre 30-60 secondes...",
            color=discord.Color.blue()
        )
        await interaction.followup.send(embed=embed)
        
        # Exécuter le scan dans un thread séparé
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None, 
            lambda: bot.engine.run_once(keyword)
        )
        
        # Envoyer le résumé
        embed = discord.Embed(
            title="📊 Scan Terminé",
            color=discord.Color.green() if result["opportunities_found"] > 0 else discord.Color.orange()
        )
        embed.add_field(name="🔍 Mot-clé", value=keyword, inline=True)
        embed.add_field(name="📋 Annonces scannées", value=str(result["stats"]["scanned"]), inline=True)
        embed.add_field(name="🔗 Correspondances", value=str(result["stats"]["matches"]), inline=True)
        embed.add_field(name="💰 Opportunités", value=str(result["opportunities_found"]), inline=True)
        embed.add_field(name="📱 Alertes envoyées", value=str(result["alerts_sent"]), inline=True)
        embed.set_footer(text=f"Monster Bot • {datetime.now().strftime('%H:%M:%S')}")
        
        await interaction.channel.send(embed=embed)
        
    except Exception as e:
        try:
            embed = discord.Embed(
                title="❌ Erreur",
                description=f"```{str(e)[:200]}```",
                color=discord.Color.red()
            )
            await interaction.followup.send(embed=embed)
        except:
            print(f"[!] Erreur scan: {e}")


@app_commands.command(name="watch", description="Surveille un produit en continu (scan toutes les X minutes)")
@app_commands.describe(
    keyword="Mot-clé de recherche",
    interval="Intervalle entre les scans en minutes (défaut: 5)"
)
async def watch_command(
    interaction: discord.Interaction, 
    keyword: str, 
    interval: Optional[int] = 5
):
    """Lance une surveillance continue"""
    if keyword in bot.watching:
        await interaction.response.send_message(
            f"⚠️ `{keyword}` est déjà surveillé. Utilisez `/stop {keyword}` d'abord.",
            ephemeral=True
        )
        return
    
    await interaction.response.send_message(
        f"👁️ Surveillance démarrée pour **{keyword}** (scan toutes les {interval} min)\n"
        f"Utilisez `/stop {keyword}` pour arrêter."
    )
    
    # Créer la tâche de surveillance
    async def watch_loop():
        while True:
            try:
                # Exécuter le scan
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(
                    None,
                    lambda: bot.engine.run_once(keyword)
                )
                # Réinitialiser les stats pour le prochain scan
                bot.engine.stats = {
                    "scanned": 0, "matches": 0, "filtered_out": 0,
                    "opportunities": 0, "alerts_sent": 0
                }
            except Exception as e:
                print(f"[!] Erreur watch {keyword}: {e}")
            
            await asyncio.sleep(interval * 60)
    
    task = asyncio.create_task(watch_loop())
    bot.watching[keyword] = task


@app_commands.command(name="stop", description="Arrête la surveillance d'un produit")
@app_commands.describe(keyword="Mot-clé à arrêter (ou 'all' pour tout arrêter)")
async def stop_command(interaction: discord.Interaction, keyword: str):
    """Arrête une surveillance"""
    if keyword.lower() == "all":
        for kw, task in bot.watching.items():
            task.cancel()
        count = len(bot.watching)
        bot.watching.clear()
        await interaction.response.send_message(f"🛑 {count} surveillance(s) arrêtée(s)")
        return
    
    if keyword not in bot.watching:
        await interaction.response.send_message(
            f"⚠️ `{keyword}` n'est pas surveillé.",
            ephemeral=True
        )
        return
    
    bot.watching[keyword].cancel()
    del bot.watching[keyword]
    await interaction.response.send_message(f"🛑 Surveillance de **{keyword}** arrêtée")


@app_commands.command(name="status", description="Affiche le statut du bot")
async def status_command(interaction: discord.Interaction):
    """Affiche le statut du bot"""
    embed = discord.Embed(
        title="🤖 Monster Bot Status",
        color=discord.Color.blue()
    )
    
    # Surveillances actives
    if bot.watching:
        watch_list = "\n".join([f"• {kw}" for kw in bot.watching.keys()])
    else:
        watch_list = "Aucune"
    
    embed.add_field(name="👁️ Surveillances actives", value=watch_list, inline=False)
    embed.add_field(name="🖥️ Serveurs", value=str(len(bot.guilds)), inline=True)
    embed.add_field(name="⏱️ Uptime", value="En ligne", inline=True)
    
    # Token Vinted status
    try:
        import base64
        import json
        token_parts = VINTED_CONFIG["access_token"].split(".")
        if len(token_parts) >= 2:
            payload = json.loads(base64.b64decode(token_parts[1] + "=="))
            exp = payload.get("exp", 0)
            exp_time = datetime.fromtimestamp(exp)
            remaining = exp_time - datetime.now()
            if remaining.total_seconds() > 0:
                status = f"✅ Valide ({int(remaining.total_seconds() // 60)} min)"
            else:
                status = "❌ Expiré"
        else:
            status = "⚠️ Inconnu"
    except:
        status = "⚠️ Erreur"
    
    embed.add_field(name="🔑 Token Vinted", value=status, inline=True)
    embed.set_footer(text=f"Monster Bot v2.0 • {datetime.now().strftime('%d/%m/%Y %H:%M')}")
    
    await interaction.response.send_message(embed=embed)


@app_commands.command(name="keywords", description="Affiche les mots-clés populaires à surveiller")
async def keywords_command(interaction: discord.Interaction):
    """Suggère des mots-clés populaires"""
    embed = discord.Embed(
        title="💡 Mots-clés suggérés pour l'arbitrage",
        color=discord.Color.gold()
    )
    
    categories = {
        "🎮 Gaming": ["Nintendo Switch", "PS5", "Xbox Series X", "Nintendo 3DS XL", "Steam Deck"],
        "📱 Tech": ["iPhone 13", "iPhone 14", "AirPods Pro", "MacBook Pro", "iPad Pro"],
        "👟 Sneakers": ["Nike Air Jordan 1", "Yeezy", "Nike Dunk Low", "New Balance 550"],
        "👜 Luxe": ["Louis Vuitton", "Gucci", "Chanel", "Hermès"],
    }
    
    for category, keywords in categories.items():
        embed.add_field(
            name=category,
            value="\n".join([f"• `{kw}`" for kw in keywords]),
            inline=True
        )
    
    embed.set_footer(text="Utilisez /scan <keyword> ou /watch <keyword>")
    await interaction.response.send_message(embed=embed)


@app_commands.command(name="monitor", description="🔴 Surveillance temps réel - Détecte uniquement les NOUVELLES annonces")
@app_commands.describe(
    keyword="Mot-clé de recherche",
    interval="Intervalle entre les scans en secondes (défaut: 60)"
)
async def monitor_command(
    interaction: discord.Interaction,
    keyword: str,
    interval: Optional[int] = 60
):
    """Lance la surveillance temps réel - détecte uniquement les nouvelles annonces"""
    if keyword in bot.watching:
        await interaction.response.send_message(
            f"⚠️ `{keyword}` est déjà surveillé. Utilisez `/stop {keyword}` d'abord.",
            ephemeral=True
        )
        return
    
    await interaction.response.send_message(
        f"🔴 **Surveillance TEMPS RÉEL** démarrée pour **{keyword}**!\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"⏱️ Vérification toutes les **{interval} secondes**\n"
        f"🆕 Seules les **nouvelles annonces** seront signalées\n"
        f"🛑 `/stop {keyword}` pour arrêter"
    )
    
    # Importer le moniteur temps réel
    from engine.realtime_monitor import RealTimeMonitor
    
    # Callback pour envoyer les alertes Discord
    async def send_discord_alert(opp):
        try:
            notifier = DiscordNotifier()
            notifier.send_opportunity_alert(
                title=f"🆕 {opp['item'].title}",
                vinted_price=opp['item'].price,
                ebay_avg_price=opp['ebay_price'],
                estimated_profit=opp['profit'],
                confidence_score=int(opp['roi']),
                vinted_url=opp['item'].url,
                ebay_search_url=f"https://www.ebay.fr/sch/i.html?_nkw={keyword.replace(' ', '+')}&LH_Sold=1",
                additional_info={"🆕 TEMPS RÉEL": "Nouvelle annonce détectée"}
            )
        except Exception as e:
            print(f"[!] Erreur alerte Discord: {e}")
    
    # Créer la tâche de monitoring
    async def monitor_loop():
        monitor = RealTimeMonitor()
        seen_ids = set()
        
        while True:
            try:
                loop = asyncio.get_event_loop()
                result = await loop.run_in_executor(
                    None,
                    lambda: monitor._scan_for_new(keyword)
                )
            except Exception as e:
                print(f"[!] Erreur monitor {keyword}: {e}")
            
            await asyncio.sleep(interval)
    
    task = asyncio.create_task(monitor_loop())
    bot.watching[keyword] = task


# Webhook dédié pour le Vinted Watcher
VINTED_WATCHER_WEBHOOK = "https://discord.com/api/webhooks/1456075161232085124/1-FXX5mxXEv1wBYEGYCpDpOQ-bWYwFgsXEmSITXEJdfpRL7HqjppjIw449NsXIAp8xOP"


@app_commands.command(name="vinted", description="👁️ Surveillance Vinted simple (sans eBay) vers webhook dédié")
@app_commands.describe(
    action="start pour démarrer, stop pour arrêter",
    keyword="Mot-clé à surveiller (pour start)",
    interval="Intervalle en secondes (défaut: 30)",
    prix_max="Prix maximum en € (optionnel, ex: 50)"
)
@app_commands.choices(action=[
    app_commands.Choice(name="▶️ Démarrer", value="start"),
    app_commands.Choice(name="⏹️ Arrêter", value="stop"),
])
async def vinted_command(
    interaction: discord.Interaction,
    action: str,
    keyword: Optional[str] = None,
    interval: Optional[int] = 30,
    prix_max: Optional[int] = None
):
    """Démarre ou arrête le Vinted Watcher simple"""
    
    if action == "stop":
        # Arrêter le watcher Vinted
        if "vinted_watcher" in bot.watching:
            bot.watching["vinted_watcher"].cancel()
            del bot.watching["vinted_watcher"]
            await interaction.response.send_message("⏹️ **Vinted Watcher arrêté**")
        else:
            await interaction.response.send_message("⚠️ Aucun Vinted Watcher actif", ephemeral=True)
        return
    
    # Action = start
    if not keyword:
        await interaction.response.send_message("❌ Spécifie un mot-clé : `/vinted start Nike`", ephemeral=True)
        return
    
    if "vinted_watcher" in bot.watching:
        await interaction.response.send_message(
            "⚠️ Un Vinted Watcher est déjà actif. Utilise `/vinted stop` d'abord.",
            ephemeral=True
        )
        return
    
    # Message avec prix_max si défini
    prix_info = f"💰 Prix max: **{prix_max}€**\n" if prix_max else ""
    await interaction.response.send_message(
        f"👁️ **Vinted Watcher démarré !**\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🔍 Mot-clé: **{keyword}**\n"
        f"⏱️ Intervalle: **{interval}s**\n"
        f"{prix_info}"
        f"📢 Alertes → Webhook dédié\n"
        f"🛑 `/vinted stop` pour arrêter"
    )
    
    # Importer le watcher
    from engine.vinted_watcher import VintedWatcher
    
    async def watcher_loop():
        watcher = VintedWatcher(webhook_url=VINTED_WATCHER_WEBHOOK)
        seen_ids = set()
        first_scan = True
        
        while True:
            try:
                loop = asyncio.get_event_loop()
                
                # Exécuter le scan dans un thread
                def do_scan():
                    items = watcher.scraper.search(keyword, max_results=50)
                    new_items = []
                    filtered_count = 0
                    for item in items:
                        # Filtrer par prix si prix_max défini
                        if prix_max and item.price > prix_max:
                            filtered_count += 1
                            continue
                        
                        if item.id not in seen_ids:
                            seen_ids.add(item.id)
                            if not first_scan:
                                new_items.append(item)
                                watcher.send_vinted_alert(item)
                    return len(items), len(new_items), first_scan, filtered_count
                
                total, new_count, was_first, filtered = await loop.run_in_executor(None, do_scan)
                
                if was_first:
                    msg = f"[vinted] {total} annonces initiales chargées pour '{keyword}'"
                    if prix_max:
                        msg += f" ({filtered} filtrées > {prix_max}€)"
                    print(msg)
                    first_scan = False
                elif new_count > 0:
                    print(f"[vinted] {new_count} nouvelle(s) annonce(s) pour '{keyword}'")
                
            except Exception as e:
                print(f"[!] Erreur Vinted Watcher: {e}")
            
            await asyncio.sleep(interval)
    
    task = asyncio.create_task(watcher_loop())
    bot.watching["vinted_watcher"] = task


# =============================================================================
# POINT D'ENTRÉE
# =============================================================================

def run():
    """Lance le bot Discord"""
    token = DISCORD_CONFIG.get("bot_token")
    if not token:
        print("[!] ERREUR: Bot token Discord non configuré dans config.py")
        return
    
    print("[*] Démarrage du Monster Bot...")
    bot.run(token)


if __name__ == "__main__":
    run()
