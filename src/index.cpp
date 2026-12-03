#include "index.hpp"
#include <array>
#include <filesystem>
#include <istream>
#include <numeric>
#include <ostream>
#include <type_traits>

namespace ann {
namespace {
const auto nearest_first = std::greater<Hit>{};
template <class Order> void push(std::vector<Hit>& heap, Hit hit, Order order) {
    heap.push_back(hit);
    std::push_heap(heap.begin(), heap.end(), order);
}
template <class Order> Hit pop(std::vector<Hit>& heap, Order order) {
    std::pop_heap(heap.begin(), heap.end(), order);
    Hit best = heap.back();
    heap.pop_back();
    return best;
}
bool keep(std::vector<Hit>& heap, Hit hit, unsigned cap) {
    if (heap.size() == cap) {
        if (hit >= heap.front())
            return false;
        pop(heap, std::less<Hit>{});
    }
    push(heap, hit, std::less<Hit>{});
    return true;
}
std::uint64_t fingerprint(const Corpus& c) {
    std::uint64_t h = 14695981039346656037ULL;
    for (auto b : c.bytes) {
        h ^= b;
        h *= 1099511628211ULL;
    }
    return h;
}
template <class T> void write_one(std::ostream& s, T v) {
    s.write(reinterpret_cast<const char*>(&v), sizeof(T));
}
template <class T> T read_one(std::istream& s) {
    T v{};
    s.read(reinterpret_cast<char*>(&v), sizeof(T));
    if (!s)
        throw std::runtime_error("truncated binary input");
    return v;
}
template <class T> void write_vec(std::ostream& s, const std::vector<T>& v, std::size_t size) {
    if (size)
        s.write(reinterpret_cast<const char*>(v.data()), std::streamsize(size * sizeof(T)));
}
template <class T> void read_vec(std::istream& s, std::vector<T>& v, std::size_t size) {
    if (size)
        s.read(reinterpret_cast<char*>(v.data()), std::streamsize(size * sizeof(T)));
    if (!s)
        throw std::runtime_error("truncated adjacency data");
}
} // namespace

Corpus read_corpus(const std::string& path) {
    std::ifstream s(path, std::ios::binary);
    std::uint32_t n = 0, dim = 0;
    s.read(reinterpret_cast<char*>(&n), 4);
    s.read(reinterpret_cast<char*>(&dim), 4);
    if (!s || n == 0 || dim == 0 || dim > 65535 ||
        std::filesystem::file_size(path) != 8 + std::uint64_t(n) * dim)
        throw std::runtime_error("invalid matrix: " + path);
    Corpus result{dim, std::vector<std::uint8_t>(std::size_t(n) * dim)};
    s.read(reinterpret_cast<char*>(result.bytes.data()), result.bytes.size());
    if (!s)
        throw std::runtime_error("truncated matrix: " + path);
    return result;
}

Graph::Graph(const Corpus& data, unsigned degree, unsigned construction_width, std::uint64_t seed)
    : data_(data), degree_(degree), construction_width_(construction_width), seed_(seed),
      rng_(seed) {
    if (!data.dim || data.dim > 65535 || data.bytes.size() % data.dim || data.size() >= no_id)
        throw std::invalid_argument("invalid descriptor matrix");
    if (degree < 2 || degree > 120 || construction_width < degree)
        throw std::invalid_argument("degree must be 2..120 and construction width >= degree");
    base_links_.resize(data.size() * width(0));
    levels_.resize(data.size());
    base_counts_.resize(data.size());
    tower_offsets_.resize(data.size());
}

std::span<const Id> Graph::links(Id id, unsigned layer) const {
    if (!layer)
        return {base_links_.data() + std::size_t(id) * width(0), base_counts_[id]};
    auto slot = tower_slot(id, layer);
    return {tower_links_.data() + slot * width(layer), tower_counts_[slot]};
}
void Graph::set_links(Id id, unsigned layer, const std::vector<Id>& neighbors) {
    std::size_t slot = layer ? tower_slot(id, layer) : id;
    auto& adj = layer ? tower_links_ : base_links_;
    auto& counts = layer ? tower_counts_ : base_counts_;
    std::copy(neighbors.begin(), neighbors.end(), adj.begin() + slot * width(layer));
    counts[slot] = static_cast<std::uint8_t>(neighbors.size());
}
Hit Graph::greedy(const std::uint8_t* q, Hit here, unsigned layer, Scratch& work) const {
    while (true) {
        Hit next = here;
        for (Id id : links(here.second, layer))
            next = std::min(next, Hit{measure(q, id, work), id});
        if (next == here)
            return here;
        here = next;
    }
}
void Graph::explore_ef(const std::uint8_t* q, Hit from, unsigned layer, unsigned ef,
                       Scratch& w) const {
    // A bounded max-heap of winners supplies the stopping radius; only the min-heap is expanded.
    w.frontier.clear();
    w.best.clear();
    if (++w.epoch == 0) {
        std::fill(w.seen.begin(), w.seen.end(), 0);
        w.epoch = 1;
    }
    w.visit(from.second);
    w.frontier.push_back(from);
    w.best.push_back(from);
    while (!w.frontier.empty()) {
        if (w.best.size() == ef && w.frontier.front() > w.best.front())
            break;
        auto here = pop(w.frontier, nearest_first);
        ++w.expanded;
        for (Id id : links(here.second, layer)) {
            if (!w.visit(id))
                continue;
            Hit h{measure(q, id, w), id};
            if (w.best.size() == ef && h >= w.best.front())
                continue;
            keep(w.best, h, ef);
            push(w.frontier, h, nearest_first);
        }
    }
}
void Graph::choose_diverse(const std::vector<Hit>& sorted, unsigned cap,
                           std::vector<Id>& out) const {
    out.clear();
    for (const auto& [center_dist, id] : sorted) {
        bool redundant = false;
        for (Id other : out) {
            if (squared_l2(data_.row(id), data_.row(other), data_.dim) < center_dist) {
                redundant = true;
                break;
            }
        }
        if (!redundant)
            out.push_back(id);
        if (out.size() == cap)
            break;
    }
}
void Graph::add_reciprocal(Id target, Id incoming, unsigned layer, Scratch& w) {
    auto old = links(target, layer);
    if (old.size() < width(layer)) {
        auto slot = layer ? tower_slot(target, layer) : target;
        auto& adj = layer ? tower_links_ : base_links_;
        auto& counts = layer ? tower_counts_ : base_counts_;
        adj[slot * width(layer) + counts[slot]++] = incoming;
        return;
    }
    const auto* q = data_.row(target);
    w.candidates.clear();
    for (auto id : old)
        w.candidates.emplace_back(squared_l2(q, data_.row(id), data_.dim), id);
    w.candidates.emplace_back(squared_l2(q, data_.row(incoming), data_.dim), incoming);
    std::sort(w.candidates.begin(), w.candidates.end());
    choose_diverse(w.candidates, width(layer), w.selected);
    set_links(target, layer, w.selected);
}
void Graph::insert_next(Scratch& w) {
    if (sealed_)
        throw std::logic_error("cannot insert into a sealed index");
    if (w.seen.size() != data_.size() || count_ >= data_.size())
        throw std::out_of_range("invalid insertion");
    unsigned level = 0;
    // Geometric levels generated by integer draws, with identical seeds across standard libraries.
    while (level < 31 && rng_() < std::numeric_limits<std::uint64_t>::max() / degree_)
        ++level;
    Id id = count_++;
    levels_[id] = static_cast<std::uint8_t>(level);
    if (tower_counts_.size() + level >= no_id)
        throw std::overflow_error("tower offsets overflow");
    tower_offsets_[id] = static_cast<Id>(tower_counts_.size());
    tower_counts_.resize(tower_counts_.size() + level);
    tower_links_.resize(tower_counts_.size() * degree_);
    if (entry_ == no_id) {
        entry_ = id;
        max_level_ = level;
        return;
    }
    const auto* q = data_.row(id);
    Hit here{squared_l2(q, data_.row(entry_), data_.dim), entry_};
    w.start();
    for (unsigned l = max_level_; l > level; --l)
        here = greedy(q, here, l, w);
    for (int l = static_cast<int>(std::min(level, max_level_)); l >= 0; --l) {
        explore_ef(q, here, l, construction_width_, w);
        std::sort(w.best.begin(), w.best.end());
        here = w.best.front();
        choose_diverse(w.best, degree_, w.selected);
        set_links(id, l, w.selected);
        for (Id other : links(id, l))
            add_reciprocal(other, id, l, w);
    }
    if (level > max_level_) {
        entry_ = id;
        max_level_ = level;
    }
}

QueryResult Graph::search(const std::uint8_t* q, unsigned k, Policy policy, Scratch& w) const {
    if (!k || k > count_ || policy.budget < k || !policy.first_check || policy.gap < 0 ||
        !std::isfinite(policy.gap) || w.seen.size() != data_.size())
        throw std::invalid_argument("invalid query parameters");
    w.start();
    Hit root{measure(q, entry_, w), entry_};
    for (unsigned l = max_level_; l > 0; --l)
        root = greedy(q, root, l, w);
    if (policy.mode == Mode::fixed_ef) {
        explore_ef(q, root, 0, policy.budget, w);
    } else {
        w.visit(root.second);
        w.frontier.push_back(root);
        w.best.push_back(root);
        unsigned next_check = policy.first_check;
        // A visited ID cannot re-enter the top k after eviction. Each successful
        // admission therefore changes the winner set until the next checkpoint.
        std::uint64_t admissions = 0;
        std::uint64_t last_checkpoint = std::numeric_limits<std::uint64_t>::max();
        while (w.expanded < policy.budget && !w.frontier.empty()) {
            auto h = pop(w.frontier, nearest_first);
            ++w.expanded;
            for (Id id : links(h.second, 0)) {
                if (!w.visit(id))
                    continue;
                Hit c{measure(q, id, w), id};
                push(w.frontier, c, nearest_first);
                admissions += keep(w.best, c, k);
            }
            if (policy.mode == Mode::fixed_expansions || w.expanded != next_check)
                continue;
            next_check =
                static_cast<unsigned>(std::min<std::uint64_t>(policy.budget, 2ULL * next_check));
            if (w.best.size() < k)
                continue;
            const auto kth = w.best.front().first;
            const double margin = w.frontier.empty() ? std::numeric_limits<double>::infinity()
                                                     : (double(w.frontier.front().first) - kth) /
                                                           std::max<Dist>(1, kth);
            if (margin >= policy.gap &&
                (policy.mode == Mode::gap_only || admissions == last_checkpoint))
                break;
            last_checkpoint = admissions;
        }
    }
    // Complete the requested result when a small directed component runs out of candidates.
    if (w.best.size() < k) {
        w.best.clear();
        for (Id id = 0; id < count_; ++id)
            keep(w.best, {measure(q, id, w), id}, k);
        std::sort(w.best.begin(), w.best.end());
    } else {
        std::sort(w.best.begin(), w.best.end());
        w.best.resize(k);
        // Directed pruning can leave a descriptor unreachable even after descending all levels.
        // The sealed index scores precisely that small set for every query.
        for (Id id : exact_tail_) {
            Hit h{measure(q, id, w), id};
            if (h < w.best.back()) {
                auto position = std::lower_bound(w.best.begin(), w.best.end(), h);
                w.best.insert(position, h);
                w.best.pop_back();
            }
        }
    }
    return {w.best, w.calls, w.expanded};
}

void Graph::seal() {
    if (sealed_)
        return;
    if (!count_)
        throw std::logic_error("cannot seal an empty index");
    sealed_statistics_ = analyze_reachability(&exact_tail_);
    sealed_ = true;
}
GraphStatistics Graph::statistics() const {
    return sealed_ ? sealed_statistics_ : analyze_reachability(nullptr);
}
GraphStatistics Graph::analyze_reachability(std::vector<Id>* missed) const {
    if (!count_)
        return {0, 0, 0, 0};
    std::vector<unsigned char> incoming(count_, 0), visited(count_, 0);
    std::uint64_t edges = 0;
    for (Id u = 0; u < count_; ++u) {
        auto neighbors = links(u, 0);
        edges += neighbors.size();
        for (Id v : neighbors)
            incoming[v] = 1;
    }
    std::vector<Id> reachable{entry_};
    visited[entry_] = 1;
    auto expand = [&](unsigned layer) {
        for (std::size_t i = 0; i < reachable.size(); ++i) {
            for (Id v : links(reachable[i], layer)) {
                if (!visited[v]) {
                    visited[v] = 1;
                    reachable.push_back(v);
                }
            }
        }
    };
    expand(0);
    auto base_reach = static_cast<Id>(reachable.size());
    std::fill(visited.begin(), visited.end(), 0);
    reachable.assign(1, entry_);
    visited[entry_] = 1;
    // Every node reached on an upper level can descend to itself at the next level.
    for (int layer = static_cast<int>(max_level_); layer >= 0; --layer)
        expand(layer);
    if (missed) {
        missed->clear();
        for (Id id = 0; id < count_; ++id)
            if (!visited[id])
                missed->push_back(id);
    }
    return {edges, base_reach, static_cast<Id>(std::count(incoming.begin(), incoming.end(), 0)),
            static_cast<Id>(reachable.size())};
}

void Graph::verify() const {
    if (!count_ || entry_ >= count_ || max_level_ > 31 || levels_[entry_] != max_level_)
        throw std::runtime_error("invalid entry point");
    std::size_t slots = 0;
    std::vector<Id> seen;
    for (Id u = 0; u < count_; ++u) {
        if (levels_[u] > max_level_ || tower_offsets_[u] != slots ||
            slots + levels_[u] > tower_counts_.size())
            throw std::runtime_error("invalid tower");
        slots += levels_[u];
        for (unsigned l = 0; l <= levels_[u]; ++l) {
            unsigned n = l ? tower_counts_[tower_slot(u, l)] : base_counts_[u];
            if (n > width(l))
                throw std::runtime_error("degree exceeds capacity");
            auto row = links(u, l);
            seen.assign(row.begin(), row.end());
            std::sort(seen.begin(), seen.end());
            if (std::adjacent_find(seen.begin(), seen.end()) != seen.end())
                throw std::runtime_error("duplicate edge");
            for (auto v : seen)
                if (v >= count_ || v == u || levels_[v] < l)
                    throw std::runtime_error("invalid edge");
        }
    }
    if (slots != tower_counts_.size())
        throw std::runtime_error("tower count mismatch");
}

void Graph::save(const std::string& path) const {
    if (count_ != data_.size())
        throw std::runtime_error("only complete indexes can be saved");
    std::ofstream s(path, std::ios::binary);
    if (!s)
        throw std::runtime_error("cannot save index");
    s.write("AGSIDX01", 8);
    write_one(s, data_.dim);
    write_one(s, count_);
    write_one(s, degree_);
    write_one(s, construction_width_);
    write_one(s, seed_);
    write_one(s, fingerprint(data_));
    write_one(s, entry_);
    write_one(s, max_level_);
    write_one(s, static_cast<Id>(tower_counts_.size()));
    write_vec(s, levels_, count_);
    write_vec(s, base_counts_, count_);
    write_vec(s, tower_offsets_, count_);
    write_vec(s, base_links_, base_links_.size());
    write_vec(s, tower_counts_, tower_counts_.size());
    write_vec(s, tower_links_, tower_links_.size());
    s.close();
    if (!s)
        throw std::runtime_error("index write failed");
}
Graph Graph::load(const Corpus& data, const std::string& path) {
    std::ifstream s(path, std::ios::binary);
    std::array<char, 8> magic{};
    s.read(magic.data(), magic.size());
    if (std::string(magic.data(), magic.size()) != "AGSIDX01")
        throw std::runtime_error("wrong index format");
    auto dim = read_one<unsigned>(s), n = read_one<Id>(s), degree = read_one<unsigned>(s),
         ef = read_one<unsigned>(s);
    auto seed = read_one<std::uint64_t>(s), check = read_one<std::uint64_t>(s);
    if (!data.dim || data.bytes.size() % data.dim || dim != data.dim || n != data.size() ||
        check != fingerprint(data))
        throw std::runtime_error("index and corpus differ");
    Graph g(data, degree, ef, seed);
    g.count_ = n;
    g.entry_ = read_one<Id>(s);
    g.max_level_ = read_one<unsigned>(s);
    auto slots = read_one<Id>(s);
    if (slots > std::uint64_t(n) * 31)
        throw std::runtime_error("invalid number of levels");
    read_vec(s, g.levels_, n);
    read_vec(s, g.base_counts_, n);
    read_vec(s, g.tower_offsets_, n);
    read_vec(s, g.base_links_, g.base_links_.size());
    if (slots != std::accumulate(g.levels_.begin(), g.levels_.end(), std::uint64_t{0}))
        throw std::runtime_error("mismatched tower size");
    g.tower_counts_.resize(slots);
    g.tower_links_.resize(std::size_t(slots) * degree);
    read_vec(s, g.tower_counts_, slots);
    read_vec(s, g.tower_links_, g.tower_links_.size());
    if (s.peek() != std::istream::traits_type::eof())
        throw std::runtime_error("unexpected trailing bytes");
    g.verify();
    g.seal();
    return g;
}
} // namespace ann
