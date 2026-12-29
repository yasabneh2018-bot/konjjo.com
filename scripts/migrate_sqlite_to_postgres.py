import argparse
import os
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy import MetaData, create_engine, func, inspect, select, text


def migrate(sqlite_path: Path, uploads_dir: Path, target_url: str) -> None:
    if not sqlite_path.is_file():
        raise FileNotFoundError(f"SQLite backup does not exist: {sqlite_path}")
    if not target_url:
        raise ValueError("Set DATABASE_URL to the PostgreSQL migration target.")

    from app.database import Base, normalize_database_url
    from app import models  # noqa: F401

    target_url = normalize_database_url(target_url)
    if not target_url.startswith("postgresql+psycopg://"):
        raise ValueError("DATABASE_URL must point to PostgreSQL for this migration.")

    source_engine = create_engine(f"sqlite:///{sqlite_path.resolve().as_posix()}")
    target_engine = create_engine(target_url, pool_pre_ping=True)
    blob = None

    try:
        source_metadata = MetaData()
        source_metadata.reflect(bind=source_engine)
        source_tables = set(source_metadata.tables)
        if not source_tables:
            raise RuntimeError("SQLite backup contains no application tables.")
        model_tables = set(Base.metadata.tables)
        unknown_tables = source_tables - model_tables
        if unknown_tables:
            raise RuntimeError(
                "SQLite contains tables this migration does not know how to copy: "
                + ", ".join(sorted(unknown_tables))
            )

        target_tables = inspect(target_engine).get_table_names()
        if target_tables:
            raise RuntimeError(
                "PostgreSQL target is not empty; migration stopped without changing it."
            )

        with source_engine.connect() as source, target_engine.begin() as target:
            Base.metadata.create_all(bind=target)
            target_metadata = MetaData()
            target_metadata.reflect(bind=target)
            target_table_names = set(target_metadata.tables)

            for table in Base.metadata.sorted_tables:
                if table.name not in source_tables:
                    continue
                if table.name not in target_table_names:
                    raise RuntimeError(f"PostgreSQL table was not created: {table.name}")

                source_table = source_metadata.tables[table.name]
                target_table = target_metadata.tables[table.name]
                target_columns = set(target_table.c.keys())
                source_count = source.execute(
                    select(func.count()).select_from(source_table)
                ).scalar_one()
                source_rows = source.execute(select(source_table)).mappings()
                copied = 0

                while rows := source_rows.fetchmany(500):
                    batch = []
                    for row in rows:
                        extra_values = {
                            key: value
                            for key, value in row.items()
                            if key not in target_columns and value is not None
                        }
                        if extra_values:
                            raise RuntimeError(
                                f"Source table {table.name} has unmapped non-empty "
                                f"columns: {', '.join(sorted(extra_values))}"
                            )
                        values = {
                            key: value for key, value in row.items()
                            if key in target_columns
                        }
                        if table.name == "users":
                            photo_url = values.get("photo_url", "")
                            parsed_url = urlparse(photo_url or "")
                            if parsed_url.path.startswith("/uploads/"):
                                photo_path = uploads_dir / Path(parsed_url.path).name
                                if not photo_path.is_file():
                                    raise FileNotFoundError(
                                        f"Profile photo referenced by SQLite is missing: "
                                        f"{photo_path}"
                                    )
                                if blob is None:
                                    from vercel.blob import sync as blob_client

                                    blob = blob_client
                                extension = photo_path.suffix.lower()
                                content_types = {
                                    ".jpg": "image/jpeg",
                                    ".jpeg": "image/jpeg",
                                    ".png": "image/png",
                                    ".webp": "image/webp",
                                }
                                content_type = content_types.get(extension)
                                if not content_type:
                                    raise ValueError(
                                        f"Unsupported profile photo extension: {extension}"
                                    )
                                uploaded = blob.put_blob(
                                    f"migrated-profile-photos/{photo_path.name}",
                                    photo_path.read_bytes(),
                                    access="public",
                                    content_type=content_type,
                                    add_random_suffix=True,
                                )
                                values["photo_url"] = uploaded.url
                        batch.append(values)

                    target.execute(target_table.insert(), batch)
                    copied += len(batch)

                target_count = target.execute(
                    select(func.count()).select_from(target_table)
                ).scalar_one()
                if target_count != source_count:
                    raise RuntimeError(
                        f"Row-count mismatch for {table.name}: "
                        f"SQLite has {source_count}, PostgreSQL has {target_count}."
                    )
                print(f"Copied {copied} rows from {table.name}.")

                primary_keys = list(target_table.primary_key.columns)
                if (
                    len(primary_keys) == 1
                    and target.dialect.name == "postgresql"
                    and primary_keys[0].type.python_type is int
                ):
                    primary_key = primary_keys[0]
                    sequence = target.execute(
                        text("SELECT pg_get_serial_sequence(:table_name, :column_name)"),
                        {"table_name": table.name, "column_name": primary_key.name},
                    ).scalar_one()
                    if sequence:
                        max_id = target.execute(
                            select(func.max(target_table.c[primary_key.name]))
                        ).scalar_one()
                        target.execute(
                            text(
                                "SELECT setval(CAST(:sequence AS regclass), "
                                "COALESCE(:max_id, 1), :has_rows)"
                            ),
                            {
                                "sequence": sequence,
                                "max_id": max_id,
                                "has_rows": max_id is not None,
                            },
                        )

        print("Migration completed. Keep the SQLite backup until production is verified.")
    finally:
        source_engine.dispose()
        target_engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Copy a SQLite backup into an empty PostgreSQL database."
    )
    parser.add_argument("sqlite_backup", type=Path)
    parser.add_argument(
        "--uploads-dir",
        type=Path,
        default=Path(os.getenv("UPLOAD_DIR", "app/static/uploads")),
        help="Directory containing the existing local profile photos.",
    )
    args = parser.parse_args()
    target_url = os.getenv("DATABASE_URL", "")
    migrate(args.sqlite_backup, args.uploads_dir, target_url)


if __name__ == "__main__":
    main()
