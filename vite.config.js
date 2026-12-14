import { defineConfig } from "vite";
import { svelte } from "@sveltejs/vite-plugin-svelte";
import sirv from "sirv";
import os from "node:os";
import path from "node:path";

// In development, serve the collected reports/parameters (scripts/collect.py output) at /collected/,
// the same layout they have on the data host (R2) in production.
const collected = process.env.FRANKEN_COLLECTED || path.join(os.homedir(), "FrankenParam_web");

export default defineConfig({
  base: "./",
  plugins: [
    svelte(),
    {
      name: "serve-collected",
      configureServer(server) {
        server.middlewares.use("/collected", sirv(collected, { dev: true }));
      },
      configurePreviewServer(server) {
        server.middlewares.use("/collected", sirv(collected, { dev: true }));
      },
    },
  ],
});
