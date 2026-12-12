"""Compile a clean native reference and cross-check it with the separate Python scorer."""

from pack import cache, root, audit, numeric, plain, public
from collections import defaultdict, Counter
import subprocess, json, os

os.chdir(cache)
subprocess.run(
    ["clang++", "-std=c++17", "-O3", str(root / "src/main.cpp"), "-o", "retrieve"], check=True
)
for name in ("scifact", "nfcorpus"):
    fixture = cache / name

    def table(filename):
        out = {}
        for row in (fixture / filename).read_text().splitlines():
            key, body = row.split("\t", 1)
            out[int(key)] = body.split()
        return out

    questions = table("queries.tsv")
    index = audit.ReferenceIndex(table("docs.tsv"))
    oracle = {q: index.search(words) for q, words in questions.items()}
    data = {
        q: {"text": " ".join(words), "hits": oracle[q][0], "work": {}}
        for q, words in questions.items()
    }
    native = json.loads((public / "benchmark.json").read_text())[name]
    for k in audit.CUTOFFS:
        ranks = fixture / "rank.tsv"
        counters = fixture / "work.tsv"
        subprocess.run(
            [
                str(cache / "retrieve"),
                "--docs",
                str(fixture / "docs.tsv"),
                "--queries",
                str(fixture / "queries.tsv"),
                "--k",
                str(k),
                "--rankings",
                str(ranks),
                "--work",
                str(counters),
            ],
            check=True,
        )
        work = audit.validate_outputs(
            audit.read_tsv(ranks), audit.read_tsv(counters), k, oracle, questions
        )
        for q, v in data.items():
            v["work"][k] = {
                method: [work[q, method][c] for c in audit.COUNTERS] for method in audit.METHODS
            }
        for row in native:
            if row["k"] != k:
                continue
            for field in audit.COUNTERS:
                assert row[field] == sum(work[q, row["method"]][field] for q in questions)
    (fixture / "reference.json").write_text(plain(data))
    print(
        name,
        len(data) * len(audit.METHODS) * len(audit.CUTOFFS),
        "verified against the independent upstream Python scorer and published work totals",
        flush=True,
    )
