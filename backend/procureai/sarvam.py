import logging
from time import monotonic, sleep
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .config import Settings
from .observability import event

ENDPOINT = "https://api.sarvam.ai/v1/chat/completions"


class Message(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True, str_strip_whitespace=True)
    role: Literal["user", "assistant", "system"]
    content: str = Field(min_length=1, max_length=16000, repr=False)


class ChatRequest(BaseModel):
    # Send an explicit null only for calls that opt out of reasoning.
    reasoning_effort: Literal["medium"] | None = "medium"
    messages: list[Message] = Field(min_length=1, max_length=16)
    max_tokens: int = Field(default=256, ge=1, le=1024)


class Reply(BaseModel):
    role: Literal["assistant"]
    content: str = Field(min_length=1, repr=False)


class Choice(BaseModel):
    message: Reply


class Usage(BaseModel):
    model_config = ConfigDict(strict=True)
    prompt_tokens: int | None = Field(None, ge=0)
    completion_tokens: int | None = Field(None, ge=0)
    total_tokens: int | None = Field(None, ge=0)


class ChatResponse(BaseModel):
    model: str = Field(min_length=1, repr=False)
    choices: list[Choice] = Field(min_length=1)
    usage: Usage | None = None


class SarvamError(Exception):
    def __init__(self, code: str, status: int | None = None):
        self.code = code
        self.status = status
        super().__init__(code)


class SarvamClient:
    def __init__(
        self, settings: Settings, transport: httpx.BaseTransport | None = None
    ):
        self.settings = settings
        self.transport = transport
        self.attempts = 0
        self.meter = None

    def complete(self, request: ChatRequest, *, structured=False) -> ChatResponse:
        key = self.settings.sarvam_api_key
        if (
            self.settings.providers_disabled
            or self.settings.demo_mode
            or "105b" in self.settings.disabled_providers
        ):
            from .limits import Restricted

            raise Restricted("105b")
        if not key:
            raise SarvamError("missing_key")
        with httpx.Client(
            timeout=self.settings.sarvam_timeout_seconds,
            transport=self.transport,
            trust_env=False,
            follow_redirects=False,
        ) as client:
            for attempt in range(self.settings.sarvam_retries + 1):
                stamp = self.meter.reserve("105b") if self.meter else None
                self.attempts = attempt + 1
                start = monotonic()
                status = None
                retry = False
                try:
                    response = client.post(
                        ENDPOINT,
                        headers={"api-subscription-key": key.get_secret_value()},
                        json={
                            "model": self.settings.sarvam_model,
                            **request.model_dump(exclude_defaults=True),
                            "max_tokens": request.max_tokens,
                            **(
                                {
                                    "response_format": {"type": "json_object"},
                                    "temperature": 0,
                                }
                                if structured
                                else {}
                            ),
                        },
                    )
                    status = response.status_code
                    if status == 200:
                        result = ChatResponse.model_validate_json(response.content)
                        if result.model != self.settings.sarvam_model:
                            raise SarvamError("model_mismatch", status)
                        if self.meter and result.usage:
                            self.meter.measured(stamp, result.usage.model_dump())
                        event(
                            "sarvam",
                            model=result.model,
                            attempt=attempt + 1,
                            outcome="ok",
                            elapsed_ms=round((monotonic() - start) * 1000),
                            usage=result.usage.model_dump(exclude_none=True)
                            if result.usage
                            else None,
                        )
                        return result
                    code = "provider_error"
                    retry = (
                        status in (429, 502, 503, 504)
                        and "retry-after" not in response.headers
                    )
                except httpx.TimeoutException as exc:
                    code = "timeout"
                    retry = isinstance(exc, httpx.ConnectTimeout)
                except httpx.RequestError as exc:
                    code = "transport_error"
                    retry = isinstance(exc, httpx.ConnectError)
                except ValidationError:
                    code = "invalid_response"
                event(
                    "sarvam",
                    logging.WARNING,
                    attempt=attempt + 1,
                    outcome=code,
                    status=status,
                    elapsed_ms=round((monotonic() - start) * 1000),
                )
                if not retry or attempt >= self.settings.sarvam_retries:
                    raise SarvamError(code, status)
                sleep(0.25 * 2**attempt)
        raise SarvamError("retry_limit")
