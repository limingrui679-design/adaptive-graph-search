// Single-worker query timings, validated against the independent exact-search run.
#include "index.hpp"
#include <array>
#include <chrono>
#include <iostream>
#include <numeric>

using namespace ann;
using Clock = std::chrono::steady_clock;
constexpr std::array<Policy, 3> policies{{
    {Mode::fixed_expansions, 36}, {Mode::fixed_expansions, 48},
    {Mode::adaptive, 96, 0.08, 12},
}};

struct Reference {
    unsigned cutoff;
    std::array<unsigned, 3> calls, hits;
};

static void require(bool valid) {
    if (!valid) throw std::runtime_error("unexpected query, reference or timer result");
}

// Each 128-byte line in the independent 64 MiB buffer is read before every
// perturbed call. Reading is deliberately outside the measured interval.
static std::uint64_t sweep(const volatile std::uint8_t* buffer, std::size_t n) {
    std::uint64_t total = 0;
    for (std::size_t i = 0; i < n; i += 128) total += buffer[i];
    return total;
}

static void verify(const QueryResult& r, const Reference& ref, unsigned arm) {
    auto hit = std::count_if(r.hits.begin(), r.hits.end(), [&](Hit x) {
        return x.first <= ref.cutoff;
    });
    require(r.hits.size() == 10 && r.distance_calls == ref.calls[arm] &&
            hit == ref.hits[arm] && std::is_sorted(r.hits.begin(), r.hits.end()));
}

int main(int argc, char** argv) {
    if (argc != 4) return 1;
    auto base = read_corpus(argv[1]), queries = read_corpus(argv[2]);
    require(base.size() == 16000 && queries.size() == 4096 && base.dim == 196 && queries.dim == 196);
    std::ifstream file(argv[3]);
    std::vector<std::uint8_t> buf(64u << 20, 1);
    std::uint64_t sum = 0, count = 0;
    std::mt19937_64 gen(17001);
    for (auto seed : {7u, 37u, 101u}) {
        std::vector<Reference> truth(4096);
        for (unsigned i = 0; i < truth.size(); ++i) {
            unsigned s, q;
            auto& r = truth[i];
            file >> s >> q >> r.cutoff;
            for (auto j : {0, 1, 2}) file >> r.calls[j] >> r.hits[j];
            require(file.good() && s == seed && q == i);
        }
        Graph graph(base, 12, 96, seed);
        Scratch scratch(base.size());
        while (graph.size() < base.size()) graph.insert_next(scratch);
        graph.seal();
        graph.verify();
        // Allocation capacity and code pages are warmed on calibration IDs only.
        for (Id q = 0; q < 1024; ++q) {
            for (unsigned j = 0; j < 3; ++j) {
                auto result = graph.search(queries.row(q), 10, policies[j], scratch);
                verify(result, truth[q], j);
            }
        }
        std::vector<Id> ids(3072);
        std::iota(ids.begin(), ids.end(), 1024u);
        for (int rep = 0; rep < 3; ++rep) {
            std::shuffle(ids.begin(), ids.end(), gen);
            for (auto q : ids) {
                std::array<unsigned, 6> order{0, 1, 2, 3, 4, 5};
                std::shuffle(order.begin(), order.end(), gen);
                std::array<std::int64_t, 6> ns{};
                unsigned code = 0;
                for (const unsigned m : order) {
                    code = code * 10 + m + 1;
                    unsigned arm = m % 3;
                    const auto* row = queries.row(q);
                    auto policy = policies[arm];
                    if (m < 3) {
                        auto warm = graph.search(row, 10, policy, scratch);
                        verify(warm, truth[q], arm);
                    } else {
                        sum += sweep(buf.data(), buf.size());
                        ++count;
                    }
                    auto start = Clock::now();
                    auto result = graph.search(row, 10, policy, scratch);
                    auto end = Clock::now();
                    ns[m] = std::chrono::duration_cast<std::chrono::nanoseconds>(end - start).count();
                    verify(result, truth[q], arm);
                    require(ns[m] > 0);
                }
                std::cout << seed << ',' << rep << ',' << q << ',' << code;
                for (auto n : ns) std::cout << ',' << n;
                std::cout << '\n';
            }
            std::cerr << "Verified seed " << seed << " pass " << rep + 1 << "\n";
        }
    }
    require(count == 82944 && sum == count * (buf.size() / 128));
}
