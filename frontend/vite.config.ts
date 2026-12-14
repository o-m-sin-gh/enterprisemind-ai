/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In development the API runs on 127.0.0.1:8000; the dev server proxies /api and /health so
// the browser talks to one origin (no CORS, and no provider keys ever reach the browser).
const api = process.env.EM_API_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: { "/api": api, "/health": api, "/ready": api },
  },
  preview: {
    host: "127.0.0.1",
    port: 4173,
    proxy: { "/api": api, "/health": api, "/ready": api },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
