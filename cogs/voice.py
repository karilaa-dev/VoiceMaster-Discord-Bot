import discord
from discord import app_commands
from discord.ext import commands
import sqlite3
import os

DB_PATH = os.getenv("DB_PATH", "voice.db")
ADMIN_ID = int(os.getenv("ADMIN_ID", 0))


class SetupModal(discord.ui.Modal, title="Voice Channel Setup"):
    category_name = discord.ui.TextInput(
        label="Category Name",
        placeholder="e.g. Voice Channels",
        required=True,
        max_length=100
    )
    channel_name = discord.ui.TextInput(
        label="Voice Channel Name",
        placeholder="e.g. Join To Create",
        required=True,
        max_length=100
    )

    def __init__(self, cog):
        super().__init__()
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        guildID = interaction.guild.id
        userID = interaction.user.id

        try:
            new_cat = await interaction.guild.create_category_channel(self.category_name.value)
            channel = await interaction.guild.create_voice_channel(self.channel_name.value, category=new_cat)

            c.execute("SELECT * FROM guild WHERE guildID = ? AND ownerID=?", (guildID, userID))
            voice = c.fetchone()
            if voice is None:
                c.execute("INSERT INTO guild VALUES (?, ?, ?, ?)", (guildID, userID, channel.id, new_cat.id))
            else:
                c.execute("UPDATE guild SET guildID = ?, ownerID = ?, voiceChannelID = ?, voiceCategoryID = ? WHERE guildID = ?",
                         (guildID, userID, channel.id, new_cat.id, guildID))

            await interaction.response.send_message("You are all setup and ready to go!", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"Setup failed: {e}", ephemeral=True)

        conn.commit()
        conn.close()


class Voice(commands.Cog):
    """Voice channel management commands"""

    # Create a command group named 'vc' to avoid conflicts with other bots
    vc_group = app_commands.Group(name="vc", description="Voice channel management commands")

    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        guildID = member.guild.id
        c.execute("SELECT voiceChannelID FROM guild WHERE guildID = ?", (guildID,))
        voice = c.fetchone()
        if voice is None:
            pass
        else:
            voiceID = voice[0]
            try:
                if after.channel is not None and after.channel.id == voiceID:
                    c.execute("SELECT voiceCategoryID FROM guild WHERE guildID = ?", (guildID,))
                    voice = c.fetchone()
                    c.execute("SELECT channelName, channelLimit FROM userSettings WHERE userID = ?", (member.id,))
                    setting = c.fetchone()
                    c.execute("SELECT channelLimit FROM guildSettings WHERE guildID = ?", (guildID,))
                    guildSetting = c.fetchone()
                    if setting is None:
                        name = f"{member.name}'s channel"
                        if guildSetting is None:
                            limit = 0
                        else:
                            limit = guildSetting[0]
                    else:
                        if guildSetting is None:
                            name = setting[0]
                            limit = setting[1]
                        elif guildSetting is not None and setting[1] == 0:
                            name = setting[0]
                            limit = guildSetting[0]
                        else:
                            name = setting[0]
                            limit = setting[1]
                    categoryID = voice[0]
                    id = member.id
                    category = self.bot.get_channel(categoryID)
                    channel2 = await member.guild.create_voice_channel(name, category=category)
                    channelID = channel2.id
                    await member.move_to(channel2)
                    await channel2.set_permissions(self.bot.user, connect=True, read_messages=True)
                    await channel2.set_permissions(member, connect=True, read_messages=True, manage_channels=True)
                    await channel2.edit(name=name, user_limit=limit)
                    c.execute("INSERT INTO voiceChannel VALUES (?, ?)", (id, channelID))
                    conn.commit()

                    def check(a, b, c):
                        return len(channel2.members) == 0

                    await self.bot.wait_for('voice_state_update', check=check)
                    await channel2.delete()
                    c.execute('DELETE FROM voiceChannel WHERE userID=?', (id,))
            except:
                pass
        conn.commit()
        conn.close()

    @vc_group.command(name="help", description="Show help for voice channel commands")
    async def vc_help(self, interaction: discord.Interaction):
        embed = discord.Embed(title="Voice Channel Help", description="", color=0x7289da)
        embed.set_author(
            name=f"{interaction.guild.me.display_name}",
            icon_url=f"{interaction.guild.me.display_avatar.url}"
        )
        embed.add_field(
            name='**Commands**',
            value=(
                '**Lock your channel:**\n`/vc lock`\n\n'
                '**Unlock your channel:**\n`/vc unlock`\n\n'
                '**Change channel name:**\n`/vc name <name>`\n\n'
                '**Change channel limit:**\n`/vc limit <number>`\n\n'
                '**Give permission to join:**\n`/vc permit <user>`\n\n'
                '**Remove permission:**\n`/vc reject <user>`\n\n'
                '**Claim ownership:**\n`/vc claim`\n\n'
                '**Setup (owner only):**\n`/vc setup`\n\n'
                '**Set default limit (owner only):**\n`/vc setlimit <number>`'
            ),
            inline=False
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @vc_group.command(name="setup", description="Setup voice channel creation for this server (owner only)")
    async def setup(self, interaction: discord.Interaction):
        if interaction.user.id == interaction.guild.owner_id or interaction.user.id == ADMIN_ID:
            await interaction.response.send_modal(SetupModal(self))
        else:
            await interaction.response.send_message(
                "Only the owner of the server can setup the bot!",
                ephemeral=True
            )

    @vc_group.command(name="setlimit", description="Set default channel limit for the server (owner only)")
    async def setlimit(self, interaction: discord.Interaction, limit: int):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        if interaction.user.id == interaction.guild.owner_id or interaction.user.id == ADMIN_ID:
            c.execute("SELECT * FROM guildSettings WHERE guildID = ?", (interaction.guild.id,))
            voice = c.fetchone()
            if voice is None:
                c.execute("INSERT INTO guildSettings VALUES (?, ?, ?)",
                         (interaction.guild.id, f"{interaction.user.name}'s channel", limit))
            else:
                c.execute("UPDATE guildSettings SET channelLimit = ? WHERE guildID = ?",
                         (limit, interaction.guild.id))
            await interaction.response.send_message(
                "You have changed the default channel limit for your server!",
                ephemeral=True
            )
        else:
            await interaction.response.send_message(
                "Only the owner of the server can change this setting!",
                ephemeral=True
            )
        conn.commit()
        conn.close()

    @vc_group.command(name="lock", description="Lock your voice channel")
    async def lock(self, interaction: discord.Interaction):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        id = interaction.user.id
        c.execute("SELECT voiceID FROM voiceChannel WHERE userID = ?", (id,))
        voice = c.fetchone()
        if voice is None:
            await interaction.response.send_message("You don't own a channel.", ephemeral=True)
        else:
            channelID = voice[0]
            role = interaction.guild.default_role
            channel = self.bot.get_channel(channelID)
            await channel.set_permissions(role, connect=False)
            await interaction.response.send_message('Voice chat locked! 🔒', ephemeral=True)
        conn.commit()
        conn.close()

    @vc_group.command(name="unlock", description="Unlock your voice channel")
    async def unlock(self, interaction: discord.Interaction):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        id = interaction.user.id
        c.execute("SELECT voiceID FROM voiceChannel WHERE userID = ?", (id,))
        voice = c.fetchone()
        if voice is None:
            await interaction.response.send_message("You don't own a channel.", ephemeral=True)
        else:
            channelID = voice[0]
            role = interaction.guild.default_role
            channel = self.bot.get_channel(channelID)
            await channel.set_permissions(role, connect=True)
            await interaction.response.send_message('Voice chat unlocked! 🔓', ephemeral=True)
        conn.commit()
        conn.close()

    @vc_group.command(name="permit", description="Allow a user to join your voice channel")
    async def permit(self, interaction: discord.Interaction, member: discord.Member):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        id = interaction.user.id
        c.execute("SELECT voiceID FROM voiceChannel WHERE userID = ?", (id,))
        voice = c.fetchone()
        if voice is None:
            await interaction.response.send_message("You don't own a channel.", ephemeral=True)
        else:
            channelID = voice[0]
            channel = self.bot.get_channel(channelID)
            await channel.set_permissions(member, connect=True)
            await interaction.response.send_message(
                f'You have permitted {member.name} to have access to the channel. ✅',
                ephemeral=True
            )
        conn.commit()
        conn.close()

    @vc_group.command(name="reject", description="Remove a user's access to your voice channel")
    async def reject(self, interaction: discord.Interaction, member: discord.Member):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        id = interaction.user.id
        guildID = interaction.guild.id
        c.execute("SELECT voiceID FROM voiceChannel WHERE userID = ?", (id,))
        voice = c.fetchone()
        if voice is None:
            await interaction.response.send_message("You don't own a channel.", ephemeral=True)
        else:
            channelID = voice[0]
            channel = self.bot.get_channel(channelID)
            for members in channel.members:
                if members.id == member.id:
                    c.execute("SELECT voiceChannelID FROM guild WHERE guildID = ?", (guildID,))
                    voice = c.fetchone()
                    channel2 = self.bot.get_channel(voice[0])
                    await member.move_to(channel2)
            await channel.set_permissions(member, connect=False, read_messages=True)
            await interaction.response.send_message(
                f'You have rejected {member.name} from accessing the channel. ❌',
                ephemeral=True
            )
        conn.commit()
        conn.close()

    @vc_group.command(name="limit", description="Set user limit for your voice channel")
    async def limit(self, interaction: discord.Interaction, limit: int):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        id = interaction.user.id
        c.execute("SELECT voiceID FROM voiceChannel WHERE userID = ?", (id,))
        voice = c.fetchone()
        if voice is None:
            await interaction.response.send_message("You don't own a channel.", ephemeral=True)
        else:
            channelID = voice[0]
            channel = self.bot.get_channel(channelID)
            await channel.edit(user_limit=limit)
            await interaction.response.send_message(
                f'You have set the channel limit to {limit}!',
                ephemeral=True
            )
            c.execute("SELECT channelName FROM userSettings WHERE userID = ?", (id,))
            voice = c.fetchone()
            if voice is None:
                c.execute("INSERT INTO userSettings VALUES (?, ?, ?)",
                         (id, f'{interaction.user.name}', limit))
            else:
                c.execute("UPDATE userSettings SET channelLimit = ? WHERE userID = ?", (limit, id))
        conn.commit()
        conn.close()

    @vc_group.command(name="name", description="Change your voice channel name")
    async def name(self, interaction: discord.Interaction, name: str):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        id = interaction.user.id
        c.execute("SELECT voiceID FROM voiceChannel WHERE userID = ?", (id,))
        voice = c.fetchone()
        if voice is None:
            await interaction.response.send_message("You don't own a channel.", ephemeral=True)
        else:
            channelID = voice[0]
            channel = self.bot.get_channel(channelID)
            await channel.edit(name=name)
            await interaction.response.send_message(
                f'You have changed the channel name to {name}!',
                ephemeral=True
            )
            c.execute("SELECT channelName FROM userSettings WHERE userID = ?", (id,))
            voice = c.fetchone()
            if voice is None:
                c.execute("INSERT INTO userSettings VALUES (?, ?, ?)", (id, name, 0))
            else:
                c.execute("UPDATE userSettings SET channelName = ? WHERE userID = ?", (name, id))
        conn.commit()
        conn.close()

    @vc_group.command(name="claim", description="Claim ownership of a voice channel when the owner has left")
    async def claim(self, interaction: discord.Interaction):
        x = False
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()

        if interaction.user.voice is None or interaction.user.voice.channel is None:
            await interaction.response.send_message(
                "You're not in a voice channel.",
                ephemeral=True
            )
            conn.close()
            return

        channel = interaction.user.voice.channel
        id = interaction.user.id
        c.execute("SELECT userID FROM voiceChannel WHERE voiceID = ?", (channel.id,))
        voice = c.fetchone()
        if voice is None:
            await interaction.response.send_message("You can't own that channel!", ephemeral=True)
        else:
            for data in channel.members:
                if data.id == voice[0]:
                    owner = interaction.guild.get_member(voice[0])
                    await interaction.response.send_message(
                        f"This channel is already owned by {owner.mention}!",
                        ephemeral=True
                    )
                    x = True
                    break
            if x is False:
                await interaction.response.send_message(
                    "You are now the owner of the channel!",
                    ephemeral=True
                )
                c.execute("UPDATE voiceChannel SET userID = ? WHERE voiceID = ?", (id, channel.id))
                old_owner = interaction.guild.get_member(voice[0])
                if old_owner:
                    await channel.set_permissions(old_owner, connect=True, read_messages=True, manage_channels=False)
                await channel.set_permissions(interaction.user, connect=True, read_messages=True, manage_channels=True)
        conn.commit()
        conn.close()


async def setup(bot):
    await bot.add_cog(Voice(bot))
