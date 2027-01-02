"""Kompaniya (A) -> Bo'lim (a1) -> Xodim sahifasi bo'yicha ichma-ich kirib ishlaydigan tizim."""
import asyncio
import datetime as dt
import getpass
import re

from playwright.async_api import Error as PlaywrightError, async_playwright

BOT = "@stleld_panel_bot"

# 1. YANGI TUGMA QO'SHISH UCHUN RUXSAT BO'LIMI
# Yangi tugma nomini shu ro'yxatga qo'shsangiz darhol ishlay boshlaydi.
RUXSAT_ETILGAN_TUGMALAR = [
    "A", "B", "C",
    "a1", "a2", "a3",
    "Bajarilsin", "Saqlash", "Tasdiqlash", "Bekor qilish", "Qaytarish",
    "Davom etish", "Keyingi", "Orqaga", "Yopish", "Tekshirildi", "Vazifa",
]

# True bo'lsa, ro'yxatda yo'q bo'lsa ham xodim ism-familiyasi yoki boshqa tugmalarga ruxsat beradi.
# Faqat yuqoridagi ro'yxatdagilar ishlashini xohlasangiz, False qilib qo'ying.
DINAMIK_NOMLARGA_RUXSAT = True

# 2. TAYYOR KETMA-KETLIKLAR
VAZIFALAR = {
    "namuna": [
        "A",
        "a1",
        "Xodim ismi",
        "ptichka Tekshirildi",
        "tanla Vazifa = Hisobot",
        "Bajarilsin",
    ],
}

# 3. TASDIQLASH SO'RALADIGAN XAVFLI TUGMALAR
XAVFLI = re.compile(
    r"save|submit|delete|remove|confirm|approve|apply|send|edit|insert|cancel|return|"
    r"saqla|o.?chir|tasdiq|yubor|bajaril|tahrir|davom|qaytar|bekor",
    re.IGNORECASE,
)

YORDAM = """
  Tugma nomi                 Xona / bo'lim / xodim / tugmani bosadi
  Tugma nomi #2              Bir xil nomli tugma 2 ta bo'lsa, 2-chisini bosadi
  ptichka Nomi               Ptichka qo'yadi (bor bo'lsa, o'chirib yubormaydi)
  ptichkasiz Nomi            Ptichkani oladi
  tanla Ro'yxat = Qiymat     Option ro'yxatidan kerakli vazifani tanlaydi
  optionlar Ro'yxat          Ochiladigan ro'yxat ichidagi barcha variantlarni ko'rsatadi
  grafik SELECTOR 0.25       Grafik chizig'ini chapdan 25% joyda bosadi
  royxat                     Ekrandagi tugma, ptichka va ro'yxatlarni ko'rsatadi
  vazifa Nomi                VAZIFALAR dagi tayyor ketma-ketlikni bajaradi
  orqaga                     Oldingi xonaga qaytadi
  chiq                       Dasturni yopadi
"""


class Toxtatildi(Exception):
    """Noaniqlik yoki xatolik bo'lsa, taxmin qilmasdan to'xtatadi."""


tasdiqlandi = False


async def sayt_sorovi(dialog):
    await (dialog.accept() if tasdiqlandi else dialog.dismiss())


def yoz(matn):
    qator = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {matn}"
    print(qator)
    with open("amallar.log", "a", encoding="utf-8") as f:
        f.write(qator + "\n")


def ruxsat_tekshir(nom):
    if not RUXSAT_ETILGAN_TUGMALAR or DINAMIK_NOMLARGA_RUXSAT:
        return
    toza = nom.strip().lower()
    ruxsatlar = {x.strip().lower() for x in RUXSAT_ETILGAN_TUGMALAR}
    if toza not in ruxsatlar:
        raise Toxtatildi(
            f"'{nom}' tugmasiga ruxsat berilmagan. "
            f"Ishlatish uchun uni RUXSAT_ETILGAN_TUGMALAR ro'yxatiga qo'shing."
        )


async def soha(page):
    """Ochiq oyna (modal/dialog) bo'lsa, orqadagi tugmalarga tegmasdan faqat uning ichidan qidiradi."""
    oynalar = page.locator('[role="dialog"]:visible, dialog[open], .modal:visible')
    n = await oynalar.count()
    return oynalar.nth(n - 1) if n else page


async def bitta(page, nom, rollar, indeks=None):
    """Nomi AYNAN mos keladigan ko'rinadigan elementni qaytaradi."""
    ruxsat_tekshir(nom)
    for _ in range(20):
        joy = await soha(page)
        qidiruv = [joy.get_by_role(r, name=nom, exact=True) for r in rollar]
        qidiruv.append(joy.get_by_label(nom, exact=True))
        if "button" in rollar:
            qidiruv.append(joy.get_by_text(nom, exact=True))

        for q in qidiruv:
            q = q.filter(visible=True)
            n = await q.count()
            if n == 1:
                return q.first
            if n > 1:
                if indeks is not None and 1 <= indeks <= n:
                    return q.nth(indeks - 1)
                raise Toxtatildi(
                    f"Ekranda '{nom}' nomli {n} ta bir xil tugma bor. Adashmaslik uchun bosilmadi.\n"
                    f"Aniq birini bosish uchun: '{nom} #1' yoki '{nom} #2' deb yozing."
                )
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
    els = joy.locator(
        'button, a, [role="button"], [role="tab"], [role="menuitem"], '
        'input, select, label, [role="checkbox"], [role="combobox"]'
    ).filter(visible=True)
    soni = await els.count()
    if soni == 0:
        print("Ekranda bosiladigan element topilmadi.")
        return

    korilgan = {}
    for i in range(soni):
        e = els.nth(i)
        tag = await e.evaluate("el => el.tagName.toLowerCase()")
        turi = (await e.get_attribute("type") or "").lower()
        rol = (await e.get_attribute("role") or "").lower()

        nom = (
            (await e.inner_text()).strip()
            or await e.get_attribute("aria-label")
            or await e.get_attribute("value")
            or await e.get_attribute("title")
            or await e.get_attribute("name")
        )
        if not nom:
            continue
        nom = " ".join(nom.split())[:80]

        if turi in ("checkbox", "radio") or rol in ("checkbox", "switch", "radio"):
            holat = "BELGILANGAN" if await e.is_checked() else "bo'sh"
            belgi = f"[Ptichka: {holat}]"
        elif tag == "select" or rol in ("combobox", "listbox"):
            belgi = "[Option ro'yxat]"
        else:
            belgi = "[Tugma]"

        kalit = f"{belgi} {nom}"
        korilgan[kalit] = korilgan.get(kalit, 0) + 1
        tartib = f" (#{korilgan[kalit]})" if korilgan[kalit] > 1 else ""
        print(f" - {belgi} {nom}{tartib}")


async def optionlarni_korsat(page, royxat_nomi):
    e = await bitta(page, royxat_nomi, ["combobox", "listbox", "button"])
    tag = await e.evaluate("el => el.tagName.toLowerCase()")
    if tag == "select":
        variantlar = await e.locator("option").all_inner_texts()
        print(f"'{royxat_nomi}' ichidagi variantlar:")
        for v in variantlar:
            if v.strip():
                print("  *", v.strip())
    else:
        await e.click()
        await page.wait_for_timeout(500)
        opts = (await soha(page)).locator('[role="option"], [role="menuitem"], li').filter(visible=True)
        print(f"'{royxat_nomi}' ichidagi variantlar:")
        for i in range(await opts.count()):
            txt = (await opts.nth(i).inner_text()).strip()
            if txt:
                print("  *", txt)


def nom_va_indeks(matn):
    m = re.match(r"^(.*?)\s+#(\d+)$", matn.strip())
    if m:
        return m.group(1).strip(), int(m.group(2))
    return matn.strip(), None


async def bajar(page, buyruq):
    global tasdiqlandi
    tasdiqlandi = False
    soz, _, qolgan = buyruq.strip().partition(" ")
    kalit = soz.lower()

    if kalit == "royxat":
        return await royxat(page)

    if kalit == "orqaga":
        await page.go_back()
        await page.wait_for_timeout(800)
        return yoz("Oldingi sahifaga qaytildi.")

    if kalit == "optionlar":
        return await optionlarni_korsat(page, qolgan.strip())

    if kalit in ("ptichka", "ptichkasiz"):
        nom, indeks = nom_va_indeks(qolgan)
        e = await bitta(page, nom, ["checkbox", "switch", "radio"], indeks)
        kerak = kalit == "ptichka"
        if await e.is_checked() == kerak:
            return yoz(f"'{nom}' allaqachon {'belgilangan' if kerak else 'ochirilgan'}.")
        if XAVFLI.search(nom):
            await ruxsat(page, buyruq)
        await e.click()
        await page.wait_for_timeout(400)
        if await e.is_checked() != kerak:
            raise Toxtatildi(f"Ptichka holati o'zgarmadi: {nom}")

    elif kalit == "tanla":
        if "=" not in qolgan:
            raise Toxtatildi("Noto'g'ri format. To'g'risi: tanla Ro'yxat nomi = Vazifa nomi")
        royxat_nomi, _, qiymat = (x.strip() for x in qolgan.partition("="))
        nom, indeks = nom_va_indeks(royxat_nomi)
        e = await bitta(page, nom, ["combobox", "listbox", "button"], indeks)
        if XAVFLI.search(nom) or XAVFLI.search(qiymat):
            await ruxsat(page, buyruq)
        if await e.evaluate("el => el.tagName.toLowerCase()") == "select":
            await e.select_option(label=qiymat)
        else:
            await e.click()
            await page.wait_for_timeout(400)
            opt = await bitta(page, qiymat, ["option", "menuitem", "button"])
            await opt.click()

    elif kalit == "grafik":
        qismlar = qolgan.rsplit(" ", 1)
        if len(qismlar) != 2:
            raise Toxtatildi("Noto'g'ri format. Masalan: grafik canvas 0.5")
        selector, ulush_str = qismlar
        ulush = float(ulush_str)
        if not (0.0 <= ulush <= 1.0):
            raise Toxtatildi("Ulush 0.0 dan 1.0 gacha bo'lishi kerak.")
        chiziq = (await soha(page)).locator(selector).filter(visible=True)
        n = await chiziq.count()
        if n != 1:
            raise Toxtatildi(f"Grafik elementi aniq emas: {n} ta topildi.")
        await chiziq.scroll_into_view_if_needed()
        quti = await chiziq.bounding_box()
        if not quti:
            raise Toxtatildi("Grafik koordinatasi aniqlanmadi.")
        await ruxsat(page, f"Grafik ({selector}) {int(ulush*100)}% nuqtasiga bosish")
        await page.mouse.click(quti["x"] + quti["width"] * ulush, quti["y"] + quti["height"] / 2)

    else:
        nom, indeks = nom_va_indeks(buyruq)
        e = await bitta(page, nom, ["button", "link", "tab", "menuitem", "option", "treeitem"], indeks)
        if XAVFLI.search(nom):
            await ruxsat(page, nom)
        await e.click()

    await page.wait_for_timeout(800)
    yoz(f"Bajarildi: {buyruq}")


async def bot_sahifasi():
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
    manzil = await bot_sahifasi()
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
                for qadam in qadamlar:
                    await bajar(page, qadam)
            except (Toxtatildi, PlaywrightError, ValueError) as xato:
                yoz(f"TO'XTADI: {xato}")
        await ctx.close()


if __name__ == "__main__":
    asyncio.run(main())
