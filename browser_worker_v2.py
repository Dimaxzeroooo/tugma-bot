"""Web app ichida tugmalarni NOMI bo'yicha bosadigan dastur.

O'rnatish (kompyuterda, bir marta):
    pip install playwright telethon==1.46.0
    playwright install chromium
Ishga tushirish:
    python browser_worker_v2.py

Dastur botning menyu tugmasidagi web app'ni Telegram orqali o'zi ochadi. Buning uchun
API ID, API hash va SHU dastur uchun YANGI sessiya kaliti so'raladi (avto-uzatish
kalitini ishlatmang).

Sayt yana login so'rasa, brauzer oynasida o'zingiz kirasiz. Kirish "profil" papkasida
saqlanadi (bu papkani hech kimga bermang va GitHub'ga yuklamang).
"""
import asyncio
import datetime as dt
import getpass
import re

from playwright.async_api import Error as PlaywrightError, async_playwright

BOT = "@stleld_panel_bot"  # web app ulangan bot

# Tayyor vazifalar. Yangi tugma yoki vazifa qo'shish uchun shu yerga qator yozing.
# Yozilishi buyruqlar bilan bir xil (pastdagi YORDAM ga qarang).
VAZIFALAR = {
    "namuna": [
        "A",                        # kompaniya
        "a1",                       # bo'lim
        "Xodim ismi",               # xodim sahifasi
        "ptichka Tekshirildi",
        "tanla Vazifa = Hisobot",
        "Bajarilsin",
    ],
}

# Bu so'zlar bor tugma bosilishidan oldin har doim sizdan so'raladi
XAVFLI = re.compile(
    r"save|submit|delete|remove|confirm|approve|apply|send|edit|insert|"
    r"saqla|o.?chir|tasdiq|yubor|bajaril|tahrir", re.IGNORECASE)

YORDAM = """
  Tugma nomi                 tugmani bosadi (masalan: A, keyin a1, keyin xodim ismi)
  ptichka Nomi               ptichka qo'yadi (bor bo'lsa, o'chirib yubormaydi)
  ptichkasiz Nomi            ptichkani oladi
  tanla Ro'yxat = Qiymat     ochiladigan ro'yxatdan tanlaydi
  grafik SELECTOR 0.25       grafik chizig'ini chapdan 25% joyda bosadi
  royxat                     ekrandagi tugma va ptichkalarni ko'rsatadi
  vazifa Nomi                VAZIFALAR dagi tayyor ketma-ketlikni bajaradi
  orqaga                     oldingi sahifaga qaytadi
  chiq                       dasturni yopadi
"""


class Toxtatildi(Exception):
    """Dastur taxmin qilmaydi: noaniqlik bo'lsa to'xtaydi."""


tasdiqlandi = False  # siz "ha" degan amaldagina saytning so'rovi qabul qilinadi


async def sayt_sorovi(dialog):
    await (dialog.accept() if tasdiqlandi else dialog.dismiss())


def yoz(matn):
    qator = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {matn}"
    print(qator)
    with open("amallar.log", "a", encoding="utf-8") as f:
        f.write(qator + "\n")


async def soha(page):
    """Ochiq oyna (dialog) bo'lsa, faqat uning ichidan qidiradi."""
    oynalar = page.locator('[role="dialog"]:visible, dialog[open]')
    n = await oynalar.count()
    return oynalar.nth(n - 1) if n else page


async def bitta(page, nom, rollar):
    """Nomi AYNAN mos keladigan yagona ko'rinadigan elementni qaytaradi."""
    for _ in range(20):  # sahifa yuklanishini 10 soniyagacha kutadi
        joy = await soha(page)
        qidiruv = [joy.get_by_role(r, name=nom, exact=True) for r in rollar]
        qidiruv.append(joy.get_by_label(nom, exact=True))
        if "button" in rollar:
            qidiruv.append(joy.get_by_text(nom, exact=True))
        for q in qidiruv:
            q = q.filter(visible=True)
            n = await q.count()
            if n == 1:
                return q
            if n > 1:
                raise Toxtatildi(f"'{nom}' nomli {n} ta element bor. Hech biri bosilmadi.")
        await page.wait_for_timeout(500)
    raise Toxtatildi(f"'{nom}' topilmadi. 'royxat' deb yozib, aniq nomini ko'ring.")


async def ruxsat(page, amal):
    javob = await asyncio.to_thread(input, f"DIQQAT: '{amal}' bajarilsinmi? (ha/yo'q): ")
    if javob.strip().lower() != "ha":
        raise Toxtatildi("Bekor qilindi.")
    global tasdiqlandi
    tasdiqlandi = True
    await page.screenshot(path=f"oldin_{dt.datetime.now():%H%M%S}.png")


async def royxat(page):
    joy = await soha(page)
    els = joy.locator('button, a, [role="button"], [role="tab"], [role="menuitem"], '
                      'input, select, label, [role="checkbox"]').filter(visible=True)
    for i in range(await els.count()):
        e = els.nth(i)
        nom = (await e.inner_text()).strip() or await e.get_attribute("aria-label") \
            or await e.get_attribute("value") or await e.get_attribute("title")
        if nom:
            print(" -", " ".join(nom.split())[:80])


async def bajar(page, buyruq):
    global tasdiqlandi
    tasdiqlandi = False
    soz, _, qolgan = buyruq.strip().partition(" ")
    kalit = soz.lower()
    if kalit == "royxat":
        return await royxat(page)
    if kalit == "orqaga":
        await page.go_back()
    elif kalit in ("ptichka", "ptichkasiz"):
        e = await bitta(page, qolgan, ["checkbox", "switch", "radio"])
        kerak = kalit == "ptichka"
        if await e.is_checked() != kerak:
            if XAVFLI.search(qolgan):
                await ruxsat(page, buyruq)
            await e.click()
        if await e.is_checked() != kerak:
            raise Toxtatildi(f"Ptichka holati o'zgarmadi: {qolgan}")
    elif kalit == "tanla":
        royxat_nomi, _, qiymat = (x.strip() for x in qolgan.partition("="))
        e = await bitta(page, royxat_nomi, ["combobox", "listbox", "button"])
        if await e.evaluate("el => el.tagName") == "SELECT":
            await e.select_option(label=qiymat)
        else:
            await e.click()
            await (await bitta(page, qiymat, ["option", "menuitem", "button"])).click()
    elif kalit == "grafik":
        selector, ulush = qolgan.rsplit(" ", 1)
        chiziq = (await soha(page)).locator(selector).filter(visible=True)
        if await chiziq.count() != 1:
            raise Toxtatildi(f"Grafik selektori aniq emas: {await chiziq.count()} ta topildi.")
        await chiziq.scroll_into_view_if_needed()
        quti = await chiziq.bounding_box()
        await ruxsat(page, buyruq)  # grafikda bosish yozuvni o'zgartirishi mumkin
        await page.mouse.click(quti["x"] + quti["width"] * float(ulush), quti["y"] + quti["height"] / 2)
    else:
        nom = buyruq.strip()
        e = await bitta(page, nom, ["button", "link", "tab", "menuitem", "option", "treeitem"])
        if XAVFLI.search(nom):
            await ruxsat(page, nom)
        await e.click()
    await page.wait_for_timeout(800)
    yoz(f"Bajarildi: {buyruq}")


async def bot_sahifasi():
    """Botning "Ochish" tugmasini bosgandek, web app manzilini Telegramdan oladi."""
    from telethon import TelegramClient
    from telethon.sessions import StringSession
    from telethon.tl import types
    from telethon.tl.functions.messages import RequestWebViewRequest
    from telethon.tl.functions.users import GetFullUserRequest

    api_id = int(input("API ID: ").strip())
    api_hash = getpass.getpass("API hash (ko'rinmaydi): ").strip()
    kalit = getpass.getpass("Sessiya kaliti (ko'rinmaydi): ").strip()
    async with TelegramClient(StringSession(kalit), api_id, api_hash) as tg:
        bot = await tg.get_input_entity(BOT)
        tugma = (await tg(GetFullUserRequest(bot))).full_user.bot_info.menu_button
        if not isinstance(tugma, types.BotMenuButton):
            raise SystemExit(f"{BOT} da web app menyu tugmasi yo'q.")
        natija = await tg(RequestWebViewRequest(
            peer=bot, bot=bot, platform="android", from_bot_menu=True, url=tugma.url))
        return natija.url


async def main():
    manzil = await bot_sahifasi()  # manzil ichida kirish ma'lumoti bor: ekranga chiqarilmaydi
    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context("profil", headless=False)
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        page.on("dialog", sayt_sorovi)
        await page.goto(manzil, wait_until="domcontentloaded", timeout=60000)
        await asyncio.to_thread(input, "Sahifa ochilgach Enter bosing...")
        print(YORDAM)
        while True:
            buyruq = (await asyncio.to_thread(input, "> ")).strip()
            if not buyruq:
                continue
            if buyruq.lower() == "chiq":
                break
            if buyruq.lower().startswith("vazifa "):
                qadamlar = VAZIFALAR.get(buyruq[7:].strip())
                if not qadamlar:
                    print("Bunday vazifa yo'q:", ", ".join(VAZIFALAR))
                    continue
            else:
                qadamlar = [buyruq]
            try:
                for qadam in qadamlar:  # bitta qadam xato bo'lsa, keyingilari bajarilmaydi
                    await bajar(page, qadam)
            except (Toxtatildi, PlaywrightError, ValueError) as xato:
                yoz(f"TO'XTADI: {xato}")
        await ctx.close()


if __name__ == "__main__":
    asyncio.run(main())
