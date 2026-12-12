import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import config from "./public/config.js";

process.chdir(fileURLToPath(new URL("./", import.meta.url)));
const release = JSON.parse(readFileSync("release.json"));
assert.equal(config.key, release.key);
assert.deepEqual(config.experiments, release.tabs);
assert.equal(config.sources.length, release.repos.length);
for (const [index, { name, revision }] of release.repos.entries()) {
  assert.match(revision, /^[a-f0-9]{40}$/);
  assert.deepEqual(config.sources[index], [
    name.split("/")[1],
    revision,
    "https://github.com/" + name + "/tree/" + revision,
  ]);
}
for (const i of Object.values(release.tabs)) assert.ok(release.repos[i]);
const assets = {};
for (const f of readdirSync("public").sort()) {
  assert.match(f, /^[a-z0-9][a-z0-9_.-]*$/i);
  assets[f] = createHash("sha256")
    .update(readFileSync("public/" + f))
    .digest("hex");
}
if (process.argv.includes("--record"))
  writeFileSync("release.json", JSON.stringify({ ...release, assets }, null, 2) + "\n");
else
  assert.deepEqual(
    assets,
    release.assets,
    "Recheck the edited assets, then run npm run record to refresh checksums.",
  );
console.log(
  "Asset integrity:",
  Object.keys(assets).length,
  "files,",
  Object.keys(release.tabs).length,
  "routes",
);
