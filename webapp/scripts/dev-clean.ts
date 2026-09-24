/**
 * `netlify dev` applies dist/_headers (the production CSP) to Vite's dev server,
 * whose React-refresh preamble is an inline script the CSP forbids. The file is
 * a build output, so local dev removes it; the next `npm run build` writes it again.
 */
import { rmSync } from "node:fs";

rmSync(new URL("../dist/_headers", import.meta.url), { force: true });
