from __future__ import annotations

import argparse
import json
import os
import sys
from contextlib import contextmanager
from datetime import date
from pathlib import Path


class AkShareMetaSource:
    def fetch_trade_calendar(self):
        from eagle_eye.core.data.sources import akshare_source

        return akshare_source.fetch_trade_calendar()

    def fetch_industry_map(self):
        from eagle_eye.core.data.sources import akshare_source

        return akshare_source.fetch_industry_map()

    def fetch_concept_map(self):
        from eagle_eye.core.data.sources import akshare_source

        return akshare_source.fetch_concept_map()

    def fetch_share_capital(self, symbol: str):
        from eagle_eye.core.data.sources import akshare_source

        return akshare_source.fetch_share_capital(symbol)


def _make_snapshot_source():
    from eagle_eye.core.data.sources.akshare_source import AkShareSnapshotSource
    from eagle_eye.core.data.sources.eastmoney_fast import EastmoneyFastSnapshot
    from eagle_eye.core.data.sources.fallback import FallbackSnapshotSource

    return FallbackSnapshotSource(EastmoneyFastSnapshot(), AkShareSnapshotSource())


def _cmd_init_db(_args) -> int:
    from eagle_eye.config import get_settings
    from eagle_eye.db import init_db

    init_db(get_settings())
    print("database initialized")
    return 0


def _cmd_create_admin(args) -> int:
    from sqlalchemy import select

    from eagle_eye.config import get_settings
    from eagle_eye.db import SessionLocal, init_db
    from eagle_eye.models import User
    from eagle_eye.security import hash_password

    settings = get_settings()
    init_db(settings)
    username = args.username or settings.admin_username
    password = args.password or settings.admin_password
    with SessionLocal() as session:
        if session.scalar(select(User).where(User.username == username)) is not None:
            print(f"user {username} already exists")
            return 0
        session.add(User(username=username, password_hash=hash_password(password), role="admin"))
        session.commit()
    print(f"created admin {username}")
    return 0


def _cmd_serve(args) -> int:
    import uvicorn

    uvicorn.run("eagle_eye.app:create_app", factory=True, host=args.host, port=args.port)
    return 0


def _cmd_scheduler(_args) -> int:
    import threading

    from eagle_eye.config import get_settings
    from eagle_eye.scheduler import create_scheduler

    scheduler = create_scheduler(get_settings())
    scheduler.start()
    try:
        threading.Event().wait()
    except (KeyboardInterrupt, SystemExit):
        scheduler.shutdown()
    return 0


@contextmanager
def _market_lock(settings):
    from eagle_eye.core.jobs import acquire_market_lock, release_market_lock
    from eagle_eye.db import SessionLocal, init_db

    init_db(settings)
    owner = f"cli-{os.getpid()}"
    with SessionLocal() as session:
        acquired = acquire_market_lock(session, owner)
    if not acquired:
        print("another market writer is running; try later", file=sys.stderr)
        yield False
        return
    try:
        yield True
    finally:
        with SessionLocal() as session:
            release_market_lock(session, owner)


def _cmd_backfill(args) -> int:
    from eagle_eye.config import get_settings
    from eagle_eye.core.data.backfill import backfill
    from eagle_eye.core.data.sources.akshare_source import AkShareSnapshotSource
    from eagle_eye.core.data.sources.baostock_source import BaoStockDailySource
    from eagle_eye.core.data.store import MarketStore
    from eagle_eye.core.timeutil import today_cn

    settings = get_settings()
    with _market_lock(settings) as ok:
        if not ok:
            return 1
        store = MarketStore(settings.data_dir)
        start = date.fromisoformat(args.start)
        end = date.fromisoformat(args.end) if args.end else today_cn()
        symbols = (
            [s.strip() for s in args.symbols.split(",") if s.strip()] if args.symbols else None
        )
        meta_source = AkShareMetaSource()
        res = backfill(
            store,
            BaoStockDailySource(),
            AkShareSnapshotSource(),
            meta_source,
            start,
            end,
            symbols=symbols,
            meta_source=meta_source,
        )
        print(json.dumps(res, ensure_ascii=False))
        return 0


def _cmd_update_daily(_args) -> int:
    from eagle_eye.config import get_settings
    from eagle_eye.core.data.store import MarketStore
    from eagle_eye.core.data.updater import update_daily

    settings = get_settings()
    with _market_lock(settings) as ok:
        if not ok:
            return 1
        store = MarketStore(settings.data_dir)
        res = update_daily(store, _make_snapshot_source())
        print(json.dumps(res, ensure_ascii=False))
        return 0


def _cmd_poll_realtime(_args) -> int:
    from eagle_eye.config import get_settings
    from eagle_eye.core.data.realtime import poll_once
    from eagle_eye.core.data.store import MarketStore

    store = MarketStore(get_settings().data_dir)
    count = poll_once(store, _make_snapshot_source())
    print(json.dumps({"rows": count}))
    return 0


def _cmd_catch_up(_args) -> int:
    from eagle_eye.config import get_settings
    from eagle_eye.core.data.sources.baostock_source import BaoStockDailySource
    from eagle_eye.core.data.store import MarketStore
    from eagle_eye.scheduler import catch_up

    settings = get_settings()
    with _market_lock(settings) as ok:
        if not ok:
            return 1
        store = MarketStore(settings.data_dir)
        res = catch_up(store, BaoStockDailySource(), _make_snapshot_source())
        print(json.dumps(res, ensure_ascii=False))
        return 0


def _cmd_doctor(_args) -> int:
    from eagle_eye.config import get_settings
    from eagle_eye.core.data.doctor import run_doctor
    from eagle_eye.core.data.store import MarketStore

    settings = get_settings()
    store = MarketStore(settings.data_dir)
    results = run_doctor(store, settings)
    for item in results:
        print(f"{item.name:<18} {item.status:<4} {item.detail}")
    return 1 if any(item.status == "FAIL" for item in results) else 0


def _cmd_dump_openapi(args) -> int:
    from eagle_eye.app import create_app
    from eagle_eye.config import get_settings

    app = create_app(get_settings())
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(app.openapi(), ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="eagle-eye", description="eagle-eye A-share quant system")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init-db", help="initialize database and migrations")
    p.set_defaults(func=_cmd_init_db)

    p = sub.add_parser("create-admin", help="create an admin user")
    p.add_argument("--username")
    p.add_argument("--password")
    p.set_defaults(func=_cmd_create_admin)

    p = sub.add_parser("serve", help="run the API server")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(func=_cmd_serve)

    p = sub.add_parser("scheduler", help="run the scheduler process")
    p.set_defaults(func=_cmd_scheduler)

    p = sub.add_parser("backfill", help="backfill historical daily data")
    p.add_argument("--start", required=True)
    p.add_argument("--end")
    p.add_argument("--symbols", help="comma separated symbols")
    p.set_defaults(func=_cmd_backfill)

    p = sub.add_parser("update-daily", help="run the daily incremental update")
    p.set_defaults(func=_cmd_update_daily)

    p = sub.add_parser("poll-realtime", help="poll the realtime snapshot once")
    p.add_argument("--once", action="store_true")
    p.set_defaults(func=_cmd_poll_realtime)

    p = sub.add_parser("catch-up", help="fill missing trading days")
    p.set_defaults(func=_cmd_catch_up)

    p = sub.add_parser("doctor", help="run read-only data health checks")
    p.set_defaults(func=_cmd_doctor)

    p = sub.add_parser("dump-openapi", help="write the OpenAPI schema to a JSON file")
    p.add_argument("--out", required=True)
    p.set_defaults(func=_cmd_dump_openapi)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
