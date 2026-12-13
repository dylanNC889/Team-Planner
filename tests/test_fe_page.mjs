// Fire Emblem page test: loads fire-emblem/index.html in jsdom with the real data and clicks through it.
// Run: JSDOM=/path/to/node_modules/jsdom node tests/test_fe_page.mjs  (from the project folder)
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

const bundle = [readFileSync("fire-emblem/js/logic.js", "utf8"), readFileSync("fire-emblem/js/app.js", "utf8")].join("\n")
  .replace(/^import [\s\S]*?from\s+"[^"]+";/gm, "").replace(/^export /gm, "");
const html = readFileSync("fire-emblem/index.html", "utf8").replace(/<script type="module"[^>]*><\/script>/, "");

function makePage({ hash = "", storage = null } = {}) {
  const dom = new JSDOM(html, { url: "https://planner.test/fire-emblem/" + hash, pretendToBeVisual: true, runScripts: "outside-only" });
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
  w.asked = [];
  w.answers = [];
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
const gridButton = (w, name) => visible(w).map(li => li.firstChild).find(b => b.querySelector(".nm").textContent === name);
const setValue = (w, sel, v, ev = "input") => { const el = $(w, sel); el.value = v; el.dispatchEvent(new w.Event(ev)); };
const tab = (w, name) => $$(w, ".tabs button").find(b => b.dataset.tab === name).click();
const row = (w, head) => {
  const r = $$(w, "#panel tbody tr").find(tr => tr.querySelector("th").firstChild.textContent.trim() === head);
  return r ? [...r.querySelectorAll("td")].map(td => td.textContent.trim()) : null;
};
const add = (w, name) => { setValue(w, "#search", name); gridButton(w, name).click(); };

// ---- first load: The Blazing Blade ------------------------------------------
let w = makePage();
ok("grid loads", await until(() => $$(w, "#grid li").length > 30), `${$$(w, "#grid li").length} items`);
ok("24 games in the picker", $$(w, "#game option").length === 24, String($$(w, "#game option").length));
ok("main series and spin-offs grouped", $$(w, "#game optgroup").map(g => g.label).join() === "Main series,Spin-offs");
ok("starts on The Blazing Blade", $(w, "#game").value === "fe7");
ok("count line", /Showing \d+ of 44 units in The Blazing Blade/.test($(w, "#count").textContent), $(w, "#count").textContent);
ok("join order: Lyn first", visible(w)[0].querySelector(".nm").textContent === "Lyn");
ok("portraits shown", $$(w, "#grid img.face").length > 40);
ok("weapon filter chips", $$(w, "#weapon-filter .wchip").map(b => b.textContent).join() === "Sword,Lance,Axe,Bow,Staff,Anima,Light,Dark");
ok("route filter has three tales", $$(w, "#route-filter input").length === 3 && !$(w, "#route-filter").hidden);
ok("empty analysis note", $(w, "#panel").textContent.includes("Add units"));

// Filters.
$$(w, "#weapon-filter .wchip").find(b => b.textContent === "Bow").click();
ok("bow filter", visible(w).length > 3 && visible(w).every(li => li.querySelector(".wp").textContent.includes("Bow")));
$$(w, "#weapon-filter .wchip").find(b => b.textContent === "Bow").click();
const lynTale = $$(w, "#route-filter input")[0];
lynTale.checked = true; lynTale.dispatchEvent(new w.Event("change", { bubbles: true }));
ok("Lyn's tale filter hides Lowen", !gridButton(w, "Lowen") && !!gridButton(w, "Lyn"));
ok("route dropdown label", $(w, "#route-filter .multi-btn").textContent.includes("Lyn's tale"));
$(w, "#reset-filters").click();
ok("reset brings Lowen back", !!gridButton(w, "Lowen"));
$(w, "#healers").checked = true; $(w, "#healers").dispatchEvent(new w.Event("change"));
ok("healers only", visible(w).length >= 3 && visible(w).every(li => /Staff/.test(li.querySelector(".wp").textContent)));
$(w, "#healers").checked = false; $(w, "#healers").dispatchEvent(new w.Event("change"));
setValue(w, "#sort", "b:HP", "change");
const hp = visible(w).slice(0, 5).map(li => li.querySelector(".nm").textContent);
ok("sort by base HP", hp.length === 5 && hp[0] !== "Lyn", hp.join());
setValue(w, "#sort", "join", "change");

// Build a team.
add(w, "Lyn"); add(w, "Lowen"); add(w, "Florina");
ok("three on the team", $$(w, ".slot:not(.empty)").length === 3);
ok("hash updated", w.location.hash === "#fe7/lyn+lowen+florina", w.location.hash);
ok("slot shows class and weapon rank", $(w, ".slot").textContent.includes("Lord") && $(w, ".slot").textContent.includes("Sword D"));
ok("slot shows join chapter", $$(w, ".slot")[1].textContent.includes("Joins Ch. 11"));
setValue(w, "#search", "");
ok("grid marks team members", gridButton(w, "Lowen").classList.contains("on-team"));
add(w, "Lyn");
ok("no duplicates", $$(w, ".slot:not(.empty)").length === 3 && $(w, "#toast").textContent.includes("already"));

// Weapons tab.
// Florina (Pegasus Knight) gains swords as a Falcoknight: ↑, and 3 after promotion
ok("weapons table: sword row", JSON.stringify(row(w, "Sword")) === JSON.stringify(["D", "D", "↑", "2 (3)"]), JSON.stringify(row(w, "Sword")));
ok("missing weapon types listed", $(w, "#summary").textContent.includes("No one uses") && $(w, "#summary").textContent.includes("Bow"));
ok("effective damage table", $(w, "#panel").textContent.includes("Effective damage the team can deal"));
const flyRow = $$(w, "#panel tbody tr").find(tr => tr.querySelector("th").firstChild.textContent.trim() === "Flying");
ok("no answer to fliers flagged", flyRow?.classList.contains("gap"));

// Weaknesses tab.
tab(w, "weak");
ok("weaknesses: Florina weak as a flier", row(w, "Flying")?.[2] === "weak", JSON.stringify(row(w, "Flying")));
ok("weaknesses: Lowen weak as cavalry", (row(w, "Cavalry") || row(w, "Cavalry/Armored"))?.[1] === "weak");

// Stats tab.
tab(w, "stats");
ok("stats: Lyn's row", $(w, "#panel").textContent.includes("Lyn") && $(w, "#panel").textContent.includes("Team average"));
ok("stats: growth table", $(w, "#panel").textContent.includes("Growth rates"));
ok("stats: Str covers magic note", $(w, "#summary").textContent.includes("Str covers magic"));

// Joins tab.
tab(w, "joins");
ok("joins: order and routes", $$(w, "#panel tbody tr")[0].textContent.includes("Lyn") && $(w, "#panel").textContent.includes("Eliwood's tale"));
ok("joins: shared route summary", /Route:.*Eliwood's tale, Hector's tale/.test($(w, "#summary").textContent), $(w, "#summary").textContent);

// Supports tab.
tab(w, "supports");
ok("supports: Lyn and Florina", $(w, ".pairs")?.textContent.includes("Lyn") && $(w, ".pairs").textContent.includes("Florina"));
tab(w, "weapons");
ok("weapons: Lyn's bow marked for after promotion", $(w, "#panel .promo[title='After promoting to Blade Lord']"));
tab(w, "skills");
ok("skills tab: promotions and class skills", /Blade Lord/.test($(w, "#panel").textContent) && $$(w, "#panel .skill").some(s => s.textContent === "Canto"),
  $(w, "#panel").textContent.slice(0, 200));
tab(w, "weapons");
setValue(w, "#search", "canto");
ok("search finds units by skill", !!gridButton(w, "Lowen") && !gridButton(w, "Lyn"));
setValue(w, "#search", "");

// Editor and items.
$$(w, ".slot-main")[1].click();
ok("editor opens for Lowen", $(w, "#editor").open && $(w, "#editor h2").textContent === "Lowen");
ok("editor shows stats and join", $(w, "#editor").textContent.includes("Growth %") && $(w, "#editor").textContent.includes("Chapter 11"));
ok("editor shows unit type", /Cavalry/.test($(w, "#editor").textContent));
ok("editor shows promotion with stat gains", /Paladin/.test($(w, "#editor").textContent) && /HP \+\d/.test($(w, "#editor").textContent));
ok("editor lists skills with descriptions", /Canto/.test($(w, "#editor .skill-list")?.textContent || ""));
ok("editor links the wiki", $(w, "#editor a[href^='https://fireemblemwiki.org/wiki/Lowen']"));
setValue(w, "#item-search", "heavy sp");
const spear = $$(w, "#editor [data-item]").find(b => /heavy spear/i.test(b.textContent));
ok("Lowen can carry a Heavy Spear", !!spear);
ok("only usable weapon types offered", $$(w, "#editor [data-item]").length >= 1);
spear.click();
ok("item on slot", /heavy spear/i.test($$(w, ".slot")[1].querySelector(".slot-items")?.textContent));
ok("item pressed and search kept", $(w, "#item-search").value === "heavy sp" && $(w, "#editor [data-item][aria-pressed=true]"));
ok("item in link", w.location.hash === "#fe7/lyn+lowen~heavy-spear+florina", w.location.hash);
$$(w, "#editor [data-act=close]")[0].click();
ok("editor closes", !$(w, "#editor").open);
const armRow = row(w, "Armored");
ok("picked items count for effective damage", armRow && armRow[1] === "✓", JSON.stringify(armRow));

// Copy link.
$(w, "#share").click();
await sleep(10);
ok("link copied", w.copied[0] === "https://planner.test/fire-emblem/#fe7/lyn+lowen~heavy-spear+florina", w.copied[0]);

// Save, change, switch game.
w.prompts.push("Lyndis League");
$(w, "#save").click();
const saved = JSON.parse(w.localStorage.getItem("fep.teams"));
ok("team saved", saved.length === 1 && saved[0].name === "Lyndis League" && saved[0].members[1].items[0] === "heavy-spear");
ok("title shows saved team", $(w, "#team-title").textContent.includes("Lyndis League"));
add(w, "Serra");
ok("unsaved changes shown", $(w, "#team-title").textContent.includes("unsaved"));
w.answers.push(false);
setValue(w, "#game", "fe8", "change");
await sleep(50);
ok("asks before clearing an unsaved team", /isn't saved.*Sacred Stones/.test(w.asked.at(-1) || ""), w.asked.at(-1));
ok("saying no keeps the game and team", $(w, "#game").value === "fe7" && $$(w, ".slot:not(.empty)").length === 4);
setValue(w, "#game", "fe8", "change");
ok("switched to The Sacred Stones", await until(() => $(w, "#count").textContent.includes("Sacred Stones")));
ok("team cleared", $$(w, ".slot:not(.empty)").length === 0 && $(w, "#team-title").hidden);
ok("route chips now Eirika/Ephraim", $$(w, "#route-filter label").map(l => l.textContent.trim()).join() === "Eirika's route,Ephraim's route");
add(w, "Eirika");
w.asked.length = 0;
setValue(w, "#game", "fe7", "change");
ok("unsaved one-unit team also asks", w.asked.length === 1);
await until(() => $(w, "#count").textContent.includes("Blazing Blade"));

// My teams: open the saved team.
$(w, "#open-teams").click();
ok("teams dialog lists it", $(w, "#teams").open && $(w, "#teams .saved-list").textContent.includes("Lyndis League"));
$(w, "#teams [data-act=open]").click();
ok("saved team opens", await until(() => $$(w, ".slot:not(.empty)").length === 3));
ok("saved team's items back", /heavy spear/i.test($$(w, ".slot")[1].querySelector(".slot-items")?.textContent));
ok("saved title, no unsaved note", $(w, "#team-title").textContent.includes("Lyndis League") && !$(w, "#team-title").textContent.includes("unsaved"));
w.asked.length = 0;
setValue(w, "#game", "fe6", "change");
ok("saved team switches without asking", w.asked.length === 0 && await until(() => $(w, "#count").textContent.includes("Binding Blade")));

// Export and import.
$(w, "#open-teams").click();
$(w, "#teams [data-act=export]").click();
ok("export file", w.downloaded === "fire-emblem-teams.json");
const imported = w.eval(`importTeams(${JSON.stringify(JSON.stringify({ teams: [
  { id: "x1", name: "From file", game: "fe8", members: [{ id: "eirika", items: ["Rapier"] }] },
  { id: "x2", name: "Bad game", game: "nope", members: [] }] }))})`);
ok("import keeps valid teams only", imported === 1 && JSON.parse(w.localStorage.getItem("fep.teams")).length === 2);
$(w, "#teams [data-act=close]").click();

// Clear asks.
setValue(w, "#game", "fe7", "change");
await until(() => $(w, "#count").textContent.includes("Blazing Blade"));
add(w, "Lyn");
w.answers.push(false);
$(w, "#clear").click();
ok("clear asks and can be cancelled", $$(w, ".slot:not(.empty)").length === 1);
$(w, "#clear").click();
ok("clear empties the team", $$(w, ".slot:not(.empty)").length === 0);

// Random team (from the list as filtered).
$(w, "#random").click();
ok("random uses the filtered list", $$(w, ".slot:not(.empty)").length === 1);
$(w, "#reset-filters").click();
$(w, "#random").click();
ok("random team of 10 from the list", $$(w, ".slot:not(.empty)").length === 10);

// ---- reloading keeps the saved team ---------------------------------------------------
{
  const teams = JSON.stringify([{ id: "t1", name: "Kept", game: "fe7", members: [{ id: "lyn", items: [] }], created: 1, updated: 1 }]);
  const cur = JSON.stringify({ game: "fe7", team: [{ id: "lyn", items: [] }], savedId: "t1" });
  w = makePage({ hash: "#fe7/lyn", storage: { "fep.teams": teams, "fep.current": cur } });
  ok("reload: saved title kept", await until(() => $(w, "#team-title").textContent.includes("Kept") &&
    !$(w, "#team-title").textContent.includes("unsaved")));
  w.asked.length = 0;
  setValue(w, "#game", "fe8", "change");
  ok("reload: saved team switches game without asking", w.asked.length === 0);
}
w = makePage({ hash: "#fe7/lyn%" });
ok("bad link falls back to a working page", await until(() => $$(w, "#grid li").length > 30));
w = makePage({ hash: "#fe7/lyn+lowen" });
await until(() => $$(w, ".slot:not(.empty)").length === 2);
w.answers.push(false);
w.location.hash = "#fe8/eirika";
w.dispatchEvent(new w.HashChangeEvent("hashchange"));
await sleep(50);
ok("pasted link asks before replacing an unsaved team", /isn't saved/.test(w.asked.at(-1) || "") &&
  $(w, "#game").value === "fe7" && $$(w, ".slot:not(.empty)").length === 2);

// ---- a link opens the team ------------------------------------------------------------
w = makePage({ hash: "#fe14/takumi+effie~iron-lance" });
ok("link: Fates loads", await until(() => $(w, "#game").value === "fe14" && $$(w, ".slot:not(.empty)").length === 2));
ok("link: item kept", $$(w, ".slot")[1].textContent.includes("Iron Lance"));
tab(w, "joins");
ok("link: Takumi and Effie only meet in Revelation", /Route:.*Revelation/.test($(w, "#summary").textContent) &&
  !$(w, "#summary").textContent.includes("Conquest"), $(w, "#summary").textContent);

// ---- Heroes weapons and Fortune's Weave fan stats ----------------------------------------
w = makePage({ hash: "#feh/abel-the-panther" });
ok("feh link loads", await until(() => $(w, "#game").value === "feh" && $$(w, ".slot:not(.empty)").length === 1));
$$(w, ".slot-main")[0].click();
ok("feh: picker columns Mt, Rng, SP", /Mt.*Rng.*SP/.test($(w, "#item-list .head").textContent), $(w, "#item-list .head")?.textContent);
ok("feh: personal weapon first", /Panther Lance/.test($$(w, "#editor [data-item]")[0]?.textContent) &&
  /personal/.test($$(w, "#editor [data-item]")[0].textContent));
$$(w, "#editor [data-item]")[0].click();
ok("feh: weapon in link", w.location.hash === "#feh/abel-the-panther~panther-lance", w.location.hash);
$$(w, "#editor [data-act=close]")[0].click();
w = makePage({ hash: "#fe18/catania" });
ok("fe18 link loads", await until(() => $(w, "#game").value === "fe18" && $$(w, ".slot:not(.empty)").length === 1));
tab(w, "stats");
ok("fe18: fan stats marked", $(w, "#panel abbr.fan") && /fan guide/.test($(w, "#summary").textContent));
w = makePage({ hash: "#fe18/mikaela" });
ok("fe18 growth-only link loads", await until(() => $(w, "#game").value === "fe18" && $$(w, ".slot:not(.empty)").length === 1));
$$(w, ".slot-main")[0].click();
ok("fe18: editor shows fan growths and sources", /Growth %/.test($(w, "#editor").textContent) &&
  /KeenGamer/.test($(w, "#editor").textContent) && /fortunesweave/.test($(w, "#editor").textContent), $(w, "#editor").textContent.slice(0, 300));
ok("fe18: editor shows the base row", $$(w, "#editor th").some(th => th.textContent === "Base"));
$$(w, "#editor [data-act=close]")[0].click();

// ---- portraits from the category search ----------------------------------------------------
w = makePage({ hash: "#fewa/chrom" });
ok("fewa link loads", await until(() => $(w, "#game").value === "fewa" && $$(w, ".slot:not(.empty)").length === 1));
ok("fewa: tiles show cropped portraits", $$(w, "#grid img.face.art").length === 32);
w = makePage({ hash: "#feh/emblem-lyn" });
ok("feh emblem link loads", await until(() => $(w, "#game").value === "feh" && $$(w, ".slot:not(.empty)").length === 1));
ok("feh: borrowed portrait says where it's from", $(w, ".slot img[title='Portrait from Engage']"));

// ---- Binding Blade's two splits ---------------------------------------------------------
w = makePage({ hash: "#fe6/bartre+juno" });
ok("fe6 link loads", await until(() => $(w, "#game").value === "fe6" && $$(w, ".slot:not(.empty)").length === 2));
tab(w, "joins");
ok("fe6: 11B then Ilia is one possible run", !$(w, "#summary .bad") && /Route:.*Chapters 10B–11B.*Ilia route/.test($(w, "#summary").textContent),
  $(w, "#summary").textContent);
w.answers.push(true);
setValue(w, "#search", "echidna");
gridButton(w, "Echidna").click();
ok("fe6: Echidna (11A) with Bartre (11B) clashes", /never on the same route/.test($(w, "#summary").textContent));
setValue(w, "#search", "");
const ilia = $$(w, "#route-filter input")[2];
ilia.checked = true; ilia.dispatchEvent(new w.Event("change", { bubbles: true }));
ok("fe6: Ilia filter keeps Echidna, hides Dayan", !!gridButton(w, "Echidna") && !gridButton(w, "Dayan"));

// ---- remembers the last team ------------------------------------------------------------
w = makePage({ storage: { "fep.current": JSON.stringify({ game: "fe16", team: [{ id: "dimitri", items: [] }], savedId: null }) } });
ok("restores last game and team", await until(() => $(w, "#game").value === "fe16" && $$(w, ".slot:not(.empty)").length === 1));
ok("Three Houses: starting house filter", $(w, "#route-filter .multi-btn").textContent.startsWith("Starting house"));
ok("Three Houses: Dex not Skl", $$(w, "#sort option").some(o => o.value === "b:Dex"));

// ---- Heroes ---------------------------------------------------------------------
w = makePage({ hash: "#feh/" });
ok("Heroes loads", await until(() => $(w, "#game").value === "feh" && $$(w, "#grid li").length > 1000));
ok("Heroes: team of 4", $(w, ".slot.empty").textContent.includes("0 of 4"));
ok("Heroes: unit type filter", !$(w, "#group-filter").hidden && $$(w, "#group-filter input").length > 3);
$(w, "#random").click();
ok("Heroes: random team of 4", $$(w, ".slot:not(.empty)").length === 4);

// ---- every game loads and takes a unit -------------------------------------------------
w = makePage();
await until(() => $$(w, "#grid li").length > 30);
for (const opt of $$(w, "#game option")) {
  w.asked.length = 0; w.answers.push(true);
  setValue(w, "#game", opt.value, "change");
  const loaded = await until(() => $(w, "#count").textContent.endsWith(" in " + opt.textContent.replace(/ \(\d+\)$/, "")));
  const first = visible(w)[0]?.firstChild;
  first?.click();
  for (const t of ["weapons", "weak", "stats", "joins", "supports"]) tab(w, t);
  ok(`${opt.value}: loads, adds a unit, tabs render`, loaded && $$(w, ".slot:not(.empty)").length === 1 && $(w, "#panel").textContent.length > 10,
    $(w, "#count").textContent);
}

console.log(failed ? `${failed} failed, ${passed} passed` : `all passed (${passed})`);
process.exit(failed ? 1 : 0);
