#!/usr/bin/env python3
"""
SpendWise (Team 39) - synthetic Uzbek-style transaction generator.

Creates:
  data/transactions.csv : id,user_id,date,amount,type,description,category
  data/users.csv        : user_id,name,monthly_income

All amounts are in UZS. Descriptions are in Uzbek (Latin), Russian, or mixed.
Same --seed always gives the same dataset.

Usage:
  python data/generate.py                  # 50 users -> data/
  python data/generate.py --users 60 --seed 7 --out data
"""
import argparse
import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

END_DATE = date(2026, 11, 22)
CATEGORIES = ["food", "transport", "bills", "shopping", "health",
              "education", "entertainment", "transfer", "other"]

NAMES = [("Aziz", "Азиз"), ("Dilnoza", "Дилноза"), ("Sardor", "Сардор"),
         ("Madina", "Мадина"), ("Javohir", "Жавохир"), ("Malika", "Малика"),
         ("Bobur", "Бобур"), ("Nigora", "Нигора"), ("Alisher", "Алишер"),
         ("Zarina", "Зарина"), ("Timur", "Тимур"), ("Kamola", "Камола"),
         ("Rustam", "Рустам"), ("Shahzoda", "Шахзода")]
COMPANIES = ["Uzum", "Artel", "Ipoteka Bank", "EPAM", "Uzbekneftegaz", "Click",
             "Payme", "Korzinka", "MyTaxi", "IT Park"]

# Spending kinds. w = relative weight inside the category, med = median UZS,
# sig = lognormal sigma. {m} = merchant, {n} = person name.
KINDS = {
    "food": [
        dict(w=6, med=55_000, sig=0.55,
             m=["Korzinka", "Makro", "Havas", "Bi-Bi", "Carrefour", "Oqtepa Lavash",
                "Bellissimo", "Les Ailes", "Safia", "Chaikhana Plov Markazi",
                "Non va Somsa", "Uzum Tezkor", "Express24", "Yandex Eats"],
             uz=["{m} do'koni xaridi", "Oziq-ovqat {m}", "{m} da to'lov",
                 "Tushlik {m}", "Payme: {m}", "{m} Chilonzor filiali", "Kechki ovqat {m}"],
             ru=["Оплата {m}", "Продукты {m}", "Обед {m}", "Click: {m}",
                 "{m} Юнусабад", "Покупка {m}", "Ужин {m}"]),
        dict(w=2, med=32_000, sig=0.45,
             m=["Evos", "Max Way", "KFC", "Burger King", "Bon!", "Coffee Hub", "Starbucks"],
             uz=["{m} fast food", "{m} kofe va desert", "Payme: {m}"],
             ru=["{m} фастфуд", "Кофе {m}", "Click: {m}", "Оплата {m}"]),
    ],
    "transport": [
        dict(w=5, med=1_400, sig=0.0, fixed=True,
             m=["Metro Toshkent", "Avtobus", "Tashkent Card"],
             uz=["Metro yo'l haqi", "Avtobus to'lovi", "{m} yo'l kira"],
             ru=["Проезд метро", "Оплата автобуса", "{m} проезд"]),
        dict(w=4, med=28_000, sig=0.5,
             m=["Yandex Go", "MyTaxi", "inDrive", "Millennium Taxi"],
             uz=["{m} taksi", "{m} safar", "Yandex Go buyurtma", "Taksi to'lovi {m}"],
             ru=["{m} поездка", "Такси {m}", "Yandex Go заказ", "Оплата такси {m}"]),
        dict(w=0.6, med=220_000, sig=0.35,
             m=["Petro AZS", "Gaz AZS", "UzPetrol", "Mustang AZS"],
             uz=["Benzin {m}", "{m} yoqilg'i quyish", "Metan {m}"],
             ru=["Бензин {m}", "{m} заправка", "Метан {m}"]),
    ],
    "shopping": [
        dict(w=7, med=180_000, sig=0.7,
             m=["Uzum Market", "Wildberries", "LC Waikiki", "Zara", "Koton", "Mango",
                "Chorsu bozori", "Mirobod bozori", "Asaxiy", "Ozon"],
             uz=["{m} xarid", "Kiyim {m}", "Payme: {m}", "Online buyurtma {m}"],
             ru=["Покупка {m}", "Одежда {m}", "Click: {m}", "Заказ {m}"]),
        dict(w=2.5, med=90_000, sig=0.5,
             m=["Hozmag", "Olcha", "Uzum Market", "Maxi Market"],
             uz=["Uy-ro'zg'or buyumlari {m}", "{m} maishiy tovarlar"],
             ru=["Хозтовары {m}", "{m} товары для дома"]),
        dict(w=0.1, med=2_000_000, sig=0.55,
             m=["Texnomart", "Mediapark", "Asaxiy", "Olcha"],
             uz=["{m} texnika xaridi", "Telefon/noutbuk {m}"],
             ru=["Техника {m}", "{m} электроника"]),
    ],
    "health": [
        dict(w=1, med=95_000, sig=0.7,
             m=["Dori-Darmon", "Pharmatex", "Grand Pharm", "Med Plus Klinika", "Shifo Lab"],
             uz=["{m} dorixona", "Dori xaridi {m}", "{m} shifokor ko'rigi", "Tahlil {m}"],
             ru=["Аптека {m}", "Лекарства {m}", "{m} приём врача", "Анализы {m}"]),
    ],
    "education": [
        dict(w=1, med=250_000, sig=0.6,
             m=["Najot Ta'lim", "IELTS Zone", "Udemy", "Coursera", "Kitob Olami", "Inha Library"],
             uz=["{m} kurs to'lovi", "Kitob {m}", "{m} o'qish uchun to'lov"],
             ru=["Оплата курса {m}", "Книги {m}", "{m} обучение"]),
    ],
    "entertainment": [
        dict(w=1, med=75_000, sig=0.6,
             m=["Magic Cinema", "Platinum Cinema", "Netflix", "Spotify", "Steam",
                "PlayStation Store", "Bowling Time", "Tashkent City Park"],
             uz=["{m} kino/o'yin-kulgi", "{m} obuna", "{m} chiptasi", "Payme: {m}"],
             ru=["{m} кино", "Подписка {m}", "Билеты {m}", "Click: {m}"]),
    ],
    "transfer": [
        dict(w=1, med=180_000, sig=0.6, m=["Click", "Payme", "Humo", "Uzcard"],
             uz=["Karta-karta o'tkazma {n}", "{m} orqali {n} ga o'tkazma", "P2P {n}"],
             ru=["Перевод {n}", "Перевод на карту {n}", "{m} перевод {n}", "P2P {n}"]),
    ],
    "other": [
        dict(w=1, med=40_000, sig=0.7,
             m=["Uzbekistan Post", "Soch Salon", "Barber Shop", "Kimyoviy tozalash", "Fix Price"],
             uz=["{m} xizmat", "{m} to'lov", "Turli xarajatlar"],
             ru=["{m} услуга", "Оплата {m}", "Прочие расходы"]),
    ],
}

# Average number of purchases per day: (weekday, weekend)
RATES = {"food": (0.75, 1.0), "transport": (0.7, 0.4), "shopping": (0.10, 0.20),
         "health": (0.03, 0.03), "education": (0.02, 0.01),
         "entertainment": (0.08, 0.25), "transfer": (0.06, 0.08), "other": (0.08, 0.08)}

MOBILE = ["Ucell", "Beeline", "Mobiuz", "Uzmobile"]
INTERNET = ["Uztelecom", "Sarkor Telecom", "Tas-IX", "EVO"]


# Demo account holders. Fixed list, indexed by user id, so the same id always gets
# the same person and the transaction stream is untouched.
PEOPLE = [
    "Dilnoza Karimova", "Jasur Tursunov", "Malika Yo'ldosheva", "Sardor Nazarov",
    "Nilufar Rahimova", "Bekzod Ergashev", "Zuhra Abdullayeva", "Oybek Qodirov",
    "Shahnoza Islomova", "Rustam Sobirov", "Gulnora Usmonova", "Aziz Mirzayev",
    "Kamola Saidova", "Farrux Jo'rayev", "Nodira Hamidova", "Ulug'bek Toshmatov",
    "Sevara Qosimova", "Javohir Alimov", "Munisa Xolmatova", "Temur Rashidov",
    "Lola Ibragimova", "Shoxrux Bo'riyev", "Feruza Umarova", "Doniyor Sultonov",
    "Mahliyo Tojiyeva", "Islom Nematov", "Nargiza Ochilova", "Akmal Yusupov",
    "Dilbar Qurbonova", "Sanjar Mahmudov", "Zilola Fayzullayeva", "Bobur Xasanov",
    "Umida Normatova", "Jahongir Sharipov", "Ozoda Rajabova", "Mirsaid Ismoilov",
    "Charos Egamberdiyeva", "Alisher Nurmatov", "Ra'no Xudoyberdiyeva", "Behruz Oripov",
    "Guzal Ahmedova", "Sherzod Qayumov", "Madina Tolipova", "Otabek Ruziyev",
    "Barno Soliyeva", "Anvar Pardayev", "Zebo Mamatqulova", "Begzod Olimjonov",
    "Sitora Yunusova", "Elyor Xolboyev",
]


def person(uid):
    return PEOPLE[(uid - 1) % len(PEOPLE)]


def poisson(lam, rng):
    if lam <= 0:
        return 0
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def noisy(text, rng):
    """Light real-world mess: casing, reference codes, typos."""
    r = rng.random()
    if r < 0.12:
        text = text.lower()
    elif r < 0.17:
        text = text.upper()
    if rng.random() < 0.10:
        text += " #" + str(rng.randint(1000, 99999))
    if rng.random() < 0.04 and len(text) > 6:
        i = rng.randint(1, len(text) - 3)
        text = text[:i] + text[i + 1] + text[i] + text[i + 2:]
    return text


def pick_text(kind, lang, rng):
    template = rng.choice(kind[lang])
    name = rng.choice(NAMES)
    return template.format(m=rng.choice(kind["m"]),
                           n=name[0] if lang == "uz" else name[1])


def make_user(uid, rng):
    income = rng.lognormvariate(math.log(5_500_000), 0.45)
    income = int(min(max(income, 2_500_000), 20_000_000) // 100_000 * 100_000)
    lang = rng.choices(["uz", "ru", "mixed"], weights=[45, 35, 20])[0]
    days = rng.randint(180, 365)  # roughly 6-12 months
    return dict(
        user_id=uid, income=income, lang=lang,
        start=END_DATE - timedelta(days=days),
        pay_day=rng.choice([1, 5, 10, 15, 25]),
        advance=rng.random() < 0.25,
        spend_factor=rng.uniform(0.75, 1.25),
        taste={c: rng.lognormvariate(0, 0.3) for c in CATEGORIES},
        scale=(income / 5_500_000) ** 0.8,
        extra_edu=rng.random() < 0.2,
        kommunal_day=rng.randint(3, 20), internet_day=rng.randint(1, 25),
        mobile=rng.choice(MOBILE), isp=rng.choice(INTERNET),
        base_kommunal=rng.randint(120_000, 320_000),
        base_internet=rng.choice([80_000, 99_000, 120_000, 150_000]),
        base_mobile=rng.choice([30_000, 45_000, 60_000, 90_000]),
        company=rng.choice(COMPANIES),
    )


def round_amount(x):
    return int(round(x / 100.0) * 100) if x < 100_000 else int(round(x / 1000.0) * 1000)


def generate_user(u, rng, rows):
    def lang():
        return rng.choice(["uz", "ru"]) if u["lang"] == "mixed" else u["lang"]

    def add(d, amount, typ, desc, cat):
        rows.append([u["user_id"], d.isoformat(), max(int(amount), 1000), typ,
                     noisy(desc, rng), cat])

    d = u["start"]
    while d <= END_DATE:
        # ---- income ----
        if d.day == u["pay_day"]:
            amt = u["income"] * (0.5 if u["advance"] else 1.0) * rng.uniform(0.98, 1.02)
            l = lang()
            desc = (f"Oylik maosh {u['company']}" if l == "uz" else f"Зарплата {u['company']}")
            add(d, round_amount(amt), "income", desc, "other")
        if u["advance"] and d.day == (u["pay_day"] + 14) % 28 + 1:
            l = lang()
            add(d, round_amount(u["income"] * 0.5), "income",
                "Avans" if l == "uz" else "Аванс", "other")
        if rng.random() < 0.03:  # incoming transfer
            l = lang()
            n = rng.choice(NAMES)
            desc = f"Pul o'tkazma {n[0]} dan" if l == "uz" else f"Перевод от {n[1]}"
            add(d, round_amount(rng.lognormvariate(math.log(250_000), 0.6)),
                "income", desc, "transfer")

        # ---- fixed monthly bills ----
        winter = 1.6 if d.month in (11, 12, 1, 2, 3) else 1.0
        l = lang()
        if d.day == u["kommunal_day"]:
            what = rng.choice(["Elektr", "Gaz", "Suv", "Issiqlik"]) if l == "uz" \
                else rng.choice(["Электричество", "Газ", "Вода", "Отопление"])
            desc = f"Kommunal to'lov ({what})" if l == "uz" else f"Коммунальные услуги ({what})"
            add(d, round_amount(u["base_kommunal"] * winter * rng.uniform(0.85, 1.15)),
                "expense", desc, "bills")
        if d.day == u["internet_day"]:
            desc = f"Internet to'lovi {u['isp']}" if l == "uz" else f"Интернет {u['isp']}"
            add(d, u["base_internet"], "expense", desc, "bills")
        if d.day == (u["internet_day"] + 7) % 28 + 1 or rng.random() < 0.01:
            desc = f"Mobil aloqa {u['mobile']}" if l == "uz" else f"Пополнение {u['mobile']}"
            add(d, round_amount(u["base_mobile"] * rng.uniform(0.7, 1.3)),
                "expense", desc, "bills")
        if u["extra_edu"] and d.day == 12:
            desc = "Kurs oylik to'lovi" if l == "uz" else "Оплата курсов (месяц)"
            add(d, round_amount(u["scale"] * rng.uniform(500_000, 1_200_000)),
                "expense", desc, "education")

        # ---- daily random spending ----
        weekend = d.weekday() >= 5
        days_after_pay = (d.day - u["pay_day"]) % 30
        bump = 1.4 if days_after_pay <= 3 else (0.85 if days_after_pay >= 24 else 1.0)
        for cat in CATEGORIES:
            if cat not in RATES:
                continue
            lam = RATES[cat][1 if weekend else 0] * u["taste"][cat]
            if cat in ("shopping", "entertainment"):
                lam *= bump
            for _ in range(poisson(lam, rng)):
                kinds = KINDS[cat]
                kind = rng.choices(kinds, weights=[k["w"] for k in kinds])[0]
                if kind.get("fixed"):
                    amt = kind["med"] + rng.choice([0, 0, 0, 600])
                else:
                    amt = rng.lognormvariate(math.log(kind["med"]), kind["sig"])
                    amt *= u["scale"] * u["spend_factor"]
                add(d, round_amount(amt), "expense", pick_text(kind, lang(), rng), cat)
        d += timedelta(days=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", type=int, default=50)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="data")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    users, rows = [], []
    for uid in range(1, args.users + 1):
        u = make_user(uid, rng)
        users.append(u)
        generate_user(u, rng, rows)

    rows.sort(key=lambda r: (r[0], r[1]))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "transactions.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["id", "user_id", "date", "amount", "type", "description", "category"])
        for i, r in enumerate(rows, 1):
            w.writerow([i] + r)
    with open(out / "users.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["user_id", "name", "monthly_income"])
        for u in users:
            w.writerow([u["user_id"], person(u["user_id"]), u["income"]])

    exp = sum(r[2] for r in rows if r[3] == "expense")
    inc = sum(r[2] for r in rows if r[3] == "income")
    print(f"users={len(users)} rows={len(rows)} expense/income={exp / inc:.2f}")
    print(f"written: {out / 'transactions.csv'}, {out / 'users.csv'}")


if __name__ == "__main__":
    main()
