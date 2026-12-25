"""Opt-in synthetic round trip. No microphone or customer data."""

from .config import load_settings
from .language import Providers
from .sarvam import SarvamError

SAMPLES = {
    "en-IN": "Show me the rice stock.",
    "te-IN": "బియ్యం నిల్వ ఎంత ఉందో చూపించండి.",
    "hi-IN": "चावल का स्टॉक दिखाइए।",
    "ta-IN": "அரிசி இருப்பைக் காட்டுங்கள்.",
    "kn-IN": "ಅಕ್ಕಿಯ ದಾಸ್ತಾನು ತೋರಿಸಿ.",
    "mixed": "బియ్యం stock ఎంత ఉంది?",
}


def probe(client, lang):
    raw = client.speak(SAMPLES[lang], "te-IN" if lang == "mixed" else lang)
    result = client.transcribe(raw, "codemix" if lang == "mixed" else "transcribe")
    return raw, result


if __name__ == "__main__":
    client = Providers(load_settings().model_copy(update={"sarvam_retries": 0}))
    for lang in SAMPLES:
        try:
            _, result = probe(client, lang)
            print(lang, result.language_code, result.transcript)
        except SarvamError as exc:
            print(exc.code, exc.status)
            break
    print(client.metrics)
