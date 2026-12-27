import re
import time
from typing import Any

import httpx
import pandas as pd

from eagle_eye.core.symbols import normalize_symbol, to_tencent

QUOTE_COLUMNS = ["symbol", "name", "open", "prev_close", "last", "high", "low"]
_LINE_RE = re.compile(r'v_([a-z]{2}\d{6})="([^"]*)"')


def _to_float(value: str) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_tencent_quotes(text: str) -> pd.DataFrame:
    """Parse qt.gtimg.cn quote text.

    Field layout (~ separated): 0 market flag, 1 name, 2 code, 3 last, 4 prev_close,
    5 open, ..., 33 high, 34 low (verify indices against live response at implementation time).
    """
    rows: list[dict[str, Any]] = []
    for match in _LINE_RE.finditer(text or ""):
        prefix, body = match.group(1), match.group(2)
        vals = body.split("~")
        if len(vals) < 35:
            continue
        try:
            symbol = normalize_symbol(prefix)
        except ValueError:
            continue
        last = _to_float(vals[3])
        prev_close = _to_float(vals[4])
        open_ = _to_float(vals[5])
        high = _to_float(vals[33])
        low = _to_float(vals[34])
        if None in (last, prev_close, open_, high, low):
            continue
        rows.append(
            {
                "symbol": symbol,
                "name": vals[1],
                "open": open_,
                "prev_close": prev_close,
                "last": last,
                "high": high,
                "low": low,
            }
        )
    return pd.DataFrame(rows, columns=QUOTE_COLUMNS)


class TencentRealtimeSource:
    def __init__(self, timeout: float = 10.0, batch_size: int = 60, pause: float = 0.2):
        self._timeout = timeout
        self._batch_size = batch_size
        self._pause = pause

    def fetch_quotes(self, symbols: list[str]) -> pd.DataFrame:
        frames = []
        for i in range(0, len(symbols), self._batch_size):
            batch = symbols[i : i + self._batch_size]
            codes = ",".join(to_tencent(s) for s in batch)
            resp = httpx.get(f"https://qt.gtimg.cn/q={codes}", timeout=self._timeout)
            resp.raise_for_status()
            text = resp.content.decode("gbk", errors="ignore")
            frames.append(parse_tencent_quotes(text))
            if i + self._batch_size < len(symbols):
                time.sleep(self._pause)
        if not frames:
            return pd.DataFrame(columns=QUOTE_COLUMNS)
        return pd.concat(frames, ignore_index=True)
