// Page test: loads index.html in jsdom with the real data and clicks through it.
// Run: JSDOM=/path/to/node_modules/jsdom node tests/test_page.mjs  (from the project folder)
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const { JSDOM } = require(process.env.JSDOM || "jsdom");

let passed = 0, failed = 0;
function ok(name, cond, extra = "") {
  if (cond) passed++; else { failed++; console.log(`FAIL ${name}${extra ? ": " + extra : ""}`); }
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function until(fn, ms = 4000) {
  const end = Date.now() + ms;
  while (Date.now() < end) { try { if (fn()) return true; } catch {} await sleep(20); }
  return false;
}

// The page is ES modules; jsdom can't run those, so join them into one script.
const bundle = [readFileSync("pokemon/js/logic.js", "utf8"), readFileSync("pokemon/js/app.js", "utf8")].join("\n")
  .replace(/^import [\s\S]*?from\s+"[^"]+";/gm, "").replace(/^export /gm, "");
const html = readFileSync("pokemon/index.html", "utf8").replace(/<script type="module"[^>]*><\/script>/, "");

function makePage({ hash = "", storage = null } = {}) {
  const dom = new JSDOM(html, { url: "https://planner.test/pokemon/" + hash, pretendToBeVisual: true, runScripts: "outside-only" });
  const w = dom.window;
  w.fetch = async url => {
    const path = new URL(url, w.location.href).pathname.replace(/^\//, "");
    try {
      const text = readFileSync(path, "utf8");
      return { ok: true, status: 200, json: async () => JSON.parse(text), text: async () => text };
    } catch { return { ok: false, status: 404, json: async () => ({}) }; }
  };
  const D = w.HTMLDialogElement.prototype;
  if (!D.showModal) {
    D.showModal = function () { this.open = true; };
    D.close = function () { if (this.open) { this.open = false; this.dispatchEvent(new w.Event("close")); } };
  }
  w.structuredClone = structuredClone;
  w.URL.createObjectURL = () => "blob:test";
  w.URL.revokeObjectURL = () => {};
  w.prompts = [];
  w.prompt = () => w.prompts.shift() ?? null;
  w.asked = [];        // confirm() messages
  w.answers = [];      // queued confirm() answers; true when empty
  w.confirm = msg => { w.asked.push(msg); return w.answers.length ? w.answers.shift() : true; };
  w.copied = [];
  Object.defineProperty(w.navigator, "clipboard", { value: { writeText: async t => { w.copied.push(t); } } });
  if (storage) for (const [k, v] of Object.entries(storage)) w.localStorage.setItem(k, v);
  w.HTMLAnchorElement.prototype.click = function () { w.downloaded = this.download; };
  w.eval(bundle);
  return w;
}

const $ = (w, s) => w.document.querySelector(s);
const $$ = (w, s) => [...w.document.querySelectorAll(s)];
const visible = w => $$(w, "#grid li").filter(li => !li.hidden);
const gridButton = (w, name) => visible(w).map(li => li.firstChild)
  .find(b => b.querySelector(".nm").textContent === name && !b.querySelector(".fm"));
const setValue = (w, sel, v, ev = "input") => { const el = $(w, sel); el.value = v; el.dispatchEvent(new w.Event(ev)); };
const rowCells = (w, typeName) => {
  const row = $$(w, "#panel tbody tr").find(tr => tr.querySelector("th").textContent.trim() === typeName);
  return row ? [...row.querySelectorAll("td")].map(td => td.textContent.trim()) : null;
};

// ---- first load: National Dex --------------------------------------------
let w = makePage();
ok("grid loads", await until(() => $$(w, "#grid li").length > 1000), `${$$(w, "#grid li").length} items`);
ok("26 games in the picker", $$(w, "#game option").length === 26, String($$(w, "#game option").length));
ok("starts on National Dex", $(w, "#game").value === "national");
ok("count line", /Showing \d+ of \d+ Pokémon in National Dex/.test($(w, "#count").textContent), $(w, "#count").textContent);
ok("battle-only forms hidden by default", !visible(w).some(li => li.firstChild.querySelector(".nm").textContent === "Aegislash" && li.firstChild.querySelector(".fm")?.textContent.includes("Blade")));
ok("empty analysis note", $(w, "#panel").textContent.includes("Add Pokémon"));
ok("no version filter on National Dex", $(w, "#version-filter").hidden);
ok("generation dropdown has 9 gens", $$(w, "#gen-filter input").length === 9);

setValue(w, "#search", "chariz");
ok("search finds Charizard and its megas", visible(w).length === 3, String(visible(w).length));
gridButton(w, "Charizard").click();
ok("Charizard added", $$(w, ".slot:not(.empty)").length === 1);
ok("hash updated", w.location.hash === "#national/charizard~blaze", w.location.hash);
ok("grid marks team members", gridButton(w, "Charizard").classList.contains("on-team"));
ok("Rock is 4x", rowCells(w, "Rock")?.[0] === "4×", JSON.stringify(rowCells(w, "Rock")));
ok("Ground immune", rowCells(w, "Ground")?.[0] === "0");

// Editor: ability and moves.
$(w, ".slot-main").click();
ok("editor opens", $(w, "#editor").open);
const solar = $$(w, "#editor input[name=ability]").find(r => r.parentElement.textContent.includes("Solar Power"));
ok("hidden ability marked", solar && solar.parentElement.textContent.includes("(hidden)"));
solar.checked = true; solar.dispatchEvent(new w.Event("change"));
ok("ability shows on slot", $(w, ".slot-ability").textContent === "Solar Power");
setValue(w, "#editor [data-act=move-search]", "earthq");
const eqBtn = $$(w, "#editor [data-move]").find(b => b.textContent.includes("Earthquake"));
ok("Charizard can learn Earthquake", !!eqBtn);
eqBtn.click();
ok("move on slot", $(w, ".slot-moves").textContent.includes("Earthquake"));
ok("move button pressed", $(w, "#editor [data-move][aria-pressed=true]")?.textContent.includes("Earthquake"));
setValue(w, "#editor [data-act=move-search]", "");
const four = $$(w, "#editor [data-move]").filter(b => b.getAttribute("aria-pressed") === "false").slice(0, 4);
four.forEach(b => $$(w, "#editor [data-move]").find(x => x.dataset.move === b.dataset.move).click());
ok("stops at 4 moves", w.document.querySelectorAll(".slot-moves li").length === 4);
ok("toast says why", $(w, "#toast").textContent.includes("4 moves"));
$$(w, "#editor [data-act=close]")[0].click();
ok("editor closes", !$(w, "#editor").open);

// Coverage and stats tabs.
$$(w, ".tabs button").find(b => b.dataset.tab === "coverage").click();
ok("coverage table", $$(w, "#panel tbody tr").length === 18);
$$(w, ".tabs button").find(b => b.dataset.tab === "stats").click();
ok("stats table", $(w, "#panel").textContent.includes("Team average") && $(w, "#summary").textContent.includes("Fastest"));
$$(w, ".tabs button").find(b => b.dataset.tab === "defence").click();

// Save, then add Bronzong and move to Legends: Arceus.
w.prompts.push("Test team");
$(w, "#save").click();
const saved = JSON.parse(w.localStorage.getItem("ptp.teams"));
ok("team saved", saved.length === 1 && saved[0].name === "Test team" && saved[0].members[0].moves.length === 4);
ok("title shows saved team", $(w, "#team-title").textContent.includes("Test team") && !$(w, "#team-title").hidden);
setValue(w, "#search", "bronzong");
gridButton(w, "Bronzong").click();
ok("unsaved changes shown", $(w, "#team-title").textContent.includes("unsaved"));
w.answers.push(false);
setValue(w, "#game", "pla", "change");
await sleep(50);
ok("asks before clearing an unsaved team", /isn't saved.*Legends: Arceus/.test(w.asked.at(-1) || ""), w.asked.at(-1));
ok("saying no keeps the game and team", $(w, "#game").value === "national" && $$(w, ".slot:not(.empty)").length === 2);
w.asked.length = 0;
setValue(w, "#game", "pla", "change");
ok("switched to Legends: Arceus", await until(() => $(w, "#count").textContent.includes("Legends: Arceus")));
ok("asked once and went ahead", w.asked.length === 1);
ok("changing game clears the team", $$(w, ".slot:not(.empty)").length === 0);
ok("changing game drops the saved-team title", $(w, "#team-title").hidden);
ok("the saved team itself is kept", JSON.parse(w.localStorage.getItem("ptp.teams")).length === 1);
setValue(w, "#search", "bronzong");
gridButton(w, "Bronzong").click();
ok("no ability shown in a game without abilities", !$(w, ".slot-ability"));
$(w, ".slot-main").click();
ok("no ability section in editor", !$(w, "#editor input[name=ability]"));
$$(w, "#editor [data-act=close]")[0].click();
ok("Bronzong weak to Ground without Levitate", rowCells(w, "Ground")?.[0] === "2×");

// Open the saved team again.
$(w, "#open-teams").click();
ok("teams dialog lists the team", $$(w, "#teams .saved-list li").length === 1);
$(w, "#teams [data-act=open]").click();
ok("saved team opens in its game", await until(() => $(w, "#game").value === "national" && $$(w, ".slot:not(.empty)").length === 1));
ok("saved moves back", $$(w, ".slot-moves li").length === 4);

// Share link.
$(w, "#share").click();
await sleep(20);
ok("link copied", w.copied[0]?.startsWith("https://planner.test/pokemon/#national/charizard~solar-power~"), w.copied[0]);

// Random and clear.
$(w, "#reset-filters").click();
$(w, "#random").click();
const ids = $$(w, ".slot:not(.empty)").length;
ok("random fills 6", ids === 6);
$(w, "#clear").click();
ok("clear empties", $$(w, ".slot:not(.empty)").length === 0);

// Filters in Scarlet & Violet.
w.asked.length = 0;
setValue(w, "#game", "sv", "change");
await until(() => $(w, "#count").textContent.includes("Scarlet"));
ok("no question when the team is empty", w.asked.length === 0);
setValue(w, "#search", "");
$$(w, "#type-filter button").find(b => b.textContent === "Fire").click();
$$(w, "#type-filter button").find(b => b.textContent === "Flying").click();
const ff = visible(w).map(li => li.firstChild.querySelector(".nm").textContent);
ok("type filter needs both types", ff.length >= 2 && ff.includes("Charizard") && ff.includes("Talonflame") && !ff.includes("Arcanine"), ff.join(","));
$(w, "#reset-filters").click();
setValue(w, "#learns", "Stealth Rock");
const sr = visible(w).length;
ok("learns filter narrows", sr > 10 && sr < $$(w, "#grid li").length, String(sr));
setValue(w, "#learns", "");
setValue(w, "#has-ability", "Levitate");
const lev = visible(w).map(li => li.firstChild.querySelector(".nm").textContent);
ok("ability filter", lev.includes("Bronzong") && !lev.includes("Pikachu"), lev.slice(0, 8).join(","));
setValue(w, "#has-ability", "Not An Ability");
ok("unknown ability says so", $(w, "#count").textContent.includes("no ability called"));
$(w, "#reset-filters").click();
$(w, "#final").checked = true; $(w, "#final").dispatchEvent(new w.Event("change"));
ok("fully evolved only", !visible(w).some(li => li.firstChild.querySelector(".nm").textContent === "Charmander"));
$(w, "#reset-filters").click();
setValue(w, "#sort", "5", "change");
const core = JSON.parse(readFileSync("pokemon/data/core.json", "utf8"));
const speeds = visible(w).slice(0, 12).map(li => core.pokemon[li.firstChild.dataset.id].stats[5]);
ok("sort by speed", speeds.every((s, i) => i === 0 || speeds[i - 1] >= s) && speeds[0] >= 140, speeds.join(","));
$(w, "#reset-filters").click();

// Generation and version dropdowns.
const tick = (sel, label) => {
  const box = $$(w, `${sel} label`).find(l => l.textContent.trim() === label).querySelector("input");
  box.checked = !box.checked;
  box.dispatchEvent(new w.Event("change", { bubbles: true }));
};
const shown = slug => {
  const id = Object.keys(core.pokemon).find(k => core.pokemon[k].slug === slug);
  const li = $(w, `#grid button[data-id="${id}"]`)?.parentElement;
  return !!li && !li.hidden;
};
const all = visible(w).length;
$(w, "#gen-filter .multi-btn").click();
ok("generation menu opens", !$(w, "#gen-filter .multi-menu").hidden && $(w, "#gen-filter .multi-btn").getAttribute("aria-expanded") === "true");
tick("#gen-filter", "Gen 1");
tick("#gen-filter", "Gen 3");
const gens = new Set(visible(w).map(li => core.pokemon[li.firstChild.dataset.id].gen));
ok("two generations picked", gens.size === 2 && gens.has(1) && gens.has(3), [...gens].join(","));
ok("generation button shows picks", $(w, "#gen-filter .multi-btn").textContent === "Generation: 1, 3", $(w, "#gen-filter .multi-btn").textContent);
$(w, "#version-filter .multi-btn").click();
ok("opening one menu closes the other", $(w, "#gen-filter .multi-menu").hidden && !$(w, "#version-filter .multi-menu").hidden);
w.document.body.click();
ok("clicking elsewhere closes the menu", $(w, "#version-filter .multi-menu").hidden);
$(w, "#gen-filter .multi-clear").click();
ok("Clear empties the generation filter", visible(w).length === all && $(w, "#gen-filter .multi-btn").textContent === "Generation: All");
ok("version filter shown in SV", !$(w, "#version-filter").hidden);
ok("version options", $$(w, "#version-filter label").map(l => l.textContent.trim()).join("|") === "Scarlet|Violet|Trade or transfer only",
  $$(w, "#version-filter label").map(l => l.textContent.trim()).join("|"));
ok("card says Violet only", $(w, `#grid button[data-id="${Object.keys(core.pokemon).find(k => core.pokemon[k].slug === "miraidon")}"] .ver`)?.textContent === "Violet only");
tick("#version-filter", "Scarlet");
ok("Scarlet: Koraidon and Pikachu shown", shown("koraidon") && shown("pikachu"));
ok("Scarlet: Miraidon, Iron Bundle and Hisuian Zorua hidden", !shown("miraidon") && !shown("iron-bundle") && !shown("zorua-hisui"));
ok("version button shows pick", $(w, "#version-filter .multi-btn").textContent === "Version: Scarlet");
tick("#version-filter", "Trade or transfer only");
ok("trade or transfer adds Hisuian Zorua", shown("zorua-hisui") && !shown("miraidon"));
$(w, "#random").click();
const vids = $$(w, ".slot:not(.empty) .slot-main").length;
ok("random respects the version filter", vids === 6 && !w.location.hash.includes("miraidon"));
$(w, "#clear").click();
$(w, "#reset-filters").click();
ok("reset clears the version filter", visible(w).length === all && $(w, "#version-filter .multi-btn").textContent === "Version: All");

// Tera in SV.
setValue(w, "#search", "charizard");
gridButton(w, "Charizard").click();
$(w, ".slot-main").click();
const tera = $(w, "#editor [data-act=tera]");
ok("Tera picker in SV", !!tera);
tera.value = String(core.types.find(t => t.slug === "steel").id);
tera.dispatchEvent(new w.Event("change"));
$$(w, "#editor [data-act=close]")[0].click();
ok("Tera Steel changes Rock to ½", rowCells(w, "Rock")?.[0] === "½", JSON.stringify(rowCells(w, "Rock")));
ok("Tera shown on slot", $(w, ".tera-mark")?.textContent.includes("Steel"));
ok("hash has Tera", w.location.hash.endsWith("~steel"), w.location.hash);

// Gen 1.
tick("#gen-filter", "Gen 9");
setValue(w, "#game", "rb", "change");
await until(() => $(w, "#count").textContent.includes("Red & Blue"));
ok("changing game cleared the SV team", $$(w, ".slot:not(.empty)").length === 0);
ok("Gen 1 has 15 type chips", $$(w, "#type-filter button").length === 15);
ok("Gen 1 hides the ability filter", $(w, ".has-ability").hidden);
setValue(w, "#search", "clefairy");
ok("Clefairy is Normal in Red & Blue", gridButton(w, "Clefairy")?.querySelector(".type").textContent === "Normal");
setValue(w, "#search", "");
ok("a generation the new game doesn't have is dropped", $(w, "#gen-filter .multi-btn").textContent === "Generation: All" &&
  $$(w, "#gen-filter input").length === 1, $(w, "#gen-filter .multi-btn").textContent);
ok("version options follow the game", $$(w, "#version-filter label").map(l => l.textContent.trim()).join("|") === "Red|Blue|Trade or transfer only");
tick("#version-filter", "Red");
ok("Red: Ekans shown, Sandshrew hidden", shown("ekans") && !shown("sandshrew"));
$(w, "#reset-filters").click();

// Import, including a hostile name.
const n = w.importTeams(JSON.stringify({ teams: [
  { name: "<img src=x onerror=alert(1)>", game: "sv", members: [{ id: 6, ability: 66, moves: [53], tera: null }] },
  { name: "Bad game", game: "nope", members: [] }] }));
ok("import skips teams for unknown games", n === 1);
$(w, "#open-teams").click();
ok("team names are escaped", !$(w, "#teams img[src=x]") && $(w, "#teams").textContent.includes("<img src=x"));
$$(w, "#teams [data-act=close]")[0].click();

// ---- a fresh page from a shared link -----------------------------------------
w = makePage({ hash: "#sv/garchomp~rough-skin~earthquake.dragon-claw~steel+rotom-wash" });
ok("shared link loads its game", await until(() => $(w, "#game").value === "sv" && $$(w, ".slot:not(.empty)").length === 2));
ok("shared link keeps moves", $(w, ".slot-moves").textContent.includes("Earthquake") && $(w, ".slot-moves").textContent.includes("Dragon Claw"));
ok("shared link keeps Tera", $(w, ".tera-mark")?.textContent.includes("Steel"));
ok("Rotom-Wash Levitate: Ground immune", rowCells(w, "Ground")?.[1] === "0", JSON.stringify(rowCells(w, "Ground")));

// ---- reload keeps the team ---------------------------------------------------
const store = { "ptp.current": w.localStorage.getItem("ptp.current") };
const w2 = makePage({ storage: store });
ok("reload restores the team", await until(() => $(w2, "#game").value === "sv" && $$(w2, ".slot:not(.empty)").length === 2));
w2.prompts.push("Garchomp team");
$(w2, "#save").click();
w2.asked.length = 0;
setValue(w2, "#game", "bdsp", "change");
ok("no question when the team is saved as it is", await until(() => $(w2, "#count").textContent.includes("Brilliant Diamond")) && w2.asked.length === 0);
ok("saved team cleared from the planner", $$(w2, ".slot:not(.empty)").length === 0);

// ---- reloading keeps the saved team -------------------------------------------------
{
  const first = makePage();
  await until(() => first.document.querySelectorAll("#grid li").length > 1000);
  setValue(first, "#search", "charizard");
  gridButton(first, "Charizard").click();
  first.prompts.push("Kept");
  first.document.querySelector("#save").click();
  const storage = { "ptp.teams": first.localStorage.getItem("ptp.teams"), "ptp.current": first.localStorage.getItem("ptp.current") };
  const r = makePage({ hash: first.location.hash, storage });
  ok("reload keeps the saved-team title", await until(() => r.document.querySelector("#team-title").textContent.includes("Kept") &&
    !r.document.querySelector("#team-title").textContent.includes("unsaved")), r.document.querySelector("#team-title").textContent);
  const bad = makePage({ hash: "#national/charizard%" });
  ok("bad link falls back to a working page", await until(() => bad.document.querySelectorAll("#grid li").length > 1000));
}

console.log(failed ? `${failed} failed, ${passed} passed` : `all passed (${passed})`);
process.exit(failed ? 1 : 0);
