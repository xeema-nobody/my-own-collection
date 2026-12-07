// admin API (Step 20C): types and calls of this domain; composed into `api` by ../api.ts.
import { req } from "./http";

export type FetcherStatus = { up: boolean; browser?: string; sites?: Record<string, string>; last_error?: string | null; detail?: string };
/** Step 14A: latest `daily_update` job fields (absent before the first run) + age / due. */
export type DailyUpdateState = {
  id?: string; status?: "running" | "ok" | "partial" | "error" | "interrupted"; started_at?: string; finished_at?: string | null;
  stats?: { phase: string | null; summary: string | null; phases: { name: string; status: string; detail: string }[] };
  last_success: string | null; age_h: number | null; due: boolean;
};
/** Step 15C: `pop_fetch` job (fields absent before the first run). */
export type PopFetchState = {
  id?: string; status?: "running" | "ok" | "partial" | "error" | "interrupted" | "cancelled"; started_at?: string; finished_at?: string | null;
  error?: string | null; control?: string | null;
  stats?: { grader: string; sets_total: number; sets_done: number; current: string | null; cards_updated: number; unmatched_n: number;
    unmatched: { set: string; id: string; name: string | null; number: string | null; reason: string }[];
    needs_confirm: { set_id: string; name: string; candidates: { name: string; url: string }[] }[]; errors: string[]; summary: string | null;
    /** extension route: pages waiting / done in the queue */ via?: "extension"; queue?: Record<string, number> };
} | null;
export type PopGrader = { grader: string; via: "fetcher" | "extension"; label: string };

export const FETCHER_START_CMD = "cd fetcher && .venv/bin/python -m fetcher";
/** Scraped price sources (fetched on demand through the host fetcher). Mirrors `SCRAPED` in app/providers/price. */
export const SCRAPED_SOURCES = ["pricecharting", "cardmarket_web", "altxyz"] as const;

export const adminApi = {
  fetcherStatus: () => req<FetcherStatus>("/api/admin/fetcher-status"),
  jobs: () => req<any[]>("/api/admin/jobs"),
  status: () => req<any>("/api/admin/status"),
  dailyUpdate: () => req<{ started: boolean }>("/api/admin/daily-update", { method: "POST" }),
  popGraders: () => req<PopGrader[]>("/api/admin/pop-graders"),
  popFetch: (b: { grader: string; scope: "owned" | "sets"; set_ids?: string[] }) =>
    req<{ started: boolean; open_url?: string | null; items?: number }>("/api/admin/pop-fetch", { method: "POST", body: JSON.stringify(b) }),
  popFetchCurrent: () => req<PopFetchState>("/api/admin/pop-fetch/current"),
  popFetchControl: (action: "pause" | "resume" | "cancel") =>
    req<{ ok: boolean }>("/api/admin/pop-fetch/control", { method: "POST", body: JSON.stringify({ action }) }),
  popSetConfirm: (b: { grader: string; set_id: string; url: string }) =>
    req<{ url: string; confirmed: boolean }>("/api/admin/pop-sets", { method: "POST", body: JSON.stringify(b) }),
  dailyUpdateCurrent: () => req<DailyUpdateState>("/api/admin/daily-update/current"),
  snapshot: () => req<any>("/api/admin/snapshot", { method: "POST" }),
};
