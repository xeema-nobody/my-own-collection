"""MTG Commander deck generator (Step 9d). Pure: no DB, no network, same inputs + seed = same deck.

Spec: docs/mtg-deck-rules.md sections 6-8. Pool entries = catalog card dicts + `{stack_id, quantity (free copies), unit
(cents|None), price (cents|None: lowest non-foil price of the name across owned prints)}`. Role counts are SOFT targets: a
thin pool leaves one unmet and the why-list says why. Constants live in `mtg_deck.py` (tuned only with the user)."""
import random

from app.services import mtg_card as mc
from app.services import mtg_deck as k
from app.services.mtg_deck_rules import analyse, deck_pips, identity_of, tight

PLAIN_ROLES = ("ramp", "draw", "removal", "sweeper")


def _pick_stack(rows: list[dict]) -> dict:
    """One stack per name: duplicates first (the user keeps the pretty single), then the cheapest."""
    return sorted(rows, key=lambda r: (-(r["quantity"] > 1), r.get("unit") if r.get("unit") is not None else 0, r["stack_id"] or ""))[0]


def _theme(commanders: list[dict], pool: list[dict]) -> tuple[str | None, list[str]]:
    """Top theme of the commander(s): the one whose total on-theme pool cards is highest; ties follow THEME_ORDER."""
    tags: set[str] = set()
    tribes: list[str] = []
    for c in commanders:
        tags |= mc.theme_tags(c)
        for t in mc.tribes(c):
            if t not in tribes:
                tribes.append(t)
    if tribes:
        tags.add("tribal")
    totals = {}
    for t in tags:
        totals[t] = sum(1 for p in pool if (mc.tribal_match(p, tribes) if t == "tribal" else t in p["_themes"]))
    best = [t for t in k_order() if t in totals and totals[t] > 0]
    if not best:
        return None, tribes
    top = max(totals[t] for t in best)
    return next(t for t in best if totals[t] == top), tribes


def k_order() -> tuple[str, ...]:
    return mc.THEME_ORDER


def _is_fast_mana(c: dict, role: str | None) -> bool:
    return role == "ramp" and (c.get("cmc") or 0) <= 1 and mc.card_kind(c) == "artifact"


def propose_one(pool: list[dict], commanders: list[dict], power: str, seed: int, cand: int) -> dict:
    ident = identity_of(commanders)
    rng = random.Random(f"{seed}:{cand}")
    noise = 0.0 if seed == 0 and cand == 0 else k.NOISE
    n_cmd = len(commanders)
    cmd_names = {c["name"] for c in commanders}
    left_out: list[dict] = []
    why: list[str] = []

    # --- pool: one stack per name, in identity, never the commander, never dead ---
    by_name: dict[str, list[dict]] = {}
    owned_basics: dict[str, dict] = {}
    outside = 0
    for p in pool:
        if p["name"] in cmd_names:
            continue
        if mc.is_basic(p):
            if p["name"].removeprefix("Snow-Covered ") in mc.BASIC_COLOURS and all(x in ident for x in mc.colour_identity(p)):
                owned_basics.setdefault(p["name"], p)
            continue
        if any(x not in ident for x in mc.colour_identity(p)):
            outside += 1
            continue
        by_name.setdefault(p["name"], []).append(p)
    cards = []
    for name, rows in sorted(by_name.items()):
        p = dict(_pick_stack(rows))
        info = mc.read_roles(p)
        if info["dead"]:
            left_out.append({"name": name, "why": "marked dead in mtg_rules.json"})
            continue
        p["_role"], p["_tags"], p["_themes"] = info["role"], info["tags"], mc.theme_tags(p)
        p["_price"] = rows[0].get("price") if rows[0].get("price") is not None else p.get("price")
        cards.append(p)
    theme, tribes = _theme(commanders, cards)

    # --- score ---
    priced = sorted({p["_price"] for p in cards if p["_price"] is not None})
    def pct(price):
        return 0.5 if price is None or len(priced) < 2 else priced.index(price) / (len(priced) - 1)
    for p in cards:
        role = p["_role"]
        s = 1.0 - k.CMC_PENALTY * max(0, (p.get("cmc") or 0) - 3)
        if p["_price"] is not None:
            if power == "casual" and pct(p["_price"]) < k.PRICE_CASUAL_BELOW:
                s += k.PRICE_BONUS
            elif power == "strong" and pct(p["_price"]) >= k.PRICE_STRONG_ABOVE:
                s += k.PRICE_BONUS
        if power == "strong" and (role == "tutor" or _is_fast_mana(p, role)):
            s += k.FAST_MANA_BONUS
        on = bool(theme) and (mc.tribal_match(p, tribes) if theme == "tribal" else theme in p["_themes"])
        p["_on"] = on
        s *= k.THEME_WEIGHT if on else 1.0
        p["_score"] = s * (1 + noise * rng.uniform(-1, 1)) if noise else s
    rank = lambda xs: sorted(xs, key=lambda p: (-p["_score"], p["name"]))

    # --- casual leaves out tutors and fast mana ---
    cards2 = []
    for p in cards:
        if power == "casual" and (p["_role"] == "tutor" or _is_fast_mana(p, p["_role"])):
            left_out.append({"name": p["name"], "why": "casual deck: no tutors or fast mana"})
        else:
            cards2.append(p)
    cards = cards2

    lands_pool = [p for p in cards if mc.land_weight(p) == 1.0]
    spells = [p for p in cards if mc.land_weight(p) < 1.0]

    # --- nonbasic lands: fixing, then identity lands (more identity colours first), then utility up to the cap ---
    pips_all = {}
    chosen: list[dict] = []
    def lclass(p):
        return mc.land_class(p, ident)
    lands_sorted = rank(lands_pool)
    fixing = [p for p in lands_sorted if lclass(p) == "fixing" and ident]
    coloured = sorted([p for p in lands_sorted if lclass(p) == "coloured"], key=lambda p: (-len(set(mc.colour_identity(p))), -p["_score"], p["name"]))
    utility = [p for p in lands_sorted if lclass(p) == "utility"]
    nb = fixing + coloured
    chosen_lands = nb[:k.LAND_TARGET]
    if len(chosen_lands) < k.LAND_TARGET:
        pre_pips = {}
        for c in commanders + spells[:60]:
            for col, n in mc.pips(c).items():
                pre_pips[col] = pre_pips.get(col, 0) + n
        cap = k.UTILITY_CAP if tight(ident, pre_pips) else k.UTILITY_CAP_LOOSE
        cap = cap if ident else k.LAND_TARGET
        chosen_lands += utility[: min(cap, k.LAND_TARGET - len(chosen_lands))]
    for p in lands_sorted:
        if p not in chosen_lands:
            left_out.append({"name": p["name"], "why": "land: not needed (" + ("utility cap" if lclass(p) == "utility" else "land slots full") + ")"})

    # --- spell slots: role slots first (on-theme first inside a role), then the rest by score ---
    slots = k.DECK_SIZE - n_cmd - k.LAND_TARGET
    tmin, tmax = k.TUTORS[power]
    targets = {**k.ROLE_TARGETS, "tutor": tmax}
    picked: list[dict] = []
    used: set[str] = set()
    got: dict[str, int] = {}
    for role, t in targets.items():
        for p in rank([x for x in spells if x["_role"] == role])[:t]:
            if len(picked) >= slots:
                break
            picked.append(p)
            used.add(p["name"])
            got[role] = got.get(role, 0) + 1
    left = [x for x in spells if x["name"] not in used and x["_role"] != "tutor"]
    # a role that already met its target only overflows into the filler when nothing else is left
    rest = rank([x for x in left if x["_role"] not in targets]) + rank([x for x in left if x["_role"] in targets])
    tut_extra = [x for x in spells if x["_role"] == "tutor" and x["name"] not in used]
    for p in tut_extra:
        left_out.append({"name": p["name"], "why": f"tutor: {power} deck uses at most {tmax}"})
    # lands fixed so far; basics = what the 37-land target still needs after nonbasics and modal land credit
    need_spells = slots
    while True:
        for p in rest:
            if len(picked) >= need_spells:
                break
            if p["name"] in used:
                continue
            picked.append(p)
            used.add(p["name"])
        mdfc = sum(1 for p in picked if 0 < mc.land_weight(p) < 1)
        n_basic = max(0, int(k.LAND_TARGET - len(chosen_lands) - mdfc * k.MDFC_LAND))
        want = k.DECK_SIZE - n_cmd - len(chosen_lands) - n_basic
        if len(picked) >= want or len(used) >= len(spells) - len(tut_extra):
            break
        need_spells = want
    picked = picked[: max(0, k.DECK_SIZE - n_cmd - len(chosen_lands) - n_basic)] if len(picked) > k.DECK_SIZE - n_cmd - len(chosen_lands) - n_basic else picked
    sel_names = {p["name"] for p in picked}
    for p in rank(spells):
        if p["name"] not in sel_names and p["name"] not in {x["name"] for x in left_out}:
            left_out.append({"name": p["name"], "why": "no slot left (a better card took it)"})

    # --- basics by the pip split of the chosen spells + commander(s) ---
    gap = k.DECK_SIZE - n_cmd - len(picked) - len(chosen_lands) - n_basic    # thin pool: more basics, reported as missing slots
    n_basic += max(0, gap)
    pips = deck_pips([{**c, "quantity": 1} for c in commanders + picked])
    basics = _split_basics(ident, pips, n_basic)

    entries = [{**c, "stack_id": c.get("stack_id"), "card_id": c.get("card_id"), "quantity": 1, "commander": True, "value": c.get("unit")} for c in commanders]
    for p in picked + chosen_lands:
        entries.append({**{x: v for x, v in p.items() if not x.startswith("_")}, "quantity": 1, "commander": False, "value": p.get("unit")})
    basic_fill: dict[str, int] = {}
    for name, n in basics.items():
        own = owned_basics.get(name)
        take = min(n, own["quantity"]) if own else 0
        if take:
            entries.append({**{x: v for x, v in own.items() if not x.startswith("_")}, "quantity": take, "commander": False, "value": None})
        if n - take:
            entries.append({**mc.basic_doc(name), "stack_id": None, "card_id": None, "quantity": n - take, "commander": False, "virtual": True, "value": None})
            basic_fill[name] = n - take
    rep = analyse({"power": power}, entries, power=power)

    # --- why-list ---
    shortfalls = []
    for role, t in targets.items():
        have = rep["roles"].get(role, 0)
        if role == "tutor" and tmax == 0:
            continue
        if have < t:
            avail = sum(1 for x in spells if x["_role"] == role)
            reason = "not enough owned " + role if avail <= have else "better theme cards took the slots"
            shortfalls.append({"role": role, "have": have, "target": t, "reason": reason})
    if theme:
        why.append(f"Theme: {theme}" + (f" ({', '.join(tribes)})" if theme == "tribal" else "") + f", {sum(1 for p in picked if p['_on'])} on-theme cards")
    else:
        why.append("Theme: none found in the commander's text; picked by role and value")
    why.append("Roles: " + ", ".join(f"{r} {rep['roles'].get(r, 0)}/{t}" for r, t in targets.items() if not (r == 'tutor' and tmax == 0)))
    for s in shortfalls:
        why.append(f"{s['role']} {s['have']} / {s['target']}: {s['reason']}")
    nb_n = sum(1 for _ in chosen_lands)
    why.append(f"Lands: {rep['counts']['lands']} ({nb_n} nonbasic, {n_basic} basic, {sum(basic_fill.values())} free fill)" + (", Wastes only (colourless commander)" if not ident else ""))
    avg = sum((p.get("cmc") or 0) for p in picked) / max(1, len(picked))
    why.append(f"Curve: average mana value {avg:.1f}")
    if gap > 0:
        why.append(f"{gap} slot{'s' if gap != 1 else ''} missing: the owned pool is thin, filled with basics")
    if outside:
        why.append(f"{outside} owned cards are outside the colour identity")
    missing = sum(max(0, s["target"] - s["have"]) for s in shortfalls)
    return {"entries": entries, "report": rep, "theme": theme, "tribes": tribes, "basic_fill": basic_fill, "why": why,
            "left_out": left_out[:40], "shortfalls": shortfalls, "missing": missing + gap, "gap": gap, "outside": outside}


def _split_basics(ident: list[str], pips: dict[str, int], n: int) -> dict[str, int]:
    """Basics by coloured pip share (largest remainder, ties by WUBRG); a colourless identity gets Wastes only."""
    if n <= 0:
        return {}
    if not ident:
        return {"Wastes": n}
    w = {c: pips.get(c, 0) for c in ident}
    tot = sum(w.values())
    if not tot:
        w = {c: 1 for c in ident}
        tot = len(ident)
    raw = {c: n * w[c] / tot for c in ident}
    out = {c: int(raw[c]) for c in ident}
    left = n - sum(out.values())
    for c in sorted(ident, key=lambda c: (-(raw[c] - out[c]), "WUBRG".index(c)))[:left]:
        out[c] += 1
    return {mc.COLOUR_OF_BASIC[c]: v for c, v in out.items() if v}


def propose(pool: list[dict], commanders: list[dict], power: str = "mid", count: int = 3, seed: int = 0) -> dict:
    cands = [propose_one(pool, commanders, power, seed, i) for i in range(count)]
    seen, out = set(), []
    for c in cands:     # identical decks (a tiny pool) are shown once
        sig = tuple(sorted((e["name"], e["quantity"]) for e in c["entries"]))
        if sig not in seen:
            seen.add(sig)
            out.append(c)
    return {"candidates": out}
