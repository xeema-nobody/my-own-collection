"""Phone scanning: read a card name from a photo, list every plausible version, add the chosen one.

Never auto-adds: `identify` only proposes cards, `add_scanned` runs when the user taps one."""
import asyncio
import dataclasses
import difflib
import logging
import re
import time
from datetime import datetime, timedelta, timezone

from bson import ObjectId

from app.game import current, gf, stamp
from app.api.deps import clean
from app.db.models import CollectionIn, DeckCardIn
from app.providers.catalog.common import norm
from app.providers.ocr import CardFields, ImageError, OcrLine, OcrUnavailable
from app.providers.ocr.slabfields import cert_sure
from app.services import artmatch
from app.services import collection as collection_svc
from app.services import deck_cards as deck_svc
from app.services import copies, placement, reservation
from app.services import origins as og
from app.services import slab as slab_svc
from app.services import valuation_cache
from app.services.search import build_query, exclude_sealed, find_page

log = logging.getLogger(__name__)
MAX_CARDS = 40
POOL = 400  # prints scored before the best MAX_CARDS are returned
NUMBER_ONLY_MAX = 12  # prints offered when only number + printed total were read
NAME_TTL_S = 600
CLOSE_CUTOFF = 0.75
EVOLVES = re.compile(r"volve|elves|\bfrom\b")  # tolerant of a half-read "Evolves from"
NAME_WINDOW = 4  # longest run of words tried as a name
MTG_NAME_WINDOW = 7  # Magic names run longer ("Jace, Vryn's Prodigy", "Elbrus, the Binding Blade")
# Words printed beside the name that are not part of it.
NOISE = {"basic", "stage", "hp", "evolves", "from", "lv", "tera", "restored", "ability", "pokemon"}
# Sets with 1st Edition (and for base1 Shadowless) prints the catalog does not list as separate cards.
EDITION_SETS = {
    "base1": "1st Edition / Shadowless / Unlimited", "base2": "1st Edition / Unlimited",
    "base3": "1st Edition / Unlimited", "base5": "1st Edition / Unlimited", "gym1": "1st Edition / Unlimited",
    "gym2": "1st Edition / Unlimited", "neo1": "1st Edition / Unlimited", "neo2": "1st Edition / Unlimited",
    "neo3": "1st Edition / Unlimited", "neo4": "1st Edition / Unlimited",
}

_names: dict[str, tuple[float, list[str]]] = {}   # per game
_faces: dict[str, dict[str, list[str]]] = {}      # Magic: name / face key -> the catalog names (name_norm) it reads as


def squash(s: str) -> str:
    """Letters, digits and single spaces only: Magic names carry commas, apostrophes (straight in the catalog, often
    lost or curly in a photo read) and hyphens that the reader gets wrong, so both sides are compared without them."""
    return " ".join(re.sub(r"[^a-z0-9 ]", "", s).split())


async def card_names(db) -> list[str]:
    """Distinct normalised card names (cached; the catalog changes at most weekly). For Magic the keys are squashed
    and every face of a double-faced card ("A // B") is a key of its own (the photo shows one face)."""
    g = current()
    hit = _names.get(g)
    if hit is None or time.monotonic() - hit[0] > NAME_TTL_S:
        raw = sorted(await db.cards.distinct("name_norm", {"tcg": g, "language": {"$ne": "ja"}}))
        if g == "mtg":
            idx: dict[str, list[str]] = {}
            for n in raw:
                for part in n.split(" // "):
                    k = squash(part)
                    if k and n not in idx.setdefault(k, []):
                        idx[k].append(n)
            _faces[g] = idx
            raw = sorted(idx)
        hit = _names[g] = (time.monotonic(), raw)
    return hit[1]


def full_names(keys: list[tuple[str, float]]) -> list[tuple[str, float]]:
    """Matched name keys as catalog names (Magic: a face key brings its whole card; Pokémon keys are the names)."""
    idx = _faces.get(current())
    if current() != "mtg" or idx is None:
        return keys
    out: list[tuple[str, float]] = []
    for k, sc in keys:
        out += [(n, sc) for n in idx.get(k, [k]) if n not in {o for o, _ in out}]
    return out


def reset_names_cache() -> None:
    _names.clear()
    _faces.clear()


def _kw(game: str) -> dict:
    """Extra argument for a reader call: only a game with its own layout names itself, so a reader written before
    Magic (and the tests' fakes) keeps its one-argument call."""
    return {} if game == "pokemon" else {"game": game}


def windows(lines: list[OcrLine], game: str | None = None) -> list[tuple[str, float]]:
    """Candidate name strings with the confidence of their line, longest runs of words first. Magic reads longer names,
    keeps every word (no Pokémon label words) and compares squashed."""
    mtg = (game or current()) == "mtg"
    out: dict[str, float] = {}
    for ln in lines:
        text = norm(ln.text) if mtg else EVOLVES.split(norm(ln.text))[0]  # "Evolves from X" names the previous stage, not this card
        words = [w for w in re.findall(r"[a-z][a-z'.\-]*", text) if mtg or w not in NOISE]
        for n in range(min(MTG_NAME_WINDOW if mtg else NAME_WINDOW, len(words)), 0, -1):
            for i in range(len(words) - n + 1):
                w = " ".join(words[i:i + n])
                if mtg:
                    w = squash(w)
                if len(w) >= 3:
                    out[w] = max(out.get(w, 0), ln.conf)
    return sorted(out.items(), key=lambda kv: (-len(kv[0].split()), -kv[1]))


def match_names(names: list[str], cands: list[tuple[str, float]]) -> list[tuple[str, float]]:
    """(name, score 0-1) best first. Exact windows win; fuzzy only when nothing matched exactly."""
    known = set(names)
    scores: dict[str, float] = {}
    for w, _ in cands:
        if w in known:
            scores[w] = 1.0
    if not scores:
        for w, _ in cands[:8]:
            for m in difflib.get_close_matches(w, names, n=3, cutoff=CLOSE_CUTOFF):
                scores[m] = max(scores.get(m, 0), difflib.SequenceMatcher(None, w, m).ratio())
    return sorted(scores.items(), key=lambda kv: (-kv[1], -len(kv[0])))


VARIANT = re.compile(r"^(?:ex|v|vmax|vstar|gx|break|star)$")
OWNER = re.compile(r"^[a-z .&-]+'s $")  # "ethan's ", "team rocket's ": the owner prefix of a trainer's Pokémon


def with_suffix_variants(names: list[str], keep: list[tuple[str, float]]) -> list[tuple[str, float]]:
    """The printed "ex"/"V" glyph is rarely read, so a matched base name also brings its ex/V/GX forms; the owner
    prefix ("Ethan's Typhlosion") is a small word beside the name and is often missed the same way."""
    have = {n for n, _ in keep}
    out = []
    for n, sc in keep:
        for other in names:
            base, _, tail = other.rpartition(" ")
            owned = other.endswith(" " + n) and OWNER.match(other[: -len(n)]) is not None
            if ((base == n and VARIANT.match(tail)) or owned) and other not in have:
                out.append((other, sc))
                have.add(other)
    return out


def confidence(matches: list[tuple[str, float]], lines: list[OcrLine]) -> str:
    if not matches:
        return "none"
    best = max((ln.conf for ln in lines), default=0)
    if matches[0][1] >= 1.0 and best >= 60:
        return "high"
    return "medium" if matches[0][1] >= 0.85 else "low"


def card_view(c: dict, owned: list[dict]) -> dict:
    c = clean(c)
    s = c.get("set") or {}
    year = (s.get("release_date") or "")[:4] if isinstance(s.get("release_date"), str) else (
        s["release_date"].year if s.get("release_date") else None)
    return {
        "id": c["id"], "name": c["name"], "number": c.get("number"), "printed_total": s.get("printed_total"),
        "set": {"id": s.get("id"), "name": s.get("name")}, "year": int(year) if year else None,
        "rarity": c.get("rarity"), "image": (c.get("images") or {}).get("small"), "variants": c.get("variants") or [],
        "price": c.get("price_base"), "language": c.get("language", "en"),
        "edition_note": EDITION_SETS.get(s.get("id") or ""),
        "owned_qty": sum(o["quantity"] for o in owned),
        "owned": [{"condition": o.get("condition"), "language": o.get("language"), "variant": o.get("variant"),
                   "grading": o.get("grading"), "quantity": o["quantity"]} for o in owned],
    }


async def views(db, cards: list[dict]) -> list[dict]:
    owned: dict[str, list[dict]] = {}
    async for o in db.collection_items.find({"card_id": {"$in": [c["_id"] for c in cards]}}):
        owned.setdefault(o["card_id"], []).append(o)
    return [card_view(c, owned.get(c["_id"], [])) for c in cards]


STOP_CONF = 55  # an exact name found on a line at least this sure ends the staged read early


async def read_until_match(db, ocr, image: bytes) -> tuple[list[OcrLine], list[tuple[str, float]]]:
    """Run the reader stage by stage (cheap crops first), stop at the first confident exact name."""
    names = await card_names(db)
    known = set(names)
    if hasattr(ocr, "stages"):
        batches = ocr.stages(image, **_kw(current()))
    else:
        async def one():
            yield await ocr.read_lines(image)
        batches = one()
    lines: list[OcrLine] = []
    async for batch in batches:
        lines += batch
        if any(w in known and c >= STOP_CONF and len(w) >= 4 for w, c in windows(batch)):
            break
    return lines, match_names(names, windows(lines))


def _num(n: str | None) -> str:
    return (n or "").strip().lower().lstrip("0")


def _digits(n: str | None) -> str:
    return re.sub(r"\D", "", n or "").lstrip("0")


def signals_for(c: dict, fields: CardFields | None, name_hit: bool, codes: set[str]) -> list[str]:
    """Which of the read signals this print agrees with, in the order shown to the user."""
    sig = ["name"] if name_hit else []
    if not fields:
        return sig
    s = c.get("set") or {}
    if fields.number and (_num(c.get("number")) == _num(fields.number)
                          or (_digits(c.get("number")) and _digits(c.get("number")) == _digits(fields.number))):
        sig.append("number")
    elif _number_tail(c.get("number"), fields.number):
        sig.append("number_tail")
    if fields.printed_total and s.get("printed_total") == fields.printed_total:
        sig.append("total")
    code = (fields.set_code or "").lower()
    if code and code in codes and (s.get("ptcgo_code") or "").lower() == code:
        sig.append("set")
    if fields.hp and str(c.get("hp") or "").strip() == str(fields.hp):
        sig.append("hp")
    return sig


def _number_tail(card_number: str | None, read: str | None) -> bool:
    """The read is the END of the card's number ("4" for 94, "7" for 187): OCR often drops the leading digit of the
    collector number. A weak hint only, it never counts as the number and never makes a hit exact."""
    have, got = _digits(card_number), _digits(read)
    return bool(got) and len(got) < len(have) and have.endswith(got)


SIGNAL_TEXT = {"name": "name", "number": "number", "number_tail": "partial number", "total": "printed total", "set": "set code", "hp": "HP", "year": "year", "rarity": "rarity", "art": "artwork"}
# How much each agreeing signal counts when ranking prints. The collector number is the strongest read, the printed
# total and set code say which set, HP only separates prints of one name (and the ex / non-ex forms).
WEIGHT = {"name": 1.0, "number": 4.0, "number_tail": 2.0, "total": 3.0, "set": 3.0, "hp": 1.0, "art": 3.0}


def score(sig: list[str]) -> float:
    return sum(WEIGHT[x] for x in sig)


async def trusted(db, fields: CardFields | None) -> CardFields | None:
    """The read without its printed total when no catalog card carries that number / total pair: the total is the
    weaker read ("137/412" for 137/128) and a wrong one would rank another set's print first. The number stays.
    A number that only ENDS the read ("4" for 94) keeps the total too: the leading digit is the usual OCR loss."""
    if not fields or not fields.number:
        return fields
    if not fields.printed_total:
        return fields
    digits = _digits(fields.number)
    ends = {"number": {"$regex": f"{re.escape(digits)}$"}} if digits else {"number": {"$in": _number_forms(fields.number)}}
    hit = await db.cards.find_one({"tcg": current(), "set.printed_total": fields.printed_total,
                                   "$or": [{"number": {"$in": _number_forms(fields.number)}}, ends]}, {"_id": 1})
    if hit:
        return fields
    return dataclasses.replace(fields, printed_total=None)


def label_for(sig: list[str]) -> str | None:
    return (" + ".join(SIGNAL_TEXT[x] for x in sig) + " match") if sig else None


async def set_codes(db) -> set[str]:
    flt = {"tcg": current()}
    codes = await db.sets.distinct("ptcgo_code", flt) + await db.cards.distinct("set.ptcgo_code", flt)
    return {c.lower() for c in codes if c}


async def read_fields(ocr, image: bytes) -> CardFields | None:
    """Number / set / HP from the flat card; never fatal, the name alone still works."""
    if not hasattr(ocr, "read_fields"):
        return None
    try:
        return await ocr.read_fields(image, **_kw(current()))
    except (OcrUnavailable, ImageError):
        log.warning("card fields unreadable", exc_info=True)
        return None


def read_view(f: CardFields | None) -> dict | None:
    if not f:
        return None
    return {"number": f.number, "printed_total": f.printed_total, "set_code": f.set_code, "hp": f.hp, "votes": f.votes}


async def read_slab(ocr, image: bytes) -> dict | None:
    """Grader / grade / cert from a graded-card label, or None (not a slab, or the reader is missing). Never fatal."""
    if not hasattr(ocr, "read_slab"):
        return None
    try:
        got = await ocr.read_slab(image)
    except (OcrUnavailable, ImageError):
        log.warning("slab label unreadable", exc_info=True)
        return None
    return got.as_dict() if got else None


def slab_certs(label: dict | None, limit: int = 2) -> list[str]:
    """The cert reads worth a lookup, best first: only reads with a length the grader prints (`cert_sure`). A read
    that is not sure is never looked up silently (a dropped digit can land on a stranger's card); the phone card
    shows it and the user corrects it. At most `limit` lookups (each one is a request to the grader)."""
    if not label or not label.get("grader") or not label.get("cert"):
        return []
    reads = [label["cert"], *label.get("cert_alt", [])]
    return [c for c in dict.fromkeys(reads) if cert_sure(label["grader"], c)][:limit]



class _Laps:
    """Stage timer for one identify call; `line()` is a numbers-only log line (no card or photo data)."""

    def __init__(self) -> None:
        self.t0 = self.last = time.perf_counter()
        self.ms: dict[str, int] = {}

    def lap(self, stage: str) -> None:
        now = time.perf_counter()
        self.ms[stage] = self.ms.get(stage, 0) + round((now - self.last) * 1000)
        self.last = now

    def line(self, stages: tuple[str, ...]) -> str:
        total = round((time.perf_counter() - self.t0) * 1000)
        return "identify timing " + " ".join(f"{k}={self.ms.get(k, 0)}ms" for k in stages) + f" total={total}ms"


async def identify(db, ocr, image: bytes, slab: bool = False) -> dict:
    """Card candidates from the photo. Slab mode never runs the raw card read: the label gives grader + cert, the
    grader's page gives the card (`services/slab.py`), and the answer carries `cert` (page + how exact) next to
    the usual `cards`. In raw mode the label is only read when the card itself was not an exact hit, so a bare raw
    card stays fast; a label found there sets `detected` so the UI can offer slab mode (never switches silently)."""
    laps = _Laps()
    if slab:
        label = await read_slab(ocr, image)
        laps.lap("slab")
        res = {"text": "", "confidence": "none", "names": [], "total": 0, "cards": [], "read": None, "exact": False,
               "cert": None}
        log.info("slab label: %s", label)  # what the reader saw: grader / grade / cert (no photo data)
        for cert in slab_certs(label):
            try:
                got = await slab_svc.lookup(db, label["grader"], cert, label_grade=label.get("grade"),
                                            label_tier=label.get("tier"))
            except Exception:  # a failed lookup must never lose the label read
                log.warning("cert lookup failed", exc_info=True)
                break
            log.info("slab cert %s %s -> %s, %d cards, %s", label["grader"], cert, got["cert"]["status"],
                     len(got["cards"]), got["how_exact"])
            if got["warnings"]:
                log.info("slab warnings: %s", [w["code"] for w in got["warnings"]])
            label["cert"] = cert  # the read that was looked up (the second best when the first was not found)
            res.update(cards=got["cards"], total=len(got["cards"]), cert=got,
                       confidence={"exact": "high", "likely": "medium", "possible": "low"}.get(got["how_exact"], "none"),
                       exact=got["how_exact"] == "exact")
            if got["cert"]["status"] != "not_found":
                break  # found, blocked or unavailable: another read of the same label would not change that
    else:
        res = await identify_card(db, ocr, image, laps)
        laps.last = time.perf_counter()
        label = None if res["exact"] else await read_slab(ocr, image)
        laps.lap("slab")
    log.info(laps.line(("read", "find", "art", "views", "slab")))
    res["slab"] = label
    res["detected"] = bool(label) and not slab
    return res


async def identify_card(db, ocr, image: bytes, laps: _Laps | None = None) -> dict:
    laps = laps or _Laps()
    # the name stages and the number/set reads are independent: run them side by side (separate tesseract processes)
    (lines, matches), fields = await asyncio.gather(read_until_match(db, ocr, image), read_fields(ocr, image))
    laps.lap("read")
    text = " | ".join(ln.text for ln in lines)
    keep = [m for m in matches if m[1] >= matches[0][1] - 0.08][:3] if matches else []
    if current() == "mtg":
        keep = full_names(keep)  # a front-face read brings the whole double-faced card; no ex / V sibling forms
    else:
        keep += with_suffix_variants(await card_names(db), keep)
    read = fields
    fields = await trusted(db, fields)
    codes = await set_codes(db) if fields and fields.set_code else set()
    rank = {n: i for i, (n, _) in enumerate(keep)}
    stamp = lambda c: str((c.get("set") or {}).get("release_date") or "")  # noqa: E731
    if keep:
        found = [c async for c in db.cards.find({"tcg": current(), "language": {"$ne": "ja"}, "name_norm": {"$in": list(rank)}}, {"raw": 0})
                 .limit(POOL)]
        found.sort(key=stamp, reverse=True)  # newest set first ...
        found.sort(key=lambda c: rank[c["name_norm"]])  # ... best name first (stable)
        sigs = {c["_id"]: signals_for(c, fields, True, codes) for c in found}
    elif fields and fields.number and fields.printed_total:
        # No readable name: number + printed total alone still narrow the catalog to a handful of prints.
        found = [c async for c in db.cards.find(
            {"tcg": current(), "language": {"$ne": "ja"}, "set.printed_total": fields.printed_total,
             "number": {"$in": _number_forms(fields.number)}},
            {"raw": 0}).limit(NUMBER_ONLY_MAX)]
        found.sort(key=stamp, reverse=True)
        sigs = {c["_id"]: signals_for(c, fields, False, codes) for c in found}
    else:
        found, sigs = [], {}
    # Most agreeing signals first; the stable sort keeps best name, then newest set, inside a tie.
    found.sort(key=lambda c: -score(sigs[c["_id"]]))
    laps.lap("find")
    if keep and current() != "mtg" and not (read and read.number and read.votes >= 2):
        # number line unread or a lone read: compare the artwork of the best prints (never makes a hit exact)
        for cid in await artmatch.matching(db, image, found):
            sigs[cid].append("art")
        found.sort(key=lambda c: -score(sigs[c["_id"]]))
    laps.lap("art")
    total = len(found)
    top = found[:MAX_CARDS]
    cards = await views(db, top)
    laps.lap("views")
    for c, v in zip(top, cards):
        v["signals"] = sigs[c["_id"]]
        v["match_label"] = label_for(v["signals"])
    cards.sort(key=lambda v: (-score(v["signals"]), rank.get(norm(v["name"]), 0), -v["owned_qty"]))
    best = score(cards[0]["signals"]) if cards else 0
    exact = bool(cards) and len(cards[0]["signals"]) >= 2 and (
        "number" in cards[0]["signals"] or "set" in cards[0]["signals"]) and (
        len(cards) == 1 or score(cards[1]["signals"]) < best)
    if exact and read and read.votes == 1 and not {"set", "hp"} & set(cards[0]["signals"]):
        exact = False  # one lone read of number + total can be a wrong-but-real pair (4/63): needs a second witness
    names = [n for n, _ in keep]
    conf = confidence(matches, lines) if keep else ("low" if cards else "none")
    return {"text": text, "confidence": conf, "names": names, "total": total, "cards": cards,
            "read": read_view(read), "exact": exact}


def _number_forms(n: str) -> list[str]:
    """Stored numbers keep their printed form ("4", "004"); try the unpadded and padded spellings."""
    bare = n.lstrip("0") or "0"
    return [bare, bare.zfill(2), bare.zfill(3), n]


def parse_number(raw: str) -> tuple[str, int | None]:
    """"127/182" -> ("127", 182); "TG05/TG30" -> ("TG05", None); "127" -> ("127", None)."""
    left, _, right = raw.strip().partition("/")
    total = int(re.sub(r"\D", "", right)) if re.sub(r"\D", "", right) and right.strip().isdigit() else None
    return left.strip(), total


async def lookup(db, number: str, set_q: str | None = None) -> dict:
    """Typed fallback for an unreadable photo: collector number (+ printed total) and an optional set code, set
    id or part of the set name. Same answer shape as `identify` so the picker is reused."""
    num, total = parse_number(number)
    if not num:
        return {"text": "", "confidence": "none", "names": [], "total": 0, "cards": [], "read": None, "exact": False}
    flt: dict = {"tcg": current(), "number": {"$in": _number_forms(num) + [num.upper()]}}
    if total:
        flt["set.printed_total"] = total
    q = (set_q or "").strip()
    if not q:  # a Japanese print is offered only when the typed set code asks for it (code = set id, 'SV2a')
        flt["language"] = {"$ne": "ja"}
    if q:
        rx = {"$regex": re.escape(q), "$options": "i"}
        # The printed code is read from the sets collection: the card's embedded set may predate the code.
        coded = [s["external_id"] async for s in db.sets.find(
            {"tcg": current(), "ptcgo_code": {"$regex": f"^{re.escape(q)}$", "$options": "i"}}, {"external_id": 1})]
        flt["$or"] = [{"set.ptcgo_code": {"$regex": f"^{re.escape(q)}$", "$options": "i"}},
                      {"set.id": {"$in": coded + [q.lower()]}}, {"set.name": rx}]
    found = [c async for c in db.cards.find(flt, {"raw": 0}).limit(POOL)]
    found.sort(key=lambda c: str((c.get("set") or {}).get("release_date") or ""), reverse=True)
    sigs = {}
    for c in found:
        sg = ["number"]
        if total:
            sg.append("total")
        if q:
            sg.append("set")
        sigs[c["_id"]] = sg
    top = found[:MAX_CARDS]
    cards = await views(db, top)
    for c, v in zip(top, cards):
        v["signals"] = sigs[c["_id"]]
        v["match_label"] = label_for(v["signals"])
    exact = len(cards) == 1
    return {"text": "", "confidence": "high" if exact else ("medium" if cards else "none"), "names": [],
            "total": len(found), "cards": cards, "read": {"number": num, "printed_total": total, "set_code": q or None,
                                                          "hp": None}, "exact": exact}


async def search(db, q: str, page: int = 1, page_size: int = 24) -> dict:
    flt = exclude_sealed(build_query(q, tcg=current()))
    total = await db.cards.count_documents(flt)
    found = await find_page(db, flt, "release", (page - 1) * page_size, page_size)
    return {"total": total, "page": page, "cards": await views(db, found)}


SESSION_IDLE_MIN = 30  # an open session with no activity for this long is treated as closed
UNDO_WINDOW_MIN = 10


class ScanError(Exception):
    """Business-rule failure; `status` is the HTTP code the router answers with."""
    def __init__(self, status: int, msg: str):
        super().__init__(msg)
        self.status = status


def _session_out(s: dict | None) -> dict | None:
    return None if not s else {"id": str(s["_id"]), "created_at": s["created_at"].isoformat(),
                                "mode": s.get("mode", "raw")}  # docs from before the mode existed are raw


async def start_session(db, mode: str = "raw") -> dict:
    """Laptop opens a session in raw or slab mode (the phone follows); any older open one is closed (one at a time)."""
    now = datetime.now(timezone.utc)
    await db.scan_sessions.update_many(gf(status="open"), {"$set": {"status": "closed", "closed_at": now}})
    res = await db.scan_sessions.insert_one(stamp({"status": "open", "mode": mode, "created_at": now, "last_activity": now}))
    return _session_out({"_id": res.inserted_id, "created_at": now, "mode": mode})


async def current_session(db) -> dict | None:
    """The open, not idle-expired session (what the phone polls), or None."""
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=SESSION_IDLE_MIN)
    s = await db.scan_sessions.find_one(gf(status="open", last_activity={"$gte": cutoff}), sort=[("_id", -1)])
    return _session_out(s)


async def close_session(db, session_id: str) -> bool:
    try:
        oid = ObjectId(session_id)
    except Exception:
        return False
    r = await db.scan_sessions.update_one({"_id": oid, "status": "open"},
                                          {"$set": {"status": "closed", "closed_at": datetime.now(timezone.utc)}})
    return bool(r.matched_count)


async def add_scanned(db, body: CollectionIn, session_id: str | None = None) -> dict:
    """Add through the normal stack merge, then log it for the laptop's "added: ..." toast."""
    key = collection_svc.stack_key(body)
    before = await db.collection_items.find_one({"stack_key": key}, {"acquired": 1})
    if body.grading and body.grading.company == "OTHER" and not body.grading.grader_name:
        raise ScanError(422, "type the grader's name for an Other slab")
    stack = await collection_svc.add(db, body)
    added = 0 if stack.get("duplicate") else body.quantity
    card = await db.cards.find_one({"_id": body.card_id}, {"name": 1, "set.name": 1, "number": 1})
    label = f"{card['name']}, {(card.get('set') or {}).get('name', '?')}"
    if body.grading:
        g = body.grading
        label += f" ({(g.grader_name or 'Other') if g.company == 'OTHER' else g.company} {g.grade:g})"
    now = datetime.now(timezone.utc)
    ev = {"game": current(), "at": now, "kind": "add", "card_id": body.card_id, "label": label, "stack_id": stack["id"],
          "quantity_added": added, "quantity_after": stack["quantity"],
          "type_conflict": bool(stack.get("type_conflict")), "condition": body.condition,
          "grading": body.grading.model_dump() if body.grading else None, "language": body.language,
          "session_id": session_id, "existed": before is not None,
          "prev_acquired": before.get("acquired") if before else None, "place_id": body.place_id if added else None}
    res = await db.scan_events.insert_one(ev)
    if session_id:
        try:
            await db.scan_sessions.update_one({"_id": ObjectId(session_id), "status": "open"}, {"$set": {"last_activity": now}})
        except Exception:
            pass
    return {"stack": stack, "event": _event_out({**ev, "_id": res.inserted_id}), "label": label}


async def add_deck_scanned(db, body: DeckCardIn, session_id: str | None = None) -> dict:
    """Add copies to the Deck cards inventory (never the collection), logged like a normal scanned add."""
    stack = await deck_svc.add(db, body)
    card = await db.cards.find_one({"_id": body.card_id}, {"name": 1, "set.name": 1})
    label = f"{card['name']}, {(card.get('set') or {}).get('name', '?')} (deck cards)"
    now = datetime.now(timezone.utc)
    ev = {"game": current(), "at": now, "kind": "add", "inventory": "deck", "card_id": body.card_id, "label": label, "stack_id": stack["id"],
          "quantity_added": body.quantity, "quantity_after": stack["quantity"], "type_conflict": False,
          "condition": None, "grading": None, "language": body.language, "session_id": session_id, "existed": False,
          "prev_acquired": None, "place_id": body.place_id}
    res = await db.scan_events.insert_one(ev)
    if session_id:
        try:
            await db.scan_sessions.update_one({"_id": ObjectId(session_id), "status": "open"}, {"$set": {"last_activity": now}})
        except Exception:
            pass
    return {"stack": stack, "event": _event_out({**ev, "_id": res.inserted_id}), "label": label}


async def undo(db, event_id: str) -> dict:
    """Take back the most recent scanned add (only that one, only within UNDO_WINDOW_MIN). Quantity goes down by
    what the add put in; the stack is deleted when that empties it (a mistaken add, so no exit row)."""
    try:
        oid = ObjectId(event_id)
    except Exception:
        raise ScanError(404, "nothing to undo")
    ev = await db.scan_events.find_one({"_id": oid, "kind": {"$in": ["add", None]}})
    if not ev:
        raise ScanError(404, "nothing to undo")
    if ev.get("quantity_added") == 0:
        raise ScanError(409, "that slab was already in the collection, nothing was added")
    if ev.get("undone"):
        raise ScanError(409, "already undone")
    at = ev["at"] if ev["at"].tzinfo else ev["at"].replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) - at > timedelta(minutes=UNDO_WINDOW_MIN):
        raise ScanError(409, "too late to undo, fix it on the laptop")
    if await db.scan_events.find_one({"_id": {"$gt": oid}, "kind": {"$in": ["add", None]}, "undone": {"$ne": True}}):
        raise ScanError(409, "only the last card can be undone")
    deck = ev.get("inventory") == "deck"
    coll = db.deck_cards if deck else db.collection_items
    stack = await coll.find_one({"_id": ObjectId(ev["stack_id"])})
    if not stack or stack["quantity"] < ev["quantity_added"]:
        raise ScanError(409, "that stack changed on the laptop, fix it there")
    left = stack["quantity"] - ev["quantity_added"]
    if not deck and max(left, 0) < await reservation.held(db, ev["stack_id"]):
        raise ScanError(409, "that stack is reserved by a deck, fix it on the laptop")
    try:
        if left <= 0:
            await coll.delete_one({"_id": stack["_id"]})
            await db.photos.delete_many({"stack_id": str(stack["_id"])})
            if not deck:
                await copies.drop(db, str(stack["_id"]), stack["quantity"], set(range(1, stack["quantity"] + 1)))
        else:
            pls = stack.get("placements")
            if ev.get("place_id"):      # the added copies sit in that place: they leave it first
                pls, _ = placement.relocate(stack["quantity"], pls, ev["quantity_added"], None, frm=ev["place_id"])
            fields = {"quantity": left, "updated_at": datetime.now(timezone.utc),
                      "placements": placement.trim(stack["quantity"], pls, left)}
            if ev.get("existed") and not deck:
                fields["acquired"] = ev.get("prev_acquired")  # undo the weighted-average cost merge too
            upd: dict = {"$set": fields}
            _, o_set, o_unset = og.after_take(stack, ev["quantity_added"])   # scanned copies carry no origin: untracked leave first
            fields.update(o_set)
            if o_unset:
                upd["$unset"] = dict(o_unset)
            gone = set(range(left + 1, stack["quantity"] + 1))   # the copies just added are the top ones
            if not deck and stack.get("sale"):
                sale_doc = copies.sale_after(stack, gone)
                if sale_doc:
                    fields["sale"] = sale_doc
                else:
                    upd.setdefault("$unset", {})["sale"] = ""
            if not deck:
                cc_set, cc_unset = copies.condition_patch(stack, gone)
                fields.update(cc_set)
                if cc_unset:
                    upd.setdefault("$unset", {}).update(cc_unset)
            await coll.update_one({"_id": stack["_id"]}, upd)
            if not deck:
                await copies.drop(db, str(stack["_id"]), stack["quantity"], gone)   # their photos, listings, queue entries
    finally:
        valuation_cache.bump()
    await db.scan_events.update_one({"_id": oid}, {"$set": {"undone": True}})
    res = await db.scan_events.insert_one({
        "game": ev.get("game") or current(), "at": datetime.now(timezone.utc), "kind": "undo", "card_id": ev["card_id"], "label": ev["label"],
        "stack_id": ev["stack_id"], "quantity_added": ev["quantity_added"], "quantity_after": max(left, 0),
        "type_conflict": False, "session_id": ev.get("session_id"), "undoes": event_id})
    return {"label": ev["label"], "quantity": max(left, 0), "deleted": left <= 0, "event_id": str(res.inserted_id)}


def _event_out(e: dict) -> dict:
    return {"id": str(e["_id"]), "at": e["at"].isoformat(), "kind": e.get("kind") or "add", "card_id": e["card_id"],
            "label": e["label"], "quantity_added": e["quantity_added"], "quantity_after": e["quantity_after"],
            "type_conflict": e.get("type_conflict", False), "condition": e.get("condition"),
            "grading": e.get("grading"), "language": e.get("language"), "session_id": e.get("session_id"),
            "undoes": e.get("undoes")}


async def events_after(db, after: str | None, session_id: str | None = None) -> dict:
    """Events newer than `after`. Without it only the cursor is returned, so a fresh page shows no history."""
    if after is None:
        last = await db.scan_events.find_one(gf(), sort=[("_id", -1)])
        return {"events": [], "latest": str(last["_id"]) if last else None}
    try:
        q: dict = gf(_id={"$gt": ObjectId(after)})
        if session_id:
            q["session_id"] = session_id
        cur = db.scan_events.find(q).sort("_id", 1).limit(50)
    except Exception:
        return {"events": [], "latest": None}
    evs = [_event_out(e) async for e in cur]
    return {"events": evs, "latest": evs[-1]["id"] if evs else after}
