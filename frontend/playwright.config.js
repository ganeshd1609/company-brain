import { defineConfig } from "@playwright/test";

import { randomBytes } from "node:crypto";
import { env } from "node:process";

env.E2E_REQUESTER ??= randomBytes(32).toString("hex");
env.E2E_SECOND ??= randomBytes(32).toString("hex");
env.E2E_MANAGER ??= randomBytes(32).toString("hex");

const baseURL = "http://127.0.0.1:8018";

export default defineConfig({
  testDir: "./e2e",
  use: { baseURL },
  webServer: {
    command: "vite build --outDir dist-e2e && cd ../backend && python -m uvicorn tests.browser_app:app --host 127.0.0.1 --port 8018",
    env: { VITE_API_BASE_URL: "", E2E_REQUESTER: env.E2E_REQUESTER, E2E_MANAGER: env.E2E_MANAGER, E2E_SECOND: env.E2E_SECOND },
    url: baseURL + "/health",
    timeout: 120000,
  },
});
