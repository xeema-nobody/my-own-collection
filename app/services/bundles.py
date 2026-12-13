"""Bundles (roadmap Step 18, docs/bundles.md): sell or buy several stacks for one price.

Money = integer cents. The split is server-side and exact: shares always add up to the typed total.
"""
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException

from app.db.models import BundlePurchaseIn, BundleSaleIn, CollectionIn
from app.game import current, gf
from app.services import acquisition
from app.services import origins as og
from app.services import collection as coll
from app.services import copies, reservation
from app.services import ownership as own


def allocate(total: int, weights: list[int]) -> list[int]:
    """Split `total` cents over `weights` in proportion. Floor every share, then hand the missing cents (at most
    n - 1) one by one to the biggest fractional remainders; a tie goes to the item first in the list.
    All weights zero (typed so by the user) = equal split. The result always sums to `total`."""
    if total < 0 or not weights or any(w < 0 for w in weights):
        raise ValueError("total >= 0 and at least one weight >= 0 needed")
    w = list(weights) if sum(weights) > 0 else [1] * len(weights)
    s = sum(w)
    shares = [total * x // s for x in w]
    rem = [total * x % s for x in w]
    missing = total - sum(shares)
    for i in sorted(range(len(w)), key=lambda i: (-rem[i], i))[:missing]:
        shares[i] += 1
    return shares


def split_fees(amount: int | None, weights: list[int]) -> list[int | None]:
    """Fees / shipping of the whole bundle over the same weights (same rounding rule). None stays None."""
    if amount is None:
        return [None] * len(weights)
    return allocate(amount, weights)


def per_copy(share: int, quantity: int) -> int:
    """Per-copy cents of a stack share, half up (the exact share is kept elsewhere)."""
    return (2 * share + quantity) // (2 * quantity)


def percent_to_total(reference: int, percent) -> int:
    """Cents paid for `percent` % of a reference total, half up. Integer / Decimal maths, never float round."""
    return int((Decimal(reference) * Decimal(str(percent)) / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def pct_of(part: int, whole: int | None) -> float | None:
    """`part` as a percentage of `whole`, one decimal, half up (76.95 -> 77.0). None when `whole` is unknown or 0."""
    if not whole:
        return None
    return float((Decimal(part) * 100 / Decimal(whole)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


# --------------------------------------------------------------------------------------------------------------
# Sale bundle (18B). Preview and confirm run the same plan, so the dialog shows exactly what is written.


def _err(code: int, msg: str) -> dict:
    return {"code": code, "msg": msg}


async def _load(db, ids: list[str]) -> dict[str, dict | None]:
    """Stack docs by id; a malformed or unknown id maps to None."""
    oids = {}
    for i in ids:
        try:
            oids[i] = ObjectId(i)
        except (InvalidId, TypeError):
            oids[i] = None
    found = {str(d["_id"]): d async for d in db.collection_items.find({"_id": {"$in": [o for o in oids.values() if o]}})}
    return {i: found.get(i) for i in ids}


def _sold_copies(it: dict, inp, platform: str | None) -> tuple[list[int], str | None]:
    """The copy numbers a sale takes (sorted) or an error text. Named `copies` win; `copy` is a one-copy alias; with
    neither, `copies.default_copies` picks the published copies first (docs/bundles.md E1)."""
    q = it["quantity"]
    if inp.copies is not None:
        if inp.copy_no is not None:
            return [], "give copy or copies, not both"
        if (e := copies.check_copies(inp.copies, q)):
            return [], e
        if inp.quantity not in (None, len(inp.copies)):
            return [], f"quantity ({inp.quantity}) must equal the number of copies ({len(inp.copies)})"
        return sorted(inp.copies), None
    if inp.copy_no is not None:
        if not 1 <= inp.copy_no <= q:
            return [], f"copy must be between 1 and {q}"
        if inp.quantity not in (None, 1):
            return [], "a single copy is sold one at a time: quantity must be 1"
        return [inp.copy_no], None
    n = min(inp.quantity or q, q)
    return copies.default_copies(it, n, platform), None


def _listing_weight(it: dict, sold: list[int]) -> int | None:
    """Asking price per copy of the copies being sold: each copy's lowest listing, averaged over the listed ones."""
    per = []
    for c in sorted(sold):
        asks = [l["asking_base"] for l in copies.listings_of(it, c) if l.get("asking_base") is not None]
        if asks and copies.copy_statuses(it).get(c) == "listed":
            per.append(min(asks))
    return round(sum(per) / len(per)) if per else None


def _label(card: dict | None, it: dict) -> str:
    return (card or {}).get("name") or it["card_id"]


async def _photo_counts(db, ids: list[str]) -> dict[str, dict[int, int]]:
    """{stack_id: {copy: photos}} (a photo without a copy number is copy 1)."""
    out: dict[str, dict[int, int]] = {}
    if not ids:
        return out
    async for p in db.photos.find({"stack_id": {"$in": ids}}, {"stack_id": 1, "copy": 1}):
        d = out.setdefault(p["stack_id"], {})
        c = p.get("copy") or 1
        d[c] = d.get(c, 0) + 1
    return out


def _copy_info(it: dict, photos: dict[int, int]) -> list[dict]:
    """What the dialog shows per copy: published?, platforms, lowest asking price (base cents), photos."""
    pub = copies.published_platforms(it)
    out = []
    for c in range(1, it["quantity"] + 1):
        asks = [l["asking_base"] for l in copies.listings_of(it, c) if l.get("asking_base") is not None]
        out.append({"copy": c, "published": c in pub, "platforms": pub.get(c, []),
                    "ask": min(asks) if asks and c in pub else None, "photos": photos.get(c, 0)})
    return out


async def plan_sale(db, body: BundleSaleIn) -> dict:
    """Everything a sale needs, nothing written: per-item weight / share / price / realised, the totals and the
    errors (per item) that would stop the confirm."""
    ids = [i.id for i in body.items]
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "the same stack is in the bundle twice")
    stacks = await _load(db, ids)
    cards = {c["_id"]: c async for c in db.cards.find({"_id": {"$in": list({s["card_id"] for s in stacks.values() if s})}},
                                                       {"name": 1, "number": 1, "set.name": 1, "images": 1, "kind": 1})}
    present = [s for s in stacks.values() if s]
    values = {str(v["item"]["_id"]): v for v in await coll.valuate_items(db, present)} if present else {}
    held = await reservation.reserved_map(db)
    photos = await _photo_counts(db, [i for i, s_ in stacks.items() if s_])
    rows: list[dict] = []
    for inp in body.items:
        it = stacks[inp.id]
        row: dict = {"id": inp.id, "errors": []}
        rows.append(row)
        if it is None:
            row["errors"].append(_err(409, "stack not found (deleted since the selection?)"))
            row.update(name=None, quantity=0, copy=None, copies=[], weight=None, weight_source="missing")
            continue
        card = cards.get(it["card_id"])
        sold, e = _sold_copies(it, inp, body.platform)
        qty = len(sold)
        pub = copies.published_platforms(it)
        info = _copy_info(it, photos.get(inp.id, {}))
        row.update(card_id=it["card_id"], stack_key=it.get("stack_key"), name=_label(card, it), quantity=qty, copy=inp.copy_no,
                   copies=sold, stack_quantity=it["quantity"], image=((card or {}).get("images") or {}).get("small"),
                   available_copies=info, ambiguous=len(pub) > qty > 0,
                   published_on=sorted({p for c in sold for p in pub.get(c, [])}),
                   closes=[{"copy": c, "platforms": pub[c], "photos": info[c - 1]["photos"]} for c in sold if c in pub])
        if e:
            row["errors"].append(_err(422, e))
        if own.is_own(it):
            row["errors"].append(_err(422, "an own card cannot be sold: move it to Selling first"))
        if not e and held.get(inp.id, 0) > it["quantity"] - qty:
            n = held[inp.id]
            row["errors"].append(_err(409, f"{n} cop{'y is' if n == 1 else 'ies are'} reserved by decks: take them out of the deck first"))
        if inp.weight is not None:
            w, src = inp.weight, "manual"
        elif (lw := _listing_weight(it, sold)) is not None:
            w, src = lw, "listing"
        else:
            v = values[inp.id]["value"]
            w, src = (round(v / it["quantity"]), "value") if v is not None else (None, "missing")
        if w is None:
            row["errors"].append(_err(422, "no listing price or value: type a weight"))
        row.update(weight=w, weight_source=src)
        a = it.get("acquired") or {}
        row["cost"] = a.get("price") if (a.get("price") or 0) > 0 and a.get("currency", "EUR") == body.currency else None
        row["delist"] = sorted({p for c in sold for p in pub.get(c, []) if p != body.platform})
    ok_rows = [r for r in rows if r["weight"] is not None]
    equal = False
    if len(ok_rows) == len(rows):
        wt = [r["weight"] * r["quantity"] for r in rows]
        if sum(wt) == 0:
            if all(r["weight_source"] == "manual" for r in rows):
                equal = True
            else:
                for r in rows:
                    r["errors"].append(_err(422, "all weights are 0: type the weights"))
        if not any(r["errors"] for r in rows):
            alloc = [max(w, 0) for w in wt]
            shares = allocate(body.total, alloc)
            fees, ship = split_fees(body.fees, alloc), split_fees(body.shipping_paid, alloc)
            denom = sum(alloc) or len(alloc)
            for r, sh, f, s, w in zip(rows, shares, fees, ship, alloc):
                r.update(weight_total=w, share=sh, per_copy=per_copy(sh, r["quantity"]), fees=f, shipping_paid=s,
                         fraction=round((w or 1) / denom, 6) if sum(alloc) else round(1 / len(alloc), 6))
                cost = r["cost"]
                r["net"] = coll.net_of(sh, f, s)
                r["realised"] = None if cost is None else r["net"] - cost * r["quantity"]
    reference = sum(r["weight"] * r["quantity"] for r in rows) if len(ok_rows) == len(rows) else None
    errors = [{"id": r["id"], "name": r.get("name"), **e} for r in rows for e in r["errors"]]
    known = [r["realised"] for r in rows if r.get("realised") is not None]
    return {"kind": "sale", "items": rows, "total": body.total, "currency": body.currency, "platform": body.platform,
            "date": (body.date or datetime.now(timezone.utc).date()).isoformat(), "note": body.note,
            "fees": body.fees, "shipping_paid": body.shipping_paid, "fees_total": body.fees or 0,
            "shipping_total": body.shipping_paid or 0, "net": coll.net_of(body.total, body.fees, body.shipping_paid),
            "reference_total": reference, "adjustment": None if reference is None else reference - body.total,
            "adjustment_pct": round((reference - body.total) / reference * 100, 1) if reference else None,
            "equal_split": equal, "realised": sum(known) if known else None, "realised_known": len(known),
            "delist": sorted({p for r in rows for p in r.get("delist", [])}),
            "errors": errors, "ok": not errors}


async def preview_sale(db, body: BundleSaleIn) -> dict:
    return await plan_sale(db, body)


def _raise(plan: dict) -> None:
    errs = plan["errors"]
    code = max((e["code"] for e in errs if e["code"] != 409), default=409) if any(e["code"] != 409 for e in errs) else 409
    raise HTTPException(code, "; ".join(f"{e.get('name') or e['id']}: {e['msg']}" for e in errs))


async def sell(db, body: BundleSaleIn) -> dict:
    """Validate everything first (nothing is written when anything fails), then `collection.remove(reason="sold")`
    per stack with its exact share, then the bundle record. A failure half way leaves a `partial` record."""
    plan = await plan_sale(db, body)
    if not plan["ok"]:
        _raise(plan)
    bid = ObjectId()
    now = datetime.now(timezone.utc)
    members, delist, applied, realised, closed = [], set(), [], [], []
    status, failure = "ok", None
    for r, inp in zip(plan["items"], body.items):
        try:
            res = await coll.remove(
                db, r["id"], quantity=r["quantity"], reason="sold", price=r["per_copy"], currency=body.currency,
                date=body.date, note=body.note, platform=body.platform, fees=r["fees"], shipping_paid=r["shipping_paid"],
                copies=r["copies"], bundle_id=str(bid), total=r["share"], bundle_share=r["fraction"])
        except Exception as e:   # noqa: BLE001 - recorded, then reported
            status, failure = "partial", f"{r['name']}: {getattr(e, 'detail', e)}"
            break
        ex = await db.collection_exits.find_one({"bundle_id": str(bid), "stack_key": r["stack_key"]}, {"_id": 1},
                                                sort=[("created_at", -1)])
        applied.append(r["id"])
        if r["closes"]:
            closed.append({"name": r["name"], "copies": [c["copy"] for c in r["closes"]], "platforms": r["published_on"]})
        delist.update(res["delist"])
        if res["realised"] is not None:
            realised.append(res["realised"])
        members.append({"stack_id": r["id"], "card_id": r["card_id"], "name": r["name"], "quantity": r["quantity"],
                        "copy": inp.copy_no, "copies": r["copies"], "weight": r["weight"],
                        "weight_source": r["weight_source"], "share": r["share"], "per_copy": r["per_copy"], "fees": r["fees"],
                        "shipping_paid": r["shipping_paid"], "exit_id": str(ex["_id"]) if ex else None})
    rec = {"_id": bid, "game": current(), "kind": "sale", "status": status, "total": body.total, "currency": body.currency,
           "date": plan["date"], "reference_total": plan["reference_total"], "adjustment": plan["adjustment"],
           "platform": body.platform, "fees": body.fees, "shipping_paid": body.shipping_paid, "net": plan["net"],
           "note": body.note, "members": members, "created_at": now}
    if failure:
        rec["error"] = failure
    await db.collection_bundles.insert_one(rec)
    out = present(rec) | {"realised": sum(realised) if realised else None, "delist": sorted(delist), "applied": applied,
                                   "closed": closed}
    if failure:
        raise HTTPException(500, f"bundle stopped half way ({len(applied)} of {len(plan['items'])} sold, record {out['id']} "
                                 f"is marked partial): {failure}")
    return out


# --------------------------------------------------------------------------------------------------------------
# Purchase bundle (18C): one price paid for several stacks, split by reference value into each stack's cost.

async def _new_rows(db, body: BundlePurchaseIn, taken_ids: set[str]) -> list[dict]:
    """Rows for the cards that are not owned yet (Step 22): checks, reference price through a virtual item, join info."""
    news = body.new_items
    if not news:
        return []
    seen: set = set()
    keys = [n.key or f"n{i}" for i, n in enumerate(news)]
    if len(set(keys)) != len(keys):
        raise HTTPException(422, "two rows have the same key")
    cards = {c["_id"]: c async for c in db.cards.find({"_id": {"$in": list({n.card_id for n in news})}},
                                                       {"name": 1, "images": 1, "kind": 1})}
    virtual, rows = [], []
    for k, n in zip(keys, news):
        card = cards.get(n.card_id)
        row: dict = {"id": k, "key": k, "new": True, "errors": [], "card_id": n.card_id, "variant": n.variant, "language": n.language,
                     "condition": n.condition, "quantity": n.quantity, "ownership": body.ownership, "joins": None,
                     "name": (card or {}).get("name") or n.card_id, "image": ((card or {}).get("images") or {}).get("small")}
        rows.append(row)
        ident = (n.card_id, n.variant, n.language, n.condition)
        if ident in seen:
            row["errors"].append(_err(422, "duplicate row: the same card, variant, language and condition is in the bundle twice"))
        seen.add(ident)
        if card is None:
            row["errors"].append(_err(422, "card not found in the catalog"))
        elif card.get("kind") in ("sealed", "other"):
            row["errors"].append(_err(422, "only raw singles can be added here: add sealed products and Others first, then use Bundle purchase on the selection"))
        else:
            ci = CollectionIn(card_id=n.card_id, variant=n.variant, language=n.language, condition=n.condition,
                              quantity=n.quantity, ownership=body.ownership)
            twin = await db.collection_items.find_one({"stack_key": coll.stack_key(ci)}, {"quantity": 1})
            if twin:
                row["joins"] = {"stack_id": str(twin["_id"]), "quantity": twin["quantity"]}
                if str(twin["_id"]) in taken_ids:
                    row["errors"].append(_err(422, "this card joins a stack that is also in the bundle: use one of the two"))
            virtual.append({"_id": k, "card_id": n.card_id, "variant": n.variant, "grading": None, "language": n.language,
                            "condition": n.condition, "quantity": 1})
    values = {str(v["item"]["_id"]): v["value"] for v in await coll.valuate_items(db, virtual)} if virtual else {}
    for r, n in zip(rows, news):
        market = values.get(r["key"])
        r["market"] = market
        if n.weight is not None:
            w, src = n.weight, "manual"
        elif market is not None:
            w, src = market, "value"
        else:
            w, src = None, "missing"
        if w is None and not r["errors"]:
            r["errors"].append(_err(422, "no reference price: fetch it or type one"))
        r.update(weight=w, weight_source=src)
    return rows


async def plan_purchase(db, body: BundlePurchaseIn) -> dict:
    ids = [i.id for i in body.items]
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "the same stack is in the bundle twice")
    stacks = await _load(db, ids)
    present_ = [s for s in stacks.values() if s]
    cards = {c["_id"]: c async for c in db.cards.find({"_id": {"$in": list({s["card_id"] for s in present_})}},
                                                       {"name": 1, "images": 1})}
    values = {str(v["item"]["_id"]): v for v in await coll.valuate_items(db, present_)} if present_ else {}
    rows: list[dict] = []
    for inp in body.items:
        it = stacks[inp.id]
        row: dict = {"id": inp.id, "errors": []}
        rows.append(row)
        if it is None:
            row["errors"].append(_err(409, "stack not found (deleted since the selection?)"))
            row.update(name=None, quantity=0, weight=None, weight_source="missing")
            continue
        card = cards.get(it["card_id"])
        q = it["quantity"]
        v = values[inp.id]["value"]
        if inp.weight is not None:
            w, src = inp.weight, "manual"
        elif v is not None:
            w, src = round(v / q), "value"
        else:
            w, src = None, "missing"
        if w is None:
            row["errors"].append(_err(422, "no reference price: fetch it or type one"))
        a = it.get("acquired") or {}
        row.update(card_id=it["card_id"], name=_label(card, it), quantity=q, weight=w, weight_source=src, market=None if v is None else round(v / q),
                   image=((card or {}).get("images") or {}).get("small"), ownership=own.of(it),
                   replaces=a.get("price") if (a.get("price") or 0) > 0 else None,
                   replaces_currency=a.get("currency", "EUR") if (a.get("price") or 0) > 0 else None)
        row["market_total"] = v
    rows += await _new_rows(db, body, set(ids))
    for r in rows:
        if r.get("new") and r.get("market") is not None:
            r["market_total"] = r["market"] * r["quantity"]
        r.setdefault("market_total", None)
    reference = adjustment = total = None
    if all(r["weight"] is not None for r in rows):
        wt = [r["weight"] * r["quantity"] for r in rows]
        if sum(wt) == 0 and not all(r["weight_source"] == "manual" for r in rows):
            for r in rows:
                r["errors"].append(_err(422, "all reference prices are 0: type them"))
        else:
            reference = sum(wt)
            total = body.total if body.total is not None else percent_to_total(reference, body.percent)
            shares = allocate(total, wt)
            for r, w, sh in zip(rows, wt, shares):
                pc = per_copy(sh, r["quantity"])
                r.update(weight_total=w, share=sh, per_copy=pc, rounding=sh - pc * r["quantity"],
                         market_pct=pct_of(sh, r["market_total"]))
            adjustment = reference - total
    errors = [{"id": r["id"], "name": r.get("name"), **e} for r in rows for e in r["errors"]]
    return {"kind": "purchase", "items": rows, "total": total, "currency": body.currency,
            "date": (body.date or datetime.now(timezone.utc).date()).isoformat(), "source": body.source, "note": body.note,
            "reference_total": reference, "adjustment": adjustment,
            "adjustment_pct": round(adjustment / reference * 100, 1) if reference else None,
            "percent": pct_of(total, reference) if reference else None, "ownership": body.ownership,
            "rounding": sum(r.get("rounding", 0) for r in rows) if reference is not None else None,
            "replaces": sum(1 for r in rows if r.get("replaces") is not None),
            "new_count": sum(1 for r in rows if r.get("new")), "joins_count": sum(1 for r in rows if r.get("joins")),
            "errors": errors, "ok": not errors}


async def preview_purchase(db, body: BundlePurchaseIn) -> dict:
    return await plan_purchase(db, body)


async def buy(db, body: BundlePurchaseIn) -> dict:
    """Validate first, then write each stack's cost through `acquisition.apply_patch` (logged, restorable) and the
    bundle record. The per-copy cost is `round(share / quantity)`; the exact share stays in the record."""
    plan = await plan_purchase(db, body)
    if not plan["ok"]:
        _raise(plan)
    bid = ObjectId()
    members, applied, status, failure = [], [], "ok", None
    for r in plan["items"]:
        try:
            if r.get("new"):
                member = await _add_new(db, r, plan, body, bid)
            else:
                patch = {"type": "purchased", "price": r["per_copy"], "currency": body.currency, "date": plan["date"],
                         "bundle_id": str(bid)}
                if body.source is not None:
                    patch["source"] = body.source
                done = await acquisition.apply_patch(db, ObjectId(r["id"]), patch, action="bundle")
                if done is None:
                    raise HTTPException(409, "stack not found")
                await _link_owned(db, done, bid)
                member = {"stack_id": r["id"], "card_id": r["card_id"], "name": r["name"], "quantity": r["quantity"],
                          "weight": r["weight"], "weight_source": r["weight_source"], "share": r["share"],
                          "per_copy": r["per_copy"], "replaced": r["replaces"]}
        except Exception as e:   # noqa: BLE001 - recorded, then reported
            status, failure = "partial", f"{r['name']}: {getattr(e, 'detail', e)}"
            break
        applied.append(member["stack_id"])
        members.append(member)
    rec = {"_id": bid, "game": current(), "kind": "purchase", "status": status, "total": plan["total"], "currency": body.currency,
           "date": plan["date"], "reference_total": plan["reference_total"], "adjustment": plan["adjustment"],
           "source": body.source, "note": body.note, "members": members, "created_at": datetime.now(timezone.utc)}
    if plan["new_count"]:
        rec["ownership"] = body.ownership
    if failure:
        rec["error"] = failure
    await db.collection_bundles.insert_one(rec)
    if failure:
        raise HTTPException(500, f"bundle stopped half way ({len(applied)} of {len(plan['items'])} stacks priced, record "
                                 f"{bid} is marked partial): {failure}")
    return present(rec) | {"applied": applied}


async def _link_owned(db, stack: dict, bid: ObjectId) -> None:
    """An owned stack priced by the bundle: its untracked copies now come from the bundle (copies that already carry
    another origin keep it, the bundle cost is not theirs). Idempotent per stack and bundle."""
    n = og.untracked(stack.get("origins"), stack["quantity"])
    if n <= 0:
        return
    o = og.norm(og.merge(stack.get("origins"), og.with_origin("bundle", bid, n)), stack["quantity"])
    await db.collection_items.update_one({"_id": stack["_id"]}, {"$set": {"origins": o}})


async def _add_new(db, r: dict, plan: dict, body: BundlePurchaseIn, bid: ObjectId) -> dict:
    """Create (or join) the stack of one new row with its exact cost. A stack the copies join is a mix of costs, so it
    gets no `bundle_id` (the Bundle badge would lie); the record says `merged`."""
    acq = {"type": "purchased", "price": r["per_copy"], "currency": body.currency, "date": plan["date"], "source": body.source}
    if not r["joins"]:
        acq["bundle_id"] = str(bid)
    out = await coll.add(db, CollectionIn(card_id=r["card_id"], variant=r["variant"], language=r["language"],
                                          condition=r["condition"], quantity=r["quantity"], ownership=body.ownership,
                                          acquired=acq), origins=og.with_origin("bundle", bid, r["quantity"]))
    merged = out["quantity"] > r["quantity"]
    return {"stack_id": out["id"], "card_id": r["card_id"], "name": r["name"], "quantity": r["quantity"],
            "variant": r["variant"], "language": r["language"], "condition": r["condition"],
            "weight": r["weight"], "weight_source": r["weight_source"], "share": r["share"], "per_copy": r["per_copy"],
            "replaced": None, "created": not merged, "merged": merged, "ownership": body.ownership,
            "conflict": bool(out.get("type_conflict"))}


def present(rec: dict) -> dict:
    out = {k: v for k, v in rec.items() if k != "_id"}
    out["id"] = str(rec["_id"])
    out["created_at"] = rec["created_at"].isoformat()
    return out


async def list_bundles(db, kind: str | None = None, limit: int = 50) -> list[dict]:
    f = gf(**({"kind": kind} if kind else {}))
    return [present(b) async for b in db.collection_bundles.find(f).sort("created_at", -1).limit(limit)]


async def get_bundle(db, bundle_id: str) -> dict:
    try:
        b = await db.collection_bundles.find_one({"_id": ObjectId(bundle_id)})
    except (InvalidId, TypeError):
        b = None
    if not b:
        raise HTTPException(404, "bundle not found")
    return present(b)
