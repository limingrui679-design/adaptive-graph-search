// Exercise only the local data API in an isolated headless browser.
const { chromium } = require("playwright");
const { createServer } = require("node:http");
const { strict: assert } = require("node:assert");
const fs = require("node:fs/promises");
const path = require("node:path");
const server = createServer(async (req, res) => {
  const filename = new URL(req.url, "http://127.0.0.1/").pathname.slice(1);
  const root = path.join(__dirname, "public");
  if (filename === "normal" || filename === "restricted") {
    res.setHeader("Content-Type", "text/html;charset=UTF-8");
    res.setHeader(
      "Content-Security-Policy",
      "default-src 'self'; script-src 'self'" +
        (filename === "normal" ? " 'wasm-unsafe-eval'" : ""),
    );
    return res.end("<!doctype html><title>Local module test</title>");
  }
  if (!/^[a-z.-]+$/.test(filename)) {
    res.writeHead(400);
    return res.end();
  }
  try {
    const mime = {
      ".js": "application/javascript",
      ".json": "application/json",
      ".bin": "application/octet-stream",
      ".wasm": "application/octet-stream",
    };
    res.setHeader("Content-Type", mime[path.extname(filename)] || "text/plain");
    res.end(await fs.readFile(path.join(root, filename)));
  } catch {
    res.writeHead(404);
    res.end();
  }
});
async function test() {
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const browser = await chromium.launch({
    channel: process.env.BROWSER_CHANNEL || "chrome",
    headless: true,
  });
  try {
    const checks = [];
    const references = [];
    for (const corpus of ["scifact", "nfcorpus"]) {
      const oracle = JSON.parse(
        await fs.readFile(path.join(__dirname, "cache", corpus, "reference.json")),
      );
      references.push(
        ...Object.values(oracle)
          .filter((_, i) => i % 13 === 0)
          .map((row) => ({ corpus, text: row.text, hits: row.hits.slice(0, 10) })),
      );
    }
    for (const route of ["normal", "restricted"]) {
      const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
      const errors = [];
      page.on("pageerror", (e) => errors.push(e.message));
      await page.goto("http://127.0.0.1:" + server.address().port + "/" + route);
      const result = await page.evaluate(async (refs) => {
        const { search, graph, replay } = await import("./search.js");
        const examples = await Promise.all([
          search("scifact", "sleep duration memory"),
          search("nfcorpus", "fiber cholesterol"),
        ]);
        const parity = await Promise.all(
          refs.map(async (ref) => {
            const result = await search(ref.corpus, ref.text, 10, { timing: false });
            return (
              result.equivalent &&
              JSON.stringify(result.methods[0].ranking) === JSON.stringify(ref.hits)
            );
          }),
        );
        const g = await graph();
        return {
          examples: examples.map((r) => ({
            engine: r.engine,
            topId: r.hits[0].id,
            equivalent: r.equivalent,
            timed: r.methods.every((m) => m.us > 0),
          })),
          sampledQueries: parity.length,
          passed: parity.filter(Boolean).length,
          replays: g.traces.filter((t) => replay(t).calls === t.calls).length,
        };
      }, references);
      assert.equal(result.passed, references.length);
      assert.equal(result.replays, 5);
      assert.deepEqual(errors, []);
      for (const e of result.examples) {
        assert(e.equivalent && e.timed);
        assert.equal(e.engine, route === "normal" ? "C++17 · WebAssembly" : "JavaScript");
      }
      checks.push({ route, ...result });
      await page.close();
    }
    const proof = { browser: browser.version(), checks };
    console.log(JSON.stringify(proof));
    await fs.mkdir(path.join(__dirname, ".artifacts"), { recursive: true });
    await fs.writeFile(
      path.join(__dirname, ".artifacts/browser-proof.json"),
      JSON.stringify(proof, null, 2) + "\n",
    );
  } finally {
    await browser.close();
  }
}
test()
  .catch((e) => {
    console.error(e);
    process.exitCode = 1;
  })
  .finally(() => server.close());
