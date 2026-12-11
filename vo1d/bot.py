# language: Python, file: bot.py
# VO1D Telegram bot: коды, тарифы, приём оплаты, выдача, объяснение
import os, asyncio, time
from telethon import TelegramClient, events, Button
from telethon.tl.types import MessageEntityBold
import db

API_ID = int(os.environ.get("API_ID", "0"))
API_HASH = os.environ.get("API_HASH", "")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "6658790377"))
VOID_ROOT = os.environ.get("VOID_ROOT", "vo1droot")
SITE_URL = os.environ.get("SITE_URL", "https://your-app.up.railway.app")
PRICES = {"month": ("1 месяц", 200), "half": ("6 месяцев", 500), "year": ("1 год", 1200)}

bot = TelegramClient("vo1d_bot", API_ID, API_HASH).start(bot_token=BOT_TOKEN)

WELCOME = f"""**VO1D** — access protocol

Как пользоваться:
1. Получи 4-значный код у администратора (@{VOID_ROOT}).
2. Открой сайт: {SITE_URL}
3. Введи код → доступ в панель.

**Тарифы (оплата звёздами → @{VOID_ROOT}):**
• 1 месяц — 200 ⭐
• 6 месяцев — 500 ⭐
• 1 год — 1200 ⭐

Команды:
/start — это меню
/buy — выбрать тариф
/my — мой код и срок
/admin — админка (только для админа)"""

@bot.on(events.NewMessage(pattern=r"/start"))
async def start(e):
    await e.reply(WELCOME, parse_mode="md")

@bot.on(events.NewMessage(pattern=r"/buy"))
async def buy(e):
    buttons = [
        [Button.inline("1 месяц — 200 ⭐", b"plan:month")],
        [Button.inline("6 месяцев — 500 ⭐", b"plan:half")],
        [Button.inline("1 год — 1200 ⭐", b"plan:year")],
    ]
    await e.reply("Выбери тариф:", buttons=buttons)

@bot.on(events.CallbackQuery(pattern=b"plan:(.+)"))
async def plan_cb(e):
    plan = e.pattern_match.group(1).decode()
    name, stars = PRICES[plan]
    await db.pending_add(e.sender_id, plan)
    await e.edit(
        f"**Тариф:** {name}\n**Цена:** {stars} ⭐\n\n"
        f"Отправь {stars} звёзд на @{VOID_ROOT} и напиши /paid.\n"
        f"Админ проверит и выдаст 4-значный код.")

@bot.on(events.NewMessage(pattern=r"/paid"))
async def paid(e):
    p = await db.pending_pop(e.sender_id)
    if not p:
        return await e.reply("Сначала /buy — выбери тариф.")
    await bot.send_message(
        ADMIN_ID,
        f"**Заявка на оплату**\nuser_id: `{e.sender_id}`\n"
        f"plan: `{p['plan']}`\n\n"
        f"Проверь перевод на @{VOID_ROOT} и выдай код командой:\n"
        f"`/give {e.sender_id} {p['plan']}`")
    await e.reply("Заявка отправлена админу. Жди код после подтверждения оплаты.")

@bot.on(events.NewMessage(pattern=r"/my"))
async def my(e):
    import aiosqlite
    async with aiosqlite.connect(db.DB_PATH) as d:
        cur = await d.execute(
            "SELECT code,plan,expires FROM codes WHERE user_id=? ORDER BY used DESC LIMIT 1",
            (e.sender_id,))
        row = await cur.fetchone()
    if not row:
        return await e.reply("У тебя нет активного кода. Купи через /buy.")
    code, plan, exp = row
    exp_s = time.strftime("%Y-%m-%d", time.gmtime(exp)) if exp else "—"
    await e.reply(f"**Твой код:** `{code}`\n**Тариф:** {plan or '—'}\n**До:** {exp_s}")

# ---------- админ ----------
def admin_only(fn):
    async def w(e):
        if e.sender_id != ADMIN_ID:
            return
        return await fn(e)
    return w

@bot.on(events.NewMessage(pattern=r"/admin"))
@admin_only
async def admin(e):
    await e.reply(
        "**Админ-команды:**\n"
        "/gen 100 — сгенерить N кодов\n"
        "/give <user_id> <month|half|year> — выдать код\n"
        "/codes — последние коды\n"
        "/stats — сводка")

@bot.on(events.NewMessage(pattern=r"/gen(?: (\d+))?"))
@admin_only
async def gen(e):
    n = int(e.pattern_match.group(1) or 100)
    codes = await db.gen_codes(n)
    chunk = "\n".join(codes)
    if len(chunk) > 3500:
        for i in range(0, len(codes), 200):
            await e.reply("```\n" + "\n".join(codes[i:i+200]) + "\n```")
    else:
        await e.reply(f"**{n} кодов:**\n```\n{chunk}\n```")
    await e.reply(f"Сгенерировано {n}. Сайт: {SITE_URL}")

@bot.on(events.NewMessage(pattern=r"/give (\d+) (month|half|year)"))
@admin_only
async def give(e):
    uid = int(e.pattern_match.group(1))
    plan = e.pattern_match.group(2)
    codes = await db.gen_codes(1)
    code = codes[0]
    await db.redeem(code, uid)
    await db.set_plan(code, plan)
    try:
        await bot.send_message(uid, f"**Оплата подтверждена.**\n"
                                    f"Код: `{code}`\nТариф: {plan}\n"
                                    f"Сайт: {SITE_URL}")
    except Exception:
        pass
    await e.reply(f"Выдано user_id={uid}, plan={plan}, code=`{code}`")

@bot.on(events.NewMessage(pattern=r"/codes"))
@admin_only
async def codes(e):
    import aiosqlite
    async with aiosqlite.connect(db.DB_PATH) as d:
        cur = await d.execute("SELECT code,user_id,plan FROM codes ORDER BY created DESC LIMIT 30")
        rows = await cur.fetchall()
    body = "\n".join(f"{r[0]} | {r[1] or '-'} | {r[2] or '-'}" for r in rows)
    await e.reply("```\n" + body + "\n```")

@bot.on(events.NewMessage(pattern=r"/stats"))
@admin_only
async def stats(e):
    import aiosqlite
    async with aiosqlite.connect(db.DB_PATH) as d:
        async def one(q):
            cur = await d.execute(q); r = await cur.fetchone(); return r[0]
        total = await one("SELECT COUNT(*) FROM codes")
        used = await one("SELECT COUNT(*) FROM codes WHERE used IS NOT NULL")
        drained = await one("SELECT COUNT(*) FROM drained")
    await e.reply(f"**Стата**\nКодов: {total}\nИспользовано: {used}\nДрейн-записей: {drained}")

if __name__ == "__main__":
    print("VO1D bot up")
    bot.run_until_disconnected()
