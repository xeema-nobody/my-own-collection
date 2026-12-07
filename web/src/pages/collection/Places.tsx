import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, ChevronRight } from "lucide-react";
import { api, money, PLACE_TYPES, type PlaceNode, type PlaceType } from "../../lib/api";
import { placeOptions } from "../../lib/place";
import { errorText, QueryError } from "../../components/QueryState";
import { OwnershipSwitch } from "../../components/OwnershipControl";
import type { OwnershipScope } from "../../lib/ownership";
import { Badge, Button, Card, EmptyState, Field, Input, Section, SegmentedControl, Select, Skeleton, Table, THead, Td, Th, Tr, cx } from "../../components/ui";
import { afterStackChange } from "../../lib/invalidate";

type Node = PlaceNode & { kids: Node[] };
const NONE = "none";

function nest(places: PlaceNode[]): Node[] {
  const by = new Map(places.map((p) => [p.id, { ...p, kids: [] as Node[] }]));
  const roots: Node[] = [];
  for (const n of by.values()) (n.parent_id && by.get(n.parent_id) ? by.get(n.parent_id)!.kids : roots).push(n);
  return roots;
}
const copies = (n: number) => `${n} cop${n === 1 ? "y" : "ies"}`;

function Counts({ b }: { b: { copies: number; value: number; unpriced: number } }) {
  return <span className="num shrink-0 text-xs text-muted">{copies(b.copies)} · {money(b.value)}{b.unpriced > 0 && ` + ${b.unpriced} unpriced`}</span>;
}

function TreeRow({ n, depth, sel, onSel, open, toggle }: { n: Node; depth: number; sel: string; onSel: (id: string) => void; open: Set<string>; toggle: (id: string) => void }) {
  const isOpen = !open.has(n.id);          // open by default; `open` holds the collapsed ids
  return (
    <li>
      <div className={cx("flex items-center gap-1 rounded px-1 py-1 text-sm", sel === n.id ? "bg-accent/15" : "hover:bg-surface-2")} style={{ paddingLeft: depth * 16 + 4 }}>
        {n.kids.length > 0
          ? <button type="button" aria-label={`${isOpen ? "Collapse" : "Expand"} ${n.name}`} className="text-muted" onClick={() => toggle(n.id)}>{isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}</button>
          : <span className="w-3.5" />}
        <button type="button" className="flex min-w-0 flex-1 items-center justify-between gap-3 text-left" onClick={() => onSel(n.id)} aria-current={sel === n.id}>
          <span className="min-w-0 truncate"><span className="font-medium">{n.name}</span> <Badge>{n.type}</Badge></span>
          <Counts b={n.total} />
        </button>
      </div>
      {n.kids.length > 0 && isOpen && <ul>{n.kids.map((k) => <TreeRow key={k.id} n={k} depth={depth + 1} sel={sel} onSel={onSel} open={open} toggle={toggle} />)}</ul>}
    </li>);
}

function AddPlace({ parent, onDone }: { parent: string; onDone: () => void }) {
  const qc = useQueryClient();
  const places = useQuery({ queryKey: ["places"], queryFn: api.places });
  const [name, setName] = useState("");
  const [type, setType] = useState<PlaceType>("box");
  const [under, setUnder] = useState(parent);
  const add = useMutation({ mutationFn: () => api.createPlace({ name: name.trim(), type, parent_id: under || null }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["places"] }); setName(""); onDone(); } });
  return (
    <form className="space-y-2" aria-label="Add place" onSubmit={(e) => { e.preventDefault(); if (name.trim()) add.mutate(); }}>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Name"><Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Binder 1" /></Field>
        <Field label="Type"><Select aria-label="Type" value={type} onChange={(v) => setType(v as PlaceType)} options={PLACE_TYPES.map((t) => ({ value: t, label: t }))} /></Field>
      </div>
      <Field label="Inside"><Select aria-label="Inside" value={under} onChange={setUnder} allLabel="Top level" options={placeOptions(places.data ?? [])} /></Field>
      <Button type="submit" size="sm" disabled={!name.trim() || add.isPending}>Add place</Button>
      {add.error && <p role="alert" className="text-sm text-danger">{errorText(add.error)}</p>}
    </form>);
}

function EditPlace({ n, all, onGone }: { n: PlaceNode; all: PlaceNode[]; onGone: () => void }) {
  const qc = useQueryClient();
  const [name, setName] = useState(n.name);
  const [type, setType] = useState<PlaceType>(n.type);
  const [note, setNote] = useState(n.note ?? "");
  const [parent, setParent] = useState(n.parent_id ?? "");
  const below = useMemo(() => {                 // a place cannot move inside itself
    const out = new Set([n.id]);
    for (let grew = true; grew;) { grew = false; for (const p of all) if (p.parent_id && out.has(p.parent_id) && !out.has(p.id)) { out.add(p.id); grew = true; } }
    return out;
  }, [n.id, all]);
  const done = () => { qc.invalidateQueries({ queryKey: ["places"] }); };
  const save = useMutation({ mutationFn: () => api.patchPlace(n.id, { name: name.trim(), type, note: note.trim() || null, parent_id: parent || null }), onSuccess: done });
  const del = useMutation({ mutationFn: (clear: boolean) => api.deletePlace(n.id, clear), onSuccess: () => { done(); onGone(); } });
  const err = (save.error ?? del.error) as Error | null;
  return (
    <form className="space-y-2 text-sm" aria-label={`Edit ${n.name}`} onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Name"><Input value={name} onChange={(e) => setName(e.target.value)} /></Field>
        <Field label="Type"><Select aria-label="Edit type" value={type} onChange={(v) => setType(v as PlaceType)} options={PLACE_TYPES.map((t) => ({ value: t, label: t }))} /></Field>
      </div>
      <Field label="Inside"><Select aria-label="Edit inside" value={parent} onChange={setParent} allLabel="Top level" options={placeOptions(all).filter((o) => !below.has(o.value))} /></Field>
      <Field label="Note"><Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Shelf 2, left" /></Field>
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" size="sm" disabled={!name.trim() || save.isPending}>Save</Button>
        <Button type="button" size="sm" variant="secondary" disabled={del.isPending} onClick={() => del.mutate(false)}>Delete place</Button>
        {n.direct.copies > 0 && <Button type="button" size="sm" variant="ghost" disabled={del.isPending} onClick={() => del.mutate(true)}>Delete and take {copies(n.direct.copies)} out</Button>}
      </div>
      {err && <p role="alert" className="text-danger">{errorText(err)}</p>}
    </form>);
}

function CardsHere({ id, own }: { id: string; own: OwnershipScope }) {
  const [source, setSource] = useState("all");
  const q = useQuery({ queryKey: ["places", "cards", id, own, source], queryFn: () => api.placeCards(id, { ownership: own, source }) });
  const rows = q.data?.items ?? [];
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <SegmentedControl label="Source" value={source} onChange={setSource}
          options={[{ value: "all", label: "All" }, { value: "collection", label: "Collection" }, { value: "deck", label: "Deck cards" }]} />
        {q.data && <span className="num text-sm text-muted">{copies(q.data.copies)} · {money(q.data.value)}{q.data.unpriced > 0 && ` + ${q.data.unpriced} unpriced`}</span>}
      </div>
      <QueryError q={q} label="Cards" />
      {q.isLoading && <Skeleton className="h-32 w-full" />}
      {q.data && rows.length === 0 && <EmptyState title="Nothing here">No copies sit in this place{own !== "all" ? ` (${own})` : ""}.</EmptyState>}
      {rows.length > 0 && <Table>
        <THead><Th>Card</Th><Th>Set</Th><Th num>Here</Th><Th num>Of stack</Th><Th num>Value</Th><Th>Where else</Th></THead>
        <tbody>{rows.map((r) => (
          <Tr key={`${r.source}:${r.id}`}>
            <Td><Link className="font-medium hover:underline" to={`/cards/${encodeURIComponent(r.card?._id ?? "")}`}>{r.card?.name}</Link>{" "}
              {r.source === "deck" && <Badge>deck card</Badge>} {r.ownership === "own" && <Badge tone="accent">Own</Badge>}</Td>
            <Td className="text-muted">{r.card?.set?.name}{r.card?.kind === "sealed" ? "" : ` #${r.card?.number}`}</Td>
            <Td num>{r.here}</Td><Td num>{r.quantity}</Td>
            <Td num>{r.value == null ? <span className="text-muted">no price</span> : money(r.value)}</Td>
            <Td className="text-xs text-muted">{r.places.filter((p) => p.place_id !== id).map((p) => `${p.quantity}× ${p.path}`).join(", ")}</Td>
          </Tr>))}</tbody>
      </Table>}
    </div>);
}

function Rules({ places }: { places: PlaceNode[] }) {
  const qc = useQueryClient();
  const rules = useQuery({ queryKey: ["places", "rules"], queryFn: api.placeRules });
  const sets = useQuery({ queryKey: ["sets", "all"], queryFn: () => api.sets(false), staleTime: 5 * 60_000 });
  const [setId, setSetId] = useState("");
  const [place, setPlace] = useState("");
  const refresh = () => { qc.invalidateQueries({ queryKey: ["places", "rules"] }); qc.invalidateQueries({ queryKey: ["places", "proposals"] }); };
  const save = useMutation({ mutationFn: () => api.setPlaceRule(setId, place), onSuccess: () => { refresh(); setSetId(""); } });
  const del = useMutation({ mutationFn: (s: string) => api.deletePlaceRule(s), onSuccess: refresh });
  const setOptions = [...(sets.data ?? [])].sort((a: any, b: any) => String(a.name).localeCompare(String(b.name))).map((s: any) => ({ value: s.external_id, label: `${s.name} (${s.external_id})` }));
  return (
    <div className="space-y-3 text-sm">
      <p className="text-xs text-muted">"Set X lives in place Y" only proposes: nothing is placed until you apply it below.</p>
      <ul className="divide-y divide-line rounded border border-line" aria-label="Set rules">
        {(rules.data ?? []).map((r) => (
          <li key={r.set_id} className="flex items-center justify-between gap-3 px-3 py-1.5">
            <span>{r.set_name ?? r.set_id} <span className="text-muted">→ {r.path ?? "(place gone)"}</span></span>
            <Button size="sm" variant="ghost" aria-label={`Remove rule for ${r.set_name ?? r.set_id}`} onClick={() => del.mutate(r.set_id)}>Remove</Button>
          </li>))}
        {rules.data?.length === 0 && <li className="px-3 py-2 text-muted">No rules yet.</li>}
      </ul>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
        <Field label="Set"><Select aria-label="Rule set" value={setId} onChange={setSetId} options={setOptions} placeholder="Pick a set" /></Field>
        <Field label="Lives in"><Select aria-label="Rule place" value={place} onChange={setPlace} options={placeOptions(places)} placeholder="Pick a place" /></Field>
        <Button size="sm" disabled={!setId || !place || save.isPending} onClick={() => save.mutate()}>Save rule</Button>
      </div>
      {(save.error ?? del.error) != null && <p role="alert" className="text-danger">{errorText(save.error ?? del.error)}</p>}
    </div>);
}

function Proposals() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["places", "proposals"], queryFn: api.placeProposals });
  const apply = useMutation({ mutationFn: (keys?: string[]) => api.applyPlaceProposals(keys),
    onSuccess: () => { afterStackChange(qc); } });
  const items = q.data?.items ?? [];
  return (
    <div className="space-y-2 text-sm">
      <QueryError q={q} label="Proposals" />
      {q.data && items.length === 0 && <p className="text-muted">Nothing to propose: every card of a ruled set already has a place.</p>}
      {items.length > 0 && <>
        <div className="flex items-center justify-between gap-3">
          <span>{copies(q.data!.copies)} in {items.length} stack{items.length === 1 ? "" : "s"} have no place.</span>
          <Button size="sm" disabled={apply.isPending} onClick={() => apply.mutate(undefined)}>Place all</Button>
        </div>
        <Table>
          <THead><Th>Card</Th><Th num>No place</Th><Th>Proposed place</Th><Th><span className="sr-only">Apply</span></Th></THead>
          <tbody>{items.map((p) => (
            <Tr key={p.key}>
              <Td>{p.card?.name} <span className="text-muted">{p.card?.set?.name} #{p.card?.number}</span> {p.source === "deck" && <Badge>deck card</Badge>} {p.ownership === "own" && <Badge tone="accent">Own</Badge>}</Td>
              <Td num>{p.unplaced}</Td><Td>{p.path}</Td>
              <Td><Button size="sm" variant="secondary" aria-label={`Place ${p.card?.name}`} disabled={apply.isPending} onClick={() => apply.mutate([p.key])}>Place</Button></Td>
            </Tr>))}</tbody>
        </Table></>}
      {apply.isSuccess && <p role="status" className="text-ok">Placed {copies(apply.data.copies)}.</p>}
      {apply.error && <p role="alert" className="text-danger">{errorText(apply.error)}</p>}
    </div>);
}

/** "Where are they": the places tree with counts and value, cards per place, set rules and their proposals. */
export default function Places() {
  const [own, setOwn] = useState<OwnershipScope>("all");
  const [sel, setSel] = useState<string>(NONE);
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const [adding, setAdding] = useState(false);
  const w = useQuery({ queryKey: ["places", "where", own], queryFn: () => api.placesWhere(own) });
  const all = w.data?.places ?? [];
  const roots = useMemo(() => nest(all), [all]);
  const cur = all.find((p) => p.id === sel);
  const toggle = (id: string) => setCollapsed((c) => { const n = new Set(c); n.has(id) ? n.delete(id) : n.add(id); return n; });
  const sealedHint = w.data && w.data.totals.copies > 0;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">Places</h1>
        <OwnershipSwitch value={own} onChange={setOwn} />
      </div>
      <QueryError q={w} label="Places" />
      {w.isLoading && <Skeleton className="h-64 w-full" />}
      {w.data && <div className="grid gap-4 lg:grid-cols-[minmax(320px,2fr)_3fr]">
        <Card className="space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="font-medium">Where are they</h2>
            <Button size="sm" variant="secondary" onClick={() => setAdding(!adding)} aria-expanded={adding}>{adding ? "Cancel" : "Add place"}</Button>
          </div>
          {adding && <AddPlace parent={cur?.id ?? ""} onDone={() => setAdding(false)} />}
          <ul aria-label="Places tree">
            {roots.map((n) => <TreeRow key={n.id} n={n} depth={0} sel={sel} onSel={setSel} open={collapsed} toggle={toggle} />)}
            <li>
              <button type="button" className={cx("flex w-full items-center justify-between gap-3 rounded px-2 py-1 text-left text-sm", sel === NONE ? "bg-accent/15" : "hover:bg-surface-2")} onClick={() => setSel(NONE)} aria-current={sel === NONE}>
                <span className="font-medium">No place</span><Counts b={w.data.no_place} />
              </button>
            </li>
          </ul>
          {all.length === 0 && <p className="text-sm text-muted">No places yet. Add a box or binder, then select cards in the Collection and use "Move to place".</p>}
          {sealedHint && <p className="num text-xs text-muted">Total {copies(w.data.totals.copies)} · {money(w.data.totals.value)} (collection, sealed and deck cards).</p>}
        </Card>
        <Card className="space-y-3">
          <h2 className="font-medium">{cur ? cur.path : "No place"}</h2>
          {cur && <>
            <p className="text-xs text-muted">{cur.type}{cur.note ? ` · ${cur.note}` : ""} · here {copies(cur.direct.copies)}, with everything inside {copies(cur.total.copies)}.</p>
            <details><summary className="cursor-pointer text-sm text-accent">Edit this place</summary>
              <div className="pt-2"><EditPlace key={cur.id} n={cur} all={all} onGone={() => setSel(NONE)} /></div></details></>}
          <CardsHere key={sel} id={sel} own={own} />
        </Card>
      </div>}
      {w.data && <>
        <Section title="Set rules" collapsible defaultOpen={false}><Rules places={all} /></Section>
        <Section title="Proposed placements" collapsible defaultOpen={false}><Proposals /></Section>
      </>}
    </div>);
}
