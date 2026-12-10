# CoinGecko Market Snapshots ETL Pipeline (API to PostgreSQL)

An end-to-end, idempotent Python ETL pipeline that extracts paginated cryptocurrency market data from the CoinGecko REST API, validates and deduplicates records using pure functional transformations, and loads daily snapshots into PostgreSQL with full execution observability.

---

## Problem Statement

Data analysts and reporting dashboards need reliable daily historical snapshots of cryptocurrency prices, market capitalizations, and 24-hour trading volumes. Querying live public REST APIs directly from BI tools leads to rate-limit failures (`HTTP 429`), inconsistent point-in-time numbers, and duplicate rows whenever jobs are retried or backfilled. This pipeline decouples API ingestion from analytics by persisting validated, deduplicated daily snapshots into a relational PostgreSQL database.

---

## Architecture

```text
[CoinGecko REST API]
        │  HTTPS GET (requests.Session, timeout=(5, 20), 429/5xx exponential backoff + jitter)
        ▼
[src/extract.py]   ──► Lazy generator yielding raw JSON records page-by-page
        │
        ▼
[src/transform.py] ──► Pure functions: Decimal type casting, constraint validation,
        │              and in-batch deduplication by (coin_id, snapshot_date)
        ▼
[src/load.py]      ──► Context-managed PostgreSQL connection + atomic transaction:
                       • market_snapshots: batch UPSERT (ON CONFLICT DO UPDATE)
                       • etl_run_log: pipeline audit trail (RUNNING -> SUCCESS / FAILED)
```

---

## Technology Choices

* **Python 3 (`requests`, `psycopg2-binary`, `python-dotenv`):** Modular architecture separating HTTP extraction, pure data transformation, and database persistence.
* **PostgreSQL (Neon / Aiven):** Enforces data integrity at the storage layer via composite primary keys, `CHECK` constraints, `NUMERIC(18, 8)` exact decimal types, and atomic `ON CONFLICT DO UPDATE` upserts.
* **Python `unittest` & `unittest.mock`:** Zero-dependency test suite verifying API pagination, retry backoff behavior, data validation rules, and parameterized SQL batch execution.

---

## Repository Structure

```text
api-to-postgres-etl/
├── src/
│   ├── __init__.py
│   ├── config.py          # Typed frozen dataclass configuration loader from .env
│   ├── extract.py         # Paginated HTTP client with rate-limit & transient error retries
│   ├── transform.py       # Pure validation, Decimal normalization & deduplication logic
│   ├── load.py            # PostgreSQL DDL runner, batch UPSERT & run audit logging
│   └── pipeline.py        # CLI entrypoint (--pages, --per-page, --date)
├── sql/
│   └── schema.sql         # Idempotent DDL for market_snapshots and etl_run_log
├── tests/
│   ├── __init__.py
│   ├── test_extract.py    # Unit tests for pagination, 429 retry backoff & 401 fail-fast
│   ├── test_transform.py  # Unit tests for normalization, bad-row filtering & deduplication
│   └── test_load.py       # Unit tests for empty-batch guard & parameterized UPSERT SQL
├── .env.example           # Template of required environment variables
├── .gitignore             # Excludes .env, local database files, logs, and caches
├── requirements.txt       # Pinned minimum Python dependencies
└── README.md              # Project documentation
```

---

## Database Schema

### 1. `market_snapshots`
Stores daily cryptocurrency market snapshots at `(coin_id, snapshot_date)` grain:
* `coin_id VARCHAR(100) NOT NULL`
* `snapshot_date DATE NOT NULL`
* `symbol VARCHAR(20) NOT NULL`
* `name VARCHAR(150) NOT NULL`
* `current_price_usd NUMERIC(18, 8) NOT NULL CHECK (current_price_usd >= 0)`
* `market_cap_usd NUMERIC(24, 2)`
* `total_volume_24h_usd NUMERIC(24, 2)`
* `price_change_pct_24h NUMERIC(10, 4)`
* `ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()`
* **Primary Key:** `PRIMARY KEY (coin_id, snapshot_date)`

### 2. `etl_run_log`
Tracks every pipeline execution for operational observability:
* `run_id SERIAL PRIMARY KEY`
* `snapshot_date DATE NOT NULL`
* `started_at TIMESTAMPTZ NOT NULL`
* `finished_at TIMESTAMPTZ`
* `status VARCHAR(20) NOT NULL CHECK (status IN ('RUNNING', 'SUCCESS', 'FAILED'))`
* `records_extracted INT NOT NULL DEFAULT 0`
* `records_loaded INT NOT NULL DEFAULT 0`
* `error_message TEXT`

---

## Setup & Configuration

1. **Clone the repository and install dependencies:**
   ```bash
   git clone https://github.com/leodera/api-to-postgres-etl.git
   cd api-to-postgres-etl
   pip install -r requirements.txt
   ```

2. **Configure environment variables:**
   ```bash
   cp .env.example .env
   ```
   Open `.env` and set your PostgreSQL connection string (`NEON_POST` or `POSTGRES_URL`). Never commit `.env` to version control.

---

## Testing & Execution

### Run the Unit Test Suite
```bash
python -m unittest discover -s tests -v
```

### Run the ETL Pipeline
Fetch 2 pages of 50 coins each for a specific logical snapshot date:
```bash
python -m src.pipeline --pages 2 --per-page 50 --date 2026-12-10
```

### Sample Output
```text
2026-12-10 12:50:17,364 | INFO     | src.load | Verified database schema from schema.sql.
2026-12-10 12:50:18,103 | INFO     | src.extract | Fetching API page 1/1 (per_page=25)...
2026-12-10 12:50:19,592 | INFO     | src.transform | Transformed 25 valid unique snapshots (skipped=0 malformed records).
2026-12-10 12:50:20,529 | INFO     | src.load | Upserted 25 snapshot rows into market_snapshots.
2026-12-10 12:50:21,220 | INFO     | pipeline | Pipeline run_id=1 SUCCEEDED (extracted=25, loaded=25, snapshot_date=2026-12-10).
```

---

## Engineering Decisions & Trade-Offs

* **Exact `Decimal(str(val))` Casting over `float`:** Avoids IEEE 754 binary floating-point precision drift before inserting prices into PostgreSQL `NUMERIC(18, 8)`.
* **In-Batch Deduplication Prior to `ON CONFLICT DO UPDATE`:** PostgreSQL raises a `CardinalityViolation` error if a single multi-row `INSERT ... ON CONFLICT` statement contains duplicate keys within the same batch. Deduplicating by `(coin_id, snapshot_date)` in `src/transform.py` prevents batch failures.
* **Generator-Based Extraction:** Yields API records lazily one by one to maintain constant ($O(1)$) memory overhead during pagination.
* **Known Limitations:** CoinGecko's `/coins/markets` endpoint serves current market prices rather than historical point-in-time quotes; the `--date` flag assigns the logical snapshot partition date for scheduled daily runs.