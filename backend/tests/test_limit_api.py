import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

from eagle_eye.db import SessionLocal
from eagle_eye.models import RealtimePool

TZ = ZoneInfo("Asia/Shanghai")


def test_limit_stocks_empty_store_returns_empty(client, admin_user, auth_headers):
    r = client.get("/api/limit-stocks", headers=auth_headers)
    assert r.status_code == 200
    assert r.json() == {
        "items": [],
        "total": 0,
        "page": 1,
        "page_size": 50,
        "mode": "final",
        "data_time": None,
        "trade_date": None,
    }


def test_limit_stocks_requires_login(client):
    r = client.get("/api/limit-stocks")
    assert r.status_code == 401 and r.json()["code"] == "UNAUTHORIZED"


def test_limit_stocks_filters_and_summary(client, seeded_store, auth_headers):
    r = client.get(
        "/api/limit-stocks", params={"trade_date": "2026-12-25", "kind": "up"}, headers=auth_headers
    )
    body = r.json()
    assert body["total"] == 2 and body["mode"] == "final"
    s = client.get(
        "/api/limit-stocks/summary", params={"trade_date": "2026-12-25"}, headers=auth_headers
    ).json()
    assert s["limit_up_count"] == 2 and s["max_boards"] == 3
    dates = client.get("/api/limit-stocks/dates", headers=auth_headers).json()
    assert dates["dates"] == ["2026-12-25"]


def test_stock_detail_and_kline(client, seeded_store, auth_headers):
    r = client.get("/api/stocks/600001.SH", headers=auth_headers)
    assert r.status_code == 200 and r.json()["info"]["name"] == "甲"
    assert client.get("/api/stocks/999999.SH", headers=auth_headers).status_code == 404
    k = client.get("/api/stocks/600001.SH/kline", headers=auth_headers).json()
    assert len(k["items"]) >= 1 and "close" in k["items"][0]


def test_market_update_enqueues_and_requires_admin(
    client, seeded_store, user_headers, auth_headers
):
    admin_h = auth_headers
    assert client.post("/api/market/update", headers=user_headers).status_code == 403
    r = client.post("/api/market/update", headers=admin_h)
    assert r.status_code == 202 and r.json()["status"] == "queued"
    rid = r.json()["request_id"]
    r2 = client.post("/api/market/update", headers=admin_h)
    assert r2.status_code == 409 and r2.json()["code"] == "CONFLICT"
    st = client.get(f"/api/market/requests/{rid}", headers=admin_h)
    assert st.status_code == 200 and st.json()["status"] == "queued"
    assert client.get("/api/market/requests/99999", headers=admin_h).status_code == 404
    assert (
        client.post(
            "/api/market/backfill", json={"start": "2024-12-27"}, headers=admin_h
        ).status_code
        == 202
    )


def test_realtime_mode_served_when_session_active(client, seeded_store, auth_headers, monkeypatch):
    today = date.today()
    rows = seeded_store.read_limit_daily()
    rows["trade_date"] = today
    with SessionLocal() as session:
        session.merge(
            RealtimePool(
                id=1,
                trade_date=today.isoformat(),
                updated_at=datetime.now(TZ).isoformat(timespec="seconds"),
                rows_json=rows.to_json(orient="records", date_format="iso", force_ascii=False),
            )
        )
        session.commit()
    monkeypatch.setattr(
        "eagle_eye.api.limit_stocks.get_realtime_status",
        lambda store: {
            "mode": "realtime",
            "data_time": "2026-12-25T10:00:00+08:00",
            "trade_date": today.isoformat(),
            "latest_daily_date": "2026-12-25",
        },
    )
    r = client.get("/api/limit-stocks", headers=auth_headers)
    body = r.json()
    assert body["mode"] == "realtime" and body["total"] == 3


def test_market_status_includes_requests_and_data_source(client, seeded_store, auth_headers):
    s = client.get("/api/market/status", headers=auth_headers).json()
    assert "recent_requests" in s and "data_source" in s


def test_stock_detail_falls_back_to_daily_bar(client, seeded_store, auth_headers):
    r = client.get("/api/stocks/600003.SH", headers=auth_headers)
    assert r.status_code == 200
    info = r.json()["info"]
    assert info["close"] == 10.0 and info["pct_chg"] is not None


def test_market_status_includes_log_detail_warnings(client, seeded_store, auth_headers):
    from eagle_eye.models import DataUpdateLog

    with SessionLocal() as session:
        session.add(
            DataUpdateLog(
                run_date="2026-12-25",
                run_type="daily_update",
                status="ok",
                detail_json=json.dumps({"warnings": ["pool down"]}),
            )
        )
        session.commit()
    s = client.get("/api/market/status", headers=auth_headers).json()
    assert any(
        isinstance(log.get("detail"), dict) and log["detail"].get("warnings") == ["pool down"]
        for log in s["recent_logs"]
    )
