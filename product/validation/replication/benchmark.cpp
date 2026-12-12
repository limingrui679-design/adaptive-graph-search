// Record exact cutoffs and matched search prefixes on the repository's C++ graph.
#include "index.hpp"
#include <array>
#include <iostream>
#include <set>

using namespace ann;
constexpr unsigned k = 10;

static void require(bool ok) {
    if (!ok) throw std::runtime_error("Inconsistent graph or exact search");
}

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    const Corpus train = read_corpus(argv[1]);
    const Corpus test = read_corpus(argv[2]);
    require(train.dim == test.dim && train.dim == 196 && train.size() == 16000 &&
            test.size() == 4096);
    std::vector<Dist> cutoffs(test.size()), distances(train.size());
    for (Id q = 0; q < test.size(); ++q) {
        for (Id i = 0; i < train.size(); ++i)
            distances[i] = squared_l2(test.row(q), train.row(i), train.dim);
        std::nth_element(distances.begin(), distances.begin() + k - 1, distances.end());
        cutoffs[q] = distances[k - 1];
    }
    constexpr std::array<Policy, 9> policies{{
        {Mode::fixed_expansions, 24}, {Mode::fixed_expansions, 32},
        {Mode::fixed_expansions, 34}, {Mode::fixed_expansions, 35},
        {Mode::fixed_expansions, 36}, {Mode::fixed_expansions, 48},
        {Mode::fixed_expansions, 64}, {Mode::fixed_expansions, 96},
        {Mode::adaptive, 96, 0.08, 12},
    }};
    for (const std::uint64_t seed : {7, 37, 101}) {
        Graph index(train, 12, 96, seed);
        Scratch tmp(train.size());
        while (index.size() < train.size()) index.insert_next(tmp);
        index.seal();
        index.verify();
        std::cerr << "seed " << seed << " · sealed " << index.size() << " · exact tail "
                  << index.exact_tail().size() << '\n';
        for (Id q = 0; q < test.size(); ++q) {
            std::array<QueryResult, policies.size()> out;
            for (unsigned p = 0; p < policies.size(); ++p) {
                out[p] = index.search(test.row(q), k, policies[p], tmp);
                const auto& result = out[p];
                require(result.hits.size() == k && std::is_sorted(result.hits.begin(), result.hits.end()));
                std::set<Id> seen;
                for (auto [d, id] : result.hits) {
                    require(id < train.size() && seen.insert(id).second &&
                            d == squared_l2(test.row(q), train.row(id), train.dim));
                }
            }
            const auto& first = out.front().hits;
            std::cout << seed << ',' << q << ',' << cutoffs[q] << ',' << first.front().first
                      << ',' << first.back().first;
            for (const auto& result : out) {
                const auto good = std::count_if(result.hits.begin(), result.hits.end(),
                                                [&](Hit h) { return h.first <= cutoffs[q]; });
                std::cout << ',' << result.distance_calls << ',' << good;
            }
            std::cout << '\n';
        }
    }
}
