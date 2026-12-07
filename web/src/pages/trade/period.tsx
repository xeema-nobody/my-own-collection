import { useState } from "react";
import { Input, SegmentedControl } from "../../components/ui";

export type Period = "all" | "year" | "90d" | "custom";
const day = (d: Date) => d.toISOString().slice(0, 10);

/** Period selector shared by the Trade pages: all time, this year, last 90 days, custom dates. */
export function usePeriod(now = new Date()) {
  const [period, setPeriod] = useState<Period>("all");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const since = period === "year" ? `${now.getFullYear()}-01-01` : period === "90d" ? day(new Date(now.getTime() - 90 * 86400000)) : period === "custom" && from ? from : undefined;
  const until = period === "custom" && to ? to : undefined;
  const control = (
    <div className="flex flex-wrap items-center gap-2">
      <SegmentedControl label="Period" value={period} onChange={setPeriod} options={[
        { value: "all", label: "All time" }, { value: "year", label: "This year" }, { value: "90d", label: "Last 90 days" }, { value: "custom", label: "Custom" }]} />
      {period === "custom" && <>
        <Input type="date" aria-label="From" className="w-36" value={from} onChange={(e) => setFrom(e.target.value)} />
        <Input type="date" aria-label="To" className="w-36" value={to} onChange={(e) => setTo(e.target.value)} /></>}
    </div>);
  return { since, until, control };
}
