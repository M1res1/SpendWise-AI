"""Voice -> text through Gapi, with the network replaced by a fake."""
import asyncio

import httpx
import pytest

import stt


def fake_gapi(monkeypatch, response, seen):
    def handler(request):
        seen.update(url=str(request.url), auth=request.headers.get("authorization"),
                    body=request.content)
        return response
    real = httpx.AsyncClient
    monkeypatch.setattr(stt.httpx, "AsyncClient",
                        lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setenv("GAPI_TOKEN", "t0k")


def test_text_of_uses_text_then_segments():
    assert stt.text_of({"text": "  Tushlikka   45 ming "}) == "Tushlikka 45 ming"
    assert stt.text_of({"segments": [{"text": "taksiga"}, {"text": "20 ming"}]}) == \
        "taksiga 20 ming"
    assert stt.text_of({}) == ""


def test_voice_is_off_without_a_token(monkeypatch):
    monkeypatch.delenv("GAPI_TOKEN", raising=False)
    assert not stt.enabled()
    with pytest.raises(stt.SpeechError):
        asyncio.run(stt.transcribe(b"OggS"))


def test_transcribe_sends_the_audio_with_the_token(monkeypatch):
    seen = {}
    fake_gapi(monkeypatch, httpx.Response(200, json={"text": "Tushlikka 45 ming"}), seen)
    assert stt.enabled()
    assert asyncio.run(stt.transcribe(b"OggS-audio")) == "Tushlikka 45 ming"
    assert seen["url"].endswith("/v1/transcribe") and seen["auth"] == "Bearer t0k"
    assert b"OggS-audio" in seen["body"] and b"Korzinka" in seen["body"]


@pytest.mark.parametrize("status", [202, 401, 429, 500])
def test_transcribe_fails_cleanly_on_errors(monkeypatch, status):
    fake_gapi(monkeypatch, httpx.Response(status, json={"error": "x"}), {})
    with pytest.raises(stt.SpeechError):
        asyncio.run(stt.transcribe(b"OggS"))
