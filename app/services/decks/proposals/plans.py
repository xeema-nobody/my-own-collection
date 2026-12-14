"""Plans: which evolution lines a candidate deck is built around."""
from collections import Counter
from typing import Callable

from app.services.decks import deck_pokemon as pm
from app.services.decks.proposals.consts import PENALTY
from app.services.decks.proposals.pool import Cards
from app.services.decks.proposals.rank import _complete
from app.services.decks.proposals.scoring import _type_of


def _theme_chains(c: Cards, kind: str, val: str | None) -> list[list[str]]:
    if kind == "name":
        return [ch for ch in c.chains if any(val in n for n in ch)]
    if kind == "keyword":
        return [ch for ch in c.chains if any(val in n or val in " ".join(c.by_name[n][0].get("subtypes") or []).lower() for n in ch)]
    return c.chains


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
