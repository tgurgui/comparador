import pytest

from scrapers.units import Quantity, convert, parse_pack_size, to_cents, unit_price_cents


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1 l unidad", Quantity("l", 1.0)),
        ("250 ml unidad", Quantity("l", 0.25)),
        ("33 cl", Quantity("l", 0.33)),
        ("340 g unidad", Quantity("kg", 0.34)),
        ("1,5 kg", Quantity("kg", 1.5)),
        ("pack de 6 x 200 ml", Quantity("l", 1.2)),
        ("4 x 125 g", Quantity("kg", 0.5)),
        ("Leche fresca entera 1,5L", Quantity("l", 1.5)),
        ("12 uds", Quantity("unitat", 12.0)),
        ("unidad", Quantity("unitat", 1.0)),
    ],
)
def test_parse_pack_size(text, expected):
    assert parse_pack_size(text) == expected


@pytest.mark.parametrize("text", [None, "", "bandeja", "granel"])
def test_parse_pack_size_unknown(text):
    assert parse_pack_size(text) is None


def test_convert():
    assert convert(500, "g") == Quantity("kg", 0.5)
    assert convert(0.33, "L") == Quantity("l", 0.33)
    assert convert(1, "KG") == Quantity("kg", 1.0)
    assert convert(1, "ST") == Quantity("unitat", 1.0)
    assert convert(1, "furlongs") is None


def test_to_cents_avoids_float_errors():
    assert to_cents(1.03) == 103
    assert to_cents(0.1 + 0.2) == 30
    assert to_cents("2.675") == 268
    assert to_cents(11.96) == 1196


def test_unit_price():
    assert unit_price_cents(105, Quantity("l", 1.0)) == 105
    assert unit_price_cents(92, Quantity("kg", 0.34)) == 271
    assert unit_price_cents(155, Quantity("l", 1.2)) == 129
    assert unit_price_cents(100, None) is None
    assert unit_price_cents(100, Quantity("kg", 0)) is None
