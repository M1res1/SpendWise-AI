"""SpendWise API entry point. Swagger docs: http://localhost:8000/docs"""
import logging
import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import api_router
from app.core.exceptions import NotFoundError, ValidationError
from app.ml import categorizer

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Load the LLM in the background: the API starts answering at once, and the
    # first new transaction does not wait 10-20 s. WARMUP_MODELS=0 turns it off.
    if os.getenv("WARMUP_MODELS", "1") != "0":
        threading.Thread(target=categorizer.warm_up, daemon=True).start()
    yield


app = FastAPI(
    title="SpendWise API",
    version="1.0.0",
    description="AI expense tracking and forecasting - Team 39. "
                "All amounts are in UZS. Dates are YYYY-MM-DD.",
    lifespan=lifespan,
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
