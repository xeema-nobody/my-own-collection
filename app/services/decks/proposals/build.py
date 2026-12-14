"""One candidate deck from a plan (`_build`)."""
from collections import Counter
from typing import Callable

from app.services.decks import deck_energy as de
from app.services.decks import deck_pokemon as pm
from app.services.decks import deck_trainers as tr
from app.services.decks.deck_rules import DECK_SIZE, is_pokemon
from app.services.decks.proposals.consts import (
    ARCH,
    BOUNDS,
    ENERGY_MAX,
    POKEMON_MAX,
    REPAIR_MAX_P,
    REPAIR_MIN_T,
    SHORT_P_MAX,
    Evaluate,
)
from app.services.decks.proposals.fill import (
    _add_chain,
    _Build,
    _fill_basics,
    _fill_junk,
    _fill_plain,
    _fill_weak,
    _line_issues,
    _repair,
)
from app.services.decks.proposals.pool import Cards
from app.services.decks.proposals.rank import _band, _basic_split, support_key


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
