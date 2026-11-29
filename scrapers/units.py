"""Unit normalisation: turn pack-size descriptions into (base_unit, quantity).

Base units are ``kg``, ``l`` and ``unitat``. Grams become kilograms and
millilitres/centilitres become litres before any unit price is computed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

_FACTORS = {
    "kg": ("kg", 1.0),
    "kgs": ("kg", 1.0),
    "g": ("kg", 0.001),
    "gr": ("kg", 0.001),
    "grs": ("kg", 0.001),
    "mg": ("kg", 0.000001),
    "l": ("l", 1.0),
    "lt": ("l", 1.0),
    "litro": ("l", 1.0),
    "litros": ("l", 1.0),
    "litre": ("l", 1.0),
    "litres": ("l", 1.0),
    "cl": ("l", 0.01),
    "ml": ("l", 0.001),
    "un": ("unitat", 1.0),
    "ud": ("unitat", 1.0),
    "uds": ("unitat", 1.0),
    "u": ("unitat", 1.0),
    "st": ("unitat", 1.0),  # Stück (Ametller)
    "unidad": ("unitat", 1.0),
    "unidades": ("unitat", 1.0),
    "unitat": ("unitat", 1.0),
    "unitats": ("unitat", 1.0),
}

_NUM = r"(\d+(?:[.,]\d+)?)"
_UNIT = r"(kgs?|grs?|g|mg|litros?|litres?|lt|l|cl|ml)"
_MULTI_RE = re.compile(rf"{_NUM}\s*x\s*{_NUM}\s*{_UNIT}\b", re.IGNORECASE)
_SINGLE_RE = re.compile(rf"{_NUM}\s*{_UNIT}\b", re.IGNORECASE)
_COUNT_RE = re.compile(r"(\d+)\s*(?:uds?|unidades|unitats|u)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Quantity:
    unit: str  # kg | l | unitat
    amount: float


def _num(text: str) -> float:
    return float(text.replace(",", "."))


def convert(amount: float, unit: str) -> Quantity | None:
    """Convert an amount in an arbitrary unit to its base unit."""
    key = unit.strip().lower().rstrip(".")
    if key not in _FACTORS:
        return None
    base, factor = _FACTORS[key]
    return Quantity(base, round(amount * factor, 6))


def parse_pack_size(text: str | None) -> Quantity | None:
    """Parse free text such as '1 l unidad', 'pack de 6 x 200 ml' or '340 g'.

    Returns None when no quantity can be found.
    """
    if not text:
        return None
    m = _MULTI_RE.search(text)
    if m:
        q = convert(_num(m.group(2)), m.group(3))
        if q:
            return Quantity(q.unit, round(q.amount * _num(m.group(1)), 6))
    m = _SINGLE_RE.search(text)
    if m:
        return convert(_num(m.group(1)), m.group(2))
    m = _COUNT_RE.search(text)
    if m:
        return Quantity("unitat", float(m.group(1)))
    if re.search(r"\b(unidad|unitat|pieza|peça)\b", text, re.IGNORECASE):
        return Quantity("unitat", 1.0)
    return None


def to_cents(euros: float | str | Decimal) -> int:
    """Convert an euro amount to integer cents, rounding half up."""
    d = Decimal(str(euros)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return int(d * 100)


def unit_price_cents(price_cents: int, quantity: Quantity | None) -> int | None:
    """Price per base unit (kg, l or unitat) in cents, or None if unknown."""
    if quantity is None or quantity.amount <= 0:
        return None
    value = Decimal(price_cents) / Decimal(str(quantity.amount))
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
