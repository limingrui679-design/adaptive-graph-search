// Exercise every supported selection and follow a non-default case into the evidence.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");
const release = require("../release.json");
const root = path.resolve(__dirname, "../public");
const live = process.argv.includes("--live");
const jobs = { search: ["papers", "graph"], quorum: ["lab"], education: ["campus"] };
const mime = {
  js: "text/javascript",
  html: "text/html",
  css: "text/css",
  json: "application/json",
  wasm: "application/wasm",
  png: "image/png",
  svg: "image/svg+xml",
  csv: "text/csv",
};
const server = http.createServer((req, res) => {
  const file = new URL(req.url, "http://localhost").pathname.slice(1) || "index.html";
  if (!Object.hasOwn(release.assets, file) || !/^[\w.-]+$/.test(file)) {
    res.writeHead(404);
    return res.end();
  }
  res.setHeader("Content-Type", mime[file.split(".").pop()] || "application/octet-stream");
  res.end(fs.readFileSync(path.join(root, file)));
});

async function exercise(tab) {
  const { measurements } = await import("./decision-data.js");
  const root = document.querySelector("#decision");
  const form = root.querySelector("form");
  const use = (key, value) => {
    const el = form.elements.namedItem(key);
    el.value = String(value);
    if (el.value !== String(value) || el.selectedOptions[0].disabled)
      throw new Error("invalid " + key);
    el.dispatchEvent(new Event("change", { bubbles: true }));
  };
  let count = 0;
  function verify(terms, values) {
    const headline = root.querySelector(".decision-result strong").textContent;
    const labels = [...root.querySelectorAll(".decision-row b")].map((s) => s.textContent);
    for (const term of terms)
      if (!headline.includes(term)) throw new Error(headline + " missing " + term);
    if (values && JSON.stringify(labels) !== JSON.stringify(values))
      throw new Error(labels + " expected " + values);
    if (document.documentElement.scrollWidth > innerWidth + 1) throw new Error("page overflow");
    count++;
  }
  const num = (x) => x.toLocaleString("en-US");
  if (tab === "papers") {
    measurements.papers.forEach((d, i) => {
      use("case", i);
      let total = 1;
      d.guaranteed_sets.forEach((ok, k) => {
        use("count", k);
        const expected =
          total === 1
            ? [ok ? "guarantee the winner" : "could still change"]
            : [ok + " of " + total + " subsets"];
        verify(
          expected,
          [d.early, d.late].map((x) => (x > 0 ? "+" : "−") + Math.abs(x).toFixed(3)),
        );
        total = (total * (d.order.length - k)) / (k + 1);
      });
    });
    use("case", 1);
    use("count", 1);
  }
  if (tab === "graph") {
    for (const d of measurements.graph) {
      use("budget", d.budget);
      for (const t of d.thresholds) {
        use("goal", t.k);
        const change = t.up - t.down;
        verify([num(Math.abs(change)) + (change < 0 ? " fewer" : " more")], [num(t.up), num(t.down)]);
      }
    }
    use("budget", 288);
    use("goal", 8);
  }
  if (tab === "lab") {
    for (const i of [0, 1]) {
      use("pick", i);
      for (let k = 192; k <= 384; k++) {
        use("limit", k);
        const counts = [192, 288].map((x) => Math.min(864, 9 * Math.max(k - x, 0)));
        verify(
          [counts[i] === 864 ? "All original" : num(864 - counts[i]) + " receipts"],
          counts.map((x) => x + " / 864"),
        );
      }
    }
    use("limit", 287);
    use("pick", 0);
  }
  if (tab === "campus") {
    for (const s of [0, 1]) {
      use("subset", s);
      for (let d = 0; d < 4; d++) {
        use("design", d);
        const row = measurements.campus[s * 4 + d];
        for (let i = 0; i <= 15; i++) {
          use("site", i);
          const h = i ? row.by_member[i - 1] : row.histogram;
          const n = h.reduce((a, b) => a + b, 0);
          verify(
            [num(h[3]) + " of " + num(n)],
            [(h[1] + 2 * h[2] + 3 * h[3]) / (3 * n), (h[2] + 3 * h[3]) / (3 * n), h[3] / n].map(
              (x) => (100 * x).toFixed(1) + "%",
            ),
          );
        }
      }
    }
    use("site", 11);
  }
  return { count, fields: Object.fromEntries(new FormData(form)) };
}
async function audit(b, origin, tab, w) {
  const p = await b.newPage({ viewport: { width: w, height: 820 } });
  const errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  await p.goto(origin + "#" + (tab === "campus" ? "lesson" : tab));
  if (tab === "campus") await p.locator('#decision a[href="#campus"]').click();
  const summary = p.locator("#decision summary");
  await summary.focus();
  await summary.press("Enter");
  await p.locator("#decision details[open] form").waitFor();
  const { count, fields } = await p.evaluate(exercise, tab);
  assert.equal(count, { papers: 19, graph: 30, lab: 386, campus: 128 }[tab]);
  const link = p.locator(".decision-links a").first();
  const [q] = await Promise.all([p.waitForEvent("popup"), link.click()]);
  q.on("pageerror", (e) => errors.push(e.message));
  await q.waitForLoadState();
  assert.equal(new URL(q.url()).origin, new URL(origin).origin);
  const eq = async (id, s) => assert.equal(await q.locator("#" + id).inputValue(), s);
  if (tab === "papers") {
    await eq("topic", "24");
    assert.equal(await q.locator('[data-release="3"]').getAttribute("aria-pressed"), "true");
  } else if (tab === "graph") {
    await eq("scale-budget", "288");
  } else if (tab === "lab") {
    await eq("case", "0");
    await eq("policy", "adaptive");
    await eq("start", "0");
  } else {
    await eq("population", "single");
    for (const attr of ['data-campus="11"', 'data-idx="3"'])
      assert.equal(await q.locator("[" + attr + "]").getAttribute("aria-pressed"), "true");
  }
  assert(await q.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
  await q.locator('header a[href*="view="]').first().click();
  await q.locator("#decision details[open] form").waitFor();
  assert.deepEqual(
    await q.locator("#decision form").evaluate((f) => Object.fromEntries(new FormData(f))),
    fields,
  );
  assert.deepEqual(errors, []);
  await q.close();
  await p.close();
  console.log(tab, w, count, "settings, evidence and return state passed");
}
(async () => {
  let browser;
  try {
    if (!live) await new Promise((done) => server.listen(0, "127.0.0.1", done));
    const origin = live ? release.live + "/" : "http://127.0.0.1:" + server.address().port + "/";
    browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || "chrome" });
    for (const tab of jobs[release.key])
      for (const width of [320, 1280]) await audit(browser, origin, tab, width);
  } finally {
    await browser?.close();
    if (server.listening) server.close();
  }
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
