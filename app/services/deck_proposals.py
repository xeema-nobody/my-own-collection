"""Deck proposals v2 (roadmap Step 8d + 8f B). Pure: no DB, no network, deterministic.

From the FREE Deck cards (`pool`: entries as built by `services/decks.py`, `quantity` = free copies) build candidate
60-card decks in different shapes (evolution engine, basic beatdown, balanced) around a theme, a level and a power,
judged by the 8b rules and the 8c odds through the injected `evaluate(deck, entries) -> report`. Each candidate is
built independently from the whole pool, so candidates may want the same single copy: `clashes` lists those.
Rules: docs/pokemon-deck-rules.md (sections 1, 2, 4, 7, 9, 10). Nothing is stored here."""
import re
from collections import Counter
from typing import Callable

from app.db.models import ENERGY_TYPES
from app.services import deck_trainers as tr
from app.services.deck_rules import DECK_SIZE, ONE_COPY, RULE_BOX, is_pokemon, stage

MID_RULE_BOX = 3
REACH = {"beginner": 3, "intermediate": 3, "advanced": 5}      # most energy an attack may cost for the level
BASIC_GATE = 0.90                                                # P(Basic in the opening 7) a candidate aims for
BOUNDS = {"T": (20, 26)}
ARCH = {   # label, Pokémon target, energy tries (the Trainer slots take what is left, 20-26)
    "evolution": {"label": "Evolution engine", "p": 18, "e": (12, 14)},
    "beatdown": {"label": "Basic beatdown", "p": 20, "e": (14, 16)},
    "balanced": {"label": "Balanced", "p": 19, "e": (12, 14, 16)},
}
ORDER = ("evolution", "beatdown", "balanced")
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


# ---- single cards -------------------------------------------------------------------------------------------------
def _damage(a: dict) -> int:
    m = re.search(r"\d+", str(a.get("damage") or ""))
    return int(m.group()) if m else (10 if a.get("effect") else 0)


def fits(e: dict, types: set[str]) -> bool:
    """The card's own types are all payable by the deck's energy types (Colorless fits anywhere)."""
    own = {t for t in (e.get("types") or []) if t != "Colorless"}
    return own <= types


def _castable(a: dict, types: set[str], cap: int) -> bool:
    cost = a.get("cost") or []
    return len(cost) <= cap and all(t == "Colorless" or t in types for t in cost)


def attack_score(e: dict, types: set[str], cap: int) -> float:
    """Best damage per energy of an attack the deck can pay; -1 = no castable attack (a dead Pokémon), 0 = no data."""
    atks = e.get("attacks") or []
    if not atks:
        return 0.0 if not e.get("has_data", True) else -1.0
    ok = [a for a in atks if _castable(a, types, cap)]
    return max((_damage(a) / max(len(a.get("cost") or []), 1) for a in ok), default=-1.0)


def _best_attack(e: dict, types: set[str], cap: int) -> dict | None:
    ok = [a for a in e.get("attacks") or [] if _castable(a, types, cap)]
    return max(ok, key=lambda a: (_damage(a) / max(len(a.get("cost") or []), 1), _damage(a)), default=None)


def _hp(e: dict) -> int:
    m = re.search(r"\d+", str(e.get("hp") or ""))
    return int(m.group()) if m else 0


def _print_key(e: dict, types: set[str], cap: int) -> tuple:
    """Best print first: damage per energy, HP, newer regulation mark, more copies, then a stable tie-break."""
    return (-attack_score(e, types, cap), -_hp(e), _neg(e.get("regulation_mark")), -e["quantity"], e["stack_id"])


def _neg(mark: str | None) -> tuple:
    return tuple(-ord(c) for c in (mark or ""))


# ---- lines ---------------------------------------------------------------------------------------------------------
class Cards:
    """The pool seen from one deck type: castable prints per Pokémon name, evolution chains, ranked."""

    def __init__(self, pool: list[dict], types: set[str], level: str, power: str):
        self.types, self.level, self.power = types, level, power
        self.cap = REACH[level]
        self.by_name: dict[str, list[dict]] = {}
        self.links: dict[str, set[str]] = {}
        for e in pool:
            if not is_pokemon(e) or e["quantity"] <= 0:
                continue
            self.links.setdefault(e["name"].lower(), set()).update([e["evolves_from"].lower()] if e.get("evolves_from") else [])
            if _allowed(e, level, power) and fits(e, types) and attack_score(e, types, self.cap) >= 0:
                self.by_name.setdefault(e["name"].lower(), []).append(e)
        for v in self.by_name.values():
            v.sort(key=lambda e: _print_key(e, types, self.cap))
        self.chains = self._chains()

    def avail(self, name: str) -> int:
        return min(4, sum(e["quantity"] for e in self.by_name.get(name, [])))

    def _chains(self) -> list[list[str]]:
        out: list[list[str]] = []

        def back(name: str, seen: tuple) -> list[list[str]]:
            e = self.by_name[name][0]
            if stage(e) == 0:
                return [[name]]
            res = []
            for pre in self.links.get(name, ()):
                if pre in self.by_name and pre not in seen:
                    res += [c + [name] for c in back(pre, seen + (name,))]
            return res
        for name in self.by_name:
            out += back(name, ())
        return sorted(out, key=lambda c: (-self.chain_score(c), c))

    def top(self, chain: list[str]) -> dict:
        return self.by_name[chain[-1]][0]

    def counts(self, chain: list[str]) -> list[int]:
        want = {1: (4,), 2: (4, 3), 3: (4, 3, 2)}[len(chain)]
        have = [self.avail(n) for n in chain]
        out = [min(w, h) for w, h in zip(want, have)]
        for i in range(1, len(out)):
            out[i] = min(out[i], out[i - 1])   # never more evolutions than the stage below can feed
        return out

    def chain_score(self, chain: list[str]) -> float:
        t = self.top(chain)
        a = max(attack_score(t, self.types, self.cap), 0)
        s = a + _hp(t) / 20 + 0.3 * sum(self.counts(chain)) + (1 if t.get("abilities") else 0)
        if self.level != "beginner":
            s += 3 * (len(chain) - 1)
        if self.power != "casual":
            s += (t.get("value") or 0) / 10000
        return round(s, 4)

    def root(self, chain: list[str]) -> str:
        return chain[0]


def _type_of(e: dict) -> str | None:
    return next((t for t in e.get("types") or [] if t in ENERGY_TYPES), None)


def _theme_chains(c: Cards, kind: str, val: str | None) -> list[list[str]]:
    if kind == "name":
        return [ch for ch in c.chains if any(val in n for n in ch)]
    if kind == "keyword":
        return [ch for ch in c.chains if any(val in n or val in " ".join(c.by_name[n][0].get("subtypes") or []).lower() for n in ch)]
    return c.chains


# ---- running deck ---------------------------------------------------------------------------------------------------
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
        if kind in tr.KIND_MAX:
            n = min(n, tr.KIND_MAX[kind] - self.kind[kind])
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
        if kind in tr.KIND_MAX:
            self.kind[kind] += n
        if _is_rule_box(e):
            self.box += n
        return n

    def count(self, pred=lambda e: True) -> int:
        return sum(n for sid, n in self.qty.items() if pred(self.ent[sid]))

    def entries(self) -> list[dict]:
        return [{**self.ent[sid], "quantity": n} for sid, n in self.qty.items()]


def _add_name(b: _Build, c: Cards, name: str, want: int) -> int:
    """`want` copies of one Pokémon name: best print first, the next print tops up (2 + 2 of two prints is fine)."""
    got = 0
    for e in c.by_name.get(name, []):
        if got >= want:
            break
        got += b.add(e, want - got)
    return got


def _add_chain(b: _Build, c: Cards, chain: list[str], limit: int) -> int:
    total = 0
    for name, n in zip(chain, c.counts(chain)):
        total += _add_name(b, c, name, min(n, limit - total)) if total < limit else 0
    return total


def _fill_basics(b: _Build, c: Cards, extra: int, avoid: set[str]) -> int:
    """`extra` more Basic Pokémon copies, best attackers first (lifts the Basic opening odds)."""
    basics = sorted((n for n, v in c.by_name.items() if stage(v[0]) == 0),
                    key=lambda n: (n in avoid, -attack_score(c.by_name[n][0], c.types, c.cap), n))
    got = 0
    for n in basics:
        if got >= extra:
            break
        got += _add_name(b, c, n, min(4, extra - got))
    return got


def _split_energy(mons: list[dict], total: int, types: set[str]) -> dict[str, int]:
    """Basic energy per type, weighted by the attack costs of the chosen Pokémon (Colorless is flexible, ignored)."""
    w: Counter = Counter()
    for m in mons:
        costs = [t for a in m.get("attacks") or [] for t in a.get("cost") or [] if t in types]
        for t in costs or [t for t in m.get("types") or [] if t in types]:
            w[t] += m["quantity"]
    if not w or total <= 0:
        return {}
    ts = [t for t, _ in w.most_common()]
    while len(ts) > 1 and total < 4 * len(ts):
        ts.pop()
    out = {t: min(4, total // len(ts)) for t in ts}
    rest, wsum = total - sum(out.values()), sum(w[t] for t in ts)
    shares = {t: rest * w[t] / wsum for t in ts}
    for t in ts:
        out[t] += int(shares[t])
    for t in sorted(ts, key=lambda t: shares[t] - int(shares[t]), reverse=True)[:total - sum(out.values())]:
        out[t] += 1
    return out


def _score(rep: dict) -> tuple:
    pt = rep.get("playtest") or {}
    odds = 0.5 * pt.get("p_basic_opening", 0) + 0.5 * pt.get("p_energy_turn2", 0)
    return (rep["ready"], pt.get("p_basic_opening", 0) >= BASIC_GATE, round(odds - 0.02 * len(rep["warnings"]), 4))


# ---- plans and candidates -----------------------------------------------------------------------------------------
def _plans(c: Cards, kind: str, val: str | None, want: int) -> list[dict]:
    """Distinct (archetype, main chain, support chain) plans; a main line already used is skipped when another exists."""
    themed = _theme_chains(c, kind, val)
    evo = [ch for ch in themed if len(ch) >= 2]
    basics = [ch for ch in c.chains if len(ch) == 1]
    used_main: set[str] = set()
    plans: list[dict] = []

    def fresh(chains, k=0):
        pick = [ch for ch in chains if c.root(ch) not in used_main]
        return (pick or chains)[k] if (pick or chains) else None
    for arch in ORDER * 2:
        if len(plans) >= want:
            break
        if arch == "evolution":
            main = fresh(evo)
        elif arch == "beatdown":
            main = fresh([ch for ch in themed if len(ch) == 1] or basics)
        else:
            main = fresh([ch for ch in themed if len(ch) >= 2] or themed)
        if main is None or any(p["main"] == main for p in plans):
            continue
        if arch in ("evolution", "balanced") and any(p["arch"] == arch for p in plans):
            continue
        plans.append({"arch": arch, "main": main})
        used_main.add(c.root(main))
    return plans


def _build(plan: dict, c: Cards, pool: list[dict], e_try: int, extra: int, evaluate: Evaluate, meta: dict, avoid: set[str]) -> dict | None:
    arch = ARCH[plan["arch"]]
    b = _Build(c.power)
    main = plan["main"]
    _add_chain(b, c, main, arch["p"])
    pref = [ch for ch in c.chains if ch != main and c.root(ch) != c.root(main)]
    if plan["arch"] == "beatdown":
        pref = [ch for ch in pref if len(ch) == 1] or pref
        order = lambda ch: (bool(set(ch) & avoid),)                      # noqa: E731
    else:   # evolution lines support evolution lines; cards an earlier candidate already used come last
        order = lambda ch: (bool(set(ch) & avoid), len(ch) < 2)          # noqa: E731
    pref.sort(key=order)             # stable: the score order stays inside a group
    for ch in pref:
        if b.count(is_pokemon) >= arch["p"]:
            break
        _add_chain(b, c, ch, arch["p"] - b.count(is_pokemon))
    room = max(0, 20 - b.count(is_pokemon))
    if extra and not room:
        return None                    # the Pokémon range is full: more Basics would only duplicate a variant
    if extra:
        _fill_basics(b, c, min(extra, room), avoid)
    mons = b.entries()
    p = b.count(is_pokemon)
    budget = min(max(DECK_SIZE - p - e_try, BOUNDS["T"][0]), BOUNDS["T"][1])
    ctx = {"types": c.types, "names": [e["name"] for e in mons if is_pokemon(e)],
           "subtypes": {s for e in mons for s in e.get("subtypes") or []}, "has_evo": any(stage(e) for e in mons)}
    picked = tr.pick(b, pool, ctx, budget, c.power)
    energy = _split_energy(b.entries(), DECK_SIZE - b.count(), c.types)
    deck = {**meta, "energy": energy}
    ents = b.entries()
    return {"deck": deck, "entries": ents, "report": evaluate(deck, ents), "roles": picked["roles"], "dead": picked["dead"],
            "extra": extra, "e_try": e_try}


def _why(plan: dict, cand: dict, c: Cards) -> list[str]:
    ents = cand["entries"]
    out = [ARCH[plan["arch"]]["label"]]
    main = plan["main"]
    cnt = "-".join(str(sum(e["quantity"] for e in ents if e["name"].lower() == n)) for n in main)
    t = c.top(main)
    a = _best_attack(t, c.types, c.cap)
    line = f"{' → '.join(c.by_name[n][0]['name'] for n in main)} ({cnt})"
    out.append(f"Main line {line}" + (f": {a['name']} {_damage(a)} damage for {len(a.get('cost') or [])} energy" if a and _damage(a) else ""))
    mons = [e for e in ents if is_pokemon(e)]
    basics = sum(e["quantity"] for e in mons if stage(e) == 0)
    out.append(f"{sum(e['quantity'] for e in mons)} Pokémon, {basics} of them Basic")
    r = cand["roles"]
    ts = sum(r.values())
    parts = [f"{r['core']} draw / search" if r["core"] else None, f"{r['switch']} switch" if r["switch"] else None,
             f"{r['recover']} recovery" if r["recover"] else None, f"{r['tool']} tool" if r["tool"] else None,
             f"{r['stadium']} stadium" if r["stadium"] else None]
    out.append(f"{ts} Trainers: " + ", ".join(p for p in parts if p) + (f", {r['other']} other" if r["other"] else ""))
    en = cand["deck"]["energy"]
    out.append(f"{sum(en.values())} Basic energy: " + ", ".join(f"{n} {t}" for t, n in en.items()))
    return out


def one_card_away(pool: list[dict], kind: str, val: str | None, limit: int = 10) -> list[dict]:
    """Evolved Pokémon in the pool whose pre-evolution is not (Masquerain without Surskit): what to add to use them."""
    names = {e["name"].lower() for e in pool if is_pokemon(e)}
    got: dict[str, dict] = {}
    for e in pool:
        pre = e.get("evolves_from")
        if not is_pokemon(e) or not pre or pre.lower() in names or pre.lower().endswith("fossil") or e["quantity"] <= 0:
            continue
        if kind == "type" and val not in (e.get("types") or []):
            continue
        h = got.setdefault(e["name"], {"name": e["name"], "needs": pre, "copies": 0, "type": _type_of(e)})
        h["copies"] += e["quantity"]
    return sorted(got.values(), key=lambda h: (-h["copies"], h["name"]))[:limit]


def propose(pool: list[dict], theme: str | None, level: str, power: str, count: int, evaluate: Evaluate) -> dict:
    """Up to `count` candidates + the single-copy clashes between them + plain-language notes + one-card-away hints."""
    notes: list[str] = []
    kind, val = detect_theme(theme, pool)
    mons = [e for e in pool if is_pokemon(e) and e["quantity"] > 0]
    hints = one_card_away(pool, kind, val)

    def cards_for(t: str) -> Cards:
        return Cards(pool, {t}, level, power)
    if kind == "type":
        dtype = val
    else:   # best supplied type: the top two line scores of each type
        best: dict[str, float] = {}
        for t in ENERGY_TYPES:
            cc = cards_for(t)
            chains = _theme_chains(cc, kind, val)
            if chains:
                best[t] = sum(sorted((cc.chain_score(ch) for ch in chains), reverse=True)[:2])
        dtype = max(best, key=lambda t: (best[t], t)) if best else None
        if dtype and kind == "auto":
            notes.append(f"No theme given: {dtype} is the best supplied type")
    if dtype is None:
        return {"candidates": [], "clashes": [], "notes": notes + [f"No playable Basic-led line matches '{theme or 'any'}' at {level} / {power} in the free cards"], "hints": hints}
    c = cards_for(dtype)
    themed = _theme_chains(c, kind, val)
    if not themed:
        return {"candidates": [], "clashes": [], "notes": notes + [f"No playable Basic-led line matches '{theme or 'any'}' at {level} / {power} in the free cards"], "hints": hints}
    usable = {n for ch in c.chains for n in ch}
    skipped = len({e["name"] for e in mons}) - len({e["name"] for n in usable for e in c.by_name[n]})
    if skipped > 0:
        notes.append(f"{skipped} Pokémon names left out (other type, level / power limit, no attack the deck can pay, or a missing pre-evolution)")
    if not all(e.get("has_data", True) for e in mons):
        notes.append("Some cards lack evolution / attack data (Settings > Catalog > Deck data): lines and energy split are approximate")
    plans = _plans(c, kind, val, count)
    label = val.capitalize() if kind == "name" else dtype
    cands: list[dict] = []
    avoid: set[str] = set()
    for i, plan in enumerate(plans):
        best = None
        arch = ARCH[plan["arch"]]
        for e_try in arch["e"]:
            for extra in (0, 2, 4):
                meta = {"name": f"{label} · {arch['label']} · {c.by_name[plan['main'][-1]][0]['name']}", "level": level, "power": power, "theme": theme or label}
                cand = _build(plan, c, pool, e_try, extra, evaluate, meta, avoid)
                if cand is None:
                    continue
                if best is None or _score(cand["report"]) > _score(best["report"]):
                    best = cand
                if cand["report"]["ready"] and (cand["report"].get("playtest") or {}).get("p_basic_opening", 0) >= BASIC_GATE:
                    break
            else:
                continue
            break
        avoid |= {e["name"].lower() for e in best["entries"] if is_pokemon(e)}
        best["archetype"] = plan["arch"]
        best["why"] = _why(plan, best, c)
        cands.append(best)
    if len(cands) < count:
        notes.append(f"Only {len(cands)} distinct shape(s) fit: {len(cands)} candidate(s) instead of {count}")
    use: dict[str, dict] = {}
    for i, cand in enumerate(cands):
        for e in cand["entries"]:
            u = use.setdefault(e["stack_id"], {"name": e["name"], "free": next(p["quantity"] for p in pool if p["stack_id"] == e["stack_id"]), "wanted": {}})
            u["wanted"][i] = e["quantity"]
    clashes = [{"stack_id": sid, **u} for sid, u in use.items() if sum(u["wanted"].values()) > u["free"]]
    return {"candidates": cands, "clashes": sorted(clashes, key=lambda x: x["name"]), "notes": notes, "hints": hints}
