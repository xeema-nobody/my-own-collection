import datetime as dt
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.providers.price import SCRAPED

Condition = Literal["NM", "EX", "LP", "MP", "HP", "DMG"]
Language = Literal["en", "ja", "es", "it", "fr", "de", "pt", "ko", "zh"]
Grader = Literal["PSA", "BGS", "CGC", "SGC", "ACE", "OTHER"]
Ownership = Literal["own", "selling"]   # second axis on every inventory row (Step 10A); missing = selling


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


AcqType = Literal["purchased", "pulled", "traded", "gift", "other"]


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


Platform = Literal["vinted", "cardmarket", "ebay", "marktplaats", "other"]
SaleStatus = Literal["none", "listed"]   # a copy is published (has a listing) or not; the old ready / reserved / withdrawn are gone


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


VINTED_CONDITIONS = ("New with tags", "New without tags", "Very good", "Good", "Satisfactory")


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


AlertScope = Literal["stack", "card", "total", "wish"]
AlertOp = Literal["above", "below", "up_pct", "down_pct"]
AlertKind = Literal["any", "sold", "market"]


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


class ScanSessionIn(BaseModel):
    mode: Literal["raw", "slab", "deck"] = "raw"


class DeckCardIn(BaseModel):
    """Copies of one print for the Deck cards inventory (no condition, grading or cost: deck-only cards)."""
    card_id: str
    variant: str | None = None
    language: Language = "en"
    quantity: int = Field(default=1, ge=1, le=999)
    notes: str | None = Field(default=None, max_length=300)
    ownership: Ownership = "selling"
    place_id: str | None = None


class DeckCardBulkIn(BaseModel):
    """'Add from set': many prints at once, validated as a whole before anything is written."""
    items: list[DeckCardIn] = Field(min_length=1, max_length=200)


class DeckCardPatch(BaseModel):
    quantity: int | None = Field(default=None, ge=1, le=999)
    notes: str | None = Field(default=None, max_length=300)


class OwnershipMove(BaseModel):
    id: str
    quantity: int | None = Field(default=None, ge=1, description="copies to move; missing = the whole stack")


class OwnershipMoveIn(BaseModel):
    """Move copies between Own and Selling (collection stacks, sealed and deck cards)."""
    moves: list[OwnershipMove] = Field(min_length=1, max_length=200)
    to: Ownership


class DeckMoveIn(BaseModel):
    """Move copies between Collection and Deck cards. `condition` is only used going back to the collection."""
    quantity: int = Field(default=1, ge=1)
    condition: Condition = "NM"


DeckLevel = Literal["beginner", "intermediate", "advanced"]
DeckPower = Literal["casual", "mid", "strong"]
ENERGY_TYPES = ("Grass", "Fire", "Water", "Lightning", "Psychic", "Fighting", "Darkness", "Metal", "Fairy", "Dragon")


class DeckIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    level: DeckLevel = "beginner"
    power: DeckPower = "casual"
    theme: str | None = Field(default=None, max_length=80)
    notes: str | None = Field(default=None, max_length=1000)


class DeckPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    level: DeckLevel | None = None
    power: DeckPower | None = None
    theme: str | None = Field(default=None, max_length=80)
    notes: str | None = Field(default=None, max_length=1000)
    allow_missing: bool | None = None
    energy: dict[str, int] | None = None
    random_eligible: bool | None = None


class DeckEntry(BaseModel):
    stack_id: str
    quantity: int = Field(ge=1, le=999)


class DeckCardsSet(BaseModel):
    """Replaces the deck's card list; every quantity is checked against the free copies of its stack."""
    cards: list[DeckEntry] = Field(max_length=200)


class MtgDeckIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    power: DeckPower = "mid"
    notes: str | None = Field(default=None, max_length=1000)


class MtgDeckPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    power: DeckPower | None = None
    notes: str | None = Field(default=None, max_length=1000)
    basic_fill: dict[str, int] | None = Field(default=None, description="free basic lands by name, e.g. {Island: 12}")


class MtgDeckCardsSet(BaseModel):
    """Replaces the Commander deck: owned stacks (each quantity checked against the free copies), which of them lead it, free basics."""
    cards: list[DeckEntry] = Field(max_length=300)
    commanders: list[str] = Field(default_factory=list, max_length=2)
    basic_fill: dict[str, int] = {}


class MtgProposeIn(BaseModel):
    commanders: list[str] = Field(min_length=1, max_length=2, description="deck card stack ids")
    power: DeckPower = "mid"
    count: int = Field(default=3, ge=1, le=3)
    seed: int = Field(default=0, ge=0, le=2**31, description="0 = plain ranking; another value = other cards, same theme (Regenerate)")
    singles: bool = Field(default=False, description="also draw from free raw Singles of the collection (not on a sale list)")


class MtgAccept(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    power: DeckPower = "mid"
    theme: str | None = Field(default=None, max_length=80)
    commanders: list[str] = Field(min_length=1, max_length=2)
    cards: list[DeckEntry] = Field(max_length=300)
    basic_fill: dict[str, int] = {}


class ProposeIn(BaseModel):
    """Ask for candidate decks from the free Deck cards. Nothing is stored."""
    theme: str | None = Field(default=None, max_length=80, description="energy type, Pokémon name or keyword; empty = best supplied type")
    level: DeckLevel = "beginner"
    power: DeckPower = "casual"
    count: int = Field(default=3, ge=1, le=4)
    seed: int = Field(default=0, ge=0, le=2**31, description="0 = plain ranking; another value gives other, repeatable decks (Regenerate)")
    special_energy: bool = Field(default=True, description="use owned Special Energy cards (8f D4)")


class ProposalAccept(BaseModel):
    """A candidate sent back by the client; validated against the free copies before the deck is created."""
    name: str = Field(min_length=1, max_length=80)
    level: DeckLevel = "beginner"
    power: DeckPower = "casual"
    theme: str | None = Field(default=None, max_length=80)
    energy: dict[str, int] = {}
    cards: list[DeckEntry] = Field(max_length=200)


class CandPlaytest(BaseModel):
    """Playtest of an unsaved proposal: the candidate is re-validated against the free copies on every call."""
    candidate: ProposalAccept
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)
    n: int = Field(default=1000, ge=10, le=20000)
    state: dict | None = None
    action: Literal["next_turn", "draw", "discard", "take_prize"] | None = None
    slot: int | None = Field(default=None, ge=0)


class PlaytestStart(BaseModel):
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1, description="omit for a random shuffle; the same seed repeats the game")


class PlaytestAct(BaseModel):
    """One playtest action on the client-held state (the server keeps no game)."""
    state: dict
    action: Literal["next_turn", "draw", "discard", "take_prize"]
    slot: int | None = Field(default=None, ge=0)


SealedType = Literal["booster_box", "booster_bundle", "etb", "booster_pack", "tin", "collection_box", "blister", "other",
                     "bundle", "commander_deck", "prerelease_kit"]   # the last three: MTG (services/sealed.GAME_TYPES)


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


ListingKind = Literal["single", "bundle", "mystery"]
VintedCondition = Literal["New with tags", "New without tags", "Very good", "Good", "Satisfactory"]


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


# ---- storage places (Step 10B) -------------------------------------------------

PlaceType = Literal["box", "binder", "ETB", "folder", "slab case", "other"]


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


# ---- mystery products (Step 10E) ------------------------------------------------------------------------------------

MysteryType = Literal["booster", "box"]
MysterySource = Literal["collection", "deck"]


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
