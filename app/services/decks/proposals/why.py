"""The why-list of a candidate."""

from app.services.decks import deck_energy as de
from app.services.decks import deck_pokemon as pm
from app.services.decks import deck_trainers as tr
from app.services.decks.deck_rules import is_pokemon, stage
from app.services.decks.proposals.consts import ARCH, TRAINER_NOTE
from app.services.decks.proposals.notes import basic_energy_note, odds_note, pay_odds, repair_note
from app.services.decks.proposals.pool import Cards
from app.services.decks.proposals.scoring import _best_attack, _damage, _value


def _why(plan: dict, cand: dict, c: Cards) -> list[str]:
    ents = cand["entries"]
    out = [ARCH[plan["arch"]]["label"]]
    main = plan["main"]
    cnt = "-".join(str(sum(e["quantity"] for e in ents if e["name"].lower() == n)) for n in main)
    t = c.top(main)
    a = _best_attack(t, c.types, c.cap)
    line = f"{' → '.join(c.by_name[n][0]['name'] for n in main)} ({cnt})"
    out.append(f"Main line {line}" + (f": {a['name']} {_damage(a)} damage for {len(a.get('cost') or [])} energy" if a and _damage(a) else ""))
    if a and (notes := pm.attack_notes(a)):
        out.append(f"{a['name']}: {', '.join(notes)} (counted in the line score)")
    if a and (v := _value(a)) < pm.WEAK_MAIN:
        out.append(f"Weak main attack: {a['name']} is worth {round(v)} damage (under {round(pm.WEAK_MAIN)}); no stronger line fits")
    role, val = pm.ability_role(t.get("abilities"), c.types)
    if val > 0:
        out.append(f"{t['name']} has a {role} Ability")
    wk = pm.weakness_penalty(t.get("weaknesses"), c.top_types, c.types)
    if wk:
        out.append(f"{t['name']} is weak to {next(w['type'] for w in t['weaknesses'] if w.get('type'))}, "
                   f"{'the most common' if wk == pm.WEAK_TOP else 'a common'} type in your pool")
    if pm.retreat_penalty(t.get("retreat"), c.switch_ok):
        out.append(f"{t['name']} has retreat cost {t['retreat']}")
    jk = {e["name"]: sum(x["quantity"] for x in ents if x["name"] == e["name"]) for e in ents if e["name"].lower() in c.junk}
    if jk:
        out.append("Junk Basics only for opening odds: " + ", ".join(f"{n} x{q}" for n, q in jk.items()))
    wk = {e["name"]: sum(x["quantity"] for x in ents if x["name"] == e["name"] and (x["name"].lower() in c.weak or x["stack_id"] in c.weak_ids))
          for e in ents if e["name"].lower() in c.weak or e["stack_id"] in c.weak_ids}
    if wk:
        out.append("Weak Basics only for opening odds: " + ", ".join(f"{n} x{q}" for n, q in wk.items()))
    if plan.get("second"):
        s2 = plan["second"]
        out.append(f"Second type line {' → '.join(c.by_name[n][0]['name'] for n in s2)} ({'-'.join(str(sum(e['quantity'] for e in ents if e['name'].lower() == n)) for n in s2)})")
    mons = [e for e in ents if is_pokemon(e)]
    shown = {tuple(main)} | ({tuple(plan["second"])} if plan.get("second") else set())
    for ch in c.chains:
        if len(ch) > 1 and tuple(ch) not in shown and all(sum(e["quantity"] for e in ents if e["name"].lower() == n) for n in ch):
            out.append(f"Line {' → '.join(c.by_name[n][0]['name'] for n in ch)} ({'-'.join(str(sum(e['quantity'] for e in ents if e['name'].lower() == n)) for n in ch)})")
    plain = sorted({e["name"] for e in mons if stage(e) == 0 and e["name"].lower() in c.plain_evolving})
    if plain:
        out.append("Plain attackers (their evolutions cannot be used here): " + ", ".join(plain))
    basics = sum(e["quantity"] for e in mons if stage(e) == 0)
    out.append(f"{sum(e['quantity'] for e in mons)} Pokémon, {basics} of them Basic")
    p_open = (cand["report"].get("playtest") or {}).get("p_basic_opening")
    if note := odds_note(p_open, basics):
        out.append(note)
    if cand.get("repaired"):
        out.append(repair_note(sum(e["quantity"] for e in mons), sum(e["quantity"] for e in ents if e["supertype"] == "Trainer"), sum(cand["deck"]["energy"].values()) + sum((cand.get("special") or {}).values())))
    if note := basic_energy_note((cand["report"].get("playtest") or {}).get("p_basic_and_energy_opening")):
        out.append(note)
    if po := pay_odds(cand, c, main, basics):
        out.append(f"Energy that pays the main attack ({'/'.join(po['need'])}, {po['pay']} cards): by turn 2 {int(po['p_pay_turn2'] * 100 + 1e-9)}%, "
                   f"Basic and that energy in the opening {int(po['p_basic_and_pay'] * 100 + 1e-9)}%")
    r = cand["roles"]
    ts = sum(r.values())
    sup = sum(e["quantity"] for e in ents if e["supertype"] == "Trainer" and tr.kind(e) == "Supporter")
    parts = [f"{r['core']} draw / search" if r["core"] else None, f"{r['gust']} gust" if r["gust"] else None,
             f"{r['switch']} switch" if r["switch"] else None, f"{r['accel']} acceleration" if r["accel"] else None,
             f"{r['recover']} recovery" if r["recover"] else None, f"{r['tool']} tool" if r["tool"] else None,
             f"{r['stadium']} stadium" if r["stadium"] else None]
    out.append(f"{ts} Trainers ({sup} Supporters): " + ", ".join(p for p in parts if p) + (f", {r['other'] + r['extra']} other" if r["other"] + r["extra"] else ""))
    if ts < TRAINER_NOTE:
        out.append(f"Only {ts} Trainers had a use in this deck: the other slots are more Pokémon copies, not filler")
    en = cand["deck"]["energy"]
    if cand.get("special"):
        out.append(f"{sum(cand['special'].values())} Special Energy: " + ", ".join(f"{n} x{q}" for n, q in cand["special"].items()))
    out.append(f"{sum(en.values())} Basic energy: " + ", ".join(f"{n} {t}" for t, n in en.items()))
    if cand.get("floors"):
        out.append("Acceleration cards need " + ", ".join(f"{de.ACCEL_FLOOR} Basic {t}" for t in cand["floors"]) + " energy" +
                   (f"; {cand['cut']} fewer energy card(s) because of them" if cand.get("cut") else ""))
    return out
