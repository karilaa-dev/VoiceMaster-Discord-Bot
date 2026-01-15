import discord
from discord.ext import commands
import traceback
import sys
import os
import shutil

intents = discord.Intents.default()

bot = commands.Bot(command_prefix="!", intents=intents)

DISCORD_TOKEN = os.getenv('DISCORD_TOKEN')
if not DISCORD_TOKEN:
    print("Warning: DISCORD_TOKEN environment variable not set.")

# Database initialization
DB_PATH = os.getenv("DB_PATH", "voice.db")
if not os.path.exists(DB_PATH):
    if os.path.exists("voice.db") and DB_PATH != "voice.db":
        print(f"Copying template database to {DB_PATH}...")
        directory = os.path.dirname(DB_PATH)
        if directory:
            os.makedirs(directory, exist_ok=True)
        shutil.copy("voice.db", DB_PATH)

initial_extensions = ['cogs.voice']


async def setup_hook():
    for extension in initial_extensions:
        try:
            await bot.load_extension(extension)
            print(f'Loaded {extension}')
        except Exception as e:
            print(f'Failed to load extension {extension}.', file=sys.stderr)
            traceback.print_exc()


bot.setup_hook = setup_hook


@bot.event
async def on_ready():
    print('Logged in as')
    print(bot.user.name)
    print(bot.user.id)
    print('------')

    # Sync slash commands globally
    try:
        synced = await bot.tree.sync()
        print(f'Synced {len(synced)} slash command(s)')
    except Exception as e:
        print(f'Failed to sync commands: {e}')
        traceback.print_exc()


if DISCORD_TOKEN:
    bot.run(DISCORD_TOKEN)
else:
    print("Error: DISCORD_TOKEN is missing.")
