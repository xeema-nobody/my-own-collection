// photos API (Step 20C): types and calls of this domain; composed into `api` by ../api.ts.
import { BASE, qs, req } from "./http";
import type { Photo, PhotoKind } from "./types";

export const photoUrl = (id: string, size: "full" | "thumb" = "full") => `${BASE}/api/photos/${id}?size=${size}`;

export const photosApi = {
  photosZipUrl: (id: string, copy?: number) => `${BASE}/api/collection/${id}/photos.zip${qs({ copy })}`,
  photos: (stackId: string) => req<Photo[]>(`/api/collection/${stackId}/photos`),
  uploadPhoto: (stackId: string, photo: Blob, kind: PhotoKind = "other", copy?: number) =>
    req<Photo>(`/api/collection/${stackId}/photos` + qs({ kind, copy }), { method: "POST", body: photo, headers: { "content-type": photo.type || "image/jpeg" } }),
  patchPhoto: (id: string, b: { kind?: PhotoKind; cover?: boolean; position?: number }) =>
    req<Photo>(`/api/photos/${id}`, { method: "PATCH", body: JSON.stringify(b) }),
  deletePhoto: (id: string) => req<void>(`/api/photos/${id}`, { method: "DELETE" }),
  photoStats: () => req<{ count: number; bytes: number }>("/api/photos/stats"),
};
