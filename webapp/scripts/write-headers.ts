import { writeFileSync } from "node:fs";
import { headersFile } from "./headers.ts";

writeFileSync(new URL("../dist/_headers", import.meta.url), headersFile());
console.log("wrote dist/_headers");
