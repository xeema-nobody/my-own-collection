"""Tunable numbers of the deck proposals (each with its rule reference)."""
from typing import Callable

MID_RULE_BOX = 3


REACH = {"beginner": 3, "intermediate": 3, "advanced": 5}      # most energy an attack may cost for the level


BASIC_GATE = 0.90                                                # P(Basic in the opening 7) a candidate aims for


BOUNDS = {"T": (14, 26)}                                         # 12.31 L5: the Trainer floor drops from 20; what no Trainer fills becomes Pokémon copies (SHORT_P_MAX)


SHORT_P_MAX = 26                                                 # Pokémon the fill may reach when relevant Trainers run out


TRAINER_NOTE = 20                                                # under this many Trainers the why-list says why


POKEMON_MAX = 20                                                 # 12.19 F1: the odds repair may go to REPAIR_MAX_P Pokémon and REPAIR_MIN_T Trainers


REPAIR_MAX_P, REPAIR_MIN_T = 22, 14


THIN_SUPPLY = 12                                                 # 12.21 G4: below this many good Pokémon the weak-Basic cap does not apply


TRIM_STEPS = 3                                                   # 12.21 G1b: at most this many one-step line shrinks


ENERGY_FLOOR = 0.88                                              # 12.21 G1: a repaired variant may not drop P(energy by turn 2) below this


BASIC_ENERGY_NOTE = 0.80                                         # 12.29 K3: P(Basic and energy in the opening) under this is named in the why-list


ENERGY_MAX = 16                                                  # Basic + Special energy never above this (12.19 F5)


ARCH = {   # label, (Pokémon target, extra Basics) options in preference order, energy tries (Trainers take what is left, 20-26)
    "evolution": {"label": "Evolution engine", "p": ((16, 0), (18, 0), (16, 3), (14, 4)), "e": (12, 14), "lines": 3},
    "beatdown": {"label": "Basic beatdown", "p": ((18, 0), (20, 0), (16, 3)), "e": (14, 16), "lines": 0},
    "balanced": {"label": "Balanced", "p": ((17, 0), (19, 0), (17, 3)), "e": (12, 14, 16), "lines": 2},
    "dual": {"label": "Two-type engine", "p": ((17, 0), (19, 0), (17, 3)), "e": (12, 14, 16), "lines": 3},
}


TOP_TYPES = 3


MIN_LINE_CARDS, MIN_EVOLVED, MIN_MAIN_EVOLVED = 9, 5, 3             # 12.31 L3 (tuned from 10 / 6, which drops every complete 4-3-2 deck): line cards, evolved cards, evolved cards of the main line


RESERVE = 3                                                      # plans beyond `count` kept as fallbacks when one is dropped


PENALTY = {"type": 3.0, "arch": 0.25, "root": 10.0}           # arch: share of the score lost per earlier pick of the same archetype (12.31 L7)


ORDER = ("evolution", "beatdown", "balanced")


Evaluate = Callable[[dict, list[dict]], dict]
