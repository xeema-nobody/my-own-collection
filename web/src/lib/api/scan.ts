// scan API (Step 20C): types and calls of this domain; composed into `api` by ../api.ts.
import { post, qs, req } from "./http";
import type { Photo, PhotoKind } from "./types";

/** One card version offered by the phone scanner (`/api/scan/*`). Money = cents in the base currency. */
export type ScanCard = {
  id: string; name: string; number: string | null; printed_total: number | null; set: { id: string; name: string };
  year: number | null; rarity: string | null; image: string | null; variants: string[]; price: number | null; language: string;
  edition_note: string | null; owned_qty: number;
  signals?: string[]; match_label?: string | null;
  owned: { condition: string | null; language: string; variant: string | null; grading: unknown; quantity: number }[];
};
export type ScanRead = { number: string | null; printed_total: number | null; set_code: string | null; hp: number | null };
/** What the slab label read as. `grader_seen` false = the grader was guessed from the label layout (confirm it). `cert_sure` false = the cert has a length the grader does not print, so it was not looked up. */
export type ScanSlab = { grader: string | null; grade: number | null; cert: string | null; tier?: string | null; grader_seen?: boolean; cert_sure?: boolean; cert_alt?: string[] };
/** A grader's cert page as read by the server (`status` found | not_found | blocked | unavailable | link_only | invalid). */
export type CertInfo = { grader: string; cert: string; status: string; url: string | null; name?: string | null; number?: string | null;
  printed_total?: number | null; set_name?: string | null; year?: number | null; language?: string | null; variant?: string | null;
  grade?: number | null; tier?: string | null; detail?: string | null };
export type JaSuggest = { id: string; name: string; total: number | null; printed_total: number | null; imported: number; reason: string };
export type JaImportStatus = { state: "idle" | "running" | "done" | "partial" | "error"; set: string | null; done: number; expected: number | null; failed: string[] };
export type ScanCert = { cert: CertInfo; cards: ScanCard[]; how_exact: "exact" | "likely" | "possible" | "none"; needs_confirm: boolean; cached: boolean; report_url: string | null; warnings?: { code: string; text: string }[] };
export type ScanIdentify = { text: string; confidence: "high" | "medium" | "low" | "none"; names: string[]; total: number; cards: ScanCard[]; read?: ScanRead | null; exact?: boolean; slab?: ScanSlab | null; detected?: boolean; cert?: ScanCert | null };
export type ScanSearch = { total: number; page: number; cards: ScanCard[] };
export type ScanAdded = { label: string; stack: { id: string; quantity: number; type_conflict?: boolean; duplicate?: boolean }; event: ScanEvent };
export type ScanEvent = { id: string; at: string; kind?: "add" | "undo"; card_id: string; label: string; quantity_added: number; quantity_after: number; type_conflict: boolean;
  condition?: string | null; language?: string | null; grading?: unknown; session_id?: string | null; undoes?: string | null };
export type ScanSession = { id: string; created_at: string; mode: "raw" | "slab" | "deck" };
export type ScanUndone = { label: string; quantity: number; deleted: boolean; event_id: string };
export type ScanStatus = { enabled: boolean; url: string | null; login: string | null };

export const scanApi = {
  scanMe: () => req<{ ok: boolean }>("/api/scan/me"),
  scanIdentify: (photo: Blob, slab = false) =>
    req<ScanIdentify>("/api/scan/identify" + qs({ slab: slab ? 1 : undefined }), { method: "POST", body: photo, headers: { "content-type": photo.type || "image/jpeg" } }),
  scanCert: (grader: string, cert: string, opts: { refresh?: boolean; grade?: number | null; tier?: string | null } = {}) =>
    req<ScanCert>("/api/scan/cert" + qs({ grader, cert, refresh: opts.refresh ? 1 : undefined, grade: opts.grade ?? undefined, tier: opts.tier ?? undefined })),
  scanSearch: (q: string, page = 1) => req<ScanSearch>("/api/scan/search" + qs({ q, page })),
  scanAdd: (b: unknown, sessionId?: string | null) => req<ScanAdded>("/api/scan/add" + qs({ session_id: sessionId }), post(b)),
  jaSuggest: (p: { code?: string | null; total?: number | null; set_name?: string | null; q?: string }) =>
    req<{ sets: JaSuggest[] }>("/api/scan/ja/suggest" + qs({ code: p.code || undefined, total: p.total || undefined, set_name: p.set_name || undefined, q: p.q || undefined })),
  jaImport: (set: string) => req<{ started: boolean; set: string }>("/api/scan/ja/import" + qs({ set }), { method: "POST" }),
  jaImportStatus: () => req<JaImportStatus>("/api/scan/ja/import"),
  scanLookup: (number: string, set?: string) => req<ScanIdentify>("/api/scan/lookup" + qs({ number, set: set || undefined })),
  scanPhoto: (stackId: string, photo: Blob, kind: PhotoKind = "other") =>
    req<Photo>("/api/scan/photo" + qs({ stack_id: stackId, kind }), { method: "POST", body: photo, headers: { "content-type": photo.type || "image/jpeg" } }),
  scanUndo: (eventId: string) => req<ScanUndone>("/api/scan/undo", post({ event_id: eventId })),
  scanAddDeck: (b: { card_id: string; variant: string | null; language: string; quantity: number; ownership?: "own" | "selling" }, sessionId?: string | null) =>
    req<ScanAdded>("/api/scan/add-deck" + qs({ session_id: sessionId }), post(b)),
  scanGames: () => req<{ games: { id: string; label: string; slabs: boolean }[] }>("/api/scan/games"),
  scanSession: () => req<{ session: ScanSession | null }>("/api/scan/session"),
  scanStartSession: (mode: "raw" | "slab" | "deck" = "raw") => req<ScanSession>("/api/scan/sessions", post({ mode })),
  scanCloseSession: (id: string) => req<void>(`/api/scan/sessions/${id}`, { method: "DELETE" }),
  scanStatus: () => req<ScanStatus>("/api/scan/status"),
  scanEvents: (after?: string | null, sessionId?: string | null) => req<{ events: ScanEvent[]; latest: string | null }>("/api/scan/events" + qs({ after, session_id: sessionId })),
};
