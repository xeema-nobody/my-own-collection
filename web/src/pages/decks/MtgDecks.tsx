import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, money } from "../../lib/api";
import { QueryError } from "../../components/QueryState";
import MtgDeckEditor from "../../components/mtg/MtgDeckEditor";
import MtgPropose from "../../components/mtg/MtgPropose";
import { Badge, Button, EmptyState, Input, Skeleton, Table, THead, Td, Th, Tr } from "../../components/ui";

/** Commander decks built from the Deck cards inventory (cards are reserved to a deck, never moved). Rules: docs/mtg-deck-rules.md. */
export default function MtgDecks() {
  const { id } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [propose, setPropose] = useState(false);
  const list = useQuery({ queryKey: ["mtg-decks", "list"], queryFn: api.mtgDecks });
  const create = useMutation({ mutationFn: () => api.mtgDeckCreate({ name: name.trim() }),
    onSuccess: (d) => { setName(""); qc.invalidateQueries({ queryKey: ["mtg-decks"] }); nav(`/decks/${d.id}`); } });
  if (id) return (
    <div className="space-y-4">
      <div className="flex items-center gap-3"><Link to="/decks" className="text-sm text-accent">← Decks</Link><h1 className="text-xl font-semibold">Commander deck</h1></div>
      <MtgDeckEditor id={id} onDissolved={() => nav("/decks")} />
    </div>);
  const items = list.data ?? [];
  return (
    <div className="space-y-4">
      <div><h1 className="text-xl font-semibold">Decks</h1>
        <p className="text-sm text-muted">Commander decks (100 cards, singleton) built from your Deck cards. Cards stay in the inventory, reserved to the deck.</p></div>
      <form className="flex max-w-md items-end gap-2" onSubmit={(e) => { e.preventDefault(); if (name.trim()) create.mutate(); }}>
        <div className="flex-1"><Input aria-label="New deck name" placeholder="New deck name" value={name} onChange={(e) => setName(e.target.value)} /></div>
        <Button type="submit" disabled={!name.trim() || create.isPending}>Create deck</Button>
        <Button type="button" variant="secondary" onClick={() => setPropose((v) => !v)}>{propose ? "Close proposals" : "Propose decks"}</Button>
      </form>
      {propose && <MtgPropose onAccepted={(id) => nav(`/decks/${id}`)} />}
      {create.error && <p role="alert" className="text-sm text-danger">{(create.error as Error).message}</p>}
      <QueryError q={list} label="Decks" />
      {list.isLoading && <Skeleton className="h-40 w-full" />}
      {list.data && items.length === 0 && <EmptyState title="No decks">Create one, or propose a deck from a commander you own.</EmptyState>}
      {items.length > 0 && <Table>
        <THead><Th>Deck</Th><Th>Commander</Th><Th>Power</Th><Th num>Cards</Th><Th num>Value</Th><Th>Status</Th></THead>
        <tbody>{items.map((d) => (
          <Tr key={d.id} className="hover:bg-surface-2">
            <Td><Link to={`/decks/${d.id}`} className="font-medium text-accent">{d.name}</Link></Td>
            <Td>{d.commanders.map((c) => c.name.split(" // ")[0]).join(" + ") || <span className="text-muted">none</span>}<div className="text-xs text-muted">{d.identity.join("") || ""}</div></Td>
            <Td>{d.power}</Td><Td num>{d.total} / 100</Td>
            <Td num>{d.estimate.value == null ? <span className="text-muted">no price</span> : money(d.estimate.value)}</Td>
            <Td><Badge tone={d.ready ? "ok" : "neutral"}>{d.ready ? "Ready" : "Not ready"}</Badge><div className="max-w-xs truncate text-xs text-muted">{d.verdict}</div></Td>
          </Tr>))}</tbody>
      </Table>}
    </div>);
}
