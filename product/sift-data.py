"""Obtain the registered SIFT1M archive with resumable ranges. Verify before use."""

from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import subprocess, sys, json, hashlib, os

root = Path(__file__).resolve().parent
cache = root / "cache"
cache.mkdir(exist_ok=True)
os.chdir(cache)
repo = root / ".inputs" / "adaptive-graph-search"
src = json.loads((repo / "results/source.json").read_text())
archive = Path("sift-128-euclidean.hdf5")
size = src["bytes"]


def acquire(i):
    chunk = 8 * 1024 * 1024
    stop = min(size, i + chunk)
    part = Path(f"sift-{i}.part")
    if not part.exists() or part.stat().st_size != stop - i:
        subprocess.run(
            [
                "curl",
                "--show-error",
                "--silent",
                "--fail",
                "--location",
                "--range",
                f"{i}-{stop-1}",
                "--max-time",
                "120",
                "--retry",
                "3",
                src["url"],
                "-o",
                str(part),
            ],
            check=True,
        )
    if part.stat().st_size != stop - i:
        raise ValueError(f"bad size {part}")
    print(f"Chunk {i//chunk+1} verified for length", flush=True)
    return part


if not archive.exists():
    with ThreadPoolExecutor(8) as pool:
        parts = list(pool.map(acquire, range(0, size, 8 * 1024 * 1024)))
    with open("sift.partial", "wb") as dest:
        for p in parts:
            dest.write(p.read_bytes())
    Path("sift.partial").rename(archive)
with archive.open("rb") as f:
    assert hashlib.file_digest(f, "sha256").hexdigest() == src["sha256"]
for i in range(0, size, 8 * 1024 * 1024):
    Path(f"sift-{i}.part").unlink(missing_ok=True)
subprocess.run([sys.executable, "-B", str(repo / "tools/prepare.py"), "."], check=True)
assert json.loads(Path("source.json").read_text()) == src
subprocess.run(
    [
        "clang++",
        "-O3",
        "-std=c++20",
        str(repo / "src/index.cpp"),
        str(repo / "src/main.cpp"),
        "-o",
        "ann",
    ],
    check=True,
)
if not Path("graph.bin").exists():
    subprocess.run(["./ann", "build", "base.u8", "graph.bin", "16", "80", "731"], check=True)
stats = json.loads(subprocess.check_output(["./ann", "inspect", "base.u8", "graph.bin"]))
assert stats == json.loads((repo / "results/topology.json").read_text())["graph"]
print(stats)
subprocess.run(
    [sys.executable, "-B", str(repo / "tools/verify.py"), str(repo / "results"), "--data", "."],
    check=True,
)
