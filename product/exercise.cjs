module.exports = async ({ p, l, view, rec, click, dl, A, fill, delay, check }) => {
  let x = await dl();
  A(x.results.equivalent && x.results.hits.length === 10);
  A.equal(
    x.results.hits[0].score,
    x.results.hits[0].contributions.reduce((n, c) => n + c.score, 0),
  );
  rec.engine = x.results.engine;
  await click("hit", 2);
  await click("block", 2);
  await click("corpus", "nfcorpus");
  await click("k", 100);
  await click("method", 2);
  const run = async (q) => {
    await fill("#words", q);
    await l("#words").press("Enter");
    await p.waitForTimeout(320);
    await delay();
  };
  await run("qwertywxyzzz");
  await check("No matching documents");
  await run("   ");
  await check("No matching documents");
  await run("vitamin D");
  await view("nutrition");
  x = await dl();
  A(x.results.hits.length > 0 && x.results.equivalent);
  A.equal(x.results.documents, 3633);
  await click("_tab", "graph");
  x = await dl();
  A.equal(x.results.hits, 8);
  A.equal(x.results.calls, 420);
  await click("gap", 0.24);
  await click("play");
  await p.waitForTimeout(320);
  A(+(await l("#counter").innerText()) < 50);
  await click("step", 96);
  x = await dl();
  A.equal(x.results.hits, 10);
  A.equal(x.results.calls, 1351);
  A.equal(x.results.medianUs, null);
  rec.benchmark = [8, 420, 10, 1351];
};
