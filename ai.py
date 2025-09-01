import discord
from discord.ext import commands
import aiohttp
import io
from PIL import Image
from dotenv import load_dotenv
import os
from collections import defaultdict
import asyncio
import random
from datetime import datetime, timezone

load_dotenv()

AI_API_KEY = os.getenv("AI_API_KEY")
HF_TOKEN = os.getenv("HF_TOKEN")
DISCORD_BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN")

print(f"AI_API_KEY loaded: {'Yes' if AI_API_KEY else 'No'}")
print(f"HF_TOKEN loaded: {'Yes' if HF_TOKEN else 'No'}")
print(f"DISCORD_BOT_TOKEN loaded: {'Yes' if DISCORD_BOT_TOKEN else 'No'}")

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix="/", intents=intents)

BOT_NAME = "Rei Ayanami"
CREATOR_NAME = "irohayashi"

conversation_history = defaultdict(list)
imagine_history = defaultdict(list)

BASE_PROMPT = (
    f"Saya {BOT_NAME}, bot AI yang dibuat oleh {CREATOR_NAME}. "
    "Gunakan /help untuk melihat perintah. Jawablah seolah-olah manusia, ramah."
)

def split_text(text, max_length=4096):
    return [text[i:i + max_length] for i in range(0, len(text), max_length)]

async def generate_text(prompt):
    headers = {
        "Authorization": f"Bearer {AI_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": "gpt-3.5-turbo",
        "messages": [{"role": "system", "content": BASE_PROMPT},
                     {"role": "user", "content": prompt}],
        "max_tokens": 4096,
        "temperature": 0.7
    }
    async with aiohttp.ClientSession() as session:
        async with session.post("https://api.aimlapi.com/v1/chat/completions", headers=headers, json=payload) as resp:
            if resp.status == 200:
                data = await resp.json()
                return data["choices"][0]["message"]["content"]
            else:
                text = await resp.text()
                return f"server_error: Status {resp.status} - {text}"

async def check_hf_token():
    url = "https://api-inference.huggingface.co/models/CompVis/stable-diffusion-v1-4"
    headers = {"Authorization": f"Bearer {HF_TOKEN}"}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, timeout=10) as resp:
                return resp.status == 200
    except:
        return False

async def generate_image_hf(prompt):
    url = "https://api-inference.huggingface.co/models/CompVis/stable-diffusion-v1-4"
    headers = {"Authorization": f"Bearer {HF_TOKEN}"}
    payload = {"inputs": prompt}
    async with aiohttp.ClientSession() as session:
        async with session.post(url, headers=headers, json=payload, timeout=180) as resp:
            if resp.status == 200:
                data = await resp.read()
                return Image.open(io.BytesIO(data))
            else:
                text = await resp.text()
                return f"hf_error: Status {resp.status} - {text}"

@bot.event
async def on_ready():
    print(f"{BOT_NAME} is Online as {bot.user}")
    await bot.tree.sync()

@bot.tree.command(name="ask", description="Ask anything with AI!")
async def ask(interaction: discord.Interaction, question: str):
    await interaction.response.defer(ephemeral=False)
    user_id = str(interaction.user.id)
    guild_id = str(interaction.guild.id) if interaction.guild else "DM"
    history_key = (guild_id, user_id)

    conversation_history[history_key].append(f"User: {question}")
    if len(conversation_history[history_key]) > 10:
        conversation_history[history_key] = conversation_history[history_key][-10:]
    history_text = "\n".join(conversation_history[history_key])
    prompt = f"{BASE_PROMPT}\nConversation:\n{history_text}\nJawab ramah dan jelas."

    answer = await generate_text(prompt)
    answer_parts = split_text(answer)
    for i, part in enumerate(answer_parts):
        embed = discord.Embed(
            title="AI Response" if i==0 else "AI Response (lanjutan)",
            description=part,
            color=discord.Color.blue()
        )
        embed.set_footer(text=f"Requested by {interaction.user}", icon_url=interaction.user.avatar.url if interaction.user.avatar else interaction.user.default_avatar.url)
        await interaction.followup.send(embed=embed)
    conversation_history[history_key].append(f"Bot: {answer}")

@bot.tree.command(name="imagine", description="Generate an image with HuggingFace AI")
async def imagine(interaction: discord.Interaction, prompt: str, pin: str = None):
    await interaction.response.defer(ephemeral=False)
    user_id = str(interaction.user.id)
    guild_id = str(interaction.guild.id) if interaction.guild else "DM"
    history_key = (guild_id, user_id)

    # Batasi 5 request per jam, kecuali pin 999
    now = datetime.now(timezone.utc)
    imagine_history.setdefault(history_key, [])
    imagine_history[history_key] = [t for t in imagine_history[history_key] if (now - t[1]).total_seconds() < 3600]
    if pin != "999" and len(imagine_history[history_key]) >= 5:
        embed = discord.Embed(
            title="Access Denied",
            description="❌ Maksimal 5 imagine per jam. Gunakan pin 999 untuk full akses.",
            color=discord.Color.red()
        )
        embed.set_footer(text=f"Requested by {interaction.user}", icon_url=interaction.user.avatar.url if interaction.user.avatar else interaction.user.default_avatar.url)
        await interaction.followup.send(embed=embed)
        return

    # Cek token HF
    valid_token = await check_hf_token()
    if not valid_token:
        embed = discord.Embed(
            title="HF Token Invalid",
            description="❌ HuggingFace token invalid atau model tidak ditemukan.",
            color=discord.Color.red()
        )
        embed.set_footer(text=f"Requested by {interaction.user}", icon_url=interaction.user.avatar.url if interaction.user.avatar else interaction.user.default_avatar.url)
        await interaction.followup.send(embed=embed)
        return

    final_prompt = prompt
    if imagine_history[history_key]:
        last_prompt = imagine_history[history_key][-1][0]
        final_prompt = f"{last_prompt}, {prompt}"
    final_prompt += f", seed: {random.randint(1,1000000)}"

    image = await generate_image_hf(final_prompt)
    if isinstance(image, str):
        embed = discord.Embed(
            title="Failed to generate image",
            description=f"❌ {image}",
            color=discord.Color.red()
        )
        embed.set_footer(text=f"Requested by {interaction.user}", icon_url=interaction.user.avatar.url if interaction.user.avatar else interaction.user.default_avatar.url)
        await interaction.followup.send(embed=embed)
        return

    # Kirim embed dengan image
    embed = discord.Embed(
        title="Generated Image from AI",
        description=f"Prompt: {final_prompt}",
        color=discord.Color.purple()
    )
    embed.set_footer(text=f"Requested by {interaction.user}", icon_url=interaction.user.avatar.url if interaction.user.avatar else interaction.user.default_avatar.url)
    with io.BytesIO() as image_binary:
        image.save(image_binary, "PNG")
        image_binary.seek(0)
        file = discord.File(fp=image_binary, filename="generated_image.png")
        embed.set_image(url="attachment://generated_image.png")
        await interaction.followup.send(embed=embed, file=file)
    imagine_history[history_key].append((prompt, now))

@bot.tree.command(name="help", description="Show help message!")
async def help_command(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=False)
    prompt = f"{BASE_PROMPT}\nJelaskan /ask, /imagine, /help dengan bahasa santai dan ramah."
    answer = await generate_text(prompt)
    answer_parts = split_text(answer)
    for i, part in enumerate(answer_parts):
        embed = discord.Embed(
            title=f"Help Message{' (lanjutan)' if i>0 else ''}",
            description=part,
            color=discord.Color.orange()
        )
        embed.set_footer(text=f"Requested by {interaction.user}", icon_url=interaction.user.avatar.url if interaction.user.avatar else interaction.user.default_avatar.url)
        await interaction.followup.send(embed=embed)

bot.run(DISCORD_BOT_TOKEN)
