"""Build state and the fill steps (`_Build`, adding lines, Basics, weak and junk cards, the repair)."""
from collections import Counter

from app.services.decks import deck_pokemon as pm
from app.services.decks import deck_trainers as tr
from app.services.decks.deck_rules import ONE_COPY, is_pokemon, stage
from app.services.decks.proposals.consts import MID_RULE_BOX, POKEMON_MAX
from app.services.decks.proposals.pool import Cards
from app.services.decks.proposals.scoring import _best_attack, _hp, _is_rule_box, _value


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
