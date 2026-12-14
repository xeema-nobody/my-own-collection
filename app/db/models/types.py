"""Literal aliases and small constants shared by the request models."""
from typing import Literal

Condition = Literal["NM", "EX", "LP", "MP", "HP", "DMG"]


Language = Literal["en", "ja", "es", "it", "fr", "de", "pt", "ko", "zh"]


Grader = Literal["PSA", "BGS", "CGC", "SGC", "ACE", "OTHER"]


Ownership = Literal["own", "selling"]   # second axis on every inventory row (Step 10A); missing = selling


AcqType = Literal["purchased", "pulled", "traded", "gift", "other"]


Platform = Literal["vinted", "cardmarket", "ebay", "marktplaats", "other"]


SaleStatus = Literal["none", "listed"]   # a copy is published (has a listing) or not; the old ready / reserved / withdrawn are gone


VINTED_CONDITIONS = ("New with tags", "New without tags", "Very good", "Good", "Satisfactory")


AlertScope = Literal["stack", "card", "total", "wish"]


AlertOp = Literal["above", "below", "up_pct", "down_pct"]


AlertKind = Literal["any", "sold", "market"]


DeckLevel = Literal["beginner", "intermediate", "advanced"]


DeckPower = Literal["casual", "mid", "strong"]


ENERGY_TYPES = ("Grass", "Fire", "Water", "Lightning", "Psychic", "Fighting", "Darkness", "Metal", "Fairy", "Dragon")


SealedType = Literal["booster_box", "booster_bundle", "etb", "booster_pack", "tin", "collection_box", "blister", "other",
                     "bundle", "commander_deck", "prerelease_kit"]   # the last three: MTG (services/sealed.GAME_TYPES)


ListingKind = Literal["single", "bundle", "mystery"]


VintedCondition = Literal["New with tags", "New without tags", "Very good", "Good", "Satisfactory"]


PlaceType = Literal["box", "binder", "ETB", "folder", "slab case", "other"]


MysteryType = Literal["booster", "box"]


MysterySource = Literal["collection", "deck"]
