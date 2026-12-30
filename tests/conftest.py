import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "scripts"):
    sys.path.insert(0, str(p))


@pytest.fixture(scope="session")
def cats():
    from shn import store
    return store.load_yaml(ROOT / "config" / "categories.yaml")["categories"]


def review(text, title="", **kw):
    return {"key": "k", "app": "a", "country": "us", "date": "2026-01-02", "stars": 1, "title": title, "text": text, **kw}
