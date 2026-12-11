"""Data access layer for the SpendWise dashboard.

Two interchangeable clients with the same methods:
  * MockClient - in-memory mock data (default, works with no backend)
  * ApiClient  - the FastAPI backend (used when SPENDWISE_API_URL is set)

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
ALERT_TITLES = {"overspending": "Overspending risk", "income_pace": "Monthly spending pace"}


class ApiClient:
    """Talks to the FastAPI backend (backend/README.md) and converts its responses
    to the shapes the screens use, so app.py works the same with mock data and the API."""
    mode = "API"

    def __init__(self, base_url: str, timeout: float = 15):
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

    # users -----------------------------------------------------------------
    def list_users(self):
        """All accounts, for the name picker. Older backends have no GET /users -> None."""
        try:
            data = self._get("/users")
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code in (404, 405):
                return None
            raise
        return [_user(u) for u in (data.get("items", data) if isinstance(data, dict) else data)]

    def get_user(self, user_id):
        return _user(self._get(f"/users/{user_id}"))

    def create_user(self, name, monthly_income):
        return _user(self._post("/users", {"name": name, "monthly_income": monthly_income}))

    def reference_date(self, user_id):
        """'Today' for this user = date of their newest transaction (same rule as the backend;
        the demo dataset ends on 2026-11-22)."""
        data = self._get("/transactions", user_id=user_id, limit=1)
        items = data.get("items", [])
        return date.fromisoformat(items[0]["date"]) if items else date.today()

    # transactions ------------------------------------------------------------
    def list_transactions(self, user_id, date_from=None, date_to=None):
        out, offset, page = [], 0, 1000
        while True:
            data = self._get("/transactions", user_id=user_id, limit=page, offset=offset,
                             **{"from": _iso(date_from), "to": _iso(date_to)})
            items = data.get("items", [])
            out.extend(items)
            offset += len(items)
            if not items or offset >= data.get("total", 0):
                break
        for t in out:
            t["category"] = t.get("category") or "other"
        return out

    def add_transaction(self, user_id, amount, type_, description, date_, category=None):
        payload = {"user_id": user_id, "amount": amount, "type": type_,
                   "description": description, "date": _iso(date_)}
        if category:
            payload["category"] = category  # otherwise the backend calls categorize()
        row = self._post("/transactions", payload)
        row["category"] = row.get("category") or "other"
        return row

    # one-sentence input ------------------------------------------------------
    def parse_text(self, text, user_id):
        """'o'n besh ming so'mga taksida bordim' -> draft {ok, amount, type, date, category, ...}"""
        return self._post("/parse/text", {"text": text, "user_id": user_id})

    # analytics ---------------------------------------------------------------
    def stats_by_category(self, user_id, date_from=None, date_to=None):
        data = self._get("/stats/by-category", user_id=user_id,
                         **{"from": _iso(date_from), "to": _iso(date_to)})
        return [{"category": c["category"], "total": c["total"]} for c in data.get("categories", [])]

    def forecast(self, user_id, period):
        f = self._get("/forecast", user_id=user_id, period=period)
        month = f if period == "month" else self._get("/forecast", user_id=user_id, period="month")
        return {"user_id": user_id, "period": period, "model": f.get("model", "forecast()"),
                "predictions": f.get("daily", []), "total": f["predicted_amount"],
                "predicted_month_total": month["predicted_amount"],
                "monthly_income": f.get("monthly_income"),
                "income_this_month": f.get("income_this_month"),
                "extra_income": f.get("extra_income") or 0}

    def alerts(self, user_id):
        data = self._get("/alerts", user_id=user_id)
        out = []
        for a in data.get("alerts", []):
            title = ALERT_TITLES.get(a.get("type"))
            if a.get("type") == "category_spike":
                title = f"{(a.get('category') or 'Category').capitalize()} spending spike"
            out.append({"level": a.get("severity", "info"), "title": title or "Alert",
                        "message": a.get("message", "")})
        if not out:
            out.append({"level": "success", "title": "All good",
                        "message": "No warnings: spending is on track."})
        return out


def _user(u):
    return {"id": u["id"], "name": u.get("name") or f"User {u['id']}",
            "monthly_income": float(u.get("monthly_income") or 0)}


# --------------------------------------------------------------------------- mock backend
class MockClient:
    mode = "Mock data"

    def __init__(self):
        self.users = [dict(u) for u in mock_data.USERS]
        self.tx = mock_data.all_transactions()
        self._next_id = max(t["id"] for t in self.tx) + 1

    def list_users(self):
        return self.users

    def get_user(self, user_id):
        return self._user(user_id)

    def reference_date(self, user_id):
        return date.today()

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

    def parse_text(self, text, user_id):
        """Mock stand-in for the backend parser: digits only ("Korzinka 55000"), and
        "va" / commas split several transactions ("taksi 40000 va tushlik 60000")."""
        import re

        def one(part):
            nums = [int(n) for n in re.findall(r"\d+", part.replace(" 000", "000"))]
            ok = bool(nums) and max(nums) > 0
            return {"text": part, "ok": ok, "amount": max(nums) if ok else None,
                    "type": "expense", "date": self.reference_date(user_id).isoformat(),
                    "currency": "UZS", "category": mock_data.mock_categorize(part) if ok else None,
                    "description": part, "message": None if ok else "No amount found (mock "
                    "mode understands digits only; start the backend for number words)."}

        parts = [p.strip() for p in re.split(r",(?!\d)|;|\bva\b", text) if p.strip()]
        items = [one(p) for p in parts]
        if sum(d["ok"] for d in items) < 2:
            items = [one(text)]
        return {**items[0], "text": text, "items": items}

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
