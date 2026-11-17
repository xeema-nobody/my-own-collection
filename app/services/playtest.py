"""Virtual playtest + Monte-Carlo opening odds (roadmap Step 8c). Pure: no DB, no network, `random.Random(seed)`.

Rules (docs/pokemon-deck-rules.md section 5): 7-card hand, official mulligan (hand without a Basic is shown, shuffled
back, 7 new; the solo test only counts them), then 6 Prize cards, the player going first does not draw on turn 1.
The server is stateless: the game state is a small dict the client sends back with every action. Cards are referred
to by slot (index into the expanded deck), the state holds zones as lists of slots; the top of the deck is index 0."""
import random
from math import comb

HAND, PRIZES, MAX_MULLIGANS = 7, 6, 1000
ZONES = ("hand", "deck", "discard", "prizes")
ACTIONS = ("next_turn", "draw", "discard", "take_prize")


class PlaytestError(ValueError):
    """Bad deck or bad state / action (the router maps it to 422)."""


def expand(entries: list[dict], energy: dict[str, int]) -> list[dict]:
    """One dict per physical card (virtual basic energy included), slot = list index."""
    cards: list[dict] = []
    for e in entries:
        st = e.get("supertype")
        kind = "basic" if st == "Pokémon" and "Basic" in (e.get("subtypes") or []) else "pokemon" if st == "Pokémon" \
            else "energy" if st == "Energy" else "trainer"
        for _ in range(e["quantity"]):
            cards.append({"name": e["name"], "kind": kind, "image": e.get("image")})
    for t, n in sorted(energy.items()):
        cards.extend({"name": f"{t} Energy", "kind": "energy", "image": None} for _ in range(n) if n > 0)
    for i, c in enumerate(cards):
        c["slot"] = i
    return cards


def _is_basic(cards: list[dict], slots) -> bool:
    return any(cards[s]["kind"] == "basic" for s in slots)


def _deal(cards: list[dict], rng: random.Random) -> tuple[list[int], int, int]:
    """Shuffle + official mulligan. Returns (shuffled order with a Basic in the first 7, mulligans, first-hand-had-basic)."""
    if not _is_basic(cards, range(len(cards))):
        raise PlaytestError("no Basic Pokémon in the deck")
    if len(cards) < HAND + PRIZES + 1:
        raise PlaytestError(f"need at least {HAND + PRIZES + 1} cards to playtest")
    order = list(range(len(cards)))
    mulligans, first_ok = 0, None
    while True:
        rng.shuffle(order)
        ok = _is_basic(cards, order[:HAND])
        first_ok = ok if first_ok is None else first_ok
        if ok:
            return order, mulligans, int(first_ok)
        mulligans += 1
        if mulligans > MAX_MULLIGANS:   # unreachable with a Basic in the deck; keeps the loop provably finite
            raise PlaytestError("could not draw a Basic")


def start(cards: list[dict], seed: int) -> dict:
    order, mulligans, _ = _deal(cards, random.Random(seed))
    return {"seed": seed, "turn": 1, "mulligans": mulligans,
            "zones": {"hand": order[:HAND], "prizes": order[HAND:HAND + PRIZES], "deck": order[HAND + PRIZES:], "discard": []},
            "log": [f"Opening hand drawn ({mulligans} mulligan{'s' if mulligans != 1 else ''}), {PRIZES} prizes set."]}


def validate(cards: list[dict], state: dict) -> dict:
    """The state must be a partition of the deck's slots into the four zones (client data is never trusted)."""
    try:
        z = state["zones"]
        seen = [s for k in ZONES for s in z[k]]
        turn, mulligans = int(state["turn"]), int(state["mulligans"])
    except (KeyError, TypeError, ValueError):
        raise PlaytestError("bad playtest state")
    if not all(isinstance(s, int) and not isinstance(s, bool) for s in seen) or sorted(seen) != list(range(len(cards))):
        raise PlaytestError("playtest state does not match this deck: restart")
    if turn < 1 or mulligans < 0:
        raise PlaytestError("bad playtest state")
    log = [str(x) for x in state.get("log") or []][-50:]
    return {"seed": state.get("seed"), "turn": turn, "mulligans": mulligans, "zones": {k: list(z[k]) for k in ZONES}, "log": log}


def act(cards: list[dict], state: dict, action: str, slot: int | None = None) -> dict:
    s = validate(cards, state)
    z, log = s["zones"], s["log"]

    def draw() -> bool:
        if not z["deck"]:
            log.append("Deck is empty: cannot draw (deck out).")
            s["deck_out"] = True
            return False
        c = z["deck"].pop(0)
        z["hand"].append(c)
        log.append(f"Drew {cards[c]['name']}.")
        return True

    if action == "next_turn":
        s["turn"] += 1
        log.append(f"Turn {s['turn']}.")
        draw()
    elif action == "draw":
        draw()
    elif action == "discard":
        if slot not in z["hand"]:
            raise PlaytestError("that card is not in the hand")
        z["hand"].remove(slot)
        z["discard"].append(slot)
        log.append(f"Discarded {cards[slot]['name']}.")
    elif action == "take_prize":
        if not z["prizes"]:
            raise PlaytestError("no Prize cards left")
        pick = slot if slot is not None else z["prizes"][0]
        if pick not in z["prizes"]:
            raise PlaytestError("that card is not a Prize")
        z["prizes"].remove(pick)
        z["hand"].append(pick)
        log.append(f"Took a Prize: {cards[pick]['name']} ({len(z['prizes'])} left).")
    else:
        raise PlaytestError(f"unknown action, use one of {', '.join(ACTIONS)}")
    s["log"] = log[-50:]
    return s


def stats(cards: list[dict], n: int, seed: int) -> dict:
    """Monte-Carlo over `n` simulated openings. Probabilities are 0..1.
    Opening odds are measured on the FIRST 7 cards (before any mulligan); turn-2 energy = energy in the final hand or
    the one card drawn on turn 2 (turn 1 has no draw, the Prizes are set aside first)."""
    rng = random.Random(seed)
    energy = {c["slot"] for c in cards if c["kind"] == "energy"}
    both_first = energy_t2 = mulls = 0
    # guards the per-sim loop once: same errors as a real game start
    if not _is_basic(cards, range(len(cards))) or len(cards) < HAND + PRIZES + 1:
        _deal(cards, rng)
    for _ in range(n):
        order = list(range(len(cards)))
        tries, first = 0, True
        while True:
            rng.shuffle(order)
            hand = order[:HAND]
            ok = _is_basic(cards, hand)
            if first:
                both_first += ok and any(s in energy for s in hand)
                first = False
            if ok:
                break
            tries += 1
        mulls += tries
        if any(s in energy for s in hand) or order[HAND + PRIZES] in energy:
            energy_t2 += 1
    f = lambda x: round(x / n, 4)  # noqa: E731
    exact = round(p_basic(len(cards), sum(c["kind"] == "basic" for c in cards)), 4)      # 12.27 J1: no simulation noise on the gate number
    return {"n": n, "seed": seed, "p_basic_opening": exact, "mean_mulligans": round(mulls / n, 4),
            "p_energy_turn2": f(energy_t2), "p_basic_and_energy_opening": min(f(both_first), exact)}


def p_no_basic(total: int, basics: int, hand: int = HAND) -> float:
    """Exact hypergeometric chance of a Basic-less opening hand."""
    return comb(total - basics, hand) / comb(total, hand)


def p_basic(total: int, basics: int, hand: int = HAND) -> float:
    """Exact chance of at least one Basic in the first `hand` cards (before any mulligan)."""
    return 1 - p_no_basic(total, basics, hand)
