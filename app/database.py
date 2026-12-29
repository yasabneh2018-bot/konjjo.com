import os
from sqlalchemy import BigInteger, create_engine, inspect
from sqlalchemy.orm import sessionmaker, DeclarativeBase

def normalize_database_url(url: str) -> str:
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url.removeprefix("postgres://")
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url.removeprefix("postgresql://")
    if url.startswith("postgresql+psycopg://") or url.startswith("sqlite:///"):
        return url
    raise ValueError("DATABASE_URL must use SQLite locally or PostgreSQL in production.")


DATABASE_URL = normalize_database_url(
    os.getenv("DATABASE_URL", "sqlite:///./meet_match.db")
)
if os.getenv("VERCEL") and not DATABASE_URL.startswith("postgresql+psycopg://"):
    raise ValueError("Vercel deployments require a persistent PostgreSQL DATABASE_URL.")

engine_options = {"future": True, "pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite:///"):
    engine_options["connect_args"] = {"check_same_thread": False}
else:
    engine_options.update(pool_size=1, max_overflow=0, pool_recycle=300)
engine = create_engine(DATABASE_URL, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

class Base(DeclarativeBase):
    pass


TELEGRAM_ID_COLUMNS = {
    "users": ("tg_id",),
    "likes": ("from_tg", "to_tg"),
    "passes": ("from_tg", "to_tg"),
    "matches": ("user_a", "user_b"),
    "payments": ("tg_id",),
    "messages": ("sender_tg", "receiver_tg"),
    "blocks": ("blocker_tg", "blocked_tg"),
    "reports": ("reporter_tg", "reported_tg"),
}


def widen_telegram_id_columns(connection):
    if connection.dialect.name != "postgresql":
        return
    inspector = inspect(connection)
    for table, columns in TELEGRAM_ID_COLUMNS.items():
        existing_columns = {
            column["name"]: column["type"]
            for column in inspector.get_columns(table)
        }
        for column in columns:
            column_type = existing_columns.get(column)
            if column_type is None or isinstance(column_type, BigInteger):
                continue
            connection.exec_driver_sql(
                f'ALTER TABLE "{table}" ALTER COLUMN "{column}" '
                f'TYPE BIGINT USING "{column}"::BIGINT'
            )


def init_db():
    from app import models  # noqa
    with engine.begin() as connection:
        if connection.dialect.name == "postgresql":
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(75231401)")
        Base.metadata.create_all(bind=connection)
        columns = {
            column["name"] for column in inspect(connection).get_columns("users")
        }
        added_column_types = {
            "premium_until": "TIMESTAMP" if connection.dialect.name == "postgresql" else "DATETIME",
            "occupation": "VARCHAR(80) DEFAULT ''",
            "interests": "TEXT DEFAULT ''",
            "telegram_username": "VARCHAR(32) DEFAULT ''",
            "phone_number": "VARCHAR(32) DEFAULT ''",
            "email": "VARCHAR(254)",
            "password_hash": "VARCHAR(255)",
            "nearby_latitude": "FLOAT",
            "nearby_longitude": "FLOAT",
        }
        for column, column_type in added_column_types.items():
            if column not in columns:
                connection.exec_driver_sql(
                    f"ALTER TABLE users ADD COLUMN {column} {column_type}"
                )
        widen_telegram_id_columns(connection)
        connection.exec_driver_sql("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users(email)")
