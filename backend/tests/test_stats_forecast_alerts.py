from datetime import date, timedelta


def add(client, user_id, d, amount, desc, type_="expense", category=None):
    body = {"user_id": user_id, "date": str(d), "amount": amount, "description": desc,
            "type": type_}
    if category:
        body["category"] = category
    assert client.post("/transactions", json=body).status_code == 201


def test_stats_by_category(client, user):
    add(client, user["id"], "2026-11-01", 300_000, "Korzinka")
    add(client, user["id"], "2026-11-02", 100_000, "Yandex Go taksi")
    add(client, user["id"], "2026-11-03", 5_000_000, "Oylik maosh", type_="income",
        category="other")
    r = client.get("/stats/by-category", params={"user_id": user["id"]}).json()
    assert r["total"] == 400_000  # income is not spending
    assert [c["category"] for c in r["categories"]] == ["food", "transport"]
    assert r["categories"][0]["share"] == 0.75


def test_forecast_baseline(client, user):
    end = date(2026, 11, 22)
    for i in range(30):
        add(client, user["id"], end - timedelta(days=i), 100_000, "Korzinka")
    r = client.get("/forecast", params={"user_id": user["id"], "period": "week"}).json()
    assert r["start_date"] == "2026-11-23" and r["end_date"] == "2026-11-29"
    assert r["predicted_amount"] == 700_000
    assert r["model"].startswith("baseline")
    assert len(r["daily"]) == 7 and len(r["history"]) == 30
    month = client.get("/forecast", params={"user_id": user["id"], "period": "month"}).json()
    assert month["predicted_amount"] == 3_000_000
    assert client.get("/forecast", params={"user_id": user["id"],
                                           "period": "year"}).status_code == 422


def test_alerts_overspending(client, user):
    # 150k/day -> 4.5M for the next 30 days, income is 3M
    end = date(2026, 11, 22)
    for i in range(30):
        add(client, user["id"], end - timedelta(days=i), 150_000, "Korzinka")
    alerts = client.get("/alerts", params={"user_id": user["id"]}).json()["alerts"]
    types = {(a["type"], a["severity"]) for a in alerts}
    assert ("overspending", "danger") in types


def test_alerts_none_when_spending_low(client, user):
    end = date(2026, 11, 22)
    for i in range(30):
        add(client, user["id"], end - timedelta(days=i), 20_000, "Korzinka")
    assert client.get("/alerts", params={"user_id": user["id"]}).json()["alerts"] == []


def test_alerts_category_spike(client, user):
    end = date(2026, 11, 22)
    for i in range(120):
        add(client, user["id"], end - timedelta(days=i), 10_000, "Kino Magic Cinema",
            category="entertainment")
    add(client, user["id"], end, 900_000, "Steam", category="entertainment")
    alerts = client.get("/alerts", params={"user_id": user["id"]}).json()["alerts"]
    assert any(a["type"] == "category_spike" and a["category"] == "entertainment"
               for a in alerts)


def test_health_and_categories(client):
    assert client.get("/health").json() == {"status": "ok", "categorizer": "keywords",
                                            "forecaster": "baseline"}
    assert len(client.get("/categories").json()) == 9


def test_income_this_month_adds_bonus_but_not_salary_twice(client):
    u = client.post("/users", json={"name": "Aziz", "monthly_income": 5_000_000}).json()
    add(client, u["id"], "2026-11-05", 5_000_000, "Oylik maosh", type_="income")
    add(client, u["id"], "2026-11-10", 1_000_000, "Bonus oldim", type_="income")
    add(client, u["id"], "2026-11-12", 300_000, "Pul o'tkazma Jasur dan", type_="income")
    add(client, u["id"], "2026-10-20", 900_000, "Premiya", type_="income")  # last month
    add(client, u["id"], "2026-11-15", 4_000_000, "Korzinka")
    f = client.get("/forecast", params={"user_id": u["id"], "period": "month"}).json()
    assert f["monthly_income"] == 5_000_000
    assert f["extra_income"] == 1_300_000          # bonus + transfer, not the salary
    assert f["income_this_month"] == 6_300_000
