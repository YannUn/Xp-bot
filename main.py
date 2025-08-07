import discord
from discord.ext import commands
from dotenv import load_dotenv
import json
import os
from datetime import datetime, timedelta
BOOSTS_FILE = "boosts.json"
load_dotenv()

def load_boosts():
    if os.path.exists(BOOSTS_FILE):
        with open(BOOSTS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_boosts(data):
    with open(BOOSTS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)

def get_boost_for_user(user_id):
    boosts = load_boosts()
    entry = boosts.get(str(user_id))
    if not entry:
        return None

    start = datetime.strptime(entry["start_date"], "%Y-%m-%d %H:%M:%S")
    duration = entry["duration_days"]
    end = start + timedelta(days=duration)

    if datetime.now() <= end:
        return {
            "multiplier": entry["multiplier"],
            "start_date": entry["start_date"],
            "end_date": end.strftime("%Y-%m-%d %H:%M:%S")
        }
    return None  # Boost expiré
LOG_FILE = "verif_log.json"

def load_log():
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}  # ⬅️ retour par défaut : liste vide
def save_log(data):
    with open(LOG_FILE, "w") as f:
        json.dump(data, f, indent=4)

def log_image(message, url):
    print(f"[DEBUG] Logging image: {url} for {message.author.name}")

    log_data = load_log()

    # Garde uniquement les 10 derniers logs de CET utilisateur
    logs_for_user = [u for u in log_data if log_data[u].get("author_id") == message.author.id]

    if len(logs_for_user) >= 10:
        oldest = sorted(logs_for_user, key=lambda u: log_data[u]["timestamp"])[0]
        print(f"[DEBUG] Removing the Oldest Image : {oldest}")
        del log_data[oldest]

    log_data[url] = {
        "author": message.author.name,
        "author_id": message.author.id,
        "mentions": [m.name for m in message.mentions],
        "mentions_id": [m.id for m in message.mentions],
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

    print(f"[DEBUG] Sauvegarde de {len(log_data)} entrées dans verif_log.json")
    save_log(log_data)

# --- Configuration ---
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)

DATA_FILE = "data.json"


# --- Fonctions pour gérer les données XP ---
def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r") as f:
            return json.load(f)
    return {}


def save_data(data):
    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=4)


# Dictionnaire des paliers de niveau
LEVEL_THRESHOLDS = [
    (0, 5, 15),     # Niveaux 0 à 4 → 15 XP chacun
    (5, 15, 20),    # Niveaux 5 à 14 → 20 XP chacun
    (15, 25, 25),   # Niveaux 15 à 24 → 25 XP chacun
    (25, 35, 35),   # Niveaux 25 à 34 → 35 XP chacun
    (35, 50, 40),   # Niveaux 35 à 49 → 40 XP chacun
    (50, 60, 45),   # Niveaux 50 à 59 → 45 XP chacun
    (60, 75, 60),   # Niveaux 60 à 74 → 60 XP chacun
    (75, 1000, 100) # Niveaux 75+ → 100 XP chacun
]

ROLE_BY_LEVEL = {
    0: "Recruit",                  # Aucun privilège
    5: "Apprentice",              # +Envoyer des images
    15: "SwordsMan",              # +Envoyer vidéos et liens
    25: "Master",                 # +Créer salons vocaux temporaires
    35: "Templar",                # +Appliquer pour être professeur
    50: "Loyalist",               # +Peut candidater pour Commandant (si Warlord)
    60: "Legend",                 # +Accès à un salon privé (admin)
    75: "Myth"                    # +Candidater pour Lord (avec approbation)
}
def get_level_from_xp(xp):
    level = 0
    remaining_xp = xp

    for start, end, xp_per_level in LEVEL_THRESHOLDS:
        for _ in range(start, end):
            if remaining_xp >= xp_per_level:
                remaining_xp -= xp_per_level
                level += 1
            else:
                return level, remaining_xp
    return level,0  # Max level atteint


async def assign_role(member, level):
    guild = member.guild
    current_roles = [r.name for r in member.roles]

    # Supprimer les anciens rôles XP
    for lvl, role_name in ROLE_BY_LEVEL.items():
        role = discord.utils.get(guild.roles, name=role_name)
        if role and role.name in current_roles:
            await member.remove_roles(role)

    # Ajouter le bon rôle correspondant au niveau atteint
    for lvl in sorted(ROLE_BY_LEVEL.keys(), reverse=True):
        if level >= lvl:
            role_name = ROLE_BY_LEVEL[lvl]
            role = discord.utils.get(guild.roles, name=role_name)
            if role:
                await member.add_roles(role)
            break

def update_user_level(user_id, amount, remove=False):
    data = load_data()
    if user_id not in data:
        data[user_id] = {}

    user_data = data[user_id]
    user_data.setdefault("xp", 0)
    user_data.setdefault("level", 0)
    user_data.setdefault("total_xp", 0)

    if remove:
        user_data["total_xp"] = max(0, user_data["total_xp"] - amount)
    else:
        user_data["total_xp"] += amount

    new_level, remaining_xp = get_level_from_xp(user_data["total_xp"])
    user_data["level"] = new_level
    user_data["xp"] = remaining_xp  # XP restant dans le niveau actuel

    save_data(data)
    return new_level, remaining_xp


@bot.command()
@commands.has_permissions(manage_messages=True)
async def removexp(ctx, member: discord.Member, amount: int, *, reason: str):
    new_level, new_xp = update_user_level(str(member.id), amount, remove=True)
    await assign_role(member, new_level)

    await ctx.send(
        f"⚠️ {member.display_name} has **lost {amount} XP**.\n"
        f"📉 **New Level :** {new_level} with {new_xp} XP.\n"
        f"📌 **Reason :** {reason}"
    )

    verif_channel = discord.utils.get(ctx.guild.text_channels, name="verif")
    if verif_channel:
        await verif_channel.send(
            f"⚠️ {member.mention}, You have been punish for the reason: **{reason}**.\n"
            f"You lost**{amount} XP**."
        )

@bot.command()
@commands.has_permissions(manage_messages=True)
async def resetxp(ctx, member: discord.Member):
    data = load_data()
    data[str(member.id)] = {"xp": 0, "level": 0, "total_xp": 0}
    save_data(data)
    await ctx.send(f"🔁 XP of {member.display_name} has been reset.")

@bot.command()
async def role(ctx, member: discord.Member = None):
    if member is None:
        member = ctx.author
    data = load_data().get(str(member.id), {"xp": 0, "level": 0})
    level = data.get("level", 0)
    await assign_role(member, level)
    await ctx.send(f"🎭 Vérification done for {member.display_name}.\nRôle updated for the Level accounted {level}.")

# --- Commande pour voir son XP ---
@bot.command()
async def xp(ctx, member: discord.Member = None):
    if member is not None and not ctx.author.guild_permissions.manage_messages:
        await ctx.send("🔒 You don't have permission to view another member's XP.")
        return

    if member is None:
        member = ctx.author

    data = load_data()
    user = data.get(str(member.id), {})
    user.setdefault("xp", 0)
    user.setdefault("level", 0)
    user.setdefault("total_xp", 0)

    await ctx.send(
        f"📊 {member.display_name} is level {user['level']} with {user['xp']} XP (Total : {user['total_xp']} XP)."
    )
@bot.command(name="help")
async def help_user(ctx):
    await ctx.send(
        "**🧭 Help Menu — User Commands**\n"
        "`!xp` → Shows your own XP only. You cannot view others’ XP.\n"
        "`!role` → Updates your level-based role manually.\n"
        "`!rank` → Shows your global XP ranking.\n"
        "\n🔒 More commands are reserved for moderators."
    )

# --- Commande admin pour ajouter de l'XP ---

@bot.command()
@commands.has_permissions(manage_guild=True)
async def xpadd(ctx, member: discord.Member, amount: int):
    new_level, remaining_xp = update_user_level(str(member.id), amount)
    await assign_role(member, new_level)
    await ctx.send(f"✅ {member.display_name} received {amount} XP. He is now level {new_level} with {remaining_xp} XP.")

    verif_channel = discord.utils.get(ctx.guild.text_channels, name="verif")
    if verif_channel:
        await verif_channel.send(f"🎉 {member.mention}, Your mission has benn validated ! You received **{amount} XP**.")
@bot.check
async def globally_block_commands(ctx):
    allowed_channels = ["verif", "moderateur-verif"]
    return ctx.channel.name in allowed_channels
@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("🚫 You dont have the permission to use this command.")
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send("❌ An argument is Missing in the command.")
    elif isinstance(error, commands.CommandNotFound):
        pass  # Tu peux aussi ajouter un message ici si tu veux
    else:
        raise error  # Pour ne pas cacher les erreurs inattendues
@bot.event
async def on_message(message):
    print(f"[DEBUG] Image received from {message.author}: {message.content}")

    await bot.process_commands(message)  # très important pour que les commandes continuent de fonctionner
    if message.channel.name != "verif":
        return
    if message.author.bot:
        return



    if not message.attachments:
        return

    mod_channel = discord.utils.get(message.guild.text_channels, name="modérateur-verif")
    if mod_channel:
        mentions = [user.mention for user in message.mentions]
        mention_text = f"**Participants :** {' '.join(mentions)}" if mentions else "No participant mentioned."

        for attachment in message.attachments:
            if attachment.content_type and attachment.content_type.startswith("image/"):
                file = await attachment.to_file()
                url = attachment.url

                await mod_channel.send(
                    f"📝 New Verification {message.author.mention} in {message.channel.mention} :\n{mention_text}\n📎 **Lien image :** {url}",
                    file=file
                )

                await message.channel.send("✅ Your proof has been sent to the moderator for the verification, please wait.")

                # 🔐 Ajout dans l'historique
                try:
                    log_image(message, url)
                except Exception as e:
                    print(f"[ERREUR] lors du log de l'image : {e}")

                return
@bot.command(name="modhelp")
@commands.has_permissions(manage_messages=True)
async def help_moderators(ctx):
    await ctx.send(
        "**🛡️ Moderator Commands**\n"
        "`!xp @member` → View someone’s XP.\n"
        "`!xpadd @member amount` → Add XP.\n"
        "`!removexp @member amount reason` → Remove XP.\n"
        "`!resetxp @member` → Reset XP.\n"
        "`!setlevel @member level` → Set level manually.\n"
        "`!recalc @member` → Recalculate level from total XP.\n"
        "`!refuse @member reason` → Refuse a verification.\n"
        "`!checkverif url` → Check if an image was already used.\n"
        "`!history @member` → View verification history.\n"
        "`!boost_add @member multiplier duration` → Add XP boost.\n"
        "`!boost_check @member` → Check active boost.\n"
        "`!boost_remove @member` → Remove boost.\n"
        "`!top` → Show top 50 XP rankings (in #classement only)."
    )
@bot.command()
@commands.has_permissions(manage_messages=True)
async def top(ctx):
    if ctx.channel.name not in ["classement", "top"]:
        await ctx.send("❌ This command can only be used in the `#classement` channel.")
        return

    data = load_data()
    sorted_users = sorted(data.items(), key=lambda x: x[1].get("total_xp", 0), reverse=True)[:50]

    message = "🏆 **Top 50 XP Rankings**\n"
    for i, (user_id, stats) in enumerate(sorted_users, start=1):
        try:
            user = await bot.fetch_user(int(user_id))
            message += f"{i}. {user.display_name} — {stats['total_xp']} XP (Lvl {stats['level']})\n"
        except:
            continue

        if len(message) > 1800:
            await ctx.send(message)
            message = ""

    if message:
        await ctx.send(message)
@bot.command()
async def rank(ctx):
    data = load_data()
    user_id = str(ctx.author.id)

    if user_id not in data:
        await ctx.send("❌ You are not ranked yet.")
        return

    sorted_users = sorted(data.items(), key=lambda x: x[1].get("total_xp", 0), reverse=True)
    rank = [u[0] for u in sorted_users].index(user_id) + 1
    user_stats = data[user_id]

    await ctx.send(
        f"📈 {ctx.author.display_name}, you are ranked **#{rank}** out of **{len(sorted_users)}** players.\n"
        f"Level: {user_stats['level']} — XP: {user_stats['total_xp']} total."
    )
@bot.command()
@commands.has_permissions(manage_messages=True)
async def refuse(ctx, member: discord.Member, *, reason: str):
    verif_channel = discord.utils.get(ctx.guild.text_channels, name="verif")

    if verif_channel:
        await verif_channel.send(
            f"❌ {member.mention},Your proof has benn **refused**.\n"
            f"📌 **Reason :** {reason}"
        )

    await ctx.send(f"🔁 Refus envoyé à {member.display_name}.")
@bot.command()
@commands.has_permissions(manage_messages=True)
async def setlevel(ctx, member: discord.Member, level: int):
    if level < 0:
        await ctx.send("⚠️ The level has to be positive.")
        return

@bot.command()
@commands.has_permissions(manage_messages=True)
async def checkverif(ctx, url: str):
    data = load_log()

    if url in data:
        entry = data[url]
        author = entry.get("author", "Inconnu")
        mentions = ", ".join(entry.get("mentions", [])) or "Aucune mention"
        timestamp = entry.get("timestamp", "Date inconnue")

        await ctx.send(
            f"🔍 This image has already been used !\n"
            f"👤 **Autor:** {author}\n"
            f"👥 **Mentions :** {mentions}\n"
            f"🕒 **Date :** {timestamp}"
        )
    else:
        await ctx.send("✅ This image has **never been used** for a verification.")
@bot.command(name="historique")
@commands.has_permissions(manage_messages=True)
async def history(ctx, membre: discord.Member):
    log_data = load_log()

    print(f"[DEBUG] Recherche d'historique pour: {membre} (ID: {membre.id})")

    history = []
    for url, entry in log_data.items():
        print(f"[DEBUG] Entrée: {entry}")
        if (
            entry.get("author_id") == membre.id
            or membre.id in entry.get("mentions_id", [])
        ):
            ligne = f"📎 {url} — 🕒 {entry['timestamp']} — 👤 Auteur : {entry['author']}"
            history.append(ligne)

    if not history:
        await ctx.send(f"❌ No History found for **{membre.mention}**.")
        return

    message_intro = f"📜 History of verification of **{membre.mention}** :\n"
    message = message_intro
    for ligne in history:
        if len(message + ligne + "\n") > 2000:
            break
        message += ligne + "\n"

    await ctx.send(message)

    await ctx.send(message)
@bot.command(name="boost_add")
@commands.has_permissions(manage_messages=True)
async def boost_add(ctx, member: discord.Member, multiplier: float, duration_days: int):
    boosts = load_boosts()
    boosts[str(member.id)] = {
        "multiplier": multiplier,
        "start_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "duration_days": duration_days
    }
    save_boosts(boosts)

    await ctx.send(
        f"🚀 Boost added for {member.display_name} : x{multiplier} for a duration of {duration_days} days."
    )


@bot.command(name="boost_check")
@commands.has_permissions(manage_messages=True)
async def boost_check(ctx, member: discord.Member):
    boost = get_boost_for_user(member.id)

    if boost:
        await ctx.send(
            f"✅ {member.display_name} has a boost **x{boost['multiplier']}** actif.\n"
            f"📅 From **{boost['start_date']}** to **{boost['end_date']}**."
        )
    else:
        await ctx.send(f"❌ {member.display_name} doesnt have any active boost.")


@bot.command(name="boost_remove")
@commands.has_permissions(manage_messages=True)
async def boost_remove(ctx, member: discord.Member):
    boosts = load_boosts()
    if str(member.id) in boosts:
        del boosts[str(member.id)]
        save_boosts(boosts)
        await ctx.send(f"🗑️ Boost Removed For {member.display_name}.")
    else:
        await ctx.send(f"❌ No boost Found For {member.display_name}.")
@bot.command()
@commands.has_permissions(manage_messages=True)
async def recalc(ctx, member: discord.Member = None):
    if member is None:
        member = ctx.author
    data = load_data()
    user_id = str(member.id)

    if user_id not in data:
        await ctx.send("No User found in data.")
        return

    total_xp = data[user_id].get("total_xp", 0)
    new_level, remaining_xp = get_level_from_xp(total_xp)

    data[user_id]["level"] = new_level
    data[user_id]["xp"] = remaining_xp
    save_data(data)

    await assign_role(member, new_level)
    await ctx.send(
        f"🔁 Update completed for {member.display_name} : niveau {new_level}, {remaining_xp} XP Left."
    )
# --- Événement au démarrage ---
@bot.event
async def on_ready():
    print(f"🤖 Bot connecté en tant que {bot.user}")


# --- Lancement du bot ---
bot.run(os.getenv("DISCORD_TOKEN"))