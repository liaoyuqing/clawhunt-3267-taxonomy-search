from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class DictRef(BaseModel):
    code: str
    name: str


class TagSearchItem(BaseModel):
    # ``dict`` is reserved naming for the API contract, exposed via alias so it
    # does not shadow BaseModel.dict.
    model_config = ConfigDict(populate_by_name=True)

    id: str
    name: str
    tag_dict: DictRef = Field(alias="dict")
    path: str
    matched_by: str


class TagSearchResponse(BaseModel):
    items: list[TagSearchItem] = Field(default_factory=list)
    total: int = 0
    degraded: bool = False