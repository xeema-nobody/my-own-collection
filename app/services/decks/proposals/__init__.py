"""Deck proposals v2 (roadmap Step 8d + 8f B). Pure: no DB, no network, deterministic.

From the FREE Deck cards (`pool`: entries as built by `services/decks.py`, `quantity` = free copies) build candidate
60-card decks in different shapes (evolution engine, basic beatdown, balanced) around a theme, a level and a power,
judged by the 8b rules and the 8c odds through the injected `evaluate(deck, entries) -> report`. Each candidate is
built independently from the whole pool, so candidates may want the same single copy: `clashes` lists those.
Rules: docs/pokemon-deck-rules.md (sections 1, 2, 4, 7, 9, 10). Nothing is stored here."""
from app.services.decks.proposals.build import _build  # noqa: F401
from app.services.decks.proposals.consts import (  # noqa: F401
    ARCH,
    BASIC_ENERGY_NOTE,
    BASIC_GATE,
    BOUNDS,
    ENERGY_FLOOR,
    ENERGY_MAX,
    MID_RULE_BOX,
    MIN_EVOLVED,
    MIN_LINE_CARDS,
    MIN_MAIN_EVOLVED,
    ORDER,
    PENALTY,
    POKEMON_MAX,
    REACH,
    REPAIR_MAX_P,
    REPAIR_MIN_T,
    RESERVE,
    SHORT_P_MAX,
    THIN_SUPPLY,
    TOP_TYPES,
    TRAINER_NOTE,
    TRIM_STEPS,
    Evaluate,
)
from app.services.decks.proposals.entry import _env, one_card_away, propose  # noqa: F401
from app.services.decks.proposals.fill import (  # noqa: F401
    _add_chain,
    _add_name,
    _best_value,
    _Build,
    _fill_basics,
    _fill_junk,
    _fill_plain,
    _fill_weak,
    _fit,
    _line_issues,
    _repair,
    _room_names,
    _weak_copies,
    _weak_names,
)
from app.services.decks.proposals.notes import basic_energy_note, odds_note, pay_odds, repair_note  # noqa: F401
from app.services.decks.proposals.plans import _dual_plan, _plans, _select, _theme_chains  # noqa: F401
from app.services.decks.proposals.pool import Cards  # noqa: F401
from app.services.decks.proposals.rank import (  # noqa: F401
    _band,
    _basic_split,
    _better,
    _complete,
    _lines_in,
    _noiser,
    _odds_key,
    _pt,
    _score,
    _split_energy,
    _thin_lines,
    hard_hitters,
    support_key,
)
from app.services.decks.proposals.scoring import (  # noqa: F401
    _allowed,
    _best_attack,
    _castable,
    _damage,
    _hp,
    _is_rule_box,
    _neg,
    _print_key,
    _rate,
    _type_of,
    _value,
    attack_score,
    detect_theme,
    fits,
)
from app.services.decks.proposals.why import _why  # noqa: F401
