"""Request models: sell / buy several stacks as one bundle."""
import datetime as dt
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.db.models.types import Condition, Language, Ownership, Platform


class BundleItemIn(BaseModel):
    """One stack in a bundle. `weight` = cents per copy, overrides the default (listing / our value);
    `quantity` / `copy_no` pick the copies of a sale (default: the whole stack)."""
    model_config = ConfigDict(populate_by_name=True)
    id: str
    quantity: int | None = Field(default=None, ge=1)
    copy_no: int | None = Field(default=None, ge=1, alias="copy")
    copies: list[int] | None = Field(default=None, description="sale: the exact copy numbers sold (1-based); none = the published copies first")
    weight: int | None = Field(default=None, ge=0, description="cents per copy")


class BundleSaleIn(BaseModel):
    """Several stacks sold together for one price (`total` cents, whole bundle). Fees / shipping are for the
    whole bundle and are split with the same weights."""
    items: list[BundleItemIn] = Field(min_length=1, max_length=100)
    total: int = Field(ge=0)
    fees: int | None = Field(default=None, ge=0)
    shipping_paid: int | None = Field(default=None, ge=0)
    platform: Platform | None = "vinted"
    currency: str = "EUR"
    date: dt.date | None = None
    note: str | None = Field(default=None, max_length=300)


class BundleNewItemIn(BaseModel):
    """A card that is not in the collection yet, bought as part of a bundle purchase (Step 22). Raw singles only.
    `weight` = reference cents per copy, overrides our value. `key` = the client's row id (unique in the request)."""
    key: str | None = Field(default=None, max_length=40)
    card_id: str
    variant: str | None = None
    language: Language = "en"
    condition: Condition = "NM"
    quantity: int = Field(default=1, ge=1, le=99)
    weight: int | None = Field(default=None, ge=0, description="cents per copy")


class BundlePurchaseIn(BaseModel):
    """Several cards bought together for one price: `total` cents or `percent` of the reference (market) total, exactly
    one. `items` = stacks already owned (their cost is patched), `new_items` = cards to add (Step 22, side = `ownership`).
    Weight = reference price per copy."""
    items: list[BundleItemIn] = Field(default=[], max_length=100)
    new_items: list[BundleNewItemIn] = Field(default=[], max_length=100)
    total: int | None = Field(default=None, ge=0)
    percent: Decimal | None = Field(default=None, ge=0, le=1000)
    ownership: Ownership = "own"
    currency: str = "EUR"
    date: dt.date | None = None
    source: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _check(self):
        n = len(self.items) + len(self.new_items)
        if not 1 <= n <= 100:
            raise ValueError("a bundle needs 1 to 100 cards")
        if (self.total is None) == (self.percent is None):
            raise ValueError("give total or percent, exactly one")
        return self
