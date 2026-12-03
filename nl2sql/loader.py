"""Turn uploaded files into a SQLite database the engine can query.

Supported:
- .db / .sqlite / .sqlite3 : used as-is (after checking it is a real SQLite file)
- .csv                     : becomes one table (named after the file)
- .xlsx                    : every sheet becomes a table

Several CSV/Excel files can be uploaded together; they go into one database
so questions can join them.
"""

import hashlib
import io
import re
import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd

SQLITE_HEADER = b"SQLite format 3\x00"
DB_EXTS = {".db", ".sqlite", ".sqlite3"}
TABLE_EXTS = {".csv", ".xlsx"}
SUPPORTED = sorted(e.lstrip(".") for e in DB_EXTS | TABLE_EXTS)


class UploadError(ValueError):
    pass


def safe_name(text: str) -> str:
    """'Student Marks 2025.csv' -> 'student_marks_2025' (valid, easy SQL names)."""
    name = re.sub(r"[^0-9a-zA-Z]+", "_", text).strip("_").lower()
    if not name:
        name = "data"
    if name[0].isdigit():
        name = "t_" + name
    return name


def _clean_columns(df: pd.DataFrame) -> pd.DataFrame:
    cols, seen = [], {}
    for c in df.columns:
        n = safe_name(str(c)) if str(c).strip() else "column"
        seen[n] = seen.get(n, 0) + 1
        cols.append(n if seen[n] == 1 else f"{n}_{seen[n]}")
    df = df.copy()
    df.columns = cols
    return df.dropna(how="all")


def read_tables(filename: str, data: bytes) -> dict[str, pd.DataFrame]:
    ext = Path(filename).suffix.lower()
    if ext == ".csv":
        try:
            df = pd.read_csv(io.BytesIO(data))
        except UnicodeDecodeError:
            df = pd.read_csv(io.BytesIO(data), encoding="latin-1")
        return {safe_name(Path(filename).stem): _clean_columns(df)}
    if ext == ".xlsx":
        sheets = pd.read_excel(io.BytesIO(data), sheet_name=None)
        stem = Path(filename).stem
        multi = len(sheets) > 1
        return {safe_name(f"{stem}_{s}" if multi else stem): _clean_columns(df)
                for s, df in sheets.items() if not df.empty}
    raise UploadError(f"Unsupported file type: {ext}")


def build_database(files: list[tuple[str, bytes]], dest_dir: Path) -> tuple[Path, list[str]]:
    """Save the uploaded files as one SQLite database. Returns (path, table names).

    The file name is a hash of the uploads, so uploading the same files again
    reuses the same database.
    """
    if not files:
        raise UploadError("No files uploaded.")
    dest_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(b"".join(name.encode() + data for name, data in files)).hexdigest()[:16]

    db_files = [(n, d) for n, d in files if Path(n).suffix.lower() in DB_EXTS]
    if db_files:
        if len(files) > 1:
            raise UploadError("Upload a single database file, or any number of CSV/Excel files - not both.")
        name, data = db_files[0]
        if not data.startswith(SQLITE_HEADER):
            raise UploadError(f"{name} is not a valid SQLite database file.")
        path = dest_dir / f"upload_{digest}.db"
        if not path.exists():
            path.write_bytes(data)
    else:
        path = dest_dir / f"upload_{digest}.db"
        if not path.exists():
            tables: dict[str, pd.DataFrame] = {}
            for name, data in files:
                for table, df in read_tables(name, data).items():
                    while table in tables:
                        table += "_2"
                    tables[table] = df
            if not tables:
                raise UploadError("The uploaded files contain no data.")
            tmp = path.with_suffix(".tmp")
            tmp.unlink(missing_ok=True)
            # closing(): "with sqlite3.connect()" alone commits but does NOT close the file,
            # and Windows cannot rename a file that is still open.
            with closing(sqlite3.connect(tmp)) as conn:
                for table, df in tables.items():
                    df.to_sql(table, conn, index=False)
                conn.commit()
            tmp.replace(path)

    with closing(sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)) as conn:
        names = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    if not names:
        raise UploadError("The database has no tables.")
    return path, names
