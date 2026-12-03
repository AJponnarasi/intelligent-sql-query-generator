"""Safety checks: only a single read-only SELECT query may reach the database.

This is the first layer of protection. The second layer is that the database
is opened in read-only mode (see engine.py), so even a query that slipped
past these checks could not change any data.
"""

import re

import sqlparse

FORBIDDEN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|ATTACH|DETACH|PRAGMA|VACUUM|REINDEX|GRANT|REVOKE)\b",
    re.IGNORECASE,
)
STRING_LITERAL = re.compile(r"'(?:[^']|'')*'")


class InvalidQueryError(ValueError):
    """The reply is not a usable query (empty, not SQL, several statements). Self-correction may fix it."""


class UnsafeQueryError(InvalidQueryError):
    """The query tries to change data or the database. Never run, never 'fixed'."""


WRITE_TYPES = {"INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "REPLACE", "MERGE"}


def clean_sql(text: str) -> str:
    """Strip markdown code fences and whitespace the LLM may add around the SQL."""
    text = text.strip()
    fence = re.search(r"```(?:sql|sqlite)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1)
    return text.strip().rstrip(";").strip()


def validate_sql(sql: str) -> str:
    """Return the SQL if it is safe to run.

    Raises UnsafeQueryError for anything that could change data, and
    InvalidQueryError for replies that are simply not a single SELECT query.
    """
    if not sql:
        raise InvalidQueryError("The model returned an empty query.")

    # Ignore words inside string literals, e.g. WHERE note = 'Delete later'
    without_strings = STRING_LITERAL.sub("''", sql)
    statements = [s for s in sqlparse.split(sql) if s.strip().rstrip(";").strip()]
    types = {sqlparse.parse(s)[0].get_type() for s in statements}

    if types & WRITE_TYPES:
        raise UnsafeQueryError(f"{', '.join(sorted(types & WRITE_TYPES))} statements are not allowed.")
    match = FORBIDDEN.search(without_strings)
    if match:
        raise UnsafeQueryError(f"Keyword '{match.group(1).upper()}' is not allowed.")
    if len(statements) != 1:
        raise InvalidQueryError("Only one SQL statement is allowed at a time.")
    if types != {"SELECT"}:
        raise InvalidQueryError("The reply is not a SELECT query. Return only the SQL query.")
    return sql
