(() => {
  const panel = document.querySelector("#follow-up");
  function comparison(data, selection) {
    const { recallsetting, minimumhits, deadlines, baseline } = selection;
    const r = data.find(
      (x) =>
        x.target === Number(recallsetting) &&
        x.hits === Number(minimumhits) &&
        x.deadline_us === Number(deadlines) &&
        x.baseline === baseline,
    );
    const a = r.both + r.adaptive_only,
      b = r.both + r.baseline_only;
    return {
      unit: "Queries meeting both requirements · more is better",
      rows: [
        ["Adaptive", a],
        [baseline, b],
      ],
      digits: 0,
      context: `Times use each query’s median over three measured passes on the benchmark host. A hit falls inside its true top-ten radius.`,
      conclusion: `${r.both.toLocaleString("en-US")} passed with both policies, ${r.adaptive_only} only with adaptive, ${r.baseline_only} only with ${baseline}, and ${r.neither} with neither.`,
    };
  }
  function render(data) {
    const fields = [...panel.querySelectorAll("select")];
    const selection = Object.fromEntries(
      fields.map((s) => [s.dataset.control, s.value]),
    );
    const view = comparison(data, selection);
    panel.querySelector(".case-unit").textContent = view.unit;
    panel.querySelector(".case-result").textContent = view.conclusion;
    panel.querySelector(".case-method").textContent = view.context;
    const scale = Math.max(...view.rows.map(([, x]) => x), 0.001);
    const bars = panel.querySelector(".case-bars");
    bars.replaceChildren(
      ...view.rows.map(([label, value]) => {
        const row = document.createElement("div");
        row.className = "case-row";
        const name = document.createElement("span");
        name.textContent = label;
        const track = document.createElement("span");
        track.className = "case-track";
        track.style.width = (value / scale) * 100 + "%";
        track.setAttribute("aria-hidden", "true");
        const number = document.createElement("b");
        number.textContent = value.toLocaleString("en-US", {
          minimumFractionDigits: view.digits,
          maximumFractionDigits: view.digits,
        });
        row.append(name, track, number);
        return row;
      }),
    );
  }
  fetch("service.json")
    .then((response) => {
      if (!response.ok) throw Error("Comparison unavailable");
      return response.json();
    })
    .then((data) => {
      render(data);
      panel.addEventListener("change", () => render(data));
    })
    .catch(() => {
      panel.querySelector(".case-unit").textContent =
        "Open the source results to read this comparison.";
    });
})();
