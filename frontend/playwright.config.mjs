import { defineConfig } from "@playwright/test";
import { fileURLToPath } from "node:url";
export default defineConfig({
  testDir: "./tests/browser",
  timeout: 30000,
  expect: { timeout: 7000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  outputDir: "../reports/frontend_redesign_20261117/work/browser-artifacts",
  reporter: [
    ["list"],
    [
      "json",
      {
        outputFile: fileURLToPath(
          new URL(
            "../reports/frontend_redesign_20261117/browser_results.json",
            import.meta.url,
          ),
        ),
      },
    ],
  ],
  use: {
    baseURL: "http://127.0.0.1:18083",
    viewport: { width: 1440, height: 1000 },
    launchOptions: {
      executablePath:
        process.env.UPISHIELD_CHROME ||
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    },
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    reducedMotion: "reduce",
  },
  webServer: {
    cwd: fileURLToPath(new URL("../", import.meta.url)),
    command: 'go run ./cmd/api -addr 127.0.0.1:18083 -redis-addr ""',
    url: "http://127.0.0.1:18083/health",
    reuseExistingServer: false,
    timeout: 60000,
    gracefulShutdown: { signal: "SIGTERM", timeout: 1000 },
  },
});
