from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str
    redis_url: str | None
    taxonomy_search_limit: int

    @staticmethod
    def load() -> "Settings":
        return Settings(
            database_url=os.environ.get(
                "DATABASE_URL",
                "postgresql+psycopg://postgres:postgres@db-host:5432/taxonomy",
            ),
            redis_url=os.environ.get("REDIS_URL"),
            taxonomy_search_limit=int(os.environ.get("TAXONOMY_SEARCH_LIMIT", "20")),
        )


settings = Settings.load()