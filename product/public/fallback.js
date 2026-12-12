// Portable fallback for browsers that disable WebAssembly. Same integer impacts,
// tie rules, term maxima, 64-document blocks and six native work counters.
function seek(postings, target, lo = 0) {
  let hi = postings.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (postings[mid] < target) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}
const better = (id, score, other) => score > other[1] || (score === other[1] && id < other[0]);
export function prepare(docs, terms, k) {
  return (kind, capture) => {
    const ranking = [],
      trace = [];
    let additions = 0,
      candidates = 0,
      bounds = 0,
      seeks = 0,
      checked = 0,
      skipped = 0;
    const threshold = () => (ranking.length === k ? ranking[k - 1][1] : 0);
    function offer(doc, score) {
      candidates++;
      const id = docs[doc][0];
      if (ranking.length === k && !better(id, score, ranking[k - 1])) return;
      let lo = 0,
        hi = ranking.length;
      while (lo < hi) {
        const mid = (lo + hi) >> 1;
        if (better(id, score, ranking[mid])) hi = mid;
        else lo = mid + 1;
      }
      ranking.splice(lo, 0, [id, score]);
      if (ranking.length > k) ranking.pop();
    }
    if (kind === 0) {
      const scores = new Float64Array(docs.length);
      for (const t of terms)
        for (let i = 0; i < t.df; i++) {
          scores[t.pos[i]] += t.impact[i];
          additions++;
        }
      for (let d = 0; d < scores.length; d++) if (scores[d] > 0) offer(d, scores[d]);
    } else if (kind === 1) {
      const scores = new Map();
      for (const t of terms)
        for (let i = 0; i < t.df; i++) {
          const d = t.pos[i];
          scores.set(d, (scores.get(d) || 0) + t.impact[i]);
          additions++;
        }
      for (const [d, score] of scores) offer(d, score);
    } else if (kind === 2) {
      const cursors = terms.map((t) => ({ t, at: 0, doc: t.pos[0] }));
      while (cursors.length) {
        cursors.sort((a, b) => a.doc - b.doc);
        let sum = 0,
          pivot = 0;
        const cut = threshold(),
          first = cursors[0].doc;
        for (; pivot < cursors.length; pivot++) {
          sum += cursors[pivot].t.upper;
          bounds++;
          if (sum >= cut) break;
        }
        if (pivot === cursors.length) {
          if (capture && trace.length < 256)
            trace.push({
              kind: "stop",
              block: -2,
              firstId: docs[first][0],
              lastId: docs.at(-1)[0],
              bound: sum,
              threshold: cut,
              skipped: true,
              additions: 0,
              candidates: 0,
            });
          break;
        }
        const target = cursors[pivot].doc;
        let score = 0,
          prefix = 0;
        for (const c of cursors) {
          if (first === target) {
            if (c.doc !== target) break;
            score += c.t.impact[c.at++];
            additions++;
          } else {
            if (c.doc >= target) break;
            prefix += c.t.upper;
            c.at = seek(c.t.pos, target, c.at);
            seeks++;
          }
          c.doc = c.t.pos[c.at];
        }
        if (first === target) offer(target, score);
        else if (capture && trace.length < 256)
          trace.push({
            kind: "seek",
            block: -1,
            firstId: docs[first][0],
            lastId: docs[target][0],
            bound: prefix,
            threshold: cut,
            skipped: true,
            additions: 0,
            candidates: 0,
          });
        for (let i = cursors.length - 1; i >= 0; i--)
          if (cursors[i].at === cursors[i].t.df) cursors.splice(i, 1);
      }
    } else if (terms.length) {
      const n = Math.ceil(docs.length / 64);
      function upper(block) {
        let bound = 0;
        checked++;
        for (const t of terms) {
          bound += t.blocks[block];
          bounds++;
        }
        return { block, bound };
      }
      const order =
        kind === 4
          ? Array.from({ length: n }, (_, i) => upper(i)).sort(
              (a, b) => b.bound - a.bound || a.block - b.block,
            )
          : null;
      const scores = new Float64Array(64);
      for (let j = 0; j < n; j++) {
        const { block, bound } = order ? order[j] : upper(j);
        const lo = block * 64,
          end = Math.min(lo + 64, docs.length);
        const cut = threshold(),
          skip = bound < cut;
        const previous = additions,
          seen = candidates;
        if (skip) {
          if (order && !capture) {
            skipped += n - j;
            break;
          }
          skipped++;
        } else {
          scores.fill(0);
          for (const t of terms)
            if (t.blocks[block]) {
              seeks++;
              for (let i = seek(t.pos, lo); i < t.df && t.pos[i] < end; i++) {
                scores[t.pos[i] - lo] += t.impact[i];
                additions++;
              }
            }
          for (let i = 0; i < end - lo; i++) if (scores[i] > 0) offer(lo + i, scores[i]);
        }
        if (capture)
          trace.push({
            kind: "block",
            block,
            firstId: docs[lo][0],
            lastId: docs[end - 1][0],
            bound,
            threshold: cut,
            skipped: skip,
            additions: additions - previous,
            candidates: candidates - seen,
          });
      }
    }
    return { additions, candidates, bounds, seeks, checked, skipped, trace, ranking };
  };
}
