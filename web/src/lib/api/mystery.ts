// mystery API (Step 20C): types and calls of this domain; composed into `api` by ../api.ts.
import { post, qs, req } from "./http";
import type { Photo, PhotoKind } from "./types";

export type MysteryType = "booster" | "box";
export type MysteryState = "active" | "queued" | "listed" | "sold";
export type MysteryPickIn = { source: "collection" | "deck"; stack_id: string; quantity: number };
export type MysteryPickOut = MysteryPickIn & { card_id: string; name: string; unit_value: number };
export type MysteryProposal = { picks: MysteryPickOut[]; total: number; ratio: number; reached: boolean; seed: number; pool: number; pool_copies: number; ratio_min: number; ratio_max: number };
export type MysteryItem = { source: "collection" | "deck"; stack_id: string; card_id: string; name: string; kind: string; quantity: number; unit_value: number | null };
export type MysteryProduct = { id: string; type: MysteryType; price: number; currency: string; state: MysteryState; include_slabs: boolean; stack_id: string; card_id: string;
  title: string; description: string; category: string; condition: string; parcel: "small" | "medium" | "large"; url: string | null; items: MysteryItem[]; copies: number;
  contents_value: number; unpriced_items: number; ratio: number | null; photos: number; created_at: string; updated_at: string };
export type MysteryCandidate = { source: "collection" | "deck"; stack_id: string; card_id: string; name: string; free: number; unit_value: number };
export type MysterySettings = { ratio_min: number; ratio_max: number };

export const mysteryApi = {
  mysterySettings: () => req<MysterySettings>("/api/mystery/settings"),
  mysterySettingsPut: (b: MysterySettings) => req<MysterySettings>("/api/mystery/settings", { method: "PUT", body: JSON.stringify(b) }),
  mysteryPropose: (b: { type: MysteryType; price: number; include_slabs?: boolean; seed?: number; ratio_min?: number; ratio_max?: number }) =>
    req<MysteryProposal>("/api/mystery/propose", post(b)),
  mysteryList: () => req<MysteryProduct[]>("/api/mystery"),
  mysteryGet: (id: string) => req<MysteryProduct>(`/api/mystery/${id}`),
  mysteryCreate: (b: { type: MysteryType; price: number; include_slabs?: boolean; picks: MysteryPickIn[] }) => req<MysteryProduct>("/api/mystery", post(b)),
  mysteryPatch: (id: string, b: Partial<Pick<MysteryProduct, "title" | "description" | "price" | "category" | "parcel" | "condition" | "url">>) =>
    req<MysteryProduct>(`/api/mystery/${id}`, { method: "PATCH", body: JSON.stringify(b) }),
  mysteryRedraft: (id: string) => req<MysteryProduct>(`/api/mystery/${id}/redraft`, { method: "POST" }),
  mysteryCandidates: (id: string, q?: string) => req<MysteryCandidate[]>(`/api/mystery/${id}/candidates` + qs({ q })),
  mysteryAddItems: (id: string, picks: MysteryPickIn[]) => req<MysteryProduct>(`/api/mystery/${id}/items`, post({ picks })),
  mysteryRemoveItems: (id: string, picks: MysteryPickIn[]) => req<MysteryProduct>(`/api/mystery/${id}/items/remove`, post({ picks })),
  mysteryDissolve: (id: string) => req<{ dissolved: boolean; copies: number }>(`/api/mystery/${id}/dissolve`, { method: "POST" }),
  mysteryQueue: (id: string, republish = false) => req<{ id: string; mode: string }>(`/api/mystery/${id}/queue${republish ? "?republish=true" : ""}`, { method: "POST" }),
  mysteryPhotos: (id: string) => req<Photo[]>(`/api/mystery/${id}/photos`),
  uploadMysteryPhoto: (id: string, photo: Blob, kind: PhotoKind = "other") =>
    req<Photo>(`/api/mystery/${id}/photos` + qs({ kind }), { method: "POST", body: photo, headers: { "content-type": photo.type || "image/jpeg" } }),
};
