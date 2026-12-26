"""Small synthetic extraction fixtures. No customer prompts."""

from .config import load_settings
from .intent import interpret
from .language import Providers
from .sarvam import SarvamError

CASES = [
    ("en-IN", "Prepare a proposal for R25 with INR 3000 by 2027-01-15.", "plan"),
    ("te-IN", "R25 కోసం ₹3000 బడ్జెట్‌తో 2027-01-15 నాటికి కొనుగోలు ప్రణాళిక తయారు చేయండి.", "plan"),
    ("hi-IN", "R25 के लिए ₹3000 के बजट में 2027-01-15 तक खरीद की योजना बनाइए।", "plan"),
    (
        "ta-IN",
        "R25 பொருளுக்கு ₹3000 பட்ஜெட்டில் 2027-01-15 தேதிக்குள் கொள்முதல் திட்டம் தயார் செய்யுங்கள்.",
        "plan",
    ),
    ("kn-IN", "R25 ಗಾಗಿ ₹3000 ಬಜೆಟ್‌ನಲ್ಲಿ 2027-01-15 ರೊಳಗೆ ಖರೀದಿ ಯೋಜನೆ ತಯಾರಿಸಿ.", "plan"),
    ("te-IN", "R25 supplier prices పోల్చండి.", "compare"),
    ("en-IN", "Which items are low on stock?", "shortages"),
    ("en-IN", "Show current stock for R25", "inventory"),
    ("en-IN", "Plan replenishment for R25 by 2027-01-15", "plan"),
    ("en-IN", "What if the budget for plan 7 were INR 2500?", "simulate"),
]

if __name__ == "__main__":
    api = Providers(load_settings().model_copy(update={"sarvam_retries": 0}))
    for lang, text, expected in CASES:
        try:
            result = interpret(api, text)
            print(
                lang,
                expected,
                result.model_dump_json(exclude_defaults=True),
                api.metrics[-1],
                flush=True,
            )
        except SarvamError as exc:
            print(lang, exc.code, exc.status, flush=True)
