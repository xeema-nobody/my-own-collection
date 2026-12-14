"""Request models: price fetch, matches, population fetch."""
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.providers.price import SCRAPED


class MatchIn(BaseModel):
    url: str


class CardFetchIn(BaseModel):
    sources: list[str] | None = None
    force: bool = False
    variant: str | None = Field(default=None, max_length=40, description="the print selected on the card page; the base print is the default")

    @model_validator(mode="after")
    def _sources(self):
        bad = set(self.sources or []) - set(SCRAPED)
        if bad:
            raise ValueError(f"not scraped sources: {sorted(bad)}")
        return self


class FetchIn(CardFetchIn):
    cards: list[str] | None = None
    sets: list[str] | None = None
    owned: bool = False
    missing: bool = False  # owned cards with a graded stack that has no graded price
    wishlist: bool = False
    # Bulk collection refresh: selects + orders owned cards (see price_fetch.resolve_bulk).
    mode: Literal["all", "never", "stale", "valuable", "stack"] | None = None
    stale_days: int = Field(7, ge=1, le=365)
    scope: Literal["collection", "wishlist", "both"] = "collection"  # which cards a bulk `mode` covers
    stack_id: str | None = None

    @model_validator(mode="after")
    def _target(self):
        if not (self.cards or self.sets or self.owned or self.missing or self.wishlist or self.mode):
            raise ValueError("give cards, sets, owned, missing, wishlist or mode")
        if self.mode == "stack" and not self.stack_id:
            raise ValueError("mode 'stack' needs stack_id")
        return self


class FetchControlIn(BaseModel):
    action: Literal["pause", "resume", "cancel"]


class PopFetchIn(BaseModel):
    grader: str
    scope: Literal["owned", "sets"] = "owned"
    set_ids: list[str] = []


class PopSetIn(BaseModel):
    grader: str
    set_id: str          # our set's external id
    url: str
