"""One synthetic request. No input files, CLI prompts or model output."""

import re

from .config import load_settings
from .observability import configure_logging, new_request_id, request_id
from .sarvam import ChatRequest, Message, SarvamClient, SarvamError


def asks_pack_size(content: str) -> bool:
    """Narrow synthetic check, not a general procurement evaluator."""
    return "?" in content and bool(
        re.search(
            r"\b(pack|carton|weight|kg|kilograms?|quantity|size|units?)\b",
            content,
            re.IGNORECASE,
        )
    )


def main():
    settings = load_settings().model_copy(update={"sarvam_retries": 0})
    configure_logging("INFO")
    request_id.set(new_request_id())
    request = ChatRequest(
        messages=[
            Message(
                role="user",
                content="Synthetic demo: buy ten cartons of rice within INR 900. Ask one question about the missing pack size. Do not place orders.",
            )
        ],
        max_tokens=128,
        reasoning_effort=None,
    )
    try:
        result = SarvamClient(settings).complete(request)
    except SarvamError as exc:
        raise SystemExit(
            f"Smoke test incomplete: {exc.code} (HTTP {exc.status or 'none'})"
        ) from None
    if not asks_pack_size(result.choices[0].message.content):
        raise SystemExit("Smoke check inconclusive: expected a pack-size question.")
    print(
        "Validated model and synthetic pack-size question. No purchase action available."
    )


if __name__ == "__main__":
    main()
