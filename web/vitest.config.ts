import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// maxWorkers 3: the default (cpus - 1 = 7) oversubscribes the shared Docker VM and turns 2 s tests into 17 s ones
// (5 s timeouts, 105 s wall, 4 failures). 3 workers = ~57 s wall, 385/385, no --testTimeout workaround (docs/test-speed.md 12B).
// A separate `node` project for src/lib/*.test.ts was tried and measured no faster (jsdom is cheap next to import cost), so dropped.
// Step 17C (docs/performance-and-test-stability.md): the VM has 3.8 GB shared with another project, so RAM, not CPU, is the limit:
// 2 workers (was 3), and the page-level tests (Collection.*, which mount a whole page on a mocked fetch) get 15 s instead of 5 s:
// under load they failed at random (different tests per run) and passed alone in ~10 s. Assertions are unchanged.
// scripts/test.sh lowers maxWorkers to 1 when little RAM is free (--maxWorkers). Never use --no-file-parallelism.
export default defineConfig({
  plugins: [react()],
  test: { environment: "jsdom", setupFiles: ["./src/test/setup.ts"], globals: false, maxWorkers: 2, testTimeout: 15000, hookTimeout: 15000 },
});
