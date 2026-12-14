"""MTG card reader for the Commander deck builder (Step 9d). Pure: no DB, no network.

Spec: docs/mtg-deck-rules.md. Input = a catalog `cards` doc (`type_line`, `faces`, `oracle_text`, `color_identity`,
`keywords`, `cmc`, `mana_cost`, `layout`). A double-faced card is one card named `A // B`: every type / text rule here
reads the FACES (`faces()`), never the joined top-level `type_line`. Colour identity is the card's own field."""
import json
import re
from functools import lru_cache
from pathlib import Path

from app.services.mtg.mtg_deck import MDFC_LAND

UNLIMITED = 10 ** 6
SUPERTYPES = {"Basic", "Legendary", "Snow", "World", "Ongoing", "Elite", "Host"}
BASIC_COLOURS = {"Plains": ["W"], "Island": ["U"], "Swamp": ["B"], "Mountain": ["R"], "Forest": ["G"], "Wastes": []}
BASIC_NAMES = tuple(BASIC_COLOURS)
COLOUR_OF_BASIC = {v[0]: k for k, v in BASIC_COLOURS.items() if v}
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15}
ROLES = ("land", "sweeper", "tutor", "removal", "ramp", "draw", "recursion", "protection", "wincon")   # best role first
THEME_ORDER = ("tribal", "counters", "tokens", "sacrifice", "graveyard", "artifacts", "enchantments", "spells", "lifegain")
KINDS = ("land", "creature", "planeswalker", "battle", "instant", "sorcery", "artifact", "enchantment")


@lru_cache(maxsize=1)
def load_rules() -> dict:
    return json.loads((Path(__file__).parent / "mtg_rules.json").read_text())


# ---- faces ----------------------------------------------------------------------------------------------------

def faces(c: dict) -> list[dict]:
    """Every face of the card with its own `type_line`; a one-faced card gets one synthetic face."""
    f = c.get("faces")
    if f:
        return f
    return [{"name": c.get("name"), "type_line": c.get("type_line") or "", "oracle_text": c.get("oracle_text") or "",
             "mana_cost": c.get("mana_cost")}]


def _split_line(type_line: str) -> tuple[set[str], list[str]]:
    main, _, sub = (type_line or "").partition("—")
    return set(main.split()), sub.split()


def front_types(c: dict) -> set[str]:
    return _split_line(faces(c)[0].get("type_line") or "")[0]


def front_subtypes(c: dict) -> list[str]:
    return _split_line(faces(c)[0].get("type_line") or "")[1]


def face_names(c: dict) -> set[str]:
    return {c.get("name") or ""} | {f.get("name") or "" for f in faces(c)}


def _front_text(c: dict) -> str:
    return faces(c)[0].get("oracle_text") or ""


def _text_faces(c: dict) -> list[dict]:
    """Faces whose text counts for a role: all faces of split / adventure / modal cards (each is castable), only the
    front of a transforming card (the back is not cast)."""
    fs = faces(c)
    if c.get("layout") in ("split", "adventure", "modal_dfc", "flip"):
        spells = [f for f in fs if not is_land_face(f)]   # a modal spell // land reads as the spell; the land face is counted as a land
        return spells or fs
    return fs[:1]


def _text(c: dict) -> str:
    return "\n".join(f.get("oracle_text") or "" for f in _text_faces(c))


def colour_identity(c: dict) -> list[str]:
    return list(c.get("color_identity") or [])


# ---- lands ----------------------------------------------------------------------------------------------------

def is_land_face(f: dict) -> bool:
    return "Land" in _split_line(f.get("type_line") or "")[0]


def land_weight(c: dict) -> float:
    """1 for a land, 0.5 for a modal double-faced spell // land, 0 for the rest. A land // land modal card is a land."""
    fs = faces(c)
    if c.get("layout") == "modal_dfc" and len(fs) > 1:
        n = sum(1 for f in fs if is_land_face(f))
        return 1.0 if n == len(fs) else MDFC_LAND if n else 0.0
    return 1.0 if is_land_face(fs[0]) else 0.0


def is_basic(c: dict) -> bool:
    return "Basic" in front_types(c) and is_land_face(faces(c)[0]) or _bare_basic(c.get("name"))


def _bare_basic(name: str | None) -> bool:
    n = (name or "").removeprefix("Snow-Covered ")
    return n in BASIC_COLOURS


def basic_colours(c: dict) -> list[str]:
    """Colour of a basic by its name (Wastes and Snow-Covered Wastes = colourless)."""
    n = (c.get("name") or "").removeprefix("Snow-Covered ")
    return list(BASIC_COLOURS.get(n, []))


def basic_doc(name: str) -> dict:
    """A virtual basic (free fill) shaped like a catalog card."""
    return {"name": name, "type_line": "Basic Land" + ("" if name == "Wastes" else f" — {name}"), "color_identity": list(BASIC_COLOURS[name]),
            "oracle_text": "", "faces": [], "keywords": [], "cmc": 0, "mana_cost": None, "layout": "normal"}


def land_class(c: dict, identity: list[str]) -> str:
    """basic | outside (a colour beyond the identity) | coloured (carries identity colours) | fixing (names the commander's
    identity, e.g. Command Tower) | utility (no identity: Reliquary Tower, Rogue's Passage). No mana-production parsing."""
    if is_basic(c):
        return "basic"
    ci = colour_identity(c)
    if any(x not in identity for x in ci):
        return "outside"
    if ci:
        return "coloured"
    return "fixing" if re.search(r"color identity", _text(c), re.I) else "utility"


# ---- copies ---------------------------------------------------------------------------------------------------

_UPTO = re.compile(r"up to (\w+) cards named", re.I)


def copy_cap(c: dict, caps: dict | None = None) -> int:
    """Copies allowed in a deck by oracle name: 1, unlimited (basics, 'any number of cards named') or N ('up to N cards named')."""
    caps = load_rules()["caps"] if caps is None else caps
    if c.get("name") in caps:
        return caps[c["name"]]
    if is_basic(c):
        return UNLIMITED
    t = _text(c)
    if re.search(r"any number of cards named", t, re.I):
        return UNLIMITED
    mt = _UPTO.search(t)
    if mt:
        w = mt.group(1).lower()
        n = int(w) if w.isdigit() else WORDS.get(w)
        if n:
            return n
    return 1


# ---- commanders -----------------------------------------------------------------------------------------------

def commander_eligible(c: dict) -> bool:
    """Legendary Creature on the FRONT face; a Planeswalker whose text says so; a Legendary Vehicle / Spacecraft with
    a power and toughness (only when the catalog carries them). A back-face-only legend or a Background is not eligible."""
    ty = front_types(c)
    if "Legendary" not in ty:
        return False
    if "Creature" in ty:
        return True
    if "Planeswalker" in ty:
        return bool(re.search(r"can be your commander", _front_text(c), re.I))
    if ty & {"Vehicle", "Spacecraft"} or {"Vehicle", "Spacecraft"} & set(front_subtypes(c)):
        return c.get("power") is not None and c.get("toughness") is not None
    return False


def is_background(c: dict) -> bool:
    return "Legendary" in front_types(c) and "Enchantment" in front_types(c) and "Background" in front_subtypes(c)


def pairing(c: dict) -> dict:
    """What the commander says about a second commander: {kind: partner|partner_with|friends|doctor|background|None, name}."""
    t = _front_text(c)
    kw = set(c.get("keywords") or [])
    m = re.search(r"^Partner with ([^\n(]+?)\s*(?:\(|$)", t, re.M)
    if m or "Partner with" in kw:
        return {"kind": "partner_with", "name": m.group(1).strip() if m else None}
    if "Friends forever" in kw or re.search(r"^Friends forever", t, re.M):
        return {"kind": "friends", "name": None}
    if "Doctor's companion" in kw or re.search(r"^Doctor's companion", t, re.M):
        return {"kind": "doctor", "name": None}
    if "Choose a Background" in kw or re.search(r"^Choose a Background", t, re.M):
        return {"kind": "background", "name": None}
    if "Partner" in kw or re.search(r"^Partner\b(?! with)", t, re.M):
        return {"kind": "partner", "name": None}
    return {"kind": None, "name": None}


def _is_doctor(c: dict) -> bool:
    st = front_subtypes(c)
    return "Creature" in front_types(c) and "Legendary" in front_types(c) and "Time" in st and "Lord" in st and "Doctor" in st


def _half_pair(a: dict, b: dict) -> bool:
    """`a` accepts `b` as its second commander."""
    pa = pairing(a)
    k = pa["kind"]
    if k == "partner":
        return pairing(b)["kind"] == "partner" and commander_eligible(b)
    if k == "partner_with":
        return bool(pa["name"]) and pa["name"] in face_names(b) and pairing(b)["kind"] == "partner_with" and commander_eligible(b)
    if k == "friends":
        return pairing(b)["kind"] == "friends" and commander_eligible(b)
    if k == "doctor":
        return _is_doctor(b)
    if k == "background":
        return is_background(b)
    return False


def can_pair(a: dict, b: dict) -> bool:
    """Strict, validated as one rule on the pair (order does not matter); a card never pairs with itself."""
    if a.get("card_id") and a.get("card_id") == b.get("card_id") or a.get("name") == b.get("name"):
        return False
    return _half_pair(a, b) or _half_pair(b, a)


# ---- roles ----------------------------------------------------------------------------------------------------

def _clauses(text: str) -> list[str]:
    """Rules text split into effect clauses: reminder text dropped, cost before a colon dropped."""
    out = []
    for line in re.sub(r"\([^)]*\)", "", text or "").split("\n"):
        line = line.strip()
        if not line:
            continue
        for s in re.split(r"(?<=[.])\s+", line):
            s = s.strip()
            if ":" in s and not s.lower().startswith(("choose", "eminence")):
                s = s.split(":", 1)[1].strip() or s
            out.append(s)
    return out


_NEG = re.compile(r"can't|cannot|opponent|each player|players can|that player|no life", re.I)
_ADD = re.compile(r"\badd\b[^.]*(\{[WUBRGCXS0-9/]+\}|\b(one|two|three|four|x) (additional )?mana\b)", re.I)
_PUNISH = re.compile(r"^(whenever|if) (an? )?(opponent|player|land)", re.I)


def read_roles(c: dict, overrides: dict | None = None) -> dict:
    """{role: best role or None, tags: every matching role / sub-tag, dead: bool}. Land is read first from the faces;
    Sweeper before Removal; overrides (`mtg_rules.json`) can force a role or mark the card dead."""
    ov = (overrides if overrides is not None else load_rules()).get("cards", {}).get(c.get("name") or "", {})
    tags: set[str] = set()
    if land_weight(c) == 1.0:
        tags.add("land")
    text = _text(c)
    cl = _clauses(text)
    low = " ".join(cl).lower()
    kw = set(c.get("keywords") or [])
    spell = land_weight(c) < 1.0
    if spell:
        if "Overload" in kw and re.search(r"\b(return|destroy|exile)\b", text, re.I) or re.search(
                r"\b(destroy|exile) all\b|damage to each creature|all creatures get -|each creature gets -", low) and "you control" not in low:
            tags.add("sweeper")
        if re.search(r"counter target", low):
            tags.update({"removal", "counter"})
        if re.search(r"(destroy|exile) target|deals? \d+ damage to (target|any target)|damage to any target|return target [^.]*to its owner's hand", low):
            tags.add("removal")
        for s in cl:
            if re.search(r"search your library for", s, re.I):
                if re.search(r"\bland\b", s, re.I):
                    tags.add("ramp" if re.search(r"onto the battlefield", s, re.I) else "land fetch")
                else:
                    tags.add("tutor")
            if _PUNISH.search(s):
                continue
            if _ADD.search(s) or re.search(r"put (a|an|up to \w+) [^.]*land cards? [^.]*onto the battlefield", s, re.I):
                tags.add("ramp")
        if re.search(r"\bdraws? (a|an|one|two|three|four|five|x|\d+) (additional )?cards?\b", low) and not re.search(r"(each|target) opponent draws?", low):
            tags.add("draw")
        elif re.search(r"exile the top [^.]*of your library[^.]*you may (play|cast)", low):
            tags.add("draw")
        if re.search(r"return [^.]*from your graveyard", low):
            tags.add("recursion")
        if re.search(r"\b(gain|gains|have|has)\b[^.]*\b(hexproof|indestructible|protection from)\b", low):
            tags.add("protection")
        if re.search(r"you win the game|extra (combat|turn)|\+x/\+x", low) or "Infect" in kw or (
                "creature" in kind_words(c) and (c.get("cmc") or 0) >= 7):
            tags.add("wincon")
    role = next((r for r in ROLES if r in tags), None)
    if ov.get("role"):
        role = ov["role"]
        tags.add(role)
    return {"role": role, "tags": tags, "dead": bool(ov.get("dead"))}


def kind_words(c: dict) -> set[str]:
    return {w.lower() for w in front_types(c)}


def card_kind(c: dict) -> str | None:
    """Shape of the deck: the main type of the front face (a land // spell modal card is the spell)."""
    if land_weight(c) == 1.0:
        return "land"
    ty = {w.lower() for w in front_types(c)}
    return next((k for k in KINDS if k in ty), None)


# ---- themes ---------------------------------------------------------------------------------------------------

_THEMES = {
    "counters": r"\+1/\+1 counter|\bproliferate\b",
    "tokens": r"creates? [^.]*\btokens?\b|\btokens? you control\b",
    "sacrifice": r"\bsacrifice\b",
    "graveyard": r"\bgraveyard\b|\bflashback\b|\bdelve\b|\bunearth\b",
    "artifacts": r"\bartifacts?\b|\btreasure\b",
    "enchantments": r"\benchantments?\b|\bconstellation\b",
    "spells": r"instant or sorcery|noncreature spell|\bwhenever you cast\b|\bcopy target (instant|sorcery)",
    "lifegain": r"\b(gain|gains)\b [^.]*\blife\b|\blifelink\b|\blife you gained\b",
}


def theme_tags(c: dict, overrides: dict | None = None) -> set[str]:
    """Theme tags of a card from its non-negated clauses ('can't', 'opponents', 'each player' clauses are skipped)."""
    ov = (overrides if overrides is not None else load_rules()).get("cards", {}).get(c.get("name") or "", {})
    out = set(ov.get("theme") or [])
    kw = " ".join(c.get("keywords") or [])
    clauses = [s for s in _clauses(_text(c)) if not _NEG.search(s)]
    blob = " ".join(clauses + [kw]).lower()
    for t, rx in _THEMES.items():
        if re.search(rx, blob, re.I):
            out.add(t)
    return out


def tribes(c: dict) -> list[str]:
    """Creature types of the FRONT face (a card whose front is not a creature has none)."""
    return front_subtypes(c) if "Creature" in front_types(c) else []


def tribal_match(c: dict, commander_tribes: list[str]) -> bool:
    """Shares a creature type with the commander, or its (non-negated) text names one of them."""
    if not commander_tribes:
        return False
    if set(tribes(c)) & set(commander_tribes):
        return True
    blob = " ".join(s for s in _clauses(_text(c)) if not _NEG.search(s))
    return any(re.search(rf"\b{re.escape(t)}s?\b", blob) for t in commander_tribes)


# ---- mana -----------------------------------------------------------------------------------------------------

_PIP = re.compile(r"\{([^}]+)\}")


def pips(c: dict) -> dict[str, int]:
    """Coloured pips of the front-face mana cost (hybrid / Phyrexian count for each colour they name)."""
    out: dict[str, int] = {}
    for sym in _PIP.findall(faces(c)[0].get("mana_cost") or c.get("mana_cost") or ""):
        for part in sym.split("/"):
            if part in ("W", "U", "B", "R", "G"):
                out[part] = out.get(part, 0) + 1
    return out


def cmc_bucket(c: dict) -> int:
    return min(int(c.get("cmc") or 0), 7)


# Mongo prefilter for "what would fill this role" hints (the result is confirmed with `read_roles`).
ROLE_REGEX = {"ramp": r"add \{|onto the battlefield", "draw": r"draw (a|two|three|four|x|\d+) cards?", "removal": r"(destroy|exile) target|damage to (any )?target|counter target",
              "sweeper": r"(destroy|exile) all|each creature|overload", "tutor": r"search your library for a"}
