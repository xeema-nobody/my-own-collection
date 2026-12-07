import { describe, expect, it } from "vitest";
import { JOBS_FAST_MS, JOBS_IDLE_MS, jobsInterval } from "./useJobs";

describe("jobsInterval", () => {
  it("is fast while a job runs and slow otherwise", () => {
    expect(jobsInterval([{ status: "ok" }, { status: "running" }])).toBe(JOBS_FAST_MS);
    expect(jobsInterval([{ status: "ok" }])).toBe(JOBS_IDLE_MS);
    expect(jobsInterval(undefined)).toBe(JOBS_IDLE_MS);
    expect(JOBS_IDLE_MS).toBeGreaterThan(JOBS_FAST_MS);
  });
});
