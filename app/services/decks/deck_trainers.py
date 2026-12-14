"""Trainer choice for proposed decks (Step 8f B, D1 of proposals v4). Pure, offline.

Each Trainer is read into a `Rule` from its `effect_text`: what the deck must contain (`requires`), what the card acts on
(`targets`, e.g. the holder of a Tool), what it does (`effects`: role -> value) and what makes it worse (`penalties`).
`app/services/trainer_rules.json` (hand-checked, keyed by exact card name) overrides any field the parser gets wrong.
`live_targets` resolves a card against the deck's Pokémon (0 = dead, with a reason), `max_copies` sizes it by its targets,
`score` ranks by usefulness (copies owned only break ties), `pick` fills the slots by role budget with live cards only and
reports `left_out` [{name, reason}]. Rules: docs/pokemon-deck-rules.md section 12."""
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from app.services.decks.deck_rules import RULE_BOX, stage

TRAINER_MAX = {"Supporter": 3, "Item": 4, "Pokémon Tool": 2, "Stadium": 2}   # copies per name
KIND_MAX = {"Pokémon Tool": 2, "Stadium": 2}                                  # total cards of the kind
SYMBOLS = {"G": "Grass", "R": "Fire", "W": "Water", "L": "Lightning", "P": "Psychic", "F": "Fighting", "D": "Darkness",
           "M": "Metal", "N": "Dragon", "Y": "Fairy"}
TYPE_WORDS = "Grass|Fire|Water|Lightning|Psychic|Fighting|Darkness|Metal|Dragon|Fairy"
OWNER = re.compile(r"((?:Team Rocket|[A-Z][A-Za-zé\.\-]*))'s Pokémon")
HOLDER = re.compile(r"\b[Tt]he (Pokémon(?: (?:VMAX|VSTAR|V|ex|GX))?|[A-Z][\w'’\.&\-]*(?: [\w'’\.&\-]+){0,3}?) (?:this card is attached to|that this card)")
ROLES = {"draw", "search_evo", "search_pokemon", "search_energy", "search_trainer", "switch", "gust", "recover", "accel", "heal",
         "tool", "stadium", "damage_boost", "disruption", "setup"}
CORE = ("draw", "search_evo", "search_pokemon", "search_energy", "search_trainer", "setup")
PENALTY = {"coin": 3.0, "ends_turn": 6.0, "shuffle_hand": 1.0, "conditional": 5.0, "timing": 3.0, "prize": 3.0, "discard_hand": 6.0}
# distinct Supporter cards with the penalty a deck may hold (12.11); copies of each stay <= 3
SUPPORTER_CAPS = {"shuffle_hand": 2, "ends_turn": 1, "conditional": 1}
ITEM_MAX = 18                                  # Item cards in a deck
STAPLES = (("Boss's Orders", "gust"), ("Professor's Research", "core"), ("Ultra Ball", "core"), ("Switch", "switch"))   # role hints
PRED_HEADS = {"any", "coin_attack", "basic", "evolution", "stage1", "stage2", "no_rule_box", "rule_box", "mega_ex", "colorless_ability", "never",
              "basic_hp<=", "retreat>=", "named:", "namecontains:", "sub:", "owner:", "type:"}
FIELDS = {"requires", "targets", "effects", "penalties", "anti", "dead", "sizing"}
# archetype -> Trainer plan: slots per role (ceilings, a thin pool gets fewer) + Supporter total; "other" = disruption / damage boost
PLANS = {
    "evolution": {"sup_core": 4, "core": 10, "switch": 3, "gust": 2, "recover": 1, "accel": 1, "heal": 1, "tool": 2, "stadium": 1, "other": 4, "supporters": 10},
    "beatdown": {"sup_core": 3, "core": 8, "switch": 2, "gust": 2, "recover": 2, "accel": 3, "heal": 1, "tool": 2, "stadium": 0, "other": 5, "supporters": 8},
    "balanced": {"sup_core": 4, "core": 9, "switch": 3, "gust": 2, "recover": 1, "accel": 1, "heal": 1, "tool": 2, "stadium": 1, "other": 4, "supporters": 9},
}
SLOT_ORDER = ("switch", "gust", "recover", "accel", "heal", "tool", "stadium")


def plan_for(arch: str | None) -> str:
    return arch if arch in PLANS else "balanced"          # the two-type engine plans like a balanced deck


DEFAULT_TIERS = [[1, 1], [3, 2], [5, 3], [8, 4]]    # copies by number of live targets for a narrow search card
FLOOR = 1.0                                          # a card scoring below this has no good use here
MIN_BASIC_SEARCH = 3                                 # a Basic-fetching search card (Poffin) needs this many matching copies (12.19 F4)
TARGET_TIERS = ((5, 3), (3, 2), (0, 1))                # a Supporter / Item tied to a type, subtype or owner: copies by live targets (12.25 I6)
MIN_TARGETS = 2                                      # narrow subtype / type / Mega requirements need this many matching copies (12.17)
SLOT_MIN = 1.5                                       # 12.31 L5: a Trainer scoring below this has too little use to take a slot, even when slots are free
PSEARCH_MAX = 8                                      # 12.31 L5: Pokémon-search cards (Balls, Pad, Supporters that fetch Pokémon) in a deck
JITTER = 1.0                                         # 12.31 L6: a seed moves a Trainer's score by up to this many points
AVOID_STEP = 0.5                                     # cards an earlier candidate used rank a little lower


# ---- predicates over the deck's Pokémon ---------------------------------------------------------------------------------
def _rule_box(e: dict) -> bool:
    return bool(set(e.get("subtypes") or []) & RULE_BOX) or e["name"].endswith(" ex") or "ex" in (e.get("subtypes") or [])


def _hp(e: dict) -> int:
    m = re.search(r"\d+", str(e.get("hp") or ""))
    return int(m.group()) if m else 0


def _one(pred: str, e: dict) -> bool:
    if pred == "any":
        return True
    if pred == "basic":
        return stage(e) == 0
    if pred == "evolution":
        return bool(stage(e))
    if pred == "stage1":
        return stage(e) == 1
    if pred == "stage2":
        return stage(e) == 2
    if pred == "no_rule_box":
        return not _rule_box(e)
    if pred == "rule_box":
        return _rule_box(e)
    if pred == "mega_ex":
        return e["name"].startswith("Mega ") and _rule_box(e)
    if pred == "coin_attack":
        return any(re.search(r"flips? (?:a|\d+) coins?", (a.get("effect") or "").lower()) for a in e.get("attacks") or [])
    if pred == "colorless_ability":
        return "Colorless" in (e.get("types") or []) and bool(e.get("abilities"))
    if pred == "never":
        return False
    if pred.startswith("retreat>="):
        m = re.search(r"\d+", str(e.get("retreat") or ""))   # no data counts as 0: the tool stays out
        return (int(m.group()) if m else 0) >= int(pred[len("retreat>="):])
    head, _, val = pred.partition(":")
    if pred.startswith("basic_hp<="):
        return stage(e) == 0 and 0 < _hp(e) <= int(pred[len("basic_hp<="):])
    if head == "named":
        return e["name"].lower() == val.lower()
    if head == "namecontains":
        return any(w.lower() in e["name"].lower() for w in val.split("|"))
    if head == "sub":
        if val == "ex":
            return e["name"].endswith(" ex") or "ex" in (e.get("subtypes") or []) or "EX" in (e.get("subtypes") or [])
        if val == "Mega":
            return "MEGA" in (e.get("subtypes") or []) or e["name"].startswith("Mega ")
        return val in (e.get("subtypes") or [])
    if head == "owner":
        return e["name"].startswith(f"{val}'s ")
    if head == "type":
        return val in (e.get("types") or [])
    raise ValueError(f"unknown predicate {pred!r}")


def _valid_pred(pred: str) -> bool:
    return all(any(t == h or (h.endswith((":", "<=", ">=")) and t.startswith(h)) for h in PRED_HEADS) for t in pred.split("+"))


def matches(pred: str, e: dict) -> bool:
    return all(_one(t, e) for t in pred.split("+"))


class DeckView:
    """The deck's Pokémon (entries with `quantity`) and its energy types, for resolving what a Trainer can act on."""

    def __init__(self, mons: list[dict], types: set[str]):
        self.mons, self.types = [m for m in mons if m.get("quantity", 0) > 0], set(types)

    def count(self, pred: str) -> int:
        return sum(m["quantity"] for m in self.mons if matches(pred, m))

    def count_any(self, preds: list[str]) -> int:
        return sum(m["quantity"] for m in self.mons if any(matches(p, m) for p in preds))


def describe(pred: str) -> str:
    """Plain words for 'needs ...' in a left-out reason."""
    parts = []
    for t in pred.split("+"):
        head, _, val = t.partition(":")
        parts.append({"basic": "a Basic Pokémon", "evolution": "an Evolution Pokémon", "stage1": "a Stage 1 Pokémon", "stage2": "a Stage 2 line", "no_rule_box": "a Pokémon without a Rule Box",
                      "rule_box": "a Rule Box Pokémon", "mega_ex": "a Mega Evolution ex", "never": "something the deck cannot do on purpose",
                      "colorless_ability": "a Colorless Pokémon with an Ability", "coin_attack": "a Pokémon with a coin-flip attack", "any": "a Pokémon"}.get(t)
                     or (f"a Basic Pokémon with {t[len('basic_hp<='):]} HP or less" if t.startswith("basic_hp<=") else None)
                     or (f"a Pokémon with a retreat cost of {t[len('retreat>='):]} or more" if t.startswith("retreat>=") else None)
                     or (f"{val}" if head == "named" else f"a Pokémon with {val.replace('|', ' or ')} in its name" if head == "namecontains"
                         else f"a {val} Pokémon" if head in ("sub", "type") else f"{val}'s Pokémon" if head == "owner" else t))
    if sorted(pred.split("+")) == ["coin_attack", "type:Colorless"]:
        return "a Colorless Pokémon with a coin-flip attack"
    if len(parts) == 2 and parts[1] == "a Pokémon without a Rule Box":
        return f"{parts[0]} without a Rule Box"
    if len(parts) == 2 and parts[1].startswith("a Pokémon with "):
        return parts[0] + parts[1][len("a Pokémon"):]
    return " ".join(parts)


# ---- rules: parser + curated overrides ----------------------------------------------------------------------------------
@dataclass(frozen=True)
class Rule:
    requires: tuple = ()
    targets: tuple = ()
    effects: tuple = ()          # ((role, value), ...)
    penalties: tuple = ()
    anti: tuple = ()             # ((pred, why), ...)
    dead: str | None = None
    sizing: tuple | None = None  # (count preds, tiers)
    known: bool = True           # False = no effect text at all (no deck data)
    extra: dict = field(default_factory=dict, hash=False, compare=False)

    @property
    def fx(self) -> dict[str, float]:
        return dict(self.effects)


def validate_rules(rules: dict) -> dict:
    """Unknown field / role / predicate / penalty names raise ValueError (the suite fails, so a typo never ships silently)."""
    for name, r in rules.items():
        if name.startswith("_"):
            continue
        if not isinstance(r, dict) or set(r) - FIELDS:
            raise ValueError(f"{name}: unknown field(s) {sorted(set(r) - FIELDS) if isinstance(r, dict) else r}")
        for p in [*r.get("requires", []), *r.get("targets", []), *(a.get("if", "") for a in r.get("anti", [])),
                  *((r.get("sizing") or {}).get("count", []))]:
            if not _valid_pred(p):
                raise ValueError(f"{name}: unknown predicate {p!r}")
        if set(r.get("effects", {})) - ROLES:
            raise ValueError(f"{name}: unknown role(s) {sorted(set(r['effects']) - ROLES)}")
        if set(r.get("penalties", [])) - set(PENALTY):
            raise ValueError(f"{name}: unknown penalty {sorted(set(r['penalties']) - set(PENALTY))}")
        for a in r.get("anti", []):
            if not a.get("if") or not a.get("why"):
                raise ValueError(f"{name}: anti needs 'if' and 'why'")
        s = r.get("sizing")
        if s is not None and (not s.get("count") or not s.get("tiers")):
            raise ValueError(f"{name}: sizing needs count and tiers")
    return rules


@lru_cache(maxsize=1)
def load_rules() -> dict:
    return validate_rules(json.loads((Path(__file__).with_name("trainer_rules.json")).read_text(encoding="utf-8")))


def kind(e: dict) -> str:
    st = e.get("subtypes") or []
    tt = e.get("trainer_type")
    if tt == "Tool" or "Pokémon Tool" in st:
        return "Pokémon Tool"
    return next((k for k in ("Supporter", "Stadium", "Item") if k == tt or k in st), "Item")


def _text(e: dict) -> str:
    return (e.get("effect_text") or "").replace("\n", " ")


def _holder(g: str) -> str:
    if g == "Pokémon":
        return "any"
    if g.startswith("Pokémon "):
        return f"sub:{g[8:]}"
    return f"named:{g}"


def _parse(name: str, k: str, t: str) -> Rule:
    low = t.lower().replace("’", "'")
    req: list[str] = []
    tgt: list[str] = []
    fx: dict[str, float] = {}
    pen: list[str] = []
    dead = None
    sizing = None
    extra: dict = {}
    if not t:
        return Rule(known=False, effects=(("tool", 2.0),) if k == "Pokémon Tool" else (("stadium", 1.0),) if k == "Stadium" else ())
    # what it acts on / needs
    if k == "Pokémon Tool":
        m = HOLDER.search(t)
        tgt.append(_holder(m.group(1)) if m else "any")
        if "retreat cost of the pokémon this card is attached to" in low:
            tgt = ["retreat>=2"]                      # a retreat tool is worth a slot with a Pokémon that pays 2 or more
        if re.search(r"\{C\} Pokémon this card is attached to", t):
            tgt = ["type:Colorless" if "coin" not in low else "coin_attack+type:Colorless"]       # Backtrack Badge: only a {C} Pokémon with a coin-flip attack (12.25 I4)
        fx["tool"] = 2.0
        if re.search(r"from your opponent.s (?:\{[A-Z]\} Pokémon|Pokémon that have an Ability)", t):
            dead = "only works against one kind of opponent Pokémon"
    if k == "Stadium":
        fx["stadium"] = 1.0
    sup_named = re.search(r"Supporter card that has \"([^\"]+)\" in its name", t)
    if sup_named:
        extra["supporter_named"] = sup_named.group(1)           # Team Rocket's Factory: needs 2+ such Supporter cards in the deck (12.25 I5)
    if "lost zone" in low:
        req.append("never")
    if "guess" in low:
        dead = "a guessing game, not a plan"
    for owner in OWNER.findall(t):
        req.append(f"owner:{owner}")
    sub_need = re.findall(r"\byour (?:Benched |Active )?(?:\{.\} )?Pokémon (ex|V|VSTAR|VMAX|GX)\b", t) + \
        re.findall(r"\b(?:your|for|up to \d+|any) (Ancient|Future|Tera) (?:Pokémon|cards?)\b", t)
    for s in sub_need:
        req.append(f"sub:{s}")
    own = re.sub(r"(?:your )?opponent.s (?:Active |Benched )?(?:\{.\}|\w+) Pokémon", "", t)    # their types are no need of ours
    for s in re.findall(r"\{([GRWLPFDMNY])\}", own):
        req.append(f"type:{SYMBOLS[s]}")
    for ty in re.findall(rf"\b({TYPE_WORDS}) (?:Pokémon|Energy)\b", own):
        req.append(f"type:{ty}")
    # effects
    m = re.search(r"draws? (\d+) cards?", low)
    if m or "draw cards until" in low or "draw a card" in low or re.search(r"\bdraws? (up to )?\d+\b", low):
        fx["draw"] = min(float(m.group(1)), 7.0) if m else 3.0
    if "search your deck for" in low:
        obj = low.split("search your deck for", 1)[1][:140]
        no_rb = "don't have a rule box" in obj or "doesn't have a rule box" in obj
        if "stage 1 pokémon" in obj and "stage 2 pokémon" in obj:
            fx["search_pokemon"] = 4.0
            req.extend(["stage1", "stage2"])                 # every clause must be live (12.17)
        elif "mega evolution pokémon ex" in obj:
            fx["search_pokemon"] = 4.0
            req.append("mega_ex")
        elif "evolution pokémon" in obj and "basic pokémon" in obj:
            fx["search_pokemon"] = 4.0
        elif "evolution pokémon" in obj:
            fx["search_evo"] = 5.0
            req.append("evolution+no_rule_box" if no_rb else "evolution")
        elif re.search(r"basic pokémon with (\d+) hp or less", obj):
            fx["search_pokemon"] = 4.0
            req.append(f"basic_hp<={re.search(r'basic pokémon with (\d+) hp', obj).group(1)}")
        elif "energy" in obj:
            fx["search_energy"] = 3.0
        elif "item card" in obj or "supporter" in obj or "trainer" in obj or "tool card" in obj:
            fx["search_trainer"] = 4.0
        elif "pokémon" in obj:
            fx["search_pokemon"] = 4.0
            if no_rb:
                req.append("no_rule_box")
        else:
            fx["search_trainer"] = 1.5
    elif re.search(r"look at the (?:top|bottom) \d+ cards of your deck", low) and "you may reveal a pokémon" in low:
        fx["search_pokemon"] = 3.5
    if "stage 2 card in your hand" in low and "evolve" in low:
        fx["setup"] = 5.0
        req.append("stage2")
    if re.search(r"switch out your opponent", low):      # Repel: the opponent picks the new Active, not a switch for this deck (12.21 G2)
        fx["disruption"] = 0.5
    elif re.search(r"your opponent switches their active", low):      # Repel, other print: the opponent picks too (12.23 H1)
        fx["disruption"] = 0.5
    elif re.search(r"switch (your|1 of your) active|switch out", low):
        fx["switch"] = 3.0
    if re.search(r"switch (?:in )?1 of your opponent.s benched", low):
        fx["gust"] = 4.5
    elif re.search(r"your opponent switches(?! their active)|discard an energy from 1 of your opponent", low):
        fx["disruption"] = 3.0
    prize_search = "face-down prize cards" in low and "you may reveal a basic pokémon" in low       # Hisuian Heavy Ball (12.23 H2)
    if prize_search:
        fx["search_pokemon"] = 3.5
    elif "discard pile" in low and ("into your hand" in low or "to your hand" in low):
        fx["recover"] = 2.0
    if re.search(r"attach .{0,40}energy", low):
        fx["accel"] = 3.0
    if re.search(r"heal \d+ damage", low):
        fx["heal"] = 1.0
    # penalties
    if re.search(r"flips? (?:a|\d+) coins?", low):
        pen.append("coin")
        if "draw" in fx:
            fx["draw"] = fx["draw"] / 2
    if re.search(r"(?:your|their) turn ends", low):
        pen.append("ends_turn")
    if re.search(r"shuffles? (?:their|your) hand", low):
        pen.append("shuffle_hand")
        if fx.get("draw", 9) <= 5:
            pen.append("discard_hand")                 # a small draw that costs the whole hand
    if re.search(r"discard the other cards|cards from your hand on the bottom of your deck|discard your hand", low):
        pen.append("discard_hand")
    if "you can use this card only if" in low:
        pen.append("conditional")
    if "knocked out during your opponent's last turn" in low:
        pen.append("timing")
    if "prize cards remaining" in low or "prize cards left" in low or prize_search:
        pen.append("prize")
    # sizing: a narrow search card scales with the targets it can fetch
    if req and any(r in fx for r in ("search_evo", "search_pokemon", "setup")):
        narrow = [r for r in req if r.split(":")[0].split("+")[0] in ("evolution", "stage2", "mega_ex", "basic_hp<=") or r.startswith("basic_hp<=")]
        if narrow:
            sizing = (tuple(narrow[:1]), tuple(map(tuple, DEFAULT_TIERS)))
    return Rule(tuple(dict.fromkeys(req)), tuple(tgt), tuple(fx.items()), tuple(dict.fromkeys(pen)), (), dead, sizing, True, extra)


@lru_cache(maxsize=4096)
def _rule(name: str, k: str, text: str) -> Rule:
    r = _parse(name, k, text)
    o = load_rules().get(name)
    if not o:
        return r
    sz = o.get("sizing")
    return Rule(tuple(o["requires"]) if "requires" in o else r.requires, tuple(o["targets"]) if "targets" in o else r.targets,
                tuple(o["effects"].items()) if "effects" in o else r.effects, tuple(o["penalties"]) if "penalties" in o else r.penalties,
                tuple((a["if"], a["why"]) for a in o.get("anti", [])) or r.anti, o.get("dead", r.dead),
                (tuple(sz["count"]), tuple(map(tuple, sz["tiers"]))) if sz else r.sizing, r.known, r.extra)


def parse(e: dict) -> Rule:
    return _rule(e["name"], kind(e), _text(e))


# ---- live targets, sizing, score ------------------------------------------------------------------------------------------
def live_targets(e: dict, view: DeckView) -> tuple[int, str | None]:
    """(copies in the deck the card can act on, None) or (0, why it is dead here). Cards with no text count as 1 (unknown)."""
    r = parse(e)
    if r.dead:
        return 0, r.dead
    if not view.mons:
        return 0, "the deck has no Pokémon"
    for req in r.requires:
        if req == "never":
            return 0, "needs the Lost Zone or a state the deck cannot make on purpose"
        need = MIN_TARGETS if req.startswith(("sub:", "type:")) or req == "mega_ex" else 1
        if view.count(req) < need:
            return 0, f"needs {describe(req)}" + (f" ({need} or more copies)" if need > 1 else "")
    for pred, why in r.anti:
        if view.count(pred) > 0:
            return 0, why
    if r.targets:
        n = view.count_any(list(r.targets))
        return (n, None) if n else (0, f"needs {' or '.join(describe(t) for t in r.targets)}")
    if r.sizing:
        n = view.count_any(list(r.sizing[0]))
        if not n:
            return 0, f"needs {describe(r.sizing[0][0])}"
        if n < MIN_BASIC_SEARCH and r.sizing[0][0].startswith("basic"):
            return 0, f"needs {MIN_BASIC_SEARCH} or more matching Pokémon (has {n})"
        return n, None
    if r.requires:
        return min(view.count(q) for q in r.requires), None        # copies the card can act on, not every Pokémon
    return sum(m["quantity"] for m in view.mons), None


def max_copies(e: dict, view: DeckView) -> int:
    """Copies the deck can use: a Tool never exceeds its holders, a narrow search scales with its targets, 0 when dead."""
    n, _ = live_targets(e, view)
    if n <= 0:
        return 0
    r, base = parse(e), TRAINER_MAX[kind(e)]
    if r.sizing:
        c = view.count_any(list(r.sizing[0]))
        base = min(base, max((cp for lo, cp in r.sizing[1] if c >= lo), default=0))
    if kind(e) == "Pokémon Tool" and r.targets:
        base = min(base, n)
    if kind(e) == "Supporter" and not r.sizing and not r.targets and any(q.startswith(("sub:", "type:", "owner:")) for q in r.requires):
        base = min(base, next(cp for lo, cp in TARGET_TIERS if n >= lo))      # 12.25 I6
    return base


def score(e: dict, view: DeckView) -> float:
    """Usefulness: best core role + a fifth of the other roles + a small live-target bonus - penalties (coin, ends turn...)."""
    r = parse(e)
    fx = r.fx
    if not r.known:
        return FLOOR                       # no text = no data: admitted last, never preferred
    core = max((fx[k] for k in CORE if k in fx), default=0.0)
    rest = sum(v for k, v in fx.items() if k not in CORE)
    n, _ = live_targets(e, view)
    narrow = bool(r.targets or r.sizing)
    return round(core + (0.2 if core else 1.0) * rest + (min(n, 6) * 0.1 if narrow else 0) - sum(PENALTY[p] for p in r.penalties), 3)


def weak_reason(e: dict, view: DeckView) -> str | None:
    """Why a live card is still not worth a slot (its penalties outweigh what it does), None when it is fine."""
    if score(e, view) >= FLOOR:
        return None
    r = parse(e)
    why = {"coin": "coin flip", "ends_turn": "ends your turn", "shuffle_hand": "shuffles your hand away", "conditional": "can only be used under a condition",
           "timing": "needs a specific turn state", "prize": "depends on the Prize count",
           "discard_hand": "gives up your hand for a small draw"}
    if r.penalties:
        return "weak: " + ", ".join(why[p] for p in r.penalties)
    return "weak: no useful effect in this deck"


def _slot(roles_of: dict) -> str | None:
    if any(r in roles_of for r in CORE):
        return "core"
    return next((r for r in SLOT_ORDER if r in roles_of), None)


def _rank(e: dict, view: DeckView, avoid: set[str], plan: str = "balanced", jitter=None) -> tuple:
    r = parse(e)
    s = score(e, view) - (AVOID_STEP if e["name"] in avoid else 0) + (1.0 if plan == "beatdown" and "damage_boost" in r.fx else 0) + (JITTER * jitter(e["name"]) if jitter else 0)
    return (bool(r.penalties) and _slot(r.fx) == "core", -s, -e["quantity"], e["name"], e["stack_id"])   # unconditional draw / search first


def role_hints(owned: set[str], left: dict) -> list[dict]:
    """A staple the pool lacks while its role slot is unfilled: the page offers it for the wishlist."""
    return [{"kind": "trainer", "name": n, "needs": n, "role": role, "copies": 0, "type": None}
            for n, role in STAPLES if n not in owned and left.get(role, 0) > 0]


def _psearch(r: Rule) -> bool:
    return "search_pokemon" in r.fx or "search_evo" in r.fx


def pick(b, pool: list[dict], ctx: dict, budget: int, power: str) -> dict:
    """Add up to `budget` Trainer cards to the running deck `b` (it enforces copies, 4-by-name, ACE SPEC, ...), live cards only.
    ctx: {view: DeckView, plan: archetype key (PLANS; default balanced), avoid (names an earlier candidate used),
    accel_check: optional callable(card) -> why-not or None (D4: an accel card needs 8 Basic energy of its type)}.
    Slots per role, Supporter total / distinct-card caps and Item copies follow the plan (12.11).
    Returns {"roles": Counter per role, "dead": [(name, why)], "left_out": [{name, reason}], "hints": [...]}: fewer than `budget`
    when the pool has too few cards with a use here."""
    view: DeckView = ctx["view"]
    avoid: set[str] = ctx.get("avoid") or set()
    accel_check = ctx.get("accel_check")
    plan_key = plan_for(ctx.get("plan"))
    plan = PLANS[plan_key]
    cands, left_out = [], {}
    for e in pool:
        if e.get("supertype") != "Trainer" or e["quantity"] <= 0:
            continue
        if not parse(e).known:
            left_out.setdefault(e["name"], "no card text yet, so its use is unknown (Settings > Catalog > Deck data)")
            continue
        n, why = live_targets(e, view)
        if n <= 0:
            left_out.setdefault(e["name"], why or "no live use")
            continue
        weak = weak_reason(e, view)
        if weak:
            left_out.setdefault(e["name"], weak)
            continue
        if score(e, view) < SLOT_MIN:
            left_out.setdefault(e["name"], "low value: too little use in this deck to take a slot")
            continue
        if "gust" in parse(e).fx and "coin" in parse(e).penalties and any(x["name"] == "Boss's Orders" and x["quantity"] > 0 for x in pool):
            left_out.setdefault(e["name"], "Boss's Orders is owned: a coin-flip gust card is not needed")      # 12.33 M4
            continue
        if accel_check and "accel" in parse(e).fx and (why := accel_check(e)):     # D4: not enough Basic energy of its type
            left_out.setdefault(e["name"], why)
            continue
        if (nm := parse(e).extra.get("supporter_named")) and sum(x["quantity"] for x in pool if x.get("supertype") == "Trainer" and kind(x) == "Supporter" and nm in x["name"]) < 2:
            left_out.setdefault(e["name"], f'needs 2 or more Supporter cards with "{nm}" in the name')       # 12.25 I5
            continue
        cands.append(e)
    cands.sort(key=lambda e: _rank(e, view, avoid, plan_key, ctx.get("jitter")))
    best_search = next((e["name"] for e in cands if kind(e) == "Item" and any(k.startswith("search_") for k in parse(e).fx)), None)
    roles: Counter = Counter()
    left = {k: v for k, v in plan.items() if k not in ("supporters", "sup_core")}
    state = {"psearch": 0, "sup": 0, "items": 0, "pen": {p: set() for p in SUPPORTER_CAPS}, "sup_names": set()}

    def named_ok(e: dict) -> bool:
        """12.25 I5: a card that rewards a named Supporter (Team Rocket's Factory) is taken only once the deck holds 2 such Supporter cards."""
        nm = parse(e).extra.get("supporter_named")
        return not nm or sum(b.names[n] for n in state["sup_names"] if nm in n) >= 2

    def allowed(e: dict, n: int) -> int:
        k, r = kind(e), parse(e)
        n = min(n, max_copies(e, view) - b.names[e["name"]])
        if _psearch(r):
            n = min(n, PSEARCH_MAX - state["psearch"])
        if k == "Supporter":
            n = min(n, plan["supporters"] - state["sup"])
            for p, cap in SUPPORTER_CAPS.items():
                if p in r.penalties and e["name"] not in state["pen"][p] and len(state["pen"][p]) >= cap:
                    return 0
        if k == "Item":
            n = min(n, ITEM_MAX - state["items"], (max_copies(e, view) if r.sizing else 4 if e["name"] == best_search else 2) - b.names[e["name"]])
        return max(n, 0)

    def take(e: dict, cap: int, spill: bool = False) -> int:
        nonlocal budget
        s = _slot(parse(e).fx) or "other"
        if spill and (s in SLOT_ORDER or "coin" in parse(e).penalties):      # 12.33 M4: the role ceilings hold, a coin-flip card never spills
            return 0
        n = allowed(e, min(TRAINER_MAX[kind(e)], 99 if spill else left.get(s, 0), budget, cap))
        got = b.add(e, n, kind(e)) if n > 0 else 0
        if got:
            roles["extra" if spill else s] += got
            if not spill:
                left[s] -= got
            budget -= got
            if kind(e) == "Supporter":
                state["sup"] += got
                state["sup_names"].add(e["name"])
                for p in SUPPORTER_CAPS:
                    if p in parse(e).penalties:
                        state["pen"][p].add(e["name"])
            if kind(e) == "Item":
                state["items"] += got
            if _psearch(parse(e)):
                state["psearch"] += got
        return got

    # draw / search Supporters are reserved first (plan["sup_core"]) so Items never crowd them out of the core slots
    need = plan["sup_core"]
    for e in cands:
        if need <= 0:
            break
        if kind(e) == "Supporter" and _slot(parse(e).fx) == "core":
            need -= take(e, need)
    for e in cands:
        if budget <= 0:
            break
        if named_ok(e):
            take(e, 99)
    for e in cands:      # the slots are ceilings, but live cards beat a deck of 30 energy: spill into the rest, caps still apply
        if budget <= 0:
            break
        if named_ok(e):
            take(e, 99, spill=True)
    used = set(b.names)
    for e in cands:
        if e["name"] not in used and not named_ok(e):
            left_out.setdefault(e["name"], f'needs 2 or more Supporter cards with "{parse(e).extra["supporter_named"]}" in the name')
    for e in cands:
        if e["name"] not in used:
            left_out.setdefault(e["name"], "outranked: every slot of its role went to better cards")
    owned = {e["name"] for e in pool if e.get("supertype") == "Trainer" and e["quantity"] > 0}
    return {"roles": roles, "dead": sorted(left_out.items()), "hints": role_hints(owned, left),
            "left_out": [{"name": n, "reason": w} for n, w in sorted(left_out.items()) if not w.startswith("outranked")]}
