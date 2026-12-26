"""Money helpers. BHD has 3 decimals; never use float for amounts."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from app.config import get_settings

FILS = Decimal("0.001")


def q(value) -> Decimal:
    """Quantize to 3 decimals (fils)."""
    return Decimal(str(value)).quantize(FILS, rounding=ROUND_HALF_UP)


def fmt(value, currency: str | None = None) -> str:
    currency = currency or get_settings().currency
    return f"{currency} {q(value):,.3f}"


def vat_split(total) -> tuple[Decimal, Decimal]:
    """Return (subtotal, vat) for a VAT-inclusive total."""
    rate = get_settings().vat_rate
    total = q(total)
    subtotal = q(total / (1 + rate))
    return subtotal, q(total - subtotal)


def add_vat(subtotal) -> tuple[Decimal, Decimal]:
    """Return (vat, total) for a net subtotal."""
    rate = get_settings().vat_rate
    vat = q(Decimal(str(subtotal)) * rate)
    return vat, q(Decimal(str(subtotal)) + vat)
