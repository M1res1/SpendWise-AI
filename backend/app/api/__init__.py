"""HTTP layer (controllers). Routes only parse the request, call a service and
return a schema - no SQL and no business rules here."""
from fastapi import APIRouter

from app.api.routes import alerts, forecast, meta, parse, stats, transactions, users

api_router = APIRouter()
for module in (users, transactions, parse, stats, forecast, alerts, meta):
    api_router.include_router(module.router)
