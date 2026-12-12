import { readFile } from "node:fs/promises";
globalThis.fetch = async (url) => new Response(await readFile(url));
