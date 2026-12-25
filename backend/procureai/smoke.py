"""One synthetic request. No input files, CLI prompts or model output."""

from .config import load_settings
from .observability import configure_logging, new_request_id, request_id
from .sarvam import ChatRequest, Message, SarvamClient, SarvamError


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
    )
    try:
        SarvamClient(settings).complete(request)
    except SarvamError as exc:
        raise SystemExit(
            f"Smoke test incomplete: {exc.code} (HTTP {exc.status or 'none'})"
        ) from None
    print(
        "Received a validated chat completion. Procurement accuracy was not evaluated."
    )


if __name__ == "__main__":
    main()
