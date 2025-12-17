import discord
from discord.ext import commands
from discord import app_commands
import datetime

# --- CONFIGURATION (FILL THESE IN) ---
TOKEN = '' 
APPLICATION_CHANNEL_ID = 1448034613082722559  # Channel where apps get posted
IA_HC_ROLE_ID = 1259097486484570122           # Role to ping when app is submitted
TRAINEE_ROLE_ID = 1256640030118645811         # Role to give on ACCEPT
OFFICE_ROLE_ID = 1227106363776434267          # Role to give on ACCEPT

# --- TEXT CONFIGURATION ---
REQUIREMENTS_TEXT = """
> - Must be a Assistant Supervisory Special Agent or higher.
> - Must maintain a professional standard and demonstrate consistent activity.
> - Must have a clean record (no recent punishments).
> - Must demonstrate strong grammar and communication skills.
> - Plagiarism is strictly prohibited. Using AI generated responses or copying from other sources will result in an immediate termination from the department.
"""

# The warning message inside the DM before starting
DM_WELCOME_TEXT = """
Once you start the application I will send you a series of questions. 
You will have **2 Hours** to complete the application. 

If you do not complete the application in time, you will have to restart. 
If you wish to stop the application feel free to click the cancel button at any time.
"""

QUESTIONS = [
    "What is your callsign and roleplay name? (Example: 1H-02 | Kelly S.)",
    "What is your current rank within the department?",
    "Have you ever received a strike? If yes, explain the reason?",
    "What are your strengths and weaknesses, and how might they impact your performance as an Internal Affairs agent? (2+ Sentences)",
    "Why should you be selected over the other applicants? (3+ Sentences)",
    "What are the primary duties and responsibilities of an Internal Affairs agent? (3+ Sentences)",
    "What key elements do you consider most important during an investigation? (3+ Sentences)",
    "A colleague you strongly dislike is accused of corruption. The evidence presented against them is false, and you have proof that confirms this. What action would you take, and why? (4+ Sentences)",
    "A close friend is accused of corruption and unprofessional conduct, and you are assigned their case. How would you handle the situation, and why? (4+ Sentences)",
    "A civilian opens a ticket and alleges that your supervisor is corrupt. How would you respond and proceed? (4+ Sentences)",
    "Do you have any feedback or notes you want to add? If not, type N/A.",
    "Did you fill this application to the best of your ability? (Yes/No)",
    'Do you understand that requesting or hinting to your application to be reviewed will result in an immediate denial?'
]

# --- SETUP ---
intents = discord.Intents.default()
intents.message_content = True
intents.members = True 

bot = commands.Bot(command_prefix='!', intents=intents)

# --- 1. THE INTERVIEW LOGIC ---
async def run_interview(interaction: discord.Interaction, dm_channel):
    # This runs AFTER they click "Start" in DMs
    answers = []
    start_time = datetime.datetime.now()
    total_questions = len(QUESTIONS)

    for i, question in enumerate(QUESTIONS, 1):
        elapsed = (datetime.datetime.now() - start_time).total_seconds()
        if elapsed > 7200: # 2 Hours
            await dm_channel.send("❌ **Time Expired.** You took longer than 2 hours.")
            return

        q_embed = discord.Embed(
            title=f"Question {i}/{total_questions}",
            description=f"**{question}**",
            color=discord.Color.gold()
        )
        await dm_channel.send(embed=q_embed)

        def check(m):
            return m.author == interaction.user and m.channel == dm_channel

        try:
            msg = await bot.wait_for('message', check=check, timeout=7200.0) 
            answers.append(msg.content)
        except:
            await dm_channel.send("❌ **Time out.** Application cancelled.")
            return

    # Finish & Post
    duration = (datetime.datetime.now() - start_time).total_seconds()
    
    final_embed = discord.Embed(
        title="New Internal Affairs Application",
        color=discord.Color.yellow() 
    )
    final_embed.set_thumbnail(url=interaction.user.avatar.url if interaction.user.avatar else None)
    
    joined_at = interaction.user.joined_at.strftime("%Y-%m-%d") if interaction.user.joined_at else "Unknown"
    final_embed.add_field(name="Applicant Details", value=f"User: {interaction.user.mention}\nID: {interaction.user.id}\nJoined: {joined_at}\nDuration: {int(duration)}s", inline=False)

    for i, (q, a) in enumerate(zip(QUESTIONS, answers), 1):
        if len(a) > 1000: a = a[:1000] + "..." 
        final_embed.add_field(name=f"{i}. {q}", value=f"```\n{a}\n```", inline=False)

    app_channel = bot.get_channel(APPLICATION_CHANNEL_ID)
    if app_channel:
        view = AdminReviewView(target_member_id=interaction.user.id)
        msg_content = f"<@&{IA_HC_ROLE_ID}> New Application Submitted!"
        allowed_mentions = discord.AllowedMentions(roles=True, everyone=False, users=False)
        
        await app_channel.send(content=msg_content, embed=final_embed, view=view, allowed_mentions=allowed_mentions)
        await dm_channel.send("✅ **Application Submitted!** Good luck.")
    else:
        await dm_channel.send("Error: Application channel not found.")

# --- 2. DM START MENU (The Green/Red Buttons) ---
class DMStartView(discord.ui.View):
    def __init__(self, original_interaction):
        super().__init__(timeout=None)
        self.original_interaction = original_interaction

    @discord.ui.button(label="Start application", style=discord.ButtonStyle.green, custom_id="dm_start_app")
    async def start_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Disable buttons so they can't click twice
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(view=self)
        
        # Start the actual questions
        await run_interview(self.original_interaction, interaction.channel)

    @discord.ui.button(label="Cancel application", style=discord.ButtonStyle.red, custom_id="dm_cancel_app")
    async def cancel_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(content="❌ Application Cancelled.", view=self, embed=None)


# --- 3. PUBLIC START LOGIC ---
async def send_dm_invite(interaction: discord.Interaction):
    await interaction.response.send_message("Check your DMs to start the application!", ephemeral=True)
    
    try:
        dm_channel = await interaction.user.create_dm()
        welcome_embed = discord.Embed(
            title="Internal Affairs Application",
            description=f"**Are you sure you want to apply?**\n{DM_WELCOME_TEXT}",
            color=discord.Color.blue()
        )
        # Send the Embed with the Start/Cancel buttons
        await dm_channel.send(embed=welcome_embed, view=DMStartView(interaction))
    except discord.Forbidden:
        await interaction.followup.send("I cannot DM you! Please open your DMs.", ephemeral=True)


# --- 4. ADMIN REVIEW SYSTEM (Modals & Buttons) ---
class ReviewModal(discord.ui.Modal):
    def __init__(self, target_member_id, action, view_instance):
        super().__init__(title=f"{action} Application")
        self.target_member_id = target_member_id
        self.action = action
        self.view_instance = view_instance

        self.reason = discord.ui.TextInput(
            label="Reason",
            style=discord.TextStyle.paragraph,
            placeholder=f"Reason for {action.lower()}ing...",
            required=True,
            max_length=500
        )
        self.add_item(self.reason)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        member = guild.get_member(self.target_member_id)
        reason_text = self.reason.value
        admin = interaction.user

        embed = interaction.message.embeds[0]

        if self.action == "Accept":
            if member:
                trainee = guild.get_role(TRAINEE_ROLE_ID)
                office = guild.get_role(OFFICE_ROLE_ID)
                try:
                    if trainee: await member.add_roles(trainee)
                    if office: await member.add_roles(office)
                    
                    # SEND DM EMBED (ACCEPTED)
                    dm_embed = discord.Embed(title="Application Update", color=discord.Color.green())
                    dm_embed.add_field(name="Status", value="✅ **ACCEPTED**", inline=False)
                    dm_embed.add_field(name="Reason", value=reason_text, inline=False)
                    dm_embed.set_footer(text=f"Reviewed by {admin.name}")
                    await member.send(embed=dm_embed)
                    
                except:
                    await interaction.response.send_message("⚠️ Error: Could not assign roles (Check hierarchy).", ephemeral=True)
                    return
            
            # Edit Admin Embed (Green)
            embed.color = discord.Color.green()
            embed.add_field(name="✅ Status: ACCEPTED", value=f"**Reviewer:** {admin.mention}\n**Reason:** {reason_text}", inline=False)

        elif self.action == "Deny":
            if member:
                try:
                    # SEND DM EMBED (DENIED)
                    dm_embed = discord.Embed(title="Application Update", color=discord.Color.red())
                    dm_embed.add_field(name="Status", value="❌ **DENIED**", inline=False)
                    dm_embed.add_field(name="Reason", value=reason_text, inline=False)
                    dm_embed.set_footer(text=f"Reviewed by {admin.name}")
                    await member.send(embed=dm_embed)
                except:
                    pass
            
            # Edit Admin Embed (Red)
            embed.color = discord.Color.red()
            embed.add_field(name="❌ Status: DENIED", value=f"**Reviewer:** {admin.mention}\n**Reason:** {reason_text}", inline=False)

        # Disable Buttons
        for item in self.view_instance.children:
            item.disabled = True
        
        await interaction.response.edit_message(embed=embed, view=self.view_instance)


class AdminReviewView(discord.ui.View):
    def __init__(self, target_member_id):
        super().__init__(timeout=None)
        self.target_member_id = target_member_id

    @discord.ui.button(label="Accept", style=discord.ButtonStyle.green, custom_id="accept_app")
    async def accept_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ReviewModal(self.target_member_id, "Accept", self))

    @discord.ui.button(label="Deny", style=discord.ButtonStyle.red, custom_id="deny_app")
    async def deny_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ReviewModal(self.target_member_id, "Deny", self))


# --- 5. PUBLIC START BUTTON ---
class StartAppView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Start Application", style=discord.ButtonStyle.primary, emoji="📝", custom_id="start_app_public")
    async def start_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await send_dm_invite(interaction)


# --- BOT EVENTS & COMMANDS ---
@bot.event
async def on_ready():
    print(f'Logged in as {bot.user}')
    try:
        bot.add_view(StartAppView()) 
        synced = await bot.tree.sync()
        print(f"Synced {len(synced)} command(s)")
    except Exception as e:
        print(e)

# The Setup Command (Admins Only)
@bot.tree.command(name="setup_application", description="Post the application embed")
@app_commands.checks.has_permissions(administrator=True)
async def setup_app(interaction: discord.Interaction):
    embed = discord.Embed(
        title="Internal Affairs Application",
        description="Please review the requirements for Internal Affairs below. Ensure that you meet all criteria before submitting your application.",
        color=discord.Color.dark_blue()
    )
    
    # Adding the Requirements block exactly as requested
    embed.add_field(name="Requirements:", value=REQUIREMENTS_TEXT, inline=False)
    
    # Optional Banner Image (Remove if you don't want it)
    # embed.set_image(url="YOUR_IMAGE_LINK_HERE") 
    
    await interaction.channel.send(embed=embed, view=StartAppView())
    await interaction.response.send_message("Application panel posted!", ephemeral=True)

@bot.tree.command(name="applyiaapplication", description="Start your Internal Affairs application")
@app_commands.checks.cooldown(1, 259200.0) 
async def apply_slash(interaction: discord.Interaction):
    await send_dm_invite(interaction)

@apply_slash.error
async def on_app_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.CommandOnCooldown):
        days = int(error.retry_after // 86400)
        await interaction.response.send_message(f"You are on cooldown! Try again in {days} days.", ephemeral=True)

bot.run(TOKEN)