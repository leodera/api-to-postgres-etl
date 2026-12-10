from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
import logging
from typing import Iterable

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MarketSnapshot:
    coin_id: str
    snapshot_date: date
    symbol: str
    name: str
    current_price_usd: Decimal
    market_cap_usd: Decimal | None
    total_volume_24h_usd: Decimal | None
    price_change_pct_24h: Decimal | None


def _to_optional_decimal(value) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def transform_market_records(
    raw_records: Iterable[dict],
    snapshot_date: date,
) -> list[MarketSnapshot]:
    """
    Validates, normalizes, and deduplicates raw API market records by (coin_id, snapshot_date).
    Later records for the same coin_id overwrite earlier duplicates within the same batch.
    """
    deduped: dict[tuple[str, date], MarketSnapshot] = {}
    skipped = 0

    for idx, rec in enumerate(raw_records, start=1):
        coin_id = str(rec.get("id") or "").strip().lower()
        symbol = str(rec.get("symbol") or "").strip().upper()
        name = str(rec.get("name") or "").strip()

        if not coin_id or not symbol or not name:
            logger.warning("Skipping record #%d: missing required identifier (id/symbol/name).", idx)
            skipped += 1
            continue

        price = _to_optional_decimal(rec.get("current_price"))
        if price is None or price < Decimal("0"):
            logger.warning("Skipping coin_id=%s: invalid current_price=%r.", coin_id, rec.get("current_price"))
            skipped += 1
            continue

        snapshot = MarketSnapshot(
            coin_id=coin_id,
            snapshot_date=snapshot_date,
            symbol=symbol,
            name=name,
            current_price_usd=price,
            market_cap_usd=_to_optional_decimal(rec.get("market_cap")),
            total_volume_24h_usd=_to_optional_decimal(rec.get("total_volume")),
            price_change_pct_24h=_to_optional_decimal(rec.get("price_change_percentage_24h")),
        )
        deduped[(coin_id, snapshot_date)] = snapshot

    logger.info(
        "Transformed %d valid unique snapshots (skipped=%d malformed records).",
        len(deduped),
        skipped,
    )
    return list(deduped.values())
