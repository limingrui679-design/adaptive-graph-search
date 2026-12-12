import assert from "node:assert/strict";
import { compare, difference, plans } from "./public/comparison.js";
import config from "./public/config.js";
assert.deepEqual(Object.keys(plans), Object.keys(config.experiments));
assert.equal(difference(2, 4), "−2");
assert.equal(difference("95.19%", "97.09%"), "−1.9 pp");
assert.equal(difference("+0.18 pp", "−0.13 pp"), "+0.31 pp");
assert.equal(difference("3.23 bp", "5.5 bp"), "−2.27 bp");
assert.equal(difference("−$1,230.12", "$1.15"), "−$1,231.27");
assert.equal(difference(0, 0), "0");
for (const [x, y] of [
  [NaN, 1],
  [null, 0],
  ["", 1],
  ["—", 0],
  ["1%", "1 bp"],
  ["Pending", "1"],
  ["Locked", 0],
  ["1 / 3", 1],
  ["$2", 2],
  ["12,34", 0],
  ["2024-02-29", 1],
  ["$8%", 1],
])
  assert.equal(difference(x, y), null);
for (const [tab, plan] of Object.entries(plans)) {
  const state = { tab };
  for (const k of [...plan.scope, ...plan.controls]) {
    const key = k.split(".")[0];
    if (!Object.hasOwn(state, key)) state[key] = k.endsWith(".length") ? [] : 1;
  }
  const metrics = Object.fromEntries(plan.outcomes.map((name) => [name, 5]));
  const a = { state, metrics: { ...metrics, untestedMetric: 999 } };
  const b = structuredClone(a);
  b.metrics.untestedMetric = 0;
  for (const key of plan.outcomes) b.metrics[key] = 3;
  const exact = compare(a, b);
  assert.deepEqual(exact.controls, []);
  assert.deepEqual(exact.context, []);
  assert.deepEqual(exact.deltas, Object.fromEntries(plan.outcomes.map((k) => [k, "+2"])));
  assert.equal(compare(a, { ...b, state: { ...state, tab: "another-tab" } }), null);
  for (const key of plan.scope) {
    const copy = structuredClone(b);
    copy.state[key.split(".")[0]] = key.endsWith(".length") ? [1] : 2;
    const result = compare(a, copy);
    assert(result.context.includes(key));
    assert.deepEqual(result.deltas, {});
    delete copy.state[key.split(".")[0]];
    assert.deepEqual(compare(a, copy).deltas, {});
  }
  if (plan.controls.length && !plan.scope.includes(plan.controls[0] + ".length")) {
    const k = plan.controls[0];
    a.state[k] = { a: 1, b: 2 };
    b.state[k] = { b: 2, a: 1 };
    assert.deepEqual(compare(a, b).controls, []);
    b.state[k].a = 5;
    assert.deepEqual(compare(a, b).controls, [k]);
  }
}
console.log(
  "Checked units, signed deltas, missing data and scope changes for",
  Object.keys(plans).length,
  "routes.",
);
