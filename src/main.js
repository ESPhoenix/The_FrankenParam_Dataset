const list = document.getElementById("list");
const count = document.getElementById("count");
const search = document.getElementById("search");

const pretty = (s) => (s ?? "").replaceAll("_", " ");
const kb = (b) => (b < 1024 ? `${b} B` : `${(b / 1024).toFixed(1)} kB`);
const charge = (q) => (q > 0 ? `+${q}` : `${q}`);

function card(c) {
  const el = document.createElement("article");
  el.className = "card";
  el.innerHTML = `
    <header>
      <h2>${c.id}</h2>
      <span class="tag">charge ${charge(c.charge)}</span>
    </header>
    <p class="muted">${[c.chemistry, c.backbone, c.size].map(pretty).join(" · ")}</p>
    <a class="button" href="${c.report}" target="_blank" rel="noopener">View report</a>
    <a class="button alt" href="${c.zip}" download>Download all (.zip)</a>
    <details>
      <summary>Individual files (${c.files.length})</summary>
      <table>
        ${c.files.map((f) => `<tr><td><a href="${f.url}" download>${f.name}</a></td><td>${kb(f.bytes)}</td></tr>`).join("")}
      </table>
    </details>`;
  return el;
}

function render(compounds) {
  const q = search.value.trim().toUpperCase();
  const shown = compounds.filter((c) => c.id.toUpperCase().includes(q));
  list.replaceChildren(...shown.map(card));
  count.textContent = `${shown.length} of ${compounds.length} compounds`;
}

fetch("compounds/index.json")
  .then((r) => r.json())
  .then((compounds) => {
    search.addEventListener("input", () => render(compounds));
    render(compounds);
  });
