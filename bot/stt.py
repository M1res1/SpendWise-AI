"""Speech to text for voice messages, through the Gapi API (gapi.uz, an external service).

Short clips go to POST /v1/transcribe, which answers with the text straight away (Telegram
voice is ogg/opus, which Gapi takes as it is). Without GAPI_TOKEN voice is off and the bot
says so. The text then goes through the same parser as a typed message.
"""
import json
import os

import httpx

GAPI_URL = os.getenv("GAPI_URL", "https://console.gapi.uz").rstrip("/")
# names the recogniser should expect; Gapi takes a short list per request
VOCABULARY = ["Korzinka", "Payme", "Click", "Uzum", "Yandex Go", "Havas", "Makro",
              "Uzmobile", "Beeline", "Humo", "Uzcard"]


class SpeechError(Exception):
    """The audio could not be turned into text (no token, service down, no balance...)."""


def enabled() -> bool:
    return bool(os.getenv("GAPI_TOKEN"))


def text_of(result: dict) -> str:
    """Gapi's result -> one line: its 'text', or the segments joined."""
    text = (result.get("text") or "").strip()
    if not text:
        text = " ".join((s.get("text") or "").strip() for s in result.get("segments") or [])
    return " ".join(text.split())


async def transcribe(audio: bytes, filename: str = "voice.ogg") -> str:
    token = os.getenv("GAPI_TOKEN")
    if not token:
        raise SpeechError("GAPI_TOKEN is not set")
    try:
        async with httpx.AsyncClient(timeout=90) as http:
            r = await http.post(f"{GAPI_URL}/v1/transcribe",
                                headers={"Authorization": f"Bearer {token}"},
                                files={"file": (filename, audio, "audio/ogg")},
                                data={"vocabulary": json.dumps(VOCABULARY)})
    except httpx.HTTPError as e:
        raise SpeechError(f"request failed: {e}") from e
    if r.status_code != 200:  # 202 = still running after 3 minutes; 4xx/5xx = an error
        raise SpeechError(f"gapi {r.status_code}: {r.text[:200]}")
    return text_of(r.json())
