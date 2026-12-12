"""Create the two search indexes and native test fixtures from pinned BEIR releases."""

from pathlib import Path
from zipfile import ZipFile
from collections import Counter, defaultdict
import csv, gzip, hashlib, io, json, re, struct, subprocess, sys, os

here = Path(__file__).resolve().parent
root = here / ".inputs" / "exact-ranked-retrieval"
graph = here / ".inputs" / "adaptive-graph-search"
public = here / "public"
cache = here / "cache"
for p in (public, cache):
    p.mkdir(exist_ok=True)
sys.dont_write_bytecode = True
sys.path.insert(0, str(root / "tools"))
import audit, corpus_transfer, prepare

scifact = json.loads((root / "data/source.json").read_text())
digests = {"scifact": scifact["archive_sha256"], "nfcorpus": corpus_transfer.ARCHIVE}


def plain(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def numeric(path):
    def field(s):
        if not s:
            return None
        try:
            return int(s)
        except ValueError:
            try:
                return float(s)
            except ValueError:
                return s

    with path.open() as stream:
        return [{k: field(v) for k, v in row.items()} for row in csv.DictReader(stream)]


def rows(z, name, table):
    selected = z.read(f"{name}/{table}.jsonl")
    if name == "scifact":
        assert sha(selected) == scifact["source_sha256"][f"{name}/{table}.jsonl"]
    prefix = ("MED-" if table == "corpus" else "PLAIN-") if name == "nfcorpus" else ""
    return corpus_transfer.integer_ids(map(json.loads, selected.splitlines()), prefix)


def trimmed(r):
    return " ".join(r.split())


def pmid(r):
    url = r.get("metadata", {}).get("url", "").strip()
    hit = re.search(r"/(?:pubmed/\s*|pubmed\?term=|pmid/)(\d{3,9})(?:\D|$)", url)
    if hit:
        return int(hit.group(1))
    pmc = re.search(r"/articles/(PMC\d+)", url)
    return pmc.group(1) if pmc else ""


def pack(name):
    url = f"https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/{name}.zip"
    path = cache / f"{name}.zip"
    if not path.exists():
        subprocess.run(
            [
                "curl",
                "--fail",
                "--silent",
                "--show-error",
                "--location",
                "--retry",
                "2",
                url,
                "-o",
                str(path),
            ],
            check=True,
        )
    assert sha(path.read_bytes()) == digests[name]
    with ZipFile(path) as z:
        docs = rows(z, name, "corpus")
        qs = rows(z, name, "queries")
        qrels = z.read(f"{name}/qrels/test.tsv").decode()
    ids = set(
        int(r["query-id"].removeprefix("PLAIN-"))
        for r in csv.DictReader(io.StringIO(qrels), delimiter="\t")
    )
    fixture = cache / name
    fixture.mkdir(exist_ok=True)
    tokens = lambda r: prepare.tokens((r.get("title", "") + " " + r["text"]).strip())
    for target, rows_ in [("docs", docs), ("queries", {i: qs[i] for i in ids})]:
        text = "".join(f"{i}\t{tokens(r)}\n" for i, r in sorted(rows_.items()))
        if name == "scifact":
            assert (
                sha(text.encode()) == scifact["release_sha256_uncompressed"][f"{target}.tsv.gz"]
            )
        (fixture / f"{target}.tsv").write_text(text)
    assert (len(docs), len(ids)) == ((5183, 300) if name == "scifact" else (3633, 323))
    vocab = defaultdict(list)
    table = []
    for offset, (id, r) in enumerate(sorted(docs.items())):
        words = tokens(r).split()
        for term, tf in Counter(words).items():
            vocab[term].append((offset, tf))
        snippet = r["text"].split()
        excerpt = " ".join(snippet[:20]) + ("…" if len(snippet) > 20 else "")
        table.append([id, len(words), trimmed(r["title"]), excerpt, pmid(r)])
    payload = bytearray()
    lex = []
    for word, pairs in sorted(vocab.items()):
        # Unsigned LEB128. Low two bits encode tf = 1, 2, 3 or the extended marker.
        lex.append([word, len(pairs)])
        previous = -1

        def varint(value):
            while value >= 128:
                payload.append(128 | (value & 127))
                value >>= 7
            payload.append(value)

        for pos, tf in pairs:
            varint(((pos - previous - 1) << 2) + min(tf - 1, 3))
            if tf > 3:
                varint(tf - 4)
            previous = pos
    meta = plain({"corpus": name, "docs": table, "lex": lex}).encode()
    packed = struct.pack("<I", len(meta)) + meta + payload
    body = gzip.compress(packed, compresslevel=9, mtime=0)
    (public / f"{name}.bin").write_bytes(body)
    print(name, len(lex), len(table), len(packed), len(body), flush=True)
    return {
        "url": url,
        "sha256": digests[name],
        "packed_sha256": sha(body),
        "content_sha256": sha(packed),
        "documents": len(table),
        "vocabulary": len(lex),
        "tokens": sum(row[1] for row in table),
        "testQueries": len(ids),
    }


if __name__ == "__main__":
    files = {name: pack(name) for name in digests}
    bench = {
        "scifact": numeric(root / "results/summary.csv"),
        "nfcorpus": numeric(root / "results/nfcorpus.csv"),
        "latency": json.loads((root / "results/latency.json").read_text()),
        "sources": files,
    }
    (public / "benchmark.json").write_text(plain(bench))
    for repo, filename in [(root, "retrieval"), (graph, "graph")]:
        (public / f"{filename}-LICENSE.txt").write_bytes((repo / "LICENSE").read_bytes())
