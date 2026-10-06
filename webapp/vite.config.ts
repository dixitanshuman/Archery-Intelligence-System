import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { devApi } from "./scripts/dev-api";

export default defineConfig({
  // devApi serves /api/* from the same route files Vercel runs, so `npm run dev`
  // is the whole site. It applies to `serve` only and never touches the build.
  plugins: [react(), devApi()],
  build: { outDir: "dist", sourcemap: false },
});
