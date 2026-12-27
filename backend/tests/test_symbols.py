import pytest

from eagle_eye.core.symbols import (
    board_of,
    exchange_of,
    normalize_symbol,
    to_baostock,
    to_eastmoney_secid,
    to_tencent,
)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("600000", "600000.SH"),
        ("sh.600000", "600000.SH"),
        ("600000.SH", "600000.SH"),
        ("000001", "000001.SZ"),
        ("sz.000001", "000001.SZ"),
        ("300750", "300750.SZ"),
        ("688981", "688981.SH"),
        ("830799", "830799.BJ"),
        ("920001", "920001.BJ"),
    ],
)
def test_normalize_symbol(raw, expected):
    assert normalize_symbol(raw) == expected


@pytest.mark.parametrize("raw", ["", "abc", "12345", "600000.XX"])
def test_normalize_symbol_invalid(raw):
    with pytest.raises(ValueError):
        normalize_symbol(raw)


def test_converters():
    assert to_baostock("600000.SH") == "sh.600000"
    assert to_baostock("000001.SZ") == "sz.000001"
    assert to_eastmoney_secid("600000.SH") == "1.600000"
    assert to_eastmoney_secid("000001.SZ") == "0.000001"
    assert to_eastmoney_secid("830799.BJ") == "0.830799"
    assert to_tencent("600000.SH") == "sh600000"
    assert to_tencent("000001.SZ") == "sz000001"
    assert exchange_of("830799.BJ") == "BJ"


@pytest.mark.parametrize(
    "symbol,board",
    [
        ("600000.SH", "主板"),
        ("000001.SZ", "主板"),
        ("300750.SZ", "创业板"),
        ("301001.SZ", "创业板"),
        ("688981.SH", "科创板"),
        ("689009.SH", "科创板"),
        ("830799.BJ", "北交所"),
        ("920001.BJ", "北交所"),
    ],
)
def test_board_of(symbol, board):
    assert board_of(symbol) == board
