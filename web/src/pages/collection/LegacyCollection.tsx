import { Navigate, useLocation } from "react-router-dom";

/** `/collection` was split by kind (Step 10D): old links and bookmarks land on the right page and keep their filters. */
export default function LegacyCollection() {
  const { search } = useLocation();
  const p = new URLSearchParams(search);
  const kind = p.get("kind");
  const to = kind === "sealed" ? "/sealed" : p.get("graded") === "true" ? "/slabs" : "/singles";
  p.delete("kind");
  p.delete("graded");
  const rest = p.toString();
  return <Navigate to={rest ? `${to}?${rest}` : to} replace />;
}
