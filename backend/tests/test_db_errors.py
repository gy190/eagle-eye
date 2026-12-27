from eagle_eye import migrations
from eagle_eye.db import make_engine, run_migrations


def test_migrations_apply_once(tmp_path, monkeypatch):
    engine = make_engine(tmp_path / "t.db")
    applied = run_migrations(engine)
    assert applied == ["0001_initial"]
    assert run_migrations(engine) == []
    called = []
    monkeypatch.setattr(
        migrations,
        "MIGRATIONS",
        migrations.MIGRATIONS + [("0002_fake", lambda conn: called.append(1))],
    )
    assert run_migrations(engine) == ["0002_fake"]
    assert called == [1] and run_migrations(engine) == []
