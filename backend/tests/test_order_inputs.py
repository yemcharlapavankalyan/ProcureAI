"""Pure request checks with synthetic IDs."""

import pytest
from pydantic import ValidationError

from procureai.agent_tools import ALLOWED
from procureai.orders import Approval, Receipt, Rejection


@pytest.mark.parametrize("units", [0, -1, True, "100", 1.5, 2147483648])
def test_strict_quantity(units):
    with pytest.raises(ValidationError):
        Receipt(lines=[{"line_id": 1, "units": units}])


def test_duplicate_line_and_identity():
    with pytest.raises(ValidationError):
        Receipt(lines=[{"line_id": 1, "units": 5}] * 2)
    with pytest.raises(ValidationError):
        Rejection(reason=" ")
    with pytest.raises(ValidationError):
        Approval(role="owner")


def test_read_only_lifecycle_tools():
    assert {"read_review", "read_order", "approval_guidance"} <= ALLOWED
    assert not ALLOWED.intersection(
        {"approve", "reject", "execute", "submit", "receive", "cancel"}
    )
