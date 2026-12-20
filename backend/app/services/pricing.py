"""Decimal money for USD and KHR (FR-8). Amounts are never floats."""
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException

CENT = Decimal("0.01")
RIEL = Decimal("1")


def check_amount(amount: Decimal, currency: str) -> Decimal:
    if amount <= 0 or amount != amount.quantize(CENT if currency == "USD" else RIEL):
        raise HTTPException(422, "USD allows two decimal places and KHR allows none. The amount must be positive.")
    return amount


def to_usd(amount: Decimal, currency: str, rate: Decimal) -> Decimal:
    return (amount if currency == "USD" else amount / rate).quantize(CENT, ROUND_HALF_UP)


def to_khr(amount: Decimal, currency: str, rate: Decimal) -> Decimal:
    return (amount if currency == "KHR" else amount * rate).quantize(RIEL, ROUND_HALF_UP)


def both(amount: Decimal, currency: str, rate: Decimal) -> dict[str, str]:
    return {"usd": str(to_usd(amount, currency, rate)), "khr": str(to_khr(amount, currency, rate))}
