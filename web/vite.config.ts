/// <reference types="vitest/config" />
import { fileURLToPath, URL } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const target = env.JOB_API_URL ?? "http://127.0.0.1:8000";
  return {
    plugins: [react(), tailwindcss()],
    resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
    server: { port: 5173, proxy: { "/api": { target, changeOrigin: true } } },
    preview: { port: 4173, proxy: { "/api": { target, changeOrigin: true } } },
    test: { environment: "node", include: ["src/**/*.test.ts", "src/**/*.test.tsx", "tests/**/*.test.ts"] },
  };
});
