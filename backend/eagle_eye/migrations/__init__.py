import importlib
from collections.abc import Callable

from sqlalchemy.engine import Connection

_m0001 = importlib.import_module("eagle_eye.migrations.0001_initial")

MIGRATIONS: list[tuple[str, Callable[[Connection], None]]] = [
    ("0001_initial", _m0001.upgrade),
]
