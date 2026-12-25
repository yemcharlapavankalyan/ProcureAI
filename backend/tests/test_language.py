import base64
import io
import wave

import httpx
import pytest

from procureai.language import Providers, check_audio
from procureai.sarvam import SarvamError


def wav(seconds=1):
    stream = io.BytesIO()
    with wave.open(stream, "wb") as f:
        f.setparams((1, 2, 16000, 0, "NONE", ""))
        f.writeframes(bytes(seconds * 32000))
    return stream.getvalue()


def test_round_trip(settings):
    def handle(req):
        assert req.headers["api-subscription-key"] == "synthetic-marker"
        if req.url.path == "/text-to-speech":
            return httpx.Response(
                200, json={"audios": [base64.b64encode(wav()).decode()]}
            )
        assert b"codemix" in req.content
        return httpx.Response(
            200, json={"transcript": "rice", "language_code": "te-IN"}
        )

    api = Providers(settings, httpx.MockTransport(handle))
    assert api.transcribe(api.speak("Rice", "te-IN"), "codemix").transcript == "rice"
    assert api.metrics[0]["output_ms"] == 1000
    with pytest.raises(ValueError):
        api.speak("x" * 1001, "en-IN")


def test_bad_wave():
    for bad in [b"bad", b"RIFF", wav()[:-10], wav(31)]:
        with pytest.raises(ValueError):
            check_audio(bad)


def test_voice_errors(settings):
    def fail(req):
        raise httpx.ReadTimeout("synthetic-marker")

    api = Providers(settings, httpx.MockTransport(fail))
    with pytest.raises(SarvamError, match="timeout"):
        api.transcribe(wav())
    assert api.metrics[-1]["retries"] == 0
    api = Providers(settings, httpx.MockTransport(lambda req: httpx.Response(503)))
    with pytest.raises(SarvamError):
        api.speak("Test", "hi-IN")
    assert api.metrics[-1]["retries"] == 1
