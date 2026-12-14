"""Picks the configured catalog provider (`CATALOG_PROVIDER`). TCGdex needs an index of our own sets/cards
because its ids differ from the pokemontcg.io ids every collection row is keyed on."""
from app.config import settings
from app.db.mongo import get_db
from app.providers.catalog.pokemontcg import PokemonTcgCatalog
from app.providers.catalog.scryfall import ScryfallCatalog
from app.providers.catalog.tcgdex import CatalogIndex, TcgdexCatalog, TcgdexJaCatalog


async def build_index(db) -> CatalogIndex:
    sets = {s["external_id"]: s async for s in db.sets.find({"tcg": "pokemon", "language": {"$ne": "ja"}}, {"external_id": 1, "name": 1, "total": 1})}
    numbers: dict[str, set[str]] = {}
    async for c in db.cards.find({"tcg": "pokemon", "language": {"$ne": "ja"}}, {"number": 1, "set.id": 1}):
        numbers.setdefault(c["set"]["id"], set()).add(c["number"])
    return CatalogIndex(sets=sets, numbers=numbers)


_scryfall: ScryfallCatalog | None = None


async def get_catalog(tcg: str = "pokemon"):
    """Catalog provider of a game. Pokémon follows `CATALOG_PROVIDER`; MTG is Scryfall (one shared instance, so the
    bulk file and its index are reused between refreshes, one-card price fetches and imports)."""
    if tcg == "mtg":
        global _scryfall
        _scryfall = _scryfall or ScryfallCatalog()
        return _scryfall
    if tcg != "pokemon":
        raise ValueError(f"no catalog provider for game {tcg!r}")
    name = settings.catalog_provider
    if name == "tcgdex":
        return TcgdexCatalog(await build_index(get_db()))
    if name == "pokemontcg":
        return PokemonTcgCatalog()
    raise ValueError(f"unknown CATALOG_PROVIDER {name!r} (pokemontcg | tcgdex)")


async def get_ja_catalog():
    """Japanese provider (always TCGdex /ja): knows which ja card numbers we hold."""
    from app.services.catalog.catalog_ja import ja_index
    return TcgdexJaCatalog(await ja_index(get_db()))
