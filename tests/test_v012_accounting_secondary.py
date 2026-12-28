"""Test automatici v0.1.2 — Blocco V012-02: arrotondamenti Decimal ROUND_HALF_UP."""

from backend.domain.accounting import round_half_up


def test_round_half_up_commercial_italian():
    # Classico caso critico del round() bancario Python (round(2.5) == 2 vs ROUND_HALF_UP == 3)
    assert round_half_up(0.005, 2) == 0.01
    assert round_half_up(1.005, 2) == 1.01
    assert round_half_up(12.345, 2) == 12.35
    assert round_half_up(12.344, 2) == 12.34
    assert round_half_up(1.23456, 4) == 1.2346
