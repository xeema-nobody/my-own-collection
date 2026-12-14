"""Request models: Pokémon and MTG decks, proposals, playtest, deck cards."""
from typing import Literal

from pydantic import BaseModel, Field

from app.db.models.types import Condition, DeckLevel, DeckPower, Language, Ownership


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


class DeckMoveIn(BaseModel):
    """Move copies between Collection and Deck cards. `condition` is only used going back to the collection."""
    quantity: int = Field(default=1, ge=1)
    condition: Condition = "NM"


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
