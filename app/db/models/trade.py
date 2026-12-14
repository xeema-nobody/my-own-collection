"""Request models: listings, reprice, publish queue, presets, manual sales, deck listings."""
import datetime as dt
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.db.models.types import (
    Condition,
    DeckLevel,
    Language,
    ListingKind,
    Platform,
    SaleStatus,
    VintedCondition,
)


class PullIn(BaseModel):
    """One card pulled from an opened product (always added as acquisition 'pulled', no cost)."""
    card_id: str
    variant: str | None = None
    language: Language = "en"
    condition: Condition = "NM"
    quantity: int = Field(default=1, ge=1, le=99)


class PullsIn(BaseModel):
    pulled: list[PullIn] = Field(min_length=1, max_length=200)


class OpenIn(BaseModel):
    """'I opened this': take `quantity` units of a sealed stack out, optionally register what came out."""
    quantity: int = Field(default=1, ge=1)
    date: dt.date | None = None
    note: str | None = Field(default=None, max_length=300)
    extras: str | None = Field(default=None, max_length=1000, description="non-card extras (code card, coin, sleeves...)")
    pulled: list[PullIn] = Field(default=[], max_length=200)


class Listing(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    platform: Platform
    asking_price: int = Field(ge=0, description="cents per copy")
    currency: str = "EUR"
    listed_at: dt.date | None = None
    url: str | None = Field(default=None, max_length=300, pattern=r"^https?://")  # rendered as a link: no javascript:
    notes: str | None = Field(default=None, max_length=300)
    shipping: int | None = Field(default=None, ge=0, description="cents assumed")
    needs_platform_update: bool = Field(default=False, description="price changed in the app (reprice), not yet on the platform")
    copy_no: int | None = Field(default=None, ge=1, alias="copy", description="which copy of the stack this listing is for; none = copy 1")


class RepriceConfirmIn(BaseModel):
    """The user's confirmation of a new asking price for one listing (app only, nothing is pushed to the platform)."""
    model_config = ConfigDict(populate_by_name=True)
    item_id: str = Field(max_length=40)
    platform: Platform
    asking_price: int = Field(ge=1, description="cents per copy")
    copy_no: int | None = Field(default=None, ge=1, alias="copy", description="which copy's listing; none = copy 1")


class StackSaleIn(BaseModel):
    """Sale state of one copy (`copy`) or of the whole stack. `listed` needs at least one listing; `none` clears the listings."""
    model_config = ConfigDict(populate_by_name=True)
    status: SaleStatus
    listings: list[Listing] = Field(default_factory=list, max_length=10)
    copy_no: int | None = Field(default=None, ge=1, alias="copy", description="set this copy only; none = the whole stack (listed: the copies named in the listings)")

    @model_validator(mode="after")
    def _check(self):
        if self.status == "listed" and not self.listings:
            raise ValueError("listed needs at least one listing")
        if self.status == "none":
            self.listings = []
        return self


class ListingPackIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=200)
    platform: Literal["vinted", "cardmarket"] = "vinted"
    strategy: Literal["market", "under", "floor"] = "market"
    pct: int = Field(default=5, ge=0, le=90, description="percent under market, strategy 'under' only")


class PublishItemIn(BaseModel):
    """One user-confirmed Vinted item (roadmap 6e). The confirmation in the app is the approval to publish it."""
    item_id: str = Field(max_length=40)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=5000)
    price: int = Field(gt=0, description="cents per copy")
    currency: str = "EUR"
    condition: Literal["New with tags", "New without tags", "Very good", "Good", "Satisfactory"]
    parcel: Literal["small", "medium", "large"]
    republish: bool = False        # with a stored Vinted link: delete the old item and publish anew instead of updating it


class PublishConfirmIn(BaseModel):
    items: list[PublishItemIn] = Field(min_length=1, max_length=50)


class PublishResultIn(BaseModel):
    """Reported by the Claude session after working one queue item."""
    state: Literal["published", "failed"]
    url: str | None = Field(default=None, max_length=300, pattern=r"^https?://")
    error: str | None = Field(default=None, max_length=500)


class PresetIn(BaseModel):
    """Saved filter set for a list page. `query` = the page's URL params (strings), checked against a whitelist."""
    name: str = Field(min_length=1, max_length=60)
    scope: Literal["collection", "wishlist"] = "collection"
    query: dict[str, str] = Field(default_factory=dict, max_length=30)


class SaleIn(BaseModel):
    variant: str | None = None
    grade_key: str = "raw"
    source: str = "manual"
    price: int = Field(ge=0, description="cents")
    currency: str = "EUR"
    sold_at: dt.date
    url: str | None = Field(default=None, pattern=r"^https?://")  # rendered as a link: no javascript:
    title: str | None = None


class DeckSaleSettings(BaseModel):
    """Price suggestion = max(sum of card values x factor, floor of the deck level). Floors in cents."""
    factor: float = Field(default=1.0, gt=0, le=20)
    floor_beginner: int = Field(default=500, ge=0, le=1_000_000)
    floor_intermediate: int = Field(default=1000, ge=0, le=1_000_000)
    floor_advanced: int = Field(default=2000, ge=0, le=1_000_000)


class DeckListingIn(BaseModel):
    kind: ListingKind = "single"
    deck_ids: list[str] = Field(default_factory=list, max_length=3, description="1 for single, 2-3 for bundle, none for mystery")
    level: DeckLevel | None = Field(default=None, description="mystery only: the level of the random deck")
    discount_pct: int = Field(default=10, ge=0, le=50, description="bundle discount")


class DeckListingPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, min_length=1, max_length=2000)
    price: int | None = Field(default=None, gt=0, description="cents")
    discount_pct: int | None = Field(default=None, ge=0, le=50)
    category: str | None = Field(default=None, min_length=1, max_length=80)
    parcel: Literal["small", "medium", "large"] | None = None
    condition: VintedCondition | None = None
    url: str | None = Field(default=None, max_length=300, pattern=r"^https?://")


class DeckSellIn(BaseModel):
    price: int = Field(gt=0, description="cents, what the buyer paid for the whole listing")
    currency: str = "EUR"
    fees: int | None = Field(default=None, ge=0)
    shipping_paid: int | None = Field(default=None, ge=0)
    date: dt.date | None = None
    platform: str = Field(default="vinted", max_length=30)
    deck_id: str | None = Field(default=None, description="mystery only: ship this eligible deck instead of a random draw")
    note: str | None = Field(default=None, max_length=300)
