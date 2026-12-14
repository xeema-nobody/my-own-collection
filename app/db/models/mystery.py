"""Request models: mystery boxes."""
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.db.models.types import MysterySource, MysteryType, VintedCondition


class MysterySettings(BaseModel):
    """Share of the asking price the picked items should be worth (percent). Default 70-85."""
    ratio_min: int = Field(default=70, ge=1, le=100)
    ratio_max: int = Field(default=85, ge=1, le=100)

    @model_validator(mode="after")
    def _order(self):
        if self.ratio_min > self.ratio_max:
            raise ValueError("ratio_min must not exceed ratio_max")
        return self


class MysteryProposeIn(BaseModel):
    type: MysteryType
    price: int = Field(gt=0, le=100_000_000, description="cents, what the buyer pays")
    include_slabs: bool = False
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1, description="same seed = same picks; a new one is a reroll")
    ratio_min: int | None = Field(default=None, ge=1, le=100)
    ratio_max: int | None = Field(default=None, ge=1, le=100)


class MysteryPick(BaseModel):
    source: MysterySource
    stack_id: str = Field(max_length=40)
    quantity: int = Field(default=1, ge=1, le=100000)


class MysteryCreateIn(BaseModel):
    type: MysteryType
    price: int = Field(gt=0, le=100_000_000)
    include_slabs: bool = False
    picks: list[MysteryPick] = Field(min_length=1, max_length=500)


class MysteryItemsIn(BaseModel):
    picks: list[MysteryPick] = Field(min_length=1, max_length=500)


class MysteryPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, min_length=1, max_length=2000)
    price: int | None = Field(default=None, gt=0, le=100_000_000, description="cents")
    category: str | None = Field(default=None, min_length=1, max_length=80)
    parcel: Literal["small", "medium", "large"] | None = None
    condition: VintedCondition | None = None
    url: str | None = Field(default=None, max_length=300, pattern=r"^https?://")
