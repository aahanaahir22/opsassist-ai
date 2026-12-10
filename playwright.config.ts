import { defineConfig, devices } from "@playwright/test";

const executablePath = process.env.OPSASSIST_CHROMIUM_EXECUTABLE;

export default defineConfig({
  testDir: "./tests/e2e",
  timeout: 45_000,
  retries: process.env.CI ? 2 : 0,
  reporter: process.env.CI ? [["html", { open: "never" }], ["github"]] : "list",
  use: { baseURL: "http://127.0.0.1:5173", trace: "retain-on-failure", screenshot: "only-on-failure" },
  webServer: [
    {
      command:
        "OPSASSIST_CORS_ORIGINS=http://127.0.0.1:5173 PYTHONPATH=apps/api OPSASSIST_DATA_DIR=$PWD/data uvicorn app.main:app --host 127.0.0.1 --port 8000",
      url: "http://127.0.0.1:8000/api/v1/health",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
    {
      command:
        "NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api/v1 NEXT_PUBLIC_WS_URL=ws://127.0.0.1:8000/api/v1/events npm exec -- next dev --hostname 127.0.0.1 --port 5173",
      url: "http://127.0.0.1:5173",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
  ],
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"],
    launchOptions: executablePath ? { executablePath } : undefined,
  } }],
});
