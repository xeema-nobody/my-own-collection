import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { errorText } from "./QueryState";
import { Badge, Button, SegmentedControl } from "./ui";

const TONE = { ok: "ok", partial: "warn", error: "danger", running: "accent", interrupted: "warn", cancelled: "neutral" } as const;

/** Step 15C / 15E: manual "Fetch population" (official pop reports, never scheduled). Fetcher graders (CGC) run in the host
 *  fetcher; extension graders (PSA) open the report in a new tab of your own Chrome, where the extension reads it. */
export default function PopFetch({ pickedSets }: { pickedSets: string[] }) {
  const qc = useQueryClient();
  const graders = useQuery({ queryKey: ["pop-graders"], queryFn: api.popGraders });
  const st = useQuery({ queryKey: ["pop-fetch"], queryFn: api.popFetchCurrent,
    refetchInterval: (q) => (q.state.data?.status === "running" ? 2000 : false) });
  const list = graders.data ?? [];
  const [grader, setGrader] = useState("");
  const [scope, setScope] = useState<"owned" | "sets">("owned");
  const g = grader || list[0]?.grader || "";
  const d = st.data;
  const running = d?.status === "running";
  const prev = useRef(false);
  useEffect(() => {
    if (prev.current && !running) qc.invalidateQueries();
    prev.current = running;
  }, [running]); // eslint-disable-line react-hooks/exhaustive-deps
  const via = list.find((x) => x.grader === g)?.via;
  const run = useMutation({ mutationFn: () => api.popFetch({ grader: g, scope, set_ids: scope === "sets" ? pickedSets : [] }),
    onSuccess: (r) => {
      if (r.open_url) window.open(r.open_url, "_blank");   // the extension takes the queue from this tab
      qc.invalidateQueries({ queryKey: ["pop-fetch"] });
    } });
  const control = useMutation({ mutationFn: api.popFetchControl, onSuccess: () => qc.invalidateQueries({ queryKey: ["pop-fetch"] }) });
  const confirm = useMutation({ mutationFn: api.popSetConfirm });
  const s = d?.stats;
  return (
    <div className="space-y-3" data-testid="pop-fetch">
      <p className="text-sm text-muted">The graders' own population reports replace the PriceCharting estimate (marked ~) for the cards they match.
        Manual only, the census changes monthly. "10" is the plain 10; Pristine / Black Label show in the tooltip.</p>
      {list.length > 1 && <SegmentedControl label="Grader" value={g} onChange={setGrader} options={list.map((x) => ({ value: x.grader, label: x.label }))} />}
      <SegmentedControl label="Scope" value={scope} onChange={setScope} options={[
        { value: "owned", label: "Sets of my cards" }, { value: "sets", label: `Selected sets (${pickedSets.length})` }]} />
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="secondary" disabled={!g || running || run.isPending || (scope === "sets" && !pickedSets.length)} onClick={() => run.mutate()}>
          {running ? `Fetching ${s?.grader ?? g} population…` : `Fetch ${g || ""} population`}</Button>
        {!running && via === "extension" && <span className="text-xs text-muted">opens {g} in a new tab of your Chrome (extension v0.3+, signed in to {g})</span>}
        {running && <>
          {s?.via !== "extension" && <Button variant="ghost" onClick={() => control.mutate(d?.control === "pause" ? "resume" : "pause")}>{d?.control === "pause" ? "Resume" : "Pause"}</Button>}
          <Button variant="ghost" onClick={() => control.mutate("cancel")}>Stop</Button></>}
        {d?.status && <Badge tone={TONE[d.status] ?? "neutral"}>{d.status}</Badge>}
        {running && s && <span className="text-xs text-muted">{s.sets_done} / {s.sets_total} sets{s.current ? `: ${s.current}` : ""}{s.queue ? `, ${s.queue.waiting ?? 0} pages waiting` : ""}</span>}
      </div>
      {run.isError && <p role="alert" className="text-sm text-danger">{errorText(run.error)}</p>}
      {d?.error && <p role="alert" className="text-sm text-danger">{d.error}</p>}
      {!running && s?.summary && <p className="text-xs text-muted" data-testid="pop-summary">{s.summary}</p>}
      {!running && !!s?.errors?.length && <ul className="text-xs text-danger">{s.errors.map((e) => <li key={e}>{e}</li>)}</ul>}
      {!running && !!s?.needs_confirm?.length && (
        <div className="space-y-2" data-testid="pop-confirm">
          <p className="text-sm">Pick the {s.grader} page for these sets (asked once, then remembered):</p>
          {s.needs_confirm.map((n) => (
            <div key={n.set_id} className="text-sm">
              <span className="font-medium">{n.name}</span>
              {n.candidates.length ? n.candidates.map((c) => (
                <Button key={c.url} variant="ghost" onClick={() => confirm.mutate({ grader: s.grader, set_id: n.set_id, url: c.url })}>{c.name}</Button>))
                : <span className="ml-2 text-muted">no page found, nothing guessed</span>}
            </div>))}
          {confirm.isSuccess && <p className="text-xs text-ok">Saved. Run the fetch again.</p>}
          {confirm.isError && <p role="alert" className="text-sm text-danger">{errorText(confirm.error)}</p>}
        </div>)}
      {!running && !!s?.unmatched?.length && (
        <details className="text-xs text-muted"><summary>{s.unmatched_n} cards not matched</summary>
          <ul>{s.unmatched.map((u) => <li key={u.id}>{u.set} #{u.number} {u.name}: {u.reason}</li>)}</ul></details>)}
    </div>);
}
