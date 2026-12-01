"""Execute the full pinned experiment, from publisher file to reports, in order."""

import argparse
import fcntl
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
BENCH = TOOLS / "benchmark.py"


def run(*cmd):
    print("+", *map(str, cmd), flush=True)
    subprocess.run(list(map(str, cmd)), cwd=ROOT, check=True)


def execute(root, out):
    run("make", "all", "test")
    run(sys.executable, TOOLS / "prepare.py", root)
    built = subprocess.run(
        [
            str(ROOT / "build" / "ann"),
            "build",
            str(root / "base.u8"),
            str(root / "graph.bin"),
            "16",
            "80",
            "731",
        ],
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    )
    build = json.loads(built.stdout)
    (root / "build.json").write_text(json.dumps(build, indent=2) + "\n")
    shutil.copyfile(root / "source.json", out / "source.json")
    for stage in ["build-faiss", "exact", "calibrate", "holdout", "manifest"]:
        run(sys.executable, BENCH, stage, root, "--results", out)
    run(sys.executable, TOOLS / "report.py", out)
    run(sys.executable, TOOLS / "verify.py", out, "--data", root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument(
        "--results", type=Path, help="Empty output directory for this run"
    )
    args = parser.parse_args()
    root = args.data.resolve()
    root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    out = args.results.resolve() if args.results else root / "runs" / stamp
    with (root / ".run.lock").open("a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        if out.exists() and any(out.iterdir()):
            parser.error(
                "output already contains files; use a fresh directory or the timestamped default"
            )
        out.mkdir(parents=True, exist_ok=True)
        execute(root, out)
        print("Verified report:", out / "REPORT.md", flush=True)


if __name__ == "__main__":
    main()
