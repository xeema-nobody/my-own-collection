import { useEffect, useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Badge, Button } from "./ui";

const when = (iso?: string | null) => iso?.slice(0, 16).replace("T", " ") ?? "";
const TONE = { ok: "ok", partial: "warn", error: "danger", running: "accent", interrupted: "warn" } as const;

/** Step 14A: the manual "Run daily update" (refresh, fetch, snapshot, alerts + digest). Quiet "due" hint, no popup. */
export default function DailyUpdate({ compact = false }: { compact?: boolean }) {
  const qc = useQueryClient();
  const st = useQuery({ queryKey: ["daily-update"], queryFn: api.dailyUpdateCurrent,
    refetchInterval: (q) => (q.state.data?.status === "running" ? 2000 : false) });
  const d = st.data;
  const running = d?.status === "running";
  const prev = useRef(false);
  useEffect(() => {   // a run we watched finishing: everything on screen may have changed
    if (prev.current && !running) qc.invalidateQueries();
    prev.current = running;
  }, [running]); // eslint-disable-line react-hooks/exhaustive-deps
  const run = useMutation({ mutationFn: api.dailyUpdate, onSuccess: () => qc.invalidateQueries({ queryKey: ["daily-update"] }) });
  const press = () => {
    if (d?.age_h != null && d.age_h < 24 && !window.confirm(`Already ran ${d.age_h < 1 ? "less than an hour" : `${Math.round(d.age_h)} h`} ago, run again?`)) return;
    run.mutate();
  };
  const phase = d?.stats?.phase;
  return (
    <div className={compact ? "flex flex-wrap items-center gap-3" : "space-y-2"}>
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="secondary" disabled={running || run.isPending} onClick={press}>{running ? `Updating${phase ? `: ${phase}` : ""}…` : "Run daily update"}</Button>
        <span className="text-xs text-muted" data-testid="daily-last">
          {!d?.status ? "Last run: never" : <>Last run: {when(d.finished_at ?? d.started_at)}{" "}
            <Badge tone={TONE[d.status] ?? "neutral"}>{d.status}</Badge></>}
          {d && d.due && !running && <span className="ml-2 text-warn">due</span>}
        </span>
      </div>
      {run.isError && <p role="alert" className="text-sm text-danger">{(run.error as Error).message}</p>}
      {!compact && d?.stats?.summary && <p className="text-xs text-muted">{d.stats.summary}</p>}
    </div>);
}
