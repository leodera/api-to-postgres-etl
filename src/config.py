from dataclasses import dataclass
import os
from dotenv import load_dotenv


@dataclass(frozen=True)
class PipelineConfig:
    database_url: str
    api_base_url: str
    request_timeout: tuple[int, int] = (5, 20)
    max_retries: int = 3


def load_config() -> PipelineConfig:
    load_dotenv()
    database_url = os.getenv("NEON_POST") or os.getenv("POSTGRES_URL")
    if not database_url:
        raise ValueError("Missing NEON_POST or POSTGRES_URL in environment / .env file.")

    api_base_url = os.getenv(
        "API_BASE_URL",
        "https://api.coingecko.com/api/v3/coins/markets",
    )
    return PipelineConfig(
        database_url=database_url.strip(),
        api_base_url=api_base_url.strip(),
    )