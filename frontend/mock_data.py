"""Mock data for the SpendWise dashboard.

Generates Uzbek-style transactions (Payme, Click, Uzum, Korzinka, Yandex Go, kommunal ...)
in the same columns as the team dataset: id, user_id, date, amount, type, description, category.
Used until Bekzod's API is ready (set SPENDWISE_API_URL to switch to the real backend).
"""
from __future__ import annotations

import random
from datetime import date, timedelta

CATEGORIES = ["food", "transport", "bills", "shopping", "health",
              "education", "entertainment", "transfer", "other"]

# (description templates, min amount, max amount, typical times per month) in UZS
_TEMPLATES = {
    "food": (["Korzinka supermarket", "Makro do'kon", "Havas market", "Evos lavash",
              "Oqtepa Lavash", "Bon! cafe", "Yandex Eda buyurtma", "Choyxona osh"], 25_000, 220_000, 14),
    "transport": (["Yandex Go taksi", "Metro karta to'ldirish", "MyTaxi", "Benzin AYOQSH",
                   "Avtobus ATTO karta"], 5_000, 90_000, 12),
    "bills": (["Kommunal to'lov (gaz)", "Elektr energiya", "Uzmobile balans", "Beeline balans",
               "Internet Uzonline", "Ucell paket"], 30_000, 250_000, 4),
    "shopping": (["Uzum Market buyurtma", "Wildberries", "Texnomart", "Mediapark",
                  "Kiyim do'koni Samarqand Darvoza"], 60_000, 900_000, 3),
    "health": (["Dorixona", "Shifoxona ko'rik", "Stomatologiya"], 30_000, 400_000, 1),
    "education": (["Kurs to'lovi (IELTS)", "Kitob do'koni Asaxiy", "Udemy kurs"], 50_000, 600_000, 1),
    "entertainment": (["Kinoteatr Magic Cinema", "Spotify obuna", "Netflix", "Bowling", "Playstation klub"],
                      20_000, 180_000, 3),
    "transfer": (["Payme o'tkazma", "Click o'tkazma", "Karta-karta o'tkazma (Humo)"], 50_000, 500_000, 2),
    "other": (["Sovg'a", "Xayriya", "Naqd yechish bankomat"], 20_000, 300_000, 1),
}

USERS = [
    {"id": 1, "name": "Aziza (student)",     "monthly_income": 3_500_000},
    {"id": 2, "name": "Jasur (developer)",   "monthly_income": 12_000_000},
    {"id": 3, "name": "Dilnoza (teacher)",   "monthly_income": 5_500_000},
    {"id": 4, "name": "Sardor (freelancer)", "monthly_income": 7_000_000},
]


# share of income each mock user spends -> different demo situations
# (Jasur: on track, Dilnoza: close to the limit, Aziza and Sardor: overspending)
_SPEND_RATIO = {1: 1.05, 2: 0.62, 3: 0.86, 4: 1.12}


def _round_sum(x: float) -> int:
    return int(round(x / 500.0) * 500)


def generate_transactions(user: dict, months: int = 6, end: date | None = None, seed: int = 0) -> list[dict]:
    rng = random.Random(seed * 1000 + user["id"])
    end = end or date.today()
    start = end - timedelta(days=30 * months)
    spend_scale = user["monthly_income"] / 6_000_000  # richer users spend more
    rows: list[dict] = []
    # monthly salary
    d = date(start.year, start.month, 5)
    while d <= end:
        if d >= start:
            rows.append({"user_id": user["id"], "date": d.isoformat(), "amount": user["monthly_income"],
                         "type": "income", "description": "Oylik maosh", "category": "transfer"})
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 5)
    # expenses
    for cat, (descs, lo, hi, per_month) in _TEMPLATES.items():
        n = int(per_month * months * rng.uniform(0.8, 1.2))
        for _ in range(n):
            day = start + timedelta(days=rng.randrange((end - start).days + 1))
            amt = rng.uniform(lo, hi) * (0.6 + 0.8 * spend_scale)
            if day.weekday() >= 5 and cat in ("food", "entertainment"):
                amt *= 1.3
            rows.append({"user_id": user["id"], "date": day.isoformat(), "amount": _round_sum(amt),
                         "type": "expense", "description": rng.choice(descs), "category": cat})
    # scale expenses so that average monthly spending = ratio * income
    exp = [r for r in rows if r["type"] == "expense"]
    target = _SPEND_RATIO.get(user["id"], 0.85) * user["monthly_income"] * months
    k = target / max(sum(r["amount"] for r in exp), 1)
    for r in exp:
        r["amount"] = max(_round_sum(r["amount"] * k), 1000)
    rows.sort(key=lambda r: r["date"])
    for i, r in enumerate(rows, 1):
        r["id"] = user["id"] * 100_000 + i
    return rows


def all_transactions() -> list[dict]:
    out: list[dict] = []
    for u in USERS:
        out.extend(generate_transactions(u))
    return out


# Very small keyword categorizer: stands in for Ulugbek's categorize() until the API is ready
_KEYWORDS = {
    "food": ["korzinka", "makro", "havas", "evos", "lavash", "cafe", "kafe", "eda", "osh", "non", "restoran", "food"],
    "transport": ["taksi", "taxi", "yandex go", "metro", "benzin", "avtobus", "mytaxi"],
    "bills": ["kommunal", "gaz", "elektr", "uzmobile", "beeline", "ucell", "internet", "mobiuz"],
    "shopping": ["uzum", "wildberries", "texnomart", "mediapark", "kiyim", "market"],
    "health": ["dori", "apteka", "shifoxona", "klinika", "stomatolog"],
    "education": ["kurs", "kitob", "udemy", "ielts", "kontrakt"],
    "entertainment": ["kino", "cinema", "spotify", "netflix", "bowling", "playstation", "konsert"],
    "transfer": ["o'tkazma", "otkazma", "payme", "click", "perevod", "humo", "uzcard"],
}


def mock_categorize(text: str) -> str:
    t = text.lower()
    for cat, words in _KEYWORDS.items():
        if any(w in t for w in words):
            return cat
    return "other"
