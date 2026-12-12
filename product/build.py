"""Extract the upstream C++17 rankers, add tracing and bind them as WASI exports."""

from pack import root, cache, public, here
import os, subprocess, hashlib

text = (root / "src/engine.hpp").read_text()


def edit(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


def splice(first, after, new):
    global text
    i = text.index(first)
    j = text.index(after, i)
    text = text[:i] + new + text[j:]


# Replace all filesystem and text processing. Host supplies the active postings only.
splice("using Record =", "struct Posting", "")
splice(
    "    explicit Index(",
    "    Result exhaustive(",
    """    void set_docs(const unsigned *p, unsigned n) {
        ids_.assign(p,p+n);
        has_block_bounds_=true;
    }

""",
)
edit("    std::unordered_map<std::string, Term> terms_;", "")
edit('throw std::invalid_argument("k must be positive");', "__builtin_trap();")
edit(
    'throw std::logic_error("Block search requires block bounds at construction");',
    "__builtin_trap();",
)
# Traces are collected on a separate untimed pass.
edit(
    "            if (pivot == cursors.size()) break;",
    """            if (pivot == cursors.size()) {
                observe(-2, ids_[cursors.front().doc()], ids_.back(),bound,top.threshold(),true,0,0);
                break;
            }""",
)
edit(
    "                // For every document before the pivot, only the prefix of",
    """                if (tracing) {
                    Score prefix=0;
                    for (auto& cursor : cursors) {
                        if (cursor.doc()>=target) break;
                        prefix+=cursor.term->upper;
                    }
                    observe(-1,ids_[cursors.front().doc()],ids_[target],prefix,top.threshold(),true,0,0);
                }
                // For every document before the pivot, only the prefix of""",
)
edit(
    "        if (best_first) {",
    """        auto event = [&](std::size_t block, Score bound, bool skip) {
            const auto threshold=top.threshold();
            const auto before=work;
            if (!skip) score_block(query,block,top,work);
            observe(block,ids_[block*block_size],ids_[std::min((block+1)*block_size,ids_.size())-1],
                    bound,threshold,skip,work.posting_scores_added-before.posting_scores_added,
                    work.candidates_scored-before.candidates_scored);
        };
        if (best_first) {""",
)
edit(
    "                    work.blocks_skipped += n - i;",
    """                    work.blocks_skipped += n - i;
                    if (tracing)
                        for(auto j=i;j<n;++j) event(order[j].block,order[j].bound,true);""",
)
edit(
    "                score_block(query, order[i].block, top, work);",
    "                event(order[i].block,order[i].bound,false);",
)
edit(
    """                if (block_bound(query, block, work) < top.threshold()) ++work.blocks_skipped;
                else score_block(query, block, top, work);""",
    """                const auto bound=block_bound(query,block,work);
                const auto skip=bound<top.threshold();
                if (skip) ++work.blocks_skipped;
                event(block,bound,skip);""",
)
(cache / "kernel.hpp").write_text(text)
sdk = os.environ.get("WASI_SDK_PATH", str(cache / "wasi-sdk"))
out = public / "rank.wasm"
subprocess.run(
    [
        sdk + "/bin/clang++",
        "-std=c++17",
        "-fno-exceptions",
        "-fno-rtti",
        "-O3",
        "-flto",
        "-mexec-model=reactor",
        "-Wl,--strip-all",
        "-Wl,--initial-memory=6291456",
        "-Wl,--max-memory=33554432",
        "-I" + str(cache),
        str(here / "bridge.cpp"),
        "-o",
        str(out),
    ],
    check=True,
)
print("Compiled", out.name, out.stat().st_size, hashlib.sha256(out.read_bytes()).hexdigest())
