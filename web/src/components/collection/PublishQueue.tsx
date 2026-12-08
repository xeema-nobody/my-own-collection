import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, money, type PublishEntry } from "../../lib/api";
import { Button, Checkbox, Input, Skeleton } from "../ui";
import { afterListingChange } from "../../lib/invalidate";

export type QueueAct = "cancel" | "retry" | "release";
const STATE_LABEL: Record<string, string> = { confirmed: "Waiting", publishing: "Publishing", published: "Published", failed: "Failed", cancelled: "Cancelled", removed: "Removed" };

const VINTED_ITEM = /^https:\/\/www\.vinted\.nl\/items\/\d+/;

/** "Mark as published" for a failed row whose listing is live on Vinted: saves the pasted item url. Shared by Settings and the pack drawer. */
export function useMarkPublished() {
  const qc = useQueryClient();
  return useMutation({ mutationFn: ({ id, url }: { id: string; url: string }) => api.publishMarkPublished(id, url),
    onSuccess: () => { afterListingChange(qc); } });
}

export const REPUBLISH_STATE = "Republish confirmed: the old Vinted item is deleted, then published again (about a minute).";
export const REPUBLISH_FAILED_HINT = "Delete was clicked: the old item may be gone, check Vinted, then Retry (Retry detects it).";
export const REPUBLISH_DONE_HINT = "The old Vinted item was deleted first. Check your profile for the new one.";
/** "update" / "republish" suffix shown behind a queue row's title. */
export const modeSuffix = (m: string) => (m === "update" ? " · update" : m === "republish" ? " · republish" : "");
export const AFTER_UPLOAD_HINT = "Upload was clicked: probably live on Vinted. Check your profile, then Mark as published. Retry creates a second listing.";
/** A failed entry whose error starts with "after Upload:" (the extension had already clicked Upload). */
export const afterUpload = (q: { state: string; error?: string | null }) => q.state === "failed" && !!q.error?.startsWith("after Upload:");

/** Mark as published for one failed entry: asks for the Vinted item url, then saves it. Used by the Publication block of the stack drawer. */
export function MarkAsPublished({ id, busy, onMark, error }: { id: string; busy: boolean; onMark: (id: string, url: string) => void; error?: string | null }) {
  const [open, setOpen] = useState(false);
  const [url, setUrl] = useState("");
  if (!open) return <Button size="sm" variant="secondary" disabled={busy} onClick={() => setOpen(true)}>Mark as published</Button>;
  return (
    <span className="flex flex-wrap items-center gap-2">
      <Input aria-label="Vinted item url" placeholder="https://www.vinted.nl/items/123..." value={url} onChange={(e) => setUrl(e.target.value)} className="w-72" />
      <Button size="sm" disabled={busy || !VINTED_ITEM.test(url.trim())} onClick={() => { onMark(id, url.trim()); setOpen(false); }}>Save as published</Button>
      <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>Back</Button>
      {error && <span role="alert" className="text-xs text-danger">{error}</span>}
    </span>);
}

type Mark = { onMark: (id: string, url: string) => void; markError?: string | null };

/** One failed row's actions. Retry warns first (a failed run may have uploaded already); Mark as published takes the item url. */
function FailedActions({ q, busy, onAct, mark }: { q: PublishEntry; busy: boolean; onAct: (id: string, a: QueueAct) => void; mark?: Mark }) {
  const [mode, setMode] = useState<"retry" | "mark" | null>(null);
  const [url, setUrl] = useState("");
  const ok = VINTED_ITEM.test(url.trim());
  if (mode === "retry") return (
    <span role="alert" className="flex flex-wrap items-center gap-2 text-warn">
      Check Vinted first: Retry creates a second listing if this one is already live.
      <Button size="sm" variant="secondary" disabled={busy} onClick={() => { setMode(null); onAct(q.id, "retry"); }}>Retry anyway</Button>
      <Button size="sm" variant="ghost" onClick={() => setMode(null)}>Back</Button>
    </span>);
  if (mode === "mark") return (
    <span className="flex flex-wrap items-center gap-2">
      <Input aria-label="Vinted item url" placeholder="https://www.vinted.nl/items/123..." value={url} onChange={(e) => setUrl(e.target.value)} className="w-72" />
      <Button size="sm" disabled={busy || !ok} onClick={() => { mark!.onMark(q.id, url.trim()); setMode(null); }}>Save as published</Button>
      <Button size="sm" variant="ghost" onClick={() => setMode(null)}>Back</Button>
    </span>);
  return (
    <>
      {mark && <Button size="sm" variant="secondary" disabled={busy} onClick={() => setMode("mark")}>Mark as published</Button>}
      <Button size="sm" variant="secondary" disabled={busy} onClick={() => setMode("retry")}>Retry</Button>
    </>);
}

/** Publish queue (6e): what the Claude session will work, is working, or has finished. Confirming a row is the approval; Cancel withdraws it. */
export function QueueList({ entries, busy, onAct, mark, title = "Vinted publish queue" }: { entries: PublishEntry[]; busy: boolean; onAct: (id: string, a: QueueAct) => void; mark?: Mark; title?: string }) {
  // "Copy N" shows for a stack that has (or had) more than one copy in this list, so single copies stay uncluttered
  const copiesOf = (stack?: string | null) => new Set(entries.filter((e) => e.stack_id && e.stack_id === stack).map((e) => e.copy ?? 1));
  const label = (q: PublishEntry) => q.stack_id && q.copy && (q.copy > 1 || copiesOf(q.stack_id).size > 1) ? `Copy ${q.copy} · ` : "";
  return (
    <section aria-label="Publish queue" className="space-y-1 rounded-lg border border-line p-3">
      <h3 className="font-medium">{title}</h3>
      {mark?.markError && <p role="alert" className="text-xs text-danger">{mark.markError}</p>}
      {entries.slice(-30).reverse().map((q) => (
        <div key={q.id} className="flex flex-wrap items-center gap-2 text-xs">
          <span className="w-20 text-muted">{STATE_LABEL[q.state] ?? q.state}</span>
          <span className="min-w-0 flex-1 truncate">{label(q)}{q.payload.title} · {money(q.payload.price, q.payload.currency)}{modeSuffix(q.mode)}</span>
          {q.error && q.state === "failed" && <span className="min-w-0 max-w-full break-words text-danger">{q.error}</span>}{afterUpload(q) && <span className="w-full text-warn">{AFTER_UPLOAD_HINT}</span>}
          {q.state === "failed" && q.mode === "republish" && <span className="w-full text-warn">{REPUBLISH_FAILED_HINT}</span>}
          {q.state === "failed" && q.republished_from && <span className="w-full text-muted">{REPUBLISH_DONE_HINT}</span>}      {/* only a failed row: removed / cancelled keep the old error as history */}
          {q.url && q.state === "published" && <a className="text-accent underline" href={q.url} target="_blank" rel="noreferrer">item</a>}
          {q.state === "confirmed" && <Button size="sm" variant="secondary" disabled={busy} onClick={() => onAct(q.id, "cancel")}>Cancel</Button>}
          {q.state === "publishing" && <Button size="sm" variant="secondary" disabled={busy} onClick={() => onAct(q.id, "release")}>Release</Button>}
          {q.state === "failed" && <FailedActions q={q} busy={busy} onAct={onAct} mark={mark} />}
        </div>))}
    </section>);
}

/** Opens Vinted's create page in a new tab of this browser; the Vinted publisher extension sees the hash and works the queue there. */
export const VINTED_PUBLISH_URL = "https://www.vinted.nl/items/new#moc-publish";

/** Opens the Vinted publish tab (must run inside a click / its success callback). False when the browser blocked the window. */
export function startVintedRun(): boolean { return !!window.open(VINTED_PUBLISH_URL, "_blank"); }

export const AUTOSTART_KEY = "moc.publish.autostart";
export const AUTOSTART_BLOCKED = "Your browser blocked the Vinted tab: use Settings > Data > Publish waiting.";
/** "Start publishing right away" preference (localStorage, default on). */
export function useAutoStart(): [boolean, (v: boolean) => void] {
  const [on, setOn] = useState(() => { try { return localStorage.getItem(AUTOSTART_KEY) !== "0"; } catch { return true; } });
  return [on, (v) => { setOn(v); try { localStorage.setItem(AUTOSTART_KEY, v ? "1" : "0"); } catch { /* private mode */ } }];
}
/** Checkbox + dry-run hint shown next to the confirm / queue buttons. */
export function AutoStartToggle({ on, onChange }: { on: boolean; onChange: (v: boolean) => void }) {
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
      <Checkbox label="Start publishing right away" checked={on} onChange={(e) => onChange(e.target.checked)} />
      <span>The extension's Dry run option decides whether it really uploads.</span>
    </div>);
}

/** Settings > Data: every queue entry (all states), with Cancel / Release / Retry / Mark as published. The Claude session works "Waiting" ones one at a time. */
export default function PublishQueueView() {
  const qc = useQueryClient();
  const queue = useQuery({ queryKey: ["publish-queue", "all"], refetchInterval: 5000, refetchIntervalInBackground: false, queryFn: () => api.publishQueue() });
  const act = useMutation({ mutationFn: ({ id, a }: { id: string; a: QueueAct }) => api.publishAct(id, a),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["publish-queue"] }); qc.invalidateQueries({ queryKey: ["mystery"] }); } });
  const marked = useMarkPublished();
  if (queue.isLoading) return <Skeleton className="h-16 w-full" />;
  if (queue.error) return <p role="alert" className="text-sm text-danger">{String((queue.error as Error).message)}</p>;
  if (!queue.data?.length) return <p className="text-sm text-muted">Nothing queued. Confirm a stack with "Publish on Vinted" in the collection drawer.</p>;
  const waiting = queue.data.filter((q) => q.state === "confirmed").length;
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" disabled={!waiting} onClick={() => startVintedRun()}>Publish waiting{waiting ? ` (${waiting})` : ""}</Button>
        <span className="text-xs text-muted">Needs the Vinted publisher extension (extension/README.md). Its popup sets dry run.</span>
      </div>
      <QueueList entries={queue.data} busy={act.isPending || marked.isPending} onAct={(id, a) => act.mutate({ id, a })}
        mark={{ onMark: (id, url) => marked.mutate({ id, url }), markError: marked.error ? (marked.error as Error).message : null }} title="Queue" />
    </div>);
}
