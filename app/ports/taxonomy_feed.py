"""Integration point for the dictionary/tag centre (another ticket).

The real dictionary tree and materialised path are owned by the taxonomy
centre ticket. Until it is available this Protocol describes the shape this
module consumes, and app/ports/local_seed.py provides a local implementation
used by tests and the demo. Swap the implementation in app/main.py when the
upstream service is ready; see README section "Integration points".
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class TaxonomyFeed(Protocol):
    def list_dicts(self) -> list[dict]:
        """Return [{code, name}] for every dictionary in scope."""

    def list_tags(self) -> list[dict]:
        """Return rows of the form

        {dict_code, name, aliases, parent_name, sort_order}.

        parent_name identifies the parent tag so the writer can materialise
        the path. Missing/unknown parent -> tag is created at the root.
        """