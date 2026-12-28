import pandas as pd
import pytest

from eagle_eye.core.data.sources.akshare_source import normalize_spot_df, normalize_zt_pool
from eagle_eye.core.data.sources.baostock_source import normalize_baostock_daily
from eagle_eye.core.data.sources.fallback import FallbackSnapshotSource
from eagle_eye.core.data.sources.tencent_realtime import parse_tencent_quotes

SPOT_COLUMNS = [
    "symbol",
    "name",
    "close",
    "pct_chg",
    "open",
    "high",
    "low",
    "pre_close",
    "volume",
    "amount",
    "turnover_rate",
    "volume_ratio",
    "total_mv",
    "circ_mv",
    "pe_ttm",
    "pb_mrq",
    "is_st",
]
ZT_COLUMNS = [
    "symbol",
    "seal_amount",
    "first_seal_time",
    "last_seal_time",
    "open_times",
    "zt_stat",
    "consecutive_boards",
    "industry",
]


def test_normalize_spot_columns_and_units():
    raw = pd.DataFrame(
        {
            "代码": ["600000", "000001"],
            "名称": ["浦发银行", "*ST某某"],
            "最新价": [10.5, 5.0],
            "涨跌幅": [2.5, -1.0],
            "今开": [10.2, 5.1],
            "最高": [10.6, 5.2],
            "最低": [10.1, 4.9],
            "昨收": [10.24, 5.05],
            "成交量": [1000, 2000],
            "成交额": [1_000_000, 1_000_000],
            "换手率": [1.2, 0.8],
            "量比": [0.9, 1.1],
            "总市值": [3e11, 1e10],
            "流通市值": [2.5e11, 8e9],
            "市盈率-动态": [5.1, None],
            "市净率": [0.6, 1.2],
        }
    )
    df = normalize_spot_df(raw)
    assert list(df.columns) == SPOT_COLUMNS
    row = df.iloc[0]
    assert row["symbol"] == "600000.SH"
    assert bool(row["is_st"]) is False
    assert row["volume"] == pytest.approx(raw.loc[0, "成交量"] * 100)
    assert bool(df.iloc[1]["is_st"]) is True
    assert df.iloc[1]["symbol"] == "000001.SZ"


def test_normalize_zt_pool_missing_optional_fields():
    raw = pd.DataFrame(
        {
            "代码": ["600000"],
            "名称": ["浦发银行"],
            "连板数": [2],
            "封板资金": [None],
            "首次封板时间": [None],
            "最后封板时间": [None],
            "炸板次数": [None],
            "涨停统计": [None],
            "所属行业": ["银行"],
        }
    )
    df = normalize_zt_pool(raw)
    assert list(df.columns) == ZT_COLUMNS
    assert df.loc[0, "symbol"] == "600000.SH"
    assert df.loc[0, "consecutive_boards"] == 2
    assert pd.isna(df.loc[0, "seal_amount"])


def test_normalize_zt_pool_empty():
    df = normalize_zt_pool(pd.DataFrame())
    assert list(df.columns) == ZT_COLUMNS and len(df) == 0


def test_normalize_baostock_daily_adj_factor():
    raw = pd.DataFrame(
        {
            "date": ["2026-12-25"],
            "open": ["10"],
            "high": ["11"],
            "low": ["10"],
            "close": ["11"],
            "preclose": ["10"],
            "volume": ["100000"],
            "amount": ["1100000"],
            "turn": ["1.5"],
            "tradestatus": ["1"],
            "pctChg": ["10"],
            "peTTM": ["8"],
            "pbMRQ": ["1"],
            "isST": ["0"],
        }
    )
    hfq = pd.DataFrame({"date": ["2026-12-25"], "close": ["22"]})
    df = normalize_baostock_daily(raw, hfq, "600000.SH")
    assert df.loc[0, "adj_factor"] == pytest.approx(2.0)
    assert bool(df.loc[0, "is_st"]) is False
    assert df.loc[0, "trade_status"] == "交易"
    assert df.loc[0, "trade_date"].isoformat() == "2026-12-25"


class _FakeSnap:
    def __init__(self, df=None, exc=None):
        self._df = df
        self._exc = exc

    def fetch_spot(self):
        if self._exc is not None:
            raise self._exc
        return self._df

    def fetch_zt_pool(self, trade_date):
        return pd.DataFrame(columns=ZT_COLUMNS)

    def fetch_dt_pool(self, trade_date):
        return pd.DataFrame(columns=["symbol", "seal_amount", "last_seal_time"])

    def fetch_zb_pool(self, trade_date):
        return pd.DataFrame(columns=["symbol", "open_times"])

    def fetch_index_daily(self, symbol, start, end):
        return pd.DataFrame(
            columns=["trade_date", "open", "high", "low", "close", "volume", "amount"]
        )


def _spot_df():
    return pd.DataFrame([{c: None for c in SPOT_COLUMNS}])


def test_fallback_snapshot_source_switches_on_error():
    fallback = _FakeSnap(df=_spot_df())
    src = FallbackSnapshotSource(primary=_FakeSnap(exc=RuntimeError("boom")), fallback=fallback)
    result = src.fetch_spot()
    assert len(result) == 1
    st = src.status()
    assert st["source"] == "fallback" and st["ok"] is True
    assert "boom" in st["last_error"]
    assert st["last_success_at"] is not None


def test_fallback_snapshot_source_switches_on_empty():
    src = FallbackSnapshotSource(
        primary=_FakeSnap(df=_spot_df().iloc[0:0]), fallback=_FakeSnap(df=_spot_df())
    )
    assert len(src.fetch_spot()) == 1
    assert src.status()["source"] == "fallback"


def test_fallback_snapshot_source_both_fail():
    src = FallbackSnapshotSource(
        primary=_FakeSnap(exc=RuntimeError("p")), fallback=_FakeSnap(exc=RuntimeError("f"))
    )
    with pytest.raises(RuntimeError):
        src.fetch_spot()
    assert src.status()["ok"] is False


def test_tencent_quote_normalization():
    vals = [""] * 50
    vals[0] = "1"
    vals[1] = "浦发银行"
    vals[2] = "600000"
    vals[3] = "10.20"
    vals[4] = "10.00"
    vals[5] = "10.05"
    vals[33] = "10.50"
    vals[34] = "10.10"
    text = 'v_sh600000="' + "~".join(vals) + '";\n'
    df = parse_tencent_quotes(text)
    assert len(df) == 1
    row = df.iloc[0]
    assert row["symbol"] == "600000.SH"
    assert row["name"] == "浦发银行"
    assert row["last"] == pytest.approx(10.20)
    assert row["prev_close"] == pytest.approx(10.00)
    assert row["open"] == pytest.approx(10.05)
    assert row["high"] == pytest.approx(10.50)
    assert row["low"] == pytest.approx(10.10)


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def _em_row(code, name, price):
    return {
        "f12": code,
        "f14": name,
        "f2": price,
        "f3": 1.0,
        "f17": price - 0.3,
        "f15": price + 0.1,
        "f16": price - 0.5,
        "f18": price - 0.1,
        "f5": 1000,
        "f6": 1e6,
        "f8": 1.2,
        "f10": 0.9,
        "f20": 3e11,
        "f21": 2.5e11,
        "f9": 5.1,
        "f23": 0.6,
    }


def test_eastmoney_fast_fetch_spot_paginates(monkeypatch):
    from eagle_eye.core.data.sources.eastmoney_fast import EastmoneyFastSnapshot

    pages = {
        1: {
            "data": {
                "total": 3,
                "diff": [_em_row("600000", "浦发银行", 10.5), _em_row("000001", "平安银行", 11.0)],
            }
        },
        2: {"data": {"total": 3, "diff": [_em_row("300750", "宁德时代", 200.0)]}},
    }
    calls = []

    def fake_get(url, params=None, timeout=None, headers=None):
        calls.append(params["pn"])
        return _FakeResponse(pages[params["pn"]])

    monkeypatch.setattr("eagle_eye.core.data.sources.eastmoney_fast.httpx.get", fake_get)
    df = EastmoneyFastSnapshot().fetch_spot()
    assert calls == [1, 2]
    assert len(df) == 3
    assert set(df["symbol"]) == {"600000.SH", "000001.SZ", "300750.SZ"}


def test_normalize_baostock_daily_computes_volume_ratio():
    dates = ["2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25"]
    vols = ["100", "100", "100", "100", "100", "200"]
    raw = pd.DataFrame(
        {
            "date": dates,
            "open": ["10"] * 6,
            "high": ["10"] * 6,
            "low": ["10"] * 6,
            "close": ["10"] * 6,
            "preclose": ["10"] * 6,
            "volume": vols,
            "amount": ["1000"] * 6,
            "turn": ["1"] * 6,
            "tradestatus": ["1"] * 6,
            "pctChg": ["0"] * 6,
            "peTTM": ["8"] * 6,
            "pbMRQ": ["1"] * 6,
            "isST": ["0"] * 6,
        }
    )
    df = normalize_baostock_daily(raw, None, "600000.SH")
    assert len(df) == 6
    assert df.iloc[-1]["volume_ratio"] == pytest.approx(2.0)
    assert pd.isna(df.iloc[0]["volume_ratio"])


def test_normalize_baostock_daily_drops_suspended_rows():
    raw = pd.DataFrame(
        {
            "date": ["2026-12-24", "2026-12-25"],
            "open": ["", "10"],
            "high": ["", "10"],
            "low": ["", "10"],
            "close": ["", "10"],
            "preclose": ["10", "10"],
            "volume": ["0", "100"],
            "amount": ["0", "1000"],
            "turn": ["0", "1"],
            "tradestatus": ["0", "1"],
            "pctChg": ["0", "0"],
            "peTTM": ["8", "8"],
            "pbMRQ": ["1", "1"],
            "isST": ["0", "0"],
        }
    )
    df = normalize_baostock_daily(raw, None, "600000.SH")
    assert len(df) == 1 and df.iloc[0]["trade_date"].isoformat() == "2026-12-25"


def test_fallback_snapshot_source_switches_on_pool_error():
    from datetime import date as _date

    class Primary(_FakeSnap):
        def fetch_zt_pool(self, trade_date):
            raise RuntimeError("pool boom")

    src = FallbackSnapshotSource(primary=Primary(), fallback=_FakeSnap())
    src.fetch_zt_pool(_date(2026, 12, 25))
    st = src.status()
    assert st["source"] == "fallback" and "pool boom" in st["last_error"]


def test_akshare_pool_raises_on_error(monkeypatch):
    import sys
    import types
    from datetime import date as _date

    from eagle_eye.core.data.sources.akshare_source import AkShareSnapshotSource

    fake = types.ModuleType("akshare")

    def boom(**kwargs):
        raise RuntimeError("down")

    fake.stock_zt_pool_em = boom
    monkeypatch.setitem(sys.modules, "akshare", fake)
    with pytest.raises(RuntimeError):
        AkShareSnapshotSource().fetch_zt_pool(_date(2026, 12, 25))
