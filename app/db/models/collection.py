"""Request models: stacks, acquisition, grading, removal, ownership moves, sealed."""
import datetime as dt
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.db.models.types import (
    AcqType,
    Condition,
    Grader,
    Language,
    Ownership,
    Platform,
    SealedType,
)


class Grading(BaseModel):
    company: Grader
    grade: float = Field(ge=1, le=10)
    cert_number: str | None = Field(default=None, max_length=20)
    grader_name: str | None = Field(default=None, max_length=40, description="the grader's name when company is OTHER")
    report_url: str | None = Field(default=None, max_length=200, description="set by the server from the cert template")
    cert_info: dict | None = Field(default=None, description="grader's cert page snapshot, set by the server")

    @model_validator(mode="after")
    def _clean(self):
        name = (self.grader_name or "").strip()
        self.grader_name = name or None if self.company == "OTHER" else None
        if self.cert_number is not None:
            self.cert_number = self.cert_number.strip() or None
        return self


class Acquired(BaseModel):
    type: AcqType | None = None  # None = not set (treated as non-pulled)
    price: int | None = Field(default=None, ge=0, description="cents per copy; 0 or None = no cost recorded (excluded from P/L)")
    currency: str = "EUR"
    date: dt.date | None = None
    source: str | None = None  # where it was bought
    bundle_id: str | None = None  # set when the cost came from a bundle purchase (Step 18)


class AcquiredPatch(BaseModel):
    """Partial edit: only fields sent are applied (explicit null clears one)."""
    type: AcqType | None = None
    price: int | None = Field(default=None, ge=0, description="cents per copy")
    currency: str | None = None
    date: dt.date | None = None
    source: str | None = None

    @model_validator(mode="after")
    def _currency(self):
        if "currency" in self.model_fields_set and not self.currency:
            raise ValueError("currency cannot be cleared")
        return self


class BulkRemoveIn(BaseModel):
    """Take whole stacks out of the collection, one reason for all (history is kept in `collection_exits`).
    Sold carries no price here: a per-copy sale price belongs to the single-stack form."""
    ids: list[str] = Field(min_length=1, max_length=500)
    reason: Literal["sold", "gifted", "removed"] = "removed"
    note: str | None = Field(default=None, max_length=300)


class BulkIdsIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=500)


class BulkAcquiredIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=500)
    acquired: AcquiredPatch

    @model_validator(mode="after")
    def _some(self):
        if not self.acquired.model_fields_set:
            raise ValueError("nothing to change")
        return self


class CollectionIn(BaseModel):
    card_id: str
    variant: str | None = None  # None when the card has no distinct variants
    language: Language = "en"
    condition: Condition | None = None
    grading: Grading | None = None
    quantity: int = Field(default=1, ge=1)
    acquired: Acquired | None = None
    notes: str | None = None
    tags: list[str] = []
    ownership: Ownership = "selling"
    place_id: str | None = Field(default=None, description="Step 10B: put the added copies in this place")

    @model_validator(mode="after")
    def _check(self):
        if self.grading and self.condition:
            raise ValueError("graded items must not have a raw condition")
        if not self.grading and not self.condition:
            raise ValueError("raw items require a condition")
        if self.grading and self.grading.cert_number and self.quantity != 1:
            raise ValueError("a slab with a cert number has quantity 1")
        return self


class CopyConditionIn(BaseModel):
    condition: Condition


class CollectionPatch(BaseModel):
    quantity: int | None = Field(default=None, ge=1)
    acquired: AcquiredPatch | None = None
    notes: str | None = None
    tags: list[str] | None = None
    unit_price: int | None = Field(default=None, ge=0, description="cents per unit; only for Others (manual items)")


class OtherIn(BaseModel):
    """Step 10D: a manual item (sleeves, accessories, anything) with a price set by the user."""
    name: str = Field(min_length=1, max_length=120)
    unit_price: int | None = Field(default=None, ge=0, description="cents per unit; None = unpriced")
    quantity: int = Field(default=1, ge=1, le=100000)
    acquired: Acquired | None = None
    notes: str | None = None
    ownership: Ownership = "selling"
    place_id: str | None = None

    @model_validator(mode="after")
    def _name(self):
        self.name = " ".join(self.name.split())
        if not self.name:
            raise ValueError("name is required")
        return self


class RemoveIn(BaseModel):
    """Take copies out of a stack. Sold may carry the sale price per copy (cents), the platform and the
    fees / shipping paid for the whole sale (cents); gifted / removed need none."""
    model_config = ConfigDict(populate_by_name=True)
    quantity: int = Field(default=1, ge=1)
    reason: Literal["sold", "gifted", "removed", "opened"] = "removed"
    price: int | None = Field(default=None, ge=0, description="cents per copy, sold only")
    currency: str = "EUR"
    date: dt.date | None = None
    note: str | None = Field(default=None, max_length=300)
    platform: Platform | None = None
    fees: int | None = Field(default=None, ge=0, description="cents, whole sale, sold only")
    shipping_paid: int | None = Field(default=None, ge=0, description="cents, whole sale, sold only")
    copy_no: int | None = Field(default=None, ge=1, alias="copy", description="remove exactly this copy (then quantity must be 1); none = the top copies")
    copies: list[int] | None = Field(default=None, description="remove exactly these copy numbers (1-based, unique, within the stack; quantity, when sent, must equal their count)")

    @model_validator(mode="after")
    def _copies_match(self):
        if self.copies is not None and "quantity" in self.model_fields_set and self.quantity != len(self.copies):
            raise ValueError("quantity must equal the number of copies")
        return self


class OwnershipMove(BaseModel):
    id: str
    quantity: int | None = Field(default=None, ge=1, description="copies to move; missing = the whole stack")


class OwnershipMoveIn(BaseModel):
    """Move copies between Own and Selling (collection stacks, sealed and deck cards)."""
    moves: list[OwnershipMove] = Field(min_length=1, max_length=200)
    to: Ownership


class SealedIn(BaseModel):
    """Own a sealed product: the catalog entry (set + type + language + edition) is created once, then a normal stack."""
    set_id: str = Field(min_length=1, max_length=40, description="external id of a set in our sets list")
    type: SealedType
    language: Language = "en"
    edition: str | None = Field(default=None, max_length=80, description="variant / contents that set two products of one set+type apart: 'Eevee promo', 'Costco'...")
    quantity: int = Field(default=1, ge=1, le=10000)
    acquired: Acquired | None = None
    notes: str | None = None
    ownership: Ownership = "selling"
    place_id: str | None = None
    unit_price: int | None = Field(default=None, ge=0, description="cents per unit; only for games with no scraped price (MTG)")
