import unicodedata
from decimal import Decimal

UNITS = {
    "kg": ("g", 1000),
    "g": ("g", 1),
    "l": ("ml", 1000),
    "ml": ("ml", 1),
    "piece": ("piece", 1),
}


def normalize(value):
    text = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(
        "".join(
            c if c.isalnum() or unicodedata.category(c).startswith("M") else " "
            for c in text
        ).split()
    )


def convert(size: Decimal, unit: str):
    base, factor = UNITS[unit]
    count = size * factor
    if count != int(count) or not 1 <= count <= 10**9:
        raise ValueError("Use whole base units")
    return base, int(count)


def match(line, products, catalog):
    base, _ = convert(line.size, line.unit)
    words = normalize(line.description)
    exact = set()
    codes = set()
    partial = set()
    for p in products:
        if line.sku and (
            line.sku.upper() == p.sku or catalog.get(line.sku.upper()) == p.id
        ):
            codes.add(p.id)
        forms = {normalize(name) for name in [p.name, *p.aliases]}
        if words and words in forms:
            exact.add(p.id)
        if any(set(words.split()) & set(form.split()) for form in forms):
            partial.add(p.id)
    strong = exact | codes
    # A code must not silently overrule a conflicting description.
    if codes and not exact and partial and not partial.issubset(codes):
        strong |= partial
    candidates = strong or partial
    evidence = {
        "candidates": sorted(candidates),
        "sku": sorted(codes),
        "description": sorted(exact),
        "confidence": "review",
    }
    if len(strong) == 1:
        candidate = next(iter(strong))
        if any(p.id == candidate and p.unit == base for p in products) and (
            not line.sku or codes
        ):
            return candidate, {**evidence, "confidence": "exact"}
    return None, evidence
