"""MTG Commander rules + report (Step 9d). Pure: no DB, no network. Spec: docs/mtg-deck-rules.md.

Input `entries` = catalog card dicts (see `mtg_card`) plus `{quantity, commander: bool, value, virtual?}`; a virtual
entry is a free basic land (no stack). Same three severities as the Pokémon report: error (not ready), warning
(playable, weak), info (advice)."""
from app.services.mtg import mtg_card as mc
from app.services.mtg import mtg_deck as k

WUBRG = "WUBRG"


def _msg(code: str, text: str, **extra) -> dict:
    return {"code": code, "text": text, **extra}


def _num(x: float):
    return int(x) if float(x).is_integer() else x


def tight(identity: list[str], pips: dict[str, int]) -> bool:
    """The mana is tight (colourless utility lands must not crowd out coloured sources): many colours or many pips."""
    return len(identity) >= k.TIGHT_COLOURS or sum(pips.values()) >= k.TIGHT_PIPS


def identity_of(commanders: list[dict]) -> list[str]:
    s = {x for c in commanders for x in mc.colour_identity(c)}
    return sorted(s, key=WUBRG.index)


def deck_pips(entries: list[dict]) -> dict[str, int]:
    """Coloured pips of every spell in the deck, the commander(s) included (lands have none)."""
    out: dict[str, int] = {}
    for e in entries:
        if mc.land_weight(e) == 1.0:
            continue
        for col, n in mc.pips(e).items():
            out[col] = out.get(col, 0) + n * e["quantity"]
    return {c: out[c] for c in WUBRG if c in out}


def analyse(deck: dict, entries: list[dict], pool: list[dict] | None = None, missing: int = 0, power: str | None = None) -> dict:
    power = power or (deck or {}).get("power") or "mid"
    errors: list[dict] = []
    warnings: list[dict] = []
    info: list[dict] = []
    cmds = [e for e in entries if e.get("commander")]
    rest = [e for e in entries if not e.get("commander")]
    total = sum(e["quantity"] for e in entries)
    identity = identity_of(cmds)
    pips = deck_pips(entries)

    # --- hard rules ---
    if total != k.DECK_SIZE:
        errors.append(_msg("size", f"{total} / {k.DECK_SIZE} cards" + (f": {k.DECK_SIZE - total} to add" if total < k.DECK_SIZE else f": {total - k.DECK_SIZE} too many")))
    if not cmds:
        errors.append(_msg("commander", "No commander picked"))
    elif len(cmds) == 1:
        if not mc.commander_eligible(cmds[0]):
            errors.append(_msg("commander", f"{cmds[0]['name']} cannot be a commander", name=cmds[0]["name"]))
    elif len(cmds) == 2:
        if not mc.can_pair(cmds[0], cmds[1]):
            errors.append(_msg("pair", f"{cmds[0]['name']} and {cmds[1]['name']} cannot be commanders together", names=[c["name"] for c in cmds]))
    else:
        errors.append(_msg("pair", f"{len(cmds)} commanders: at most two (a legal pair)"))
    names: dict[str, int] = {}
    caps: dict[str, int] = {}
    for e in entries:
        names[e["name"]] = names.get(e["name"], 0) + e["quantity"]
        caps[e["name"]] = mc.copy_cap(e)
    for n, q in sorted(names.items()):
        if q > caps[n]:
            errors.append(_msg("singleton", f"{n}: {q} copies" + (f" (up to {caps[n]} allowed)" if caps[n] > 1 else ""), name=n, quantity=q))
    if cmds:
        bad = sorted({e["name"] for e in rest if any(x not in identity for x in mc.colour_identity(e))})
        for n in bad:
            errors.append(_msg("identity", f"{n} is outside the commander's colour identity ({''.join(identity) or 'colourless'})", name=n))
    if missing:
        errors.append(_msg("owned", f"{missing} card{'s' if missing != 1 else ''} in the deck {'are' if missing != 1 else 'is'} no longer owned", count=missing))

    # --- counts ---
    lands = sum(mc.land_weight(e) * e["quantity"] for e in rest)
    land_cards = [e for e in rest if mc.land_weight(e) == 1.0]
    basics = sum(e["quantity"] for e in land_cards if mc.is_basic(e))
    util = [e for e in land_cards if mc.land_class(e, identity) == "utility"]
    n_util = sum(e["quantity"] for e in util)
    counts = {"total": total, "commanders": len(cmds), "lands": _num(lands), "basic": basics, "nonbasic_lands": sum(e["quantity"] for e in land_cards) - basics,
              "utility_lands": n_util, "virtual": sum(e["quantity"] for e in entries if e.get("virtual"))}

    # --- lands (warnings) ---
    judged = total >= 40
    if judged:
        lo, hi = k.LAND_WARN
        if lands < lo or lands > hi:
            warnings.append(_msg("lands", f"{_num(lands)} lands (usual {k.LAND_USUAL[0]}-{k.LAND_USUAL[1]}, warning below {lo} / above {hi})", count=_num(lands)))
        elif not k.LAND_USUAL[0] <= lands <= k.LAND_USUAL[1]:
            info.append(_msg("lands", f"{_num(lands)} lands (usual {k.LAND_USUAL[0]}-{k.LAND_USUAL[1]})", count=_num(lands)))
        cap = k.UTILITY_CAP if tight(identity, pips) else k.UTILITY_CAP_LOOSE
        if identity and n_util > cap:
            warnings.append(_msg("utility", f"{n_util} colourless utility lands (at most {cap} with these colours)", count=n_util, cap=cap))
        have_src = {c: sum(e["quantity"] for e in land_cards if c in mc.colour_identity(e) or c in mc.basic_colours(e)) for c in identity}
        for c in identity:
            if pips.get(c) and not have_src[c]:
                warnings.append(_msg("source", f"No land makes {c}, but the deck has {pips[c]} {c} pips", colour=c))

    # --- roles, curve ---
    roles: dict[str, int] = {}
    for e in rest:
        w = mc.land_weight(e)
        r = "land" if w == 1.0 else mc.read_roles(e)["role"]
        if r:
            roles[r] = roles.get(r, 0) + e["quantity"]
    tmin, tmax = k.TUTORS[power if power in k.TUTORS else "mid"]
    targets = [{"role": r, "have": roles.get(r, 0), "target": t} for r, t in k.ROLE_TARGETS.items()]
    targets.append({"role": "tutor", "have": roles.get("tutor", 0), "target": tmax, "min": tmin})
    if total >= 60:
        for t in targets[:-1]:
            if t["have"] < t["target"]:
                info.append(_msg("role", f"{t['role']} {t['have']} / {t['target']}", role=t["role"]))
        if roles.get("tutor", 0) > tmax:
            info.append(_msg("role", f"tutor {roles['tutor']} (a {power} deck usually runs {tmin}-{tmax})", role="tutor"))
    curve = [0] * 8
    spells = [e for e in rest if mc.land_weight(e) < 1.0]
    for e in spells:
        curve[mc.cmc_bucket(e)] += e["quantity"]
    n_sp = sum(e["quantity"] for e in spells)
    if n_sp >= 20:
        avg = sum((e.get("cmc") or 0) * e["quantity"] for e in spells) / n_sp
        if avg > 3.6:
            info.append(_msg("curve", f"Average mana value {avg:.1f}: the curve is top-heavy", avg=round(avg, 2)))

    # --- suggestions: only from the free pool, never "buy" ---
    suggestions = []
    if pool and cmds and len(roles) >= 0:
        short = [t["role"] for t in targets[:-1] if t["have"] < t["target"]]
        for p in pool:
            if p["name"] not in names and p.get("quantity", 0) > 0 and mc.read_roles(p)["role"] in short:
                suggestions.append({"card_id": p["card_id"], "name": p["name"], "free": p["quantity"], "why": f"fills {mc.read_roles(p)['role']}"})
        suggestions = suggestions[:12]

    ready = not errors
    if errors:
        verdict = "Not ready: " + errors[0]["text"] + (f" (+{len(errors) - 1} more)" if len(errors) > 1 else "")
    else:
        verdict = "Ready, 100 cards" + (f", {warnings[0]['text']}" if warnings else "")
    return {"counts": counts, "commanders": [c["name"] for c in cmds], "identity": identity, "errors": errors, "warnings": warnings, "info": info,
            "roles": roles, "targets": targets, "curve": curve, "pips": pips, "suggestions": suggestions, "power": power,
            "ready": ready, "verdict": verdict}
