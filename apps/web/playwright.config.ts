import { defineConfig, devices } from "@playwright/test";

const url = "http://localhost:3000"; // Registered at the login server, so not changeable.

/** Runs the built web app against the containers. See docs/TESTING_STRATEGY.md. */
export default defineConfig({
  testDir: "tests/browser",
  outputDir: ".playwright/results",
  forbidOnly: Boolean(process.env.CI),
  workers: process.env.CI ? 2 : 3,
  timeout: 45_000,
  expect: { timeout: 10_000 },
  reporter: "list",
  use: {
    ...devices["Desktop Chrome"],
    baseURL: url,
    // Edge is part of Windows; elsewhere Playwright's own browser is used.
    channel: process.platform === "win32" ? "msedge" : undefined,
    trace: "retain-on-failure",
  },
  webServer: { command: "npm run start", url: `${url}/status`, reuseExistingServer: !process.env.CI },
});
