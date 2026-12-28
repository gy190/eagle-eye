import logging
from datetime import date

import httpx
import pandas as pd

from eagle_eye.core.data.sources.akshare_source import AkShareSnapshotSource, normalize_spot_df

logger = logging.getLogger(__name__)

_EM_URL = "https://push2.eastmoney.com/api/qt/clist/get"
_EM_FS = "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23,m:0+t:81+s:2048"
_EM_FIELDS = "f2,f3,f4,f5,f6,f8,f9,f10,f12,f14,f15,f16,f17,f18,f20,f21,f23"
_EM_RENAME = {
    "f12": "代码",
    "f14": "名称",
    "f2": "最新价",
    "f3": "涨跌幅",
    "f17": "今开",
    "f15": "最高",
    "f16": "最低",
    "f18": "昨收",
    "f5": "成交量",
    "f6": "成交额",
    "f8": "换手率",
    "f10": "量比",
    "f20": "总市值",
    "f21": "流通市值",
    "f9": "市盈率-动态",
    "f23": "市净率",
}


class EastmoneyFastSnapshot:
    def __init__(self, timeout: float = 10.0):
        self._timeout = timeout
        self._ak = AkShareSnapshotSource()

    def fetch_spot(self) -> pd.DataFrame:
        base_params = {
            "po": 1,
            "np": 1,
            "fltt": 2,
            "invt": 2,
            "fid": "f3",
            "fs": _EM_FS,
            "fields": _EM_FIELDS,
            "pz": 100,
        }
        headers = {"User-Agent": "Mozilla/5.0", "Referer": "https://quote.eastmoney.com/"}
        rows: list[dict] = []
        page = 1
        while True:
            params = {**base_params, "pn": page}
            resp = httpx.get(_EM_URL, params=params, timeout=self._timeout, headers=headers)
            resp.raise_for_status()
            payload = resp.json()
            data = payload.get("data") or {}
            diff = data.get("diff") or []
            if isinstance(diff, dict):
                diff = list(diff.values())
            if not diff:
                break
            rows.extend(diff)
            total = int(data.get("total") or 0)
            if len(rows) >= total or page >= 100:
                break
            page += 1
        if not rows:
            raise ValueError("eastmoney snapshot empty")
        raw = pd.DataFrame(rows).rename(columns=_EM_RENAME)
        return normalize_spot_df(raw)

    def fetch_zt_pool(self, trade_date: date) -> pd.DataFrame:
        return self._ak.fetch_zt_pool(trade_date)

    def fetch_dt_pool(self, trade_date: date) -> pd.DataFrame:
        return self._ak.fetch_dt_pool(trade_date)

    def fetch_zb_pool(self, trade_date: date) -> pd.DataFrame:
        return self._ak.fetch_zb_pool(trade_date)

    def fetch_index_daily(self, symbol: str, start: date, end: date) -> pd.DataFrame:
        return self._ak.fetch_index_daily(symbol, start, end)
