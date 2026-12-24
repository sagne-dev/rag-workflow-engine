import { defineConfig, devices } from "@playwright/test";

/** Uses the production setup that infra/production/rehearsal/start.sh runs locally. */
export default defineConfig({
  testDir: "tests/rehearsal",
  outputDir: ".playwright/rehearsal",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: "list",
  use: {
    ...devices["Desktop Chrome"],
    baseURL: "https://app.rag.test",
    channel: process.platform === "win32" ? "msedge" : undefined,
    ignoreHTTPSErrors: true, // The certificate authority exists only for the rehearsal.
    launchOptions: { args: ["--host-resolver-rules=MAP *.rag.test 127.0.0.1"] },
    actionTimeout: 15_000,
    trace: "retain-on-failure",
  },
});
