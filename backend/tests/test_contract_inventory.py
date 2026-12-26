"""Keep the hand-written integration inventory aligned with FastAPI."""

import re
from pathlib import Path

from procureai.config import Settings
from procureai.main import create_app


def test_documented_operations():
    doc = Path(__file__).resolve().parents[2] / "docs" / "FRONTEND_INTEGRATION.md"
    recorded = re.findall(r"^\| `([A-Z]+ /[^ ]+)` \|", doc.read_text(), re.MULTILINE)
    app = create_app(Settings(_env_file=None, app_env="test", demo_mode=True))
    actual = {
        f"{verb.upper()} {path}"
        for path, methods in app.openapi()["paths"].items()
        for verb in methods
    }
    assert sorted(recorded) == sorted(actual)
