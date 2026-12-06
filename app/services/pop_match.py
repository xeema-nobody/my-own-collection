"""Match parsed pop-report rows to our cards of one set (Step 15B). Pure.

A report lists one row per print (CGC: `205/165 Mew ex (2023) Hyper Rare Holo` and `... Gold Metal - Ultra-Premium
Collection` are separate rows). We want the base print of our card. Order: card number, then name, then (when several rows
remain) our rarity words inside the row's variant text, then rows that are not a special print. Still ambiguous or no
row = skipped and listed, never guessed."""
from app.providers.pop.base import card_number
from app.providers.price.match import norm

# variant words that mark a special print, not the base card of the set
SPECIAL = ("metal", "reverse", "cosmos", "cracked", "stamp", "staff", "prerelease", "pre release", "promo", "premium",
           "jumbo", "poke ball", "master ball", "error", "misprint", "tournament", "winner", "champion", "league",
           "pokemon center", "illustration contest", "build battle", "theme deck", "snow", "galaxy", "burger king", "exclusive", "best buy", "target", "walmart", "costco")


def _special(variant: str) -> bool:
    v = f" {norm(variant)} "
    return any(f" {w} " in v for w in SPECIAL)


def pick_row(card: dict, candidates: list[dict]) -> tuple[dict | None, str]:
    """(row, "") or (None, reason)."""
    if not candidates:
        return None, "no row"
    if len(candidates) > 1:
        rar = set(norm(card.get("rarity")).split())
        if rar:
            by_rarity = [r for r in candidates if rar <= set(norm(r.get("variant")).split())]
            if by_rarity:
                candidates = by_rarity
    if len(candidates) > 1:
        candidates = [r for r in candidates if not _special(r.get("variant") or "")] or candidates
    if len(candidates) > 1:
        return None, "ambiguous"
    if _special(candidates[0].get("variant") or "") and not _special(card.get("name") or ""):
        return None, "special print only"
    return candidates[0], ""


def match_rows(rows: list[dict], cards: list[dict]) -> dict:
    """`{"matched": {card_id: row}, "unmatched_cards": [{id, name, number, reason}], "unused_rows": n}`."""
    by_num: dict[str, list[dict]] = {}
    for r in rows:
        by_num.setdefault(r["number"], []).append(r)
    matched, missed, used = {}, [], set()
    for c in cards:
        cands = [r for r in by_num.get(card_number(c.get("number")), []) if norm(r["name"]) == norm(c.get("name"))]
        row, why = pick_row(c, cands)
        if row is None:
            missed.append({"id": c["_id"], "name": c.get("name"), "number": c.get("number"), "reason": why})
        else:
            matched[c["_id"]] = row
            used.add(id(row))
    return {"matched": matched, "unmatched_cards": missed, "unused_rows": sum(1 for r in rows if id(r) not in used)}
