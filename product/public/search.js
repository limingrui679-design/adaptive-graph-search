// Browser search adapter. All paths are resolved next to this module.
// Data sources and code notices accompany the bundle in sources.txt.
const methods = [
  ["dense", "Dense BM25"],
  ["exhaustive", "Hash BM25"],
  ["wand", "WAND"],
  ["block_max", "Sequential blocks"],
  ["best_first", "Best-first blocks"],
];
const cache = new Map();
function once(key, get) {
  if (!cache.has(key))
    cache.set(
      key,
      get().catch((err) => {
        cache.delete(key);
        throw err;
      }),
    );
  return cache.get(key);
}
async function fetchFile(name) {
  const response = await fetch(new URL(name, import.meta.url));
  if (!response.ok)
    throw new Error(
      "Could not load " + name + " (HTTP " + response.status + "). Retry the search.",
    );
  return response;
}
export function benchmark() {
  return once("benchmark", async () => (await fetchFile("benchmark.json")).json());
}
export function graph() {
  return once("graph", async () => (await fetchFile("graph.json")).json());
}
function requireValid(ok) {
  if (!ok) throw new Error("The search index is incomplete or incompatible. Reload this page.");
}
async function loadCorpus(corpus) {
  const [raw, bench] = await Promise.all([fetchFile(corpus + ".bin"), benchmark()]);
  const info = bench.sources[corpus];
  let bytes = new Uint8Array(await raw.arrayBuffer());
  if (bytes[0] === 31 && bytes[1] === 139) {
    if (typeof DecompressionStream === "undefined")
      throw new Error("This search requires a browser with gzip support. Try an updated browser.");
    bytes = new Uint8Array(
      await new Response(
        new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip")),
      ).arrayBuffer(),
    );
  }
  if (globalThis.crypto?.subtle) {
    const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
    requireValid(
      Array.from(hash, (v) => v.toString(16).padStart(2, "0")).join("") === info.content_sha256,
    );
  }
  const start = 4 + new DataView(bytes.buffer).getUint32(0, true);
  const meta = JSON.parse(new TextDecoder().decode(bytes.subarray(4, start)));
  const { docs, lex } = meta;
  requireValid(
    meta.corpus === corpus && docs.length === info.documents && lex.length === info.vocabulary,
  );
  const byId = new Map(docs.map(([id], i) => [id, i]));
  const mean = docs.reduce((sum, r) => sum + r[1], 0) / docs.length;
  const index = new Map();
  // Keep the compressed postings in memory and expand only requested terms.
  let cursor = start;
  function int() {
    let n = 0,
      multiplier = 1;
    do {
      if (cursor >= bytes.length || multiplier > 2097152) requireValid(false);
      const byte = bytes[cursor++];
      n += (byte & 127) * multiplier;
      if (byte < 128) return n;
      multiplier *= 128;
    } while (true);
  }
  for (const [term, df] of lex) {
    index.set(term, [cursor, df]);
    for (let i = 0; i < df; i++) if ((int() & 3) === 3) int();
  }
  requireValid(cursor === bytes.length);
  function termData(term) {
    const entry = index.get(term);
    if (!entry) return { term, df: 0, upper: 0, idf: 0 };
    const [offset, df] = entry;
    cursor = offset;
    const idf = Math.log1p((docs.length - df + 0.5) / (df + 0.5));
    const pos = new Uint16Array(df),
      freq = new Uint16Array(df),
      impact = new Uint32Array(df);
    const blocks = new Uint32Array(Math.ceil(docs.length / 64));
    let doc = -1,
      upper = 0;
    for (let i = 0; i < df; i++) {
      const record = int();
      doc += (record >> 2) + 1;
      const tf = (record & 3) === 3 ? 4 + int() : (record & 3) + 1;
      requireValid(doc < docs.length && tf <= docs[doc][1]);
      const norm = 0.25 + (0.75 * docs[doc][1]) / mean;
      const score = Math.floor((1e6 * idf * tf * 2.2) / (tf + 1.2 * norm) + 0.5);
      pos[i] = doc;
      freq[i] = tf;
      impact[i] = score;
      upper = Math.max(upper, score);
      blocks[doc >> 6] = Math.max(blocks[doc >> 6], score);
    }
    return { term, df, idf, upper, pos, freq, impact, blocks };
  }
  return { docs, byId, mean, termData };
}
export function preload(corpus = "scifact") {
  if (corpus !== "scifact" && corpus !== "nfcorpus")
    return Promise.reject(new Error("Choose SciFact or NFCorpus."));
  return once(corpus, () => loadCorpus(corpus));
}
async function makeWasm() {
  const module = await WebAssembly.compile(await (await fetchFile("rank.wasm")).arrayBuffer());
  let runtime;
  const wasi_snapshot_preview1 = {
    fd_close: () => 8,
    fd_seek: () => 8,
    fd_write: () => 8,
    random_get(address, length) {
      globalThis.crypto.getRandomValues(new Uint8Array(runtime.memory.buffer, address, length));
      return 0;
    },
  };
  runtime = (await WebAssembly.instantiate(module, { wasi_snapshot_preview1 })).exports;
  runtime._initialize();
  return function prepare(docs, terms, k) {
    const input = new Uint32Array(
      runtime.memory.buffer,
      runtime.buffer(),
      5183 + 64 * (1 + 2 * 5183),
    );
    for (let i = 0; i < docs.length; i++) input[i] = docs[i][0];
    requireValid(runtime.initialize(docs.length));
    let j = 0;
    for (const { df, pos, impact } of terms) {
      input[j++] = df;
      for (let i = 0; i < df; i++) {
        input[j++] = pos[i];
        input[j++] = impact[i];
      }
    }
    requireValid(runtime.prepare(terms.length));
    return (method, capture) => {
      const address = runtime.run(method, k, Number(capture));
      if (!capture) return address;
      requireValid(address);
      const data = new Float64Array(runtime.memory.buffer, address, 8 + 2 * k);
      const [additions, candidates, bounds, seeks, checked, skipped, count, returned] = data;
      const events = new Float64Array(runtime.memory.buffer, runtime.trace(), 8 * count);
      const trace = Array.from({ length: count }, (_, i) => {
        const [block, firstId, lastId, bound, threshold, skip, additions, candidates] =
          events.subarray(8 * i, 8 * i + 8);
        return {
          kind: block === -1 ? "seek" : block === -2 ? "stop" : "block",
          block,
          firstId,
          lastId,
          bound,
          threshold,
          skipped: Boolean(skip),
          additions,
          candidates,
        };
      });
      const ranking = Array.from({ length: returned }, (_, i) => [
        data[8 + 2 * i],
        data[9 + 2 * i],
      ]);
      return { additions, candidates, bounds, seeks, checked, skipped, trace, ranking };
    };
  };
}
function measure(run, i) {
  // One warm run. Median of three equal-size batches, adapt to timer resolution.
  run(i, false);
  let batch = 1,
    elapsed;
  function sample() {
    const t = performance.now();
    for (let j = 0; j < batch; j++) run(i, false);
    return performance.now() - t;
  }
  while ((elapsed = sample()) < 0.4 && batch < 128) batch *= 2;
  const ms = [elapsed, sample(), sample()].sort((a, b) => a - b)[1];
  return { us: ms > 0 ? (ms * 1000) / batch : null, batch };
}
function sourceURL(id, title, external) {
  if (typeof external === "number") return "https://pubmed.ncbi.nlm.nih.gov/" + external + "/";
  if (external) return "https://pmc.ncbi.nlm.nih.gov/articles/" + external + "/";
  return "https://www.semanticscholar.org/search?q=" + encodeURIComponent(title);
}
export async function search(corpus, query, k = 10, options = {}) {
  if (typeof query !== "string" || query.length > 512)
    throw new Error("Enter a question of up to 512 characters.");
  const words = [...new Set(query.toLowerCase().match(/[a-z0-9]+/g) || [])];
  if (!words.length) throw new Error("Include a word or number using English letters or digits.");
  if (words.length > 64) throw new Error("Use up to 64 distinct search terms.");
  if (!Number.isInteger(k) || k < 1 || k > 100)
    throw new Error("Choose a whole number from 1 to 100 for k.");
  const [index, native] = await Promise.all([
    preload(corpus),
    options.engine === "javascript"
      ? null
      : once("wasm", makeWasm).catch((err) => {
          if (options.engine === "wasm") throw err;
          return null;
        }),
  ]);
  const prepare = native || (await import("./fallback.js")).prepare;
  const { docs, byId, mean, termData } = index;
  const data = words.map(termData);
  const terms = data.map(({ term, df, upper, idf }) => ({ term, df, upper, idf }));
  const run = prepare(
    docs,
    data.filter((t) => t.df),
    k,
  );
  const reports = methods.map(([id, name], i) => {
    const time = options.timing === false ? { us: null, batch: 0 } : measure(run, i);
    return { id, name, ...time, ...run(i, true) };
  });
  const correct = reports[0].ranking;
  for (const r of reports) {
    r.equivalent =
      r.ranking.length === correct.length &&
      r.ranking.every(([id, score], i) => id === correct[i][0] && score === correct[i][1]);
  }
  const hits = correct.map(([id, score]) => {
    const doc = byId.get(id);
    const [, length, title, excerpt, external] = docs[doc];
    const contributions = data.map(({ term, df, pos, freq, impact }) => {
      let lo = 0,
        hi = df;
      while (lo < hi) {
        const mid = (lo + hi) >> 1;
        if (pos[mid] < doc) lo = mid + 1;
        else hi = mid;
      }
      const found = lo < df && pos[lo] === doc;
      return { term, tf: found ? freq[lo] : 0, score: found ? impact[lo] : 0 };
    });
    requireValid(contributions.reduce((total, t) => total + t.score, 0) === score);
    return {
      id,
      title,
      excerpt,
      length,
      score,
      contributions,
      url: sourceURL(id, title, external),
      source: external ? "Article record" : "Title search",
      externalId: corpus === "nfcorpus" ? "MED-" + id : String(id),
    };
  });
  return {
    corpus,
    query,
    k,
    documents: docs.length,
    meanLength: mean,
    terms,
    hits,
    methods: reports,
    equivalent: reports.every((r) => r.equivalent),
    engine: native ? "C++17 · WebAssembly" : "JavaScript",
  };
}

// Evaluate an alternative adaptive stop against the actual discovery order.
// Every complete path was collected to 192 expansions. The prefix is unchanged
// by the stopping decision. Only two held-out settings have latency records.
export function replay(trace, gap = 0.16, budget = 192) {
  if (!Number.isFinite(gap) || gap < 0) throw new Error("Choose a finite, nonnegative gap.");
  if (!Number.isInteger(budget) || budget < 10 || budget > 192)
    throw new Error("Choose an expansion budget from 10 to 192.");
  if (!Array.isArray(trace?.steps) || !Array.isArray(trace.continuation))
    throw new Error("Choose a recorded graph path.");
  const path = [...trace.steps, ...trace.continuation];
  requireValid(path.length === 192);
  let n = budget;
  for (let j = 0; j < budget; j++) {
    const s = path[j];
    if (s.stable && s.gap >= gap) {
      n = j + 1;
      break;
    }
  }
  const steps = path.slice(0, n);
  const candidates = [[path[0].id, path[0].d2], ...trace.tail];
  for (const step of steps) candidates.push(...step.visited);
  candidates.sort((a, b) => a[1] - b[1] || a[0] - b[0]);
  const top = candidates.slice(0, 10);
  const recorded = budget === 192 ? trace.observations["adaptive-192-" + gap] : null;
  const neighbors = top.map((p) => p[0]);
  const hits = top.filter((p) => p[1] <= trace.radius).length;
  const idHits = neighbors.filter((id) => trace.exactIds.includes(id)).length;
  const calls = steps[n - 1].calls + trace.tail.length;
  if (recorded)
    requireValid(
      recorded.expansions === n &&
        recorded.calls === calls &&
        recorded.hits === hits &&
        recorded.idHits === idHits &&
        neighbors.every((x, i) => x === recorded.neighbors[i]),
    );
  return {
    ...trace,
    steps,
    continuation: path.slice(n),
    expansions: n,
    neighbors,
    hits,
    idHits,
    calls,
    margin: gap,
    budget,
    medianUs: recorded?.medianUs ?? null,
    measured: Boolean(recorded),
  };
}
