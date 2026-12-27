from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from eagle_eye.config import Settings

SessionLocal = sessionmaker(autoflush=False, expire_on_commit=False)


def make_engine(db_path: Path) -> Engine:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}, future=True
    )

    @event.listens_for(engine, "connect")
    def _set_pragmas(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=5000")
        cur.close()

    return engine


def run_migrations(engine: Engine) -> list[str]:
    from eagle_eye import migrations

    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS schema_migrations "
                "(version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
            )
        )
        applied = {row[0] for row in conn.execute(text("SELECT version FROM schema_migrations"))}
    newly: list[str] = []
    for version, upgrade in sorted(migrations.MIGRATIONS, key=lambda item: item[0]):
        if version in applied:
            continue
        with engine.begin() as conn:
            upgrade(conn)
            conn.execute(
                text(
                    "INSERT INTO schema_migrations (version, applied_at) VALUES (:v, datetime('now'))"
                ),
                {"v": version},
            )
        newly.append(version)
    return newly


def init_db(settings: Settings) -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    engine = make_engine(settings.db_path)
    run_migrations(engine)
    SessionLocal.configure(bind=engine)
    from eagle_eye.models import User
    from eagle_eye.security import hash_password

    with SessionLocal() as session:
        if session.query(User).count() == 0:
            session.add(
                User(
                    username=settings.admin_username,
                    password_hash=hash_password(settings.admin_password),
                    role="admin",
                )
            )
            session.commit()


def get_session() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
