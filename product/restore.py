"""Fetch only the research revisions used to generate the static data."""

import json, subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent


def git(cwd, *args):
    return subprocess.run(
        ["git", *args], cwd=cwd, text=True, check=True, stdout=subprocess.PIPE
    ).stdout.strip()


for record in json.loads((HERE / "release.json").read_text())["repos"]:
    name, revision = record["name"], record["revision"]
    target = HERE / ".inputs" / name.split("/")[-1]
    if not target.exists():
        target.mkdir(parents=True)
        git(target, "init", "--quiet")
    if (target / ".git").is_dir() and not git(target, "status", "--porcelain"):
        if not (target / ".git/HEAD").read_text().strip() == revision:
            local = subprocess.run(
                ["git", "cat-file", "-e", revision + "^{commit}"],
                cwd=HERE.parent,
                stderr=subprocess.DEVNULL,
            )
            url = (
                str(HERE.parent)
                if local.returncode == 0
                else "https://github.com/" + name + ".git"
            )
            git(target, "fetch", "--quiet", "--depth=1", url, revision)
            git(target, "checkout", "--detach", "--quiet", revision)
        if git(target, "rev-parse", "HEAD") != revision:
            raise SystemExit("Unexpected source revision in " + str(target))
        print(name, revision)
    else:
        raise SystemExit("Please preserve or move the existing files in " + str(target))
