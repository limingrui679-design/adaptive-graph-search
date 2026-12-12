// Each route declares its cohort, its controls and the comparable outputs.
// Only explicit, unit-compatible measurements can produce a numerical difference.
export const plans = {
  papers: {
    title: "Can we skip more work and keep the ranking?",
    tip: "Run one query against the exhaustive scorer, then switch to a skipping method. Compare the top results before counting additions. Fewer additions do not establish a latency improvement.",
    scope: ["corpus", "query", "k"],
    controls: ["method"],
    outcomes: ["Additions", "Scored"],
  },
  graph: {
    title: "What did the extra search buy?",
    tip: "Keep the query fixed. Try another stopping gap, then compare hits and distance calls at the final step. Timing is reported only for measured settings.",
    scope: ["qid"],
    controls: ["gap", "budget", "step", "target"],
    outcomes: ["Hits", "Distances", "Expansions", "Median µs"],
  },
};
const names = {
  past: "review history",
  "past.length": "weeks reviewed",
  "choices.length": "settled hours",
  ep: "order day",
  qid: "query",
  k: "result count",
  unseal: "receipt visibility",
  show: "outcome visibility",
  reveal: "label visibility",
  extras: "added orders",
  count: "arrivals",
  finish: "end of day",
  idx: "event",
  q: "quantile",
  rule: "policy",
  start: "start date",
  rate: "call rate",
  ms: "latency limit",
  owners: "assignments",
  place: "city",
  alert: "alert rule",
  shifts: "payment dates",
  choices: "dispatch history",
  scale: "interval scale",
  unit: "calibration unit",
  target: "target coverage",
  first: "initial response",
};
export const describeKey = (k) => names[k] || k;
const read = (s, k) => (k.endsWith(".length") ? s[k.split(".")[0]]?.length : s[k]);
function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === "object")
    return Object.fromEntries(
      Object.keys(value)
        .sort()
        .map((k) => [k, canonical(value[k])]),
    );
  return value;
}
const sign = (n) => (n > 0 ? "+" : n < 0 ? "−" : "");
function parseMetric(raw) {
  if (typeof raw === "number")
    return Number.isFinite(raw) ? { value: raw, unit: "", places: 6 } : null;
  if (typeof raw !== "string") return null;
  const match = /^([+\-−]?)(\$?)((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)(%| bp| pp)?$/.exec(
    raw.trim(),
  );
  if (!match || (match[2] && match[4])) return null;
  const value = Number(match[3].replaceAll(",", "")) * (["−", "-"].includes(match[1]) ? -1 : 1);
  return Number.isFinite(value)
    ? { value, unit: match[2] || match[4] || "", places: (match[3].split(".")[1] || "").length }
    : null;
}
export function difference(current, previous) {
  const a = parseMetric(current),
    b = parseMetric(previous);
  if (!a || !b || a.unit !== b.unit) return null;
  const digits = Math.min(8, Math.max(a.places, b.places));
  const d = Number((a.value - b.value).toFixed(digits));
  if (!Number.isFinite(d)) return null;
  const amount = Math.abs(d).toLocaleString("en-US", { maximumFractionDigits: digits });
  return (
    sign(d) +
    (a.unit === "$" ? "$" : "") +
    amount +
    (a.unit === "%" ? " pp" : a.unit === "$" ? "" : a.unit)
  );
}
export function compare(now, previous) {
  const plan = plans[now.state.tab];
  if (!plan || now.state.tab !== previous?.state?.tab) return null;
  const changed = (k) =>
    JSON.stringify(canonical(read(now.state, k))) !==
    JSON.stringify(canonical(read(previous.state, k)));
  const context = plan.scope.filter(
    (k) => changed(k) || [now, previous].some((x) => read(x.state, k) === undefined),
  );
  const controls = plan.controls.filter(changed);
  const deltas = {};
  if (!context.length)
    for (const name of plan.outcomes) {
      const value = difference(now.metrics[name], previous.metrics[name]);
      if (value !== null) deltas[name] = value;
    }
  return { context, controls, deltas };
}
