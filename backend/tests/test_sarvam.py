import json

import httpx
import pytest
from pydantic import ValidationError

from procureai.observability import logger
from procureai.sarvam import ChatRequest, Message, SarvamClient, SarvamError

request = ChatRequest(messages=[Message(role="user", content="synthetic rice prompt")])
reply = {
    "choices": [{"message": {"role": "assistant", "content": "synthetic reply"}}],
    "usage": {"total_tokens": 12},
}


def test_retry_and_usage(settings, caplog):
    calls = []

    def handle(req):
        calls.append(req)
        assert str(req.url) == "https://api.sarvam.ai/v1/chat/completions"
        assert req.headers["api-subscription-key"] == "synthetic-marker"
        assert req.extensions["timeout"]["read"] == 20
        assert json.loads(req.content) == {
            "model": settings.sarvam_model,
            **request.model_dump(),
        }
        return httpx.Response(503 if len(calls) == 1 else 200, json=reply)

    logger.addHandler(caplog.handler)
    try:
        result = SarvamClient(settings, httpx.MockTransport(handle)).complete(request)
        assert len(calls) == 2 and result.usage.total_tokens == 12
        assert "synthetic" not in caplog.text
    finally:
        logger.removeHandler(caplog.handler)


@pytest.mark.parametrize(
    ("failure", "code", "count"),
    [
        (403, "provider_error", 1),
        (429, "provider_error", 2),
        (200, "invalid_response", 1),
        (httpx.ConnectTimeout, "timeout", 2),
        (httpx.ReadTimeout, "timeout", 1),
        (httpx.ConnectError, "transport_error", 2),
    ],
)
def test_failure(settings, failure, code, count):
    attempts = []

    def handle(req):
        attempts.append(req)
        if isinstance(failure, int):
            return httpx.Response(failure, text="synthetic-marker")
        raise failure("synthetic-marker")

    with pytest.raises(SarvamError) as exc:
        SarvamClient(settings, httpx.MockTransport(handle)).complete(request)
    assert exc.value.code == code and len(attempts) == count
    assert "synthetic-marker" not in str(exc.value)


def test_validation(settings):
    with pytest.raises(ValidationError):
        ChatRequest(messages=[])
    settings.sarvam_api_key = None
    with pytest.raises(SarvamError, match="missing_key"):
        SarvamClient(settings).complete(request)
