"""Request models: wishlist and alerts."""

from pydantic import BaseModel, Field, model_validator

from app.db.models.collection import Grading
from app.db.models.types import AlertKind, AlertOp, AlertScope


class WishIn(BaseModel):
    card_id: str
    variant: str | None = None
    grading: Grading | None = None      # None = raw; no cert (it is a want, not a slab)
    target_price: int | None = Field(default=None, gt=0, description="cents, base currency")
    note: str | None = None
    alert: bool = True                  # keep a "below target" alert rule while target_price is set

    @model_validator(mode="after")
    def _check(self):
        if self.grading:
            self.grading = self.grading.model_copy(update={"cert_number": None})
        return self


class WishPatch(BaseModel):
    target_price: int | None = Field(default=None, gt=0)
    note: str | None = None
    alert: bool | None = None


class AlertIn(BaseModel):
    scope: AlertScope
    item_id: str | None = None          # stack scope
    card_id: str | None = None          # card scope
    wish_id: str | None = None          # wish scope (a wishlist entry)
    op: AlertOp
    threshold: float = Field(gt=0, description="cents for above/below, percent for up_pct/down_pct")
    days: int | None = Field(default=None, ge=1, le=365)    # pct ops only
    kind: AlertKind = "any"
    include_estimated: bool = False
    enabled: bool = True

    @model_validator(mode="after")
    def _check(self):
        if self.scope == "stack" and not self.item_id:
            raise ValueError("stack alerts need item_id")
        if self.scope == "card" and not self.card_id:
            raise ValueError("card alerts need card_id")
        if self.scope == "wish" and not self.wish_id:
            raise ValueError("wish alerts need wish_id")
        if self.scope != "wish":
            self.wish_id = None
        if self.scope != "stack":
            self.item_id = None
        if self.scope != "card":
            self.card_id = None
        if self.op in ("above", "below"):
            if self.threshold != int(self.threshold):
                raise ValueError("price thresholds are whole cents")
            self.threshold, self.days = int(self.threshold), None
        else:
            if self.days is None:
                raise ValueError("percent alerts need days")
            if self.threshold > 1000:
                raise ValueError("percent threshold too large")
        return self


class AlertPatch(BaseModel):
    enabled: bool | None = None
    include_estimated: bool | None = None
    threshold: float | None = Field(default=None, gt=0)
    kind: AlertKind | None = None
