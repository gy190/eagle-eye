import pytest


@pytest.fixture
def settings(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    dist = tmp_path / "frontend_dist"
    dist.mkdir(parents=True, exist_ok=True)
    (dist / "index.html").write_text('<div id="app"></div>', encoding="utf-8")
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("JWT_SECRET", "test-secret-0123456789abcdef0123456789")
    monkeypatch.setenv("ADMIN_USERNAME", "admin")
    monkeypatch.setenv("ADMIN_PASSWORD", "admin123")
    monkeypatch.setenv("FRONTEND_DIST", str(dist))
    from eagle_eye.config import get_settings

    get_settings.cache_clear()
    s = get_settings()
    yield s
    get_settings.cache_clear()


@pytest.fixture
def app(settings):
    from eagle_eye.app import create_app

    return create_app(settings)


@pytest.fixture
def client(app):
    from fastapi.testclient import TestClient

    return TestClient(app)


@pytest.fixture
def admin_user(settings):
    from eagle_eye.db import init_db

    init_db(settings)
    return settings


def _limit_rows():
    from datetime import date

    import pandas as pd

    return pd.DataFrame(
        [
            {
                "symbol": "600001.SH",
                "trade_date": date(2026, 12, 25),
                "name": "甲",
                "board": "主板",
                "is_st": False,
                "list_days": 100,
                "close": 11.0,
                "pct_chg": 10.0,
                "open": 10.2,
                "high": 11.0,
                "low": 10.1,
                "pre_close": 10.0,
                "amplitude": 9.0,
                "volume": 1e6,
                "amount": 1e7,
                "turnover_rate": 5.0,
                "volume_ratio": 2.0,
                "total_mv": 1e10,
                "circ_mv": 8e9,
                "pe_ttm": 20.0,
                "pb_mrq": 2.0,
                "industry": "电子",
                "limit_status": "涨停",
                "consecutive_boards": 3,
                "limit_up_price": 11.0,
                "limit_down_price": 9.0,
                "zt_count_10d": 3,
                "seal_amount": 1e8,
                "first_seal_time": "09:35:00",
                "last_seal_time": "09:35:00",
                "open_times": 0,
                "zt_stat": "5/3",
            },
            {
                "symbol": "300001.SZ",
                "trade_date": date(2026, 12, 25),
                "name": "乙",
                "board": "创业板",
                "is_st": False,
                "list_days": 50,
                "close": 12.0,
                "pct_chg": 20.0,
                "open": 10.5,
                "high": 12.0,
                "low": 10.4,
                "pre_close": 10.0,
                "amplitude": 16.0,
                "volume": 2e6,
                "amount": 2e7,
                "turnover_rate": 8.0,
                "volume_ratio": 3.0,
                "total_mv": 5e9,
                "circ_mv": 5e9,
                "pe_ttm": None,
                "pb_mrq": None,
                "industry": "计算机",
                "limit_status": "涨停",
                "consecutive_boards": 2,
                "limit_up_price": 12.0,
                "limit_down_price": 8.0,
                "zt_count_10d": 2,
                "seal_amount": 5e7,
                "first_seal_time": None,
                "last_seal_time": None,
                "open_times": 1,
                "zt_stat": None,
            },
            {
                "symbol": "600002.SH",
                "trade_date": date(2026, 12, 25),
                "name": "丙",
                "board": "主板",
                "is_st": False,
                "list_days": 200,
                "close": 9.0,
                "pct_chg": -10.0,
                "open": 10.0,
                "high": 10.1,
                "low": 9.0,
                "pre_close": 10.0,
                "amplitude": 11.0,
                "volume": 1e6,
                "amount": 9e6,
                "turnover_rate": 3.0,
                "volume_ratio": 1.0,
                "total_mv": 3e9,
                "circ_mv": 3e9,
                "pe_ttm": None,
                "pb_mrq": None,
                "industry": "电子",
                "limit_status": "跌停",
                "consecutive_boards": 0,
                "limit_up_price": 11.0,
                "limit_down_price": 9.0,
                "zt_count_10d": 0,
                "seal_amount": None,
                "first_seal_time": None,
                "last_seal_time": None,
                "open_times": None,
                "zt_stat": None,
            },
        ]
    )


def _daily_rows():
    from datetime import date

    import pandas as pd

    rows = []
    for d, close, factor in [
        (date(2026, 12, 24), 10.0, 1.0),
        (date(2026, 12, 25), 11.0, 2.0),
    ]:
        rows.append(
            {
                "symbol": "600001.SH",
                "trade_date": d,
                "open": close,
                "high": close,
                "low": close,
                "close": close,
                "pre_close": close - 0.5,
                "volume": 1e5,
                "amount": 1e6,
                "adj_factor": factor,
                "turnover_rate": 2.0,
                "volume_ratio": 1.0,
                "total_mv": 1e10,
                "circ_mv": 8e9,
                "pe_ttm": 20.0,
                "pb_mrq": 2.0,
                "is_st": False,
                "trade_status": "交易",
                "name": "甲",
            }
        )
    rows.append(
        {
            "symbol": "600003.SH",
            "trade_date": date(2026, 12, 25),
            "open": 9.6,
            "high": 10.1,
            "low": 9.5,
            "close": 10.0,
            "pre_close": 9.5,
            "volume": 1e5,
            "amount": 1e6,
            "adj_factor": 1.0,
            "turnover_rate": 2.0,
            "volume_ratio": 1.0,
            "total_mv": 1e10,
            "circ_mv": 8e9,
            "pe_ttm": 20.0,
            "pb_mrq": 2.0,
            "is_st": False,
            "trade_status": "交易",
            "name": "丁",
        }
    )
    return pd.DataFrame(rows)


def _meta_rows():
    from datetime import date

    import pandas as pd

    return pd.DataFrame(
        [
            {
                "symbol": "600001.SH",
                "name": "甲",
                "board": "主板",
                "list_date": date(2020, 1, 1),
                "industry": "电子",
                "is_st": False,
                "updated_at": "2026-12-25T17:00:00+08:00",
            },
            {
                "symbol": "300001.SZ",
                "name": "乙",
                "board": "创业板",
                "list_date": date(2020, 1, 1),
                "industry": "计算机",
                "is_st": False,
                "updated_at": "2026-12-25T17:00:00+08:00",
            },
            {
                "symbol": "600002.SH",
                "name": "丙",
                "board": "主板",
                "list_date": date(2020, 1, 1),
                "industry": "电子",
                "is_st": False,
                "updated_at": "2026-12-25T17:00:00+08:00",
            },
        ]
    )


@pytest.fixture
def seeded_store(app, settings):
    store = app.state.store
    store.write_limit_daily(_limit_rows())
    store.write_daily(_daily_rows())
    store.write_stock_meta(_meta_rows())
    return store


@pytest.fixture
def auth_headers(client, admin_user):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def user_headers(client, admin_user, auth_headers):
    client.post(
        "/api/users",
        json={"username": "viewer", "password": "pw123456", "role": "user"},
        headers=auth_headers,
    )
    r = client.post("/api/auth/login", json={"username": "viewer", "password": "pw123456"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
