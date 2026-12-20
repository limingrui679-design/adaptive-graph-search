"use strict";
const el = (id) => document.getElementById(id);
const fmt = (v) => (v > 1e-9 ? "+" : v < -1e-9 ? "−" : "") + Math.abs(v).toFixed(3);
const pct = (v) => (100 * v).toFixed(1) + "%";
const showGrade = (v) => (v === null ? "–" : v);
const gradeName = (v) => (v === null ? "unjudged" : "grade " + v);
const queryArms = ["Keywords", "With question"];
const dates = ["10 April", "1 May", "19 May", "19 June"];
let release = 4,
  topic = 26;
const subset = () => window.releases.filter((r) => r.strategy === el("strategy").value);
const rangeLabel = (v) => fmt(v[0]) + " to " + fmt(v[1]);
const verdict = (v) => (v > 1e-9 ? "question ahead" : v < -1e-9 ? "keywords ahead" : "tie");

function drawRank(list, arm, sel) {
  return (
    '<div class="slots"><span class="ranklabel">' +
    queryArms[arm] +
    "</span>" +
    list
      .map(([uid, a, b], i) => {
        const index = arm * 10 + i;
        return (
          '<button type="button" class="slot ' +
          (a !== b ? "add" : "") +
          '" aria-pressed="' +
          (index === sel) +
          '" data-slot="' +
          index +
          '" aria-description="' +
          queryArms[arm] +
          ", rank " +
          (i + 1) +
          ", " +
          gradeName(a) +
          " to " +
          gradeName(b) +
          '"><span>' +
          showGrade(a) +
          "</span><b>" +
          showGrade(b) +
          "</b></button>"
        );
      })
      .join("") +
    "</div>"
  );
}
function selectSlot(i) {
  const arm = Math.floor(i / 10),
    pos = i % 10;
  const [uid, a, b] = subset()[release - 1].ranks[topic - 1][arm][pos];
  el("ranks")
    .querySelectorAll("button")
    .forEach((button) => button.setAttribute("aria-pressed", Number(button.dataset.slot) === i));
  el("detail").innerHTML =
    "<code>" +
    uid +
    "</code> · " +
    queryArms[arm] +
    ", rank " +
    (pos + 1) +
    " · " +
    gradeName(a) +
    " → " +
    gradeName(b) +
    ".";
}
function chart(r) {
  const data = r.topics[topic - 1],
    arms = r.ranks[topic - 1];
  const limit = Math.max(
    0.1,
    Math.ceil(10 * Math.max(...[...data.early_bounds, ...data.late_bounds].map(Math.abs))) / 10,
  );
  const coord = (x) => 50 + (50 * x) / limit;
  const line = (key, title) => {
    const [a, b] = data[key + "_bounds"],
      value = data[key][2];
    return (
      '<div class="plotrow"><b>' +
      title +
      '</b><div class="track" aria-hidden="true"><span class="band ' +
      (b < 0 ? "minus" : "") +
      '" style="left:' +
      coord(a) +
      "%;width:" +
      (coord(b) - coord(a)) +
      '%"></span><span class="point ' +
      (value < 0 ? "minus" : "") +
      '" style="left:' +
      coord(value) +
      '%"></span></div><strong>' +
      fmt(value) +
      '</strong></div><div class="description">' +
      verdict(value) +
      " · possible range " +
      rangeLabel([a, b]) +
      " · " +
      data[key + "_known"] +
      " of " +
      data.union +
      " pairs judged</div>"
    );
  };
  el("headline").innerHTML =
    "<b>Topic " +
    topic +
    " · " +
    (data.flip
      ? "The winner changed."
      : data.tie_change
        ? "One score was tied."
        : "The outcome held.") +
    "</b> " +
    (data.late_certain
      ? "The remaining grades cannot change the winner."
      : data.late_bounds.every((x) => x === 0)
        ? "The rankings have equal gain under every completion."
        : "The remaining grades leave the outcome open.");
  el("plot").innerHTML =
    '<div class="plotrow axis"><small>Difference</small><span><b>← Keywords</b><b>With question →</b></span><strong>Δ nDCG</strong></div>' +
    line("early", "Original") +
    line("late", "Later");
  const first = arms.flat().findIndex(([, a, b]) => a !== b);
  const choice = Math.max(0, first);
  el("ranks").innerHTML = arms.map((a, i) => drawRank(a, i, choice)).join("");
  selectSlot(choice);
}
function queue(r) {
  const selected = r.queues.filter((row) => row.percent === Number(el("budget").value));
  const { pool, budget } = selected[0];
  el("question").textContent =
    "Review " +
    budget +
    " of " +
    pool +
    " missing topic–document pairs across this release. How much uncertainty can each queue remove?";
  el("queue").innerHTML =
    selected
      .map((q) => {
        const caption = {
          gap: "Rank gap",
          rank: "Best rank",
          uniform: "Uniform",
        }[q.policy];
        return (
          '<div class="qrow"><strong>' +
          caption +
          '</strong><div class="bar" aria-hidden="true"><span style="width:' +
          pct(q.width) +
          '"><span style="width:' +
          pct(q.actual_width / q.width) +
          '"></span></span></div><span>' +
          pct(q.actual_width) +
          " of " +
          pct(q.width) +
          " possible</span></div>"
        );
      })
      .join("") +
    '<p class="description">The rank gap queue contains ' +
    selected[0].available +
    " later judgments. The best rank queue contains " +
    selected[1].available +
    ".</p>";
}
function render(focus = false) {
  const all = subset(),
    r = all[release - 1];
  el("rounds").innerHTML = all
    .map(
      (row) =>
        '<button type="button" data-release="' +
        row.release +
        '" aria-pressed="' +
        (row.release === release) +
        '"><small>' +
        dates[row.release - 1] +
        " 2020</small><strong>Round " +
        row.release +
        "</strong><span>" +
        row.flip +
        " of " +
        row.n +
        " reversed</span></button>",
    )
    .join("");
  if (focus) el("rounds").children[release - 1].focus({ preventScroll: true });
  el("topic").replaceChildren(
    ...r.topics.map(
      (t) =>
        new Option(
          "Topic " + t.topic + (t.flip ? " · reversal" : t.tie_change ? " · tie change" : ""),
          t.topic,
        ),
    ),
  );
  el("topic").value = topic;
  chart(r);
  queue(r);
  el("rollup").textContent =
    r.documents.toLocaleString("en-US") +
    " unique document IDs. The later pool adds " +
    (r.late_known - r.early_known) +
    " judgments across the two top-ten lists for " +
    r.n +
    " topics. " +
    r.remaining +
    " topic–document pairs remain ungraded.";
  el("facts").innerHTML =
    "<div><b>" +
    fmt(r.early[2]) +
    " → " +
    fmt(r.late[2]) +
    "</b><span>Mean advantage of appending the question</span></div><div><b>" +
    r.early_certain +
    " → " +
    r.late_certain +
    "</b><span>Topics with a winner under every possible completion</span></div><div><b>" +
    rangeLabel(r.late_bounds) +
    "</b><span>Possible later mean difference</span></div>";
}
el("rounds").onclick = (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  release = Number(b.dataset.release);
  topic = subset()[release - 1].topics.find((t) => t.flip)?.topic || 1;
  render(true);
};
el("strategy").onchange = () => render();
el("topic").onchange = () => {
  topic = Number(el("topic").value);
  chart(subset()[release - 1]);
};
el("budget").onchange = () => queue(subset()[release - 1]);
el("ranks").onclick = (e) => {
  const b = e.target.closest("button");
  if (b) selectSlot(Number(b.dataset.slot));
};
el("next").onclick = () => {
  const turns = subset().flatMap((r) =>
    r.topics.filter((t) => t.flip).map((t) => [r.release, t.topic]),
  );
  [release, topic] = turns.find(([i, j]) => i > release || (i === release && j > topic)) || turns[0];
  render();
};
const initial = new URLSearchParams(location.search);
const sourceRelease = subset().find((r) => r.release === Number(initial.get("release")));
if (sourceRelease?.topics.some((x) => x.topic === Number(initial.get("topic")))) {
  release = sourceRelease.release;
  topic = Number(initial.get("topic"));
}
render();
el("ranks").addEventListener("keydown", (e) => {
  const b = e.target.closest("button");
  if (!b || e.altKey || e.metaKey || e.ctrlKey) return;
  const delta = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -10, ArrowDown: 10 }[e.key];
  if (delta === undefined) return;
  e.preventDefault();
  const i = Number(b.dataset.slot) + delta;
  const target = el("ranks").querySelector('[data-slot="' + i + '"]');
  if (target) {
    target.focus();
    selectSlot(i);
  }
});

// Only carry numeric selections back to the study that opened this trace.
const home = document.querySelector('a[href="./#papers"]');
const selection = new URLSearchParams(new URLSearchParams(location.search).get("from") || "");
if (home && selection.get("view") === "papers") {
  const back = new URL("./#papers", location.href);
  back.searchParams.set("view", "papers");
  for (const field of "case count".split(" ")) {
    const value = selection.get(field);
    if (/^\d{1,3}$/.test(value)) back.searchParams.set(field, value);
  }
  home.href = back.href;
}
