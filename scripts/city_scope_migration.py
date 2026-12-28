"""Reversible SQLite city-scope migration. Always back up before modifying."""
import argparse
import hashlib
from pathlib import Path
import shutil
import sqlite3
from datetime import datetime, timezone

ROOT_DB = Path(__file__).resolve().parents[1] / "dev.db"
TABLES = ("localities", "infrastructure_projects", "infrastructure_notices",
          "patta_chitta_documents", "document_submissions", "scrape_runs")
MARKER = "city_scope_revision"


def indexes(db, table):
    return list(db.execute(f'PRAGMA index_list("{table}")'))


def columns(db, index):
    return [r[2] for r in db.execute(f'PRAGMA index_info("{index}")')]


def migrate(path: Path, direction: str):
    # mode=rw prevents accidentally creating a new database at a mistyped path.
    with sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True) as db:
        db.execute("PRAGMA foreign_keys=OFF")
        db.execute("BEGIN IMMEDIATE")
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not set(TABLES).issubset(tables):
            raise ValueError("Expected a fully migrated pre-C2 database.")
        applied = MARKER in tables
        if direction == "upgrade":
            if applied:
                return
            for table in TABLES:
                db.execute(f"""ALTER TABLE "{table}" ADD COLUMN city_id VARCHAR(64) NOT NULL DEFAULT 'madurai'""")
                db.execute(f'CREATE INDEX "ix_{table}_city_id" ON "{table}" (city_id)')
            for table in ("localities", "infrastructure_projects"):
                for _, name, unique, origin, *_ in indexes(db, table):
                    if unique and columns(db, name) == ["name"]:
                        if origin != "c":
                            raise ValueError(f"Inline name constraint on {table}; migration requires review.")
                        db.execute(f'DROP INDEX "{name}"')
                db.execute(f'CREATE UNIQUE INDEX "uq_{table}_city_name" ON "{table}" (city_id, name)')
            db.execute(f"CREATE TABLE {MARKER} (revision INTEGER NOT NULL)")
            db.execute(f"INSERT INTO {MARKER} VALUES (1)")
        elif direction == "downgrade":
            if not applied:
                return
            for table in TABLES:
                if db.execute(f'SELECT 1 FROM "{table}" WHERE city_id != ? LIMIT 1', ("madurai",)).fetchone():
                    raise ValueError("Rollback would lose another city\'s data. Export it first.")
            for table in ("localities", "infrastructure_projects"):
                if db.execute(f'SELECT name FROM "{table}" GROUP BY name HAVING count(*) > 1').fetchone():
                    raise ValueError(f"Duplicate names prevent rollback of {table}.")
                db.execute(f'DROP INDEX "uq_{table}_city_name"')
                db.execute(f'CREATE UNIQUE INDEX "ix_{table}_name" ON "{table}" (name)')
            for table in TABLES:
                db.execute(f'DROP INDEX "ix_{table}_city_id"')
                db.execute(f'ALTER TABLE "{table}" DROP COLUMN city_id')
            db.execute(f"DROP TABLE {MARKER}")
        else:
            raise ValueError("Unknown migration direction.")
        violations = list(db.execute("PRAGMA foreign_key_check"))
        if violations:
            raise ValueError("Foreign-key violations found; migration rolled back.")
        db.commit()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("direction", choices=("upgrade", "downgrade"))
    parser.add_argument("--allow-root", action="store_true", help="Explicitly authorize migrating the repository database.")
    args = parser.parse_args()
    path = args.database.resolve()
    if path == ROOT_DB.resolve() and not args.allow_root:
        parser.error("Root dev.db requires --allow-root. Stop the API and back up first.")
    if not path.is_file():
        parser.error("Database file does not exist.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup = path.with_name(path.name + "." + stamp + ".bak")
    shutil.copy2(path, backup)
    print("Backup:", backup, "SHA-256:", hashlib.sha256(backup.read_bytes()).hexdigest())
    migrate(path, args.direction)
    print(args.direction, "complete:", path)


if __name__ == "__main__":
    main()
