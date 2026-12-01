// Narrow ABI used to time both search libraries from the same single-query Python harness.
#include "index.hpp"
#include <filesystem>
#include <memory>

namespace {
thread_local std::string last_error;
struct Handle {
    ann::Corpus corpus;
    ann::Graph graph;
    ann::Scratch scratch;
    Handle(const char* data, const char* index)
        : corpus(ann::read_corpus(data)), graph(ann::Graph::load(corpus, index)),
          scratch(corpus.size()) {}
};
} // namespace
extern "C" {
const char* ags_error() {
    return last_error.c_str();
}
void* ags_open(const char* data, const char* index) {
    try {
        return new Handle(data, index);
    } catch (const std::exception& e) {
        last_error = e.what();
        return nullptr;
    }
}
void ags_close(void* p) {
    delete static_cast<Handle*>(p);
}
int ags_search(void* raw, const std::uint8_t* q, unsigned k, int mode, unsigned budget, double gap,
               unsigned first_check, std::int64_t* ids, std::uint64_t* calls,
               std::uint32_t* expanded) {
    try {
        if (!raw || !q || !ids || !calls || !expanded || mode < 0 || mode > 3)
            throw std::invalid_argument("invalid ABI argument");
        auto& h = *static_cast<Handle*>(raw);
        auto r = h.graph.search(q, k, {static_cast<ann::Mode>(mode), budget, gap, first_check},
                                h.scratch);
        if (r.hits.size() != k)
            throw std::runtime_error("graph yielded too few neighbors");
        for (std::size_t i = 0; i < k; ++i)
            ids[i] = r.hits[i].second;
        *calls = r.distance_calls;
        *expanded = r.expansions;
        return 0;
    } catch (const std::exception& e) {
        last_error = e.what();
        return -1;
    }
}
}
