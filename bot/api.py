"""Async client for the SpendWise backend API (only the calls the bot needs)."""
import httpx


class Api:
    def __init__(self, base_url: str):
        # the first request can take a while if the categorizer model is still loading
        self.http = httpx.AsyncClient(base_url=base_url.rstrip("/"), timeout=120)

    async def _json(self, method: str, path: str, **kw):
        r = await self.http.request(method, path, **kw)
        r.raise_for_status()
        return r.json() if r.content else None

    async def get_user(self, user_id: int) -> dict:
        return await self._json("GET", f"/users/{user_id}")

    async def create_user(self, name: str, monthly_income: float) -> dict:
        return await self._json("POST", "/users",
                                json={"name": name, "monthly_income": monthly_income})

    async def parse_text(self, text: str, user_id: int) -> dict:
        return await self._json("POST", "/parse/text", json={"text": text, "user_id": user_id})

    async def add_transaction(self, user_id: int, draft: dict) -> dict:
        # no category: the backend's categorizer model picks it (category_source = model)
        return await self._json("POST", "/transactions", json={
            "user_id": user_id, "amount": draft["amount"], "type": draft["type"],
            "date": draft["date"], "description": draft["description"]})

    async def delete_transaction(self, tx_id: int) -> None:
        await self._json("DELETE", f"/transactions/{tx_id}")

    async def last_date(self, user_id: int) -> str | None:
        items = (await self._json("GET", "/transactions",
                                  params={"user_id": user_id, "limit": 1}))["items"]
        return items[0]["date"] if items else None

    async def stats(self, user_id: int, date_from: str, date_to: str) -> dict:
        return await self._json("GET", "/stats/by-category",
                                params={"user_id": user_id, "from": date_from, "to": date_to})

    async def forecast(self, user_id: int) -> dict:
        return await self._json("GET", "/forecast", params={"user_id": user_id, "period": "month"})

    async def alerts(self, user_id: int) -> dict:
        return await self._json("GET", "/alerts", params={"user_id": user_id})
