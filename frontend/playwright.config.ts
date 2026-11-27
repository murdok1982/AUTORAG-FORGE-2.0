import { defineConfig, devices } from "@playwright/test";

const repoRoot = process.env.AUTORAG_ROOT ?? process.cwd();

export default defineConfig({
  testDir: "./e2e",
  timeout: 120_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: "http://127.0.0.1:8010",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    ...devices["Desktop Chrome"],
    viewport: { width: 1440, height: 900 },
  },
  webServer: {
    command: `rm -rf /tmp/autorag-e2e-playwright && cd "${repoRoot}/backend" && "${process.env.AUTORAG_VENV ?? `${repoRoot}/backend/.venv`}/bin/python" -m uvicorn app.main:app --host 127.0.0.1 --port 8010 --workers 1`,
    url: "http://127.0.0.1:8010/api/v1/system/health",
    reuseExistingServer: false,
    timeout: 120_000,
    env: {
      AUTORAG_HOST: "127.0.0.1",
      AUTORAG_PORT: "8010",
      AUTORAG_STORAGE_DIR: "/tmp/autorag-e2e-playwright/storage",
      AUTORAG_INBOX_DIR: "/tmp/autorag-e2e-playwright/inbox",
      AUTORAG_API_TOKEN: "",
      AUTORAG_ROOT: repoRoot,
      OLLAMA_BASE_URL: "http://127.0.0.1:9",
      OLLAMA_CONNECT_TIMEOUT_SECONDS: "0.05",
      OLLAMA_MAX_RETRIES: "0",
      LOG_LEVEL: "WARNING",
    },
  },
});
