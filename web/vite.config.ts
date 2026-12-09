import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// One public origin serves the UI, REST and WebSocket (same-origin keeps the session cookie,
// Origin check and CSRF token intact). In development Vite forwards /api to the local backend.
const backend = process.env.SMARTHOME_API_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": { target: backend, ws: true, changeOrigin: false },
    },
  },
  test: {
    environment: "node",
    include: ["src/**/*.test.{ts,tsx}"],
  },
});
