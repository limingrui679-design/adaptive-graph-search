const id = (key) => document.getElementById(key);
const num = (x) => x.toLocaleString("en-US");
function cell(row, tag, value) {
  const td = document.createElement(tag);
  td.textContent = value;
  row.append(td);
  return td;
}
function draw(data) {
  const point = data[id("target").value];
  const adaptive = point.adaptive,
    comparator = point[id("method").value];
  const body = document.querySelector("#matrix tbody");
  body.replaceChildren();
  const labels = ["Fewer hits", "Same hits", "More hits"];
  comparator.counts.forEach((counts, r) => {
    const row = body.insertRow();
    cell(row, "th", labels[r]).scope = "row";
    counts.forEach((value) => {
      const td = cell(row, "td", num(value));
      td.style.background =
        "rgba(98,241,208," +
        (0.08 + 0.9 * Math.sqrt(value / comparator.queries)) +
        ")";
      if (value / comparator.queries > 0.13) td.style.color = "#092a2a";
    });
  });
  const saved = comparator.counts[1][0];
  id("saved").textContent = num(saved);
  id("share").textContent =
    ((100 * saved) / comparator.queries).toFixed(1) +
    "% of queries used fewer distance calculations and recovered the same number of neighbours.";
  id("loss").textContent =
    num(comparator.counts[0][0]) +
    " queries traded hits for fewer calls. " +
    num(comparator.counts[2][2]) +
    " recovered extra hits with more calls.";
  const stats = document.querySelector("#summary tbody");
  stats.replaceChildren();
  for (const [name, key, f] of [
    ["Radius recall@10", "recall", (x) => (100 * x).toFixed(2) + "%"],
    ["Mean distance calls", "distances", (x) => num(Math.round(x))],
    ["p95 query time", "p95", (x) => Math.round(x) + " µs"],
  ]) {
    const row = stats.insertRow();
    cell(row, "th", name).scope = "row";
    cell(row, "td", f(adaptive[key]));
    cell(row, "td", f(comparator[key]));
  }
}
fetch("paired.json")
  .then((r) => {
    if (!r.ok) throw Error("data");
    return r.json();
  })
  .then((data) => {
    for (const key of ["target", "method"])
      id(key).addEventListener("change", () => draw(data));
    draw(data);
  })
  .catch(() => {
    id("share").textContent =
      "Data unavailable. Open the benchmark report below.";
  });
