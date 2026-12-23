import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const path = (relative: string) => fileURLToPath(new URL(relative, import.meta.url));

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path("./src"),
      // The real package refuses to load outside Next.js.
      "server-only": path("./tests/stubs/server-only.ts"),
    },
  },
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.{ts,tsx}"],
    env: {
      API_BASE_URL: "http://api.test",
      WEB_ORIGIN: "http://localhost:3000",
      AUTH_ISSUER_URL: "http://localhost:8080/realms/test",
      AUTH_CLIENT_ID: "test",
      AUTH_CLIENT_SECRET: "test",
      SESSION_ENCRYPTION_KEY: Buffer.alloc(32, 1).toString("base64"),
      REDIS_URL: "redis://redis.test",
    },
  },
});
