import unittest
from unittest.mock import MagicMock
from src.extract import PermanentAPIError, fetch_market_pages


def _make_response(status_code: int, json_data=None, headers=None, text: str = ""):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data if json_data is not None else []
    resp.headers = headers or {}
    resp.text = text
    return resp


class TestExtract(unittest.TestCase):
    def test_paginates_multiple_pages_and_stops_on_empty_page(self):
        mock_session = MagicMock()
        mock_session.headers = {}
        mock_session.get.side_effect = [
            _make_response(200, [{"id": "bitcoin"}, {"id": "ethereum"}]),
            _make_response(200, []),  # Empty page triggers early stop
        ]

        results = list(
            fetch_market_pages(
                base_url="https://example.test/markets",
                pages=5,
                per_page=2,
                session=mock_session,
                sleep_fn=lambda _: None,
            )
        )

        self.assertEqual([r["id"] for r in results], ["bitcoin", "ethereum"])
        self.assertEqual(mock_session.get.call_count, 2)

    def test_recovers_after_429_rate_limit(self):
        mock_session = MagicMock()
        mock_session.headers = {}
        mock_session.get.side_effect = [
            _make_response(429, headers={"Retry-After": "1"}),
            _make_response(200, [{"id": "solana"}]),
        ]
        sleeps: list[float] = []

        results = list(
            fetch_market_pages(
                base_url="https://example.test/markets",
                pages=1,
                per_page=1,
                session=mock_session,
                base_delay=0.1,
                sleep_fn=sleeps.append,
            )
        )

        self.assertEqual(results, [{"id": "solana"}])
        self.assertEqual(len(sleeps), 1)
        self.assertEqual(mock_session.get.call_count, 2)

    def test_fails_fast_on_401_unauthorized(self):
        mock_session = MagicMock()
        mock_session.headers = {}
        mock_session.get.return_value = _make_response(401, text="Unauthorized")
        sleeps: list[float] = []

        with self.assertRaises(PermanentAPIError):
            list(
                fetch_market_pages(
                    base_url="https://example.test/markets",
                    pages=1,
                    session=mock_session,
                    sleep_fn=sleeps.append,
                )
            )

        self.assertEqual(mock_session.get.call_count, 1)
        self.assertEqual(sleeps, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
