"""Deck proposals (roadmap Step 8d). Pure: no DB, no network, deterministic.

From the FREE Deck cards (`pool`: entries as built by `services/decks.py`, `quantity` = free copies) build several
candidate 60-card decks around a theme, a level and a power, using the 8b rules and the 8c odds through the injected
`evaluate(deck, entries) -> report` (the service passes `decks._analyse`). Each candidate is built independently from
the whole pool, so candidates may want the same single copy: `clashes` lists those. Nothing is stored here.
Rules: docs/pokemon-deck-rules.md (sections 1, 2, 4, 7, 9)."""
from collections import Counter
from typing import Callable

from app.db.models import ENERGY_TYPES
from app.services.deck_rules import DECK_SIZE, ONE_COPY, RULE_BOX, is_pokemon, stage

POKEMON_TARGET = 14
ENERGY_TRIES = (10, 12, 14)
MIN_PER_TYPE = 4
MID_RULE_BOX = 3
TRAINER_ORDER = {"Supporter": 0, "Item": 1, "Pokémon Tool": 2, "Stadium": 3}
TRAINER_MAX = {"Supporter": 3, "Item": 4, "Pokémon Tool": 2, "Stadium": 2}   # copies per name
KIND_MAX = {"Pokémon Tool": 2, "Stadium": 2}                                  # total cards of the kind
Evaluate = Callable[[dict, list[dict]], dict]


def _is_rule_box(e: dict) -> bool:
    return bool(set(e.get("subtypes") or []) & RULE_BOX) or e["name"].endswith(" ex")


def _allowed(e: dict, level: str, power: str) -> bool:
    s = stage(e)
    if s is None or (level == "beginner" and (s > 0 or e.get("abilities"))) or (level == "intermediate" and s > 1):
        return False
    return not (power == "casual" and _is_rule_box(e))


def detect_theme(theme: str | None, pool: list[dict]) -> tuple[str, str | None]:
    """('type', 'Fire') | ('name', 'charizard') | ('keyword', 'vmax') | ('auto', None)."""
    t = (theme or "").strip()
    if not t:
        return "auto", None
    for et in ENERGY_TYPES:
        if et.lower() == t.lower():
            return "type", et
    low = t.lower()
    if any(is_pokemon(e) and low in e["name"].lower() for e in pool):
        return "name", low
    return "keyword", low


def _root(e: dict, by_name: dict[str, dict]) -> str:
    seen, cur = set(), e
    while cur.get("evolves_from") and cur["evolves_from"].lower() in by_name and cur["name"].lower() not in seen:
        seen.add(cur["name"].lower())
        cur = by_name[cur["evolves_from"].lower()]
    return cur["name"].lower()


def _lines(pool: list[dict], level: str, power: str) -> dict[str, list[dict]]:
    """Eligible Pokémon grouped into evolution lines (by name across sets, never by set)."""
    mons = [e for e in pool if is_pokemon(e) and e["quantity"] > 0]
    by_name = {e["name"].lower(): e for e in mons}
    lines: dict[str, list[dict]] = {}
    for e in mons:
        if _allowed(e, level, power):
            lines.setdefault(_root(e, by_name), []).append(e)
    return {k: v for k, v in lines.items() if any(stage(m) == 0 for m in v)}   # a line needs its Basic to be playable


def _matches(line: list[dict], kind: str, val: str | None) -> bool:
    if kind == "type":
        return any(val in (m.get("types") or []) for m in line)
    if kind == "name":
        return any(val in m["name"].lower() for m in line)
    if kind == "keyword":
        return any(val in m["name"].lower() or val in " ".join(m.get("subtypes") or []).lower() for m in line)
    return True


def _line_score(line: list[dict], power: str) -> float:
    copies = sum(m["quantity"] for m in line)
    value = sum(m.get("value") or 0 for m in line) / 1000
    return copies + (value if power != "casual" else 0) + (2 if any(stage(m) and stage(m) > 0 for m in line) else 0)


class _Build:
    """Running deck: picks copies from the pool while keeping the hard rules (4 by name, one-copy subtypes, free copies)."""

    def __init__(self, power: str):
        self.power, self.qty, self.ent = power, Counter(), {}
        self.names, self.sub, self.kind, self.box = Counter(), Counter(), Counter(), 0

    def room(self, e: dict, kind: str | None = None) -> int:
        n = min(e["quantity"] - self.qty[e["stack_id"]], 4 - self.names[e["name"]])
        for s in ONE_COPY:
            if s in (e.get("subtypes") or []):
                n = min(n, 1 - self.sub[s])
        if "Prism Star" in (e.get("subtypes") or []):
            n = min(n, 1)
        if kind in KIND_MAX:
            n = min(n, KIND_MAX[kind] - self.kind[kind])
        cap = {"casual": 0, "mid": MID_RULE_BOX}.get(self.power)
        if cap is not None and _is_rule_box(e):
            n = min(n, cap - self.box)
        return max(n, 0)

    def add(self, e: dict, n: int, kind: str | None = None) -> int:
        n = min(n, self.room(e, kind))
        if n <= 0:
            return 0
        self.qty[e["stack_id"]] += n
        self.ent[e["stack_id"]] = e
        self.names[e["name"]] += n
        for s in ONE_COPY:
            if s in (e.get("subtypes") or []):
                self.sub[s] += n
        if kind in KIND_MAX:
            self.kind[kind] += n
        if _is_rule_box(e):
            self.box += n
        return n

    def count(self, pred=lambda e: True) -> int:
        return sum(n for sid, n in self.qty.items() if pred(self.ent[sid]))

    def entries(self) -> list[dict]:
        return [{**self.ent[sid], "quantity": n} for sid, n in self.qty.items()]


def _add_line(b: _Build, line: list[dict], target: int) -> None:
    by_stage = {s: sorted([m for m in line if stage(m) == s], key=lambda m: -m["quantity"]) for s in (0, 1, 2)}
    got = {0: 0, 1: 0, 2: 0}
    for s, cap in ((0, 4), (1, 3), (2, 2)):
        limit = cap if s == 0 else min(cap, got[s - 1])
        for m in by_stage[s]:
            if b.count(is_pokemon) >= target or got[s] >= limit:
                break
            got[s] += b.add(m, min(limit - got[s], target - b.count(is_pokemon)))


def _trainers(b: _Build, pool: list[dict], budget: int) -> None:
    def kind(e):
        return next((k for k in TRAINER_ORDER if k in (e.get("subtypes") or [])), "Item")
    cands = sorted((e for e in pool if e.get("supertype") == "Trainer" and e["quantity"] > 0),
                   key=lambda e: (TRAINER_ORDER[kind(e)], -(e.get("value") or 0) if b.power != "casual" else e["name"], e["name"]))
    for e in cands:
        if budget <= 0:
            break
        k = kind(e)
        budget -= b.add(e, min(TRAINER_MAX[k], budget), k)


def _split_energy(mons: list[dict], total: int) -> dict[str, int]:
    """Basic energy per type, weighted by the attack costs of the chosen Pokémon (Colorless is flexible, ignored)."""
    w: Counter = Counter()
    for m in mons:
        costs = [t for a in m.get("attacks") or [] for t in a.get("cost") or [] if t in ENERGY_TYPES]
        for t in costs or [t for t in m.get("types") or [] if t in ENERGY_TYPES]:
            w[t] += m["quantity"]
    if not w or total <= 0:
        return {}
    types = [t for t, _ in w.most_common()]
    while len(types) > 1 and total < MIN_PER_TYPE * len(types):
        types.pop()   # too little room: drop the least needed type
    out = {t: min(MIN_PER_TYPE, total // len(types)) for t in types}
    rest, wsum = total - sum(out.values()), sum(w[t] for t in types)
    shares = {t: rest * w[t] / wsum for t in types}
    for t in types:
        out[t] += int(shares[t])
    for t in sorted(types, key=lambda t: shares[t] - int(shares[t]), reverse=True)[:total - sum(out.values())]:
        out[t] += 1
    return out


def _score(rep: dict) -> tuple:
    pt = rep.get("playtest") or {}
    odds = 0.5 * pt.get("p_basic_opening", 0) + 0.5 * pt.get("p_energy_turn2", 0)
    return (rep["ready"], round(odds - 0.02 * len(rep["warnings"]), 4))


def _build(anchor: str, order: list[str], lines: dict[str, list[dict]], pool: list[dict], level: str, power: str,
           e_try: int, evaluate: Evaluate, meta: dict) -> dict:
    b = _Build(power)
    for key in [anchor] + [k for k in order if k != anchor]:
        if b.count(is_pokemon) >= POKEMON_TARGET:
            break
        _add_line(b, lines[key], POKEMON_TARGET)
    _trainers(b, pool, max(DECK_SIZE - b.count() - e_try, 0))
    energy = _split_energy(b.entries(), DECK_SIZE - b.count())
    deck = {**meta, "energy": energy}
    ents = b.entries()
    rep = evaluate(deck, ents)
    return {"deck": deck, "entries": ents, "report": rep}


def propose(pool: list[dict], theme: str | None, level: str, power: str, count: int, evaluate: Evaluate) -> dict:
    """Up to `count` candidates + the single-copy clashes between them + plain-language notes."""
    notes: list[str] = []
    kind, val = detect_theme(theme, pool)
    lines = _lines(pool, level, power)
    if kind == "auto":
        tally: Counter = Counter()
        for ln in lines.values():
            for t in {t for m in ln for t in (m.get("types") or []) if t in ENERGY_TYPES}:
                tally[t] += sum(m["quantity"] for m in ln)
        if tally:
            kind, val = "type", tally.most_common(1)[0][0]
            notes.append(f"No theme given: {val} is the best supplied type")
    themed = {k: v for k, v in lines.items() if _matches(v, kind, val)}
    if kind == "type":   # Colorless Pokémon support any type theme
        themed.update({k: v for k, v in lines.items() if all(set(m.get("types") or []) <= {"Colorless"} for m in v)})
    if not themed:
        return {"candidates": [], "clashes": [], "notes": notes + [f"No playable Basic-led line matches '{theme or 'any'}' at {level} / {power} in the free cards"]}
    skipped = len({e["name"] for e in pool if is_pokemon(e)}) - sum(len({m['name'] for m in v}) for v in lines.values())
    if skipped > 0:
        notes.append(f"{skipped} Pokémon names left out by level / power limits or a missing Basic")
    if not all(e.get("has_data", True) for e in pool if is_pokemon(e)):
        notes.append("Some cards lack evolution / attack data (re-import their sets): lines and energy split are approximate")
    order = sorted(themed, key=lambda k: (-_line_score(themed[k], power), k))
    label = val.capitalize() if kind == "name" else val if kind == "type" else (theme or "Mixed")
    cands: list[dict] = []
    for i, anchor in enumerate(order[:count]):
        best = None
        for e_try in ENERGY_TRIES:
            meta = {"name": f"{label} · {next(m for m in themed[anchor] if stage(m) == 0)['name']} {i + 1}", "level": level, "power": power, "theme": theme or label}
            c = _build(anchor, order, themed, pool, level, power, e_try, evaluate, meta)
            if best is None or _score(c["report"]) > _score(best["report"]):
                best = c
        cands.append(best)
    if len(order) < count:
        notes.append(f"Only {len(order)} distinct line(s) fit: {len(order)} candidate(s) instead of {count}")
    use: dict[str, dict] = {}
    for i, c in enumerate(cands):
        for e in c["entries"]:
            u = use.setdefault(e["stack_id"], {"name": e["name"], "free": next(p["quantity"] for p in pool if p["stack_id"] == e["stack_id"]), "wanted": {}})
            u["wanted"][i] = e["quantity"]
    clashes = [{"stack_id": sid, **u} for sid, u in use.items() if sum(u["wanted"].values()) > u["free"]]
    return {"candidates": cands, "clashes": sorted(clashes, key=lambda c: c["name"]), "notes": notes}
