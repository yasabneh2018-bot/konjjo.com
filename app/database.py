import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./meet_match.db")
if not DATABASE_URL.startswith("sqlite:///"):
    raise ValueError("This application supports SQLite only. Set DATABASE_URL to a sqlite:/// URL.")
connect_args = {"check_same_thread": False}
engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

class Base(DeclarativeBase):
    pass

def init_db():
    from app import models  # noqa
    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        columns = {
            row[1] for row in connection.exec_driver_sql("PRAGMA table_info(users)").fetchall()
        }
        if "premium_until" not in columns:
            connection.exec_driver_sql("ALTER TABLE users ADD COLUMN premium_until DATETIME")
        if "occupation" not in columns:
            connection.exec_driver_sql("ALTER TABLE users ADD COLUMN occupation VARCHAR(80) DEFAULT ''")
        if "interests" not in columns:
            connection.exec_driver_sql("ALTER TABLE users ADD COLUMN interests TEXT DEFAULT ''")
        if "telegram_username" not in columns:
            connection.exec_driver_sql("ALTER TABLE users ADD COLUMN telegram_username VARCHAR(32) DEFAULT ''")
        if "phone_number" not in columns:
            connection.exec_driver_sql("ALTER TABLE users ADD COLUMN phone_number VARCHAR(32) DEFAULT ''")
        if "email" not in columns:
            connection.exec_driver_sql("ALTER TABLE users ADD COLUMN email VARCHAR(254)")
        connection.exec_driver_sql("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users(email)")
        if "password_hash" not in columns:
            connection.exec_driver_sql("ALTER TABLE users ADD COLUMN password_hash VARCHAR(255)")
        if "nearby_latitude" not in columns:
            connection.exec_driver_sql("ALTER TABLE users ADD COLUMN nearby_latitude FLOAT")
        if "nearby_longitude" not in columns:
            connection.exec_driver_sql("ALTER TABLE users ADD COLUMN nearby_longitude FLOAT")
