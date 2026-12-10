from datetime import date
from decimal import Decimal
import unittest
from unittest.mock import MagicMock, patch
from src.load import upsert_market_snapshots
from src.transform import MarketSnapshot


class TestLoad(unittest.TestCase):
    def test_empty_snapshots_skips_database_execution(self):
        mock_conn = MagicMock()
        loaded = upsert_market_snapshots(mock_conn, [])
        self.assertEqual(loaded, 0)
        mock_conn.cursor.assert_not_called()

    @patch("src.load.execute_values")
    def test_upsert_executes_parameterized_batch_insert(self, mock_execute_values):
        mock_conn = MagicMock()
        snapshots = [
            MarketSnapshot(
                coin_id="bitcoin",
                snapshot_date=date(2026, 12, 10),
                symbol="BTC",
                name="Bitcoin",
                current_price_usd=Decimal("47876.00"),
                market_cap_usd=Decimal("940000000000.00"),
                total_volume_24h_usd=Decimal("25000000000.00"),
                price_change_pct_24h=Decimal("1.5000"),
            )
        ]

        loaded = upsert_market_snapshots(mock_conn, snapshots)

        self.assertEqual(loaded, 1)
        mock_execute_values.assert_called_once()
        sql_arg = mock_execute_values.call_args[0][1]
        self.assertIn("ON CONFLICT (coin_id, snapshot_date) DO UPDATE", sql_arg)


if __name__ == "__main__":
    unittest.main(verbosity=2)