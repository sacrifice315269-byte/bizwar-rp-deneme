import discord
from discord.ext import commands
import asyncio
from datetime import datetime
import pytz  # Türkiye saat dilimi (+3) için şart
from flask import Flask
from threading import Thread
import os

# ==================== WEB SUNUCUSU (7/24 AÇIK KALMA AYARI) ====================
app = Flask('')

@app.route('/')
def home():
    return "Bot 7/24 Kesintisiz Aktif!"

def run():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run)
    t.start()
# ========================================================================

# ==================== BOT AYARLARI ====================
BOT_TOKEN = os.environ.get('DISCORD_TOKEN') 

# 1. GRUP AYARLARI (Türkiye Saatiyle 20:50 ve 02:50 Çizelgeleri)
CHANNEL_ID_1 = 1499752704505938031  # İlk kanal ID'n
MAX_PARTICIPANTS_1 = 25             

# 2. GRUP AYARLARI (Türkiye Saatiyle 12:20, 18:20 ve 00:20 Çizelgeleri)
CHANNEL_ID_2 = 1482387243241967778  # İkinci kanal ID'n
MAX_PARTICIPANTS_2 = 25             

DELETE_DELAY = 900  # Çizelgelerin otomatik silinme süresi (15 dakika = 900 saniye)
# ======================================================

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

active_polls = {}

class AttendanceView(discord.ui.View):
    def __init__(self, max_slots):
        super().__init__(timeout=None)
        self.max_slots = max_slots  # Her buton kendi çizelgesinin sınırını hafızasında tutar

    @discord.ui.button(label="Join", style=discord.ButtonStyle.success, custom_id="persistent_join_btn")
    async def join_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        msg_id = interaction.message.id
        if msg_id not in active_polls:
            active_polls[msg_id] = []
        user_list = active_polls[msg_id]
        user_id = interaction.user.id

        if user_id in user_list:
            await interaction.response.send_message("❌ You are already in informal list", ephemeral=True)
        else:
            if len(user_list) < self.max_slots:
                user_list.append(user_id)
                await update_poll_embed(interaction.message, user_list, self.max_slots)
                await interaction.response.defer()
            else:
                await interaction.response.send_message(
                    f"⚠️ **Unfortunately, you were unable to attend.**\nInformal is full try another time!",
                    ephemeral=True
                )

    @discord.ui.button(label="Leave", style=discord.ButtonStyle.danger, custom_id="persistent_leave_btn")
    async def leave_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        msg_id = interaction.message.id
        if msg_id not in active_polls:
            active_polls[msg_id] = []
        user_list = active_polls[msg_id]
        user_id = interaction.user.id

        if user_id in user_list:
            user_list.remove(user_id)
            await update_poll_embed(interaction.message, user_list, self.max_slots)
            await interaction.response.defer()
        else:
            await interaction.response.send_message("❌ Zaten katılım listesinde değilsiniz!", ephemeral=True)

class MyBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        # Butonların çökmemesi için varsayılan görünümü kaydediyoruz
        self.add_view(AttendanceView(max_slots=25))
        self.loop.create_task(clock_scheduler())

bot = MyBot()

@bot.event
async def on_ready():
    print(f"========================================")
    print(f"🤖 BOT AKTİF: {bot.user.name} başarıyla giriş yaptı!")
    print(f"========================================")
    # ANLIK TEST TETİKLEYİCİSİ
    asyncio.create_task(trigger_instant_poll())

async def trigger_instant_poll():
    print("⏳ Discord API senkronizasyonu için 5 saniye bekleniyor...")
    await asyncio.sleep(5)  
    print("🔄 [ANLIK TEST] Deneme çizelgeleri iki kanala da fırlatılıyor...")
    
    # Kanallara özel parametreleri buraya ekledik, artık hata vermeyecek
    await send_attendance_poll(CHANNEL_ID_1, MAX_PARTICIPANTS_1)
    await send_attendance_poll(CHANNEL_ID_2, MAX_PARTICIPANTS_2)

async def clock_scheduler():
    await bot.wait_until_ready()
    tz_turkey = pytz.timezone('Europe/Istanbul')
    
    while not bot.is_closed():
        now = datetime.now(tz_turkey)
        
        # 1. GRUP SAAT KONTROLLERİ (Türkiye Saatiyle 20:50 ve 02:50) -> Kanal 1
        if now.minute == 50 and now.second == 0:
            if now.hour in [20, 2]:
                print(f"⏰ Zamanı geldi ({now.strftime('%H:%M')}) - Grup 1 çizelgesi gönderiliyor...")
                await send_attendance_poll(CHANNEL_ID_1, MAX_PARTICIPANTS_1)
                await asyncio.sleep(60) 
                
        # 2. GRUP SAAT KONTROLLERİ (Türkiye Saatiyle 12:20, 18:20 ve 00:20) -> Kanal 2
        if now.minute == 20 and now.second == 0:
            if now.hour in [12, 18, 0]:
                print(f"⏰ Zamanı geldi ({now.strftime('%H:%M')}) - Grup 2 çizelgesi gönderiliyor...")
                await send_attendance_poll(CHANNEL_ID_2, MAX_PARTICIPANTS_2)
                await asyncio.sleep(60)

        await asyncio.sleep(1)

async def send_attendance_poll(channel_id, max_participants):
    channel = bot.get_channel(channel_id)
    if not channel:
        print(f"⚠️ Hata: {channel_id} ID'li kanal bulunamadı! Çizelge gönderilemedi.")
        return

    embed = discord.Embed(
        title="🕒 Informal Signup",
        description=(
            "Click the **Join** button for join informal.\n"
            "Click the **Leave** button for leave the list.\n\n"
            "@everyone Anyone who attends the event without signup will receive a strike."
        ),
        color=discord.Color.blue()
    )
    embed.add_field(name=f"Participants (0/{max_participants})", value="No one joined yet.", inline=False)
    
    # Kanala özel görünümü limit bilgisiyle gönderiyoruz
    poll_message = await channel.send(embed=embed, view=AttendanceView(max_slots=max_participants))
    active_polls[poll_message.id] = []
    
    asyncio.create_task(delete_poll_after_timeout(poll_message, DELETE_DELAY))
    print(f"✅ Çizelge '{channel.name}' kanalına başarıyla gönderildi.")

async def delete_poll_after_timeout(message, delay):
    await asyncio.sleep(delay)
    try:
        await message.delete()
        if message.id in active_polls:
            del active_polls[message.id]
    except discord.NotFound:
        pass

async def update_poll_embed(message, user_list, max_participants):
    embed = message.embeds[0]
    if len(user_list) == 0:
        participants_text = "No one joined yet"
    else:
        participants_text = "\n".join([f"{idx+1}. <@{user_id}>" for idx, user_id in enumerate(user_list)])
    embed.set_field_at(index=0, name=f"Participants ({len(user_list)}/{max_participants})", value=participants_text, inline=False)
    await message.edit(embed=embed)

# Arka planda web sunucusunu canlandır
keep_alive()

if not BOT_TOKEN:
    print("HATA: DISCORD_TOKEN bulunamadı!")
else:
    bot.run(BOT_TOKEN)