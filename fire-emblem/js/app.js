import { promotions, unitSkills, makeGame, unitGroups, teamEffective, teamThreats, teamWeapons, teamRoles, teamStats,
  teamSupports, sharedRoutes, routesClash, onPickedRoutes, joinShort, encodeTeam, decodeTeam, fitTeam, usableItems, isHealer,
  total, itemId } from "./logic.js?v=4";

const STORE_TEAMS = "fep.teams";
const STORE_CURRENT = "fep.current";
const DEFAULT_GAME = "fe7";
const RANDOM_SIZE = 10;

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fold = s => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

const state = {
  index: null, game: null, files: new Map(),
  team: [], savedId: null, tab: "weapons",
  weaponFilter: new Set(), gridItems: new Map(), editing: null, visible: [],
};

// ---- storage ----------------------------------------------------------------
function readJSON(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
}
function writeJSON(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); return true; } catch { return false; }
}
const savedTeams = () => readJSON(STORE_TEAMS, []).filter(t => t && t.id && Array.isArray(t.members));
const storeTeams = teams => writeJSON(STORE_TEAMS, teams);
const newId = () => (globalThis.crypto?.randomUUID?.() ||
  Date.now().toString(36) + Math.random().toString(36).slice(2));

// ---- small pieces -----------------------------------------------------------------
function portrait(u, cls = "") {
  if (!u?.img) {
    const initials = esc((u?.name || "?").split(/[\s:]+/).filter(Boolean).slice(0, 2).map(w => w[0]).join(""));
    return `<span class="face none ${cls}" aria-hidden="true">${initials}</span>`;
  }
  // Heroes and Warriors art is full-body: crop to the face. "imgFrom": art from another game.
  return `<img class="face ${cls}${state.game.artCrop || state.game.key === "feh" ? " art" : ""}" src="${esc(u.img)}" alt=""${u.imgFrom ? ` title="Portrait from ${esc(u.imgFrom)}"` : ""} loading="lazy" decoding="async" referrerpolicy="no-referrer">`;
}

const unitOf = m => state.game.units.get(m.id);
const shortName = u => u.name.replace(/:.*$/, "");

let toastTimer;
function toast(msg) {
  const el = $("#toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 2800);
}

async function fetchJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}

async function gameFile(key) {
  let file = state.files.get(key);
  if (!file) {
    file = await fetchJSON(`data/${key}.json`);
    state.files.set(key, file);
  }
  return file;
}

async function loadGame(key, members = []) {
  if (!state.index.games.some(g => g.key === key)) key = DEFAULT_GAME;
  const seq = state.loadSeq = (state.loadSeq || 0) + 1;
  const file = await gameFile(key);
  if (seq !== state.loadSeq) return;  // another game was picked meanwhile
  state.game = makeGame(file);
  $("#game").value = key;
  // Saved teams and links can name units or items the game doesn't have.
  state.team = fitTeam(state.game, members);
  setupFilters();
  buildGrid();
  render();
}

// ---- rendering ----------------------------------------------------------------
function render() {
  renderTeam();
  renderAnalysis();
  markGrid();
  saveCurrent();
}

function saveCurrent() {
  const hash = "#" + encodeTeam(state.game, state.team);
  if (location.hash !== hash) history.replaceState(null, "", hash);
  writeJSON(STORE_CURRENT, { game: state.game.key, team: state.team, savedId: state.savedId });
  renderTitle();
}

function matchesSaved(saved) {
  return !!saved && saved.game === state.game.key &&
    JSON.stringify(saved.members) === JSON.stringify(state.team);
}

function hasUnsavedTeam() {
  return state.team.length > 0 && !matchesSaved(savedTeams().find(t => t.id === state.savedId));
}

function renderTitle() {
  const el = $("#team-title");
  const saved = savedTeams().find(t => t.id === state.savedId);
  if (!saved) { el.hidden = true; return; }
  el.hidden = false;
  el.innerHTML = `Saved team: <b>${esc(saved.name)}</b>${matchesSaved(saved) ? "" : " · unsaved changes"}`;
}

function weaponLine(u) {
  return Object.entries(u.r || {}).map(([w, r]) => r === "✓" ? esc(w) : `${esc(w)} ${esc(r)}`).join(" · ");
}

function renderTeam() {
  const g = state.game;
  const el = $("#team");
  el.style.setProperty("--slots", Math.min(g.max, 6));
  const slots = state.team.map((m, i) => {
    const u = unitOf(m);
    const items = (m.items || []).map(id => g.items.get(id)).filter(Boolean);
    return `<div class="slot fe-slot">
      <button type="button" class="slot-main" data-edit="${i}" aria-label="Details for ${esc(u.name)}">
        ${portrait(u, "slot-face")}
        <span class="slot-name">${esc(u.name)}<small>${esc(u.cls || "")}${u.lv != null ? ` · Lv ${u.lv}` : ""}</small></span>
      </button>
      <div class="slot-info">
        <span class="slot-weapons">${weaponLine(u) || "<i>No weapon data</i>"}</span>
        ${items.length ? `<ul class="slot-items">${items.map(it => `<li>${esc(it.name)}</li>`).join("")}</ul>` : ""}
        ${joinShort(u.join) ? `<span class="slot-join">Joins ${esc(joinShort(u.join))}</span>` : ""}
      </div>
      <button type="button" class="slot-remove" data-remove="${i}" aria-label="Remove ${esc(u.name)}">×</button>
    </div>`;
  });
  if (state.team.length < g.max) {
    slots.push(`<div class="slot empty">${state.team.length ? "Add more from the list" : "Pick units from the list to build a team"}<br><small>${state.team.length} of ${g.max}</small></div>`);
  }
  el.innerHTML = slots.join("");
  $$("[data-edit]", el).forEach(b => b.addEventListener("click", () => openEditor(Number(b.dataset.edit))));
  $$("[data-remove]", el).forEach(b => b.addEventListener("click", () => removeMember(Number(b.dataset.remove))));
}

function headerCells(members) {
  return members.map(m => {
    const u = unitOf(m);
    return `<th scope="col" title="${esc(u.name)}">${portrait(u, "th-face")}<span>${esc(shortName(u))}</span></th>`;
  }).join("");
}

function renderAnalysis() {
  const g = state.game;
  $$(".tabs button").forEach(b => b.setAttribute("aria-selected", String(b.dataset.tab === state.tab)));
  const panel = $("#panel"), summary = $("#summary");
  const team = state.team;
  if (!team.length) {
    summary.innerHTML = "";
    panel.innerHTML = `<p class="empty-note">Add units to see the team's weapons, weaknesses, stats, join chapters and supports.</p>`;
    return;
  }
  const head = `<thead><tr><th></th>${headerCells(team)}<th scope="col">Team</th></tr></thead>`;
  if (state.tab === "weapons") {
    const roles = teamRoles(g, team);
    summary.innerHTML = `<span><span class="label">Healers:</span> ${roles.healers.length}</span>
      <span><span class="label">Magic users:</span> ${roles.magic.length}</span>
      <span><span class="label">Ranged attackers:</span> ${roles.ranged.length}</span>
      ${roles.missing.length ? `<span class="note">No one uses: ${esc(roles.missing.join(", "))}</span>` : `<span class="note">Every weapon type is covered.</span>`}`;
    const tw = teamWeapons(g, team);
    if (tw.some(r => r.promo.some(Boolean))) summary.innerHTML += `<span class="note"><span class="promo">↑</span> = can use it after promoting.</span>`;
    const rows = tw.map(r => `<tr class="${r.count ? "" : r.after ? "soon" : "gap"}"><th class="rowhead" scope="row">${esc(r.type)}</th>
      ${r.ranks.map((x, i) => `<td>${x ? `<span class="rank">${esc(x)}</span>` : r.promo[i] ? `<span class="promo" title="After promoting to ${esc(r.promo[i].map(clsName).join(" or "))}">↑</span>` : ""}</td>`).join("")}<td class="count">${r.count}${r.after > r.count ? ` <small class="muted">(${r.after})</small>` : ""}</td></tr>`).join("");
    // Only groups whose effective weapons map to weapon types the game's units use.
    const eff = teamEffective(g, team).filter(e => e.types.length);
    const effRows = eff.map(e => `<tr class="${e.count ? "" : "gap"}"><th class="rowhead" scope="row">${esc(e.group.name)}
        <small>${esc(effectiveText(e))}</small></th>
      ${e.who.map(x => `<td>${x ? "✓" : ""}</td>`).join("")}<td class="count">${e.count}</td></tr>`).join("");
    panel.innerHTML = `<table class="grid-table">${head}<tbody>${rows}</tbody></table>
      ${eff.length ? `<h3 class="sub">Effective damage the team can deal</h3>
      <table class="grid-table">${head}<tbody>${effRows}</tbody></table>` : ""}`;
  } else if (state.tab === "weak") {
    const threats = teamThreats(g, team);
    if (!threats.length) {
      summary.innerHTML = "";
      panel.innerHTML = `<p class="empty-note">The wiki has no effective-damage data for ${esc(g.name)}.</p>`;
      return;
    }
    const big = threats.filter(t => t.threat);
    summary.innerHTML = big.length
      ? `<span class="label">Watch out for:</span> ${big.map(t => `<span>${esc(t.group.name)} (${t.count})</span>`).join(" ")}`
      : `<span class="note">No unit type covers a large part of the team.</span>`;
    panel.innerHTML = `<table class="grid-table">${head}<tbody>${threats.map(t => `<tr class="${t.threat ? "threat" : ""}">
      <th class="rowhead" scope="row">${esc(t.group.name)}<small>${esc(effectiveText({ group: t.group }))}</small></th>
      ${t.who.map(x => `<td>${x ? `<span class="m w2">weak</span>` : ""}</td>`).join("")}
      <td class="count ${t.threat ? "bad" : ""}">${t.count}</td></tr>`).join("")}</tbody></table>`;
  } else if (state.tab === "stats") {
    const st = teamStats(g, team);
    const us = team.map(unitOf);
    const statRow = (u, vals) => vals.map(v => `<td>${v ?? "—"}</td>`).join("");
    summary.innerHTML = `<span class="note">Base stats when each unit joins${g.strmag ? " (Str covers magic in this game)" : ""}; growth rates in %.</span>` +
      (us.some(u => u.fan) ? `<span class="note">* Numbers from fan guides; the wiki has none yet (hover * for the source).</span>` : "");
    const baseTable = g.stats.length ? `<table class="grid-table stats"><thead><tr><th></th>${g.stats.map(s => `<th scope="col">${esc(s)}</th>`).join("")}<th scope="col">Total</th></tr></thead><tbody>
      ${us.map(u => `<tr><th class="rowhead" scope="row">${esc(u.name)}${fanMark(u)}${u.lv != null ? ` <small>Lv ${u.lv}</small>` : ""}</th>${statRow(u, u.b)}<td class="count">${u.nostats ? "—" : total(u.b.filter((_, i) => g.stats[i] !== "Mov"))}</td></tr>`).join("")}
      <tr class="avg"><th class="rowhead" scope="row">Team average</th>${st.base.map(v => `<td>${v ?? "—"}</td>`).join("")}<td></td></tr></tbody></table>` : "";
    const growTable = g.growths.length ? `<h3 class="sub">Growth rates</h3><table class="grid-table stats"><thead><tr><th></th>${g.growths.map(s => `<th scope="col">${esc(s)}</th>`).join("")}<th scope="col">Total</th></tr></thead><tbody>
      ${us.map(u => `<tr><th class="rowhead" scope="row">${esc(u.name)}${fanMark(u)}</th>${u.g.map(v => `<td>${v ?? "—"}</td>`).join("")}<td class="count">${u.g.some(v => v != null) ? total(u.g) : "—"}</td></tr>`).join("")}
      <tr class="avg"><th class="rowhead" scope="row">Team average</th>${st.grow.map(v => `<td>${v ?? "—"}</td>`).join("")}<td></td></tr></tbody></table>` : "";
    panel.innerHTML = baseTable + growTable || `<p class="empty-note">No stats for this game on the wiki yet.</p>`;
  } else if (state.tab === "joins") {
    const us = team.map(unitOf).sort((a, b) => a.jk - b.jk);
    const shared = sharedRoutes(g, team);
    const last = us.filter(u => u.jk < 2000).at(-1);
    summary.innerHTML = [
      last ? `<span><span class="label">Whole team together from:</span> ${esc(joinShort(last.join) || last.join)}</span>` : "",
      routesClash(g, shared) ? `<span class="note bad">These units are never on the same ${esc(g.routeLabel.toLowerCase())}.</span>`
        : shared && shared.length < g.routes.length ? `<span><span class="label">${esc(g.routeLabel)}:</span> ${esc(shared.map(i => g.routes[i].name).join(", "))}</span>` : "",
    ].join("");
    panel.innerHTML = `<table class="grid-table joins"><thead><tr><th></th><th scope="col">Joins</th>${g.routes.length ? `<th scope="col">${esc(g.routeLabel)}</th>` : ""}</tr></thead><tbody>
      ${us.map(u => `<tr><th class="rowhead" scope="row">${esc(u.name)}</th><td class="left">${esc(u.join || "Not on the wiki")}</td>
        ${g.routes.length ? `<td class="left">${esc(u.routes ? u.routes.map(i => g.routes[i].name).join(", ") : "All")}</td>` : ""}</tr>`).join("")}</tbody></table>`;
  } else if (state.tab === "skills") {
    const any = team.some(m => unitOf(m).sk?.length || unitOf(m).promo?.length || unitOf(m).reclass?.length);
    summary.innerHTML = `<span class="note">Each unit's own skills first, then ones learned through its class or levels. Hover a skill for what it does.</span>`;
    if (!any) {
      panel.innerHTML = `<p class="empty-note">No skill or promotion data for ${esc(g.name)}.</p>`;
      return;
    }
    panel.innerHTML = `<table class="grid-table joins skills-table"><thead><tr><th></th><th scope="col">Skills</th><th scope="col">Promotes to</th></tr></thead><tbody>${team.map(m => {
      const u = unitOf(m);
      return `<tr><th class="rowhead" scope="row">${esc(u.name)} <small>${esc(u.cls || "")}</small></th>
        <td class="left">${skillChips(u) || "—"}</td>
        <td class="left">${promoText(u) || "—"}</td></tr>`;
    }).join("")}</tbody></table>`;
  } else if (state.tab === "supports") {
    const pairs = teamSupports(g, team);
    const anyData = team.some(m => unitOf(m).sup);
    summary.innerHTML = `<span><span class="label">Support pairs on the team:</span> ${pairs.length}</span>`;
    if (!anyData) {
      panel.innerHTML = `<p class="empty-note">No support data for ${esc(g.name)}.</p>`;
      return;
    }
    const count = id => pairs.filter(p => p.includes(id)).length;
    panel.innerHTML = (pairs.length ? `<ul class="pairs">${pairs.map(([a, b]) => {
      const ua = g.units.get(a), ub = g.units.get(b);
      return `<li>${portrait(ua, "th-face")} ${esc(ua.name)} <span aria-hidden="true">↔</span><span class="sr"> and </span> ${portrait(ub, "th-face")} ${esc(ub.name)}</li>`;
    }).join("")}</ul>` : `<p class="empty-note">No one on this team can support each other.</p>`) +
      `<h3 class="sub">Partners per unit</h3><table class="grid-table joins"><tbody>${team.map(m => {
        const u = unitOf(m);
        const others = (u.sup || []).map(id => g.units.get(id)).filter(Boolean);
        return `<tr><th class="rowhead" scope="row">${esc(u.name)} <small>${count(u.id)} on team</small></th>
          <td class="left">${others.length ? others.map(o => state.team.some(t => t.id === o.id) ? `<b>${esc(o.name)}</b>` : esc(o.name)).join(", ") : "—"}</td></tr>`;
      }).join("")}</tbody></table>`;
  }
}

function effectiveText(e) {
  const g = e.group;
  const list = g.note || g.weapons.slice(0, 6).join(", ") + (g.weapons.length > 6 ? "…" : "");
  return list ? "Effective: " + list : "";
}

// ---- team changes -------------------------------------------------------------
function addMember(u) {
  if (state.team.some(m => m.id === u.id)) { toast(`${u.name} is already on the team.`); return; }
  if (state.team.length >= state.game.max) { toast(`The team is full (${state.game.max}).`); return; }
  state.team.push({ id: u.id, items: [] });
  render();
}

function removeMember(i) {
  state.team.splice(i, 1);
  render();
}

// ---- unit details and items --------------------------------------------------------
function openEditor(i) {
  state.editing = i;
  drawEditor();
  const dlg = $("#editor");
  if (!dlg.open) dlg.showModal();
}

function drawEditor() {
  const g = state.game;
  const m = state.team[state.editing];
  if (!m) return;
  const u = unitOf(m);
  const groups = unitGroups(g, u);
  const sups = (u.sup || []).map(id => g.units.get(id)).filter(Boolean);
  const items = usableItems(g, u);
  const picked = m.items || [];
  const wiki = `https://fireemblemwiki.org/wiki/${encodeURIComponent(u.page.replace(/ /g, "_"))}`;
  const dlg = $("#editor");
  dlg.innerHTML = `<div class="dlg">
    <div class="dlg-head">${portrait(u, "dlg-face")}<div><h2>${esc(u.name)}</h2>
      <div class="muted">${esc(u.cls || "Class unknown")}${u.lv != null ? ` · Lv ${u.lv}` : ""} · <a href="${esc(wiki)}" target="_blank" rel="noopener">Wiki page</a></div></div>
      <button type="button" class="btn close" data-act="close">Close</button></div>
    <div class="dlg-body">
      ${u.join ? `<section><h3>Joins</h3><p class="tight">${esc(u.join)}${u.routes ? ` <span class="muted">(${esc(u.routes.map(r => g.routes[r].name).join(", "))})</span>` : ""}</p></section>` : ""}
      ${u.nostats && !u.g.some(v => v != null) ? `<p class="muted">The wiki has no stats for ${esc(u.name)} in ${esc(g.name)} yet.</p>` : `<section><h3>Stats</h3>
        ${u.fan ? `<p class="muted tight">${esc(u.fan)}.</p>` : ""}
        <table class="grid-table stats mini"><thead><tr><th></th>${g.stats.map(s => `<th scope="col">${esc(s)}</th>`).join("")}</tr></thead><tbody>
        ${u.nostats ? "" : `<tr><th class="rowhead" scope="row">Base</th>${u.b.map(v => `<td>${v ?? "—"}</td>`).join("")}</tr>`}
        ${g.growths.length ? `<tr><th class="rowhead" scope="row">Growth %</th>${g.stats.map(s => { const i = g.growths.indexOf(s); return `<td>${i >= 0 ? (u.g[i] ?? "—") : ""}</td>`; }).join("")}</tr>` : ""}
        </tbody></table></section>`}
      <section><h3>Weapons</h3><p class="tight">${weaponLine(u) || "—"}${u.o ? `<br><span class="muted">${Object.entries(u.o).map(([k, v]) => `${esc(k)} ${esc(v)}`).join(" · ")}</span>` : ""}</p></section>
      ${u.promo?.length || u.reclass?.length ? `<section><h3>Promotion</h3><p class="tight">${promoText(u, true) || "—"}</p>
        ${u.reclass?.length ? `<p class="tight muted">Can also change to: ${esc(u.reclass.join(", "))}</p>` : ""}</section>` : ""}
      ${u.sk?.length ? `<section><h3>Skills</h3><ul class="skill-list">${unitSkills(g, u).map(s =>
        `<li><b>${esc(s.name)}</b>${s.how ? ` <small class="muted">${esc(s.how)}</small>` : ""}${s.desc ? `<br><span class="muted">${esc(s.desc)}</span>` : ""}</li>`).join("")}</ul></section>` : ""}
      ${groups.length ? `<section><h3>Unit type</h3><p class="tight">${groups.map(x => esc(x.name)).join(", ")} <span class="muted">(takes effective damage)</span></p></section>` : ""}
      ${sups.length ? `<section><h3>Supports</h3><p class="tight">${sups.map(o => state.team.some(t => t.id === o.id) ? `<b>${esc(o.name)}</b>` : esc(o.name)).join(", ")}</p></section>` : ""}
      ${items.length ? `<section><h3>Weapons to carry <small class="muted">(up to 5; they count for effective damage)</small></h3>
        <div class="chosen">${picked.length ? picked.map(id => g.items.get(id)).filter(Boolean).map(it =>
          `<button type="button" data-unpick="${esc(it.id)}">${esc(it.name)}</button>`).join("") : `<span class="hint">None picked</span>`}</div>
        <div class="move-tools"><input type="search" id="item-search" placeholder="Search weapons" aria-label="Search weapons" autocomplete="off"></div>
        <ul class="move-list item-list" id="item-list"></ul></section>` : ""}
    </div>
    <div class="dlg-foot"><button type="button" class="btn danger" data-act="remove">Remove from team</button>
      <button type="button" class="btn primary" data-act="close">Done</button></div></div>`;
  $$("[data-act=close]", dlg).forEach(b => b.addEventListener("click", () => dlg.close()));
  const index = state.editing;
  $("[data-act=remove]", dlg).addEventListener("click", () => { dlg.close(); removeMember(index); });
  $$("[data-unpick]", dlg).forEach(b => b.addEventListener("click", () => toggleItem(b.dataset.unpick)));
  const search = $("#item-search", dlg);
  if (search) {
    search.addEventListener("input", drawItems);
    drawItems();
  }
}

const clsName = c => String(c).replace(/\s*\([^)]*\)$/, "");

// Skills as chips (description on hover) and promotion options as text.
function skillChips(u) {
  return unitSkills(state.game, u).map(s => `<span class="skill" title="${esc([s.how, s.desc].filter(Boolean).join(" — "))}">${esc(s.name)}</span>`).join(" ");
}
function promoText(u, full = false) {
  const st = state.game.stats;
  return promotions(state.game, u).map(p => {
    const gains = full && p.gains ? Object.entries(p.gains).filter(([k, v]) => v && st.includes(k)).map(([k, v]) => `${k} ${v > 0 ? "+" : ""}${v}`).join(", ") : "";
    const extra = [p.adds.length ? `adds ${p.adds.join(", ")}` : "", full ? p.how || "" : "", gains].filter(Boolean).join("; ");
    // class keys can carry the wiki's disambiguation: "Great Lord (Chrom/Lucina)"
    return `<b>${esc(clsName(p.cls))}</b>${extra ? ` <small class="muted">(${esc(extra)})</small>` : ""}`;
  }).join(full ? "<br>" : ", ");
}

// "*" after a name whose stats come from the Fortune's Weave fan guide.
const fanMark = u => u.fan ? `<abbr class="fan" title="${esc(u.fan)}">*</abbr>` : "";

function drawItems() {
  const g = state.game;
  const m = state.team[state.editing];
  const u = unitOf(m);
  const q = fold($("#item-search")?.value).trim();
  const list = usableItems(g, u).filter(it => !q || fold(it.name).includes(q) || fold(it.kind || it.type).includes(q));
  const picked = new Set(m.items || []);
  // Columns after Weapon and Type: [field, label, "num" or "cls" (hidden on phones)]
  const cols = g.itemCols || [["rank", "Rank", "cls"], ["mt", "Mt", "num"], ["hit", "Hit", "num"]];
  const ul = $("#item-list");
  ul.style.setProperty("--item-cols", cols.map(() => "46px").join(" "));
  ul.style.setProperty("--item-cols-sm", cols.filter(c => c[2] === "num").map(() => "46px").join(" ") || "0");
  ul.innerHTML = `<li class="head"><span>Weapon</span><span class="cls">Type</span>${cols.map(c => `<span class="${c[2]}">${esc(c[1])}</span>`).join("")}</li>` +
    list.map(it => `<li><button type="button" data-item="${esc(it.id)}" aria-pressed="${picked.has(it.id)}" title="${esc(it.note || "")}">
      <span>${esc(it.name)}${it.only ? ` <small class="muted">personal</small>` : ""}</span><span class="cls">${esc(it.kind || it.type)}</span>
      ${cols.map(c => `<span class="${c[2]}">${esc(it[c[0]] ?? "")}</span>`).join("")}</button></li>`).join("") +
    (list.length ? "" : `<li class="empty-note">No weapons on the wiki that this unit can use.</li>`);
  $$("[data-item]", $("#item-list")).forEach(b => b.addEventListener("click", () => toggleItem(b.dataset.item)));
}

function toggleItem(id) {
  const m = state.team[state.editing];
  m.items = m.items || [];
  const i = m.items.indexOf(id);
  if (i >= 0) m.items.splice(i, 1);
  else if (m.items.length >= 5) { toast("A unit can carry 5 weapons here."); return; }
  else m.items.push(id);
  const keep = $("#item-search")?.value || "";
  render();
  drawEditor();
  const s = $("#item-search");
  if (s) { s.value = keep; drawItems(); }
}

// ---- unit list -------------------------------------------------------------------
function setupFilters() {
  const g = state.game;
  const wf = $("#weapon-filter");
  wf.textContent = "";
  for (const w of [...state.weaponFilter]) if (!g.weapons.includes(w)) state.weaponFilter.delete(w);
  for (const w of g.weapons) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "wchip";
    b.textContent = w;
    b.setAttribute("aria-pressed", String(state.weaponFilter.has(w)));
    b.addEventListener("click", () => {
      if (state.weaponFilter.has(w)) state.weaponFilter.delete(w); else state.weaponFilter.add(w);
      b.setAttribute("aria-pressed", String(state.weaponFilter.has(w)));
      filterGrid();
    });
    wf.append(b);
  }
  wf.hidden = !g.weapons.length;
  const route = $("#route-filter");
  route.dataset.label = g.routeLabel || "Route";
  fillMulti(route, g.routes.map((r, i) => ({ value: String(i), label: r.name })), new Set());
  route.hidden = !g.routes.length;
  const groupEl = $("#group-filter");
  const names = [...new Set(g.groups.map(x => x.name))];
  fillMulti(groupEl, [...names.map(n => ({ value: n, label: n })), { value: "", label: "None of these" }], new Set());
  groupEl.hidden = !names.length;
  const sort = $("#sort");
  const keep = sort.value;
  sort.innerHTML = `<option value="join">Join order</option><option value="name">Name</option><option value="lv">Level</option>` +
    (g.stats.length ? `<option value="btotal">Base stat total</option>` : "") +
    (g.growths.length ? `<option value="gtotal">Growth total</option>` : "") +
    g.stats.filter(s => s !== "Mov").map(s => `<option value="b:${esc(s)}">Base ${esc(s)}</option>`).join("") +
    g.growths.map(s => `<option value="g:${esc(s)}">${esc(s)} growth</option>`).join("");
  sort.value = [...sort.options].some(o => o.value === keep) ? keep : "join";
  const units = [...g.units.values()];
  $("#extra-wrap").hidden = !units.some(u => u.extra);
  $("#nostats-wrap").hidden = !units.some(u => u.nostats);
}

function buildGrid() {
  const grid = $("#grid");
  grid.textContent = "";
  state.gridItems = new Map();
  const g = state.game;
  const frag = document.createDocumentFragment();
  for (const u of g.units.values()) {
    const li = document.createElement("li");
    const b = document.createElement("button");
    b.type = "button";
    b.className = "mon unit";
    b.dataset.id = u.id;
    const js = joinShort(u.join);
    b.innerHTML = `${portrait(u)}<span class="nm">${esc(u.name)}</span>
      <span class="fm">${esc(u.cls || (u.move ? u.move : ""))}${u.lv != null ? ` · Lv ${u.lv}` : ""}</span>
      <span class="wp">${esc(Object.keys(u.r || {}).join(" · "))}</span>
      ${js ? `<span class="no">${esc(js)}</span>` : ""}${u.nostats ? `<span class="no">No stats yet</span>` : ""}`;
    b.addEventListener("click", () => addMember(u));
    li.append(b);
    frag.append(li);
    state.gridItems.set(u.id, { li, button: b, u, text: fold(`${u.name} ${u.cls} ${u.page} ${(u.sk || []).map(s => s.name).join(" ")} ${(u.promo || []).map(p => p.cls).join(" ")}`),
      groups: unitGroups(g, u).map(x => x.name) });
  }
  grid.append(frag);
  filterGrid();
}

function filterGrid() {
  const g = state.game;
  const q = fold($("#search").value).trim();
  const routes = new Set([...multiValues($("#route-filter"))].map(Number));
  const groups = multiValues($("#group-filter"));
  const extra = $("#extra").checked || $("#extra-wrap").hidden;
  const nostats = $("#nostats").checked || $("#nostats-wrap").hidden;
  const healers = $("#healers").checked;
  const sort = $("#sort").value;
  const items = [...state.gridItems.values()];
  const visible = [];
  for (const it of items) {
    const u = it.u;
    const ok = (!q || it.text.includes(q)) &&
      [...state.weaponFilter].every(w => (u.r || {})[w]) &&
      onPickedRoutes(g, u, routes) &&
      (!groups.size || (it.groups.length ? it.groups.some(n => groups.has(n)) : groups.has(""))) &&
      (extra || !u.extra) && (nostats || !u.nostats) && (!healers || isHealer(g, u));
    it.li.hidden = !ok;
    if (ok) visible.push(it);
  }
  const statIndex = (list, s) => list.indexOf(s);
  const key = it => {
    const u = it.u;
    if (sort === "name") return u.name;
    if (sort === "lv") return -(u.lv ?? -1);
    if (sort === "btotal") return -total(u.b.filter((_, i) => g.stats[i] !== "Mov"));
    if (sort === "gtotal") return -total(u.g);
    if (sort.startsWith("b:")) return -(u.b[statIndex(g.stats, sort.slice(2))] ?? -1);
    if (sort.startsWith("g:")) return -(u.g[statIndex(g.growths, sort.slice(2))] ?? -1);
    return u.order;
  };
  items.sort((a, b) => {
    const ka = key(a), kb = key(b);
    return typeof ka === "string" ? ka.localeCompare(kb) : (ka - kb) || (a.u.order - b.u.order);
  });
  const grid = $("#grid");
  for (const it of items) grid.append(it.li);
  $("#count").textContent = `Showing ${visible.length} of ${items.length} units in ${g.name}`;
  state.visible = visible.map(it => it.u);
}

function markGrid() {
  const on = new Set(state.team.map(m => m.id));
  for (const [id, it] of state.gridItems) it.button.classList.toggle("on-team", on.has(id));
}

function resetFilters() {
  $("#search").value = "";
  $("#sort").value = "join";
  $("#extra").checked = false; $("#nostats").checked = true; $("#healers").checked = false;
  for (const el of $$(".multi")) clearMulti(el);
  state.weaponFilter.clear();
  $$("#weapon-filter button").forEach(b => b.setAttribute("aria-pressed", "false"));
  filterGrid();
}

// ---- dropdowns with checkboxes ---------------------------------------------------
function multiValues(el) {
  return new Set($$("input:checked", el).map(i => i.value));
}

function fillMulti(el, options, keep) {
  $(".multi-menu", el).innerHTML = options.map(o =>
    `<label><input type="checkbox" value="${esc(o.value)}"${keep.has(o.value) ? " checked" : ""}> ${esc(o.label)}</label>`
  ).join("") + `<button type="button" class="link multi-clear">Clear</button>`;
  updateMulti(el);
}

function updateMulti(el) {
  const picked = $$("input:checked", el).map(i => i.parentElement.textContent.trim());
  $(".multi-btn", el).innerHTML = `${esc(el.dataset.label)}: <b>${esc(picked.length ? picked.join(", ") : "All")}</b>`;
  el.classList.toggle("active", picked.length > 0);
}

function clearMulti(el) {
  $$("input", el).forEach(i => { i.checked = false; });
  updateMulti(el);
}

function openMulti(el, open) {
  $(".multi-menu", el).hidden = !open;
  $(".multi-btn", el).setAttribute("aria-expanded", String(open));
}

function setupMultis() {
  for (const el of $$(".multi")) {
    $(".multi-btn", el).addEventListener("click", () => {
      const open = $(".multi-menu", el).hidden;
      for (const other of $$(".multi")) openMulti(other, false);
      openMulti(el, open);
    });
    el.addEventListener("change", () => { updateMulti(el); filterGrid(); });
    el.addEventListener("click", e => {
      if (e.target.closest(".multi-clear")) { clearMulti(el); filterGrid(); }
    });
  }
  document.addEventListener("click", e => {
    for (const el of $$(".multi")) if (!el.contains(e.target)) openMulti(el, false);
  });
  document.addEventListener("keydown", e => {
    if (e.key !== "Escape") return;
    for (const el of $$(".multi")) {
      if (!$(".multi-menu", el).hidden) { openMulti(el, false); $(".multi-btn", el).focus(); }
    }
  });
}

function trackHeaderHeight() {
  const top = $(".top");
  const set = () => document.documentElement.style.setProperty("--top-h", top.offsetHeight + "px");
  set();
  if (typeof ResizeObserver === "function") new ResizeObserver(set).observe(top);
  else window.addEventListener("resize", set);
}

// ---- saved teams ---------------------------------------------------------------
function gameName(key) { return state.index.games.find(g => g.key === key)?.name || key; }

function saveTeam() {
  if (!state.team.length) { toast("Add some units first."); return; }
  const teams = savedTeams();
  const existing = teams.find(t => t.id === state.savedId);
  if (existing) {
    existing.members = structuredClone(state.team);
    existing.game = state.game.key;
    existing.updated = Date.now();
    if (!storeTeams(teams)) { toast("Couldn't save: this browser's storage is full or blocked."); return; }
    toast(`Saved “${existing.name}”`);
    renderTitle();
    return;
  }
  saveAsNew();
}

function saveAsNew(name) {
  if (!state.team.length) { toast("Add some units first."); return false; }
  const teams = savedTeams();
  if (name == null) {
    name = prompt("Name this team", `Team ${teams.length + 1}`);
    if (name == null) return false;
  }
  name = name.trim() || `Team ${teams.length + 1}`;
  const team = { id: newId(), name, game: state.game.key, members: structuredClone(state.team),
    created: Date.now(), updated: Date.now() };
  teams.push(team);
  if (!storeTeams(teams)) { toast("Couldn't save: this browser's storage is full or blocked."); return false; }
  state.savedId = team.id;
  saveCurrent();
  toast(`Saved “${name}”`);
  return true;
}

function openTeams() {
  const dlg = $("#teams");
  drawTeams();
  if (!dlg.open) dlg.showModal();
}

function drawTeams() {
  const dlg = $("#teams");
  const teams = savedTeams().sort((a, b) => (b.updated || 0) - (a.updated || 0));
  dlg.innerHTML = `<div class="dlg">
    <div class="dlg-head"><h2>My teams</h2><button type="button" class="btn close" data-act="close">Close</button></div>
    <div class="dlg-body">
      <form class="move-tools" data-act="new"><input type="text" name="name" placeholder="Name for the current team" aria-label="Team name">
        <button class="btn primary" type="submit">Save current as new</button></form>
      ${teams.length ? `<ul class="saved-list">${teams.map(t => `<li data-id="${esc(t.id)}" class="${t.id === state.savedId ? "current" : ""}">
        <b>${esc(t.name)}</b>
        <span class="meta">${esc(gameName(t.game))} · ${t.members.length} unit${t.members.length === 1 ? "" : "s"} · saved ${new Date(t.updated || t.created || 0).toLocaleDateString()}</span>
        <span class="meta">${esc(t.members.map(m => m.id).join(", "))}</span>
        <span class="acts"><button type="button" class="btn" data-act="open">Open</button>
          <button type="button" class="btn" data-act="rename">Rename</button>
          <button type="button" class="btn danger" data-act="delete">Delete</button></span></li>`).join("")}</ul>`
      : `<p class="empty-note">No saved teams yet. Teams are kept in this browser.</p>`}
    </div>
    <div class="dlg-foot"><span><button type="button" class="btn" data-act="export" ${teams.length ? "" : "disabled"}>Export</button>
      <label class="btn">Import <input type="file" accept="application/json,.json" data-act="import" hidden></label></span>
      <span class="note" style="color:var(--muted);font-size:12.5px;align-self:center">Export makes a file you can import on another device.</span></div></div>`;
  $$("[data-act=close]", dlg).forEach(b => b.addEventListener("click", () => dlg.close()));
  $("[data-act=new]", dlg).addEventListener("submit", e => {
    e.preventDefault();
    if (saveAsNew(e.target.name.value || null)) drawTeams();
  });
  for (const li of $$(".saved-list li", dlg)) {
    const id = li.dataset.id;
    $("[data-act=open]", li).addEventListener("click", async () => {
      const t = savedTeams().find(x => x.id === id);
      if (!t) return;
      dlg.close();
      state.savedId = t.id;
      await loadGame(t.game, t.members);
      toast(`Opened “${t.name}”`);
    });
    $("[data-act=rename]", li).addEventListener("click", () => {
      const teams = savedTeams();
      const t = teams.find(x => x.id === id);
      const name = prompt("Rename team", t.name);
      if (name == null || !name.trim()) return;
      t.name = name.trim();
      storeTeams(teams);
      drawTeams();
      renderTitle();
    });
    $("[data-act=delete]", li).addEventListener("click", () => {
      const teams = savedTeams();
      const t = teams.find(x => x.id === id);
      if (!confirm(`Delete “${t.name}”?`)) return;
      storeTeams(teams.filter(x => x.id !== id));
      if (state.savedId === id) state.savedId = null;
      drawTeams();
      saveCurrent();
    });
  }
  $("[data-act=export]", dlg).addEventListener("click", () => {
    const blob = new Blob([JSON.stringify({ app: "fire-emblem-team-planner", version: 1, teams: savedTeams() }, null, 1)],
      { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "fire-emblem-teams.json";
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });
  $("[data-act=import]", dlg).addEventListener("change", async e => {
    const f = e.target.files[0];
    if (!f) return;
    try {
      const n = importTeams(await f.text());
      toast(n ? `Imported ${n} team${n === 1 ? "" : "s"}` : "No new teams in that file.");
    } catch {
      toast("That file isn't a team export.");
    }
    drawTeams();
  });
}

export function importTeams(text) {
  const data = JSON.parse(text);
  const list = Array.isArray(data) ? data : data.teams;
  if (!Array.isArray(list)) throw new Error("bad file");
  const teams = savedTeams();
  const have = new Set(teams.map(t => t.id));
  let n = 0;
  for (const t of list) {
    if (!t || typeof t.name !== "string" || !Array.isArray(t.members) ||
        !state.index.games.some(g => g.key === t.game)) continue;
    const members = t.members.filter(m => m && typeof m.id === "string").slice(0, 16).map(m => ({
      id: String(m.id).slice(0, 80),
      items: Array.isArray(m.items) ? m.items.filter(i => typeof i === "string").map(i => itemId(i)).slice(0, 5) : [] }));
    const id = t.id && !have.has(t.id) ? String(t.id) : newId();
    have.add(id);
    teams.push({ id, name: t.name.slice(0, 80), game: t.game, members,
      created: Number(t.created) || Date.now(), updated: Number(t.updated) || Date.now() });
    n++;
  }
  storeTeams(teams);
  return n;
}

// ---- top bar ------------------------------------------------------------------
async function share() {
  const url = location.href.split("#")[0] + "#" + encodeTeam(state.game, state.team);
  try {
    await navigator.clipboard.writeText(url);
    toast("Link copied");
  } catch {
    prompt("Copy this link", url);
  }
}

function randomTeam() {
  const pool = (state.visible || []).filter(u => !u.nostats || state.visible.every(v => v.nostats));
  if (!pool.length) { toast("No units match the filters."); return; }
  const want = Math.min(state.game.max, RANDOM_SIZE);
  const picked = [], pages = new Set();
  const left = [...pool];
  while (picked.length < want && left.length) {
    const u = left.splice(Math.floor(Math.random() * left.length), 1)[0];
    if (pages.has(u.page)) continue;
    pages.add(u.page);
    picked.push({ id: u.id, items: [] });
  }
  state.team = picked;
  render();
}

function populateGames() {
  const sel = $("#game");
  const games = state.index.games;
  const group = (series, label) => `<optgroup label="${label}">${games.filter(g => g.series === series)
    .sort((a, b) => b.year - a.year).map(g => `<option value="${esc(g.key)}">${esc(g.name)} (${g.year})</option>`).join("")}</optgroup>`;
  sel.innerHTML = group("main", "Main series") + group("spin", "Spin-offs");
}

function parseHash() {
  let h;
  try { h = decodeURIComponent(location.hash.replace(/^#/, "")); } catch { return null; }
  if (!h) return null;
  const [key, rest = ""] = h.split("/");
  return { key, rest };
}

async function fromHash({ ask = false } = {}) {
  const h = parseHash();
  if (!h || !state.index.games.some(g => g.key === h.key)) return false;
  if (state.game && h.key === state.game.key && h.rest === encodeTeam(state.game, state.team).split("/")[1]) return true;
  if (ask && hasUnsavedTeam() && !confirm(`Your team isn't saved. Open the linked ${gameName(h.key)} team instead?`)) {
    history.replaceState(null, "", "#" + encodeTeam(state.game, state.team));
    return true;
  }
  const game = makeGame(await gameFile(h.key));
  const team = decodeTeam(game, h.rest);
  // Reloading the page: the link is the team we left, so it keeps its saved-team link.
  const cur = readJSON(STORE_CURRENT, null);
  state.savedId = cur?.game === h.key && encodeTeam(game, fitTeam(game, cur.team || [])) === encodeTeam(game, team)
    ? cur.savedId ?? null : null;
  await loadGame(h.key, team);
  return true;
}

async function init() {
  try {
    state.index = await fetchJSON("data/games.json");
  } catch {
    $("#team").innerHTML = `<p class="empty-note">Couldn't load the unit data. Check your connection and reload.</p>`;
    return;
  }
  populateGames();
  $("#game").addEventListener("change", e => {
    const key = e.target.value;
    if (hasUnsavedTeam() && !confirm(`Your team isn't saved. Switch to ${gameName(key)} and clear it?`)) {
      e.target.value = state.game.key;
      return;
    }
    state.savedId = null;
    loadGame(key, []);
  });
  $("#save").addEventListener("click", saveTeam);
  $("#open-teams").addEventListener("click", openTeams);
  $("#share").addEventListener("click", share);
  $("#random").addEventListener("click", randomTeam);
  $("#clear").addEventListener("click", () => {
    if (state.team.length && !confirm("Clear the team?")) return;
    state.team = []; state.savedId = null; render();
  });
  $$(".tabs button").forEach(b => b.addEventListener("click", () => { state.tab = b.dataset.tab; renderAnalysis(); }));
  $("#search").addEventListener("input", filterGrid);
  for (const id of ["sort", "extra", "nostats", "healers"]) $("#" + id).addEventListener("change", filterGrid);
  setupMultis();
  trackHeaderHeight();
  $("#reset-filters").addEventListener("click", resetFilters);
  $("#editor").addEventListener("close", () => { state.editing = null; });
  window.addEventListener("hashchange", () => { fromHash({ ask: true }); });

  if (!(await fromHash())) {
    const cur = readJSON(STORE_CURRENT, null);
    state.savedId = cur?.savedId ?? null;
    await loadGame(cur?.game || DEFAULT_GAME, cur?.team || []);
  }
}

init();
