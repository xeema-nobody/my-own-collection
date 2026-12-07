import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";

export const JOBS_FAST_MS = 2000;
export const JOBS_IDLE_MS = 30_000;

/** Poll fast only while some job runs, slowly otherwise. Takes the last result (or undefined before the first). */
export const jobsInterval = (data: { status: string }[] | undefined): number => (data?.some((j) => j.status === "running") ? JOBS_FAST_MS : JOBS_IDLE_MS);

/** The one shared poll of the `jobs` list (Settings, Overview, price fetch, the header pill). Paused while the tab is hidden. */
export function useJobs() {
  return useQuery({ queryKey: ["jobs"], queryFn: api.jobs, refetchInterval: (q) => jobsInterval(q.state.data), refetchIntervalInBackground: false });
}
