"""The free-card pool: `Cards` indexes the entries by name / type / role."""
from collections import Counter

from app.services.decks import deck_pokemon as pm
from app.services.decks.deck_rules import is_pokemon, stage
from app.services.decks.proposals.consts import REACH, THIN_SUPPLY
from app.services.decks.proposals.scoring import (
    _allowed,
    _best_attack,
    _hp,
    _print_key,
    _type_of,
    _value,
    attack_score,
    fits,
)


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
