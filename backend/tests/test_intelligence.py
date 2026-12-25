from decimal import Decimal
from types import SimpleNamespace

import httpx
import pytest

from procureai.document_ai import DocumentAI, ExtractionError
from procureai.inventory import shortage
from procureai.matching import convert, normalize


def test_units_and_descriptions():
    assert convert(Decimal("0.25"), "kg") == ("g", 250)
    assert convert(Decimal("1.5"), "l") == ("ml", 1500)
    assert normalize(" SONA--Masoori ") == "sona masoori"
    assert normalize("బియ్యం") == "బియ్యం"
    with pytest.raises(ValueError):
        convert(Decimal("0.2"), "piece")


def test_demand():
    p = SimpleNamespace(
        id=1, sku="R", unit="g", reorder=2, safety=1, on_hand=2, incoming=1, reserved=1
    )
    assert shortage(p, 3, 10, 3, 2)["shortage"] == 6
    assert shortage(p, 2, 10, 3, 2)["demand"] is None


def test_provider(settings):
    def handler(request):
        assert request.headers["api-subscription-key"] == "synthetic-marker"
        if request.method == "POST":
            assert b'name="schema"' in request.content
            return httpx.Response(201, json={"job_id": "synthetic"})
        if request.url.path.endswith("status"):
            return httpx.Response(200, json={"status": "completed"})
        return httpx.Response(
            200,
            json={
                "result": {"supplier": "Synthetic"},
                "annotations": {"supplier": {"confidence": 0.8}},
            },
        )

    adapter = DocumentAI(settings, httpx.MockTransport(handler))
    assert adapter.poll(adapter.submit(b"fixture")).result.supplier == "Synthetic"


def test_document_provider_failure(settings):
    adapter = DocumentAI(
        settings,
        httpx.MockTransport(lambda req: httpx.Response(403, text="synthetic-marker")),
    )
    with pytest.raises(ExtractionError, match="http_403"):
        adapter.submit(b"fixture")
