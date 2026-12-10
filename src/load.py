from contextlib import contextmanager
from datetime import date, datetime, timezone
import logging
from pathlib import Path
from typing import Iterator, Sequence
import psycopg2
from psycopg2.extensions import connection as PgConnection
from psycopg2.extras import execute_values
from src.transform import MarketSnapshot

logger = logging.getLogger(__name__)

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "sql" / "schema.sql"


@contextmanager
def managed_pg_connection(database_url: str) -> Iterator[PgConnection]:
    """Context manager guaranteeing clean connection closure on success or error."""
    conn = psycopg2.connect(database_url)
    try:
        yield conn
    finally:
        conn.close()


def initialize_schema(conn: PgConnection, schema_path: Path = SCHEMA_PATH) -> None:
    """Applies idempotent DDL (CREATE TABLE IF NOT EXISTS) from sql/schema.sql."""
    ddl = schema_path.read_text(encoding="utf-8")
    with conn:
        with conn.cursor() as cur:
            cur.execute(ddl)
    logger.info("Verified database schema from %s.", schema_path.name)


def start_run_log(conn: PgConnection, snapshot_date: date) -> int:
    """Inserts a RUNNING audit record into etl_run_log and returns its run_id."""
    with conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO etl_run_log (snapshot_date, started_at, status)
                VALUES (%s, %s, 'RUNNING')
                RETURNING run_id;
                """,
                (snapshot_date, datetime.now(timezone.utc)),
            )
            run_id = cur.fetchone()[0]
    return run_id


def finish_run_log(
    conn: PgConnection,
    run_id: int,
    status: str,
    records_extracted: int,
    records_loaded: int,
    error_message: str | None = None,
) -> None:
    """Updates etl_run_log with final status, counts, and timestamp."""
    with conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE etl_run_log
                SET finished_at = %s,
                    status = %s,
                    records_extracted = %s,
                    records_loaded = %s,
                    error_message = %s
                WHERE run_id = %s;
                """,
                (
                    datetime.now(timezone.utc),
                    status,
                    records_extracted,
                    records_loaded,
                    error_message,
                    run_id,
                ),
            )


def upsert_market_snapshots(conn: PgConnection, snapshots: Sequence[MarketSnapshot]) -> int:
    """
    Idempotently upserts MarketSnapshot rows into PostgreSQL in a single atomic transaction.
    Re-running for the same (coin_id, snapshot_date) updates prices rather than duplicating rows.
    """
    if not snapshots:
        logger.warning("No valid snapshots to load; skipping database upsert.")
        return 0

    rows = [
        (
            s.coin_id,
            s.snapshot_date,
            s.symbol,
            s.name,
            s.current_price_usd,
            s.market_cap_usd,
            s.total_volume_24h_usd,
            s.price_change_pct_24h,
        )
        for s in snapshots
    ]

    upsert_sql = """
        INSERT INTO market_snapshots (
            coin_id,
            snapshot_date,
            symbol,
            name,
            current_price_usd,
            market_cap_usd,
            total_volume_24h_usd,
            price_change_pct_24h
        )
        VALUES %s
        ON CONFLICT (coin_id, snapshot_date) DO UPDATE SET
            symbol = EXCLUDED.symbol,
            name = EXCLUDED.name,
            current_price_usd = EXCLUDED.current_price_usd,
            market_cap_usd = EXCLUDED.market_cap_usd,
            total_volume_24h_usd = EXCLUDED.total_volume_24h_usd,
            price_change_pct_24h = EXCLUDED.price_change_pct_24h,
            ingested_at = NOW();
    """

    with conn:
        with conn.cursor() as cur:
            execute_values(cur, upsert_sql, rows, page_size=250)

    logger.info("Upserted %d snapshot rows into market_snapshots.", len(rows))
    return len(rows)
