// places API (Step 20C): types and calls of this domain; composed into `api` by ../api.ts.
import { post, qs, req } from "./http";

// ---- storage places (Step 10B) ----
export type PlaceType = "box" | "binder" | "ETB" | "folder" | "slab case" | "other";
export const PLACE_TYPES: PlaceType[] = ["box", "binder", "ETB", "folder", "slab case", "other"];
export type Place = { id: string; name: string; type: PlaceType; parent_id: string | null; note: string | null; path: string; depth: number };
export type PlaceBucket = { copies: number; stacks: number; value: number; unpriced: number };
export type PlaceNode = Place & { direct: PlaceBucket; total: PlaceBucket };
export type PlacesWhere = { ownership: string; places: PlaceNode[]; no_place: PlaceBucket; totals: { copies: number; value: number; unpriced: number } };
export type PlaceCardRow = { source: "collection" | "deck"; id: string; quantity: number; here: number; ownership: "own" | "selling"; value: number | null;
  places: { place_id: string; path: string; quantity: number }[]; card: any };
export type PlaceCards = { place_id: string; total: number; copies: number; value: number; unpriced: number; items: PlaceCardRow[] };
export type PlaceRule = { set_id: string; set_name: string | null; place_id: string; path: string | null };
export type PlaceProposal = { key: string; source: "collection" | "deck"; id: string; unplaced: number; place_id: string; path: string; ownership: string; card: any };
export type PlaceMoveResult = { place_id: string | null; moved: number; failed: number; copies: number; results: { id: string; ok: boolean; moved?: number; error?: string }[] };
export type PlacesSummary = { places: number; no_place: PlaceBucket; totals: { copies: number; value: number; unpriced: number }; top: { id: string; path: string; copies: number; value: number; unpriced: number }[] };

export const placesApi = {
  places: () => req<Place[]>("/api/places"),
  createPlace: (b: { name: string; type: PlaceType; parent_id: string | null; note?: string | null }) => req<Place>("/api/places", post(b)),
  patchPlace: (id: string, b: Partial<{ name: string; type: PlaceType; parent_id: string | null; note: string | null }>) =>
    req<Place>(`/api/places/${id}`, { method: "PATCH", body: JSON.stringify(b) }),
  deletePlace: (id: string, clear = false) => req<{ deleted: boolean; unplaced: number }>(`/api/places/${id}` + qs({ clear: clear || undefined }), { method: "DELETE" }),
  moveToPlace: (source: "collection" | "deck", moves: { id: string; quantity?: number; from_place?: string }[], place_id: string | null) =>
    req<PlaceMoveResult>("/api/places/move", post({ source, moves, place_id })),
  placesWhere: (ownership: string) => req<PlacesWhere>("/api/places/where" + qs({ ownership })),
  placesSummary: (ownership = "all") => req<PlacesSummary>("/api/dashboard/places" + qs({ ownership })),
  placeCards: (id: string, p: { ownership?: string; recursive?: boolean; source?: string } = {}) => req<PlaceCards>(`/api/places/${id}/cards` + qs(p)),
  placeRules: () => req<PlaceRule[]>("/api/places/rules"),
  setPlaceRule: (set_id: string, place_id: string) => req<PlaceRule>("/api/places/rules", { method: "PUT", body: JSON.stringify({ set_id, place_id }) }),
  deletePlaceRule: (set_id: string) => req<{ deleted: boolean }>(`/api/places/rules/${encodeURIComponent(set_id)}`, { method: "DELETE" }),
  placeProposals: () => req<{ total: number; copies: number; items: PlaceProposal[] }>("/api/places/proposals"),
  applyPlaceProposals: (keys?: string[]) => req<{ stacks: number; copies: number }>("/api/places/proposals/apply", post({ keys: keys ?? null })),
};
