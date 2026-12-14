"""Special Energy + acceleration for proposed decks (Step 8f D4, rules docs/pokemon-deck-rules.md 12.15). Pure, offline.

A Special Energy is read from `effect_text` into a `Rule` (units it provides, rainbow, restriction, harm); the hand-checked
`energy_rules.json` (keyed by exact card name) replaces any field the parser gets wrong. `live` says whether a card is worth a
slot in a given deck, `pick_special` fills the archetype's ceiling, `accel_*` check that an energy-accelerating Trainer has
enough Basic energy of its type, `size` turns a weighted split into per-type Basic counts after Special credit and floors."""
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.services.decks import deck_trainers as tr

ACCEL_FLOOR = 8            # Basic energy of the accelerated type a deck needs for an accel Trainer to be live
ACCEL_MAX_CUT = 2          # most energy cards an accel Trainer plan removes (1 per live card)
ENERGY_MIN, ENERGY_MAX = 10, 16
MIN_BASIC = 4              # Basic energy of every type the deck's attacks need; Special never replaces the last 4
SPECIAL_MAX = {"evolution": 4, "balanced": 6, "beatdown": 8}   # Special Energy cards per deck, by plan
COPIES = 4                 # per name (ACE SPEC Energy is held to 1 by the builder)
SYM = {**tr.SYMBOLS, "C": "Colorless"}
TYPES = set(SYM.values())
FIELDS = {"provides", "rainbow", "restriction", "harm"}
_UNITS = re.compile(r"(?:provides?|gives?)\s+((?:\{\w\})+)\s+energy", re.I)
_WORD_UNITS = re.compile(rf"provides?\s+(Colorless|{tr.TYPE_WORDS})\s+Energy", re.I)
_ANY_COMBO = re.compile(r"provides \d+ in any combination of ((?:\{\w\} Energy(?:,? and |, )?)+)", re.I)
_RAINBOW = re.compile(r"every type of energy|all types of energy", re.I)
_HARM = (
    (re.compile(r"put \d+ damage counters? on the pok[eé]mon this card is attached to", re.I), "puts damage counters on its holder"),
    (re.compile(r"this card is attached to can.t (?:attack|retreat)", re.I), "stops its holder attacking or retreating"),
    (re.compile(r"discard (?:all|\d+) (?:other )?energy.{0,40}(?:attached to|from) (?:the pok[eé]mon )?this card", re.I), "discards energy from its holder"),
    (re.compile(r"(?:this pok[eé]mon|the pok[eé]mon this card is attached to) (?:does|takes) \d+ damage to itself", re.I), "damages its holder"),
)
_BASIC_ONLY = re.compile(r"(?:is|only (?:be )?attached to|attached to) an? basic pok[eé]mon", re.I)
_OWNER_ONLY = re.compile(r"can only be attached to an? ((?:Team Rocket|[A-Z][A-Za-zé\.\-]*))'s pok[eé]mon", re.I)
_TYPE_ONLY = re.compile(r"can only be attached to an? \{(\w)\} pok[eé]mon", re.I)
_EX_ONLY = re.compile(r"can only be attached to an? pok[eé]mon ex", re.I)


@dataclass(frozen=True)
class Rule:
    known: bool = True
    units: tuple = ()
    rainbow: bool = False
    restriction: str | None = None
    harm: str | None = None


def validate_rules(rules: dict) -> dict:
    """Unknown field / type / predicate raises ValueError (the suite fails, so a typo never ships silently)."""
    for name, r in rules.items():
        if name.startswith("_"):
            continue
        if not isinstance(r, dict) or set(r) - FIELDS:
            raise ValueError(f"{name}: unknown field(s) {sorted(set(r) - FIELDS) if isinstance(r, dict) else r}")
        if set(r.get("provides", [])) - TYPES:
            raise ValueError(f"{name}: unknown type(s) {sorted(set(r['provides']) - TYPES)}")
        if r.get("restriction") and not tr._valid_pred(r["restriction"]):
            raise ValueError(f"{name}: unknown predicate {r['restriction']!r}")
    return rules


@lru_cache(maxsize=1)
def load_rules() -> dict:
    return validate_rules(json.loads(Path(__file__).with_name("energy_rules.json").read_text(encoding="utf-8")))


def _text(e: dict) -> str:
    return (e.get("effect_text") or "").replace("\n", " ")


def _name_type(e: dict) -> str | None:
    word = re.search(rf"\b({tr.TYPE_WORDS})\b", e.get("name") or "")
    return word.group(1) if word else next((t for t in e.get("types") or [] if t in TYPES), None)


def parse(e: dict, rules: dict | None = None) -> Rule:
    t = _text(e)
    ov = (load_rules() if rules is None else rules).get(e.get("name") or "", {})
    if not t.strip() and not ov:
        return Rule(known=False)
    units: tuple = ()
    m = _UNITS.search(t)
    if cm := _ANY_COMBO.search(t):        # Team Rocket's Energy: 2 in any combination of {P} and {D}
        units = tuple(dict.fromkeys(SYM.get(s, "Colorless") for s in re.findall(r"\{(\w)\}", cm.group(1))))
    elif m:
        units = tuple(SYM.get(s, "Colorless") for s in re.findall(r"\{(\w)\}", m.group(1)))
    elif wm := _WORD_UNITS.search(t):
        units = (wm.group(1).capitalize(),)
    elif (nt := _name_type(e)):
        units = (nt,)
    restriction = "basic" if _BASIC_ONLY.search(t) else None
    if (tm := _TYPE_ONLY.search(t)) and tm.group(1) in SYM:
        restriction = f"type:{SYM[tm.group(1)]}"
    elif _EX_ONLY.search(t):
        restriction = "sub:ex"
    elif om := _OWNER_ONLY.search(t):
        restriction = f"owner:{om.group(1)}"
    harm = next((why for rx, why in _HARM if rx.search(t)), None)
    r = Rule(True, units, bool(_RAINBOW.search(t)), restriction, harm)
    if "provides" in ov:
        r = Rule(True, tuple(ov["provides"]), r.rainbow, r.restriction, r.harm)
    for k in ("rainbow", "restriction", "harm"):
        if k in ov:
            r = _with(r, k, ov[k])
    return r


def _with(r: Rule, k: str, v) -> Rule:
    return Rule(r.known, r.units, v if k == "rainbow" else r.rainbow, v if k == "restriction" else r.restriction, v if k == "harm" else r.harm)


def _colorless_cost(view: "tr.DeckView") -> bool:
    return any("Colorless" in (a.get("cost") or []) for m in view.mons for a in m.get("attacks") or [])


def live(e: dict, view: "tr.DeckView", rule: Rule | None = None) -> tuple[bool, str | None]:
    """(True, None) or (False, why it has no use in this deck)."""
    r = rule or parse(e)
    if not r.known:
        return False, "no card text yet, so its use is unknown (Settings > Catalog > Deck data)"
    if r.harm:
        return False, f"harmful: {r.harm}"
    if r.restriction and view.count(r.restriction) == 0:
        return False, f"needs {tr.describe(r.restriction)}"
    if r.rainbow:
        return True, None
    colored = {u for u in r.units if u != "Colorless"}
    if colored & view.types:
        return True, None
    if "Colorless" in r.units and _colorless_cost(view):
        return True, None
    if "Colorless" in r.units and not colored:
        return False, "no attack in this deck has a Colorless energy cost"
    return False, f"provides only {', '.join(sorted(colored)) or 'nothing'}, the deck plays {', '.join(sorted(view.types))}"


def _score(r: Rule, view: "tr.DeckView") -> float:
    if r.rainbow:
        return 3.5
    return sum(3.0 for u in r.units if u in view.types) + sum(2.0 for u in r.units if u == "Colorless")


def credit(special: list[dict], types: set[str]) -> dict[str, int]:
    """Basic-energy credit per type: each Special card counts once for every deck type it provides (rainbow: all of them)."""
    out: dict[str, int] = {}
    for e in special:
        r = parse(e)
        for t in (types if r.rainbow else {u for u in r.units if u in types}):
            out[t] = out.get(t, 0) + e["quantity"]
    return out


def pick_special(b, pool: list[dict], view: "tr.DeckView", arch: str | None, room: int, jitter=None) -> dict:
    """Add live Special Energy to the builder `b` (it enforces 4 by name and ACE SPEC 1), best first, up to the plan's ceiling
    and `room` cards. Returns {taken, left_out: [{name, reason}]}."""
    ceiling = min(SPECIAL_MAX[tr.plan_for(arch)], max(room, 0))
    cands, left = [], {}
    for e in pool:
        if e.get("supertype") != "Energy" or "Basic" in (e.get("subtypes") or []) or e["quantity"] <= 0:
            continue
        ok, why = live(e, view)
        if not ok:
            left.setdefault(e["name"], why)
        else:
            cands.append(e)
    cands.sort(key=lambda e: (-(_score(parse(e), view) + (0.5 * jitter(e["name"]) if jitter else 0)), e["name"], e["stack_id"]))
    taken = 0
    for e in cands:
        if taken >= ceiling:
            break
        taken += b.add(e, min(COPIES, ceiling - taken))
    names = {e["name"] for e in b.entries()}
    for e in cands:
        if e["name"] not in names:
            left.setdefault(e["name"], "outranked: the Special Energy slots went to better cards")
    return {"taken": taken, "left_out": [{"name": n, "reason": w} for n, w in sorted(left.items()) if not w.startswith("outranked")]}


# ---- acceleration -------------------------------------------------------------------------------------------------------
def accel_types(e: dict) -> set[str] | None:
    """Energy types an accel Trainer attaches (read from {X} symbols / 'Basic Water Energy'); None = any type."""
    t = _text(e)
    found = {SYM[s] for s in re.findall(r"\{(\w)\}", t) if s in SYM and s != "C"}
    found |= set(re.findall(rf"\bBasic ({tr.TYPE_WORDS}) Energy", t))
    return found or None


def accel_reason(e: dict, basic: dict[str, int]) -> str | None:
    """None when the deck has the Basic energy the card needs, else why it is left out."""
    need = accel_types(e)
    if need is None:
        return None
    have = max((basic.get(t, 0) for t in need), default=0)
    if have >= ACCEL_FLOOR:
        return None
    return f"needs {ACCEL_FLOOR} Basic {' or '.join(sorted(need))} energy, the deck has {have}"


def accel_cut(pool: list[dict], view: "tr.DeckView", basic: dict[str, int], arch: str | None, e_try: int) -> int:
    """Energy cards the live accel Trainers let the deck drop: 1 per card, at most ACCEL_MAX_CUT and the plan's accel slots,
    never below ENERGY_MIN in total."""
    plan = tr.PLANS[tr.plan_for(arch)]
    copies = 0
    for e in pool:
        if e.get("supertype") != "Trainer" or e["quantity"] <= 0:
            continue
        r = tr.parse(e)
        if not r.known or "accel" not in r.fx or tr.live_targets(e, view)[0] <= 0 or tr.weak_reason(e, view) or accel_reason(e, basic):
            continue
        copies += min(e["quantity"], tr.max_copies(e, view))
    return max(0, min(ACCEL_MAX_CUT, plan["accel"], copies, e_try - ENERGY_MIN))


# ---- sizing -------------------------------------------------------------------------------------------------------------
def size(base: dict[str, int], total: int, cred: dict[str, int], floors: dict[str, int]) -> dict[str, int]:
    """Per-type Basic counts summing to `total`: the weighted split `base` minus the Special credit, each type kept at
    MIN_BASIC (or its accel floor) when the total allows, the rest to the heaviest types."""
    if not base or total <= 0:
        return {}
    out = {t: max(0, n - cred.get(t, 0)) for t, n in base.items()}
    mins = {t: max(MIN_BASIC, floors.get(t, 0)) for t in out}
    if sum(mins.values()) > total:
        mins = {t: floors.get(t, 0) for t in out}
        if sum(mins.values()) > total:
            mins = {t: 0 for t in out}
    for t in out:
        out[t] = max(out[t], mins[t])
    while sum(out.values()) > total:
        t = max(out, key=lambda k: (out[k] - mins[k], out[k], k))
        out[t] -= 1
    while sum(out.values()) < total:
        t = max(out, key=lambda k: (base[k], k))
        out[t] += 1
    return {t: n for t, n in out.items() if n > 0}
