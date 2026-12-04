"""Local seed feed used while the taxonomy centre ticket is not delivered."""
from __future__ import annotations

from app.ports.taxonomy_feed import TaxonomyFeed


class LocalSeedFeed(TaxonomyFeed):
    def __init__(self) -> None:
        self._dicts = [
            {"code": "industry", "name": "产业方向"},
            {"code": "capability", "name": "能力标签"},
            {"code": "region", "name": "区域"},
        ]

    def list_dicts(self) -> list[dict]:
        return list(self._dicts)

    def list_tags(self) -> list[dict]:
        return []