import logging
from collections.abc import Callable
from datetime import date
from typing import Any

import pandas as pd

from eagle_eye.core.timeutil import now_cn

logger = logging.getLogger(__name__)


class FallbackSnapshotSource:
    def __init__(
        self,
        primary: Any,
        fallback: Any,
        on_status: Callable[[dict], None] | None = None,
    ):
        self._primary = primary
        self._fallback = fallback
        self._on_status = on_status
        self._status: dict = {
            "source": None,
            "ok": False,
            "last_error": None,
            "last_success_at": None,
        }

    def status(self) -> dict:
        return dict(self._status)

    def _update(self, **kwargs: Any) -> None:
        self._status.update(kwargs)
        if self._on_status is not None:
            try:
                self._on_status(self.status())
            except Exception as exc:  # noqa: BLE001
                logger.warning("on_status callback failed: %s", exc)

    def _call(self, method: str, *args: Any, require_non_empty: bool = False) -> pd.DataFrame:
        last_exc: Exception | None = None
        for source_name, source in (("primary", self._primary), ("fallback", self._fallback)):
            try:
                result = getattr(source, method)(*args)
                if require_non_empty and (result is None or result.empty):
                    raise ValueError(f"{source_name} {method} returned empty")
                self._update(
                    source=source_name,
                    ok=True,
                    last_success_at=now_cn().isoformat(timespec="seconds"),
                )
                return result
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                logger.warning("%s.%s failed: %s", source_name, method, exc)
                self._update(last_error=str(exc))
        assert last_exc is not None
        self._update(ok=False)
        raise last_exc

    def fetch_spot(self) -> pd.DataFrame:
        return self._call("fetch_spot", require_non_empty=True)

    def fetch_zt_pool(self, trade_date: date) -> pd.DataFrame:
        return self._call("fetch_zt_pool", trade_date)

    def fetch_dt_pool(self, trade_date: date) -> pd.DataFrame:
        return self._call("fetch_dt_pool", trade_date)

    def fetch_zb_pool(self, trade_date: date) -> pd.DataFrame:
        return self._call("fetch_zb_pool", trade_date)

    def fetch_index_daily(self, symbol: str, start: date, end: date) -> pd.DataFrame:
        return self._call("fetch_index_daily", symbol, start, end)
