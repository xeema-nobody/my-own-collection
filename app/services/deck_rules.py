"""Pokémon deck rules + cohesion report (roadmap Step 8b). Pure: no DB, no network, offline heuristics.

The rules are written in docs/pokemon-deck-rules.md. Input entries are plain dicts built by `services/decks.py`:
  {card_id, name, supertype, subtypes, types, evolves_from, attacks, abilities, quantity, value (stack total, cents|None),
   has_data (catalog carries evolution / attack data: False for cards imported before Step 8b)}.
Severity: error (deck not ready), warning (playable, weak), info (advice, never "fix this")."""
from collections import Counter

DECK_SIZE = 60
RULE_BOX = {"EX", "GX", "V", "VMAX", "VSTAR", "MEGA", "BREAK", "Radiant", "V-UNION", "Prism Star"}
ONE_COPY = {"ACE SPEC": "ACE SPEC cards", "Radiant": "Radiant Pokémon"}   # max 1 in the whole deck
RANGES = {"pokemon": (12, 20), "trainer": (20, 30), "energy": (8, 16)}
MIN_ENERGY_PER_TYPE = 4
BASIC_WARN, BASIC_INFO, ENERGY_T2_WARN = 0.80, 0.90, 0.70   # Monte-Carlo opening thresholds (8c)


def is_pokemon(e: dict) -> bool:
    return e.get("supertype") == "Pokémon"


def is_basic_energy(e: dict) -> bool:
    return e.get("supertype") == "Energy" and "Basic" in (e.get("subtypes") or [])


def is_basic_pokemon(e: dict) -> bool:
    return is_pokemon(e) and "Basic" in (e.get("subtypes") or [])


def stage(e: dict) -> int | None:
    st = e.get("subtypes") or []
    return 2 if "Stage 2" in st else 1 if "Stage 1" in st else 0 if "Basic" in st else None


def _msg(code: str, text: str, **extra) -> dict:
    return {"code": code, "text": text, **extra}


def _counts(entries: list[dict], energy: dict[str, int]) -> dict:
    basic_e = sum(energy.values())
    c = {"pokemon": 0, "trainer": 0, "energy": basic_e, "basic_energy": basic_e, "cards": 0}
    for e in entries:
        n = e["quantity"]
        c["cards"] += n
        if is_pokemon(e):
            c["pokemon"] += n
        elif e.get("supertype") == "Trainer":
            c["trainer"] += n
        elif e.get("supertype") == "Energy":
            c["energy"] += n
    c["total"] = c["cards"] + basic_e
    return c


def _name_totals(entries: list[dict]) -> Counter:
    t: Counter = Counter()
    for e in entries:
        if not is_basic_energy(e):
            t[e["name"]] += e["quantity"]
    return t


def _suggest_level(entries: list[dict]) -> str:
    stages = [stage(e) for e in entries if is_pokemon(e)]
    abilities = sum(e["quantity"] for e in entries if e.get("abilities"))
    if 2 in stages or abilities >= 4:
        return "advanced"
    if 1 in stages or abilities:
        return "intermediate"
    return "beginner"


def _suggest_power(entries: list[dict]) -> str:
    box = sum(e["quantity"] for e in entries if set(e.get("subtypes") or []) & RULE_BOX or e["name"].endswith(" ex"))
    value = sum(e["value"] or 0 for e in entries)
    if box >= 5 or value >= 3000:
        return "strong"
    if box >= 2 or value >= 1000:
        return "mid"
    return "casual"


def analyse(deck: dict, entries: list[dict], pool: list[dict] | None = None, stats: dict | None = None) -> dict:
    """Validate + report one deck. `pool` = free inventory copies not in this deck (swap suggestions only).
    `stats` = Monte-Carlo opening odds from `playtest.stats` (8c, optional): adds warnings and a verdict clause."""
    energy = {k: v for k, v in (deck.get("energy") or {}).items() if v > 0}
    c = _counts(entries, energy)
    errors: list[dict] = []
    warnings: list[dict] = []
    info: list[dict] = []
    weak: list[dict] = []

    # --- hard rules (docs section 1) ---
    if c["total"] != DECK_SIZE:
        errors.append(_msg("size", f"{c['total']} / {DECK_SIZE} cards" + (f" ({DECK_SIZE - c['total']} to add)" if c["total"] < DECK_SIZE else f" ({c['total'] - DECK_SIZE} too many)")))
    for name, n in sorted(_name_totals(entries).items()):
        if n > 4:
            errors.append(_msg("copies", f"{name}: {n} copies (max 4 by name across all prints)", name=name))
    if c["pokemon"] and not any(is_basic_pokemon(e) for e in entries):
        errors.append(_msg("no_basic", "No Basic Pokémon: the deck cannot start"))
    elif c["cards"] and not c["pokemon"]:
        errors.append(_msg("no_basic", "No Pokémon in the deck"))
    for sub, label in ONE_COPY.items():
        n = sum(e["quantity"] for e in entries if sub in (e.get("subtypes") or []))
        if n > 1:
            errors.append(_msg("one_copy", f"{n} {label} (max 1 in the deck)", subtype=sub))
    for e in entries:
        if "Prism Star" in (e.get("subtypes") or []) and e["quantity"] > 1:
            errors.append(_msg("one_copy", f"{e['name']}: Prism Star, {e['quantity']} copies (max 1)", name=e["name"]))

    # --- catalog data gaps: the checks below need evolves_from / attacks (imported since Step 8b) ---
    gap = sorted({e["name"] for e in entries if is_pokemon(e) and not e.get("has_data")})
    if gap:
        info.append(_msg("catalog_gap", f"{len(gap)} Pokémon lack evolution / attack data (catalog imported before 8b): re-import their sets to enable those checks", names=gap))
    ok = [e for e in entries if is_pokemon(e) and e.get("has_data")]

    # --- evolution lines, by name across sets (docs section 2) ---
    names = {e["name"].lower() for e in entries if is_pokemon(e)}
    has_candy = any(e["name"].lower() == "rare candy" for e in entries)
    stage_n: Counter = Counter()
    for e in ok:
        stage_n[(stage(e), e["name"])] += e["quantity"]
    for e in ok:
        s, frm = stage(e), e.get("evolves_from")
        if s in (1, 2) and frm and frm.lower() not in names:
            text = f"{e['name']} evolves from {frm}, which is not in the deck"
            if s == 2 and has_candy:
                info.append(_msg("line_candy", text + " (Rare Candy can skip the Stage 1)", name=e["name"], needs=frm))
            else:
                warnings.append(_msg("line_gap", text, name=e["name"], needs=frm))
                weak.append({"name": e["name"], "why": f"missing {frm}"})
    for e in ok:
        if stage(e) == 2:
            frm = e.get("evolves_from") or ""
            n1 = sum(v for (s, nm), v in stage_n.items() if s == 1 and nm.lower() == frm.lower())
            if n1 and e["quantity"] > n1:
                info.append(_msg("ratio", f"{e['name']} x{e['quantity']} but only {n1} {frm}", name=e["name"]))
    basics = sum(e["quantity"] for e in entries if is_basic_pokemon(e))
    if 0 < basics < 4 and c["total"] >= 40:
        info.append(_msg("few_basics", f"Only {basics} Basic Pokémon: risky opening hand"))

    # --- type balance (warnings) ---
    if c["total"] >= 40:
        for k, label in (("pokemon", "Pokémon"), ("trainer", "Trainers"), ("energy", "Energy")):
            lo, hi = RANGES[k]
            if c[k] < lo or c[k] > hi:
                warnings.append(_msg("balance", f"{c[k]} {label} (usual range {lo}-{hi})", kind=k))

    # --- energy vs attack costs ---
    for e in ok:
        need = {t for a in e.get("attacks") or [] for t in a.get("cost") or [] if t != "Colorless"}
        for t in sorted(need):
            have = energy.get(t, 0)
            if have == 0 and not any(x.get("supertype") == "Energy" and x["quantity"] for x in entries):
                warnings.append(_msg("energy_missing", f"{e['name']} needs {t} energy: the deck has none", name=e["name"], type=t))
                weak.append({"name": e["name"], "why": f"no {t} energy"})
            elif 0 < have < MIN_ENERGY_PER_TYPE:
                info.append(_msg("energy_low", f"{e['name']} needs {t}: only {have} {t} energy", name=e["name"], type=t))

    # --- suggestions: only from the free inventory (never "buy") ---
    suggestions = []
    wanted = {w["needs"].lower(): w["needs"] for w in warnings + info if w.get("needs")}
    for p in pool or []:
        if p["name"].lower() in wanted and p["quantity"] > 0:
            suggestions.append({"card_id": p["card_id"], "name": p["name"], "free": p["quantity"],
                                "why": f"completes the line of {', '.join(sorted({w['name'] for w in warnings + info if (w.get('needs') or '').lower() == p['name'].lower()}))}"})

    odds = ""
    if stats:
        pb, pe = stats["p_basic_opening"], stats["p_energy_turn2"]
        odds = f"Basic in opening hand {pb:.0%}, energy by turn 2 {pe:.0%}"
        if pb < BASIC_WARN:
            warnings.append(_msg("odds_basic", f"Only {pb:.0%} of openings have a Basic Pokémon (mulligans likely)", p=pb))
        elif pb < BASIC_INFO:
            info.append(_msg("odds_basic", f"{pb:.0%} of openings have a Basic Pokémon: a few more Basics would help", p=pb))
        if pe < ENERGY_T2_WARN:
            warnings.append(_msg("odds_energy", f"Only {pe:.0%} of games see an energy by turn 2", p=pe))

    level, power = _suggest_level(entries), _suggest_power(entries)
    ready = not errors
    if errors:
        verdict = "Not ready: " + errors[0]["text"] + (f" (+{len(errors) - 1} more)" if len(errors) > 1 else "")
    else:
        verdict = f"Playable, {level}-friendly" + (f", {len(weak)} weak slot{'s' if len(weak) != 1 else ''}" if weak else "") \
            + (f", {warnings[0]['text']}" if warnings and not weak else "") + (f" ({odds})" if odds else "")
    return {"counts": c, "errors": errors, "warnings": warnings, "info": info, "weak": weak, "suggestions": suggestions,
            "suggested_level": level, "suggested_power": power, "ready": ready, "verdict": verdict, "playtest": stats}
