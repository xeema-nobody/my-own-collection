"""Trainer choice for proposed decks (Step 8f B). Pure, offline: roles come from `trainer_type` + the card's effect text.

`classify` gives the roles a Trainer plays, `dead_reason` says why a Trainer cannot work in THIS deck (it needs an
owner's Pokémon, an energy type, the Lost Zone, a Rule Box Pokémon... the deck does not have), `pick` fills the Trainer
slots by role budget: draw / search first, then switch, recovery, acceleration, healing, tool, stadium, filler."""
import re
from collections import Counter

TRAINER_MAX = {"Supporter": 3, "Item": 4, "Pokémon Tool": 2, "Stadium": 2}   # copies per name
KIND_MAX = {"Pokémon Tool": 2, "Stadium": 2}                                  # total cards of the kind
SYMBOLS = {"G": "Grass", "R": "Fire", "W": "Water", "L": "Lightning", "P": "Psychic", "F": "Fighting", "D": "Darkness",
           "M": "Metal", "N": "Dragon", "Y": "Fairy"}
TYPE_WORDS = "Grass|Fire|Water|Lightning|Psychic|Fighting|Darkness|Metal|Dragon|Fairy"
OWNER = re.compile(r"((?:Team Rocket|[A-Z][A-Za-zé\.\-]*))'s Pokémon")
RULE_BOX_NEED = re.compile(r"Pokémon (?:ex|V|VSTAR|VMAX|GX)\b|Rule Box|Tera\b|Ancient\b|Future\b")
# role -> slots in a deck (draw and search share the "core" budget)
BUDGET = {"core": 8, "switch": 3, "recover": 2, "accel": 2, "heal": 1, "tool": 2, "stadium": 1}


def kind(e: dict) -> str:
    st = e.get("subtypes") or []
    tt = e.get("trainer_type")
    if tt == "Tool" or "Pokémon Tool" in st:
        return "Pokémon Tool"
    return next((k for k in ("Supporter", "Stadium", "Item") if k == tt or k in st), "Item")


def _text(e: dict) -> str:
    return (e.get("effect_text") or "").replace("\n", " ")


def classify(e: dict) -> dict[str, float]:
    """role -> value (higher = better). A card can have several; no data (no text) = {} (treated as filler)."""
    t, low, k = _text(e), _text(e).lower(), kind(e)
    out: dict[str, float] = {}
    m = re.search(r"draws? (\d+) cards?", low)
    if m or "draw cards until" in low or "draw a card" in low or re.search(r"\bdraws? (up to )?\d+\b", low):
        out["draw"] = float(m.group(1)) if m else 3.0
    if "search your deck for" in low:
        if "evolution pokémon" in low:
            out["search_evo"] = 5.0
        elif "basic energy" in low or "energy card" in low:
            out["search_energy"] = 3.0
        elif "pokémon" in low:
            out["search_pokemon"] = 4.0
        else:
            out["search_other"] = 1.5
    if re.search(r"switch (your|1 of your) active|switch out", low):
        out["switch"] = 3.0
    if "discard pile" in low and ("into your hand" in low or "to your hand" in low):
        out["recover"] = 2.0
    if re.search(r"attach .{0,40}energy", low):
        out["accel"] = 3.0
    if re.search(r"heal \d+ damage", low):
        out["heal"] = 1.0
    if k == "Pokémon Tool":
        out["tool"] = 2.0
    if k == "Stadium":
        out["stadium"] = 1.0
    if "supporter" == k.lower() and not out:
        out["other"] = 0.5
    return out


def dead_reason(e: dict, ctx: dict) -> str | None:
    """None when the Trainer can work in the deck described by `ctx` {types, names, subtypes, has_evo}."""
    t = _text(e)
    if not t:
        return None
    low = t.lower()
    if "lost zone" in low:
        return "needs the Lost Zone"
    if "guess" in low:
        return "a guessing game, not a plan"
    for owner in OWNER.findall(t):
        if not any(n.startswith(f"{owner}'s ") for n in ctx["names"]):
            return f"needs {owner}'s Pokémon"
    mentioned = {SYMBOLS[s] for s in re.findall(r"\{([GRWLPFDMNY])\}", t)} | set(re.findall(rf"\b({TYPE_WORDS}) (?:Pokémon|Energy)\b", t))
    if mentioned and not mentioned & ctx["types"]:
        return f"needs {'/'.join(sorted(mentioned))} cards"
    if RULE_BOX_NEED.search(t) and "don't have a rule box" not in low and "that don't have a rule box" not in low:
        if not ctx["subtypes"] & {"ex", "EX", "V", "VSTAR", "VMAX", "GX", "MEGA", "Radiant"}:
            return "needs a Rule Box Pokémon"
    if "evolution pokémon" in low and "search your deck for" in low and not ctx["has_evo"]:
        return "searches Evolutions, the deck has none"
    return None


def _rank(e: dict, roles: dict[str, float]) -> tuple:
    core = max(roles.get("draw", 0), roles.get("search_evo", 0), roles.get("search_pokemon", 0), roles.get("search_energy", 0), 0)
    return (-core, -sum(roles.values()), -e["quantity"], e["name"], e["stack_id"])


def pick(b, pool: list[dict], ctx: dict, budget: int, power: str) -> dict:
    """Add up to `budget` Trainer cards to the running deck `b` (it enforces copies, 4-by-name, ACE SPEC, ...).
    Returns {"roles": Counter of cards per role, "dead": names skipped as unplayable here}."""
    cands, dead = [], []
    for e in pool:
        if e.get("supertype") != "Trainer" or e["quantity"] <= 0:
            continue
        why = dead_reason(e, ctx)
        if why:
            dead.append((e["name"], why))
            continue
        cands.append((e, classify(e)))
    cands.sort(key=lambda c: _rank(*c))
    roles: Counter = Counter()
    left = {"core": BUDGET["core"] + (1 if ctx.get("has_evo") else 0) + ctx.get("core_bonus", 0), **{k: v for k, v in BUDGET.items() if k != "core"}}

    def take(e, rolekey, n):
        got = b.add(e, min(n, TRAINER_MAX[kind(e)] - b.names[e["name"]]), kind(e))
        if got:
            roles[rolekey] += got
        return got

    def slot(roles_of: dict) -> str | None:
        if any(r in roles_of for r in ("draw", "search_evo", "search_pokemon", "search_energy")):
            return "core"
        return next((r for r in ("switch", "recover", "accel", "heal", "tool", "stadium") if r in roles_of), None)

    for e, r in cands:    # role budgets first
        if budget <= 0:
            break
        s = slot(r)
        if s and left[s] > 0:
            got = take(e, s, min(TRAINER_MAX[kind(e)], left[s], budget))
            left[s] -= got
            budget -= got
    for e, r in cands:    # then filler: anything playable, best first
        if budget <= 0:
            break
        if e["quantity"] - b.qty[e["stack_id"]] > 0:
            budget -= take(e, slot(r) or "other", min(TRAINER_MAX[kind(e)], budget))
    return {"roles": roles, "dead": dead}
