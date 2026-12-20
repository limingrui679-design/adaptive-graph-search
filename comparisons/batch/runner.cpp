#include "cursor.hpp"
#include <iostream>
#include <set>
using namespace batch;

static void print(const Cursor& c) {
    for (const auto& hit : c.hits())
        std::cout << ',' << hit.second;
    std::cout << '\n';
}

static void measure(const Layout& g, const Corpus& queries) {
    std::vector<Dist> distances(g.data.size());
    Scratch scratch(g.data.size());
    for (Id q = 0; q < queries.size(); ++q) {
        const auto* ptr = queries.row(q);
        for (Id i = 0; i < g.data.size(); ++i)
            distances[i] = squared_l2(ptr, g.data.row(i), queries.dim);
        std::nth_element(distances.begin(), distances.begin() + k - 1, distances.end());
        const auto cutoff = distances[k - 1];
        // The original expansion-limited search must agree at its own stop.
        const auto native = g.native.search(ptr, k, Policy{Mode::fixed_expansions, 24}, scratch);
        Cursor witness(g, ptr);
        check(native.distance_calls >= witness.common_calls(), "native accounting");
        witness.advance(static_cast<unsigned>(native.distance_calls - witness.common_calls()));
        const auto matches = witness.hits();
        check(native.hits.size() == k &&
                  std::equal(matches.begin(), matches.end(), native.hits.begin()),
              "native search mismatch");

        Cursor c(g, ptr);
        for (unsigned step = 1; step <= ceiling; ++step) {
            c.advance(quantum);
            if (step < floor_blocks)
                continue;
            auto s = c.state();
            auto hits = c.hits();
            const auto good =
                std::count_if(hits.begin(), hits.end(), [&](Hit h) { return h.first <= cutoff; });
            std::cout << q << ',' << step << ',' << c.common_calls() << ',' << s.near << ','
                      << s.radius << ',' << s.changes << ',' << cutoff << ',' << good;
            print(c);
        }
    }
}

static void run(const Layout& g, const Corpus& queries) {
    std::array<Table, 3> rules;
    for (auto& table : rules)
        for (auto& row : table)
            for (auto& x : row)
                check(bool(std::cin >> x), "incomplete priorities");
    for (unsigned mode = 0; mode < 5; ++mode) {
        for (Id i = 1024; i < queries.size(); i += batch_size) {
            std::vector<Cursor> batch;
            batch.reserve(batch_size);
            for (Id j = 0; j < batch_size; ++j)
                batch.emplace_back(g, queries.row(i + j));
            for (unsigned target : {5, 7, 9}) {
                if (!mode)
                    for (auto& c : batch)
                        c.advance(target * quantum - c.base_calls());
                else
                    allocate(batch, target, mode == 1 ? nullptr : &rules[mode - 2]);
                uint64_t count = 0;
                for (Id j = 0; j < batch_size; ++j) {
                    const auto& c = batch[j];
                    count += c.base_calls();
                    std::cout << mode << ',' << i + j << ',' << target << ','
                              << c.base_calls() / quantum << ',' << c.common_calls();
                    print(c);
                }
                check(count == batch_size * target * quantum, "unequal batch cost");
            }
        }
    }
}

static void test(const Layout& g, const Corpus& queries) {
    // Construct legal pauses including every intra-block boundary and empty resumes.
    std::mt19937 engine(812);
    for (Id q = 0; q < 64; ++q) {
        const auto* x = queries.row(q);
        Cursor a(g, x), b(g, x);
        for (unsigned step = 1; step <= ceiling; ++step) {
            unsigned left = quantum;
            while (left) {
                unsigned take = 1 + engine() % left;
                a.advance(take);
                a.advance(0);
                left -= take;
            }
            b.advance(quantum);
            check(a.hits() == b.hits() && a.base_calls() == step * quantum, "incremental prefix");
            if (step >= floor_blocks)
                check(a.state().cell() == b.state().cell(), "resume changed cell");
        }
    }
    Table zero{};
    std::vector<Cursor> batch;
    for (Id j = 0; j < 32; ++j)
        batch.emplace_back(g, queries.row(j));
    for (unsigned n = floor_blocks; n <= ceiling; ++n) {
        allocate(batch, n, &zero);
        for (auto& c : batch)
            check(c.base_calls() == n * quantum, "unbalanced tie break");
    }
    for (unsigned n : {2, 6, 11}) {
        bool failed = false;
        try {
            allocate(batch, n, &zero);
        } catch (const std::runtime_error&) {
            failed = true;
        }
        check(failed, "accepted invalid or decreasing quota");
    }
    check(State{0, 0, 0}.cell() == 0 && State{100, 100, 1}.cell() == 4 &&
              State{108, 100, 2}.cell() == 7 && State{125, 100, 3}.cell() == 11,
          "cell threshold");
}

int main(int argc, char** argv) {
    try {
        check(argc == 5, "usage: runner measure|run|test BASE QUERIES INDEX");
        auto base = read_corpus(argv[2]), queries = read_corpus(argv[3]);
        check(base.dim == queries.dim && queries.size() >= 1056 && queries.size() % batch_size == 0,
              "query shape");
        const Layout g(base, argv[4]);
        const std::string_view op(argv[1]);
        if (op == "measure")
            measure(g, queries);
        else if (op == "run")
            run(g, queries);
        else if (op == "test")
            test(g, queries);
        else
            throw std::invalid_argument("unknown mode");
    } catch (const std::exception& err) {
        std::cerr << err.what() << '\n';
        return 1;
    }
}
