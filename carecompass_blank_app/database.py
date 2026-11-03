"""PostgreSQL connection and the one query your teammate needs to supply.

No tables are created, and nothing is written to the database by this module.
"""

import os

import psycopg


# TEAMMATE TODO: replace the empty string with a query for your ACTUAL schema.
# The query must accept one %s value (the specialist name) and return one count.
# Example ONLY, if your real table/column have these names:
# COUNT_SQL = "SELECT COUNT(*) FROM studies WHERE specialist = %s"
# Change the table/column names in the SQL text to match your own database.
# Keep %s unquoted. Values are supplied separately in get_record_count().
COUNT_SQL = ""


class DatabaseNotConfigured(RuntimeError):
    """DATABASE_URL has not been set."""


class QueryNotConfigured(RuntimeError):
    """The teammate has not filled in COUNT_SQL."""


class InvalidQueryResult(RuntimeError):
    """The configured count query returned an unexpected result."""


def is_configured() -> bool:
    return bool(os.environ.get("DATABASE_URL", "").strip())


def is_query_configured() -> bool:
    return bool(COUNT_SQL.strip())


def get_connection():
    """Create a connection; callers use `with` to close it after each request."""
    connection_url = os.environ.get("DATABASE_URL", "").strip()
    if not connection_url:
        raise DatabaseNotConfigured()
    return psycopg.connect(connection_url, connect_timeout=5)


def test_connection() -> None:
    """Check access to PostgreSQL without assuming any table names."""
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            if cursor.fetchone() != (1,):
                raise InvalidQueryResult()


def get_record_count(specialist: str) -> int:
    """Run the configured count query with the visitor's input as a parameter."""
    if not is_query_configured():
        raise QueryNotConfigured()

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(COUNT_SQL, (specialist,))
            row = cursor.fetchone()

    if row is None or len(row) != 1 or type(row[0]) is not int or row[0] < 0:
        raise InvalidQueryResult()
    return row[0]
