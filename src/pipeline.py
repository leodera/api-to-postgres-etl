import argparse
from datetime import date, datetime, timezone
import logging
from src.config import load_config
from src.extract import fetch_market_pages
from src.load import (
    finish_run_log,
    initialize_schema,
    managed_pg_connection,
    start_run_log,
    upsert_market_snapshots,
)
from src.transform import transform_market_records


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )


def run_pipeline(pages: int, per_page: int, snapshot_date: date) -> None:
    logger = logging.getLogger("pipeline")
    cfg = load_config()

    with managed_pg_connection(cfg.database_url) as conn:
        initialize_schema(conn)
        run_id = start_run_log(conn, snapshot_date)
        extracted_count = 0
        loaded_count = 0

        try:
            raw_stream = fetch_market_pages(
                base_url=cfg.api_base_url,
                pages=pages,
                per_page=per_page,
                timeout=cfg.request_timeout,
                max_retries=cfg.max_retries,
            )
            raw_records = list(raw_stream)
            extracted_count = len(raw_records)

            clean_snapshots = transform_market_records(raw_records, snapshot_date=snapshot_date)
            loaded_count = upsert_market_snapshots(conn, clean_snapshots)

            finish_run_log(
                conn=conn,
                run_id=run_id,
                status="SUCCESS",
                records_extracted=extracted_count,
                records_loaded=loaded_count,
            )
            logger.info(
                "Pipeline run_id=%d SUCCEEDED (extracted=%d, loaded=%d, snapshot_date=%s).",
                run_id,
                extracted_count,
                loaded_count,
                snapshot_date,
            )
        except Exception as exc:
            logger.exception("Pipeline run_id=%d FAILED: %s", run_id, exc)
            finish_run_log(
                conn=conn,
                run_id=run_id,
                status="FAILED",
                records_extracted=extracted_count,
                records_loaded=loaded_count,
                error_message=str(exc)[:1000],
            )
            raise


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="CoinGecko API to PostgreSQL ETL Pipeline")
    parser.add_argument("--pages", type=int, default=2, help="Number of API pages to fetch")
    parser.add_argument("--per-page", type=int, default=50, help="Records per API page (max 250)")
    parser.add_argument(
        "--date",
        type=date.fromisoformat,
        default=datetime.now(timezone.utc).date(),
        help="Logical snapshot date in YYYY-MM-DD format (defaults to UTC today)",
    )
    return parser.parse_args()


if __name__ == "__main__":
    configure_logging()
    args = parse_args()
    run_pipeline(pages=args.pages, per_page=args.per_page, snapshot_date=args.date)
