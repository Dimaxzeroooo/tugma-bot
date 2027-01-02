"""Telefondan boshqarish: botga buyruq yozasiz, dastur web app'da bosadi va rasm yuboradi.

Sozlamalar (Environment): TELEGRAM_API_ID, TELEGRAM_API_HASH, TELEGRAM_SESSION_STRING (YANGI kalit),
BOT_TOKEN, ALLOWED_USERS (@a,@b), WEBAPP_BOT (web app ulangan bot, masalan @stleld_panel_bot)
"""
import asyncio
import contextlib
import io
import os

from aiohttp import web
from playwright.async_api import async_playwright
from telethon import TelegramClient, events
from telethon.sessions import StringSession
from telethon.tl import types
from telethon.tl.functions.messages import RequestWebViewRequest
from telethon.tl.functions.users import GetFullUserRequest

import browser_worker_v2 as bw

ALLOWED = {u.strip().lstrip("@").lower() for u in os.environ.get("ALLOWED_USERS", "").split(",") if u.strip()}
lock = asyncio.Lock()
S = {"page": None, "browser": None, "chat": None, "javob": None, "egasi": None}


async def manzil(user):
    bot = await user.get_input_entity(os.environ["WEBAPP_BOT"])
    tugma = (await user(GetFullUserRequest(bot))).full_user.bot_info.menu_button
    if not isinstance(tugma, types.BotMenuButton):
        raise bw.Toxtatildi("Botda web app menyu tugmasi yo'q.")
    return (await user(RequestWebViewRequest(
        peer=bot, bot=bot, platform="android", from_bot_menu=True, url=tugma.url))).url


async def rasm(bot, matn):
    data = io.BytesIO(await S["page"].screenshot())
    data.name = "ekran.png"
    await bot.send_file(S["chat"], data, caption=matn[:1000], parse_mode=None)


async def yop():
    if S["browser"]:
        await S["browser"].close()
    S["browser"] = S["page"] = None


async def web_server():
    app = web.Application()
    app.router.add_get("/", lambda r: web.Response(text="Bot faol ishlayapti"))
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", 7860).start()


async def main():
    await web_server()
    api_id, api_hash = int(os.environ["TELEGRAM_API_ID"]), os.environ["TELEGRAM_API_HASH"]
    user = TelegramClient(StringSession(os.environ["TELEGRAM_SESSION_STRING"]), api_id, api_hash)
    bot = TelegramClient(StringSession(), api_id, api_hash)
    await user.connect()
    if not await user.is_user_authorized():
        raise SystemExit("Sessiya kaliti yaroqsiz.")
    await user.get_dialogs()
    await bot.start(bot_token=os.environ["BOT_TOKEN"])

    async with async_playwright() as p:
        async def ruxsat(page, amal):
            S["javob"] = asyncio.get_running_loop().create_future()
            await rasm(bot, f"DIQQAT: '{amal}' bajarilsinmi? ha / yo'q")
            try:
                javob = await asyncio.wait_for(S["javob"], 120)
            except asyncio.TimeoutError:
                raise bw.Toxtatildi("Javob kelmadi, bajarilmadi.")
            finally:
                S["javob"] = None
            if javob != "ha":
                raise bw.Toxtatildi("Bekor qilindi.")
            bw.tasdiqlandi = True

        bw.ruxsat = ruxsat

        async def ishla(matn):
            buyruq = matn.lower()
            if buyruq == "yop":
                await yop()
                return await bot.send_message(S["chat"], "Yopildi.")
            if buyruq in ("och", "/start") or not S["page"]:
                await yop()
                S["browser"] = await p.chromium.launch(args=["--disable-dev-shm-usage"])
                S["page"] = await S["browser"].new_page(viewport={"width": 390, "height": 740})
                S["page"].on("dialog", bw.sayt_sorovi)
                await S["page"].goto(await manzil(user), wait_until="domcontentloaded", timeout=60000)
                await S["page"].wait_for_timeout(3000)
                if buyruq in ("och", "/start"):
                    return await rasm(bot, "Ochildi. Xona/tugma nomini yozing: royxat / orqaga / yop")

            if buyruq.startswith("vazifa "):
                qadamlar = bw.VAZIFALAR.get(matn[7:].strip())
                if not qadamlar:
                    raise bw.Toxtatildi(f"Bunday vazifa yo'q. Mavjud: {', '.join(bw.VAZIFALAR)}")
            else:
                qadamlar = [matn]

            chiqish = io.StringIO()
            with contextlib.redirect_stdout(chiqish):
                for qadam in qadamlar:
                    await bw.bajar(S["page"], qadam)
            await rasm(bot, chiqish.getvalue() or "Bajarildi")

        @bot.on(events.NewMessage(incoming=True))
        async def xabar(event):
            sender = await event.get_sender()
            if not event.is_private or (sender.username or "").lower() not in ALLOWED:
                return
            matn = event.raw_text.strip()
            if S["javob"] and not S["javob"].done():
                if sender.id == S["egasi"]:
                    S["javob"].set_result(matn.lower())
                return
            if lock.locked():
                return await event.reply("Oldingi amal tugashini kuting.")
            async with lock:
                S["chat"], S["egasi"] = event.chat_id, sender.id
                try:
                    await ishla(matn)
                except Exception as xato:
                    await event.reply(f"TO'XTADI: {str(xato).splitlines()[0][:300]}", parse_mode=None)

        await bot.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())
