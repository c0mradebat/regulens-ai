import { defineConfig } from "@playwright/test";

// Expects the backend on :8000 (seeded, DEMO_MODE=true) and the frontend on :3000.
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: "list",
  use: { baseURL: process.env.BASE_URL ?? "http://localhost:3000", channel: process.env.PW_CHANNEL ?? "chrome", viewport: { width: 1440, height: 900 }, screenshot: "only-on-failure" },
});
