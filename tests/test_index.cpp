#include "index.hpp"

#include <filesystem>
#include <iostream>
#include <numeric>
#include <random>
#include <string>

using namespace ann;
void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}
template <class F> void rejects(F f) {
    bool thrown = false;
    try {
        f();
    } catch (const std::exception&) {
        thrown = true;
    }
    require(thrown, "expected rejection");
}
std::vector<Hit> oracle(const Corpus& c, const std::uint8_t* q, Id n, unsigned k) {
    std::vector<Hit> out;
    for (Id i = 0; i < n; ++i) {
        unsigned d = 0;
        for (unsigned j = 0; j < c.dim; ++j) {
            int delta = int(c.row(i)[j]) - q[j];
            d += delta * delta;
        }
        out.emplace_back(d, i);
    }
    std::sort(out.begin(), out.end());
    out.resize(k);
    return out;
}
int main() {
    std::mt19937 rng(9421);
    for (unsigned dim : {1U, 3U, 16U, 128U, 257U}) {
        Corpus c{dim, std::vector<std::uint8_t>(90 * dim)};
        for (auto& v : c.bytes)
            v = static_cast<std::uint8_t>(rng());
        Graph graph(c, 8, 48, 731);
        Scratch work(c.size());
        rejects([&] { graph.search(c.row(0), 1, {Mode::fixed_ef, 8}, work); });
        for (Id i = 0; i < c.size(); ++i) {
            graph.insert_next(work);
            if (i == 0 || i == 12 || i == 51) {
                auto k = std::min<Id>(i + 1, 4);
                require(graph.search(c.row(i), k, {Mode::fixed_ef, 100}, work).hits ==
                            oracle(c, c.row(i), i + 1, k),
                        "prefix oracle");
            }
        }
        graph.verify();
        for (Id i = 0; i < 25; ++i) {
            auto exact = oracle(c, c.row(i), graph.size(), 5);
            for (Mode mode : {Mode::fixed_ef, Mode::fixed_expansions}) {
                auto result = graph.search(c.row(i), 5, {mode, 120}, work);
                require(result.hits == exact, "full-budget exactness");
                require(result.expansions <= 120, "expansion budget exceeded");
            }
            auto adaptive = graph.search(c.row(i), 5, {Mode::adaptive, 48, 0.01, 6}, work);
            require(adaptive.hits.size() == 5 && adaptive.expansions <= 48,
                    "adaptive budget and size");
            require(adaptive.hits ==
                        graph.search(c.row(i), 5, {Mode::adaptive, 48, 0.01, 6}, work).hits,
                    "deterministic repeated query");
        }
        rejects([&] { graph.insert_next(work); });
        rejects([&] { graph.search(c.row(0), 11, {Mode::fixed_ef, 10}, work); });
        auto file = std::filesystem::temp_directory_path() /
                    ("ags-index-test-" + std::to_string(dim) + ".bin");
        graph.save(file.string());
        auto reloaded = Graph::load(c, file.string());
        require(reloaded.search(c.row(3), 5, {Mode::fixed_ef, 25}, work).hits ==
                    graph.search(c.row(3), 5, {Mode::fixed_ef, 25}, work).hits,
                "persisted query");
        Corpus changed = c;
        changed.bytes[0] ^= 1;
        rejects([&] { Graph::load(changed, file.string()); });
        std::filesystem::resize_file(file, std::filesystem::file_size(file) - 1);
        rejects([&] { Graph::load(c, file.string()); });
        std::filesystem::remove(file);
    }
    Corpus ties{1, {0, 0, 2, 2, 4, 6, 8, 10}};
    Graph graph(ties, 4, 12, 2);
    Scratch w(ties.size());
    for (unsigned i = 0; i < ties.size(); ++i)
        graph.insert_next(w);
    std::uint8_t q = 1;
    auto r = graph.search(&q, 4, {Mode::fixed_ef, 8}, w);
    require(r.hits == oracle(ties, &q, 8, 4), "tie ordering");
    std::cout << "Passed independent scalar oracle, insertion prefixes, stable ties, search "
                 "budgets, persistence and corruption checks.\n";
}
