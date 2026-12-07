import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Star, Trash2, Upload } from "lucide-react";
import { api, photoUrl, type Photo, type PhotoKind } from "../../lib/api";
import { Button, Select } from "../ui";
import { StackSection } from "../stack/StackSection";

const KINDS: { value: PhotoKind; label: string }[] = [
  { value: "front", label: "Front" }, { value: "back", label: "Back" }, { value: "corner", label: "Corner" }, { value: "surface", label: "Surface" },
  { value: "slab_front", label: "Slab front" }, { value: "slab_back", label: "Slab back" }, { value: "other", label: "Other" }];
const kindLabel = (k: PhotoKind) => KINDS.find((x) => x.value === k)?.label ?? k;

/** Photos of one stack (kept compressed in the database, used for listings). Cover = first shown.
 *  A stack with several copies keeps each copy's photos apart ("Copy 1", "Copy 2"...); uploads go to the chosen copy. */
export default function PhotosPanel({ id, graded, listing, mystery, quantity = 1 }: { id: string; graded?: boolean; listing?: boolean; mystery?: boolean; quantity?: number }) {
  const qc = useQueryClient();
  const file = useRef<HTMLInputElement>(null);
  const [kind, setKind] = useState<PhotoKind>(graded ? "slab_front" : "front");
  const [copy, setCopy] = useState(1);
  const list = useQuery({ queryKey: ["photos", id], queryFn: () => (listing ? api.listingPhotos(id) : mystery ? api.mysteryPhotos(id) : api.photos(id)) });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["photos", id] }); qc.invalidateQueries({ queryKey: ["collection"] }); qc.invalidateQueries({ queryKey: ["deck-listings"] }); qc.invalidateQueries({ queryKey: ["mystery"] }); qc.invalidateQueries({ queryKey: ["photos", "stats"] }); };
  const upload = useMutation({
    mutationFn: async (files: File[]) => { for (const f of files) await (listing ? api.uploadListingPhoto(id, f, kind) : mystery ? api.uploadMysteryPhoto(id, f, kind) : api.uploadPhoto(id, f, kind, copy)); },
    onSettled: refresh,
  });
  const patch = useMutation({ mutationFn: ({ pid, b }: { pid: string; b: Parameters<typeof api.patchPhoto>[1] }) => api.patchPhoto(pid, b), onSettled: refresh });
  const del = useMutation({ mutationFn: (pid: string) => api.deletePhoto(pid), onSettled: refresh });
  const photos = Array.isArray(list.data) ? list.data : [];
  const nCopies = listing || mystery ? 1 : Math.max(quantity, ...photos.map((p) => p.copy ?? 1));
  const copies = Array.from({ length: nCopies }, (_, k) => k + 1);
  const multi = nCopies > 1;
  const err = (upload.error ?? patch.error ?? del.error) as Error | null;
  return (
    <StackSection label="Photos" gap={2} small={false}>
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">Photos{photos.length ? ` (${photos.length})` : ""}</h3>
        <div className="flex items-center gap-2">
          {multi && <div className="w-28"><Select aria-label="Photos for copy" value={String(Math.min(copy, nCopies))} onChange={(v) => setCopy(Number(v))} options={copies.map((c) => ({ value: String(c), label: `Copy ${c}` }))} /></div>}
          <div className="w-32"><Select aria-label="Photo kind" value={kind} onChange={(v) => setKind(v as PhotoKind)} options={KINDS} /></div>
          <Button variant="secondary" size="sm" disabled={upload.isPending} onClick={() => file.current?.click()}><Upload size={12} />{upload.isPending ? "Uploading…" : "Add photos"}</Button>
          <input ref={file} type="file" accept="image/jpeg,image/png,image/webp" multiple className="hidden" aria-label="Choose photos"
            onChange={(e) => { const fs = Array.from(e.target.files ?? []); e.target.value = ""; if (fs.length) upload.mutate(fs); }} />
        </div>
      </div>
      {err && <p role="alert" className="text-sm text-danger">{err.message}</p>}
      {photos.length === 0
        ? <p className="text-sm text-muted">No photos yet. Scanning from the phone saves one; you can also add them here.</p>
        : copies.map((c) => {
          const mine = photos.map((p, i) => ({ p, i })).filter(({ p }) => (p.copy ?? 1) === c);
          if (!multi) return <Grid key={c} items={mine} all={photos} patch={patch} del={del} />;
          return (<div key={c} className="space-y-1" aria-label={`Copy ${c} photos`}>
            <h4 className="text-xs font-medium text-muted">Copy {c} ({mine.length})</h4>
            {mine.length ? <Grid items={mine} all={photos} patch={patch} del={del} /> : <p className="text-xs text-muted">No photos for this copy.</p>}
          </div>);
        })}
    </StackSection>);
}

type Item = { p: Photo; i: number };
function Grid({ items, all, patch, del }: { items: Item[]; all: Photo[];
  patch: { mutate: (v: { pid: string; b: Parameters<typeof api.patchPhoto>[1] }) => void }; del: { mutate: (pid: string) => void } }) {
  return (
    <ul className="grid grid-cols-3 gap-2 sm:grid-cols-4">
      {items.map(({ p, i }) => (
        <li key={p.id} className="space-y-1">
          <a href={photoUrl(p.id)} target="_blank" rel="noreferrer" className="relative block overflow-hidden rounded border border-line">
            <img src={photoUrl(p.id, "thumb")} alt={`${kindLabel(p.kind)} photo`} className="aspect-[63/88] w-full object-cover" loading="lazy" />
            {p.cover && <span className="absolute left-1 top-1 rounded bg-accent px-1.5 text-[10px] font-medium text-accent-fg">Cover</span>}
          </a>
          <div className="flex items-center justify-between text-xs text-muted">
            <span>{kindLabel(p.kind)}</span>
            <span className="flex gap-0.5">
              <button type="button" aria-label="Move earlier" disabled={i === 0} className="p-1 disabled:opacity-30" onClick={() => patch.mutate({ pid: p.id, b: { position: i - 1 } })}><ArrowLeft size={12} /></button>
              <button type="button" aria-label="Move later" disabled={i === all.length - 1} className="p-1 disabled:opacity-30" onClick={() => patch.mutate({ pid: p.id, b: { position: i + 1 } })}><ArrowRight size={12} /></button>
              <button type="button" aria-label="Make cover" disabled={p.cover} className="p-1 disabled:opacity-30" onClick={() => patch.mutate({ pid: p.id, b: { cover: true } })}><Star size={12} /></button>
              <button type="button" aria-label="Delete photo" className="p-1 text-danger" onClick={() => del.mutate(p.id)}><Trash2 size={12} /></button>
            </span>
          </div>
        </li>))}
    </ul>);
}
