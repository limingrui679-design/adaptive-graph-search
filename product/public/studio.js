import { showDecision } from "./decision.js";
import { plans, compare, describeKey } from "./comparison.js";
import cfg from "./config.js";
export const $ = (s) => document.querySelector(s),
  all = (s) => [...document.querySelectorAll(s)],
  e = (x) =>
    String(x ?? "").replace(
      /[&<>"']/g,
      (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
    ),
  f = (n, d = 0) =>
    n == null || !Number.isFinite(+n)
      ? "—"
      : (+n).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }),
  pct = (n, d = 1) => f(100 * n, d) + "%",
  delta = (n, d = 0) => (n > 0 ? "+" : "") + f(n, d),
  sum = (a) => a.reduce((v, x) => v + x, 0),
  clamp = (x, l, h) => Math.min(h, Math.max(l, x)),
  valid = (v, list) => (list.includes(v) ? v : list[0]);
export function num(v, min, max, integer = true) {
  if (
    v === "" ||
    !Number.isFinite(+v) ||
    +v < min ||
    +v > max ||
    (integer && !Number.isInteger(+v))
  )
    throw Error(
      "Choose " + (integer ? "a whole number " : "a value ") + "from " + min + " to " + max + ".",
    );
  return +v;
}
const item = (x) => (Array.isArray(x) ? x : [x, x]);
export const b = (t, a, v = "", cls = "", extra = "") =>
  '<button type="button" class="' +
  cls +
  '" data-a="' +
  a +
  '" data-v="' +
  e(v) +
  '" ' +
  extra +
  ">" +
  t +
  "</button>";
export const sel = (title, a, v, options, attr = "") =>
  "<label>" +
  title +
  '<select data-a="' +
  a +
  '" ' +
  attr +
  ">" +
  options
    .map(item)
    .map(
      ([x, t]) =>
        '<option value="' +
        e(x) +
        '" ' +
        (String(x) === String(v) ? "selected" : "") +
        ">" +
        e(t) +
        "</option>",
    )
    .join("") +
  "</select></label>";
export const inp = (title, a, v, attr = "") =>
  "<label>" + title + '<input data-a="' + a + '" value="' + e(v) + '" ' + attr + "></label>";
export const seg = (title, a, v, options) =>
  '<div class="label">' +
  e(title) +
  '<div class="seg" role="group" aria-label="' +
  e(title) +
  '">' +
  options
    .map(item)
    .map(([x, t]) => b(e(t), a, x, "", 'aria-pressed="' + (String(v) === String(x)) + '"'))
    .join("") +
  "</div></div>";
export const stats = (items) =>
  '<div class="stats">' +
  items
    .map(
      ([t, v, s]) =>
        "<div><small>" +
        e(t) +
        "</small><b>" +
        e(v) +
        "</b>" +
        (s ? "<small>" + e(s) + "</small>" : "") +
        "</div>",
    )
    .join("") +
  "</div>";
export const table = (headers, rows, cls = "") =>
  '<div class="scroll ' +
  cls +
  '" tabindex="0"><table><thead><tr>' +
  headers.map((t) => '<th scope="col">' + e(t) + "</th>").join("") +
  "</tr></thead><tbody>" +
  rows
    .map(
      (row) =>
        "<tr" +
        (row.on ? ' class="on"' : "") +
        ">" +
        row.map((t) => "<td>" + t + "</td>").join("") +
        "</tr>",
    )
    .join("") +
  "</tbody></table></div>";
export const bar = (title, x, max, label, color = "var(--accent)") =>
  '<div class="bar"><span>' +
  e(title) +
  '</span><span class="track"><i style="width:' +
  clamp((x / (max || 1)) * 100, 0, 100) +
  "%;background:" +
  color +
  '"></i></span><b>' +
  e(label) +
  "</b></div>";
export function svg(w, h, inside, label) {
  return (
    '<svg xmlns="http://www.w3.org/2000/svg" class="chart" viewBox="0 0 ' +
    w +
    " " +
    h +
    '"' +
    (label
      ? ' role="' +
        (inside.includes('role="button"') ? "group" : "img") +
        '" aria-label="' +
        e(label) +
        '"'
      : ' aria-hidden="true"') +
    ">" +
    inside +
    "</svg>"
  );
}
export function chart(sets, labels, desc, height = 220, zero = true) {
  const width = 620,
    values = sets.flatMap((v) => v[0]).filter(Number.isFinite),
    lo = Math.min(...values, zero ? 0 : Infinity),
    hi = Math.max(...values, zero ? 0 : -Infinity),
    n = Math.max(...sets.map((x) => x[0].length)),
    x = (i) => 76 + (493 * i) / Math.max(1, n - 1),
    y = (v) => height - 42 - ((v - lo) / (hi - lo || 1)) * (height - 63);
  if (!values.length) return "<p>No observations yet.</p>";
  let inside = [0, 0.5, 1]
    .map((k) => {
      let v = lo + k * (hi - lo);
      return (
        '<path d="M72 ' +
        y(v) +
        'H585" stroke="var(--line)"/><text x="65" y="' +
        (y(v) + 5) +
        '" text-anchor="end">' +
        (Math.abs(v) > 9999 ? f(v / 1000, 1) + "k" : f(v, hi - lo < 5 ? 2 : 0)) +
        "</text>"
      );
    })
    .join("");
  inside += labels
    .map(
      ([i, l]) =>
        '<text x="' + x(i) + '" y="' + (height - 6) + '" text-anchor="middle">' + e(l) + "</text>",
    )
    .join("");
  for (const [a, color, dashed] of sets) {
    let d = "";
    a.forEach((v, i) => {
      if (Number.isFinite(v))
        d += (i && Number.isFinite(a[i - 1]) ? "L" : "M") + x(i) + " " + y(v) + " ";
    });
    inside +=
      '<path d="' +
      d +
      '" fill="none" stroke="' +
      color +
      '" stroke-width="3.1" stroke-linejoin="round" ' +
      (dashed ? 'stroke-dasharray="7 4"' : "") +
      "/>";
    if (n <= 30)
      inside += a
        .map((v, i) =>
          Number.isFinite(v)
            ? '<circle cx="' +
              x(i) +
              '" cy="' +
              y(v) +
              '" fill="' +
              color +
              '" r="3.7"><title>' +
              e(v) +
              "</title></circle>"
            : "",
        )
        .join("");
  }
  return svg(width, height, inside, desc);
}
export const intro = (label, title, desc = "") =>
  '<div class="intro"><span class="eyebrow">' +
  e(label) +
  "</span><h1>" +
  title +
  "</h1>" +
  (desc ? "<p>" + desc + "</p>" : "") +
  "</div>";
export const get = async (file) => {
  const res = await fetch(file);
  if (!res.ok) throw Error("Could not load " + file);
  return res.json();
};
let timer;
export function toast(msg) {
  clearTimeout(timer);
  $("#toast").textContent = msg;
  timer = setTimeout(() => ($("#toast").textContent = ""), 3600);
}
export function download(data, name, type = "application/json") {
  const url = URL.createObjectURL(
      new Blob([typeof data === "string" ? data : JSON.stringify(data, null, 2)], { type }),
    ),
    a = document.createElement("a");
  a.download = name;
  a.href = url;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
const copy = structuredClone,
  encode = (s) =>
    btoa(unescape(encodeURIComponent(JSON.stringify(s))))
      .replaceAll("/", "_")
      .replaceAll("+", "-")
      .replaceAll("=", ""),
  decode = (s) =>
    JSON.parse(decodeURIComponent(escape(atob(s.replaceAll("_", "/").replaceAll("-", "+")))));
// Preserve coordinates and label spacing on dense figures. A compact figure
// keeps the full overview; the user can opt into a larger, pannable view.
const plotObserver = new ResizeObserver((entries) => {
  for (const { target } of entries) {
    const host = target.parentElement;
    if (!host?.classList.contains("plot-frame")) continue;
    const width = target.viewBox.baseVal.width,
      px = target.getBoundingClientRect().width;
    if (!width || !px) continue;
    target.style.setProperty("--plot-size", Math.min(23, Math.max(14, (11.5 * width) / px)) + "px");
    const large = host.classList.contains("magnified");
    const clipped = host.scrollWidth > host.clientWidth + 2;
    if (clipped) {
      host.tabIndex = 0;
      host.setAttribute("aria-label", "Scrollable figure");
      host.setAttribute("role", "region");
    } else {
      host.removeAttribute("tabindex");
      host.removeAttribute("role");
      host.removeAttribute("aria-label");
    }
    const action = host.nextElementSibling;
    action.hidden = !large && px >= width * 0.94;
    action.textContent = large ? "Fit figure" : "Enlarge figure";
  }
});
function layoutPlots(root) {
  plotObserver.disconnect();
  for (const svg of root.querySelectorAll("svg.chart")) {
    const w = svg.viewBox.baseVal.width;
    if (w < 280 || !svg.querySelector("text")) continue;
    const frame = document.createElement("div"),
      box = document.createElement("div"),
      button = document.createElement("button");
    frame.className = "plot-frame";
    box.className = "plot-tools";
    frame.style.setProperty("--plot-width", w + "px");
    frame.style.setProperty("--read-width", Math.ceil(w * 0.51) + "px");
    button.type = "button";
    button.className = "plot-switch";
    button.hidden = true;
    button.setAttribute("aria-pressed", "false");
    svg.replaceWith(box);
    box.append(frame, button);
    frame.append(svg);
    button.addEventListener("click", () => {
      const large = frame.classList.toggle("magnified");
      button.setAttribute("aria-pressed", String(large));
      button.textContent = large ? "Fit figure" : "Enlarge figure";
      if (!large) frame.scrollLeft = 0;
    });
    plotObserver.observe(svg);
  }
}
export function start(opts) {
  const { defaults, tabs, act, render } = opts,
    id = "scenario-v1-" + cfg.key;
  let S = copy(defaults),
    out = {},
    recent = [],
    run = 0,
    changed = false;
  // Treat saved runs as local input. A partial write must never break boot.
  function usable(r) {
    return (
      r &&
      typeof r.label === "string" &&
      Number.isFinite(Date.parse(r.time)) &&
      r.metrics &&
      typeof r.metrics === "object" &&
      r.state &&
      Object.hasOwn(plans, r.state.tab) &&
      Object.keys(defaults).every((k) => Object.hasOwn(r.state, k))
    );
  }
  function tab() {
    return tabs.find(([k]) => k === S.tab) || tabs[0];
  }
  const publicRun = (v) => {
    const int = (n, lo, hi) => Number.isInteger(n) && n >= lo && n <= hi;
    const object = (x) => x !== null && typeof x === "object" && !Array.isArray(x);
    try {
      return (
        object(v) &&
        Object.keys(v).length === Object.keys(defaults).length &&
        Object.keys(defaults).every((k) => Object.hasOwn(v, k)) &&
        tabs.some(([id]) => id === v.tab) &&
        opts.canRestore(v, int, object) === true
      );
    } catch {
      return false;
    }
  };
  function restore() {
    S = copy(defaults);
    const [hash, code] = location.hash.slice(1).split("?s=");
    S.tab = (tabs.find((t) => t[0] === hash) || tabs[0])[0];
    if (code && code.length < 28000) {
      try {
        const raw = decode(code);
        if (publicRun(raw) && raw.tab === S.tab) {
          for (const k of Object.keys(defaults)) if (Object.hasOwn(raw, k)) S[k] = raw[k];
        } else toast("This link is incomplete. The example is ready.");
      } catch {
        toast("Using the original example.");
      }
    }
  }
  try {
    recent = JSON.parse(localStorage.getItem(id) || "[]");
    recent = Array.isArray(recent) ? recent.filter(usable).slice(0, 10) : [];
  } catch {}
  const dlg = $("#library"),
    root = $("#work");
  // The live source follows the current experiment. Provenance links stay pinned.
  const sourceLink = ([repo, revision, url]) => url.slice(0, -revision.length) + "main/product";
  function codeLink(item, compact) {
    const label = compact ? "GitHub" : item[0];
    return (
      '<a class="repo-link" href="' +
      e(sourceLink(item)) +
      '" target="_blank" rel="noopener noreferrer" aria-label="View ' +
      e(item[0]) +
      ' source on GitHub (opens a new tab)">' +
      e(label) +
      "</a>"
    );
  }
  const repositoryBar =
    '<div class="source-row"><strong>Source code</strong>' +
    cfg.sources.map((item) => codeLink(item, false)).join("") +
    "</div>";
  $("#sources").innerHTML =
    repositoryBar +
    '<details><summary>Data, methods &amp; downloads</summary><div class="stack">' +
    opts.sources +
    '<div class="linkrow">' +
    cfg.sources
      .map(
        ([n, h, u]) =>
          '<a target="_blank" rel="noopener" href="' +
          u +
          '">' +
          n +
          " · " +
          h.slice(0, 7) +
          "</a>",
      )
      .join("") +
    "</div><p>Saved runs stay in this browser. The report contains the active settings, results and source versions.</p></div></details>";
  const guide = document.createElement("details");
  guide.className = "study-guide";
  root.after(guide);
  let oldTab;
  function nav() {
    showDecision(S.tab);
    const activeEl = document.activeElement;
    const currentControl = activeEl.closest("#nav") ? activeEl.dataset.a : "";
    if (oldTab !== S.tab) {
      oldTab = S.tab;
      guide.open = false;
      const plan = plans[S.tab];
      guide.innerHTML =
        "<summary><strong>Try a comparison</strong><span>" +
        e(plan.title) +
        "</span></summary><p>" +
        e(plan.tip) +
        "</p>";
    }

    const active = cfg.sources[cfg.experiments[S.tab] ?? 0];
    $("#nav").innerHTML =
      '<div class="top"><div class="brand-row"><a class="identity" href="#' +
      tabs[0][0] +
      '">' +
      opts.icon +
      e(opts.brand || cfg.name) +
      "</a>" +
      '<div class="study-links"><button type="button" class="study-trigger" data-study-open="head" aria-haspopup="dialog" aria-label="Open study · Which searches deserve more time?"><svg viewBox="0 0 22 18" aria-hidden="true" width="19" height="18"><path d="M2 4h17M4 9h11M8 14h12" stroke="currentColor" stroke-width="1.6"/><path d="M12 1v6M7 6v6M17 11v6" stroke="currentColor" stroke-width="3"/></svg>Study</button>' +
      codeLink(active, true) +
      "</div>" +
      '</div><nav class="tabs" aria-label="Experiments">' +
      tabs
        .map(([k, t]) =>
          b(e(t), "_tab", k, k === S.tab ? "active" : "", k === S.tab ? 'aria-current="page"' : ""),
        )
        .join("") +
      '</nav><div class="ops">' +
      b("Save", "_save") +
      b("Compare" + (recent.length ? " (" + recent.length + ")" : ""), "_vault") +
      b("Reset", "_reset") +
      b("Export report", "_export") +
      "</div></div>";
    if (currentControl) {
      const target = all("#nav [data-a]").find(
        (el) =>
          el.dataset.a === currentControl && (currentControl !== "_tab" || el.dataset.v === S.tab),
      );
      target?.focus({ preventScroll: true });
    }
  }
  function snap() {
    return {
      time: new Date().toISOString(),
      state: copy(S),
      label: out.label || tab()[1],
      metrics: out.metrics || {},
    };
  }
  function persist() {
    try {
      localStorage.setItem(id, JSON.stringify(recent));
      return true;
    } catch {
      return false;
    }
  }
  dlg.addEventListener("close", () => {
    if (document.activeElement === document.body)
      $("#nav [data-a=_vault]")?.focus({ preventScroll: true });
  });
  function comparisonRows(now, others, keys) {
    const plansCompared = others.map((x) => compare(now, x));
    const flag = ({ context, controls }) => {
      const names = (keys) => keys.map(describeKey).join(", ");
      if (context.length) return "<strong>Different scope</strong><br>" + e(names(context));
      if (!controls.length) return "Same recorded inputs";
      return (
        "<strong>" +
        (controls.length === 1 ? "One change" : controls.length + " changes") +
        "</strong><br>" +
        e(names(controls))
      );
    };
    return table(
      ["Metric", "Current", ...others.map((r, i) => "#" + (i + 1) + " · " + r.label)],
      [
        ...(others.length ? [["Comparison", "Reference", ...plansCompared.map(flag)]] : []),
        ...keys.map((k) => [
          e(k),
          e(now.metrics[k] ?? "—"),
          ...others.map((r, i) => {
            const d = plansCompared[i].deltas[k];
            return (
              e(r.metrics[k] ?? "—") +
              (d === undefined ? "" : '<small class="read-delta">Δ ' + e(d) + "</small>")
            );
          }),
        ]),
      ],
    );
  }
  function vault() {
    const focus = document.activeElement;
    const last = dlg.open ? focus.dataset.a : undefined;
    const pos = dlg.scrollTop;

    const a = snap(),
      others = recent.filter((r) => r.state.tab === S.tab),
      keys = [...new Set([a, ...others].flatMap((r) => Object.keys(r.metrics)))];
    dlg.innerHTML =
      '<div class="apart"><h2 id="libtitle">Compare runs</h2>' +
      b("Close", "_close") +
      '</div><div class="stack vault"><p>Save a run, change a setting, then compare the outcomes in this experiment. Up to 10 saved runs stay on this device.</p>' +
      (others.length
        ? '<p class="delta-key">Δ = current minus saved, using the displayed values. Rates change in percentage points (pp). Different scopes appear side by side without a difference. When several inputs change, the result reflects their combined effect.</p>'
        : '<p class="delta-key">' + e(plans[S.tab].tip) + "</p>") +
      comparisonRows(a, others, keys) +
      '<div class="ops2">' +
      b("Save current", "_save", "", "primary") +
      (publicRun(S)
        ? b("Copy run link", "_share")
        : "<small>Only sample queries can be shared. Save a custom search on this device.</small>") +
      b("Print view", "_print") +
      "</div><h3>Saved runs</h3>" +
      (recent
        .map(
          (r, i) =>
            '<div class="apart"><span>' +
            (others.includes(r) ? "#" + (others.indexOf(r) + 1) + " · " : "") +
            e(r.label) +
            "<br><small>" +
            e(new Date(r.time).toLocaleString("en-US")) +
            '</small></span><span class="row">' +
            b("Load", "_load", i) +
            b("Remove", "_remove", i) +
            "</span></div>",
        )
        .join("") || '<p class="muted">No saved runs yet.</p>') +
      "</div>";
    if (!dlg.open) {
      dlg.showModal();
      dlg.scrollTop = 0;
    } else if (last) {
      const next = all("#library button").filter((x) => x.dataset.a === last);
      (
        next[Math.min(next.length - 1, +focus.dataset.v || 0)] ?? $("#library [data-a=_close]")
      ).focus({ preventScroll: true });
      dlg.scrollTop = pos;
    }
  }
  async function draw(top = false) {
    const tag = ++run;
    nav();
    root.setAttribute("aria-busy", "true");
    const focus = document.activeElement,
      keep = focus?.dataset.a,
      old = keep && all('[data-a="' + keep + '"]').indexOf(focus),
      scrolls = all(".scroll").map((x) => [x.scrollTop, x.scrollLeft]);
    try {
      const view = await render(S);
      if (tag !== run) return;
      out = view;
      root.innerHTML = view.html;
      root.setAttribute("aria-busy", "false");
      opts.ready?.(S, dispatch);
      layoutPlots(root);
      if (top) {
        if (keep === "_tab") $("#nav [aria-current=page]")?.focus({ preventScroll: true });
        window.scrollTo(0, 0);
      } else {
        all(".scroll").forEach((x, i) => {
          if (scrolls[i]) {
            x.scrollTop = scrolls[i][0];
            x.scrollLeft = scrolls[i][1];
          }
        });
        if (keep) {
          const target = all('[data-a="' + keep + '"]')[old];
          if (target && !target.disabled) {
            target.focus({ preventScroll: true });
            if (keep === "block" && target.tagName === "BUTTON")
              target.scrollIntoView({ block: "nearest" });
          }
        }
      }
    } catch (err) {
      if (tag !== run) return;
      console.error(err);
      out = {};
      root.innerHTML =
        '<div class="panel"><h2>This view could not load</h2><p>' +
        e(err.message) +
        "</p>" +
        b("Reset example", "_reset") +
        "</div>";
      root.setAttribute("aria-busy", "false");
    }
  }
  function route() {
    history.replaceState(null, "", "#" + S.tab);
  }
  async function dispatch(a, v, el) {
    if (!a) return;
    if (a === "_close") {
      dlg.close();
      return;
    }
    if (a === "_vault") {
      if (!out.html || root.getAttribute("aria-busy") === "true") return toast("Wait for results.");
      vault();
      return;
    }
    if (a === "_remove") {
      recent.splice(+v, 1);
      persist();
      nav();
      vault();
      return;
    }
    if (a === "_save") {
      if (!out.html || root.getAttribute("aria-busy") === "true") return;
      recent.unshift(snap());
      recent = recent.slice(0, 10);
      const ok = persist();
      nav();
      if (dlg.open) vault();
      else toast(ok ? "Saved on this device. Open Compare to revisit." : "Saved for this session.");
      return;
    }
    if (a === "_load") {
      S = copy(recent[+v].state);
      dlg.close();
      route();
      return draw(true);
    }
    if (a === "_print") {
      dlg.close();
      window.print();
      return;
    }
    if (a === "_share") {
      if (!publicRun(S)) return toast("Save this run locally instead.");
      const link = location.origin + location.pathname + "#" + S.tab + "?s=" + encode(S);
      if (link.length > 27000) return toast("Use Export report for this large scenario.");
      dlg.close();
      try {
        await navigator.clipboard.writeText(link);
        toast("Run link copied.");
      } catch {
        window.prompt("Copy this run link", link);
      }
      return;
    }
    if (a === "_reset") {
      const current = S.tab;
      S = copy(defaults);
      S.tab = current;
      route();
      return draw(true);
    }
    if (a === "_export") {
      if (!out.html || root.getAttribute("aria-busy") === "true") return toast("Wait for results.");
      download(
        {
          project: cfg.name,
          experiment: tab()[1],
          ...snap(),
          results: out.report || out.metrics,
          readingGuide: plans[S.tab],
          differences: recent
            .filter((r) => r.state.tab === S.tab)
            .map((r) => ({
              savedAt: r.time,
              definition: "Current minus saved, based on displayed values",
              ...compare(snap(), r),
            })),
          method: out.method || opts.method,
          sourceSnapshots: cfg.sources,
        },
        cfg.key + "-" + S.tab + "-report.json",
      );
      return;
    }
    if (a === "_tab") {
      if (v === S.tab) return;
      S.tab = v;
      history.pushState(null, "", "#" + v);
      return draw(true);
    }
    const before = copy(S);
    try {
      const result = await act(S, a, v, el);
      if (result === false) return;
      route();
      await draw(result === "top");
    } catch (err) {
      S = before;
      toast(err.message);
      if (el && el.tagName === "INPUT") await draw();
    }
  }
  document.addEventListener("click", (ev) => {
    const el = ev.target.closest("button[data-a],[role=button][data-a]");
    if (el) dispatch(el.dataset.a, el.dataset.v, el);
  });
  document.addEventListener("change", (ev) => {
    const el = ev.target;
    if (el.matches("select[data-a],input[data-a],textarea[data-a]"))
      dispatch(el.dataset.a, el.type === "checkbox" ? el.checked : el.value, el);
  });
  document.addEventListener("keydown", (ev) => {
    const el = ev.target;
    if (el.matches("[role=button][data-a]") && [" ", "Enter"].includes(ev.key)) {
      ev.preventDefault();
      dispatch(el.dataset.a, el.dataset.v, el);
    }
  });
  $(".skip").addEventListener("click", (event) => {
    event.preventDefault();
    root.focus();
    root.scrollIntoView({ block: "start" });
  });
  window.addEventListener("hashchange", () => {
    restore();
    draw(true);
  });
  restore();
  draw(true);
}
