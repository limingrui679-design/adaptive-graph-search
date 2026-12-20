"""Build fixed, independent image indexes from checksum-verified IDX files."""

import argparse
import gzip
import hashlib
import json
import struct
import subprocess
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SOURCES = {
    "mnist": (
        "https://storage.googleapis.com/cvdf-datasets/mnist/",
        "440fcabf73cc546fa21475e81ea370265605f56be210a4024d2ca8f203523609",
        "8d422c7b0a1c1c79245a5bcf07fe86e33eeafee792b84584aec276f5a2dbc4e6",
    ),
    "fashion": (
        "https://raw.githubusercontent.com/zalandoresearch/fashion-mnist/master/data/fashion/",
        "3aede38d61863908ad78613f6a32ed271626dd12800ba2636569512369268a84",
        "346e55b948d973a97e58d2351dde16a484bd415d4595297633bb08f03db6a073",
    ),
    "kuzushiji": (
        "https://codh.rois.ac.jp/kmnist/dataset/kmnist/",
        "51467d22d8cc72929e2a028a0428f2086b092bb31cfb79c69cc0a90ce135fde4",
        "edd7a857845ad6bb1d0ba43fe7e794d164fe2dce499a1694695a792adfac43c5",
    ),
}
SEEDS = (7, 37, 101)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(folder, prefix, n, source, digest):
    name = prefix + "-images-idx3-ubyte.gz"
    f = folder / name
    if f.exists():
        data = f.read_bytes()
    else:
        with urllib.request.urlopen(source + name, timeout=100) as stream:
            data = stream.read()
    require(hashlib.sha256(data).hexdigest() == digest, f"changed source {name}")
    if not f.exists():
        f.write_bytes(data)
    v = gzip.decompress(data)
    require(struct.unpack(">4I", v[:16]) == (2051, n, 28, 28), "invalid header")
    x = np.frombuffer(v, np.uint8, offset=16).reshape(n, 14, 2, 14, 2)
    order = np.random.default_rng(105 + n).permutation(n)
    return (x[order].sum((2, 4)) // 4).astype(np.uint8).reshape(n, 196)


def prepare(cache):
    manifest = {}
    for corpus, (url, train, test) in SOURCES.items():
        folder = cache / corpus
        folder.mkdir(parents=True, exist_ok=True)
        base = read(folder, "train", 60000, url, train)[:16000]
        rows = read(folder, "t10k", 10000, url, test)
        seen = set(map(bytes, base))
        queries = []
        for _rank, row in enumerate(rows):
            if bytes(row) not in seen:
                queries.append(row)
                seen.add(bytes(row))
            if len(queries) == 4096:
                break
        require(len(queries) == 4096, "insufficient distinct queries")
        manifest[corpus] = record = {
            "discarded_queries": _rank + 1 - len(queries),
            "train_sha256": train,
            "test_sha256": test,
            "source": url,
        }
        for name, matrix in [("base", base), ("queries", np.stack(queries))]:
            data = struct.pack("<2I", *matrix.shape) + matrix.tobytes()
            (folder / (name + ".u8")).write_bytes(data)
            record[name + "_sha256"] = hashlib.sha256(data).hexdigest()
        for seed in SEEDS:
            dst = folder / f"{seed}.idx"
            subprocess.run(
                [
                    ROOT / "build/ann",
                    "build",
                    folder / "base.u8",
                    dst,
                    "12",
                    "96",
                    str(seed),
                ],
                check=True,
            )
            record[f"index_{seed}"] = hashlib.sha256(dst.read_bytes()).hexdigest()
        print(
            corpus, record["discarded_queries"], "duplicate queries skipped", flush=True
        )
    (cache / "inputs.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    prepare(p.parse_args().cache)
