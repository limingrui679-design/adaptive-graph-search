"use strict";
const el = (id) => document.getElementById(id);
const names = {
  equal: "Equal work",
  gap: "Gap",
  transfer: "Transfer",
  one_step: "One step",
  local: "Local fit",
  upper_bound: "Hindsight",
  permuted: "Shuffled",
};
const asNumber = (x) => x.toLocaleString("en-US");
const signed = (x) => (x > 0 ? "+" + x : String(x));
const seeds = [7, 37, 101];
let stats, setting, a, b, items;

function showQuery(i, focus = false) {
  const item = items[i];
  Array.from(el("tiles").children).forEach((button, j) => {
    button.setAttribute("aria-pressed", String(j === i));
    button.tabIndex = j === i ? 0 : -1;
  });
  if (focus) el("tiles").children[i].focus();
  const detail = (k) =>
    names[k] + " spent " + item[k].cost + " base calls and returned " + item[k].credit + " hits";
  el("details").textContent =
    "Query " +
    (1024 + (Number(el("batch").value) - 1) * 32 + i) +
    " · " +
    detail(a) +
    ". " +
    detail(b) +
    ".";
}

function decode(index) {
  const offset = index * 32 * 5;
  const encoded = stats.pairs[seeds.indexOf(Number(el("seed").value))];
  return Array.from({ length: 32 }, (_, i) => {
    const start = offset + i * 5;
    const [eq, gw, gh, tw, th] = [...encoded.slice(start, start + 5)].map((v) => parseInt(v, 16));
    const row = {
      equal: { credit: eq, cost: stats.budget },
      gap: { credit: gh, cost: 32 * (3 + gw) },
      transfer: { credit: th, cost: 32 * (3 + tw) },
    };
    return { ...row, net: row[a].credit - row[b].credit };
  });
}

function batch() {
  const index = Number(el("batch").value) - 1;
  items = decode(index);
  el("pos").textContent = index + 1;
  const diff = items.reduce((sum, item) => sum + item.net, 0);
  el("totals").textContent =
    asNumber(stats.budget * 32) +
    " base calls per policy · " +
    signed(diff) +
    " hits across this batch (" +
    names[a] +
    " minus " +
    names[b] +
    ").";
  el("tiles").replaceChildren(
    ...items.map((item, i) => {
      const button = document.createElement("button");
      const number = document.createElement("small");
      number.textContent = "#" + String(i + 1).padStart(2, "0");
      button.append(number, signed(item.net));
      button.dataset.sign = Math.sign(item.net);
      button.setAttribute(
        "aria-description",
        "Search " + (i + 1) + ", change in hits " + signed(item.net),
      );
      button.onclick = () => showQuery(i);
      button.onkeydown = (event) => {
        const width = getComputedStyle(el("tiles")).gridTemplateColumns.split(" ").length;
        const n = {
          ArrowLeft: i - 1,
          ArrowRight: i + 1,
          ArrowUp: i - width,
          ArrowDown: i + width,
          Home: 0,
          End: 31,
        }[event.key];
        if (n !== undefined) {
          event.preventDefault();
          showQuery(Math.max(0, Math.min(31, n)), true);
        }
      };
      return button;
    }),
  );
  const extreme = Math.max(...items.map((x) => Math.abs(x.net)));
  showQuery(items.findIndex((x) => Math.abs(x.net) === extreme));
}
function jump(dir) {
  const totals = Array.from({ length: 96 }, (_, i) => decode(i).reduce((s, x) => s + dir * x.net, 0));
  el("batch").value = 1 + totals.indexOf(Math.max(...totals));
  batch();
}

function render() {
  stats = batchScores.find(
    (x) => x.corpus === el("data").value && x.budget === Number(el("quota").value),
  );
  const comparison = el("pair").value;
  [a, b] = comparison.split("_vs_");
  setting = stats.comparisons[comparison];
  const delta = stats.credits[a] - stats.credits[b];
  const diff = (100 * delta) / stats.slots;
  const signedPct = (v) => (v > 0 ? "+" : "") + v.toFixed(3);
  el("effect").textContent = signedPct(diff) + " pp";
  el("uncertainty").textContent =
    "95% paired interval · " + setting.interval_pp.map(signedPct).join(" to ") + " pp";
  el("verdict").textContent =
    names[a] +
    " returned " +
    asNumber(Math.abs(delta)) +
    (delta > 0 ? " more" : delta < 0 ? " fewer" : " additional") +
    " hits than " +
    names[b] +
    " across " +
    asNumber(stats.slots) +
    " result slots. Each policy made " +
    asNumber(stats.total_calls) +
    " distance calculations.";
  const pct = (x) => (100 * stats.credits[x]) / stats.slots;
  const left = Math.floor(Math.min(...Object.keys(stats.credits).map(pct))) - 1;
  const order = [
    a,
    b,
    ...["equal", "gap", "transfer", "one_step", "local", "permuted", "upper_bound"].filter(
      (x) => x !== a && x !== b,
    ),
  ];
  el("bars").replaceChildren(
    ...order.map((k, i) => {
      const row = document.createElement("div");
      row.className = "bar";
      const label = document.createElement("b");
      label.textContent = names[k];
      const bar = document.createElement("i");
      const value = document.createElement("em");
      if (i < 2) value.className = "on";
      value.style.width = ((pct(k) - left) / (100 - left)) * 100 + "%";
      bar.append(value);
      row.append(label, bar, pct(k).toFixed(3) + "%");
      return row;
    }),
  );
  el("span").textContent =
    "Plot range " +
    left +
    "–100%. Shuffled is the expected score when transferred budgets are randomly reassigned within each batch. Hindsight uses the true answers.";
  el("trade").textContent =
    "Switching from " +
    names[b] +
    " to " +
    names[a] +
    " brought " +
    asNumber(setting.nine_gained) +
    " searches up to at least nine hits. " +
    asNumber(setting.nine_lost) +
    " fell below that mark.";
  const all = stats.slots / 10;
  el("stats").replaceChildren(
    ...[
      [setting.better, "More hits"],
      [all - setting.better - setting.worse, "Same hits"],
      [setting.worse, "Fewer hits"],
    ].map(([x, label]) => {
      const span = document.createElement("span"),
        value = document.createElement("b");
      value.textContent = asNumber(x);
      span.append(value, label);
      return span;
    }),
  );
  el("counts").textContent =
    asNumber(all) +
    " query–seed pairs. " +
    asNumber(setting.lost_at_least_three) +
    " lost at least three hits. Net changes by seed (7, 37, 101) were " +
    setting.by_seed.map(signed).join(", ") +
    ". Intervals are in percentage points.";
  batch();
}
for (const key of ["data", "quota", "pair"]) el(key).onchange = render;
el("batch").oninput = batch;
el("seed").onchange = batch;
el("best").onclick = () => jump(1);
el("worst").onclick = () => jump(-1);
render();

function renderScale() {
  const row = scaleScores.find((x) => x.budget === Number(el("scale-budget").value));
  const pct = (n) => ((100 * n) / row.slots).toFixed(3) + "%";
  const x = row.credits;
  const gains = x.gap - x.equal;
  const diff = row.nine_gained - row.nine_lost;
  const candidates = [x.mnist_7, x.mnist_37, x.mnist_101];
  el("scale-summary").textContent =
    "Equal work returned " +
    pct(x.equal) +
    " of the possible hits. Gap returned " +
    pct(x.gap) +
    ", an extra " +
    asNumber(gains) +
    " hits. Both spent " +
    asNumber(row.total_calls) +
    " distance calls.";
  el("scale-detail").textContent =
    "The 95% interval for gap minus equal work runs from " +
    row.gap_vs_equal_pp.map((t) => t.toFixed(3)).join(" to ") +
    " percentage points. The three frozen digit tables scored " +
    pct(Math.min(...candidates)) +
    " to " +
    pct(Math.max(...candidates)) +
    ".";
  el("up").textContent = row.nine_gained;
  el("down").textContent = row.nine_lost;
  el("plus").style.width = row.nine_gained / 4 + "%";
  el("minus").style.width = row.nine_lost / 4 + "%";
  el("scale-trade").textContent =
    "The net change was " +
    signed(diff) +
    " passing queries. Across all queries, " +
    asNumber(row.better) +
    " gained hits and " +
    asNumber(row.worse) +
    " lost hits. Of those, " +
    asNumber(row.lost_at_least_three) +
    " lost at least three.";
}
el("scale-budget").onchange = renderScale;
const calls = new URLSearchParams(location.search).get("calls");
if (["160", "224", "288"].includes(calls)) el("scale-budget").value = calls;
renderScale();

// Only carry numeric selections back to the study that opened this trace.
const home = document.querySelector('a[href="./#graph"]');
const selection = new URLSearchParams(new URLSearchParams(location.search).get("from") || "");
if (home && selection.get("view") === "graph") {
  const back = new URL("./#graph", location.href);
  back.searchParams.set("view", "graph");
  for (const field of "budget goal".split(" ")) {
    const value = selection.get(field);
    if (/^\d{1,3}$/.test(value)) back.searchParams.set(field, value);
  }
  home.href = back.href;
}
