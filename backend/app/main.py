"""SpendWise API entry point. Swagger docs: http://localhost:8000/docs"""
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import api_router
from app.core.exceptions import NotFoundError, ValidationError

logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="SpendWise API",
    version="1.0.0",
    description="AI expense tracking and forecasting - Team 39. "
                "All amounts are in UZS. Dates are YYYY-MM-DD.",
)
# the UI (Streamlit / bot / browser) runs on another origin
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"])
app.include_router(api_router)


@app.exception_handler(NotFoundError)
def not_found(_: Request, exc: NotFoundError):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(ValidationError)
def invalid(_: Request, exc: ValidationError):
    return JSONResponse(status_code=422, content={"detail": str(exc)})
