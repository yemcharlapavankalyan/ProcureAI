"""Bounded Sarvam speech and language adapters. No caller-selected endpoints."""

import base64
import io
import wave
from time import monotonic, sleep
from typing import Literal, get_args

import httpx
from pydantic import BaseModel, Field, ValidationError

from .observability import event
from .sarvam import ChatRequest, Message, SarvamClient, SarvamError

Language = Literal["en-IN", "te-IN", "hi-IN", "ta-IN", "kn-IN"]
LANGUAGES = get_args(Language)
MAX_AUDIO = 3_000_000


class Transcript(BaseModel):
    transcript: str = Field(min_length=1, max_length=2000, repr=False)
    language_code: str | None = None


def check_audio(raw: bytes):
    if len(raw) > MAX_AUDIO or not raw.startswith(b"RIFF"):
        raise ValueError("invalid_wav")
    try:
        with wave.open(io.BytesIO(raw), "rb") as wav:
            rate = wav.getframerate()
            frames = wav.getnframes()
            if (
                wav.getnchannels() != 1
                or wav.getsampwidth() != 2
                or not 8000 <= rate <= 48000
                or not 0 < frames <= rate * 30
                or len(wav.readframes(frames)) != frames * 2
            ):
                raise ValueError("invalid_wav")
            return round(frames * 1000 / rate)
    except (EOFError, wave.Error, OverflowError):
        raise ValueError("invalid_wav") from None


class Providers:
    def __init__(self, settings, transport=None):
        self.settings = settings
        self.transport = transport
        self.metrics = []
        self.meter = None

    def chat(self, purpose, system, text):
        client = SarvamClient(
            self.settings.model_copy(update={"sarvam_model": "sarvam-105b"}),
            self.transport,
        )
        client.meter = self.meter
        start = monotonic()
        usage = {}
        outcome = "failed"
        try:
            result = client.complete(
                ChatRequest(
                    messages=[
                        Message(role="system", content=system),
                        Message(role="user", content=text),
                    ],
                    max_tokens=600,
                    reasoning_effort=None,
                ),
                structured=True,
            )
            if result.usage:
                usage = result.usage.model_dump(exclude_none=True)
            outcome = "ok"
            return result.choices[0].message.content
        finally:
            self.metrics.append(
                {
                    "provider": "105b",
                    "purpose": purpose,
                    "latency_ms": round(1000 * (monotonic() - start)),
                    "retries": max(0, client.attempts - 1),
                    "usage": usage,
                    "outcome": outcome,
                }
            )

    def _post(self, name, path, audio_ms=0, **kwargs):
        if (
            self.settings.providers_disabled
            or self.settings.demo_mode
            or name in self.settings.disabled_providers
        ):
            from .limits import Restricted

            raise Restricted(name)
        key = self.settings.sarvam_api_key
        if not key:
            raise SarvamError("missing_key")
        start = monotonic()
        metric = {"provider": name, "outcome": "failed", "retries": 0}
        try:
            with httpx.Client(
                transport=self.transport,
                timeout=self.settings.sarvam_timeout_seconds,
                trust_env=False,
            ) as client:
                for attempt in range(self.settings.sarvam_retries + 1):
                    if self.meter:
                        self.stamp = self.meter.reserve(name, audio_ms=audio_ms)
                    metric["retries"] = attempt
                    try:
                        response = client.post(
                            "https://api.sarvam.ai" + path,
                            headers={"api-subscription-key": key.get_secret_value()},
                            **kwargs,
                        )
                        metric["status"] = response.status_code
                        if response.status_code == 200:
                            if len(response.content) > 5000000:
                                raise SarvamError("response_limit")
                            data = response.json()
                            if not isinstance(data, dict):
                                raise SarvamError("invalid_response")
                            if isinstance(data.get("usage"), dict):
                                metric["usage"] = {
                                    k: v
                                    for k, v in data["usage"].items()
                                    if k
                                    in {
                                        "input_tokens",
                                        "output_tokens",
                                        "total_tokens",
                                        "characters",
                                        "duration",
                                        "prompt_tokens",
                                        "completion_tokens",
                                    }
                                    and type(v) in (float, int)
                                }
                            if self.meter and metric.get("usage"):
                                self.meter.measured(self.stamp, metric["usage"])
                            metric["outcome"] = "ok"
                            return data
                        if (
                            response.status_code not in {429, 502, 503, 504}
                            or "retry-after" in response.headers
                            or attempt == self.settings.sarvam_retries
                        ):
                            raise SarvamError("provider_error", response.status_code)
                    except (httpx.ConnectError, httpx.ConnectTimeout):
                        if attempt == self.settings.sarvam_retries:
                            raise SarvamError("connection_failed") from None
                    sleep(0.25 * 2**attempt)
        except (httpx.HTTPError, ValueError) as exc:
            raise SarvamError(
                "timeout"
                if isinstance(exc, httpx.TimeoutException)
                else "invalid_response"
            ) from None
        finally:
            metric["latency_ms"] = round(1000 * (monotonic() - start))
            self.metrics.append(metric)
            event("language_call", **metric)

    def transcribe(self, raw, mode="transcribe"):
        duration = check_audio(raw)
        if mode not in ("transcribe", "codemix"):
            raise ValueError("invalid mode")
        data = self._post(
            "saaras",
            "/speech-to-text",
            audio_ms=duration,
            files={"file": ("instruction.wav", raw, "audio/wav")},
            data={
                "language_code": "unknown",
                "mode": mode,
                "model": self.settings.saaras_model.get_secret_value(),
            },
        )
        self.metrics[-1]["input_ms"] = duration
        try:
            return Transcript.model_validate(data)
        except ValidationError:
            raise SarvamError("invalid_transcript") from None

    def speak(self, text, language):
        if not text.strip() or len(text) > 1000 or language not in LANGUAGES:
            raise ValueError("invalid_summary")
        data = self._post(
            "bulbul",
            "/text-to-speech",
            audio_ms=30000,
            json={
                "model": self.settings.bulbul_model.get_secret_value(),
                "text": text,
                "language_code": language,
                "output_audio_codec": "wav",
            },
        )
        try:
            raw = base64.b64decode(data["audios"][0], validate=True)
            self.metrics[-1]["output_ms"] = check_audio(raw)
            if self.meter:
                self.meter.measured(self.stamp, output_ms=self.metrics[-1]["output_ms"])
            return raw
        except (ValueError, KeyError, IndexError, TypeError):
            raise SarvamError("invalid_audio") from None

    def translate_question(self, text, language):
        if not 1 <= len(text) <= 1000 or language not in LANGUAGES:
            raise ValueError("invalid_question")
        data = self._post(
            "mayura",
            "/translate",
            json={
                "input": text,
                "source_language_code": "en-IN",
                "target_language_code": language,
                "model": "mayura:v1",
            },
        )
        result = data.get("translated_text")
        if not isinstance(result, str) or not 1 <= len(result) <= 1000:
            raise SarvamError("invalid_translation")
        return result

    def classify(self, text):
        options = {
            "inventory": "Read stock or demand",
            "comparison": "Compare supplier quotes",
            "plan": "Prepare a purchase proposal",
            "unsupported": "Any execution or unrelated request",
        }
        data = self._post(
            "prism",
            "/v2/systemone",
            json={
                "model": "sarvam-prism",
                "state": text,
                "questions": {
                    "intent": {
                        "type": "choice",
                        "instructions": "Choose the requested procurement operation.",
                        "criteria": options,
                    }
                },
            },
        )
        try:
            answer = data["answers"]["intent"]
            if answer["choice"] in options and 0 <= answer["confidence"] <= 1:
                return answer["choice"]
        except (TypeError, KeyError):
            pass
        raise SarvamError("invalid_classification")
