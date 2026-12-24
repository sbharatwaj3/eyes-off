import pytest

from on_loan.tui import modals


@pytest.fixture(autouse=True)
def quick_hands(monkeypatch):
    """Tests press Enter faster than any reader. The guard against that has its own test."""
    monkeypatch.setattr(modals, "READING_SECONDS", 0)
