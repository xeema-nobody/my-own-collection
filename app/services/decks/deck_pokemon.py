"""Pokémon choice (roadmap Step 8f D3). Pure: no DB, no network, deterministic.

Reads attack effect text and Ability text of catalog cards and scores them: attack value after effects, Ability role,
retreat, weakness (against the pool's common types), Prize liability, line synergy, junk Basics. Rules and numbers:
docs/pokemon-deck-rules.md 12.13. Unknown text changes nothing. The caller (`deck_proposals.Cards`) adds the weights."""
import re

from app.services.decks.deck_trainers import SYMBOLS

RULE_BOX = {"EX", "GX", "V", "VMAX", "VSTAR", "MEGA", "BREAK", "Radiant", "V-UNION", "Prism Star", "ex", "TAG TEAM"}

# attack effects (12.13)
SELF_DAMAGE_DIV, SELF_DAMAGE_CAP = 3.0, 0.4          # penalty = damage to itself / 3, at most 40 % of the damage
DISCARD_STEP, DISCARD_FLOOR = 0.25, 0.25             # x(1 - 25 % per discarded energy), never below 25 %
CANT_NAMED, BENCH_SELF_HIT = 0.7, 3                  # "can't use <this attack>" next turn (you alternate); own Benched Pokémon hit by an attack (12.23 H3 / H4)
CANT_ATTACK = 0.6                                    # "can't attack next turn" -40 %
COIN = 0.7                                           # coin flip -30 %
BENCH_ONE, BENCH_MANY = 1.15, 1.25
STATUS, STATUS_PARALYZED, DRAW_SEARCH = 10.0, 15.0, 5.0
COND_NOTHING, COND_CHAIN = 0.0, 0.5                  # "... this attack does nothing" (12.19 F2); "only if this Pokémon used X last turn"
SINGLE_MIN_VALUE = 40.0                              # a one-copy Basic needs an attack worth this (or a valued Ability) to be filler (12.19 F3)
# Abilities
ABILITY = {"draw": 3, "accel": 3, "damage": 2, "switch": 1, "heal": 1, "passive": 1}
ABILITY_COST = -1                                    # "discard ... in order to use": it still counts, a little less
# retreat / weakness / Prizes / synergy / junk
RETREAT = {2: -0.5, 3: -1.5}
RETREAT_MAX = -2.5
WEAK_TOP, WEAK_COMMON = -2.0, -1.0
PRIZE_MID = {2: 0.08, 3: 0.12}                     # 12.31 L6: a mid-power rule-box line pays this share of its score
PRIZE_WAIVER = 1.3                                   # a rule-box line this much better than the best plain line pays nothing at mid
PRIZE_STRONG_BONUS, SINGLE_PRIZE_BONUS = 0.60, 1.0     # 12.35 N (12.33 M5: 0.12 -> 0.30): strong: a rule-box line gains this share of its score
SEED_REL = 0.15                                      # 12.31 L6: a seed moves plan scores by up to +-15 %
MAX_SYNERGY = 3
JUNK_VALUE = 20                                      # a terminal Basic whose best attack is worth this or less, with no valued Ability
KO_REF, WEAK_MAIN = 70.0, 60.0                        # an attack's rate counts x min(1, value / KO_REF); a main attack under WEAK_MAIN is named (12.21 G3)
WEAK_PER_NAME, WEAK_MAX = 2, 4                       # weak plain Basics (best attack under SINGLE_MIN_VALUE, no valued Ability): copies per name / in a deck, odds only (12.21 G4)
PLAIN_MIN = 70                                       # a plain Basic worth this (or a valued Ability) ranks before any 40-59 one; those are capped, odds only (12.29 K1)
SUPPORT_MIN = 60                                     # the top of a support line needs an attack worth this (or a valued Ability) (12.25 I2)
SYNERGY_POINTS, NOISE_BAND = 4, 8                    # support-line order: score + 4 per synergy level + seed noise within +-8 (12.25 I1)
COPY_FACTOR = {1: 0.8, 2: 0.85, 3: 0.95, 4: 1.0}     # 12.31 L1: the attack part of a line / Basic score x this for 1 / 2 / 3 / 4 free copies
SINGLE_RATIO, SINGLE_MAX, MAIN_NEAR = 0.8, 3, 0.75   # 12.33 M2 (was 1.25 x best multi-copy Basic, 2): a 1-copy non-star Basic is solid at 0.8x the deck's main attack, 3 per pool; a 1-copy main needs no 2+ copy main within 25%
PRINT_MIN = 0.6                                      # 12.33 M1: a print whose best attack is under this share of the name's best print is not a copy of it
PLAIN_CAP_WEAK = 2                                   # 12.33 M3: copies of a plain Basic whose best attack is under PLAIN_MIN (solid only by Ability / thin pool)
DUAL_HARD, DUAL_DMG, DUAL_MAIN_NEAR = 8, 100, 0.8    # 12.33 M6: a two-type deck needs this many copies worth DUAL_DMG+; its main line value is within this share of the best
MAX_NAMES = 9                                        # 12.31 L3: distinct Pokémon names in a deck (soft: only while a used name has free copies)
JUNK_MAX = 2                                         # copies of junk Basics in a deck, only for the opening odds
WEIGHTS = {
    "evolution": {"ability": 1.5, "effects": 1.0, "retreat": 1.0, "single": 0.0},
    "beatdown": {"ability": 0.5, "effects": 1.5, "retreat": 1.5, "single": 1.0},
    "balanced": {"ability": 1.0, "effects": 1.0, "retreat": 1.0, "single": 0.0},
}
WEIGHTS["dual"] = dict(WEIGHTS["balanced"])

_STATUS = re.compile(r"your opponent's active pok[eé]mon is now ([^.]*)\.")
_DISCARD = re.compile(r"discard (an?|all|\d+)(?: basic)?(?: \{\w\})? energy[^.]*? from this pok[eé]mon|"
                      r"(?:put|shuffle) (an?|all|\d+)(?: basic)?(?: \{\w\})? energy[^.]*? attached to this pok[eé]mon (?:into your hand|into your deck)")
_BENCH_SELF = re.compile(r"does (\d+) damage to each of your benched")
_CANT_ATTACKS = re.compile(r"this pok[eé]mon can't (?:attack|use attacks)")
_CANT_NAMED = re.compile(r"this pok[eé]mon can't use (?!attacks)")
_SELF = re.compile(r"also does (\d+) damage to itself")
_NOTHING = re.compile(r"this attack does nothing")
_CHAIN = re.compile(r"can use this attack only if this pok[eé]mon used .{1,40} during your last turn")


def _base(a: dict, floor_text: float) -> float:
    m = re.search(r"\d+", str(a.get("damage") or ""))
    if m:
        return float(m.group())
    t = re.search(r"does (\d+) damage to", (a.get("effect") or "").lower())
    if t:
        return float(t.group(1))
    return floor_text if a.get("effect") else 0.0


def attack_condition(a: dict) -> float:
    """Multiplier for a conditional attack (12.19 F2): 'does nothing' unless a state the deck cannot make on purpose (Prize count,
    opponent's subtype...) = 0; a two-turn chain ('only if this Pokémon used X last turn') = 0.5; a coin flip is the coin rule, not this."""
    low = (a.get("effect") or "").lower()
    if _CHAIN.search(low):
        return COND_CHAIN
    if _NOTHING.search(low) and "flip a coin" not in low:
        return COND_NOTHING
    return 1.0


def attack_value(a: dict, floor_text: float = 0.0) -> float:
    """Damage of one attack after its effects. `floor_text`: what a text-only attack with no number counts as before effects."""
    low = (a.get("effect") or "").lower()
    v = _base(a, floor_text)
    d = _DISCARD.search(low)
    if d:
        g = d.group(1) or d.group(2)
        n = {"a": 1, "an": 1, "all": 3}.get(g) or int(g)
        v *= max(DISCARD_FLOOR, 1 - DISCARD_STEP * n)
    if _CANT_ATTACKS.search(low):
        v *= CANT_ATTACK
    elif _CANT_NAMED.search(low):
        v *= CANT_NAMED
    b = _BENCH_SELF.search(low)
    if b:
        v -= min(int(b.group(1)) * BENCH_SELF_HIT / SELF_DAMAGE_DIV, SELF_DAMAGE_CAP * _base(a, floor_text))
    if "damage to each of your opponent's" in low:
        v *= BENCH_MANY
    elif re.search(r"damage to \d+ of your opponent's benched", low):
        v *= BENCH_ONE
    st = _STATUS.search(low)
    if st:
        v += sum(STATUS_PARALYZED if w == "paralyzed" else STATUS for w in re.findall(r"asleep|burned|poisoned|paralyzed", st.group(1)))
    if re.search(r"\bdraw (?:a|\d+) cards?|search your deck", low):
        v += DRAW_SEARCH
    s = _SELF.search(low)
    if s:
        v -= min(int(s.group(1)) / SELF_DAMAGE_DIV, SELF_DAMAGE_CAP * _base(a, floor_text))
    if re.search(r"flip a coin", low):
        v *= COIN
    return v * attack_condition(a)


def attack_notes(a: dict) -> list[str]:
    """Plain names of the effects that changed the value (for the why-list)."""
    low = (a.get("effect") or "").lower()
    out = []
    if attack_condition(a) < 1.0:
        out.append("conditional")
    if _SELF.search(low):
        out.append("damage to itself")
    if _DISCARD.search(low):
        out.append("discards its own Energy")
    if _CANT_ATTACKS.search(low) or _CANT_NAMED.search(low):
        out.append("can't attack next turn")
    if _BENCH_SELF.search(low):
        out.append("damages your own Bench")
    if "flip a coin" in low:
        out.append("coin flip")
    if "damage to each of your opponent's" in low or re.search(r"damage to \d+ of your opponent's benched", low):
        out.append("bench damage")
    if _STATUS.search(low):
        out.append("Special Condition")
    if re.search(r"\bdraw (?:a|\d+) cards?|search your deck", low):
        out.append("draw / search")
    return out


def ability_role(abilities: list[dict] | None, types: set[str]) -> tuple[str, float]:
    """Best (role, value) of a card's Abilities; ('none', 0) when nothing valued or the deck cannot use it."""
    best: tuple[str, float] = ("none", 0)
    for ab in abilities or []:
        low = (ab.get("effect") or "").lower()
        syms = {SYMBOLS.get(m) for m in re.findall(r"\{(\w)\}", ab.get("effect") or "")}
        if any(s and s not in types and s != "Colorless" for s in syms):
            continue
        if re.search(r"discard your hand|damage counters on this pok", low):
            role, val = "harmful", 0
        elif re.search(r"\battach (?:an?|up to|\d+)[^.]*energy", low):
            role, val = "accel", ABILITY["accel"]
        elif re.search(r"\bdraw\b|search your deck for", low):
            role, val = "draw", ABILITY["draw"]
        elif re.search(r"damage counters on|does \d+ damage", low):
            role, val = "damage", ABILITY["damage"]
        elif re.search(r"\bswitch\b", low):
            role, val = "switch", ABILITY["switch"]
        elif re.search(r"\bheal\b", low):
            role, val = "heal", ABILITY["heal"]
        elif re.search(r"as long as|less damage|prevent all damage|more damage|during pok[eé]mon checkup", low):
            role, val = "passive", ABILITY["passive"]
        else:
            continue
        if re.search(r"must discard|in order to use", low) and val > 0:
            val += ABILITY_COST
        if val > best[1] or (best[0] == "none" and role != "none"):
            best = (role, val)
    return best


def retreat_penalty(retreat, switch_ok: bool) -> float:
    m = re.search(r"\d+", str(retreat if retreat is not None else ""))
    n = int(m.group()) if m else 0
    if switch_ok or n < 2:
        return 0
    return RETREAT.get(n, RETREAT_MAX)


def weakness_penalty(weaknesses, top_types: list[str], own_types: set[str]) -> float:
    """Weak to the pool's most common type -2, to another top-3 type -1; the deck's own types are not opponents."""
    w = next((x.get("type") for x in weaknesses or [] if x.get("type")), None)
    if not w or w in own_types or not top_types:
        return 0
    return WEAK_TOP if w == top_types[0] else WEAK_COMMON if w in top_types else 0


def prizes(e: dict) -> int:
    sub = set(e.get("subtypes") or [])
    name = e.get("name") or ""
    if "VMAX" in sub or "MEGA" in sub or "TAG TEAM" in sub or name.startswith("Mega "):
        return 3
    return 2 if sub & RULE_BOX or name.endswith(" ex") else 1


def prize_penalty(e: dict, power: str, arch: str, score: float, best_plain: float) -> float:
    n = prizes(e)
    if n == 1:
        return SINGLE_PRIZE_BONUS * WEIGHTS[arch]["single"]
    if power == "casual":
        return 0
    if power == "strong":
        return PRIZE_STRONG_BONUS * score
    if best_plain > 0 and score >= best_plain * PRIZE_WAIVER:
        return 0
    return -PRIZE_MID[n] * score


def _owner(name: str) -> str | None:
    m = re.match(r"(.+?)'s ", name)
    return m.group(1) if m else None


def _stage(e: dict) -> int:
    s = e.get("subtypes") or []
    return 2 if "Stage 2" in s else 1 if "Stage 1" in s else 0


def synergy(main: list[dict], other: list[dict], ctx: dict) -> float:
    """A support line against the main line: same type +1, shared Trainer target +1, shared evolution search +1, same Ability role -1.
    `main` / `other`: the cards of each line (any print). ctx: {evo_search: bool, types: set}."""
    t_main, t_other = main[-1], other[-1]
    own = lambda e: {t for t in e.get("types") or [] if t != "Colorless"}          # noqa: E731
    s = 0.0
    if not own(t_main) or not own(t_other) or own(t_main) & own(t_other):
        s += 1
    sub = lambda es: {x for e in es for x in e.get("subtypes") or [] if x in RULE_BOX}   # noqa: E731
    if (sub(main) & sub(other)) or (_owner(t_main["name"]) and _owner(t_main["name"]) == _owner(t_other["name"])):
        s += 1
    if ctx.get("evo_search") and any(_stage(e) > 0 for e in main) and any(_stage(e) > 0 for e in other):
        s += 1
    types = ctx.get("types") or set()
    r1 = max((ability_role(e.get("abilities"), types) for e in main), key=lambda x: x[1])
    r2 = max((ability_role(e.get("abilities"), types) for e in other), key=lambda x: x[1])
    if r1[0] != "none" and r1[0] == r2[0]:
        s -= 1
    return max(min(s, MAX_SYNERGY), -1)


def is_junk(e: dict, types: set[str], has_evo: bool = False) -> bool:
    """A terminal Basic with no valued Ability whose best attack is worth JUNK_VALUE or less in total and 10 or less per energy
    (Skwovet, Wo-Chien: never a line, never filler). A card with no deck data, or an attack with neither damage nor text, is unknown, not junk."""
    atks = e.get("attacks") or []
    if "Basic" not in (e.get("subtypes") or []) or has_evo or not e.get("has_data", True):
        return False
    if any(not a.get("damage") and not a.get("effect") for a in atks) or ability_role(e.get("abilities"), types)[1] > 0:
        return False
    best = max((attack_value(a) for a in atks), default=0)
    per = max((attack_value(a) / max(len(a.get("cost") or []), 1) for a in atks), default=0)
    return best <= JUNK_VALUE and per <= JUNK_VALUE / 2


def real_attacker(e: dict, types: set[str], cap: int, minimum: float = SINGLE_MIN_VALUE) -> bool:
    """A card worth a single copy as filler (12.19 F3): a castable attack worth `minimum` (SINGLE_MIN_VALUE) or more after effects, or a valued Ability."""
    if ability_role(e.get("abilities"), types)[1] > 0:
        return True
    return any(attack_value(a, floor_text=10) >= minimum for a in e.get("attacks") or []
               if len(a.get("cost") or []) <= cap and all(t == "Colorless" or t in types for t in a.get("cost") or []))


def support_ok(cards: list[dict], types: set[str], cap: int) -> bool:
    """A line worth a support slot (12.25 I2): its top card has a castable attack worth SUPPORT_MIN or more after effects, or any card of the
    line has a valued Ability. `cards`: one print per stage, Basic first."""
    if any(ability_role(c.get("abilities"), types)[1] > 0 for c in cards):
        return True
    return any(attack_value(a, floor_text=10) >= SUPPORT_MIN for a in cards[-1].get("attacks") or []
               if len(a.get("cost") or []) <= cap and all(t == "Colorless" or t in types for t in a.get("cost") or []))


def ko_factor(value: float) -> float:
    """How much of an attack's per-energy rate counts: a 30-damage poke is not a threat however cheap it is (12.21 G3)."""
    return min(1.0, max(value, 0.0) / KO_REF)


def copy_factor(n: int) -> float:
    """12.31 L1: how much of a Pokémon's attack score counts for `n` free copies of the name."""
    return COPY_FACTOR[max(1, min(4, n))]


def is_star(e: dict) -> bool:
    """12.31 L2: a card a single copy of which makes sense (ex / V / Ancient / any rule box)."""
    sub = set(e.get("subtypes") or [])
    return bool(sub & RULE_BOX) or "Ancient" in sub or (e.get("name") or "").endswith(" ex")
