"""Execute the full pinned experiment, from publisher file to reports, in order."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
BENCH = TOOLS / "benchmark.py"


def run(*cmd):
    print("+", *map(str, cmd), flush=True)
    subprocess.run(list(map(str, cmd)), cwd=ROOT, check=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data", type=Path)
    p.add_argument("--results", type=Path, default=ROOT / "results")
    args = p.parse_args()
    root = args.data.resolve()
    out = args.results.resolve()
    root.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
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


if __name__ == "__main__":
    main()
