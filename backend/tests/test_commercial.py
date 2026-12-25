from dataclasses import replace
from decimal import Decimal

import pytest

from procureai.commercial import Offer, amounts, calculate, exclusions, scaled


def offer(**changes):
    return replace(
        Offer(
            1,
            1,
            1,
            1,
            1,
            1,
            "piece",
            10000,
            50,
            1,
            2,
            "2026-01-01",
            "2026-12-31",
            500,
            1000,
            False,
            1000,
            50,
            0,
            "Net 15",
        ),
        **changes,
    )


def test_tax_discount_and_inclusive():
    assert amounts(offer(), 2) == {
        "gross": 20000,
        "discount": 2000,
        "taxable": 18000,
        "gst": 900,
        "goods": 18900,
    }
    assert amounts(offer(price=10500, inclusive=True), 2)["goods"] == 18900
    assert amounts(offer(price=10500, inclusive=True), 2)["taxable"] == 18000
    assert amounts(offer(price=5), 1)["discount"] == 1
    assert amounts(offer(price=10, discount=0), 1)["gst"] == 1
    assert scaled(Decimal("10.01")) == 1001
    with pytest.raises(ValueError):
        scaled(Decimal("0.001"))


def test_shared_and_allocated_fees():
    a = offer(pack=10, freight=101, handling=1)
    b = replace(a, line=2, product=2)
    bill = calculate([(b, 1), (a, 1)])
    assert bill["totals"]["landed"] == 19002
    first, second = bill["orders"][0]["lines"]
    assert first["units"] == 10 and first["freight"] == 51 and first["handling"] == 1
    assert first["landed"] + second["landed"] == 19002
    with pytest.raises(ValueError, match="mixed"):
        calculate([(a, 1), (replace(b, quote=2), 1)])


@pytest.mark.parametrize(
    "field",
    [
        "gst",
        "freight",
        "minimum",
        "inclusive",
        "handling",
        "discount",
        "available",
        "moq",
        "terms",
        "lead",
    ],
)
def test_unknown(field):
    assert "missing_" + field in exclusions(
        offer(**{field: None}), "2026-03-01", "2026-04-01", []
    )


def test_minimum():
    with pytest.raises(ValueError, match="minimum"):
        calculate([(offer(minimum=9451), 1)])
    assert calculate([(offer(minimum=9450), 1)])["totals"]["goods"] == 9450
