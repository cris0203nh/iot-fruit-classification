import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = (
    Path(os.environ["AGROSCAN_DATA_DIR"]).expanduser().resolve()
    if os.environ.get("AGROSCAN_DATA_DIR")
    else BASE_DIR / "data"
)

DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.getenv(
    "AGROSCAN_DATABASE_URL",
    f"sqlite:///{DATA_DIR / 'agroscan.db'}"
)

if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://", "postgresql+psycopg://", 1
    )

IS_SQLITE = DATABASE_URL.startswith("sqlite")

if IS_SQLITE:
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False}
    )

    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

else:
    engine = create_engine(
        DATABASE_URL,
        pool_pre_ping=True,
        pool_size=3,
        max_overflow=2,
        pool_recycle=300
    )

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False
)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    db.info["organization_required"] = True
    try:
        yield db
    finally:
        db.close()



def begin_serialized_write(db):
    connection = db.connection()
    dialect = connection.dialect.name

    if dialect == "sqlite":
        connection.exec_driver_sql("BEGIN IMMEDIATE")

    elif dialect == "postgresql":
        connection.exec_driver_sql(
            "SELECT pg_advisory_xact_lock(784512026)"
        )

    else:
        raise RuntimeError(
            f"Motor de base de datos no soportado: {dialect}"
        )
