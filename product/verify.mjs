import "./check-comparison.mjs";
import { mkdir } from "node:fs/promises";
import "./test-load.mjs";
import { search } from "./public/search.js";
import { strict as assert } from "node:assert";
import { readFile, writeFile } from "node:fs/promises";
import { createHash } from "node:crypto";
const corpora = {};
for (const name of ["scifact", "nfcorpus"]) {
  const ref = JSON.parse(
    await readFile(new URL("cache/" + name + "/reference.json", import.meta.url)),
  );
  const hashes = {};
  let lists = 0,
    hits = 0;
  for (const engine of ["wasm", "javascript"]) {
    const checksum = createHash("sha256");
    lists = hits = 0;
    for (const [id, q] of Object.entries(ref))
      for (const k of [1, 10, 100]) {
        const result = await search(name, q.text, k, { timing: false, engine });
        assert.equal(result.equivalent, true);
        assert.equal(result.methods.length, 5);
        assert.equal(result.hits.length, Math.min(q.hits.length, k));
        for (const m of result.methods) {
          const location = [name, id, k, engine, m.id].join(" ");
          const work = [m.candidates, m.additions, m.bounds, m.seeks, m.checked, m.skipped];
          assert.deepEqual(m.ranking, q.hits.slice(0, k), location);
          assert.deepEqual(work, q.work[k][m.id], location);
          assert.ok(
            m.trace.every((t) => t.skipped === t.bound < t.threshold),
            location,
          );
          if (m.checked > 0) {
            assert.equal(m.trace.length, m.checked);
            assert.equal(m.trace.filter((t) => t.skipped).length, m.skipped);
            assert.equal(
              m.trace.reduce((s, t) => s + t.additions, 0),
              m.additions,
            );
            assert.equal(
              m.trace.reduce((s, t) => s + t.candidates, 0),
              m.candidates,
            );
          }
          checksum.update(JSON.stringify([id, k, m.id, m.ranking, work, m.trace]));
          lists++;
          hits += m.ranking.length;
        }
      }
    hashes[engine] = checksum.digest("hex");
    console.log(name, engine, lists, "ranked lists", hits, "hits", hashes[engine]);
  }
  assert.equal(hashes.wasm, hashes.javascript);
  corpora[name] = {
    queries: Object.keys(ref).length,
    listsPerEngine: lists,
    hitsPerEngine: hits,
    rankingWorkTraceHashes: hashes,
  };
}
for (const engine of ["wasm", "javascript"]) {
  const opts = { engine, timing: false };
  const run = (query, k = 10, name = "scifact") => search(name, query, k, opts);
  assert.deepEqual(await run("     Sleep! SLEEP... duration"), {
    ...(await run("sleep duration")),
    query: "     Sleep! SLEEP... duration",
  });
  assert.equal((await run("zzzuuu0123456")).hits.length, 0);
  for (const bad of [
    "",
    null,
    "漢字",
    "?",
    "a".repeat(513),
    Array.from({ length: 65 }, (_, i) => i).join(" "),
  ])
    await assert.rejects(run(bad));
  for (const k of [-1, 0, 101, 1.5, "10", NaN]) await assert.rejects(run("sleep", k));
  await assert.rejects(run("sleep", 1, "toString"));
  for (const name of ["scifact", "nfcorpus"]) {
    const res = await search(name, "sleep duration memory", 10, { engine });
    assert(res.equivalent && res.methods.every((m) => m.us > 0));
  }
}
const proof = {
  corpora,
  methods: 5,
  cutoffs: [1, 10, 100],
  checks: [
    "all ranks + integer scores against independent Python scorer",
    "six work counters per ranking against native C++",
    "published per-method totals",
    "term contributions",
    "bounds vs thresholds",
    "trace parity",
    "invalid inputs",
    "browser timer API in Node",
  ],
};
await mkdir(new URL(".artifacts/", import.meta.url), { recursive: true });
await writeFile(
  new URL(".artifacts/proof.json", import.meta.url),
  JSON.stringify(proof, null, 2) + "\n",
);
console.log("All tests passed");
