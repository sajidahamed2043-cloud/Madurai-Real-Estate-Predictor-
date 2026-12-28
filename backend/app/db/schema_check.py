"""Fail before serving requests when the city migration has not been applied."""
from sqlalchemy import inspect, text

MIGRATION_COMMAND = (
    r".\.venv\Scripts\python.exe scripts/city_scope_migration.py "
    r"--database .\dev.db upgrade --allow-root"
)


def check_city_schema(engine):
    inspector = inspect(engine)
    if not inspector.has_table("city_scope_revision"):
        raise RuntimeError(
            "City scope database migration required. Stop the API, back up the database, "
            "then run the migration. For the root database use "
            + MIGRATION_COMMAND
            + ". For a temporary or other database, pass its path with --database "
              "and omit --allow-root."
        )
    with engine.connect() as connection:
        revision = connection.execute(text("SELECT revision FROM city_scope_revision")).scalar_one_or_none()
    if revision != 1:
        raise RuntimeError("Unsupported city scope database revision. Restore the backup or review the migration.")
