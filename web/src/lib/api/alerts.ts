// alerts API (Step 20C): types and calls of this domain; composed into `api` by ../api.ts.
import { post, qs, req } from "./http";

export type AlertRule = {
  id: string; description: string; scope: "stack" | "card" | "total" | "wish"; op: "above" | "below" | "up_pct" | "down_pct";
  threshold: number; days: number | null; kind: "any" | "sold" | "market"; include_estimated: boolean;
  enabled: boolean; triggered: boolean; last_value: number | null; last_pct: number | null; last_eval: string | null;
};
export type AlertEvent = {
  id: string; type: "alert" | "system" | "reprice" | "sold_comp" | "digest"; rule: string; card_id: string | null; name: string | null;
  /** Step 14C: one `digest` per game and day. `top` = the biggest gaps, `link` = where the detail is. */
  moved?: number; sold?: number; top?: { name: string | null; platform: string; pct: number }[]; link?: string;
  value?: number; prev?: number | null; pct?: number | null; price_kind?: string | null; thin?: boolean;
  estimated?: boolean; source?: string | null; fired_at: string; read: boolean;
};
export type AlertIn = {
  scope: string; item_id?: string; card_id?: string; wish_id?: string; op: string; threshold: number; days?: number;
  kind: string; include_estimated: boolean;
};

export const alertsApi = {
  alerts: () => req<AlertRule[]>("/api/alerts"),
  createAlert: (b: AlertIn) => req<AlertRule>("/api/alerts", post(b)),
  patchAlert: (id: string, b: Partial<Pick<AlertRule, "enabled" | "include_estimated" | "kind" | "threshold">>) =>
    req<AlertRule>(`/api/alerts/${id}`, { method: "PATCH", body: JSON.stringify(b) }),
  deleteAlert: (id: string) => req<void>(`/api/alerts/${id}`, { method: "DELETE" }),
  alertEvents: (unread = false) => req<AlertEvent[]>("/api/alerts/events" + qs({ unread: unread || undefined })),
  markAlertsRead: (ids?: string[]) => req<{ marked: number }>("/api/alerts/events/read", post({ ids })),
  alertUnread: () => req<{ count: number }>("/api/alerts/unread-count"),
  evaluateAlerts: () => req<{ fired: number; listings?: { price_moves: number; sold_comps: number } }>("/api/alerts/evaluate", { method: "POST" }),
};
