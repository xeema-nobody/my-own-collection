import { useMutation, useQuery, useQueryClient, type UseQueryResult } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { errorText } from "../../components/QueryState";
import { Badge, Button, Section } from "../../components/ui";

const SCOPES = [["deck", "Deck cards"], ["collection", "Collection"], ["all", "All cards"]] as const;

/** Deck-builder data (evolution link, attacks, abilities, trainer text) for cards we hold: a re-import cannot fill it. */
export default function DeckData({ jobs }: { jobs: UseQueryResult<any[]> }) {
  const qc = useQueryClient();
  const running = !!jobs.data?.find((j: any) => j.type === "catalog_enrich" && j.status === "running");
  const st = useQuery({ queryKey: ["deck-data"], queryFn: api.catalogEnrichStatus, refetchInterval: () => (running ? 4000 : false) });
  const run = useMutation({ mutationFn: api.runCatalogEnrich, onSettled: () => { qc.invalidateQueries({ queryKey: ["jobs"] }); qc.invalidateQueries({ queryKey: ["deck-data"] }); } });
  const err = st.error || run.error;

  return (
    <Section title="Deck data" id="settings-deck-data">
      <div className="flex flex-wrap items-center gap-2">
        {SCOPES.map(([scope, label]) => {
          const n = st.data?.missing?.[scope] ?? 0;
          return (
            <div key={scope} className="flex items-center gap-2">
              {st.data?.missing && (n ? <Badge tone="warn">{label}: {n} missing</Badge> : <Badge tone="ok">{label}: complete</Badge>)}
              <Button variant={scope === "deck" ? "primary" : "secondary"} disabled={running || run.isPending || !n} onClick={() => run.mutate(scope)}>
                {running ? "Fetching…" : `Fetch for ${label.toLowerCase()}`}
              </Button>
            </div>);
        })}
      </div>
      <p className="mt-2 text-xs text-muted">Fetches evolution lines, attacks, abilities and trainer text from TCGdex, one request per card, and stores only those fields (never prices). Safe to re-run; it resumes where it stopped.</p>
      {err && <p className="mt-3 text-sm text-danger">{errorText(err)}</p>}
    </Section>);
}
