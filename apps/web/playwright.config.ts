import { defineConfig, devices } from "@playwright/test";

const url = "http://localhost:3000"; // Registered at the login server, so not changeable.

/** Runs the built web app against the containers. See docs/TESTING_STRATEGY.md. */
export default defineConfig({
  testDir: "tests/browser",
  outputDir: ".playwright/results",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  workers: process.env.CI ? 2 : 3,
  timeout: 180_000, // Some tests are long journeys, and computers can be busy.
  expect: { timeout: 15_000 },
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
