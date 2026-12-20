import { measurements } from "./decision-data.js";

const number = (n) => n.toLocaleString("en-US");
const percent = (n) => (100 * n).toFixed(1) + "%";
function make(tag, attrs = {}, content = "") {
  const item = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) item.setAttribute(k, v);
  item.textContent = content;
  return item;
}
function populate(box, spec, key) {
  const entry = new URLSearchParams(location.search);
  const linked = entry.get("view") === key;
  if (linked) box.parentElement.open = true;
  const controls = make("form", { "aria-label": spec.title });
  controls.addEventListener("submit", (e) => e.preventDefault());
  const plot = make("div", { class: "decision-plot" });
  const result = make("div", { class: "decision-result" });
  const text = make("div", { role: "status", "aria-atomic": "true" });
  const headline = make("strong");
  const interpretation = make("p");
  const toStudy = make("a", { target: "_blank", rel: "noopener" });
  const source = make("a", { href: spec.source, target: "_blank", rel: "noopener" }, "Study files");
  const links = make("div", { class: "decision-links" });
  links.append(toStudy, source);
  text.append(headline, interpretation);
  result.append(text, links);
  const fields = {};
  for (const [key, label, choices, initial] of spec.fields) {
    const wrap = make("label", {}, label);
    const select = make("select", { name: key });
    for (const [value, name] of choices) select.append(new Option(name, String(value)));
    select.value = String(initial);
    const saved = entry.get(key);
    if (linked && [...select.options].some((o) => o.value === saved)) select.value = saved;
    fields[key] = select;
    wrap.append(select);
    controls.append(wrap);
  }
  function draw() {
    const v = Object.fromEntries(
      Object.entries(fields).map(([key, select]) => [key, Number(select.value)]),
    );
    const view = spec.inspect(v, fields);
    const body = make("div", { class: "decision-bars" });
    for (const [name, value, extent, colour = ""] of view.bars) {
      const row = make("div", { class: "decision-row" });
      const track = make("span", { class: "decision-track", "aria-hidden": "true" });
      const bar = make("i", { class: colour });
      bar.style.width = extent * 100 + "%";
      track.append(bar);
      row.append(make("span", {}, name), track, make("b", {}, value));
      body.append(row);
    }
    plot.replaceChildren(make("strong", {}, view.legend), body, make("small", {}, view.caption));
    headline.textContent = view.headline;
    interpretation.textContent = view.note;
    toStudy.textContent = view.action + " ↗";
    toStudy.setAttribute("aria-label", view.action + " (new tab)");
    const link = new URL(view.href, location.href);
    link.searchParams.set(
      "from",
      new URLSearchParams({ view: key, ...Object.fromEntries(new FormData(controls)) }).toString(),
    );
    toStudy.href = link.href;
  }
  controls.addEventListener("change", draw);
  box.append(controls, plot, result);
  draw();
}
const stories = {
  papers: {
    title: "Which new judgments changed the winner?",
    cta: "Check 6 reversals",
    icon: '<path d="M3 5h10L33 19h10"/><path opacity=".5" d="M3 19h10L33 5h10"/>',
    source:
      "https://github.com/limingrui679-design/exact-ranked-retrieval/tree/1b360b9e49ecd8d65829cd1bd291453c3214f094/results/rounds",
    fields: [
      [
        "case",
        "TREC-COVID topic",
        measurements.papers.map((p, i) => [i, "Round " + p.release + " · Topic " + p.topic]),
        4,
      ],
      ["count", "New judgments revealed", Array.from({ length: 7 }, (_, i) => [i, i]), 3],
    ],
    inspect(v, fields) {
      const p = measurements.papers[v.case];
      const n = p.order.length;
      for (const option of fields.count.options) option.disabled = Number(option.value) > n;
      const count = Math.min(n, v.count);
      fields.count.value = String(count);
      let combinations = 1;
      for (let j = 0; j < count; j++) combinations = (combinations * (n - j)) / (j + 1);
      const sets = p.guaranteed_sets[count];
      const winner = p.late > 0 ? "Expanded query" : "Keywords";
      const digits = (x) => x.toFixed(3);
      const enough = p.min_grades !== null;
      const peak = Math.max(Math.abs(p.early), Math.abs(p.late));
      const bar = (time, x) => [
        time,
        (x > 0 ? "+" : "−") + digits(Math.abs(x)),
        Math.abs(x) / peak,
        x > 0 ? "" : "alt",
      ];
      return {
        legend: "Expanded query minus keywords · nDCG@10",
        bars: [bar("Earlier", p.early), bar("Later", p.late)],
        caption:
          "Lengths show absolute gaps. The scores above count unjudged papers as zero. The subset test tries every set of the selected size and allows the remaining grades to vary.",
        headline:
          combinations === 1
            ? sets
              ? "The selected grades guarantee the winner."
              : "The winner could still change."
            : sets + " of " + combinations + " subsets guarantee the later winner.",
        note:
          winner +
          " won on the later scores. " +
          (enough
            ? "At least " +
              p.min_grades +
              (p.min_grades === 1 ? " new grade was" : " new grades were") +
              " needed to make that lead certain."
            : "Even all " +
              (n === 1 ? "the new information" : n + " new grades") +
              " left room for another reversal.") +
          (sets
            ? " One sufficient set of paper IDs is " + p.order.slice(0, count).join(", ") + "."
            : ""),
        action: "Inspect both lists",
        href: "rounds.html?release=" + p.release + "&topic=" + p.topic,
      };
    },
  },
  graph: {
    title: "Who gains when the search budget moves?",
    cta: "Test a hit target",
    icon: '<path d="M4 6h20m-5-4 5 4-5 4M42 18H22m5-4-5 4 5 4"/><path opacity=".5" d="M31 6h11M4 18h10"/>',
    source:
      "https://github.com/limingrui679-design/adaptive-graph-search/tree/61b23850e8e14ba5a84ae1a7f64aa4ed55543ccd/comparisons/batch",
    fields: [
      ["budget", "Mean base calls per query", [160, 224, 288].map((x) => [x, x]), 224],
      ["goal", "Minimum hits out of ten", Array.from({ length: 10 }, (_, i) => [i + 1, i + 1]), 9],
    ],
    inspect(v) {
      const row = measurements.graph.find((x) => x.budget === v.budget);
      const t = row.thresholds[v.goal - 1];
      const net = t.up - t.down;
      const max = Math.max(t.up, t.down, 1);
      const [lo, hi] = t.range_pp;
      const interval = (x) => (x > 0 ? "+" : "") + x.toFixed(3);
      return {
        legend: "Distance ratio vs equal budgets · 8,000 SIFT1M queries",
        bars: [
          ["Gained", number(t.up), t.up / max],
          ["Lost", number(t.down), t.down / max, "alt"],
        ],
        caption:
          "Each query needs at least " +
          v.goal +
          (v.goal === 1 ? " hit." : " hits.") +
          " Both schedules spend " +
          number(32 * v.budget) +
          " base calls per batch of 32.",
        headline: number(Math.abs(net)) + (net >= 0 ? " more" : " fewer") + " queries met the target.",
        note:
          "The change was " +
          interval(net / 80) +
          " percentage points. The 95% interval from resampling whole batches runs from " +
          interval(lo) +
          " to " +
          interval(hi) +
          " points." +
          (lo <= 0 && hi >= 0 ? " It includes zero." : "") +
          " Intervals apply to one target at a time.",
        action: "See the SIFT1M comparison",
        href: "batches.html?calls=" + v.budget + "#scale",
      };
    },
  },
};
const routes = { papers: "papers", graph: "graph" };
export function showDecision(tab) {
  const host = document.getElementById("decision");
  const related = document.getElementById("follow-up");
  if (!host || !related) return;
  const key = routes[tab] || "";
  if (host.dataset.key === key) return;
  host.dataset.key = key;
  host.replaceChildren();
  const spec = stories[key];
  const position = spec || false ? document.getElementById("work") : host;
  if (related.previousElementSibling !== position) position.after(related);
  if (!spec) {
    if (false) {
      const cue = make("div", { class: "decision-cue" });
      const go = make("a", { href: "#campus" }, "Explore the feedback study");
      cue.append(make("span", {}, "How often do predictions hold across three campuses?"), go);
      host.append(cue);
    }
    return;
  }
  const card = make("details", { class: "decision-card" });
  const summary = make("summary");
  const mark = make("span", { class: "decision-glyph", "aria-hidden": "true" });
  // A small schematic identifies the experiment. Bars inside show the measurements.
  mark.innerHTML =
    '<svg viewBox="0 0 46 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round">' +
    spec.icon +
    "</svg>";
  summary.append(
    mark,
    make("span", { class: "decision-question" }, spec.title),
    make("span", { class: "decision-open" }, spec.cta),
    make("span", { class: "decision-close" }, "Close"),
  );
  const box = make("div", { class: "decision-body" });
  card.append(summary, box);
  host.append(card);
  populate(box, spec, key);
}
