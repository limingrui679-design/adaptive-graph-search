#pragma once
#include "index.hpp"
#include <array>
#include <bit>
#include <functional>
#include <string_view>

namespace batch {
using namespace ann;
inline void check(bool ok, const char* message) {
    if (!ok)
        throw std::runtime_error(message);
}

// Snapshot of the base and tower lists. The core loader validates the file, the
// corpus fingerprint, all link targets and the exact tail before this view is built.
// Keeping the layout adapter here leaves the original timed implementation pinned.
struct Layout {
    const Corpus& data;
    Graph native;
    Id entry, top, degree;
    std::vector<Id> base, tower, offsets;
    std::vector<uint8_t> counts, lengths, levels;

    template <class T> static void read(std::ifstream& s, std::vector<T>& dest, std::size_t n) {
        dest.resize(n);
        if (n)
            s.read(reinterpret_cast<char*>(dest.data()), n * sizeof(T));
        check(bool(s), "incomplete index view");
    }

    Layout(const Corpus& corpus, const std::string& path)
        : data(corpus), native(Graph::load(data, path)) {
        static_assert(std::endian::native == std::endian::little);
        std::ifstream s(path, std::ios::binary);
        // Header through corpus fingerprint = 40 bytes in AGSIDX01.
        s.seekg(40);
        std::vector<Id> header;
        read(s, header, 3);
        entry = header[0];
        top = header[1];
        degree = native.degree();
        const auto n = data.size();
        check(entry < n && top == native.max_level() && header[2] <= 31 * n, "invalid header");
        read(s, levels, n);
        read(s, counts, n);
        read(s, offsets, n);
        read(s, base, n * 2 * degree);
        read(s, lengths, header[2]);
        read(s, tower, std::size_t(header[2]) * degree);
        check(s.peek() == std::char_traits<char>::eof(), "extra index data");
        // Bound the second read independently before exposing unchecked spans.
        check(levels[entry] == top, "invalid entry");
        for (Id i = 0; i < n; ++i) {
            check(counts[i] <= degree * 2 && levels[i] <= top &&
                      uint64_t(offsets[i]) + levels[i] <= lengths.size(),
                  "invalid list");
            for (unsigned l = 0; l <= levels[i]; ++l) {
                if (l)
                    check(lengths[offsets[i] + l - 1] <= degree, "invalid tower width");
                for (auto v : row(i, l))
                    check(v < n && levels[v] >= l, "invalid neighbour");
            }
        }
    }

    std::span<const Id> row(Id u, unsigned l = 0) const {
        if (!l)
            return std::span(base).subspan(std::size_t(u) * degree * 2, counts[u]);
        const auto slot = offsets[u] + l - 1;
        return std::span(tower).subspan(std::size_t(slot) * degree, lengths[slot]);
    }
};

constexpr unsigned k = 10, quantum = 32, floor_blocks = 3, ceiling = 10,
                   steps = ceiling - floor_blocks;
constexpr unsigned cells = 12, batch_size = 32;
using Table = std::array<std::array<int64_t, cells>, steps>;

struct State {
    Dist near, radius;
    unsigned changes;
    unsigned cell() const {
        const uint64_t x = uint64_t(near) * 100;
        const auto denom = uint64_t(std::max<Dist>(1, radius));
        const unsigned band = (x >= 100 * denom) + (x >= 108 * denom) + (x >= 125 * denom);
        return 3 * band + (changes >= 1) + (changes >= 3);
    }
};

class Cursor {
    const Layout& graph;
    const uint8_t* query;
    std::priority_queue<Hit, std::vector<Hit>, std::greater<Hit>> frontier;
    std::priority_queue<Hit> best;
    std::vector<uint64_t> visited;
    Hit pending{0, no_id};
    std::span<const Id> rest;
    unsigned edits = 0, previous = 0;
    uint64_t common = 0, work = 0;

    Dist distance(Id id) const {
        return squared_l2(query, graph.data.row(id), graph.data.dim);
    }
    bool mark(Id u) {
        auto& mask = visited[u >> 6];
        const auto bit = uint64_t{1} << (u & 63);
        if (mask & bit)
            return false;
        mask |= bit;
        return true;
    }
    void consider(Hit h) {
        if (best.size() == k && h >= best.top())
            return;
        if (best.size() == k)
            best.pop();
        best.push(h);
        ++edits;
    }

  public:
    Cursor(const Layout& g, const uint8_t* q)
        : graph(g), query(q), visited((g.data.size() + 63) / 64) {
        check(g.data.size() >= k && q, "invalid query");
        Hit h{distance(g.entry), g.entry};
        ++common;
        for (unsigned l = g.top; l > 0; --l) {
            for (;;) {
                Hit next = h;
                for (Id u : graph.row(h.second, l)) {
                    next = std::min(next, Hit{distance(u), u});
                    ++common;
                }
                if (next == h)
                    break;
                h = next;
            }
        }
        mark(h.second);
        frontier.push(h);
        consider(h);
        for (Id u : g.native.exact_tail()) {
            check(mark(u), "duplicate exact tail");
            consider({distance(u), u});
            ++common;
        }
    }
    uint64_t base_calls() const {
        return work;
    }
    uint64_t common_calls() const {
        return common;
    }
    // Never peek at the next vector to decide whether to yield. Store both
    // the active vertex and its unread suffix across scheduling boundaries.
    void advance(unsigned n) {
        for (unsigned j = 0; j < n;) {
            if (rest.empty()) {
                check(!frontier.empty(), "cannot fill base quota");
                pending = frontier.top();
                frontier.pop();
                rest = graph.row(pending.second);
                continue;
            }
            Id u = rest.front();
            rest = rest.subspan(1);
            if (!mark(u))
                continue;
            Hit h{distance(u), u};
            ++j;
            ++work;
            frontier.push(h);
            consider(h);
            if (work % quantum == 0) {
                previous = edits;
                edits = 0;
            }
        }
    }
    State state() const {
        check(work >= floor_blocks * quantum && work % quantum == 0 && best.size() == k,
              "incomplete prefix");
        auto d = std::numeric_limits<Dist>::max();
        if (!frontier.empty())
            d = frontier.top().first;
        if (!rest.empty())
            d = std::min(d, pending.first);
        return {d, best.top().first, previous};
    }
    std::array<Hit, k> hits() const {
        check(best.size() == k, "insufficient hits");
        auto heap = best;
        std::array<Hit, k> ans;
        for (unsigned j = k; j > 0; --j) {
            ans[j - 1] = heap.top();
            heap.pop();
        }
        return ans;
    }
};

// A larger score wins. With no learned table, prefer the smallest relative gap.
inline bool prefer(const Cursor& left, const Cursor& right, const Table* table) {
    const auto a = left.state(), b = right.state();
    const auto i = left.base_calls() / quantum, j = right.base_calls() / quantum;
    check(i < ceiling && j < ceiling, "cannot rank completed paths");
    if (table) {
        auto va = (*table)[i - floor_blocks][a.cell()];
        auto vb = (*table)[j - floor_blocks][b.cell()];
        if (va != vb)
            return va > vb;
    } else {
        auto va = uint64_t(a.near) * std::max<Dist>(1, b.radius);
        auto vb = uint64_t(b.near) * std::max<Dist>(1, a.radius);
        if (va != vb)
            return va < vb;
    }
    return i < j;
}

// Advance an entire batch in place. No radius labels or future gains enter here.
inline void allocate(std::vector<Cursor>& batch, unsigned target, const Table* table) {
    check(!batch.empty() && target >= floor_blocks && target <= ceiling, "invalid allocation");
    uint64_t used = 0;
    for (auto& q : batch) {
        if (!q.base_calls())
            q.advance(floor_blocks * quantum);
        check(q.base_calls() >= floor_blocks * quantum && q.base_calls() <= ceiling * quantum &&
                  q.base_calls() % quantum == 0,
              "invalid prior allocation");
        used += q.base_calls() / quantum;
    }
    auto total = batch.size() * target;
    check(used <= total, "cannot rewind");
    while (used < total) {
        auto top = batch.end();
        for (auto it = batch.begin(); it != batch.end(); ++it) {
            if (it->base_calls() == ceiling * quantum)
                continue;
            if (top == batch.end() || prefer(*it, *top, table))
                top = it;
        }
        check(top != batch.end(), "exhausted scheduler");
        top->advance(quantum);
        ++used;
    }
}
} // namespace batch
