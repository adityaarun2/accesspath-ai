import { defineConfig, devices } from "@playwright/test";

const live = process.env.SITE_URL;

export default defineConfig({
  testDir: "./tests",
  timeout: 90_000,
  workers: 2, // each page runs its own Python engine; more would starve a small machine
  fullyParallel: true,
  retries: process.env.CI ? 1 : 0,
  reporter: "list",
  use: { baseURL: live ?? "http://127.0.0.1:4173/", trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 860 } } },
    { name: "mobile", use: { ...devices["Pixel 7"] } },
  ],
  webServer: live ? undefined : { command: "node tests/serve.mjs", url: "http://127.0.0.1:4173/", reuseExistingServer: true },
});
