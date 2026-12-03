"""Read a SQLite database's schema and turn it into text for the LLM prompt.

Besides the CREATE TABLE statements we add, per table, a few sample rows and
the distinct values of short text columns (e.g. dept_code = 'CSE', 'IT', ...).
This "schema enrichment" helps the LLM use the exact values stored in the data.
"""

import sqlite3

SAMPLE_ROWS = 3
MAX_DISTINCT = 12  # list distinct values only for low-cardinality text columns


def get_tables(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()
    return [r[0] for r in rows]


def describe_schema(conn: sqlite3.Connection) -> str:
    parts = []
    for table in get_tables(conn):
        ddl = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()[0]
        parts.append(ddl.strip() + ";")

        columns = [c[1] for c in conn.execute(f'PRAGMA table_info("{table}")')]
        text_cols = [c[1] for c in conn.execute(f'PRAGMA table_info("{table}")') if "CHAR" in c[2].upper()
                     or "TEXT" in c[2].upper()]

        hints = []
        for col in text_cols:
            values = conn.execute(
                f'SELECT DISTINCT "{col}" FROM "{table}" LIMIT {MAX_DISTINCT + 1}'
            ).fetchall()
            if len(values) <= MAX_DISTINCT:
                hints.append(f"--   {col}: " + ", ".join(repr(v[0]) for v in values))
        if hints:
            parts.append(f"-- Allowed values in {table}:\n" + "\n".join(hints))

        rows = conn.execute(f'SELECT * FROM "{table}" LIMIT {SAMPLE_ROWS}').fetchall()
        if rows:
            sample = "\n".join("--   " + " | ".join(str(v) for v in r) for r in rows)
            parts.append(f"-- Sample rows from {table} ({' | '.join(columns)}):\n{sample}")
        parts.append("")
    return "\n".join(parts).strip()
