// Run the same tests against this directory or the exact published release.
const { chromium } = require("playwright"),
  fs = require("node:fs"),
  A = require("node:assert/strict");
const http = require("node:http"),
  path = require("node:path");
process.chdir(__dirname);
const o = require("./release.json"),
  name = o.key,
  live = process.argv.includes("--live"),
  root = "public/";
const tag = ".artifacts/" + (live ? "deployed" : "preview");
fs.mkdirSync(".artifacts", { recursive: true });
let url = o.live + "/";
const allowed = new Set(Object.keys(o.assets));
const types = {
  ".html": "text/html",
  ".png": "image/png",
  ".css": "text/css",
  ".js": "text/javascript",
  ".wasm": "application/wasm",
  ".bin": "application/octet-stream",
  ".json": "application/json",
  ".txt": "text/plain",
  ".csv": "text/csv",
};
const preview = http.createServer((req, res) => {
  const file = new URL(req.url, "http://localhost/").pathname.slice(1) || "index.html";
  if (!allowed.has(file) || !/^[-a-zA-Z0-9_.]+$/.test(file)) {
    res.writeHead(404);
    return res.end();
  }
  res.writeHead(200, {
    "content-type": types[path.extname(file)] || "application/octet-stream",
    "Cache-Control": "no-store",
  });
  res.end(fs.readFileSync(root + file));
});
const links = o.repos.map((x) => "https://github.com/" + x.name + "/tree/main/product");
async function assertLinks(p) {
  const tab = await p.locator("nav .active").getAttribute("data-v");
  A(Object.hasOwn(o.tabs, tab));
  const a = p.locator("header .repo-link");
  A(await a.isVisible());
  A.equal(await a.getAttribute("href"), links[o.tabs[tab]]);
  A.deepEqual(
    await p.locator("footer .repo-link").evaluateAll((xs) => xs.map((x) => x.href)),
    links,
  );
  A.deepEqual(
    await p
      .locator('#sources details a[href*="/tree/"]')
      .evaluateAll((xs) => xs.map((x) => x.href)),
    o.repos.map((x) => "https://github.com/" + x.name + "/tree/" + x.revision),
  );
}

const checkDelivery = require("./delivery.cjs");
const res = { url, entries: [], tests: {}, errors: [], files: {}, delivery: {} };
async function test(b, w) {
  const p = await b.newPage({
    viewport: { width: w, height: w < 500 ? 885 : 950 },
    locale: "en-US",
    acceptDownloads: true,
    reducedMotion: "reduce",
  });
  p.setDefaultTimeout(30000);
  const rec = (res.tests[w] = { views: [] }),
    l = (s) => p.locator(s),
    a = (k) => l('[data-a="' + k + '"]'),
    delay = async () => {
      await p.waitForFunction(
        () => document.querySelector("main")?.getAttribute("aria-busy") === "false",
      );
      await p.waitForTimeout(60);
    };
  const btn = (k, v) =>
    v == null ? a(k).first() : l('[data-a="' + k + '"][data-v="' + v + '"]').first();
  const click = async (k, v) => {
      await btn(k, v).click();
      await delay();
    },
    choose = async (k, v) => {
      await a(k).first().selectOption(String(v));
      await delay();
    },
    fill = async (s, x) => l(s).first().fill(String(x)),
    txt = async () => l("main").innerText(),
    check = async (t) => A((await txt()).includes(t), t + " missing");
  const view = async (t) => {
    await delay();
    await p.waitForFunction(() => !!document.querySelector("main h1"));
    A(!/This view could not load/.test(await txt()), "bad page");
    const r = await p.evaluate(() => [
      document.body.scrollWidth,
      document.documentElement.scrollWidth,
    ]);
    A(Math.max(...r) <= w + 1, t + " overflow " + r);
    await assertLinks(p);
    rec.views.push(t);
  };
  const dl = async () => {
    let [d] = await Promise.all([p.waitForEvent("download"), a("_export").click()]);
    const x = JSON.parse(fs.readFileSync(await d.path()));
    A(x.sourceSnapshots?.length === o.repos.length);
    A(x.state && x.metrics && x.results);
    return x;
  };
  p.on("pageerror", (err) => res.errors.push([w, err.message.slice(0, 212)]));
  p.on("response", (r) => {
    if (r.url().startsWith(url) && r.status() >= 400)
      res.errors.push([w, r.status(), r.url().slice(0, 155)]);
  });
  try {
    const nav = await p.goto(url, { waitUntil: "domcontentloaded", timeout: 55000 });
    A(nav.ok());
    await view("home");
    rec.head = await l("main h1").first().innerText();
    if (w === 390 || w === 1440) await p.screenshot({ path: tag + "-" + w + ".png" });
    if (w === 390 || w === 1440) {
      const { default: checkStudy } = await import("./validation/browser.mjs");
      rec.validation = await checkStudy(p, true);
      await p.evaluate(() => window.scrollTo(0, 0));
    }
    const tabs = await a("_tab").evaluateAll((v) =>
      v.filter((t) => t.closest("nav")).map((b) => b.dataset.v),
    );
    A.deepEqual(tabs, Object.keys(o.tabs));
    for (const tab of tabs.slice(1)) {
      await click("_tab", tab);
      await view(tab);
      if (w === 1440) {
        const z = await dl();
        A(z.state.tab === tab);
      }
    }
    await click("_tab", tabs[0]);
    if (w === 390 || w === 1440) {
      await click("_save");
      await click("_vault");
      A.equal(await l("dialog:visible").count(), 1);
      A((await l(".vault").innerText()).includes("Same recorded inputs"));
      await p.keyboard.press("Escape");
      await p.waitForFunction(() => document.activeElement?.dataset.a === "_vault");
      await click("_vault");
      await click("_load", 0);
      const x = await dl();
      A.equal(x.differences.length, 1);
      A.deepEqual(x.differences[0].context, []);
      A.deepEqual(x.differences[0].controls, []);
      A(
        Object.values(x.differences[0].deltas).every(
          (x) => !x.startsWith("+") && !x.startsWith("−"),
        ),
      );
      rec.report = x.metrics;
      await click("_reset");
      await require("./exercise.cjs")({
        p,
        rec,
        l,
        a,
        click,
        choose,
        fill,
        txt,
        check,
        dl,
        delay,
        A,
        btn,
        view,
        w,
      });
      await click("_vault");
      await click("_remove", 0);
      await click("_close");
      await click("_reset");
      await p.goto(url + "#" + tabs[1]);
      await p.reload();
      await view("deep-link");
      A.equal(await l("nav .active").getAttribute("data-v"), tabs[1]);
      // Check the public snapshot through the actual share control. No private inputs.
      await p.evaluate(() =>
        Object.defineProperty(navigator, "clipboard", {
          configurable: true,
          value: {
            writeText: async (value) => {
              window.savedScenario = value;
            },
          },
        }),
      );
      const preset = await dl();
      await click("_vault");
      await click("_share");
      const shareLink = new URL(await p.evaluate(() => window.savedScenario));
      A.equal(shareLink.search, "");
      A.equal(shareLink.origin, new URL(url).origin);
      A(shareLink.hash.startsWith("#" + tabs[1] + "?s="));
      await p.goto("about:blank");
      await p.goto(shareLink.href, { waitUntil: "load", timeout: 45000 });
      await view("restored");
      const restored = await dl();
      A.deepEqual(restored.state, preset.state);
      A.deepEqual(restored.metrics, preset.metrics);
      rec.restored = true;
    }
    if (w === 1024) {
      const names = fs
        .readdirSync(root, { recursive: true })
        .filter((f) => fs.statSync(root + f).isFile() && !f.startsWith("."));
      for (let i = 0; i < names.length; i += 4)
        await Promise.all(
          names.slice(i, i + 4).map(async (f) => {
            let r = await p.request.get(url + f, { timeout: 35000, maxRetries: 2 });
            A.equal(r.status(), 200, f);
            const record = checkDelivery(f, fs.readFileSync(root + f), await r.body(), live);
            A.equal(record.source, o.assets[f], f + " manifest");
            res.delivery[f] = record;
            res.files[f] = record.source;
          }),
        );
    }
  } catch (ex) {
    res.errors.push([w, ex.stack.split("Call log:")[0].slice(0, 320)]);
    await p.screenshot({ path: tag + "-error-" + w + ".png" }).catch(() => {});
  } finally {
    await p.close();
  }
}
async function main() {
  if (!live) {
    await new Promise((resolve, reject) =>
      preview.once("error", reject).listen(0, "127.0.0.1", resolve),
    );
    url = "http://127.0.0.1:" + preview.address().port + "/";
  }
  res.url = url;
  const b = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || "chrome" });
  try {
    await Promise.all([320, 390, 768, 1024, 1440].map((w) => test(b, w)));
    // A fresh context must load the right project without a previous visit.
    for (const tab of Object.keys(o.tabs)) {
      const p = await b.newPage({ viewport: { width: 414, height: 880 }, reducedMotion: "reduce" });
      try {
        const issues = [];
        p.on("pageerror", (e) => issues.push(e.message));
        const r = await p.goto(url + "#" + tab, { waitUntil: "domcontentloaded", timeout: 45000 });
        A(r.ok());
        await p.waitForSelector("main[aria-busy=false] h1");
        A.equal(await p.locator("nav .active").getAttribute("data-v"), tab);
        await assertLinks(p);
        const guide = p.locator(".study-guide");
        await guide.locator("summary").focus();
        await p.keyboard.press("Enter");
        A(await guide.locator("p").isVisible());
        const button = p.locator(".plot-switch:visible").first();
        if (await button.count()) {
          await button.click();
          A.equal(await button.getAttribute("aria-pressed"), "true");
          A(
            await p
              .locator(".plot-frame.magnified")
              .first()
              .evaluate((el) => el.scrollWidth > el.clientWidth),
          );
          await button.click();
          A.equal(await button.getAttribute("aria-pressed"), "false");
        }
        const save = p.locator("header [data-a=_save]");
        await save.focus();
        await p.keyboard.press("Enter");
        A(await save.evaluate((el) => el === document.activeElement));
        await p.locator("header [data-a=_vault]").click();
        A((await p.locator(".vault").innerText()).includes("Same recorded inputs"));
        await p.keyboard.press("Escape");
        A.equal(await p.locator("dialog").isVisible(), false);
        if (tab === "papers") {
          const events = p.locator(".ribbon button");
          A.equal(await p.locator(".ribbon [tabindex='0']").count(), 1);
          await events.first().focus();
          await p.keyboard.press("End");
          await p.waitForFunction(
            () => document.activeElement === document.querySelector(".ribbon button:last-child"),
          );
          await p.keyboard.press("Home");
          await p.waitForFunction(
            () => document.activeElement === document.querySelector(".ribbon button:first-child"),
          );
        }
        await p.locator("#sources summary").click();
        A((await p.locator("#sources details").getAttribute("open")) !== null);
        A.equal(await p.evaluate(() => document.documentElement.scrollWidth), 414);
        A.deepEqual(issues, []);
        res.entries.push({ tab, title: await p.locator("main h1").first().innerText() });
      } finally {
        await p.close();
      }
    }
  } finally {
    await b.close();
  }
  A.deepEqual(res.files, o.assets, "Browser files differ from the release manifest");
}
main()
  .catch((err) => res.errors.push([0, err.stack?.slice(0, 440) ?? String(err)]))
  .finally(() => {
    if (preview.listening) preview.close();
    res.verified = !res.errors.length;
    fs.writeFileSync(tag + ".json", JSON.stringify(res, null, 2));
    console.log(
      name,
      res.verified ? "passed" : "failed",
      res.entries.length,
      "direct links,",
      Object.keys(res.files).length,
      "files",
      JSON.stringify(res.errors).slice(0, 1250),
    );
    if (!res.verified) process.exitCode = 1;
  });
