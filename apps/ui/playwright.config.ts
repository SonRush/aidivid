import { defineConfig } from "@playwright/test";

// En local usa Edge ya instalado (PW_CHANNEL=msedge) para no descargar navegadores.
const channel = process.env.PW_CHANNEL || undefined;

export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"]],
  use: { channel, headless: true, trace: "retain-on-failure" },
});
