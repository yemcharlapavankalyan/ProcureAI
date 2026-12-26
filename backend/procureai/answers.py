"""Constrained data-to-text generation. Evidence never contains model reasoning."""

import json
from decimal import Decimal

from .language import LANGUAGES
from .sarvam import SarvamError

# The provider may select a salient lead and order. Every emitted clause must match.
LABELS = {
    "en-IN": (
        "Proposal only. No order placed",
        "Total cost",
        "Remaining budget",
        "Shortage",
        "Surplus",
        "Unfilled",
        "Stock",
        "Results",
        "Review the evidence",
        "Please clarify",
        "Priority coverage first, then cost and surplus",
    ),
    "te-IN": (
        "ఇది ప్రతిపాదన మాత్రమే. ఆర్డర్ చేయలేదు",
        "మొత్తం ఖర్చు",
        "మిగిలిన బడ్జెట్",
        "కొరత",
        "అదనపు పరిమాణం",
        "తీరని అవసరం",
        "నిల్వ",
        "ఫలితాలు",
        "వివరాలు పరిశీలించండి",
        "దయచేసి స్పష్టం చేయండి",
        "ముందు ప్రాధాన్య అవసరాలు, తరువాత ఖర్చు మరియు అదనపు పరిమాణం",
    ),
    "hi-IN": (
        "केवल प्रस्ताव है। ऑर्डर नहीं दिया गया",
        "कुल लागत",
        "शेष बजट",
        "कमी",
        "अतिरिक्त मात्रा",
        "अधूरी मांग",
        "स्टॉक",
        "परिणाम",
        "विवरण देखें",
        "कृपया स्पष्ट करें",
        "पहले प्राथमिक जरूरतें, फिर लागत और अतिरिक्त मात्रा",
    ),
    "ta-IN": (
        "இது பரிந்துரை மட்டுமே. ஆர்டர் செய்யவில்லை",
        "மொத்த செலவு",
        "மீதமுள்ள பட்ஜெட்",
        "பற்றாக்குறை",
        "உபரி",
        "நிறைவேறாத தேவை",
        "கையிருப்பு",
        "முடிவுகள்",
        "விவரங்களைப் பார்க்கவும்",
        "தயவுசெய்து தெளிவுபடுத்தவும்",
        "முதலில் முக்கிய தேவைகள், பிறகு செலவும் உபரியும்",
    ),
    "kn-IN": (
        "ಇದು ಪ್ರಸ್ತಾವನೆ ಮಾತ್ರ. ಆರ್ಡರ್ ಮಾಡಿಲ್ಲ",
        "ಒಟ್ಟು ವೆಚ್ಚ",
        "ಉಳಿದ ಬಜೆಟ್",
        "ಕೊರತೆ",
        "ಹೆಚ್ಚುವರಿ ಪ್ರಮಾಣ",
        "ಈಡೇರದ ಬೇಡಿಕೆ",
        "ದಾಸ್ತಾನು",
        "ಫಲಿತಾಂಶಗಳು",
        "ವಿವರಗಳನ್ನು ಪರಿಶೀಲಿಸಿ",
        "ದಯವಿಟ್ಟು ಸ್ಪಷ್ಟಪಡಿಸಿ",
        "ಮೊದಲು ಆದ್ಯತೆಯ ಅಗತ್ಯಗಳು, ನಂತರ ವೆಚ್ಚ ಮತ್ತು ಹೆಚ್ಚುವರಿ ಪ್ರಮಾಣ",
    ),
}
QUESTIONS = {
    "budget": "What is the budget in Indian rupees?",
    "product": "Which exact product SKU do you mean?",
    "quantity": "What quantity and unit do you need?",
    "packs": "Please specify the pack size and number of packs.",
    "deadline": "Please provide one delivery deadline in YYYY-MM-DD format.",
    "supplier": "Which exact supplier name do you mean?",
    "reference": "Which record ID should I use?",
    "scenario": "Which constraint should change?",
    "terms": "Please confirm missing supplier terms in the quotation before replanning.",
    "conflict": "Please resolve the conflicting details explicitly.",
    "unsupported": "I can answer inventory questions and prepare proposals. I cannot approve or place orders.",
    "catalog_limit": "Please narrow the catalog first.",
    "intent": "Please restate the instruction with exact product codes, amounts and dates.",
}


def rupees(n):
    return f"₹{Decimal(n) / 100:.2f}"


def question(api, lang, issue):
    text = QUESTIONS[issue]
    if lang != "en-IN":
        try:
            translated = api.translate_question(text, lang)
            if not any(c.isdigit() for c in translated):
                return translated
        except SarvamError:
            pass
        return LABELS[lang][9] + ". " + text
    return text


def explain(api, lang, action, data):
    if lang not in LANGUAGES:
        raise ValueError("unknown language")
    labels = LABELS[lang]
    if action in {"plan_status", "approval_help", "order_status"}:
        guidance = {
            "en-IN": "Only an authenticated owner can authorize spending. Review the exact version and approve separately. Regenerate stale or expired plans.",
            "te-IN": "ఖర్చుకు యజమాని అనుమతి అవసరం. ప్రణాళిక సంస్కరణను పరిశీలించి విడిగా ఆమోదించండి. గడువు ముగిసిన లేదా మారిన ప్రణాళికను మళ్లీ తయారు చేయండి.",
            "hi-IN": "खर्च के लिए मालिक की अनुमति चाहिए। सही संस्करण जाँचकर अलग से स्वीकृति दें। बदली या समाप्त योजना दोबारा बनाएँ।",
            "ta-IN": "செலவுக்கு உரிமையாளரின் ஒப்புதல் தேவை. சரியான பதிப்பைச் சரிபார்த்து தனியாக ஒப்புதல் அளிக்கவும். காலாவதியான திட்டத்தை மீண்டும் உருவாக்கவும்.",
            "kn-IN": "ವೆಚ್ಚಕ್ಕೆ ಮಾಲೀಕರ ಅನುಮತಿ ಅಗತ್ಯ. ಸರಿಯಾದ ಆವೃತ್ತಿಯನ್ನು ಪರಿಶೀಲಿಸಿ ಪ್ರತ್ಯೇಕವಾಗಿ ಅನುಮೋದಿಸಿ. ಅವಧಿ ಮುಗಿದ ಯೋಜನೆಯನ್ನು ಮತ್ತೆ ರಚಿಸಿ.",
        }
        if action == "order_status":
            return (
                f"{data['number']} · {data['status']} · {labels[1]} {rupees(data['bill']['landed'])}.",
                "template",
            )
        prefix = (
            f"#{data['plan_id']} v{data['version']} · {data['status']}. "
            if action == "plan_status"
            else ""
        )
        return prefix + guidance[lang], "template"
    if action in {"plan", "explain", "simulate"}:
        result = data["result"]
        check = result["validation"]
        if not check["valid"] or not result["selection"] or data.get("stale"):
            return labels[8] + ". " + labels[0] + ".", "diagnostic"
        clauses = [
            labels[0] + ".",
            labels[1] + " " + rupees(result["bill"]["totals"]["landed"]) + ".",
            labels[2] + " " + rupees(check["remaining"]) + ".",
            labels[10] + ".",
        ]
        for row in check["coverage"][:3]:
            unit = row["unit"]
            clauses.append(
                f"#{row['product']} {labels[3]} {row['required']} {unit}, {labels[4]} {row['surplus']} {unit}, {labels[5]} {row['unfulfilled']} {unit}."
            )
        try:
            answer = api.chat(
                "explanation",
                'Compose a brief localized explanation by arranging the verified sentences. Lead with the most decision-relevant one. Return JSON {"sentences":[...]} containing every supplied sentence verbatim exactly once. No other claims.',
                json.dumps(clauses, ensure_ascii=False),
            )
            raw = json.loads(answer)
            if (
                isinstance(raw, dict)
                and set(raw) == {"sentences"}
                and isinstance(raw["sentences"], list)
                and sorted(raw["sentences"]) == sorted(clauses)
            ):
                return " ".join(raw["sentences"]), "105b_verified"
        except (ValueError, TypeError, SarvamError):
            pass
        return " ".join(clauses), "template"
    if action == "cost":
        return labels[1] + " " + rupees(data["totals"]["landed"]) + ".", "template"
    if action in {"inventory", "detail", "shortages"}:
        rows = data if isinstance(data, list) else [data]
        field = "shortage" if action == "shortages" else "on_hand"
        title = labels[3 if field == "shortage" else 6]
        if rows:
            return " ".join(
                f"#{r['product_id'] if field == 'shortage' else r['id']} {title} {r[field]} {r['unit']}."
                for r in rows[:8]
            ), "template"
    return (f"{labels[7]} {len(data)}. " if isinstance(data, list) else "") + labels[
        8
    ] + ".", "template"


# Keep names and detailed terms local, outside the model and speech requests.
DETAILS = {
    "en-IN": (
        "Supplier",
        "packs",
        "Taxable",
        "Freight",
        "Handling",
        "Solver",
        "Validated",
        "Excluded offers",
    ),
    "te-IN": (
        "సరఫరాదారు",
        "ప్యాకులు",
        "పన్ను వర్తించే విలువ",
        "రవాణా",
        "నిర్వహణ",
        "పరిష్కారం",
        "ధృవీకరించబడింది",
        "మినహాయించిన ఆఫర్లు",
    ),
    "hi-IN": (
        "आपूर्तिकर्ता",
        "पैक",
        "कर योग्य मूल्य",
        "भाड़ा",
        "हैंडलिंग",
        "समाधान",
        "सत्यापित",
        "हटाए गए प्रस्ताव",
    ),
    "ta-IN": (
        "வழங்குநர்",
        "பொட்டலங்கள்",
        "வரி விதிக்கத்தக்க மதிப்பு",
        "போக்குவரத்து",
        "கையாளுதல்",
        "தீர்வு",
        "சரிபார்க்கப்பட்டது",
        "விலக்கப்பட்ட சலுகைகள்",
    ),
    "kn-IN": (
        "ಪೂರೈಕೆದಾರ",
        "ಪ್ಯಾಕ್‌ಗಳು",
        "ತೆರಿಗೆ ವಿಧಿಸಬಹುದಾದ ಮೌಲ್ಯ",
        "ಸಾಗಣೆ",
        "ನಿರ್ವಹಣೆ",
        "ಪರಿಹಾರ",
        "ಪರಿಶೀಲಿಸಲಾಗಿದೆ",
        "ಹೊರಗಿಟ್ಟ ಕೊಡುಗೆಗಳು",
    ),
}


def details(state):
    if state["intent"]["action"] not in {
        "plan",
        "explain",
        "simulate",
    } or not state.get("data"):
        return []
    data = state["data"]
    result = data["result"]
    if not result["validation"]["valid"] or data.get("stale"):
        return []
    supplier, packs, taxable, freight, handling, solver, validated, excluded = DETAILS[
        state["language"]
    ]
    lines = [
        f"{solver} · {result['status']} · {validated}",
        f"{excluded} · {len(result['excluded'])}",
    ]
    units = {r["product"]: r["unit"] for r in result["validation"]["coverage"]}
    sources = {s["line"]: s["supplier"] for s in data["snapshot"]["sources"]}
    for choice in result["explanations"]:
        lines.append(
            f"{supplier} · {sources[choice['line']]} · #{choice['product']} · {choice['packs']} {packs} × {choice['pack_size']} {units[choice['product']]}"
        )
    if result["selection"]:
        bill = result["bill"]["totals"]
        lines.append(
            " + ".join(
                f"{label} {rupees(bill[key])}"
                for label, key in [
                    (taxable, "taxable"),
                    ("GST", "gst"),
                    (freight, "freight"),
                    (handling, "handling"),
                ]
            )
        )
    return lines
