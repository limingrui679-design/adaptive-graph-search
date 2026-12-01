#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <limits>
#include <queue>
#include <random>
#include <span>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>
#if defined(__aarch64__) && defined(__ARM_NEON)
#include <arm_neon.h>
#endif

namespace ann {
using Id = std::uint32_t;
using Dist = std::uint32_t;
using Hit = std::pair<Dist, Id>;
constexpr Id no_id = std::numeric_limits<Id>::max();

struct Corpus {
    std::uint32_t dim;
    std::vector<std::uint8_t> bytes;
    std::size_t size() const {
        return bytes.size() / dim;
    }
    const std::uint8_t* row(Id id) const {
        return bytes.data() + std::size_t(id) * dim;
    }
};

Corpus read_corpus(const std::string& path);

inline Dist squared_l2(const std::uint8_t* a, const std::uint8_t* b, unsigned dim) {
#if defined(__aarch64__) && defined(__ARM_NEON)
    if (dim == 128) {
        uint32x4_t low = vdupq_n_u32(0), high = vdupq_n_u32(0);
        for (unsigned j = 0; j < 128; j += 16) {
            const uint8x16_t d = vabdq_u8(vld1q_u8(a + j), vld1q_u8(b + j));
            low = vpadalq_u16(low, vmull_u8(vget_low_u8(d), vget_low_u8(d)));
            high = vpadalq_u16(high, vmull_high_u8(d, d));
        }
        return vaddvq_u32(vaddq_u32(low, high));
    }
#endif
    Dist total = 0;
    for (unsigned j = 0; j < dim; ++j) {
        int diff = int(a[j]) - int(b[j]);
        total += static_cast<Dist>(diff * diff);
    }
    return total;
}

struct Scratch {
    explicit Scratch(std::size_t n) : seen(n) {}
    std::vector<std::uint32_t> seen;
    std::uint32_t epoch = 0;
    std::vector<Hit> frontier, best, candidates;
    std::vector<Id> selected, previous_winners, current_winners;
    std::uint64_t calls = 0;
    unsigned expanded = 0;
    void start() {
        if (++epoch == 0) {
            std::fill(seen.begin(), seen.end(), 0);
            epoch = 1;
        }
        frontier.clear();
        best.clear();
        calls = 0;
        expanded = 0;
    }
    bool visit(Id id) {
        if (seen[id] == epoch)
            return false;
        seen[id] = epoch;
        return true;
    }
};

enum class Mode { fixed_ef, fixed_expansions, adaptive, gap_only };
struct Policy {
    Mode mode;
    unsigned budget;
    double gap = 0.0;
    unsigned first_check = 12;
};

struct QueryResult {
    std::vector<Hit> hits;
    std::uint64_t distance_calls;
    unsigned expansions;
};

struct GraphStatistics {
    std::uint64_t base_edges;
    Id reached_from_entry;
    Id zero_incoming;
    Id reachable_via_layers;
};

class Graph {
  public:
    Graph(const Corpus& data, unsigned degree, unsigned construction_width, std::uint64_t seed);
    void insert_next(Scratch& work);
    QueryResult search(const std::uint8_t* query, unsigned k, Policy policy, Scratch& work) const;
    void save(const std::string& path) const;
    static Graph load(const Corpus& data, const std::string& path);
    void verify() const;
    void seal();
    GraphStatistics statistics() const;
    std::span<const Id> exact_tail() const {
        return exact_tail_;
    }
    Id size() const {
        return count_;
    }
    unsigned max_level() const {
        return max_level_;
    }
    unsigned degree() const {
        return degree_;
    }

  private:
    const Corpus& data_;
    unsigned degree_, construction_width_;
    std::uint64_t seed_;
    std::mt19937_64 rng_;
    Id count_ = 0, entry_ = no_id;
    unsigned max_level_ = 0;
    bool sealed_ = false;
    GraphStatistics sealed_statistics_{};
    std::vector<Id> exact_tail_;
    GraphStatistics analyze_reachability(std::vector<Id>* missed) const;
    std::vector<Id> base_links_, tower_offsets_, tower_links_;
    std::vector<std::uint8_t> levels_, base_counts_, tower_counts_;

    unsigned width(unsigned layer) const {
        return layer ? degree_ : 2 * degree_;
    }
    std::size_t tower_slot(Id id, unsigned layer) const {
        return std::size_t(tower_offsets_[id]) + layer - 1;
    }
    std::span<const Id> links(Id id, unsigned layer) const;
    void set_links(Id id, unsigned layer, const std::vector<Id>& neighbors);
    void add_reciprocal(Id target, Id incoming, unsigned layer, Scratch& work);
    Hit greedy(const std::uint8_t* q, Hit from, unsigned layer, Scratch& work) const;
    void explore_ef(const std::uint8_t* q, Hit from, unsigned layer, unsigned ef,
                    Scratch& work) const;
    void choose_diverse(const std::vector<Hit>& sorted, unsigned capacity,
                        std::vector<Id>& out) const;
    Dist measure(const std::uint8_t* q, Id id, Scratch& work) const {
        ++work.calls;
        return squared_l2(q, data_.row(id), data_.dim);
    }
};
} // namespace ann
