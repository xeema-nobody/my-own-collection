"""`propose`: candidates, clashes and one-card-away."""

from app.db.models import ENERGY_TYPES
from app.services.decks import deck_pokemon as pm
from app.services.decks import deck_trainers as tr
from app.services.decks.deck_rules import is_pokemon
from app.services.decks.proposals.build import _build
from app.services.decks.proposals.consts import (
    ARCH,
    BASIC_GATE,
    REPAIR_MAX_P,
    RESERVE,
    TOP_TYPES,
    TRIM_STEPS,
    Evaluate,
)
from app.services.decks.proposals.fill import _fit
from app.services.decks.proposals.plans import _dual_plan, _plans, _select, _theme_chains
from app.services.decks.proposals.pool import Cards
from app.services.decks.proposals.rank import (
    _band,
    _better,
    _lines_in,
    _noiser,
    _odds_key,
    _pt,
    _score,
    _thin_lines,
    hard_hitters,
)
from app.services.decks.proposals.scoring import _type_of, detect_theme
from app.services.decks.proposals.why import _why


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
