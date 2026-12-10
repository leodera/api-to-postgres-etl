CREATE TABLE IF NOT EXISTS market_snapshots (
    coin_id VARCHAR(100) NOT NULL,
    snapshot_date DATE NOT NULL,
    symbol VARCHAR(20) NOT NULL,
    name VARCHAR(150) NOT NULL,
    current_price_usd NUMERIC(18, 8) NOT NULL CHECK (current_price_usd >= 0),
    market_cap_usd NUMERIC(24, 2),
    total_volume_24h_usd NUMERIC(24, 2),
    price_change_pct_24h NUMERIC(10, 4),
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (coin_id, snapshot_date)
);

CREATE TABLE IF NOT EXISTS etl_run_log (
    run_id SERIAL PRIMARY KEY,
    snapshot_date DATE NOT NULL,
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ,
    status VARCHAR(20) NOT NULL CHECK (status IN ('RUNNING', 'SUCCESS', 'FAILED')),
    records_extracted INT NOT NULL DEFAULT 0,
    records_loaded INT NOT NULL DEFAULT 0,
    error_message TEXT
);