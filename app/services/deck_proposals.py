"""Deck proposals v2 (roadmap Step 8d + 8f B). Pure: no DB, no network, deterministic.

From the FREE Deck cards (`pool`: entries as built by `services/decks.py`, `quantity` = free copies) build candidate
60-card decks in different shapes (evolution engine, basic beatdown, balanced) around a theme, a level and a power,
judged by the 8b rules and the 8c odds through the injected `evaluate(deck, entries) -> report`. Each candidate is
built independently from the whole pool, so candidates may want the same single copy: `clashes` lists those.
Rules: docs/pokemon-deck-rules.md (sections 1, 2, 4, 7, 9, 10). Nothing is stored here."""
import random
import re
from math import comb
from collections import Counter
from typing import Callable

from app.db.models import ENERGY_TYPES
from app.services import deck_pokemon as pm
from app.services import deck_energy as de
from app.services import deck_trainers as tr
from app.services.playtest import p_basic as pt_basic
from app.services.deck_rules import DECK_SIZE, ONE_COPY, RULE_BOX, is_pokemon, stage

MID_RULE_BOX = 3
REACH = {"beginner": 3, "intermediate": 3, "advanced": 5}      # most energy an attack may cost for the level
BASIC_GATE = 0.90                                                # P(Basic in the opening 7) a candidate aims for
BOUNDS = {"T": (14, 26)}                                         # 12.31 L5: the Trainer floor drops from 20; what no Trainer fills becomes Pokémon copies (SHORT_P_MAX)
SHORT_P_MAX = 26                                                 # Pokémon the fill may reach when relevant Trainers run out
TRAINER_NOTE = 20                                                # under this many Trainers the why-list says why
POKEMON_MAX = 20                                                 # 12.19 F1: the odds repair may go to REPAIR_MAX_P Pokémon and REPAIR_MIN_T Trainers
REPAIR_MAX_P, REPAIR_MIN_T = 22, 14
THIN_SUPPLY = 12                                                 # 12.21 G4: below this many good Pokémon the weak-Basic cap does not apply
TRIM_STEPS = 3                                                   # 12.21 G1b: at most this many one-step line shrinks
ENERGY_FLOOR = 0.88                                              # 12.21 G1: a repaired variant may not drop P(energy by turn 2) below this
BASIC_ENERGY_NOTE = 0.80                                         # 12.29 K3: P(Basic and energy in the opening) under this is named in the why-list
ENERGY_MAX = 16                                                  # Basic + Special energy never above this (12.19 F5)
ARCH = {   # label, (Pokémon target, extra Basics) options in preference order, energy tries (Trainers take what is left, 20-26)
    "evolution": {"label": "Evolution engine", "p": ((16, 0), (18, 0), (16, 3), (14, 4)), "e": (12, 14), "lines": 3},
    "beatdown": {"label": "Basic beatdown", "p": ((18, 0), (20, 0), (16, 3)), "e": (14, 16), "lines": 0},
    "balanced": {"label": "Balanced", "p": ((17, 0), (19, 0), (17, 3)), "e": (12, 14, 16), "lines": 2},
    "dual": {"label": "Two-type engine", "p": ((17, 0), (19, 0), (17, 3)), "e": (12, 14, 16), "lines": 3},
}
TOP_TYPES = 3
MIN_LINE_CARDS, MIN_EVOLVED, MIN_MAIN_EVOLVED = 9, 5, 3             # 12.31 L3 (tuned from 10 / 6, which drops every complete 4-3-2 deck): line cards, evolved cards, evolved cards of the main line
RESERVE = 3                                                      # plans beyond `count` kept as fallbacks when one is dropped
PENALTY = {"type": 3.0, "arch": 0.25, "root": 10.0}           # arch: share of the score lost per earlier pick of the same archetype (12.31 L7)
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


def _value(a: dict, w: float = 1.0) -> float:
    """Attack damage after its effects (D3); `w` scales how much the effects count (1 = full, 0 = plain damage). A text-only attack counts 10 first."""
    plain = float(_damage(a))
    return plain + (pm.attack_value(a, floor_text=10) - plain) * w


def _rate(a: dict, w: float = 1.0) -> float:
    """Value per energy, scaled by how much of a KO threat the attack is (12.21 G3: a cheap 30-damage poke does not make a main line)."""
    v = _value(a, w)
    return v / max(len(a.get("cost") or []), 1) * pm.ko_factor(v)


def attack_score(e: dict, types: set[str], cap: int, w: float = 1.0) -> float:
    """Best value per energy of an attack the deck can pay; -1 = no castable attack (a dead Pokémon), 0 = no data."""
    atks = e.get("attacks") or []
    if not atks:
        return 0.0 if not e.get("has_data", True) else -1.0
    ok = [a for a in atks if _castable(a, types, cap)]
    return max((_rate(a, w) for a in ok), default=-1.0)


def _best_attack(e: dict, types: set[str], cap: int) -> dict | None:
    ok = [a for a in e.get("attacks") or [] if _castable(a, types, cap)]
    return max(ok, key=lambda a: (_rate(a), _value(a)), default=None)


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

    def __init__(self, pool: list[dict], types: set[str], level: str, power: str, env: dict | None = None):
        self.types, self.level, self.power = types, level, power
        env = env or {}
        self.switch_ok, self.evo_search = bool(env.get("switch_ok")), bool(env.get("evo_search"))
        self.cap = REACH[level]
        self.by_name: dict[str, list[dict]] = {}
        self.junk: dict[str, list[dict]] = {}
        self.links: dict[str, set[str]] = {}
        seen = Counter()
        for e in pool:
            if is_pokemon(e) and e["quantity"] > 0:
                if t0 := _type_of(e):
                    seen[t0] += e["quantity"]
        # the pool's most common types: a proxy for the opponents' weaknesses (12.13)
        self.top_types = [t for t, _ in sorted(seen.items(), key=lambda x: (-x[1], x[0]))[:3]]
        evolved = {e["evolves_from"].lower() for e in pool if is_pokemon(e) and e["quantity"] > 0 and e.get("evolves_from")}
        for e in pool:
            if not is_pokemon(e) or e["quantity"] <= 0:
                continue
            self.links.setdefault(e["name"].lower(), set()).update([e["evolves_from"].lower()] if e.get("evolves_from") else [])
            if not (_allowed(e, level, power) and fits(e, types)):
                continue
            nm = e["name"].lower()
            if pm.is_junk(e, types, nm in evolved):
                self.junk.setdefault(nm, []).append(e)      # only for the opening odds, never a line
            elif attack_score(e, types, self.cap) >= 0:
                self.by_name.setdefault(nm, []).append(e)
        for nm in [n for n in self.junk if n in self.by_name]:      # one good print makes the name a real Pokémon
            self.by_name[nm].extend(self.junk.pop(nm))
        for v in self.by_name.values():
            v.sort(key=lambda e: _print_key(e, types, self.cap))
        self.weak_ids: set[str] = set()          # 12.33 M1: prints far below the name's best (roots and mid stages exempt): not copies of it
        for nm, v in self.by_name.items():
            vals = [self._print_val(e) for e in v]
            if nm in evolved or max(vals, default=0) <= 0:
                continue
            self.weak_ids |= {e["stack_id"] for e, x in zip(v, vals) if x < pm.PRINT_MIN * max(vals)}
            v.sort(key=lambda e: (e["stack_id"] in self.weak_ids, -self._print_val(e)))     # stable: best value first, weak prints last
        self._plain: dict[str, float] = {}
        supply = sum(self.avail(n) for n, v in self.by_name.items() if stage(v[0]) or pm.real_attacker(v[0], types, self.cap, pm.PLAIN_MIN))
        self.thin = supply < THIN_SUPPLY             # too few good Pokémon to be picky: weak Basics stay plain filler (F rules)
        self.weak: set[str] = set()
        self._raw = self._chains(evolved)
        self.chains = sorted(self._raw, key=lambda c: (-self.chain_score(c), c))

    def filler_ok(self, name: str) -> bool:
        """A plain Basic may stand alone (12.21 G4): a real attacker / valued Ability. A thin pool also takes any Basic with 2+ copies."""
        return pm.real_attacker(self.by_name[name][0], self.types, self.cap) or (self.thin and self.avail(name) >= 2)

    def solid(self, name: str) -> bool:
        """A plain Basic worth a normal slot (12.29 K1): an attack worth PLAIN_MIN or more, a valued Ability, or a thin pool's 2+ copies.
        The 40-59 ones are `weak`: capped, only for the opening odds."""
        return pm.real_attacker(self.by_name[name][0], self.types, self.cap, pm.PLAIN_MIN) or (self.thin and self.avail(name) >= 2)

    def _print_val(self, e: dict) -> float:
        a = _best_attack(e, self.types, self.cap)
        return _value(a) if a else 0.0

    def avail(self, name: str) -> int:
        """Free copies of a name that count (12.33 M1: weak prints do not)."""
        return min(4, sum(e["quantity"] for e in self.by_name.get(name, []) if e["stack_id"] not in self.weak_ids))

    def plain_cap(self, name: str) -> int:
        """Copies of a plain Basic: 4, or PLAIN_CAP_WEAK when its best attack is under PLAIN_MIN (12.33 M3)."""
        return 4 if self._best_val(name) >= pm.PLAIN_MIN else pm.PLAIN_CAP_WEAK

    def is_root(self, name: str) -> bool:
        """A Basic with a usable evolution line here: it is only ever added with that line (12.17)."""
        return name in self._roots

    def evolutions(self, name: str) -> set[str]:
        return {ch[1] for ch in self._raw if len(ch) > 1 and ch[0] == name}

    def _chains(self, evolved: set[str]) -> list[list[str]]:
        """Complete evolution lines (counts sized, 12.17) + plain Basics. A Basic whose owned evolutions are unusable here is
        a plain attacker only when it is not junk; a line root never stands alone."""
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
        out = [ch for ch in out if len(ch) > 1 and all(self.counts(ch))]
        out = [ch for ch in out if not any(len(o) > len(ch) and o[:len(ch)] == ch for o in out)]   # a Stage 1 line whose owned Stage 2 is usable is part of the 3-stage line
        self._roots = {ch[0] for ch in out}
        for nm in [n for n, v in self.by_name.items() if stage(v[0]) == 0 and n in evolved and n not in self._roots]:
            if pm.is_junk(self.by_name[nm][0], self.types, False):
                self.junk.setdefault(nm, []).extend(self.by_name.pop(nm))
        self.plain_evolving = {n for n, v in self.by_name.items() if stage(v[0]) == 0 and n in evolved and n not in self._roots}
        loose = [n for n, v in self.by_name.items() if stage(v[0]) == 0 and n not in self._roots]
        multi = [[n] for n in loose if self.solid(n) and self.avail(n) >= 2 and n not in self.plain_evolving]
        mains = out + multi
        top = self._best_val(max(mains, key=lambda ch: (self._base(ch, "beatdown"), ch))[-1]) if mains else 0.0      # 12.33 M2: the deck's main attack
        singles = sorted((n for n in loose if self.solid(n) and self.avail(n) < 2 and n not in self.plain_evolving
                          and (pm.is_star(self.by_name[n][0]) or self._best_val(n) >= pm.SINGLE_RATIO * top)), key=lambda n: (-self._best_val(n), n))[:pm.SINGLE_MAX]
        keep = [n for n in loose if n not in self.plain_evolving and self.solid(n) and (self.avail(n) >= 2 or n in singles)]      # 12.31 L2 / L4
        self.weak = {n for n in loose if n not in keep and (self.avail(n) >= 2 or self.filler_ok(n))}
        return out + [[n] for n in keep]

    def _best_val(self, name: str) -> float:
        a = _best_attack(self.by_name[name][0], self.types, self.cap)
        return _value(a) if a else 0.0

    def top(self, chain: list[str]) -> dict:
        return self.by_name[chain[-1]][0]

    def counts(self, chain: list[str]) -> list[int]:
        have = [self.avail(n) for n in chain]
        if len(chain) == 1:
            return [min(self.plain_cap(chain[0]), have[0])]
        s1 = min(have[1], 4 if len(chain) == 2 else 3, have[0])        # Basic = evolution supply + 1 (12.17)
        s2 = min(have[2], 2, s1) if len(chain) == 3 else 0
        out = [min(have[0], 4, s1 + 1), s1] + ([s2] if len(chain) == 3 else [])
        ok = out[0] >= 2 and s1 >= 2 and (len(chain) == 2 or s2 >= 1)          # minimum 2-2 / 2-2-1, else no line
        return out if ok else [0] * len(chain)

    def _base(self, chain: list[str], arch: str) -> float:
        """Line score before Prize liability: attack after effects, HP, copies, stage, Ability role, retreat, weakness (12.13)."""
        w = pm.WEIGHTS[arch]
        t = self.top(chain)
        a = max(attack_score(t, self.types, self.cap, w["effects"]), 0) * pm.copy_factor(self.counts(chain)[-1] if len(chain) > 1 else self.avail(chain[0]))
        ab = max((pm.ability_role(self.by_name[n][0].get("abilities"), self.types)[1] for n in chain), default=0)
        s = a + _hp(t) / 20 + 0.3 * sum(self.counts(chain)) + ab * w["ability"]
        s += pm.retreat_penalty(t.get("retreat"), self.switch_ok) * w["retreat"] + pm.weakness_penalty(t.get("weaknesses"), self.top_types, self.types)
        if self.level != "beginner":
            s += 3 * (len(chain) - 1)
        if self.power != "casual":
            s += (t.get("value") or 0) / 10000
        return s

    def chain_score(self, chain: list[str], arch: str = "balanced") -> float:
        s = self._base(chain, arch)
        if arch not in self._plain:
            self._plain[arch] = max((self._base(c, arch) for c in self._raw if pm.prizes(self.top(c)) == 1), default=0.0)
        return round(s + pm.prize_penalty(self.top(chain), self.power, arch, s, self._plain[arch]), 4)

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

    def clone(self) -> "_Build":
        b = _Build(self.power)
        b.qty, b.ent, b.names, b.sub, b.kind, b.box = Counter(self.qty), dict(self.ent), Counter(self.names), Counter(self.sub), Counter(self.kind), self.box
        return b

    def drop(self, name: str) -> None:
        """Remove every copy of one card name (repair step)."""
        for sid in [s for s, e in self.ent.items() if e["name"].lower() == name and self.qty[s] > 0]:
            e, n = self.ent[sid], self.qty.pop(sid)
            self.names[e["name"]] -= n
            for st_ in ONE_COPY:
                if st_ in (e.get("subtypes") or []):
                    self.sub[st_] -= n
            if _is_rule_box(e):
                self.box -= n
            del self.ent[sid]

    def entries(self) -> list[dict]:
        return [{**self.ent[sid], "quantity": n} for sid, n in self.qty.items()]


def _add_name(b: _Build, c: Cards, name: str, want: int, weak: bool = False) -> int:
    """`want` copies of one Pokémon name: best print first, the next print tops up (2 + 2 of two prints is fine). Weak prints (12.33 M1)
    only with `weak`: then a weak name takes any print, a solid name only its weak prints."""
    got = 0
    for e in c.by_name.get(name, []):
        if got >= want:
            break
        if (e["stack_id"] in c.weak_ids) != weak and not (weak and name in c.weak):
            continue
        got += b.add(e, want - got)
    return got


def _fit(want: list[int], limit: int) -> list[int]:
    """Shrink a line sized by `Cards.counts` to `limit` cards without breaking Basic >= Stage 1 >= Stage 2 or the 2-2-1 minimum; zeros when it cannot."""
    w = list(want)
    floor = [2, 2, 1][:len(w)]
    while sum(w) > limit:
        i = next((i for i in range(len(w) - 1, -1, -1) if w[i] > floor[i] and (i == len(w) - 1 or w[i] > w[i + 1])), None)
        if i is None:
            return [0] * len(w)
        w[i] -= 1
        w[0] = min(w[0], w[1] + 1)                 # Basic = Stage 1 + 1 at most (12.17)
    return w


def _add_chain(b: _Build, c: Cards, chain: list[str], limit: int) -> int:
    """A plain Basic: up to `limit` copies. An evolution line: all of it or nothing (a cap or the limit never leaves a partial line)."""
    want = c.counts(chain)
    if len(chain) == 1:
        return _add_name(b, c, chain[0], min(want[0], limit)) if limit > 0 else 0
    want = _fit(want, limit)
    if not all(want):
        return 0
    trial = b.clone()
    if any(_add_name(trial, c, n, w) < w for n, w in zip(chain, want)):
        return 0
    return sum(_add_name(b, c, n, w) for n, w in zip(chain, want))


def _room_names(b: _Build, name: str) -> bool:
    """12.31 L3: a new Pokémon name only while the deck has fewer than MAX_NAMES (the first pass; a second pass lifts it)."""
    return any(e["name"].lower() == name for e in b.entries() if is_pokemon(e)) or len({e["name"] for e in b.entries() if is_pokemon(e)}) < pm.MAX_NAMES


def _fill_basics(b: _Build, c: Cards, extra: int, avoid: set[str], arch: str = "balanced", lift: bool = False) -> int:
    """`extra` more Basic Pokémon copies, best by the D3 line score first (lifts the Basic opening odds); junk Basics never.
    At most MAX_NAMES distinct names while a used name still has free copies. `lift` (12.35 N2): 4 copies even for a capped plain Basic."""
    basics = sorted((n for n, v in c.by_name.items() if stage(v[0]) == 0 and not c.is_root(n) and c.solid(n) and c.avail(n) > 0),
                    key=lambda n: (n in avoid, -c.chain_score([n], arch), n))      # 12.33 M2: a single ranks by value, not last
    got = 0
    for capped in (True, False):
        for n in basics:
            if got >= extra:
                break
            if capped and not _room_names(b, n):
                continue
            have = b.count(lambda e: e["name"].lower() == n)
            got += _add_name(b, c, n, max(0, min(4 if lift else c.plain_cap(n), c.avail(n), extra - got + have) - have))
    return got


def _best_value(c: Cards, name: str) -> float:
    a = _best_attack(c.by_name[name][0], c.types, c.cap)
    return _value(a) if a else 0.0


def _weak_copies(b: _Build, c: Cards, nm: str | None = None) -> int:
    """Weak plain copies in the deck: a weak name's copies, or a solid name's weak prints (12.33 M1); of one name when `nm` is given."""
    return b.count(lambda e: (nm is None or e["name"].lower() == nm) and (e["name"].lower() in c.weak or e["stack_id"] in c.weak_ids))


def _weak_names(c: Cards) -> dict[str, float]:
    """Name -> value of what it can give as weak filler: weak names, and plain solid Basics with weak prints."""
    out = {n: _best_value(c, n) for n in c.weak}
    for n, v in c.by_name.items():
        if n not in out and stage(v[0]) == 0 and not c.is_root(n) and any(e["stack_id"] in c.weak_ids for e in v):
            out[n] = max(c._print_val(e) for e in v if e["stack_id"] in c.weak_ids)
    return out


def _fill_weak(b: _Build, c: Cards, n: int, last_resort: bool = False) -> int:
    """Weak plain Basics (12.21 G4, 12.33 M1: weak prints too) only for the opening odds: 2 copies per name, 4 in the deck, best value first.
    `last_resort` (12.35 N2): 4 per name and no deck cap, only for slots that would otherwise push the energy above ENERGY_MAX."""
    per = 4 if last_resort else pm.WEAK_PER_NAME
    n = n if last_resort else min(n, pm.WEAK_MAX - _weak_copies(b, c))
    got = 0
    for nm, val in sorted(_weak_names(c).items(), key=lambda x: (-x[1], -c.chain_score([x[0]]) if x[0] in c.by_name else 0, x[0])):
        if got >= n:
            break
        have = _weak_copies(b, c, nm)
        got += _add_name(b, c, nm, min(per - have, n - got), weak=True) if have < per else 0
    return got


def _fill_plain(b: _Build, c: Cards, extra: int, avoid: set[str], arch: str) -> int:
    """`extra` more plain Basics: real ones first, weak ones (capped) only for what they could not supply."""
    got = _fill_basics(b, c, extra, avoid, arch)
    return got + (_fill_weak(b, c, extra - got) if got < extra else 0)


def _fill_junk(b: _Build, c: Cards, n: int) -> int:
    """At most `pm.JUNK_MAX` junk Basics (Skwovet-type), only for the opening odds: valued Ability, then cheap retreat, then HP."""
    n = min(n, pm.JUNK_MAX - b.count(lambda e: e['name'].lower() in c.junk))
    rank = lambda nm: (-pm.ability_role(c.junk[nm][0].get("abilities"), c.types)[1], int(c.junk[nm][0].get("retreat") or 0), -_hp(c.junk[nm][0]), nm)   # noqa: E731
    got = 0
    for nm in sorted(c.junk, key=rank):
        if got >= n:
            break
        for e in sorted(c.junk[nm], key=lambda e: (-_hp(e), e["stack_id"])):
            got += b.add(e, n - got)
            if got >= n:
                break
    return got


def _line_issues(b: _Build, c: Cards) -> dict[str, str]:
    """Name -> why, for every Pokémon that breaks 12.17: an evolution without its pre-evolution or above its count, a Stage 1 under 2 /
    Stage 2 under 1, a line root with none of its evolutions in the deck."""
    by: Counter = Counter()
    ents: dict[str, dict] = {}
    for e in b.entries():
        if is_pokemon(e):
            by[e["name"].lower()] += e["quantity"]
            ents[e["name"].lower()] = e
    out: dict[str, str] = {}
    for n, e in ents.items():
        pre = (e.get("evolves_from") or "").lower()
        if stage(e):
            if by.get(pre, 0) == 0:
                out[n] = f"{e['name']} without {e['evolves_from']}"
            elif by[n] > by[pre]:
                out[n] = f"{e['name']} x{by[n]} above {e['evolves_from']} x{by[pre]}"
            elif by[n] < (2 if stage(e) == 1 else 1):
                out[n] = f"{e['name']} x{by[n]} is too thin to be a line"
        elif c.is_root(n) and not any(by.get(x) for x in c.evolutions(n)):
            out[n] = f"{e['name']} without any of its evolutions"
    return out


def _repair(b: _Build, c: Cards, avoid: set[str], arch: str, pmax: int = POKEMON_MAX) -> dict[str, str]:
    """Drop the offending cards (and what they orphan), refill with plain Basics up to the old Pokémon count, return what is still wrong."""
    before = b.count(is_pokemon)
    for _ in range(4):
        bad = _line_issues(b, c)
        if not bad:
            break
        for n in bad:
            b.drop(n)
    _fill_plain(b, c, max(0, min(before, pmax) - b.count(is_pokemon)), avoid, arch)
    return _line_issues(b, c)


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


def _basic_split(mons: list[dict], total: int, types: set[str], special: list[dict], floors: dict[str, int]) -> dict[str, int]:
    """Basic energy per type once the Special Energy cards (each one card, credited to the types it provides) are counted in."""
    n = sum(e["quantity"] for e in special)
    base = _split_energy(mons, total + n, types)
    return de.size(base, total, de.credit(special, types), floors)


def _score(rep: dict) -> tuple:
    pt = rep.get("playtest") or {}
    odds = 0.5 * pt.get("p_basic_opening", 0) + 0.5 * pt.get("p_energy_turn2", 0)
    return (rep["ready"], pt.get("p_basic_opening", 0) >= BASIC_GATE, round(odds - 0.02 * len(rep["warnings"]), 4))


def _pt(cand: dict) -> dict:
    return cand["report"].get("playtest") or {}


def _odds_key(cand: dict, gate: Callable[[dict], bool]) -> tuple:
    return (cand["report"]["ready"], gate(cand), _pt(cand).get("p_basic_opening", 0))


def _better(alt: dict, cur: dict) -> bool:
    """A repaired variant replaces the deck only when the Basic odds rise and P(energy by turn 2) stays at ENERGY_FLOOR or does not fall (12.21 G1)."""
    pa, pc = _pt(alt), _pt(cur)
    return (alt["report"]["ready"] >= cur["report"]["ready"] and pa.get("p_basic_opening", 0) > pc.get("p_basic_opening", 0)
            and (pa.get("p_energy_turn2", 0) >= ENERGY_FLOOR or pa.get("p_energy_turn2", 0) >= pc.get("p_energy_turn2", 0)))


def _thin_lines(cand: dict, c: "Cards", main: list[str]) -> str | None:
    """12.31 L3: why the evolution lines of a candidate are too thin (fewer than MIN_LINE_CARDS line cards, MIN_EVOLVED evolved ones, or
    MIN_MAIN_EVOLVED evolved cards in the main line), else None."""
    names = {n for ch in _lines_in(cand, c) for n in ch}
    mons = [e for e in cand["entries"] if is_pokemon(e) and e["name"].lower() in names]
    line, evolved = sum(e["quantity"] for e in mons), sum(e["quantity"] for e in mons if stage(e))
    in_main = sum(e["quantity"] for e in mons if stage(e) and e["name"].lower() in main)
    if line >= MIN_LINE_CARDS and evolved >= MIN_EVOLVED and in_main >= MIN_MAIN_EVOLVED:
        return None
    return f"{line} line cards, {evolved} evolved, {in_main} evolved in the main line (needs {MIN_LINE_CARDS} line cards, {MIN_EVOLVED} evolved, {MIN_MAIN_EVOLVED} in the main line)"


def hard_hitters(cand: dict, c: "Cards") -> int:
    """12.33 M6: Pokémon copies in the candidate with a castable attack worth DUAL_DMG or more."""
    return sum(e["quantity"] for e in cand["entries"] if is_pokemon(e) and (a := _best_attack(e, c.types, c.cap)) and _value(a) >= pm.DUAL_DMG)


def _lines_in(cand: dict, c: "Cards") -> list[list[str]]:
    have = {e["name"].lower() for e in cand["entries"] if is_pokemon(e)}
    return [ch for ch in c.chains if len(ch) > 1 and all(n in have for n in ch)]


# ---- plans and candidates -----------------------------------------------------------------------------------------
def _noiser(seed: int) -> Callable[[str], float]:
    """Per-key relative noise in [-SEED_REL, +SEED_REL]: 0 for seed 0 (plain ranking), else stable for the same seed + key (12.31 L6)."""
    return (lambda key: (random.Random(f"{seed}|{key}").random() * 2 - 1) * pm.SEED_REL) if seed else (lambda key: 0.0)


def _band(seed: int) -> Callable[[str], float]:
    """Support-line noise in [-NOISE_BAND, +NOISE_BAND] score points: 0 for seed 0, else stable for the same seed + key (12.25 I1)."""
    return (lambda key: (random.Random(f"band|{seed}|{key}").random() * 2 - 1) * pm.NOISE_BAND) if seed else (lambda key: 0.0)


def support_key(c: "Cards", ch: list[str], arch: str, syn: float, band: Callable[[str], float], avoid: set[str]) -> tuple:
    """Sort key of a support chain (lower first): the old groups (avoid, line / plain), then ONE number: chain score + synergy points + seed band."""
    grp = (len(ch) > 1, bool(set(ch) & avoid)) if arch == "beatdown" else (bool(set(ch) & avoid), len(ch) < 2)
    return (*grp, -(c.chain_score(ch) + pm.SYNERGY_POINTS * syn + band("|".join(ch))))


def _complete(c: "Cards", ch: list[str]) -> bool:
    return len(ch) >= 2 and all(c.counts(ch))


def _plans(c: Cards, kind: str, val: str | None, tkey: frozenset, noise: Callable[[str], float]) -> list[dict]:
    """Mono plans of one type: per archetype the best 2 main lines (seed noise reorders near-equal ones)."""
    themed = _theme_chains(c, kind, val)
    evo = [ch for ch in themed if len(ch) >= 2]
    pools = {"evolution": evo, "beatdown": [ch for ch in themed if len(ch) == 1] or [ch for ch in c.chains if len(ch) == 1],
             "balanced": evo or themed}
    out: list[dict] = []
    for arch, chains in pools.items():
        scored = sorted(((c.chain_score(ch, arch) * (1 + noise(f"{sorted(tkey)}|{arch}|{'>'.join(ch)}")), ch) for ch in chains), key=lambda x: (-x[0], x[1]))
        multi = [x for x in scored if len(x[1]) > 1 or c.avail(x[1][0]) >= 2]
        # 12.31 L2: a 1-copy main is never a plan while a 2+ copy main is within 25% of it (12.33 M2: no longer reordered only, it would still be the 2nd plan)
        scored = [x for x in scored if not (len(x[1]) == 1 and c.avail(x[1][0]) < 2 and any(y[0] >= pm.MAIN_NEAR * x[0] for y in multi))]
        out += [{"arch": arch, "main": ch, "score": sc, "types": tkey, "cards": c} for sc, ch in scored[:2]]
    return out


def _dual_plan(c: Cards, a: str, kind: str, val: str | None, tkey: frozenset, noise: Callable[[str], float]) -> dict | None:
    """Type `a` main line + a complete evolution line of the other type (needs >= 2 stages, >= 2 copies of each)."""
    top = lambda ch: _type_of(c.top(ch))                                                    # noqa: E731
    mains = [ch for ch in _theme_chains(c, kind, val) if _complete(c, ch) and top(ch) == a]
    seconds = [ch for ch in c.chains if _complete(c, ch) and top(ch) in c.types and top(ch) != a]
    key = lambda ch: (-(c.chain_score(ch, "dual") * (1 + noise(f"{sorted(tkey)}|dual|{'>'.join(ch)}"))), ch)   # noqa: E731
    if not mains or not seconds:
        return None
    val = lambda ch: c._best_val(ch[-1])                                                    # noqa: E731
    mains = [ch for ch in mains if val(ch) >= pm.DUAL_MAIN_NEAR * max(val(m) for m in mains)]     # 12.33 M6: the main line is a real hitter first
    main = min(mains, key=key)
    second = min((ch for ch in seconds if c.root(ch) != c.root(main)), key=key, default=None)
    if second is None:
        return None
    return {"arch": "dual", "main": main, "second": second, "types": tkey, "cards": c,
            "score": (c.chain_score(main, "dual") + c.chain_score(second, "dual")) / 2 * (1 + noise(f"{sorted(tkey)}|dual|{'>'.join(main)}"))}


def _select(plans: list[dict], count: int) -> list[dict]:
    """Greedy and diverse (12.31 L7): the best plan by score after penalties for a type, a main line root and an archetype an earlier
    pick already uses; a main line is never used twice. No fixed archetype slots."""
    chosen: list[dict] = []
    used_t: set = set()
    used_r: set = set()
    used_a: Counter = Counter()
    roots = lambda p: {p["cards"].root(p["main"])} | ({p["cards"].root(p["second"])} if p.get("second") else set())   # noqa: E731
    while len(chosen) < count:
        cand = [p for p in plans if p not in chosen and not any(p["main"] == q["main"] for q in chosen)]
        if not cand:
            break
        pick = max(cand, key=lambda p: (p["score"] - PENALTY["type"] * len(p["types"] & used_t) - PENALTY["root"] * len(roots(p) & used_r) - PENALTY["arch"] * p["score"] * used_a[p["arch"]],
                                        [-ord(ch) for ch in "|".join(p["main"])]))
        chosen.append(pick)
        used_a[pick["arch"]] += 1
        used_t |= pick["types"]
        used_r |= roots(pick)
    return chosen


def _build(plan: dict, c: Cards, pool: list[dict], e_try: int, p_want: int, extra: int, evaluate: Evaluate, meta: dict, avoid: set[str],
           noise: Callable[[str], float], junk: int = 0, special: bool = True, drops: list | None = None, repair: bool = False,
           skip: frozenset = frozenset(), cut: dict | None = None, band: Callable[[str], float] | None = None,
           only: frozenset | None = None) -> dict | None:
    """`repair`: up to REPAIR_MAX_P Pokémon, energy stays at ENERGY_MAX so the Trainers give way (12.21 G1). `skip`: line roots left out; `cut`: line root -> steps smaller. `only`: support-line roots allowed (12.27 J2: a skipped line is not replaced by another)."""
    arch = ARCH[plan["arch"]]
    pmax, tmin = (REPAIR_MAX_P, REPAIR_MIN_T) if repair else (POKEMON_MAX, BOUNDS["T"][0])
    if repair:
        e_try = ENERGY_MAX
    cut = cut or {}
    lim = lambda ch, limit: min(limit, sum(c.counts(ch)) - cut.get(c.root(ch), 0)) if len(ch) > 1 else limit      # noqa: E731
    b = _Build(c.power)
    main = plan["main"]
    _add_chain(b, c, main, lim(main, p_want))
    pref = [ch for ch in c.chains if ch != main and c.root(ch) != c.root(main)]
    mcards = [c.by_name[n][0] for n in main]
    sctx = {"evo_search": c.evo_search, "types": c.types}
    syn = lambda ch: pm.synergy(mcards, [c.by_name[n][0] for n in ch], sctx)                  # noqa: E731
    forced = plan.get("second")
    if forced:
        _add_chain(b, c, forced, lim(forced, p_want - b.count(is_pokemon)))
        pref = [ch for ch in pref if c.root(ch) != c.root(forced)]
    pref = [ch for ch in pref if c.root(ch) not in skip and (only is None or c.root(ch) in only)]
    band = band or _band(0)
    jitter = lambda key: band(f"j|{key}") / pm.NOISE_BAND      # noqa: E731  12.31 L6: [-1, 1], 0 for seed 0
    order = lambda ch: support_key(c, ch, plan["arch"], syn(ch), band, avoid)   # noqa: E731  12.25 I1: one score number, the seed only moves it within a band
    pref.sort(key=order)             # stable: the score order stays inside a group
    lines = 1 + (1 if forced else 0)
    for ch in pref:
        if b.count(is_pokemon) >= p_want:
            break
        if len(ch) >= 2 and not pm.support_ok([c.by_name[n][0] for n in ch], c.types, c.cap):
            continue                 # 12.25 I2: a support line's top needs a real attack or a valued Ability
        if len(ch) >= 2 and lines >= arch["lines"] and plan["arch"] != "beatdown":
            continue                 # evolution lines are capped; Basics fill the rest
        if len(ch) >= 2:
            lines += 1
        _add_chain(b, c, ch, lim(ch, p_want - b.count(is_pokemon)))
    if only is not None:
        extra += max(0, p_want - b.count(is_pokemon))      # 12.27 J2: the slots of a skipped line go to plain Basics
    room = max(0, pmax - b.count(is_pokemon))
    if extra and not room:
        return None                    # the Pokémon range is full: more Basics would only duplicate a variant
    if extra:
        _fill_plain(b, c, min(extra, room), avoid, plan["arch"])
    if junk:
        _fill_junk(b, c, min(junk, max(0, pmax - b.count(is_pokemon))))
    if _line_issues(b, c):                 # final guard (12.17): repair, else drop the candidate and say why
        left = _repair(b, c, avoid, plan["arch"], pmax)
        if left:
            if drops is not None:
                drops.append("; ".join(sorted(left.values())))
            return None
    mons = b.entries()
    p = b.count(is_pokemon)
    pmons = [e for e in mons if is_pokemon(e)]
    view = tr.DeckView(pmons, c.types)
    # D4 (12.15): Special Energy first (they are part of the energy total), then accel sizing, then the Trainers
    left_sp: list[dict] = []
    taken = 0
    if special:
        need = len({t for m in pmons for a in m.get("attacks") or [] for t in a.get("cost") or [] if t in c.types} or {0}) * de.MIN_BASIC
        sp = de.pick_special(b, pool, view, plan["arch"], e_try - need, jitter)
        taken, left_sp = sp["taken"], sp["left_out"]
    spec = [e for e in b.entries() if e["supertype"] == "Energy"]
    est = _basic_split(pmons, e_try - taken, c.types, spec, {})
    cut = de.accel_cut(pool, view, est, plan["arch"], e_try)
    budget = min(max(DECK_SIZE - p - e_try + cut, tmin), BOUNDS["T"][1])
    est = _basic_split(pmons, e_try - taken - cut, c.types, spec, {})
    ctx = {"view": view, "plan": plan["arch"], "avoid": {a[2:] for a in avoid if a.startswith("t:")}, "accel_check": lambda e: de.accel_reason(e, est), "jitter": jitter}
    picked = tr.pick(b, pool, ctx, budget, c.power)
    floors = {}
    for e in b.entries():
        if e["supertype"] == "Trainer" and "accel" in tr.parse(e).fx and (need_t := de.accel_types(e)):
            floors[max(sorted(need_t & c.types) or sorted(need_t), key=lambda t: est.get(t, 0))] = de.ACCEL_FLOOR
    dead_t = [e["name"] for e in b.entries() if e["supertype"] == "Trainer" and tr.live_targets(e, view)[0] <= 0]
    if dead_t:
        if drops is not None:
            drops.append("Trainer without a live target: " + ", ".join(sorted(dead_t)))
        return None
    over = DECK_SIZE - b.count(lambda e: e["supertype"] != "Energy") - ENERGY_MAX
    if over > 0:        # Trainers ran short: more plain Basics, not energy above the 8-16 range (12.19 F5); then solid copies up to SHORT_P_MAX (12.31 L5)
        _fill_plain(b, c, min(over, max(0, pmax - b.count(is_pokemon))), avoid, plan["arch"])
        over = DECK_SIZE - b.count(lambda e: e["supertype"] != "Energy") - ENERGY_MAX
        if over > 0:
            _fill_basics(b, c, min(over, max(0, SHORT_P_MAX - b.count(is_pokemon))), avoid, plan["arch"])
            over = DECK_SIZE - b.count(lambda e: e["supertype"] != "Energy") - ENERGY_MAX
            if over > 0:        # 12.35 N2: weak Basics beyond the G4 caps rather than energy above ENERGY_MAX
                _fill_basics(b, c, min(over, max(0, SHORT_P_MAX - b.count(is_pokemon))), avoid, plan["arch"], lift=True)
                over = DECK_SIZE - b.count(lambda e: e["supertype"] != "Energy") - ENERGY_MAX
                if over > 0:
                    _fill_weak(b, c, min(over, max(0, SHORT_P_MAX - b.count(is_pokemon))), last_resort=True)
    spec = [e for e in b.entries() if e["supertype"] == "Energy"]
    energy = _basic_split([e for e in b.entries() if is_pokemon(e)], DECK_SIZE - b.count(), c.types, spec, floors)
    deck = {**meta, "energy": energy}
    ents = b.entries()
    return {"deck": deck, "entries": ents, "report": evaluate(deck, ents), "roles": picked["roles"], "dead": picked["dead"],
            "left_out": sorted(picked["left_out"] + left_sp, key=lambda x: x["name"]), "special": dict(sum((Counter({e["name"]: e["quantity"]}) for e in spec), Counter())), "cut": cut, "floors": floors, "hints": picked["hints"], "trainers": sum(picked["roles"].values()), "wanted": budget, "extra": extra, "e_try": e_try, "p_want": p_want, "junk": junk}


def odds_note(p_open: float | None, basics: int | None = None) -> str | None:
    """Why-list line when the Basic opening misses the gate; rounded down so a miss never reads 90% (12.23 H6). With the Basic count
    it names how many are needed (12.27 J3)."""
    if p_open is None or p_open >= BASIC_GATE:
        return None
    need = next((b for b in range(61) if pt_basic(60, b) >= BASIC_GATE), None)
    tail = f"({basics} Basics in 60; {need} needed for {round(BASIC_GATE * 100)}%)" if basics is not None else f"(target {round(BASIC_GATE * 100)}%)"
    return f"Basic opening {int(p_open * 100 + 1e-9)}% {tail}: too few Basics for these lines"


def repair_note(p: int, t: int, e: int) -> str:
    return f"Repaired for the Basic opening: {p} Pokémon, {t} Trainers, {e} energy"


def basic_energy_note(p: float | None) -> str | None:
    """12.29 K3: P(Basic and energy in the opening 7) under 80% is named; rounded down (12.23 H6)."""
    return None if p is None or p >= BASIC_ENERGY_NOTE else f"Basic and energy in the opening {int(p * 100 + 1e-9)}%"


def pay_odds(cand: dict, c: "Cards", main: list[str], basics: int) -> dict | None:
    """12.31 L8 (report only, exact): odds with only the energy that can pay the main attack's coloured cost. `pay` = Basic energy of those
    colours + Special Energy that provides one of them (rainbow: all). None when the main attack costs only Colorless. Turn 2 = the 8 cards seen
    before the first attack (7 + 1 draw); the opening = the first 7."""
    a = _best_attack(c.top(main), c.types, c.cap)
    need = {t for t in (a or {}).get("cost") or [] if t != "Colorless"}
    if not need:
        return None
    pay = sum(n for t, n in cand["deck"]["energy"].items() if t in need)
    for e in cand["entries"]:
        if e["supertype"] == "Energy":
            r = de.parse(e)
            if r.rainbow or need & set(r.units):
                pay += e["quantity"]
    miss = lambda n, k: comb(DECK_SIZE - n, k) / comb(DECK_SIZE, k)      # noqa: E731  P(none of n given cards in k drawn)
    return {"pay": pay, "need": sorted(need), "p_pay_turn2": 1 - miss(pay, 8),
            "p_basic_and_pay": 1 - miss(basics, 7) - miss(pay, 7) + comb(DECK_SIZE - basics - pay, 7) / comb(DECK_SIZE, 7)}


def _why(plan: dict, cand: dict, c: Cards) -> list[str]:
    ents = cand["entries"]
    out = [ARCH[plan["arch"]]["label"]]
    main = plan["main"]
    cnt = "-".join(str(sum(e["quantity"] for e in ents if e["name"].lower() == n)) for n in main)
    t = c.top(main)
    a = _best_attack(t, c.types, c.cap)
    line = f"{' → '.join(c.by_name[n][0]['name'] for n in main)} ({cnt})"
    out.append(f"Main line {line}" + (f": {a['name']} {_damage(a)} damage for {len(a.get('cost') or [])} energy" if a and _damage(a) else ""))
    if a and (notes := pm.attack_notes(a)):
        out.append(f"{a['name']}: {', '.join(notes)} (counted in the line score)")
    if a and (v := _value(a)) < pm.WEAK_MAIN:
        out.append(f"Weak main attack: {a['name']} is worth {round(v)} damage (under {round(pm.WEAK_MAIN)}); no stronger line fits")
    role, val = pm.ability_role(t.get("abilities"), c.types)
    if val > 0:
        out.append(f"{t['name']} has a {role} Ability")
    wk = pm.weakness_penalty(t.get("weaknesses"), c.top_types, c.types)
    if wk:
        out.append(f"{t['name']} is weak to {next(w['type'] for w in t['weaknesses'] if w.get('type'))}, "
                   f"{'the most common' if wk == pm.WEAK_TOP else 'a common'} type in your pool")
    if pm.retreat_penalty(t.get("retreat"), c.switch_ok):
        out.append(f"{t['name']} has retreat cost {t['retreat']}")
    jk = {e["name"]: sum(x["quantity"] for x in ents if x["name"] == e["name"]) for e in ents if e["name"].lower() in c.junk}
    if jk:
        out.append("Junk Basics only for opening odds: " + ", ".join(f"{n} x{q}" for n, q in jk.items()))
    wk = {e["name"]: sum(x["quantity"] for x in ents if x["name"] == e["name"] and (x["name"].lower() in c.weak or x["stack_id"] in c.weak_ids))
          for e in ents if e["name"].lower() in c.weak or e["stack_id"] in c.weak_ids}
    if wk:
        out.append("Weak Basics only for opening odds: " + ", ".join(f"{n} x{q}" for n, q in wk.items()))
    if plan.get("second"):
        s2 = plan["second"]
        out.append(f"Second type line {' → '.join(c.by_name[n][0]['name'] for n in s2)} ({'-'.join(str(sum(e['quantity'] for e in ents if e['name'].lower() == n)) for n in s2)})")
    mons = [e for e in ents if is_pokemon(e)]
    shown = {tuple(main)} | ({tuple(plan["second"])} if plan.get("second") else set())
    for ch in c.chains:
        if len(ch) > 1 and tuple(ch) not in shown and all(sum(e["quantity"] for e in ents if e["name"].lower() == n) for n in ch):
            out.append(f"Line {' → '.join(c.by_name[n][0]['name'] for n in ch)} ({'-'.join(str(sum(e['quantity'] for e in ents if e['name'].lower() == n)) for n in ch)})")
    plain = sorted({e["name"] for e in mons if stage(e) == 0 and e["name"].lower() in c.plain_evolving})
    if plain:
        out.append("Plain attackers (their evolutions cannot be used here): " + ", ".join(plain))
    basics = sum(e["quantity"] for e in mons if stage(e) == 0)
    out.append(f"{sum(e['quantity'] for e in mons)} Pokémon, {basics} of them Basic")
    p_open = (cand["report"].get("playtest") or {}).get("p_basic_opening")
    if note := odds_note(p_open, basics):
        out.append(note)
    if cand.get("repaired"):
        out.append(repair_note(sum(e["quantity"] for e in mons), sum(e["quantity"] for e in ents if e["supertype"] == "Trainer"), sum(cand["deck"]["energy"].values()) + sum((cand.get("special") or {}).values())))
    if note := basic_energy_note((cand["report"].get("playtest") or {}).get("p_basic_and_energy_opening")):
        out.append(note)
    if po := pay_odds(cand, c, main, basics):
        out.append(f"Energy that pays the main attack ({'/'.join(po['need'])}, {po['pay']} cards): by turn 2 {int(po['p_pay_turn2'] * 100 + 1e-9)}%, "
                   f"Basic and that energy in the opening {int(po['p_basic_and_pay'] * 100 + 1e-9)}%")
    r = cand["roles"]
    ts = sum(r.values())
    sup = sum(e["quantity"] for e in ents if e["supertype"] == "Trainer" and tr.kind(e) == "Supporter")
    parts = [f"{r['core']} draw / search" if r["core"] else None, f"{r['gust']} gust" if r["gust"] else None,
             f"{r['switch']} switch" if r["switch"] else None, f"{r['accel']} acceleration" if r["accel"] else None,
             f"{r['recover']} recovery" if r["recover"] else None, f"{r['tool']} tool" if r["tool"] else None,
             f"{r['stadium']} stadium" if r["stadium"] else None]
    out.append(f"{ts} Trainers ({sup} Supporters): " + ", ".join(p for p in parts if p) + (f", {r['other'] + r['extra']} other" if r["other"] + r["extra"] else ""))
    if ts < TRAINER_NOTE:
        out.append(f"Only {ts} Trainers had a use in this deck: the other slots are more Pokémon copies, not filler")
    en = cand["deck"]["energy"]
    if cand.get("special"):
        out.append(f"{sum(cand['special'].values())} Special Energy: " + ", ".join(f"{n} x{q}" for n, q in cand["special"].items()))
    out.append(f"{sum(en.values())} Basic energy: " + ", ".join(f"{n} {t}" for t, n in en.items()))
    if cand.get("floors"):
        out.append("Acceleration cards need " + ", ".join(f"{de.ACCEL_FLOOR} Basic {t}" for t in cand["floors"]) + " energy" +
                   (f"; {cand['cut']} fewer energy card(s) because of them" if cand.get("cut") else ""))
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
        h = got.setdefault(e["name"], {"kind": "pokemon", "name": e["name"], "needs": pre, "copies": 0, "type": _type_of(e)})
        h["copies"] += e["quantity"]
    return sorted(got.values(), key=lambda h: (-h["copies"], h["name"]))[:limit]


def _env(pool: list[dict]) -> dict:
    """Pool facts the Pokémon choice needs from the Trainers: 3 or more switch cards waive retreat costs, evolution search lifts synergy."""
    switch, evo = 0, False
    for e in pool:
        if e.get("supertype") != "Trainer" or e["quantity"] <= 0:
            continue
        fx = tr.parse(e).fx
        switch += e["quantity"] if fx.get("switch", 0) > 0 else 0
        evo = evo or fx.get("search_evo", 0) > 0 or e["name"] == "Rare Candy"
    return {"switch_ok": switch >= 3, "evo_search": evo}


def propose(pool: list[dict], theme: str | None, level: str, power: str, count: int, evaluate: Evaluate, seed: int = 0, special: bool = True) -> dict:
    """Up to `count` candidates + the single-copy clashes between them + plain-language notes + one-card-away hints.
    No type theme: the top 3 supplied types are all considered, so candidates differ in colour, shape and main line."""
    notes: list[str] = []
    noise = _noiser(seed)
    band = _band(seed)
    kind, val = detect_theme(theme, pool)
    mons = [e for e in pool if is_pokemon(e) and e["quantity"] > 0]
    hints = one_card_away(pool, kind, val)
    cache: dict[frozenset, Cards] = {}
    env = _env(pool)

    def cards_for(ts: frozenset) -> Cards:
        if ts not in cache:
            cache[ts] = Cards(pool, set(ts), level, power, env)
        return cache[ts]
    nothing = {"candidates": [], "clashes": [], "hints": hints,
               "notes": notes + [f"No playable Basic-led line matches '{theme or 'any'}' at {level} / {power} in the free cards"]}
    if kind == "type":
        types = [val]
    else:   # supplied types ranked by their two best lines
        best: dict[str, float] = {}
        for t in ENERGY_TYPES:
            cc = cards_for(frozenset([t]))
            chains = _theme_chains(cc, kind, val)
            if chains:
                best[t] = sum(sorted((cc.chain_score(ch) for ch in chains), reverse=True)[:2]) * (1 + noise(f"type|{t}"))
        types = sorted(best, key=lambda t: (-best[t], t))[:TOP_TYPES]
        if not types:
            return nothing
        if kind == "auto":
            notes.append("No theme given: types considered " + ", ".join(types))
    plans: list[dict] = []
    for t in types:
        plans += _plans(cards_for(frozenset([t])), kind, val, frozenset([t]), noise)
    if kind != "type" and level != "beginner":
        for a in types:
            for b2 in types:
                if a != b2:
                    d = _dual_plan(cards_for(frozenset([a, b2])), a, kind, val, frozenset([a, b2]), noise)
                    if d:
                        plans.append(d)
    if not plans:
        return nothing
    c0 = cards_for(frozenset([types[0]]))
    usable = {n for ch in c0.chains for n in ch}
    skipped = len({e["name"] for e in mons}) - len({e["name"] for n in usable for e in c0.by_name[n]})
    if skipped > 0:
        notes.append(f"{skipped} Pokémon names left out of the {types[0]} deck (other type, level / power limit, no attack the deck can pay, or a missing pre-evolution)")
    if not all(e.get("has_data", True) for e in mons):
        notes.append("Some cards lack evolution / attack data (Settings > Catalog > Deck data): lines and energy split are approximate")
    chosen = _select(plans, count + RESERVE)
    cands: list[dict] = []
    thin: list[tuple] = []
    avoid: set[str] = set()
    for plan in chosen:
        if len(cands) >= count:
            break
        c = plan["cards"]
        arch = ARCH[plan["arch"]]
        label = val.capitalize() if kind == "name" else " + ".join(sorted(plan["types"]))
        best_c = None
        drops: list[str] = []
        for p_want, extra in arch["p"]:
            for e_try in arch["e"]:
                meta = {"name": f"{label} · {arch['label']} · {c.by_name[plan['main'][-1]][0]['name']}", "level": level, "power": power, "theme": theme or label}
                cand = _build(plan, c, pool, e_try, p_want, extra, evaluate, meta, avoid, noise, special=special, drops=drops, band=band)
                if cand is None:
                    continue
                if best_c is None or _score(cand["report"]) > _score(best_c["report"]):
                    best_c = cand
                if cand["report"]["ready"] and (cand["report"].get("playtest") or {}).get("p_basic_opening", 0) >= BASIC_GATE:
                    break
            else:
                continue
            break
        if best_c is None:
            if drops:
                notes.append(f"{ARCH[plan['arch']]['label']} candidate dropped: {drops[0]}")
            continue
        gate = lambda cd: _pt(cd).get("p_basic_opening", 0) >= BASIC_GATE      # noqa: E731
        if best_c["report"].get("playtest") and not gate(best_c):     # 12.19 F1 / 12.21 G1: more plain Basics (energy stays 16), then fewer lines, kept only when better
            def climb(start: int, **kw) -> dict | None:
                top = None
                for ex in range(start, REPAIR_MAX_P - best_c["p_want"] + 1):
                    meta = {"name": best_c["deck"]["name"], "level": level, "power": power, "theme": theme or label}
                    alt = _build(plan, c, pool, best_c["e_try"], best_c["p_want"], ex, evaluate, meta, avoid, noise, special=special, repair=True, band=band,
                                 only=frozenset(c.root(x) for x in _lines_in(best_c, c)) - kw.get("skip", frozenset()), **kw)
                    if alt is None:
                        break
                    if top is None or _odds_key(alt, gate) > _odds_key(top, gate):
                        top = alt
                    if gate(alt):
                        break
                return top
            alt = climb(best_c["extra"] + 1)
            if alt and _better(alt, best_c):
                best_c = {**alt, "repaired": True}
            skip: frozenset = frozenset()
            keep = {c.root(plan["main"])} | ({c.root(plan["second"])} if plan.get("second") else set())
            for ch in sorted(_lines_in(best_c, c), key=lambda x: (c.chain_score(x), x)):     # G1b: drop the weakest extra line, then the next...
                if gate(best_c):
                    break
                if c.root(ch) in keep:
                    continue
                alt = climb(0, skip=skip | {c.root(ch)})
                if alt and _better(alt, best_c):
                    best_c, skip = {**alt, "repaired": True}, skip | {c.root(ch)}
            cut: dict[str, int] = {}
            for _ in range(TRIM_STEPS):          # G1b: then the biggest line one step smaller (never under 2-2 / 2-2-1)
                if gate(best_c):
                    break
                big = max((ch for ch in _lines_in(best_c, c) if _fit(c.counts(ch), sum(c.counts(ch)) - cut.get(c.root(ch), 0) - 1) != [0] * len(ch)),
                          key=lambda x: (sum(c.counts(x)) - cut.get(c.root(x), 0), x), default=None)
                if big is None:
                    break
                alt = climb(0, skip=skip, cut={**cut, c.root(big): cut.get(c.root(big), 0) + 1})
                if alt is None or not _better(alt, best_c):
                    break
                best_c, cut = {**alt, "repaired": True}, {**cut, c.root(big): cut.get(c.root(big), 0) + 1}
        if not gate(best_c) and c.junk:     # junk Basics (Skwovet...) only when the odds need them, 2 copies at most
            for jn in (pm.JUNK_MAX, 1):
                meta = {"name": best_c["deck"]["name"], "level": level, "power": power, "theme": theme or label}
                alt = _build(plan, c, pool, best_c["e_try"], best_c["p_want"], best_c["extra"], evaluate, meta, avoid, noise, junk=jn, special=special, band=band)
                if alt is not None and _score(alt["report"]) > _score(best_c["report"]):
                    best_c = alt
                    break
        why = _thin_lines(best_c, c, plan["main"]) if plan["arch"] in ("evolution", "dual") else None       # 12.31 L3: an evolution deck needs real lines
        if plan["arch"] == "dual" and (hh := hard_hitters(best_c, c)) < pm.DUAL_HARD:                        # 12.33 M6: and a two-type deck real hitters
            why = (why + "; " if why else "") + f"{hh} copies with {pm.DUAL_DMG}+ damage (needs {pm.DUAL_HARD})"
        if why:
            notes.append(f"{ARCH[plan['arch']]['label']} candidate dropped: {why}")
            thin.append((plan, best_c, why))
            continue
        avoid |= {e["name"].lower() for e in best_c["entries"] if is_pokemon(e)}
        avoid |= {f"t:{e['name']}" for e in best_c["entries"] if e["supertype"] == "Trainer"}
        best_c["archetype"] = plan["arch"]
        best_c["why"] = _why(plan, best_c, c)
        cands.append(best_c)
    if not cands and thin:         # never an empty answer: the best thin one, named
        plan, best_c, why = thin[0]
        best_c["archetype"] = plan["arch"]
        best_c["why"] = [*_why(plan, best_c, plan["cards"]), f"Thin evolution lines: {why}"]
        cands.append(best_c)
    if len(cands) < count:
        notes.append(f"Only {len(cands)} distinct shape(s) fit: {len(cands)} candidate(s) instead of {count}")
    use: dict[str, dict] = {}
    for i, cand in enumerate(cands):
        for e in cand["entries"]:
            u = use.setdefault(e["stack_id"], {"name": e["name"], "free": next(p["quantity"] for p in pool if p["stack_id"] == e["stack_id"]), "wanted": {}})
            u["wanted"][i] = e["quantity"]
    clashes = [{"stack_id": sid, **u} for sid, u in use.items() if sum(u["wanted"].values()) > u["free"]]
    seen = {h["name"] for h in hints}
    for cand in cands:      # a staple the pool lacks while its role slot is empty (Boss's Orders, Ultra Ball...), once per card
        for h in cand.get("hints") or []:
            if h["name"] not in seen:
                seen.add(h["name"])
                hints = [*hints, h]
    return {"candidates": cands, "clashes": sorted(clashes, key=lambda x: x["name"]), "notes": notes, "hints": hints}
