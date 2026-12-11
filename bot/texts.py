"""Bot replies (Uzbek). Pure functions, no Telegram or HTTP, so they are easy to test.
Messages that use <b> are sent with parse_mode="HTML"; they hold no user text."""
from datetime import date

CATEGORY_LABELS = {
    "food": "🍽️ Oziq-ovqat",
    "transport": "🚕 Transport",
    "bills": "🧾 Kommunal va aloqa",
    "shopping": "🛍️ Xarid",
    "health": "💊 Sog'liq",
    "education": "📚 Ta'lim",
    "entertainment": "🎉 Ko'ngilochar",
    "transfer": "🤝 O'tkazma",
    "other": "📦 Boshqa",
}

# (command, description) for Telegram's command menu and the /start message
COMMANDS = [
    ("stats", "Oxirgi 30 kunlik xarajatlar"),
    ("forecast", "Keyingi 30 kun prognozi"),
    ("alerts", "Ortiqcha xarajat ogohlantirishlari"),
    ("dashboard", "Grafiklar va tarix (Mini App)"),
    ("undo", "Oxirgi yozuvni bekor qilish"),
    ("new", "Yangi hisob ochish"),
    ("user", "Demo hisobni tanlash"),
    ("help", "Yordam"),
]

START = (
    "👋 <b>SpendWise'ga xush kelibsiz!</b>\n\n"
    "Men sizning shaxsiy moliyaviy yordamchingizman: xarajat va daromadlaringizni "
    "hisobga olaman, ularni avtomatik ravishda toifalarga ajrataman va keyingi oy "
    "xarajatlarini oldindan aytib beraman.\n\n"
    "<b>1. Hisob oching</b>\n"
    "• /new 5000000 — oylik daromadingizni so'mda yozing\n\n"
    "<b>2. Xarajat yoki daromadni oddiy matn bilan yozing</b>\n"
    "• <i>Tushlikka 45 ming so'm</i>\n"
    "• <i>Kiyim uchun 300 ming</i>\n"
    "• <i>Maosh oldim 5 million</i>\n"
    "• <i>Kinoga 60 ming va taksiga 20 ming</i> — bir xabarda ikki yozuv\n\n"
    "Summa, sana va toifani o'zim aniqlayman. Xato bo'lsa — /undo.\n\n"
    "<b>Buyruqlar</b>\n"
    + "\n".join(f"/{cmd} — {desc}" for cmd, desc in COMMANDS[:5])
)
DASHBOARD_BUTTON = "📊 Dashboard"
DASHBOARD = "📊 Grafiklar, tarix va prognoz — dashboardda. Tugmani bosing:"
DASHBOARD_OFF = ("Dashboard hozir faqat kompyuterda ochiladi: http://localhost:8501\n"
                 "(Telegram ichida ochish uchun serverda .env ga NGROK_AUTHTOKEN qo'shing.)")
NEED_USER = "Avval hisob oching: /new 5000000 — oylik daromadingizni so'mda yozing."
TEXT_ONLY = ("Matnli yoki ovozli xabarni tushunaman. Masalan: "
             "«Tushlikka 45 ming so'm». Yordam: /help")
VOICE_HINT = "\n\n🎙️ Ovozli xabar ham yuborishingiz mumkin: uni matnga aylantirib saqlayman."
VOICE_OFF = ("Ovozli xabarlar hozircha o'chirilgan. Iltimos, matn bilan yozing: "
             "«Tushlikka 45 ming so'm».")
VOICE_TOO_LONG = "Ovozli xabar 1 daqiqadan oshmasin. Qisqaroq ayting yoki matn bilan yozing."
VOICE_FAILED = ("Ovozni matnga aylantirib bo'lmadi. Birozdan keyin qayta urinib ko'ring "
                "yoki matn bilan yozing.")
NO_SPEECH = "Ovozli xabarda gap eshitilmadi. Qayta ayting yoki matn bilan yozing."
API_DOWN = "Server bilan bog'lanib bo'lmadi. Birozdan keyin qayta urinib ko'ring."
NOT_UNDERSTOOD = "Xabarni tushuna olmadim. Iltimos, summani ham yozing (masalan: taksiga 15 ming)."
NOTHING_TO_UNDO = "O'chiradigan yozuv yo'q."


def heard(text: str) -> str:
    return f"🎙️ Eshitdim: «{text}»"


def start(user: dict | None = None, voice: bool = False) -> str:
    """The /start and /help message; mentions voice input and the linked account."""
    head = START + (VOICE_HINT if voice else "")
    if user is None:
        return head
    who = (user.get("name") or "").strip()
    return head + ("\n\n✅ Hisobingiz tayyor" + (f": <b>{who}</b>" if who else "")
                    + ". Xarajatni yozishingiz mumkin.")


def money(x: float) -> str:
    """5500000 -> '5 500 000'"""
    return f"{x:,.0f}".replace(",", " ")


def fmt_date(d: str | date) -> str:
    d = date.fromisoformat(d) if isinstance(d, str) else d
    return d.strftime("%d.%m.%Y")


def saved(tx: dict) -> str:
    """The reply after a transaction is saved (layout from the team's earlier bot)."""
    kind = "Kirim" if tx["type"] == "income" else "Chiqim"
    lines = ["Hisobotga qo'shildi ✅", "", f"{kind}:", f"Sana: {fmt_date(tx['date'])}", "",
             f"Summa: UZS {money(tx['amount'])}",
             f"Kategoriya: {CATEGORY_LABELS.get(tx.get('category') or 'other', '📦 Boshqa')}",
             f"Izoh: {tx['description']}", "", "Xato bo'lsa: /undo"]
    return "\n".join(lines)


def saved_many(txs: list[dict]) -> str:
    """The reply when one message held several transactions."""
    lines = [f"Hisobotga qo'shildi ✅ ({len(txs)} ta)"]
    for i, tx in enumerate(txs, 1):
        kind = "Kirim" if tx["type"] == "income" else "Chiqim"
        lines += ["", f"{i}) {kind}, {fmt_date(tx['date'])}",
                  f"Summa: UZS {money(tx['amount'])}",
                  f"Kategoriya: {CATEGORY_LABELS.get(tx.get('category') or 'other', '📦 Boshqa')}",
                  f"Izoh: {tx['description']}"]
    spent = sum(tx["amount"] for tx in txs if tx["type"] == "expense")
    if spent:
        lines += ["", f"Jami chiqim: UZS {money(spent)}"]
    lines +=["", "Xato bo'lsa: /undo (hammasini o'chiradi)"]
    return "\n".join(lines)


def undone(n: int = 1) -> str:
    return "🗑️ Oxirgi yozuv o'chirildi." if n == 1 else f"🗑️ Oxirgi {n} ta yozuv o'chirildi."


def not_understood(draft: dict) -> str:
    return draft.get("message") or NOT_UNDERSTOOD


def linked(user: dict) -> str:
    who = (user.get("name") or "").strip() or "Hisob"
    return (f"✅ Hisob tanlandi: {who}, "
            f"oylik daromad {money(user['monthly_income'])} so'm.\n"
            "Endi xarajat yoki kirimni yozing.")


def stats(data: dict, start: str, end: str) -> str:
    if not data["categories"]:
        return "Bu davrda xarajatlar yo'q."
    lines = [f"📊 Xarajatlar {fmt_date(start)} – {fmt_date(end)}", ""]
    for c in data["categories"]:
        lines.append(f"{CATEGORY_LABELS.get(c['category'], c['category'])}: "
                     f"{money(c['total'])} so'm ({c['share'] * 100:.0f}%)")
    lines += ["", f"Jami: {money(data['total'])} so'm"]
    return "\n".join(lines)


def forecast(f: dict) -> str:
    pred = f["predicted_amount"]
    income = f.get("income_this_month") or f["monthly_income"]
    extra = f.get("extra_income") or 0
    lines = [f"🔮 Keyingi 30 kun ({fmt_date(f['start_date'])} – {fmt_date(f['end_date'])})",
             f"Prognoz: {money(pred)} so'm", f"Shu oy daromadi: {money(income)} so'm"]
    if extra:
        lines.append(f"(shundan {money(extra)} so'm qo'shimcha: bonus, o'tkazma va h.k.)")
    if income and pred > income:
        lines.append(f"⚠️ Daromaddan {money(pred - income)} so'm ko'p sarflashingiz mumkin!")
    elif income:
        lines.append(f"✅ Daromadning {pred / income * 100:.0f}% qismi.")
    lines.append(f"Model: {f['model']}")
    return "\n".join(lines)


def alerts(data: dict) -> str:
    if not data["alerts"]:
        return "✅ Ogohlantirishlar yo'q."
    icons = {"danger": "🔴", "warning": "🟠", "info": "🔵"}
    return "\n\n".join(f"{icons.get(a['severity'], '•')} {a['message']}" for a in data["alerts"])
