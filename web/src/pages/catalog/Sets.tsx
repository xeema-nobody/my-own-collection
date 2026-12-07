import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, type CompletionCard, type CompletionSet } from "../../lib/api";
import { QueryError } from "../../components/QueryState";
import { useGame } from "../../lib/game";
import { Badge, Button, Card, Checkbox, EmptyState, Input, SegmentedControl, Skeleton, Table, THead, Td, Th, Tr } from "../../components/ui";

const pct = (a: number, b: number) => (b > 0 ? Math.round((a / b) * 100) : 0);

function Bar({ label, owned, total }: { label: string; owned: number; total: number }) {
  if (total === 0) return <span className="text-xs text-muted">{label} —</span>;
  return (
    <div className="min-w-32" aria-label={`${label} ${owned} of ${total}`}>
      <div className="flex justify-between text-xs"><span className="text-muted">{label}</span><span className="num">{owned}/{total}</span></div>
      <div className="h-1.5 rounded bg-surface-2"><div className="h-1.5 rounded bg-accent" style={{ width: `${pct(owned, total)}%` }} /></div>
    </div>);
}

function Where({ c }: { c: CompletionCard }) {
  if (!c.owned) return null;
  return <span className="text-xs text-muted">{c.where.map((w, n) => <span key={n} className="mr-2">
    {w.grader ? `${w.grader} ${w.grade ?? ""} ` : ""}{w.source === "deck" ? "deck card " : ""}
    {w.places.length ? w.places.map((p) => <Badge key={p.place_id} title={p.path}>{p.path.split(" / ").pop()}</Badge>) : "no place"}
  </span>)}</span>;
}

function Detail({ set, language, onBack }: { set: CompletionSet; language: string; onBack: () => void }) {
  const [scope, setScope] = useState("all");
  const [show, setShow] = useState("missing");
  const q = useQuery({ queryKey: ["completion", "set", set.set_id, scope, show, language], queryFn: () => api.completionSet(set.set_id, { scope, show, language }) });
  const d = q.data;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="ghost" size="sm" onClick={onBack}>← All sets</Button>
        <h2 className="text-lg font-semibold">{set.name}</h2>
        {set.official_total != null && <span className="text-sm text-muted">official total {set.official_total}</span>}
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <SegmentedControl label="Cards in set" value={scope} onChange={setScope} options={[{ value: "all", label: "All" }, { value: "base", label: "Base" }, { value: "secret", label: "Secret" }]} />
        <SegmentedControl label="Show" value={show} onChange={setShow} options={[{ value: "missing", label: "Missing" }, { value: "owned", label: "Owned" }, { value: "all", label: "All" }]} />
        {d && <span className="num text-sm">{d.owned} of {d.total} owned ({pct(d.owned, d.total)}%)</span>}
      </div>
      <QueryError q={q} label="Set" />
      {q.isLoading && <Skeleton className="h-48 w-full" />}
      {d && d.cards.length === 0 && <EmptyState title="Nothing to show">{show === "missing" ? "Nothing missing here." : "No cards match."}</EmptyState>}
      {d && d.cards.length > 0 && <Table>
        <THead><Th className="w-12"><span className="sr-only">Image</span></Th><Th>#</Th><Th>Card</Th><Th>Type</Th><Th>Own</Th></THead>
        <tbody>{d.cards.map((c) => (
          <Tr key={c.id}>
            <Td>{c.images?.small && <img src={c.images.small} alt="" loading="lazy" className={`h-12 rounded-sm ${c.owned ? "" : "opacity-40"}`} />}</Td>
            <Td className="num">{c.number}</Td>
            <Td><Link className="font-medium hover:underline" to={`/cards/${encodeURIComponent(c.id)}`}>{c.name}</Link> <span className="text-xs text-muted">{c.rarity}</span></Td>
            <Td>{c.kind === "secret" ? <Badge>secret</Badge> : <span className="text-xs text-muted">base</span>}</Td>
            <Td>{c.owned ? <><Badge tone="accent">Own ×{c.copies}</Badge> <Where c={c} /></> : <span className="text-xs text-muted">missing</span>}</Td>
          </Tr>))}</tbody>
      </Table>}
    </div>);
}

export default function Sets() {
  const { game } = useGame();
  const [language, setLanguage] = useState("en");
  const [started, setStarted] = useState(true);
  const [find, setFind] = useState("");
  const [sel, setSel] = useState<CompletionSet | null>(null);
  const list = useQuery({ queryKey: ["completion", "sets", language], queryFn: () => api.completionSets(language) });
  const rows = (list.data ?? []).filter((s) => (!started || s.copies > 0) && (!find || `${s.name} ${s.set_id}`.toLowerCase().includes(find.toLowerCase())));
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div><h1 className="text-xl font-semibold">Sets</h1>
          <p className="text-sm text-muted">What of each set is in your own collection (any copy, any grader / grade). Selling copies do not count.</p></div>
        {game === "pokemon" && <SegmentedControl label="Language" value={language} onChange={(v) => { setLanguage(v); setSel(null); }} options={[{ value: "en", label: "English" }, { value: "ja", label: "Japanese" }]} />}
      </div>
      <QueryError q={list} label="Sets" />
      {sel ? <Detail set={sel} language={language} onBack={() => setSel(null)} /> : <>
        <div className="flex flex-wrap items-center gap-3">
          <div className="w-56"><Input aria-label="Find set" placeholder="Find set" value={find} onChange={(e) => setFind(e.target.value)} /></div>
          <Checkbox label="Only sets I own cards from" checked={started} onChange={(e) => setStarted(e.target.checked)} />
        </div>
        {list.isLoading && <Skeleton className="h-64 w-full" />}
        {list.data && rows.length === 0 && <EmptyState title="No sets">{started ? "No own cards yet: move cards to Own, or untick the filter to browse every set." : "No sets match."}</EmptyState>}
        {rows.length > 0 && <Card className="p-0"><Table>
          <THead><Th>Set</Th><Th>Base</Th><Th>Secret / special</Th><Th num>Copies</Th></THead>
          <tbody>{rows.map((s) => (
            <Tr key={s.set_id} className="cursor-pointer hover:bg-surface-2" onClick={() => setSel(s)}>
              <Td><button type="button" className="font-medium hover:underline" onClick={() => setSel(s)}>{s.name}</button> <span className="text-xs text-muted">{s.set_id}</span></Td>
              <Td><Bar label="Base" owned={s.base_owned} total={s.base_total} /></Td>
              <Td><Bar label="Secret" owned={s.secret_owned} total={s.secret_total} /></Td>
              <Td num>{s.copies}</Td>
            </Tr>))}</tbody>
        </Table></Card>}
      </>}
    </div>);
}
