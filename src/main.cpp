#include "index.hpp"
#include <chrono>
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <sstream>

using Clock = std::chrono::steady_clock;

unsigned argument(const char* text) {
    std::size_t used = 0;
    if (!text[0] || text[0] == '-')
        throw std::invalid_argument("expected nonnegative integer");
    auto value = std::stoull(text, &used);
    if (text[used] != '\0' || value > std::numeric_limits<unsigned>::max())
        throw std::invalid_argument("invalid integer");
    return static_cast<unsigned>(value);
}
ann::Policy parse(const std::string& name, unsigned budget, double gap) {
    if (name == "ef")
        return {ann::Mode::fixed_ef, budget};
    if (name == "fixed")
        return {ann::Mode::fixed_expansions, budget};
    if (name == "adaptive")
        return {ann::Mode::adaptive, budget, gap};
    if (name == "gap")
        return {ann::Mode::gap_only, budget, gap};
    throw std::invalid_argument("unknown search policy");
}

int run(int argc, char** argv) {
    if (argc < 2)
        throw std::invalid_argument("expected build or query");
    std::string command = argv[1];
    if (command == "inspect" && argc == 4) {
        auto corpus = ann::read_corpus(argv[2]);
        auto graph = ann::Graph::load(corpus, argv[3]);
        auto stats = graph.statistics();
        std::cout << "{\"rows\":" << graph.size() << ",\"base_edges\":" << stats.base_edges
                  << ",\"reachable_from_base_entry\":" << stats.reached_from_entry
                  << ",\"zero_incoming_at_base\":" << stats.zero_incoming
                  << ",\"reachable_via_layers\":" << stats.reachable_via_layers
                  << ",\"exact_tail_ids\":[";
        bool first = true;
        for (auto id : graph.exact_tail()) {
            if (!first)
                std::cout << ',';
            std::cout << id;
            first = false;
        }
        std::cout << "]}\n";
        return 0;
    }
    if (command == "build" && argc == 7) {
        auto corpus = ann::read_corpus(argv[2]);
        const auto start = Clock::now();
        ann::Graph graph(corpus, argument(argv[4]), argument(argv[5]), argument(argv[6]));
        ann::Scratch work(corpus.size());
        for (std::size_t i = 0; i < corpus.size(); ++i) {
            graph.insert_next(work);
            if ((i + 1) % 50000 == 0)
                std::cerr << "indexed " << i + 1 << '/' << corpus.size() << '\n';
        }
        graph.seal();
        const double elapsed = std::chrono::duration<double>(Clock::now() - start).count();
        graph.verify();
        const std::string temporary = std::string(argv[3]) + ".partial";
        graph.save(temporary);
        std::filesystem::rename(temporary, argv[3]);
        std::cout << std::setprecision(12) << "{\"rows\":" << graph.size()
                  << ",\"build_seconds\":" << elapsed << ",\"max_layer\":" << graph.max_level()
                  << ",\"graph_bytes\":" << std::filesystem::file_size(argv[3])
                  << ",\"descriptor_bytes\":" << corpus.bytes.size() << "}\n";
        return 0;
    }
    if (command == "query" && argc == 10) {
        auto corpus = ann::read_corpus(argv[2]);
        auto graph = ann::Graph::load(corpus, argv[3]);
        auto queries = ann::read_corpus(argv[4]);
        if (queries.dim != corpus.dim)
            throw std::runtime_error("dimension mismatch");
        std::ifstream ids(argv[5]);
        if (!ids)
            throw std::runtime_error("cannot open query list");
        std::vector<ann::Id> order;
        ann::Id id;
        while (ids >> id) {
            if (id >= queries.size())
                throw std::out_of_range("query id");
            order.push_back(id);
        }
        if (!ids.eof() || order.empty())
            throw std::runtime_error("invalid or empty query list");
        auto k = argument(argv[6]);
        auto policy = parse(argv[7], argument(argv[8]), std::stod(argv[9]));
        ann::Scratch work(corpus.size());
        for (std::size_t i = 0; i < std::min<std::size_t>(64, order.size()); ++i)
            graph.search(queries.row(order[i]), k, policy, work);
        std::cout << "query_id,latency_us,distance_calls,expansions,neighbor_ids\n";
        for (auto q : order) {
            const auto start = Clock::now();
            auto result = graph.search(queries.row(q), k, policy, work);
            const auto us = std::chrono::duration<double, std::micro>(Clock::now() - start).count();
            std::cout << q << ',' << std::fixed << std::setprecision(3) << us << ','
                      << result.distance_calls << ',' << result.expansions << ',';
            for (std::size_t i = 0; i < result.hits.size(); ++i) {
                if (i)
                    std::cout << ' ';
                std::cout << result.hits[i].second;
            }
            std::cout << '\n';
        }
        return 0;
    }
    throw std::invalid_argument(
        "build BASE INDEX M EF_CONSTRUCTION SEED | query BASE INDEX QUERIES IDS K MODE BUDGET GAP");
}
int main(int argc, char** argv) {
    try {
        return run(argc, argv);
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
