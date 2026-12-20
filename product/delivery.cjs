// Byte checks for both the immutable files and the response delivered at the edge.
const { createHash } = require("node:crypto");
const digest = (b) => createHash("sha256").update(b).digest("hex");
const provider = "8d9b3e63b750404f72f660e7d8c762823f93475508b3ab8a34b2c2e2591ed2f4";
function checkDelivery(name, local, body, live) {
  const received = digest(body);
  const source = digest(local);
  if (local.equals(body)) return { source, received, mode: "identical" };
  const slot = local.lastIndexOf("</body>");
  const stop = slot + 1114;
  if (
    live &&
    name.endsWith(".html") &&
    slot >= 0 &&
    body.length === local.length + 1114 &&
    body.subarray(0, slot).equals(local.subarray(0, slot)) &&
    body.subarray(stop).equals(local.subarray(slot))
  ) {
    // Only one fixed script immediately before the last closing body tag.
    // Keep the entire insert in the fingerprint except its request ID and time.
    const added = body.subarray(slot, stop);
    const token = /r:'([a-f0-9]{16})',t:'([A-Za-z0-9+/]{14}==)'/;
    const bytes = added.toString("latin1");
    const fields = token.exec(bytes);
    if (!fields) throw new Error(name + " delivery mismatch (malformed provider record)");
    // The request identifier occurs twice. Both copies must agree.
    const normalized = bytes.replaceAll(fields[1], "<id>").replaceAll(fields[2], "<time>");
    if (digest(Buffer.from(normalized, "latin1")) === provider)
      return { source, received, mode: "provider-script", template: provider };
  }
  throw new Error(name + " delivery mismatch " + received + " vs " + source);
}

if (require.main === module) {
  const a = require("node:assert/strict");
  const file = Buffer.from("<body>π</body>\n");
  const extra = Buffer.alloc(1114, "x");
  const at = file.indexOf("</body>");
  const insert = (i) => Buffer.concat([file.subarray(0, i), extra, file.subarray(i)]);
  for (const live of [false, true]) {
    for (const name of ["index.html", "app.js"]) {
      a.equal(checkDelivery(name, file, file, live).mode, "identical");
      for (const body of [file.subarray(1), insert(at), insert(at - 1), insert(file.length)])
        a.throws(() => checkDelivery(name, file, body, live), /delivery mismatch/);
    }
  }
  console.log("Delivery guard passed exact, truncation, insertion and position checks");
}
module.exports = checkDelivery;
