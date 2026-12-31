import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402


def pytest_configure(config):
    config.addinivalue_line("markers", "po_window_all: run with the common PO window in every city (10 Dec default)")


@pytest.fixture(autouse=True)
def _old_po_rules_outside_mumbai(request, monkeypatch):
    """10 Dec: the common PO window is on in every city for delivery dates from 10 Dec. The older tests
    describe the rules that indents before that date still follow (first PO freezes, End of POs), so they
    run with the start date far ahead; tests marked `po_window_all` run with the real default."""
    if request.node.get_closest_marker("po_window_all"):
        return
    from core import config
    real = config.get
    monkeypatch.setattr(config, "get",
                        lambda key, default=None: "2099-01-01" if key == "po_window_from_all" else real(key, default))
