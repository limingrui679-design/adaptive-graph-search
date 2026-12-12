import { mkdir } from "node:fs/promises";
import "./test-load.mjs";
import { graph, replay } from "./public/search.js";
import { strict as assert } from "node:assert";
import { writeFile } from "node:fs/promises";
const data = await graph();
assert.equal(data.holdout.length, 14);
assert.equal(data.validation.length, 50);
assert.equal(data.selection.length, 15);
assert.equal(data.traces.length, 5);
const examples = [];
for (const t of data.traces) {
  assert.deepEqual(replay(t), t);
  for (const margin of [0, 0.16]) {
    const r = replay(t, margin);
    for (const field of ["expansions", "neighbors", "hits", "idHits", "calls", "medianUs"]) {
      assert.deepEqual(r[field], t.observations["adaptive-192-" + margin][field]);
    }
  }
  for (const n of [48, 96, 128]) {
    const fixed = replay(t, 1e10, n);
    assert.equal(fixed.medianUs, null);
    for (const key of ["expansions", "neighbors", "hits", "idHits", "calls"]) {
      assert.deepEqual(fixed[key], t.observations["fixed-" + n + "-0"][key]);
    }
  }
  for (const gap of [-1, Infinity, NaN, "0"]) assert.throws(() => replay(t, gap));
  for (const cap of [-1, 0, 9, 10.5, 193]) assert.throws(() => replay(t, 0.16, cap));
  const seen = new Map();
  let calls = t.upperCalls;
  for (const step of [...t.steps, ...t.continuation]) {
    if (step.parent !== null) assert.deepEqual(seen.get(step.id), [step.parent, step.d2]);
    assert.equal(step.added, step.visited.length);
    calls += step.added;
    assert.equal(calls, step.calls);
    for (const [id, d2] of step.visited) {
      assert(!seen.has(id));
      seen.set(id, [step.id, d2]);
    }
  }
  examples.push({
    queryId: t.queryId,
    expansions: t.expansions,
    hits: t.hits,
    calls: t.calls,
    fullPathAdded: seen.size,
    tail: t.tail.length,
  });
}
const summary = {
  holdout: data.holdout.length,
  validation: data.validation.length,
  selection: data.selection.length,
  paths: examples,
  observedAdaptiveConfigurations: 2,
  replayedFixedConfigurations: 3,
};
await mkdir(new URL(".artifacts/", import.meta.url), { recursive: true });
await writeFile(
  new URL(".artifacts/graph-proof.json", import.meta.url),
  JSON.stringify(summary, null, 2) + "\n",
);
console.log(summary);
