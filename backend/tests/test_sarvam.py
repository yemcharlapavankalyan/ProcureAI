import json

import httpx
import pytest
from pydantic import ValidationError

from procureai.observability import logger
from procureai.sarvam import ChatRequest, Message, SarvamClient, SarvamError

request = ChatRequest(messages=[Message(role="user", content="synthetic rice prompt")])
reply = {
    "model": "sarvam-105b-conversations",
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
            **request.model_dump(exclude={"reasoning_effort"}),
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


def test_wrong_model(settings):
    def handle(req):
        return httpx.Response(200, json={**reply, "model": "unexpected"})

    with pytest.raises(SarvamError, match="model_mismatch"):
        SarvamClient(settings, httpx.MockTransport(handle)).complete(request)


def test_synthetic_pack_question():
    from procureai.smoke import asks_pack_size

    assert asks_pack_size("How many kilograms are in each carton?")
    assert not asks_pack_size("Is the budget confirmed?")
    assert not asks_pack_size("One carton.")


def test_explicit_reasoning_opt_out(settings):
    settings.sarvam_model = "sarvam-105b"

    def handle(req):
        payload = json.loads(req.content)
        assert payload["reasoning_effort"] is None
        assert payload["max_tokens"] == 128
        return httpx.Response(200, json={**reply, "model": settings.sarvam_model})

    SarvamClient(settings, httpx.MockTransport(handle)).complete(
        ChatRequest(messages=request.messages, max_tokens=128, reasoning_effort=None)
    )
