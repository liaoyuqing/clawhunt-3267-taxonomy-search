from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_session
from app.schemas import DictRef, TagSearchItem, TagSearchResponse
from app.services.taxonomy_search import search_tags

router = APIRouter(prefix="/api/taxonomy", tags=["taxonomy"])


def _require_uuid(value: str | None, header: str) -> uuid.UUID:
    """Parse a tenant header; reject missing or malformed values with 422."""
    if value is None or value.strip() == "":
        raise HTTPException(status_code=422, detail=f"missing required header {header}")
    try:
        return uuid.UUID(value.strip())
    except (ValueError, AttributeError):
        raise HTTPException(status_code=422, detail=f"header {header} must be a UUID")


@router.get("/search", response_model=TagSearchResponse)
def taxonomy_search(
    q: str = Query(..., min_length=1, description="name / alias / pinyin / initials fragment"),
    dict_code: str | None = Query(None, alias="dict", description="dictionary code filter"),
    x_org_id: str | None = Header(None, alias="X-Org-Id"),
    x_site_id: str | None = Header(None, alias="X-Site-Id"),
    session: Session = Depends(get_session),
) -> TagSearchResponse:
    if q.strip() == "":
        raise HTTPException(status_code=422, detail="q must not be blank")
    org_id = _require_uuid(x_org_id, "X-Org-Id")
    site_id = _require_uuid(x_site_id, "X-Site-Id")
    result = search_tags(
        session,
        q=q,
        org_id=org_id,
        site_id=site_id,
        dict_code=dict_code,
        limit=settings.taxonomy_search_limit,
    )
    items = [
        TagSearchItem(
            id=hit.id,
            name=hit.name,
            tag_dict=DictRef(code=hit.dict_code, name=hit.dict_name),
            path=hit.path,
            matched_by=hit.matched_by,
        )
        for hit in result.items
    ]
    return TagSearchResponse(items=items, total=result.total, degraded=False)
