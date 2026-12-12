import {
  start,
  $,
  all,
  e,
  f,
  pct,
  delta,
  sum,
  clamp,
  valid,
  num,
  b,
  sel,
  inp,
  seg,
  stats,
  table,
  bar,
  svg,
  chart,
  intro,
  get,
  toast,
  download,
} from "./studio.js";

import { search, graph, replay, benchmark } from "./search.js";
const score = (x) => f(x / 1e6, 6),
  names = { scifact: "SciFact", nfcorpus: "NFCorpus" },
  queries = ["sleep duration memory", "heart disease risk", "vitamin D deficiency"];
const searchBox = (s) =>
  `<form id="query"><input id="words" aria-label="Search terms" value="${e(s.query)}" maxlength="512" required><button type="submit" class="primary">Search</button></form><div class="row quick"><span>Try</span>${queries.map((q) => b(q, "query", q, "quiet")).join("")}</div>`;
async function papers(s) {
  const [q, tests] = await Promise.all([search(s.corpus, s.query, s.k), benchmark()]);
  const h = q.hits[s.hit],
    m = q.methods[s.method],
    item = m.trace[s.block] || m.trace[0],
    n = m.trace.length;
  const bl = tests[s.corpus].filter((x) => x.k === s.k),
    bases = q.methods[0],
    saved = bases.additions ? 1 - m.additions / bases.additions : 0;
  const reading = h
    ? `<section class="panel focus"><div class="apart"><span class="eyebrow">${names[s.corpus]} · ${h.externalId}</span><code>BM25 ${score(h.score)}</code></div><h2>${e(h.title)}</h2><p>${e(h.excerpt)}… <a rel="noopener" target="_blank" href="${e(h.url)}">${h.source}</a></p><h3>Why it ranked #${s.hit + 1}</h3>${h.contributions.map((c) => bar(c.term + " × " + c.tf, c.score, h.score, score(c.score))).join("")}<small>Each bar shows one term’s share of the score. Frequency, document length and term rarity determine its weight.</small></section>`
    : '<section class="panel"><h2>No matching documents</h2><p>Try a broader term or switch indexes.</p></section>';
  return {
    html: `<div class="mast"><span class="eyebrow">${q.engine} · ${f(q.documents)} documents</span><h1>How did this paper rank?</h1>${searchBox(s)}</div>
 <div class="apart strip"><div class="row">${seg("Index", "corpus", s.corpus, Object.entries(names))}${seg("Top results", "k", s.k, [1, 10, 100])}</div><strong>${q.equivalent ? "All five methods agree" : "Ranking mismatch"}</strong></div>
 <div class="split"><section><h2>Ranked papers <small>${q.hits.length} shown</small></h2><div class="scroll papers">${q.hits.map((x, i) => b(`<code>${i + 1}</code><span>${e(x.title)}<small>${x.externalId} · ${score(x.score)}</small></span>`, "hit", i, "", 'aria-pressed="' + (i === s.hit) + '"')).join("") || "<p>No results</p>"}</div></section>
 <div class="stack">${reading}<div class="panel"><div class="apart"><h2>Ranking cost</h2><small>Score additions</small></div>${q.methods.map((x, i) => b(bar(x.name, x.additions, bases.additions, f(x.additions), s.method === i ? "#fa663e" : "#425bd4"), "method", i, "meter", 'aria-pressed="' + (i === s.method) + '"')).join("")}<p>${m.name} scored <b>${f(m.candidates)}</b> candidates. ${bases.additions ? pct(saved) + " fewer additions than a dense scan." : ""}</p></div></div></div>
 <section class="panel stack"><div class="apart"><h2>Inside the ranking loop</h2>${sel(
   "Inspection method",
   "method",
   s.method,
   q.methods.map((x, i) => [i, x.name]),
 )}</div>
 ${
   n
     ? `<p>${s.method === 2 ? "Each bar marks a pointer jump or early stop. A seek excludes the pivot." : "Each bar is a block in visit order. A block can be skipped when even its best possible score falls below the current cutoff."} <b>Blue</b> scored · <strong class="coral">orange</strong> skipped.</p><div class="ribbon scroll" role="group" aria-label="Events. Use arrow keys, Home or End.">${m.trace.map((t, i) => b("", "block", i, (t.skipped ? "skipped " : "") + (s.block === i ? "here" : ""), 'aria-pressed="' + (s.block === i) + '" tabindex="' + (s.block === i ? 0 : -1) + '" aria-label="Inspect event ' + (i + 1) + (t.skipped ? ", skipped" : ", scored") + '"')).join("")}</div>
 ${inp("Event " + (s.block + 1) + " of " + n, "block", s.block, 'type="range" min="0" max="' + (n - 1) + '"')}${stats(
   [
     ["Document IDs", item.firstId + "–" + item.lastId, item.kind],
     ["Score bound", score(item.bound)],
     ["Cutoff", item.threshold >= 0 ? score(item.threshold) : "Filling"],
     ["Action", item.skipped ? "Skip" : "Score", f(item.additions) + " additions"],
   ],
 )}`
     : "<p>This run has no skip events. Choose a block method or search for more frequent terms.</p>"
 }
 ${table(
   ["Method", "Scored", "Adds", "Bounds", "Seeks", "Skipped blocks", "Warm µs", "Same top k"],
   q.methods.map((x) => [
     x.name,
     f(x.candidates),
     f(x.additions),
     f(x.bounds),
     f(x.seeks),
     f(x.skipped),
     f(x.us, 2),
     x.equivalent ? "Yes" : "No",
   ]),
 )}<small>Median of three warm batches in this browser. Query parsing, index loading and the trace are timed separately from ranking. Small differences can fall below clock precision.</small>
 <details><summary>Corpus results at k = ${s.k} · ${bl[0]?.queries} published queries</summary>${table(
   ["Algorithm", "Exact matches", "Mean recall", "nDCG", "Additions saved"],
   bl.map((r) => [
     r.method,
     r.identical_rankings,
     pct(r.macro_recall),
     f(r.macro_ndcg, 4),
     pct(r.posting_savings_fraction),
   ]),
 )}</details></section>`,
    label: names[s.corpus] + " / " + q.query.slice(0, 35),
    metrics: {
      Query: q.query,
      Index: names[s.corpus],
      Top: s.k,
      Algorithm: m.name,
      Additions: m.additions,
      Scored: m.candidates,
      "Rank agreement": q.equivalent ? "Yes" : "No",
    },
    report: { ...q, reference: bl },
  };
}
function drawWalk(r, count) {
  const steps = r.steps.slice(0, count),
    coords = new Map(),
    dots = [],
    lines = [];
  steps.forEach((x, i) => {
    const a = i * 2.4,
      radius = 148 * Math.sqrt(i / Math.max(1, r.expansions - 1)),
      cx = 240 + Math.cos(a) * 1.32 * radius,
      cy = 171 + Math.sin(a) * radius,
      prev = coords.get(x.parent);
    coords.set(x.id, [cx, cy]);
    if (prev)
      lines.push(
        `<line x1="${prev[0]}" y1="${prev[1]}" x2="${cx}" y2="${cy}" stroke="#8698dc" opacity=".64"/>`,
      );
    dots.push(
      `<circle cx="${cx}" cy="${cy}" r="${i === count - 1 ? 8 : 4}" fill="${i === count - 1 ? "#ff815f" : x.d2 <= r.radius ? "#62ebbe" : "#a0b5ff"}"><title>Node ${x.id} · d² ${x.d2}</title></circle>`,
    );
  });
  return svg(
    480,
    342,
    lines.join("") + dots.join(""),
    "Discovery links between expanded nodes, positioned in order of expansion",
  );
}
async function vector(s) {
  const g = await graph(),
    t = g.traces.find((x) => x.queryId === s.qid),
    r = replay(t, s.gap, s.budget),
    n = clamp(s.step || r.expansions, 1, r.expansions),
    last = r.steps[n - 1];
  const rows = g.holdout
    .filter((x) => x.radius_recall >= s.target)
    .sort((a, b) => a.p95_us - b.p95_us);
  const y = (x) =>
      195 -
      (169 * (x.radius_recall - Math.min(...g.holdout.map((x) => x.radius_recall)))) /
        (1 - Math.min(...g.holdout.map((x) => x.radius_recall))),
    cx = (x) => 42 + (501 * x.p95_us) / Math.max(...g.holdout.map((x) => x.p95_us));
  return {
    html:
      intro(
        "Adaptive graph search · SIFT1M",
        "When should the search stop?",
        "Replay a recorded walk across one million image descriptors. Change the stopping rule and see which of the ten nearest neighbors it misses.",
      ) +
      `<div class="board"><aside class="panel stack">${sel(
        "Recorded query",
        "qid",
        s.qid,
        g.traces.map((t) => [t.queryId, "#" + t.queryId + " · " + t.label]),
      )}${seg("Minimum separation", "gap", s.gap, [0, 0.08, 0.16, 0.24])}${inp("Expansion limit · " + s.budget, "budget", s.budget, 'type="range" min="10" max="192"')}<p>A larger gap requires stronger evidence that the next candidate is too far away. Try 0.24 on #8620.</p></aside>
 <div class="stack">${stats([
   ["Radius hits", r.hits + " / 10", "By ID · " + r.idHits],
   ["Distances", f(r.calls)],
   ["Expansions", r.expansions],
   ["Median µs", f(r.medianUs, 2), r.medianUs ? "Recorded run" : "Unmeasured replay"],
 ])}
 <div class="panel two dark"><div id="walk">${drawWalk(r, n)}</div><div class="stack"><span class="eyebrow">Discovery tree · schematic</span><h2>Step <span id="counter">${n}</span> / ${r.expansions}</h2><p id="stepinfo">Node ${last.id} · ${last.calls} distances · ${last.hits} hits</p>${inp("Explore expansions", "step", n, 'type="range" min="1" max="' + r.expansions + '"')}<div class="row">${b("Animate walk", "play") + b("Show end", "step", r.expansions)}</div><p>Green nodes meet the radius. Orange marks the step. The final distance count includes ${r.tail.length} extra checks.</p></div></div>
 ${table(
   ["Search", "Within radius", "Distance calls", "Median µs"],
   [
     ["Your stop", r.hits, f(r.calls), f(r.medianUs, 2)],
     ["Fixed width 128", t.fixed.hits, f(t.fixed.calls), f(t.fixed.medianUs, 2)],
   ],
 )}</div></div>
 <section class="panel two"><div class="stack"><h2>Recall vs. tail latency</h2><p>14 configurations · 8,000 held-out queries each. Pick a recall floor to find the lowest observed 95th-percentile latency among eligible settings.</p>${seg(
   "Radius recall",
   "target",
   s.target,
   [
     [0.9, "90%"],
     [0.95, "95%"],
     [0.97, "97%"],
     [0.99, "99%"],
   ],
 )}<p>${rows.length ? `<b>${rows[0].family} · budget ${rows[0].budget} · gap ${rows[0].gap ?? "—"}</b><br>${pct(rows[0].radius_recall, 2)} recall · ${f(rows[0].p95_us, 1)} µs p95` : "No measured policy reached this target."}</p></div><div>${svg(595, 240, '<path d="M34 15V209H571" stroke="#899abd" fill="none"/><text x="44" y="18">100%</text><text x="49" y="233">Shorter</text><text x="486" y="233">Longer</text><text x="268" y="233">p95 time</text>' + g.holdout.map((x) => `<circle cx="${cx(x)}" cy="${y(x)}" r="${x === rows[0] ? 9 : 6}" fill="${x === rows[0] ? "#f15b2a" : rows.includes(x) ? "#304ccd" : "#a0abc8"}"><title>${x.family} · ${pct(x.radius_recall, 2)} · ${x.p95_us} µs</title></circle>`).join(""), "Measured recall plotted against tail time, eligible points in blue, chosen point orange")}</div></section>
 <details class="panel"><summary>Recorded settings and both recall definitions</summary>${table(
   ["Family", "Limit", "Gap", "Radius recall", "ID recall", "p95 µs"],
   g.holdout.map((x) => [
     x.family,
     x.budget,
     x.gap ?? "—",
     pct(x.radius_recall, 2),
     pct(x.id_recall, 2),
     f(x.p95_us, 1),
   ]),
 )}</details>`,
    label: "#" + s.qid + " · " + s.gap,
    metrics: {
      Query: s.qid,
      Hits: r.hits,
      Distances: r.calls,
      Expansions: r.expansions,
      "Median µs": f(r.medianUs, 2),
    },
    report: {
      hits: r.hits,
      steps: r.steps,
      calls: r.calls,
      medianUs: r.medianUs,
      fixed: r.fixed,
      neighbors: r.neighbors,
      holdout: g.holdout,
    },
  };
}
let ticker;
// Validate the complete public scenario before restoring a link.
function canRestore(s, int, object) {
  return (
    Object.hasOwn(names, s.corpus) &&
    queries.includes(s.query) &&
    [1, 10, 100].includes(s.k) &&
    int(s.hit, 0, s.k - 1) &&
    int(s.method, 0, 4) &&
    int(s.block, 0, 1000000) &&
    [1955, 8620, 9565, 1358, 1021].includes(s.qid) &&
    [0, 0.08, 0.16, 0.24].includes(s.gap) &&
    int(s.budget, 10, 192) &&
    int(s.step, 0, 192) &&
    [0.9, 0.95, 0.97, 0.99].includes(s.target)
  );
}
start({
  canRestore,
  brand: "Ranked Retrieval",
  icon: svg(
    34,
    34,
    '<circle cx="14" cy="14" r="10" stroke="#3551cf" stroke-width="4" fill="none"/><path d="M22 22l9 9" stroke="#ed6142" stroke-width="5"/><path d="M9 12h10m-10 5h6" stroke="#3551cf" stroke-width="2"/>',
    "Rank",
  ),
  tabs: [
    ["papers", "Paper search"],
    ["graph", "Vector search"],
  ],
  defaults: {
    tab: "papers",
    corpus: "scifact",
    query: queries[0],
    k: 10,
    hit: 0,
    method: 4,
    block: 0,
    qid: 8620,
    gap: 0.16,
    budget: 192,
    step: 0,
    target: 0.95,
  },
  method:
    "Browser text search uses native WebAssembly or JavaScript. Vector retrieval varies the stop point on five saved SIFT1M paths.",
  sources:
    '<p>Text search uses SciFact and NFCorpus indexes, with scores rounded to integer millionths. Each abstract preview contains up to 20 words. Graph recall counts neighbors within the reference tenth distance, allowing ties. ID recall checks exact membership.</p><div class="row"><a href="sources.txt">Sources and licensing</a> <a href="benchmark.json">Text benchmarks</a> <a href="graph.json">SIFT1M traces</a></div>',
  render(s) {
    clearInterval(ticker);
    return s.tab === "papers" ? papers(s) : vector(s);
  },
  ready(s, go) {
    if ($("#query"))
      $("#query").onsubmit = (ev) => {
        ev.preventDefault();
        go("query", $("#words").value);
      };
  },
  async act(s, k, v) {
    if (k === "query") {
      v = v.trim();
      if (!v) throw Error("Enter a term.");
      await search(s.corpus, v, 1, { timing: false });
      s.query = v;
    } else if (k === "play") {
      clearInterval(ticker);
      const path = replay(
        (await graph()).traces.find((x) => x.queryId === s.qid),
        s.gap,
        s.budget,
      );
      let i = 0;
      ticker = setInterval(
        () => {
          if (!$("#walk") || i === path.expansions) {
            clearInterval(ticker);
            return;
          }
          const t = path.steps[i++];
          $("#walk").innerHTML = drawWalk(path, i);
          $("#counter").textContent = i;
          $("#stepinfo").textContent =
            "Node " + t.id + " · " + t.calls + " distances · " + t.hits + " hits";
          $('[data-a="step"]').value = i;
          s.step = i;
        },
        Math.max(48, 4000 / path.expansions),
      );
      return false;
    } else s[k] = k === "corpus" ? v : +v;
    if (["query", "corpus", "k"].includes(k)) s.hit = 0;
    if (k !== "block") s.block = 0;
    if (k !== "step") s.step = 0;
  },
});

// One Tab stop for an arbitrarily long trace. The slider offers the same events.
document.addEventListener("keydown", (event) => {
  if (!event.target.matches('button[data-a="block"]')) return;
  const cells = all(".ribbon button"),
    j = cells.indexOf(event.target);
  const row = cells.filter((c) => c.offsetTop === cells[0].offsetTop).length;
  const next = {
    ArrowLeft: j - 1,
    ArrowRight: j + 1,
    ArrowUp: j - row,
    ArrowDown: j + row,
    Home: 0,
    End: cells.length - 1,
  }[event.key];
  if (!Number.isInteger(next)) return;
  event.preventDefault();
  const to = cells[clamp(next, 0, cells.length - 1)];
  to.focus({ preventScroll: true });
  to.click();
});
