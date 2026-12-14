"""Request models: storage places."""
from typing import Literal

from pydantic import BaseModel, Field

from app.db.models.types import PlaceType


class PlaceIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    type: PlaceType = "box"
    parent_id: str | None = None
    note: str | None = Field(default=None, max_length=300)


class PlacePatch(BaseModel):
    """Only the fields sent change (`parent_id: null` moves the place to the top level)."""
    name: str | None = Field(default=None, min_length=1, max_length=80)
    type: PlaceType | None = None
    parent_id: str | None = None
    note: str | None = Field(default=None, max_length=300)


class PlaceMove(BaseModel):
    id: str
    quantity: int | None = Field(default=None, ge=1, description="copies to place; missing = the whole stack")
    from_place: str | None = Field(default=None, description="take only the copies sitting in this place")


class PlaceMoveIn(BaseModel):
    """Put copies of stacks in a place (`place_id` null = no place). Unplaced copies go first, then other places."""
    source: Literal["collection", "deck"] = "collection"
    moves: list[PlaceMove] = Field(min_length=1, max_length=200)
    place_id: str | None = None


class PlaceRuleIn(BaseModel):
    set_id: str = Field(min_length=1, max_length=60)
    place_id: str


class PlaceApplyIn(BaseModel):
    """Apply proposed placements: the listed `source:id` keys, or every proposal when `keys` is missing."""
    keys: list[str] | None = Field(default=None, max_length=2000)
