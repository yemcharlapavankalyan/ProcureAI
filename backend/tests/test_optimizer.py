from dataclasses import replace
from fractions import Fraction
from itertools import product
from random import Random

import pytest
from test_commercial import offer

from procureai.optimizer import Limits, Need, Problem, solve
from procureai.validation import validate


def sample(**overrides):
    a = offer(price=9000, freight=10000, handling=0, discount=0, gst=0, available=10)
    b = replace(a, line=2, supplier=2, quote=2, price=8800, moq=10, freight=0)
    return replace(
        Problem(
            1, [Need(1, 1, "piece", 10, 2)], [a, b], "2026-05-01", "2026-05-03", 90000
        ),
        **overrides,
    )


@pytest.mark.parametrize(
    ("budget", "cost", "units", "supplier"),
    [
        (90000, 88000, 10, 2),
        (85000, 82000, 8, 1),
        (87999, 82000, 8, 1),
        (88000, 88000, 10, 2),
    ],
)
def test_example(budget, cost, units, supplier):
    p = sample(budget=budget)
    result = solve(p)
    assert result["status"] == "optimal"
    assert result["bill"]["totals"]["landed"] == cost
    assert result["selection"][0]["supplier"] == supplier
    outcome = validate(p, result)
    assert outcome["valid"] and outcome["coverage"][0]["fulfilled"] == units


@pytest.mark.parametrize(
    "change",
    [
        {"budget": 1},
        {"offers": []},
        {"blocked": (1, 2)},
        {"deadline": "2026-05-02"},
        {"budget": 85000, "require_full": True},
        {"offers": [offer(minimum=10**8)]},
    ],
)
def test_infeasible(change):
    p = sample(**change)
    result = solve(p)
    assert result["status"] == "infeasible" and not result["selection"]
    assert validate(p, result)["valid"]


def test_limits():
    p = sample()
    assert solve(p, Limits(milliseconds=0))["status"] == "unknown"
    result = solve(p, Limits(nodes=3))
    assert result["status"] == "feasible" and validate(p, result)["valid"]
    assert solve(sample(needs=[]))["status"] == "no_demand"


def test_priority():
    a = sample().offers[0]
    b = replace(a, line=2, product=2)
    p = sample(
        offers=[a, b],
        needs=[Need(1, 1, "piece", 8, 1), Need(1, 2, "piece", 8, 3)],
        budget=82000,
    )
    assert solve(p)["selection"][0]["product"] == 2


def test_validation():
    p = sample()
    for key in ("supplier", "product", "packs", "units", "line", "quote"):
        bad = solve(p)
        bad["selection"][0][key] = 123
        assert not validate(p, bad)["valid"]
    bad = solve(p)
    bad["bill"]["orders"][0]["lines"][0]["gst"] = 1
    assert not validate(p, bad)["valid"]
    assert not validate(replace(p, org=2), solve(p))["valid"]
    assert not validate(replace(p, budget=0), solve(p))["valid"]


def test_exhaustive():
    """Independent two-product oracle. Two lines share freight and a minimum."""
    rng = Random(51)
    for _ in range(80):
        lines = [
            offer(
                line=i,
                product=1 if i < 3 else 2,
                supplier=2 if i == 2 else 1,
                quote=2 if i == 2 else 1,
                pack=rng.randint(1, 4),
                available=rng.randint(1, 4),
                moq=rng.randint(1, 2),
                price=rng.randint(1, 50),
                freight=5,
                handling=3,
                minimum=15,
                inclusive=i == 1,
                discount=1000,
                gst=500,
            )
            for i in (1, 2, 3)
        ]
        p = sample(
            offers=lines,
            needs=[Need(1, i, "piece", rng.randint(1, 8), 2) for i in (1, 2)],
            budget=rng.randint(1, 230),
        )
        best = None
        for counts in product(*(range(o.available + 1) for o in lines)):
            if not any(counts) or any(
                0 < n < o.moq for n, o in zip(counts, lines, strict=True)
            ):
                continue
            quantities = [0, 0]
            orders = {}
            for n, o in zip(counts, lines, strict=True):
                if n:
                    quantities[o.product - 1] += n * o.pack
                    gross = n * o.price
                    discounted = gross - (gross + 5) // 10
                    tax = 0 if o.inclusive else (discounted + 10) // 20
                    orders[o.supplier] = orders.get(o.supplier, 0) + discounted + tax
            cost = sum(orders.values()) + len(orders) * 8
            ratios = [
                Fraction(q, n.gap) for q, n in zip(quantities, p.needs, strict=True)
            ]
            if cost > p.budget or min(orders.values()) < 15 or max(ratios) > 2:
                continue
            rank = (
                sum(min(1, r) for r in ratios),
                -cost,
                -sum(max(0, r - 1) for r in ratios),
            )
            if best is None or rank > best:
                best = rank
        result = solve(p)
        assert validate(p, result)["valid"]
        if best is None:
            assert result["status"] == "infeasible"
        else:
            obj = result["objective"]
            assert result["status"] == "optimal"
            assert (
                Fraction(obj["tiers"][1]),
                -obj["landed"],
                -Fraction(obj["excess"]),
            ) == best


def test_offer_limits_and_duplicate_protection():
    p = sample()
    a = p.offers[0]
    limited = replace(p, offers=[replace(a, available=2)])
    assert solve(limited)["selection"][0]["packs"] == 2
    result = solve(p)
    result["selection"] *= 2
    assert "duplicate_line" in validate(p, result)["errors"]
    assert not validate(p, {})["valid"]
    timed = solve(p, Limits(nodes=3))
    timed["status"] = "optimal"
    assert not validate(p, timed)["valid"]
