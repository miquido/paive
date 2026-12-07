import { defineConfig, devices } from "@playwright/test";

const PORT = 8765;
const ORIGIN = `http://127.0.0.1:${PORT}`;
// the showcase saves files of this origin besides its own: the same server under another name,
// which stands for a file server of its own (see examples/README.md)
const FILES_ORIGIN = `http://localhost:${PORT}`;
const SERVER_ENV = { ...process.env };
SERVER_ENV.SHOWCASE_FILES_ORIGIN = FILES_ORIGIN;

// The showcase keeps its tasks in memory: one worker, specs in sequence (both projects share
// the one server), and each spec asserts only on the data it created.
export default defineConfig({
  // a test which passed only on a retry is a failure, though the run goes on: retries keep a flaky
  // test from hiding a red build, not from being fixed
  failOnFlakyTests: Boolean(process.env.CI),
  forbidOnly: Boolean(process.env.CI),
  fullyParallel: false,
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "webkit", use: { ...devices["Desktop Safari"] } },
  ],
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  retries: process.env.CI ? 2 : 0,
  testDir: "e2e",
  testMatch: "*.spec.mjs",
  use: {
    baseURL: ORIGIN,
    contextOptions: { reducedMotion: "reduce" },
    trace: "on-first-retry",
  },
  webServer: {
    command: `uv run --frozen uvicorn examples.showcase.app:app --port ${PORT}`,
    env: SERVER_ENV,
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
    url: ORIGIN,
  },
  workers: 1,
});
