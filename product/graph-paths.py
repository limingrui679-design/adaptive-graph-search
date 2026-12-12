"""Generate real discovery paths, replay policy checks and verify all observations."""

import csv, gzip, json, statistics, subprocess, os
from pathlib import Path
import numpy as np
from pack import cache, graph, public, numeric, plain, here

results = graph / "results"
os.chdir(cache)
keys = {
    1955: "Early stop, all ten",
    8620: "Early stop, two missed",
    9565: "Stable after 48",
    1358: "Stable after 96",
    1021: "Full budget, two gained",
}


def records(path):
    with gzip.open(path, "rt") as data:
        lookup = {}
        for row in csv.DictReader(data):
            q = int(row["query_id"])
            if q in keys:
                lookup[q] = {
                    "hits": int(row["radius_hits"]),
                    "idHits": int(row["id_hits"]),
                    "calls": int(row["distance_calls"]),
                    "expansions": int(row["expansions"]) if row["expansions"] else None,
                    "medianUs": statistics.median(int(row[f"pass_{p}_ns"]) for p in [1, 2, 3])
                    / 1000,
                    "neighbors": list(map(int, row["neighbor_ids"].split())),
                }
        assert set(lookup) == set(keys)
        return lookup


records_by_policy = {
    path.name[:-7]: records(path)
    for path in sorted((results / "observations").glob("*.csv.gz"))
    if path.name != "exact.csv.gz"
}
src = (graph / "src/index.cpp").read_text()


def edit(old, new):
    global src
    assert src.count(old) == 1, old
    src = src.replace(old, new)


edit("namespace ann {", "#include <iostream>\nnamespace ann {")
edit(
    "    if (policy.mode == Mode::fixed_ef) {",
    r"""    std::cout<<"R "<<root.second<<" "<<root.first<<" "<<w.calls<<"\n";
    if (policy.mode == Mode::fixed_ef) {""",
)
edit(
    "            for (Id id : links(h.second, 0)) {",
    r"""            std::cout<<"E "<<h.second<<" "<<h.first<<"\n";
            for (Id id : links(h.second, 0)) {""",
)
edit(
    "                push(w.frontier, c, nearest_first);",
    r"""                std::cout<<"N "<<c.second<<" "<<c.first<<"\n";
                push(w.frontier, c, nearest_first);""",
)
edit(
    "            if (policy.mode == Mode::fixed_expansions || w.expanded != next_check)",
    r"""            std::cout<<"F "<<w.calls<<" "<<w.best.front().first<<" "<<(w.frontier.empty()?0:w.frontier.front().first)<<"\n";
            if (policy.mode == Mode::fixed_expansions || w.expanded != next_check)""",
)
edit(
    "            if (margin >= policy.gap &&",
    r"""            std::cout<<"C "<<(admissions==last_checkpoint)<<"\n";
            if (margin >= policy.gap &&""",
)
edit(
    "            if (h < w.best.back()) {",
    r"""            std::cout<<"T "<<h.second<<" "<<h.first<<"\n";
            if (h < w.best.back()) {""",
)
src += r"""
int main(int argc,char** argv) {
    auto base=ann::read_corpus("base.u8");
    auto queries=ann::read_corpus("queries.u8");
    auto graph=ann::Graph::load(base,"graph.bin");
    ann::Scratch scratch(base.size());
    for(int i=1;i<argc;i++) {
        unsigned q=std::stoul(argv[i]);
        std::cout<<"Q "<<q<<"\n";
        // An unreachable gap forces the identical prefix to continue to the cap.
        auto run=graph.search(queries.row(q),10,{ann::Mode::adaptive,192,1e10},scratch);
        std::cout<<"A "<<run.expansions<<" "<<run.distance_calls;
        for(auto [d,id]:run.hits) std::cout<<" "<<id;
        std::cout<<"\n";
    }
}
"""
Path("tracer.cpp").write_text(src)
subprocess.run(
    ["clang++", "-O3", "-std=c++20", "-I" + str(graph / "src"), "tracer.cpp", "-o", "tracer"],
    check=True,
)
raw = subprocess.check_output(["./tracer", *map(str, keys)]).decode()
Path("tracer.txt").write_text(raw)
base = np.memmap("base.u8", dtype="u1", mode="r", offset=8, shape=(1000000, 128))
queries = np.memmap("queries.u8", dtype="u1", mode="r", offset=8, shape=(10000, 128))
radii = np.load("radii.npy")
truth = np.load("truth.npy")


def closest(points):
    return sorted(points, key=lambda p: (p[1], p[0]))[:10]


def count(points):
    return sum(d <= radius for _, d in points)


def validate_distance(id, d2):
    diff = queries[q].astype("i4") - base[id].astype("i4")
    assert d2 == int(diff @ diff)


def from_steps(steps, tail):
    found = [[steps[0]["id"], steps[0]["d2"]]]
    for s in steps:
        found += s["visited"]
    return closest(found + tail)


traces = []
for row in raw.splitlines():
    token, *numbers = row.split()
    values = list(map(int, numbers))
    if token == "Q":
        (q,) = values
        radius = int(radii[q])
        parent = {}
        steps = []
        tail = []
        previous = None
    elif token == "R":
        id, d2, calls = values
        validate_distance(id, d2)
        parent[id] = None
        best = [[id, d2]]
        upperCalls = calls
    elif token == "E":
        id, d2 = values
        validate_distance(id, d2)
        step = dict(id=id, d2=d2, parent=parent[id], visited=[], gap=None, stable=None)
        steps.append(step)
    elif token == "N":
        id, d2 = values
        assert id not in parent
        validate_distance(id, d2)
        parent[id] = step["id"]
        step["visited"].append([id, d2])
    elif token == "F":
        newCalls, kth, frontier = values
        assert newCalls == calls + len(step["visited"])
        calls = newCalls
        best = closest(best + step["visited"])
        assert best[-1][1] == kth
        step.update(
            added=len(step["visited"]),
            calls=calls,
            best=best[0][1],
            hits=count(best),
            threshold=kth,
            frontier=frontier,
        )
    elif token == "C":
        stable = bool(values[0])
        assert stable == (best == previous)
        previous = best
        step.update(stable=stable, gap=(frontier - kth) / max(kth, 1))
    elif token == "T":
        id, d2 = values
        validate_distance(id, d2)
        assert id not in parent
        tail.append([id, d2])
    elif token == "A":
        assert values[:2] == [len(steps), calls + len(tail)]
        assert values[2:] == [p[0] for p in from_steps(steps, tail)]
        assert len(steps) == 192 and len(tail) == 6
        rows = {name: each[q] for name, each in records_by_policy.items()}
        for name, rec in rows.items():
            family, cap, margin = name.split("-")
            if family not in ["adaptive", "gap", "fixed"]:
                continue
            n = int(cap)
            if family != "fixed":
                for i, s in enumerate(steps[:n]):
                    if (
                        s["gap"] is not None
                        and s["gap"] >= float(margin)
                        and (family == "gap" or s["stable"])
                    ):
                        n = i + 1
                        break
            answer = from_steps(steps[:n], tail)
            assert n == rec["expansions"] and steps[n - 1]["calls"] + 6 == rec["calls"], (q, name)
            assert [id for id, d in answer] == rec["neighbors"] and count(answer) == rec[
                "hits"
            ], (q, name)
        rec = rows["adaptive-192-0.16"]
        n = rec["expansions"]
        traces.append(
            dict(
                queryId=q,
                label=keys[q],
                radius=radius,
                upperCalls=upperCalls,
                exactIds=truth[q].astype(int).tolist(),
                **rec,
                steps=steps[:n],
                continuation=steps[n:],
                tail=tail,
                observations=rows,
                margin=0.16,
                budget=192,
                fixed=rows["ef-128-0"],
                measured=True,
            )
        )
        print(q, keys[q], rec["hits"], n, rec["calls"], rec["medianUs"], len(parent))
    else:
        raise ValueError(token)
assert len(traces) == len(keys)
art = {name: numeric(results / (name + ".csv")) for name in ["holdout", "validation", "stopping"]}
art.update(
    {
        name: json.loads((results / (name + ".json")).read_text())
        for name in ["selection", "exact", "source", "environment"]
    }
)
art["traces"] = traces
(public / "graph.json").write_text(plain(art))
print("JSON bytes", (public / "graph.json").stat().st_size)
