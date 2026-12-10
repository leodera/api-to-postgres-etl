from datetime import date
from decimal import Decimal
import unittest
from src.transform import transform_market_records


class TestTransform(unittest.TestCase):
    def test_valid_records_are_normalized_and_typed(self):
        raw = [
            {
                "id": " Bitcoin ",
                "symbol": "btc",
                "name": "Bitcoin",
                "current_price": 47876.5,
                "market_cap": 940000000000,
                "total_volume": 25000000000,
                "price_change_percentage_24h": 2.35,
            }
        ]
        result = transform_market_records(raw, snapshot_date=date(2026, 12, 10))

        self.assertEqual(len(result), 1)
        snap = result[0]
        self.assertEqual(snap.coin_id, "bitcoin")
        self.assertEqual(snap.symbol, "BTC")
        self.assertEqual(snap.current_price_usd, Decimal("47876.5"))

    def test_skips_malformed_and_negative_price_records(self):
        raw = [
            {"id": "", "symbol": "x", "name": "Missing ID", "current_price": 10},
            {"id": "badcoin", "symbol": "bad", "name": "Bad", "current_price": -5.0},
            {"id": "nullcoin", "symbol": "nul", "name": "NullPrice", "current_price": None},
            {"id": "goodcoin", "symbol": "gd", "name": "Good", "current_price": 1.25},
        ]
        result = transform_market_records(raw, snapshot_date=date(2026, 12, 10))

        self.assertEqual([r.coin_id for r in result], ["goodcoin"])

    def test_deduplicates_same_coin_keeping_latest_entry(self):
        raw = [
            {"id": "ethereum", "symbol": "eth", "name": "Ethereum", "current_price": 1450.0},
            {"id": "ethereum", "symbol": "eth", "name": "Ethereum", "current_price": 1466.37},
        ]
        result = transform_market_records(raw, snapshot_date=date(2026, 12, 10))

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].current_price_usd, Decimal("1466.37"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
