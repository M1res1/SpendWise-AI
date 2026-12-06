"""Data access layer for the SpendWise dashboard.

Two interchangeable clients with the same methods:
  * MockClient - in-memory mock data (default, works with no backend)
  * ApiClient  - Bekzod's FastAPI backend (used when SPENDWISE_API_URL is set)

The screens in app.py only call these methods, so switching from mock to the real
API needs no UI changes. The expected request/response shapes are listed in README.md.
"""
from __future__ import annotations

import os
from collections import defaultdict
from datetime import date, datetime, timedelta

import requests

import mock_data

PERIOD_DAYS = {"day": 1, "week": 7, "month": 30}


def get_client():
    url = os.getenv("SPENDWISE_API_URL", "").strip()
    return ApiClient(url) if url else MockClient()


# --------------------------------------------------------------------------- real backend
class ApiClient:
    mode = "API"

    def __init__(self, base_url: str, timeout: float = 10):
        self.base = base_url.rstrip("/")
        self.timeout = timeout

    def _get(self, path, **params):
        params = {k: v for k, v in params.items() if v is not None}
        r = requests.get(f"{self.base}{path}", params=params, timeout=self.timeout)
        r.raise_for_status()
        return r.json()

    def _post(self, path, payload):
        r = requests.post(f"{self.base}{path}", json=payload, timeout=self.timeout)
        r.raise_for_status()
        return r.json()

    def list_users(self):
        return self._get("/users")

    def create_user(self, name, monthly_income):
        return self._post("/users", {"name": name, "monthly_income": monthly_income})

    def list_transactions(self, user_id, date_from=None, date_to=None):
        return self._get("/transactions", user_id=user_id,
                         **{"from": _iso(date_from), "to": _iso(date_to)})

    def add_transaction(self, user_id, amount, type_, description, date_, category=None):
        payload = {"user_id": user_id, "amount": amount, "type": type_,
                   "description": description, "date": _iso(date_)}
        if category:
            payload["category"] = category  # otherwise the backend calls categorize()
        return self._post("/transactions", payload)

    def stats_by_category(self, user_id, date_from=None, date_to=None):
        return self._get("/stats/by-category", user_id=user_id,
                         **{"from": _iso(date_from), "to": _iso(date_to)})

    def forecast(self, user_id, period):
        return self._get("/forecast", user_id=user_id, period=period)

    def alerts(self, user_id):
        return self._get("/alerts", user_id=user_id)


# --------------------------------------------------------------------------- mock backend
class MockClient:
    mode = "Mock data"

    def __init__(self):
        self.users = [dict(u) for u in mock_data.USERS]
        self.tx = mock_data.all_transactions()
        self._next_id = max(t["id"] for t in self.tx) + 1

    def list_users(self):
        return self.users

    def create_user(self, name, monthly_income):
        u = {"id": max(x["id"] for x in self.users) + 1, "name": name, "monthly_income": monthly_income}
        self.users.append(u)
        return u

    def list_transactions(self, user_id, date_from=None, date_to=None):
        f, t = _iso(date_from), _iso(date_to)
        return [x for x in self.tx if x["user_id"] == user_id
                and (f is None or x["date"] >= f) and (t is None or x["date"] <= t)]

    def add_transaction(self, user_id, amount, type_, description, date_, category=None):
        row = {"id": self._next_id, "user_id": user_id, "date": _iso(date_), "amount": int(amount),
               "type": type_, "description": description,
               "category": category or ("transfer" if type_ == "income" else mock_data.mock_categorize(description))}
        self._next_id += 1
        self.tx.append(row)
        self.tx.sort(key=lambda r: r["date"])
        return row

    def stats_by_category(self, user_id, date_from=None, date_to=None):
        totals = defaultdict(int)
        for x in self.list_transactions(user_id, date_from, date_to):
            if x["type"] == "expense":
                totals[x["category"]] += x["amount"]
        return sorted([{"category": c, "total": v} for c, v in totals.items()], key=lambda r: -r["total"])

    def _daily_expenses(self, user_id, days=60):
        end = date.today()
        start = end - timedelta(days=days - 1)
        daily = defaultdict(int)
        for x in self.list_transactions(user_id, start, end):
            if x["type"] == "expense":
                daily[x["date"]] += x["amount"]
        return [(start + timedelta(days=i), daily.get((start + timedelta(days=i)).isoformat(), 0))
                for i in range(days)]

    def forecast(self, user_id, period):
        """Stand-in for Islom's forecast(): weekday-aware average of the last 8 weeks."""
        hist = self._daily_expenses(user_id, 56)
        by_wd = defaultdict(list)
        for d, v in hist:
            by_wd[d.weekday()].append(v)
        n = PERIOD_DAYS[period]
        preds = []
        for i in range(1, n + 1):
            d = date.today() + timedelta(days=i)
            vals = by_wd[d.weekday()]
            preds.append({"date": d.isoformat(), "amount": int(sum(vals) / max(len(vals), 1))})
        income = self._user(user_id)["monthly_income"]
        month_pred = sum(v for _, v in hist) / 56 * 30
        return {"user_id": user_id, "period": period, "model": "mock (weekday average)",
                "predictions": preds, "total": sum(p["amount"] for p in preds),
                "predicted_month_total": int(month_pred), "monthly_income": income}

    def alerts(self, user_id):
        out = []
        fc = self.forecast(user_id, "month")
        inc, pm = fc["monthly_income"], fc["predicted_month_total"]
        if pm > inc:
            out.append({"level": "danger", "title": "Overspending risk",
                        "message": f"Predicted spending for the next 30 days ({_n(pm)} UZS) is higher than "
                                   f"monthly income ({_n(inc)} UZS)."})
        elif pm > 0.8 * inc:
            out.append({"level": "warning", "title": "Close to income limit",
                        "message": f"Predicted 30-day spending is {pm / inc:.0%} of monthly income."})
        # category growth: last 30 days vs the 30 days before
        today = date.today()
        cur = {r["category"]: r["total"] for r in self.stats_by_category(user_id, today - timedelta(days=29), today)}
        prev = {r["category"]: r["total"] for r in
                self.stats_by_category(user_id, today - timedelta(days=59), today - timedelta(days=30))}
        for c, v in cur.items():
            p = prev.get(c, 0)
            if p > 0 and v > 1.4 * p and v - p > 150_000:
                out.append({"level": "warning", "title": f"{c.capitalize()} spending is up",
                            "message": f"{c.capitalize()}: {_n(v)} UZS in the last 30 days, "
                                       f"+{(v / p - 1):.0%} vs the previous 30 days."})
        big = [x for x in self.list_transactions(user_id, today - timedelta(days=6), today)
               if x["type"] == "expense" and x["amount"] > 0.1 * inc]
        for x in big[:3]:
            out.append({"level": "info", "title": "Large transaction",
                        "message": f"{x['description']} — {_n(x['amount'])} UZS on {x['date']}."})
        if not out:
            out.append({"level": "success", "title": "All good",
                        "message": "Spending is on track for this month."})
        return out

    def _user(self, user_id):
        return next(u for u in self.users if u["id"] == user_id)


def _n(x) -> str:
    return f"{x:,.0f}".replace(",", " ")


def _iso(d):
    if d is None:
        return None
    if isinstance(d, (date, datetime)):
        return d.strftime("%Y-%m-%d")
    return str(d)
