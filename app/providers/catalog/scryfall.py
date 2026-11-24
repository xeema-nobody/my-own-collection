"""Scryfall catalog adapter (Magic: The Gathering). English only.

Cards come from the `default_cards` bulk file (one JSON object per line inside an array), downloaded once to a
cache file, indexed by byte offset per set and read back set by set: memory stays flat for ~100k printings, and no
per-card API call is made. Prices ride on the same file (usd / usd_foil / usd_etched -> tcgplayer per finish,
eur -> cardmarket, eur_foil -> cardmarket `foil`). Tokens, emblems, art cards, digital-only and non-English
printings are left out.
"""
import json
import logging
import tempfile
import time
import zlib
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncIterator

import httpx
from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_random_exponential

from app.config import settings
from app.providers.catalog.common import _date, _num_sort, norm

log = logging.getLogger(__name__)
UA = "my-own-collection/1.0 (personal collection manager)"
SKIP_SET_TYPES = {"token", "memorabilia"}
SKIP_LAYOUTS = {"token", "double_faced_token", "emblem", "art_series"}
SUPERTYPES = {"Basic", "Legendary", "Snow", "World", "Ongoing", "Tribal", "Host"}
PRIMARY = ("Land", "Creature", "Planeswalker", "Battle", "Instant", "Sorcery", "Artifact", "Enchantment")
COLORS = {"W": "White", "U": "Blue", "B": "Black", "R": "Red", "G": "Green"}
FINISH_VARIANT = {"nonfoil": "normal", "foil": "foil", "etched": "etched"}


def _retryable(e: BaseException) -> bool:
    if isinstance(e, httpx.HTTPStatusError):
        return e.response.status_code in (429, 500, 502, 503, 504)
    return isinstance(e, httpx.TransportError)


def wanted_set(s: dict) -> bool:
    return not s.get("digital") and s.get("set_type") not in SKIP_SET_TYPES


def map_set(s: dict) -> dict:
    code = s["code"]
    return {
        "_id": f"mtg:{code}", "tcg": "mtg", "external_id": code, "name": s["name"],
        "series": s.get("set_type"), "release_date": _date(s.get("released_at")),
        "printed_total": s.get("printed_size") or s.get("card_count"), "total": s.get("card_count"),
        "ptcgo_code": code.upper(), "logo_url": None, "symbol_url": s.get("icon_svg_uri"),
    }


def wanted_card(c: dict) -> bool:
    return (c.get("lang", "en") == "en" and not c.get("digital") and c.get("layout") not in SKIP_LAYOUTS
            and c.get("set_type") not in SKIP_SET_TYPES)


def _split_type_line(type_line: str) -> tuple[str | None, list[str]]:
    """'Legendary Artifact Creature — Elf Druid' -> ('Creature', ['Elf', 'Druid']) (front face only)."""
    front = (type_line or "").split("//")[0]
    main, _, sub = front.partition("—")
    kinds = [w for w in main.split() if w not in SUPERTYPES]
    primary = next((k for k in PRIMARY if k in kinds), kinds[0] if kinds else None)
    return primary, sub.split()


def _face_image(c: dict) -> dict:
    uris = c.get("image_uris") or ((c.get("card_faces") or [{}])[0].get("image_uris")) or {}
    return {k: v for k, v in (("small", uris.get("small")), ("large", uris.get("normal") or uris.get("large"))) if v}


def _prices_raw(c: dict, variants: list[str]) -> dict:
    p = c.get("prices") or {}
    usd = {"normal": p.get("usd"), "foil": p.get("usd_foil"), "etched": p.get("usd_etched")}
    tp = {v: {"market": float(usd[v])} for v in variants if usd.get(v)}
    cm: dict = {}
    if p.get("eur"):
        cm["prices"] = {"trendPrice": float(p["eur"]), "averageSellPrice": float(p["eur"])}
    if p.get("eur_foil"):
        cm["variants"] = {"foil": {"trendPrice": float(p["eur_foil"])}}
    buy = c.get("purchase_uris") or {}
    return {"tcgplayer": {"prices": tp, "url": buy.get("tcgplayer")} if tp else {},
            "cardmarket": {**cm, "url": buy.get("cardmarket")} if cm else {}}


def map_card(c: dict, card_id: str | None = None) -> dict:
    code, number = c["set"], c["collector_number"]
    faces = c.get("card_faces") or []
    front = faces[0] if faces else c
    primary, subtypes = _split_type_line(c.get("type_line", ""))
    colors = [COLORS[x] for x in (c.get("colors") or (front.get("colors") or [])) if x in COLORS]
    oracle = "\n".join(filter(None, [f.get("oracle_text") for f in faces])) if faces else (c.get("oracle_text") or "")
    variants = [FINISH_VARIANT[f] for f in c.get("finishes") or [] if f in FINISH_VARIANT] or ["normal"]
    buy = c.get("purchase_uris") or {}
    doc = {
        "_id": card_id or f"mtg:{code}-{number}", "tcg": "mtg", "external_id": card_id[4:] if card_id else f"{code}-{number}",
        "scryfall_id": c.get("id"),
        "name": c["name"], "name_norm": norm(c["name"]), "number": number, "number_sort": _num_sort(number),
        "supertype": primary, "subtypes": subtypes, "types": colors or ["Colorless"],
        "hp": None, "rarity": (c.get("rarity") or "").capitalize() or None, "artist": c.get("artist"),
        "flavor_text": c.get("flavor_text") or front.get("flavor_text"), "rules_text": [oracle] if oracle else [],
        "effect_text": oracle or None,
        # MTG deck data (Step 9d): colour identity, mana cost, type line, face list.
        "type_line": c.get("type_line"), "mana_cost": c.get("mana_cost") or front.get("mana_cost"), "cmc": c.get("cmc"),
        "color_identity": c.get("color_identity") or [], "keywords": c.get("keywords") or [],
        "oracle_text": oracle, "layout": c.get("layout"), "legalities": None,
        "faces": [{"name": f.get("name"), "type_line": f.get("type_line"), "oracle_text": f.get("oracle_text"),
                   "mana_cost": f.get("mana_cost"),
                   "image": (f.get("image_uris") or {}).get("normal")} for f in faces],
        "set": {"id": code, "name": c.get("set_name"), "series": c.get("set_type"),
                "release_date": _date(c.get("released_at")), "printed_total": None, "total": None,
                "ptcgo_code": code.upper(), "logo_url": None, "symbol_url": None},
        "images": _face_image(c), "variants": variants, "language": "en",
        "external_ids": {"tcgplayer_url": buy.get("tcgplayer"), "cardmarket_url": buy.get("cardmarket")},
        "updated_at": datetime.now(timezone.utc),
    }
    doc["search_text"] = norm(" ".join(filter(None, [
        c["name"], c.get("set_name"), code, number, " ".join(doc["types"]), " ".join(subtypes), primary,
        doc["rarity"], oracle,
    ])))
    doc["_prices_raw"] = _prices_raw(c, variants)  # consumed by pricing, not stored on the card
    doc["_sources"] = ("tcgplayer", "cardmarket")
    return doc


class ScryfallCatalog:
    tcg = "mtg"

    def __init__(self, client: httpx.AsyncClient | None = None, cache_dir: Path | str | None = None,
                 max_age: float = 6 * 3600):
        self._client = client or httpx.AsyncClient(
            base_url=settings.scryfall_base_url, headers={"User-Agent": UA, "Accept": "application/json"},
            timeout=httpx.Timeout(120, connect=20), follow_redirects=True)
        self._dir = Path(cache_dir) if cache_dir else Path(tempfile.gettempdir())
        self._max_age = max_age   # seconds a downloaded bulk file (and its index) is reused; Scryfall rebuilds it daily
        self._loaded_at = 0.0
        self._file: Path | None = None
        self._index: dict[str, list[tuple[str, int]]] | None = None  # set code -> [(scryfall id, byte offset)]
        self._canonical: set[str] = set()                            # scryfall ids that keep the plain card id

    async def _get(self, url: str):
        async for attempt in AsyncRetrying(retry=retry_if_exception(_retryable), stop=stop_after_attempt(4),
                                           wait=wait_random_exponential(multiplier=1, max=20), reraise=True):
            with attempt:
                r = await self._client.get(url)
                r.raise_for_status()
                return r

    async def list_sets(self) -> list[dict]:
        data = (await self._get("/sets")).json()["data"]
        return [map_set(s) for s in data if wanted_set(s)]

    async def _load(self) -> None:
        if self._index is not None and time.time() - self._loaded_at < self._max_age:
            return
        path = self._dir / "scryfall_default_cards.json"
        if not (path.exists() and time.time() - path.stat().st_mtime < self._max_age):
            listing = (await self._get("/bulk-data")).json()["data"]
            entry = next(b for b in listing if b["type"] == "default_cards")
            # Scryfall now serves gzipped JSONL (`jsonl_download_uri`); the older JSON array (`download_uri`) is still read
            uri = entry.get("jsonl_download_uri") or entry["download_uri"]
            part = path.with_suffix(".part")
            # stream to disk (the file is hundreds of MB), never into memory; swap in only when complete
            gz = None
            async with self._client.stream("GET", uri) as r:
                r.raise_for_status()
                with part.open("wb") as fh:
                    first = True
                    async for chunk in r.aiter_bytes(1 << 20):   # httpx already undoes a Content-Encoding; a .gz file itself is detected by its magic bytes
                        if first and chunk[:2] == b"\x1f\x8b":
                            gz = zlib.decompressobj(16 + zlib.MAX_WBITS)
                        first = False
                        fh.write(gz.decompress(chunk) if gz else chunk)
                    if gz:
                        fh.write(gz.flush())
            part.replace(path)
        index: dict[str, list[tuple[str, int]]] = defaultdict(list)
        keys: dict[str, list[str]] = defaultdict(list)
        with path.open("rb") as fh:
            off = 0
            for line in fh:
                start, off = off, off + len(line)
                c = _parse_line(line)
                if c is None or not wanted_card(c):
                    continue
                index[c["set"]].append((c["id"], start))
                keys[f"{c['set']}-{c['collector_number']}"].append(c["id"])
        self._canonical = {min(ids) for ids in keys.values()}
        self._file, self._index, self._loaded_at = path, dict(index), time.time()

    async def iter_cards(self, set_id: str | None = None, only: set[str] | None = None) -> AsyncIterator[dict]:
        await self._load()
        sets = [set_id] if set_id else list(self._index)
        with self._file.open("rb") as fh:
            for sid in sets:
                for scry_id, off in self._index.get(sid, []):
                    fh.seek(off)
                    c = _parse_line(fh.readline())
                    plain = f"mtg:{c['set']}-{c['collector_number']}"
                    card_id = plain if scry_id in self._canonical else f"{plain}-{scry_id[:8]}"
                    if only and card_id not in only:
                        continue
                    yield map_card(c, card_id)


def _parse_line(line: bytes) -> dict | None:
    s = line.strip().rstrip(b",")
    if not s.startswith(b"{"):
        return None  # "[" / "]"
    return json.loads(s)
