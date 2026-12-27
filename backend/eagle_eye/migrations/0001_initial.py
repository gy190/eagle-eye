from sqlalchemy.engine import Connection

from eagle_eye.models import Base


def upgrade(conn: Connection) -> None:
    Base.metadata.create_all(conn)
