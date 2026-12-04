from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_session
from app.schemas import DictRef, TagSearchItem, TagSearchResponse
from app.services.taxonomy_search import search_tags

router = APIRouter(prefix="/api/taxonomy", tags=["taxonomy"])


@router.get("/search", response_model=TagSearchResponse)
def taxonomy_search(
    q: str = Query(..., min_length=1, description="name / alias / pinyin / initials fragment"),
    dict_code: str | None = Query(None, alias="dict", description="dictionary code filter"),
    session: Session = Depends(get_session),
) -> TagSearchResponse:
    if q.strip() == "":
        raise HTTPException(status_code=422, detail="q must not be blank")
    result = search_tags(
        session,
        q=q,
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