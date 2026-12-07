// HTTP core of the API client (Step 20C): base URL, the active game header, req / qs / post, ApiError.
// Single API client: all backend calls go through here.
// "" (set at build time for the phone page) = same origin; unset = the local API
export const BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? "http://localhost:8100";

// Game selector (Step 8f C): every request carries the active game. Set by GameProvider; "pokemon" until then.
let activeGame = "pokemon";
export const setApiGame = (g: string) => { activeGame = g; };
export const getApiGame = () => activeGame;

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

export async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(BASE + path, {
    ...init,
    headers: { "content-type": "application/json", "X-Moc-Game": activeGame, ...(init?.headers || {}) },
  });
  if (!r.ok) {
    const body = await r.json().catch(() => ({}));
    throw new ApiError(typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? r.statusText), r.status);
  }
  return r.status === 204 ? (undefined as T) : r.json();
}
export const qs = (p: Record<string, unknown>) => {
  const u = new URLSearchParams();
  Object.entries(p).forEach(([k, v]) => {
    if (Array.isArray(v)) v.forEach((x) => u.append(k, String(x)));
    else if (v !== undefined && v !== "" && v !== null) u.set(k, String(v));
  });
  const s = u.toString();
  return s ? "?" + s : "";
};
export const post = (b: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(b) });
