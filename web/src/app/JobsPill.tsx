import { Link } from "react-router-dom";
import { useJobs } from "../hooks/useJobs";
import { jobLabel } from "../lib/jobs";

/** Shows up only while something runs (fetch, import, daily update); opens the Jobs tab. */
export default function JobsPill() {
  const jobs = useJobs();
  const running = (jobs.data ?? []).filter((j: any) => j.status === "running");
  if (running.length === 0) return null;
  const names = running.map((j: any) => jobLabel(j.type)).join(", ");
  return (
    <Link to="/settings?tab=jobs" title={names} aria-label={`${running.length} job${running.length === 1 ? "" : "s"} running: ${names}`}
      className="flex items-center gap-1.5 rounded-full bg-accent/15 px-2.5 py-1 text-xs font-medium text-accent">
      <span className="h-2 w-2 animate-pulse rounded-full bg-accent" aria-hidden />{running.length === 1 ? jobLabel(running[0].type) : `${running.length} jobs`}
    </Link>);
}
