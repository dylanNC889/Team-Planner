import { makeGame, teamDefense, teamCoverage, teamStats, summarize, encodeTeam,
  decodeTeam, newMember, fitTeam, multLabel, isDamaging, inVersions, STAT_NAMES } from "./logic.js?v=2";

const SPRITES = "https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/";
const STORE_TEAMS = "ptp.teams";
const STORE_CURRENT = "ptp.current";
const DEFAULT_GAME = "national";
const CLASS_NAMES = ["Status", "Physical", "Special"];

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fold = s => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

const state = {
  core: null, game: null, files: new Map(),
  team: [], savedId: null, tab: "defence",
  typeFilter: new Set(), gridItems: new Map(), editing: null,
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

// ---- sprites --------------------------------------------------------------
function spriteImg(id, kind, cls = "", alt = "") {
  const img = document.createElement("img");
  const chain = kind === "home"
    ? [`other/home/${id}.png`, `other/official-artwork/${id}.png`, `${id}.png`]
    : [`${id}.png`, `other/home/${id}.png`];
  let i = 0;
  img.src = SPRITES + chain[0];
  img.alt = alt;
  img.loading = "lazy";
  img.decoding = "async";
  if (cls) img.className = cls;
  img.addEventListener("error", () => { if (++i < chain.length) img.src = SPRITES + chain[i]; });
  return img;
}

function typeBadge(typeId, small = false) {
  const t = state.game.typeById.get(typeId);
  if (!t) return "";
  return `<span class="type${small ? " small" : ""}" style="--t:var(--${t.slug})">${esc(t.name)}</span>`;
}

let toastTimer;
function toast(msg) {
  const el = $("#toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 2800);
}

// ---- loading --------------------------------------------------------------
async function fetchJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}

async function loadGame(key, members = []) {
  if (!state.core.games.some(g => g.key === key)) key = DEFAULT_GAME;
  let file = state.files.get(key);
  if (!file) {
    file = await fetchJSON(`data/games/${key}.json`);
    state.files.set(key, file);
  }
  state.game = makeGame(state.core, file);
  $("#game").value = key;
  // Saved teams and links can name Pokémon or moves the game doesn't have.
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
  writeJSON(STORE_CURRENT, { game: state.game.meta.key, team: state.team, savedId: state.savedId });
  renderTitle();
}

function matchesSaved(saved) {
  return !!saved && saved.game === state.game.meta.key &&
    JSON.stringify(saved.members) === JSON.stringify(state.team);
}

// True when there are Pokémon on the team that aren't saved as they are now.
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

function renderTeam() {
  const box = $("#team");
  box.textContent = "";
  for (let i = 0; i < 6; i++) {
    const m = state.team[i];
    const slot = document.createElement("article");
    slot.className = "slot" + (m ? "" : " empty");
    slot.dataset.i = i;
    if (!m) {
      slot.textContent = i === state.team.length
        ? "Pick a Pokémon from the list below" : "Empty";
      box.append(slot);
      continue;
    }
    const p = state.game.pokemon.get(m.id);
    const g = state.game;
    const main = document.createElement("button");
    main.type = "button";
    main.className = "slot-main";
    main.title = "Edit moves" + (g.meta.abilities ? ", ability" : "") + (g.meta.tera ? " and Tera type" : "");
    main.append(spriteImg(p.id, "home", "render", p.name));
    const tera = g.meta.tera && m.tera ? g.typeById.get(m.tera) : null;
    main.insertAdjacentHTML("beforeend",
      `<div class="slot-name">${esc(p.name)}${p.form && !p.name.includes(p.form) ? `<small>${esc(p.form)}</small>` : ""}</div>
       <div class="types">${p.types.map(t => typeBadge(t, true)).join("")}</div>
       ${tera ? `<div class="tera-mark">Tera ${typeBadge(tera.id, true)}</div>` : ""}`);
    main.addEventListener("click", () => openEditor(i));
    slot.append(main);
    const info = document.createElement("div");
    info.className = "slot-info";
    const ab = g.meta.abilities && m.ability != null ? g.abilities.get(m.ability) : null;
    const moves = m.moves.map(id => g.moves.get(id)).filter(Boolean);
    info.innerHTML = `${ab ? `<div class="slot-ability" title="${esc(ab.text)}">${esc(ab.name)}</div>` : ""}
      <ul class="slot-moves">${moves.length
        ? moves.map(mv => `<li style="--t:var(--${g.typeById.get(mv.type)?.slug})">${esc(mv.name)}</li>`).join("")
        : `<li class="none">No moves picked</li>`}</ul>`;
    slot.append(info);
    const rm = document.createElement("button");
    rm.type = "button";
    rm.className = "slot-remove";
    rm.setAttribute("aria-label", `Remove ${p.name}`);
    rm.textContent = "×";
    rm.addEventListener("click", () => removeMember(i));
    slot.append(rm);
    box.append(slot);
  }
}

function headerCells() {
  return state.team.map(m => {
    const p = state.game.pokemon.get(m.id);
    return `<th scope="col" title="${esc(p.name)}"><img src="${SPRITES}${p.id}.png" alt="${esc(p.name)}" loading="lazy"></th>`;
  }).join("");
}

function defenceClass(x) {
  if (x === 0) return "i0";
  if (x >= 4) return "w4";
  if (x > 1) return "w2";
  if (x <= 0.25) return "r4";
  if (x < 1) return "r2";
  return "n1";
}
function coverageClass(x) {
  if (x == null) return "n1";
  if (x >= 4) return "c4";
  if (x > 1) return "c2";
  if (x < 1) return "clow";
  return "n1";
}

function renderAnalysis() {
  $$(".tabs button").forEach(b => b.setAttribute("aria-selected", String(b.dataset.tab === state.tab)));
  const panel = $("#panel"), summary = $("#summary");
  const g = state.game, team = state.team;
  if (!team.length) {
    summary.innerHTML = "";
    panel.innerHTML = `<p class="empty-note">Add Pokémon to see your team's weaknesses, coverage and stats.</p>`;
    return;
  }
  const sum = summarize(g, team);
  if (state.tab === "defence") {
    const rows = teamDefense(g, team);
    const threats = new Set(sum.threats.map(t => t.id));
    summary.innerHTML = sum.threats.length
      ? `<span class="label">Watch out for:</span> ${sum.threats.map(t => typeBadge(t.id)).join(" ")}`
      : `<span class="label">No type hits most of your team.</span>`;
    summary.insertAdjacentHTML("beforeend", g.meta.abilities
      ? `<span class="note">Includes abilities${g.meta.tera ? " and Tera types" : ""}.</span>` : "");
    panel.innerHTML = `<table class="grid-table"><thead><tr><th scope="col" class="rowhead">Attacking type</th>${headerCells()}
      <th scope="col">Weak</th><th scope="col">Resist</th></tr></thead><tbody>${rows.map(r => `
      <tr class="${threats.has(r.type.id) ? "threat" : ""}"><th scope="row" class="rowhead">${typeBadge(r.type.id)}</th>
      ${r.cells.map(x => `<td><span class="m ${defenceClass(x)}">${multLabel(x)}</span></td>`).join("")}
      <td class="count ${r.weak > r.resist + r.immune ? "bad" : ""}">${r.weak || ""}</td>
      <td class="count good">${r.resist + r.immune || ""}</td></tr>`).join("")}</tbody></table>`;
  } else if (state.tab === "coverage") {
    const rows = teamCoverage(g, team);
    const gaps = new Set(sum.uncovered.map(t => t.id));
    const stabOnly = team.filter(m => !m.moves.some(id => { const mv = g.moves.get(id); return mv && isDamaging(mv); })).length;
    summary.innerHTML = sum.uncovered.length
      ? `<span class="label">Nothing hits these super-effectively:</span> ${sum.uncovered.map(t => typeBadge(t.id)).join(" ")}`
      : `<span class="label">Every type is hit super-effectively by someone.</span>`;
    if (stabOnly) summary.insertAdjacentHTML("beforeend",
      `<span class="note">${stabOnly} Pokémon ${stabOnly === 1 ? "has" : "have"} no damaging moves picked, so ${stabOnly === 1 ? "its" : "their"} own types are used (dotted).</span>`);
    panel.innerHTML = `<table class="grid-table"><thead><tr><th scope="col" class="rowhead">Defending type</th>${headerCells()}
      <th scope="col">Super-effective</th></tr></thead><tbody>${rows.map(r => `
      <tr class="${gaps.has(r.type.id) ? "gap" : ""}"><th scope="row" class="rowhead">${typeBadge(r.type.id)}</th>
      ${r.cells.map(c => `<td><span class="m ${coverageClass(c.mult)}${c.stab ? " stab" : ""}" title="${esc(c.label)}">${multLabel(c.mult)}</span></td>`).join("")}
      <td class="count ${r.superCount ? "good" : "bad"}">${r.superCount || "–"}</td></tr>`).join("")}</tbody></table>`;
  } else {
    const st = teamStats(g, team);
    summary.innerHTML = `<span><span class="label">${st.physical}</span> physical · <span class="label">${st.special}</span> special · <span class="label">${st.mixed}</span> mixed</span>
      <span>Fastest: <b>${esc(st.fastest.pokemon.name)}</b> (${st.fastest.stats[5]})</span>
      <span>Slowest: <b>${esc(st.slowest.pokemon.name)}</b> (${st.slowest.stats[5]})</span>
      <span class="note">Base stats${g.meta.gen === 1 ? "; Gen 1 has one Special stat" : ""}.</span>`;
    const cell = v => `<td class="stat-cell">${v}<div class="bar"><i style="width:${Math.min(100, v / 2)}%;--b:${barColour(v)}"></i></div></td>`;
    panel.innerHTML = `<table class="grid-table"><thead><tr><th scope="col" class="rowhead">Pokémon</th>
      ${STAT_NAMES.map(s => `<th scope="col">${s}</th>`).join("")}<th scope="col">Total</th><th scope="col">Leans</th></tr></thead>
      <tbody>${st.rows.map(r => `<tr><th scope="row" class="rowhead">${esc(r.pokemon.name)}</th>
      ${r.stats.map(cell).join("")}<td class="count">${r.total}</td><td>${r.role}</td></tr>`).join("")}
      <tr><th scope="row" class="rowhead">Team average</th>${st.avg.map(cell).join("")}<td class="count">${st.avgTotal}</td><td></td></tr>
      </tbody></table>`;
  }
}

function barColour(v) {
  const hue = Math.round(Math.min(v, 150) / 150 * 130);
  return `hsl(${hue} 65% 45%)`;
}

// ---- team changes -----------------------------------------------------------
function addMember(p) {
  if (state.team.length >= 6) { toast("Your team is full. Remove a Pokémon first."); return; }
  state.team.push(newMember(state.game, p));
  render();
}
function removeMember(i) {
  state.team.splice(i, 1);
  render();
}

// ---- editor dialog ------------------------------------------------------------
function openEditor(i) {
  const dlg = $("#editor");
  state.editing = { i, search: "", type: "", damaging: false };
  drawEditor();
  if (!dlg.open) dlg.showModal();
}

function drawEditor() {
  const dlg = $("#editor");
  const { i } = state.editing;
  const m = state.team[i];
  if (!m) { dlg.close(); return; }
  const g = state.game;
  const p = g.pokemon.get(m.id);
  dlg.innerHTML = `<div class="dlg">
    <div class="dlg-head"><span class="pic"></span><div><h2>${esc(p.name)}</h2>
      <div class="types">${p.types.map(t => typeBadge(t)).join("")}</div></div>
      <button type="button" class="btn close" data-act="close">Done</button></div>
    <div class="dlg-body">
      <section><h3>Base stats</h3><div class="stats-mini">${p.stats.map((v, k) => `<span>${STAT_NAMES[k]}</span><b>${v}</b>
        <div class="bar"><i style="width:${Math.min(100, v / 2)}%;--b:${barColour(v)}"></i></div>`).join("")}
        <span>Total</span><b>${p.stats.reduce((a, b) => a + b, 0)}</b><span></span></div></section>
      ${g.meta.abilities && p.abilities.length ? `<section><h3>Ability</h3><div class="abilities">${p.abilities.map(id => {
        const a = g.abilities.get(id);
        return `<label><input type="radio" name="ability" value="${id}" ${m.ability === id ? "checked" : ""}>
          <span>${esc(a?.name || id)}${id === p.hidden && p.abilities.length > 1 ? " <small>(hidden)</small>" : ""}</span>
          <small>${esc(a?.text || "")}</small></label>`; }).join("")}</div></section>` : ""}
      ${g.meta.tera ? `<section><h3>Tera type</h3><select data-act="tera"><option value="">None</option>
        ${[...g.typeById.values()].filter(t => t.gen <= g.meta.gen).map(t =>
          `<option value="${t.id}" ${m.tera === t.id ? "selected" : ""}>${esc(t.name)}</option>`).join("")}</select></section>` : ""}
      <section><h3>Moves <small class="tera-mark">(up to 4)</small></h3>
        <div class="chosen"></div>
        <div class="move-tools">
          <input type="search" data-act="move-search" placeholder="Search ${p.learn.length} moves" value="${esc(state.editing.search)}" aria-label="Search moves">
          <select data-act="move-type" aria-label="Move type"><option value="">All types</option>
            ${g.types.map(t => `<option value="${t.id}" ${String(t.id) === state.editing.type ? "selected" : ""}>${esc(t.name)}</option>`).join("")}</select>
          <label><input type="checkbox" data-act="damaging" ${state.editing.damaging ? "checked" : ""}> Damaging only</label>
        </div>
        <div class="move-list-wrap"></div>
      </section>
    </div>
    <div class="dlg-foot"><button type="button" class="btn danger" data-act="remove">Remove from team</button>
      <button type="button" class="btn primary" data-act="close">Done</button></div></div>`;
  $(".pic", dlg).replaceWith(spriteImg(p.id, "home", "", p.name));
  drawMoves();
  dlg.querySelectorAll("[data-act=close]").forEach(b => b.addEventListener("click", () => dlg.close()));
  $("[data-act=remove]", dlg).addEventListener("click", () => { dlg.close(); removeMember(i); });
  dlg.querySelectorAll("input[name=ability]").forEach(r => r.addEventListener("change", () => {
    m.ability = Number(r.value); render();
  }));
  $("[data-act=tera]", dlg)?.addEventListener("change", e => {
    m.tera = e.target.value ? Number(e.target.value) : null; render();
  });
  $("[data-act=move-search]", dlg).addEventListener("input", e => { state.editing.search = e.target.value; drawMoves(); });
  $("[data-act=move-type]", dlg).addEventListener("change", e => { state.editing.type = e.target.value; drawMoves(); });
  $("[data-act=damaging]", dlg).addEventListener("change", e => { state.editing.damaging = e.target.checked; drawMoves(); });
}

function drawMoves() {
  const dlg = $("#editor");
  const { i, search, type, damaging } = state.editing;
  const m = state.team[i];
  const g = state.game;
  const p = g.pokemon.get(m.id);
  const chosen = $(".chosen", dlg);
  chosen.innerHTML = m.moves.length ? "" : `<span class="hint">Pick moves from the list.</span>`;
  for (const id of m.moves) {
    const mv = g.moves.get(id);
    if (!mv) continue;
    const b = document.createElement("button");
    b.type = "button";
    b.style.setProperty("--t", `var(--${g.typeById.get(mv.type)?.slug})`);
    b.textContent = mv.name;
    b.title = "Remove";
    b.addEventListener("click", () => toggleMove(id));
    chosen.append(b);
  }
  const q = fold(search);
  const list = p.learn.map(id => g.moves.get(id)).filter(mv => mv &&
    (!q || fold(mv.name).includes(q)) && (!type || String(mv.type) === type) &&
    (!damaging || isDamaging(mv))).sort((a, b) => a.name.localeCompare(b.name));
  const wrap = $(".move-list-wrap", dlg);
  wrap.innerHTML = `<div class="head"><span>Move</span><span>Type</span><span class="cls">Class</span><span class="num">Pow</span><span class="num acc">Acc</span></div>
    <ul class="move-list">${list.map(mv => `<li><button type="button" data-move="${mv.id}" aria-pressed="${m.moves.includes(mv.id)}">
      <span>${esc(mv.name)}</span>${typeBadge(mv.type, true)}<span class="cls">${CLASS_NAMES[mv.cls]}</span>
      <span class="num">${mv.power ?? "–"}</span><span class="num acc">${mv.acc ?? "–"}</span></button></li>`).join("")
      || `<li class="empty-note" style="padding:8px">No moves match.</li>`}</ul>`;
  wrap.querySelectorAll("[data-move]").forEach(b =>
    b.addEventListener("click", () => toggleMove(Number(b.dataset.move))));
}

function toggleMove(id) {
  const m = state.team[state.editing.i];
  const at = m.moves.indexOf(id);
  if (at >= 0) m.moves.splice(at, 1);
  else if (m.moves.length >= 4) { toast("A Pokémon can know 4 moves. Remove one first."); return; }
  else m.moves.push(id);
  const list = $(".move-list", $("#editor"));
  const scroll = list ? list.scrollTop : 0;
  drawMoves();
  const again = $(".move-list", $("#editor"));
  if (again) again.scrollTop = scroll;
  render();
}

// ---- Pokémon grid -----------------------------------------------------------
function setupFilters() {
  const g = state.game;
  const tf = $("#type-filter");
  tf.textContent = "";
  for (const id of [...state.typeFilter]) if (!g.index.has(id)) state.typeFilter.delete(id);
  for (const t of g.types) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "type";
    b.style.setProperty("--t", `var(--${t.slug})`);
    b.textContent = t.name;
    b.setAttribute("aria-pressed", String(state.typeFilter.has(t.id)));
    b.addEventListener("click", () => {
      if (state.typeFilter.has(t.id)) state.typeFilter.delete(t.id);
      else {
        if (state.typeFilter.size >= 2) state.typeFilter.delete([...state.typeFilter][0]);
        state.typeFilter.add(t.id);
      }
      $$("button", tf).forEach((x, k) => x.setAttribute("aria-pressed", String(state.typeFilter.has(g.types[k].id))));
      filterGrid();
    });
    tf.append(b);
  }
  const keepGens = multiValues($("#gen-filter"));
  fillMulti($("#gen-filter"), Array.from({ length: g.meta.gen }, (_, k) =>
    ({ value: String(k + 1), label: `Gen ${k + 1}` })), keepGens);
  // Versions differ per game, so the version filter starts empty each time.
  fillMulti($("#version-filter"), [
    ...g.versions.map((v, i) => ({ value: String(i), label: v.name })),
    { value: "trade", label: "Trade or transfer only" },
  ], new Set());
  $("#version-filter").hidden = !g.versions.length;
  const all = [...g.pokemon.values()];
  $("#regional-wrap").hidden = !(g.meta.dexes.length && all.some(p => !p.regional));
  $("#mega-wrap").hidden = !all.some(p => p.flags.includes("mega"));
  $("#battle-wrap").hidden = !all.some(p => p.flags.includes("battle"));
  $(".has-ability").hidden = !g.meta.abilities;
  if (!g.meta.abilities) $("#has-ability").value = "";
  $("#move-list").innerHTML = [...g.moves.values()].sort((a, b) => a.name.localeCompare(b.name))
    .map(m => `<option value="${esc(m.name)}">`).join("");
  const used = new Set(all.flatMap(p => p.abilities));
  $("#ability-list").innerHTML = [...used].map(id => g.abilities.get(id)).filter(Boolean)
    .sort((a, b) => a.name.localeCompare(b.name)).map(a => `<option value="${esc(a.name)}">`).join("");
}

function buildGrid() {
  const grid = $("#grid");
  grid.textContent = "";
  state.gridItems = new Map();
  for (const p of state.game.pokemon.values()) {
    const li = document.createElement("li");
    const b = document.createElement("button");
    b.type = "button";
    b.className = "mon";
    b.dataset.id = p.id;
    b.append(spriteImg(p.id, "front", "", ""));
    const form = p.form && !p.name.includes(p.form) ? p.form : "";
    const ver = versionTag(p);
    b.insertAdjacentHTML("beforeend", `<span class="nm">${esc(p.name)}</span>${form ? `<span class="fm">${esc(form)}</span>` : ""}
      <span class="types">${p.types.map(t => typeBadge(t, true)).join("")}</span>${ver ? `<span class="ver">${esc(ver)}</span>` : ""}`);
    b.addEventListener("click", () => addMember(p));
    li.append(b);
    state.gridItems.set(p.id, { li, button: b, p, text: fold(p.name + " " + p.form) });
  }
  filterGrid();
}

// ---- dropdowns with checkboxes (generation, version) ---------------------------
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
  const text = !picked.length ? "All"
    : el.id === "gen-filter" ? picked.map(t => t.replace("Gen ", "")).join(", ") : picked.join(", ");
  $(".multi-btn", el).innerHTML = `${esc(el.dataset.label)}: <b>${esc(text)}</b>`;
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

// Small note on a Pokémon's card when it isn't in every version of the game.
function versionTag(p) {
  const vs = state.game.versions;
  if (!vs.length || p.ver === null) return "";
  return p.ver.length ? p.ver.map(i => vs[i].name).join(" & ") + " only" : "Trade or transfer only";
}

// The Pokémon list sits under the sticky header on wide screens.
function trackHeaderHeight() {
  const top = $(".top");
  const set = () => document.documentElement.style.setProperty("--top-h", top.offsetHeight + "px");
  set();
  if (typeof ResizeObserver === "function") new ResizeObserver(set).observe(top);
  else window.addEventListener("resize", set);
}

function findByName(map, text) {
  const q = fold(text).trim();
  if (!q) return null;
  const all = [...map.values()];
  return all.find(x => fold(x.name) === q) ||
    (all.filter(x => fold(x.name).startsWith(q)).length === 1 ? all.find(x => fold(x.name).startsWith(q)) : undefined);
}

function filterGrid() {
  const g = state.game;
  const q = fold($("#search").value).trim();
  const gens = new Set([...multiValues($("#gen-filter"))].map(Number));
  const versions = new Set([...multiValues($("#version-filter"))].map(v => v === "trade" ? v : Number(v)));
  const regional = !$("#regional-wrap").hidden && $("#regional").checked;
  const final = $("#final").checked, noLegend = $("#no-legend").checked;
  const megas = $("#megas").checked, battle = $("#battle").checked;
  const learnsText = $("#learns").value, abilityText = $("#has-ability").value;
  const move = findByName(g.moves, learnsText);
  const ability = g.meta.abilities ? findByName(g.abilities, abilityText) : null;
  const sort = $("#sort").value;
  const items = [...state.gridItems.values()];
  let shown = 0;
  const visible = [];
  for (const it of items) {
    const p = it.p;
    const ok = (!q || it.text.includes(q)) &&
      [...state.typeFilter].every(t => p.types.includes(t)) &&
      (!gens.size || gens.has(p.gen)) && inVersions(p, versions) && (!regional || p.regional) &&
      (!final || p.flags.includes("final")) &&
      (!noLegend || !(p.flags.includes("legendary") || p.flags.includes("mythical"))) &&
      (megas || !p.flags.includes("mega")) && (battle || !p.flags.includes("battle")) &&
      (move === null || (move && p.learn.includes(move.id))) &&
      (ability === null || (ability && p.abilities.includes(ability.id)));
    it.li.hidden = !ok;
    if (ok) { shown++; visible.push(it); }
  }
  const key = it => sort === "name" ? it.p.name : sort === "total"
    ? -it.p.stats.reduce((a, b) => a + b, 0) : sort === "dex" ? it.p.order : -it.p.stats[Number(sort)];
  items.sort((a, b) => {
    const ka = key(a), kb = key(b);
    return typeof ka === "string" ? ka.localeCompare(kb) : (ka - kb) || (a.p.order - b.p.order);
  });
  const grid = $("#grid");
  for (const it of items) grid.append(it.li);
  const notes = [];
  if (learnsText.trim() && move === undefined) notes.push(`no move called “${learnsText.trim()}”`);
  if (abilityText.trim() && ability === undefined) notes.push(`no ability called “${abilityText.trim()}”`);
  $("#count").textContent = `Showing ${shown} of ${items.length} Pokémon in ${g.meta.name}` +
    (notes.length ? ` (${notes.join(", ")})` : "");
  state.visible = visible.map(it => it.p);
}

function markGrid() {
  const on = new Set(state.team.map(m => m.id));
  for (const [id, it] of state.gridItems) it.button.classList.toggle("on-team", on.has(id));
}

function resetFilters() {
  $("#search").value = ""; $("#sort").value = "dex";
  for (const el of $$(".multi")) clearMulti(el);
  $("#learns").value = ""; $("#has-ability").value = "";
  $("#regional").checked = true; $("#final").checked = false; $("#no-legend").checked = false;
  $("#megas").checked = true; $("#battle").checked = false;
  state.typeFilter.clear();
  $$("#type-filter button").forEach(b => b.setAttribute("aria-pressed", "false"));
  filterGrid();
}

// ---- saved teams ---------------------------------------------------------------
function gameName(key) { return state.core.games.find(g => g.key === key)?.name || key; }

function saveTeam() {
  if (!state.team.length) { toast("Add some Pokémon first."); return; }
  const teams = savedTeams();
  const existing = teams.find(t => t.id === state.savedId);
  if (existing) {
    existing.members = structuredClone(state.team);
    existing.game = state.game.meta.key;
    existing.updated = Date.now();
    if (!storeTeams(teams)) { toast("Couldn't save: this browser's storage is full or blocked."); return; }
    toast(`Saved “${existing.name}”`);
    renderTitle();
    return;
  }
  saveAsNew();
}

function saveAsNew(name) {
  if (!state.team.length) { toast("Add some Pokémon first."); return false; }
  const teams = savedTeams();
  if (name == null) {
    name = prompt("Name this team", `Team ${teams.length + 1}`);
    if (name == null) return false;
  }
  name = name.trim() || `Team ${teams.length + 1}`;
  const team = { id: newId(), name, game: state.game.meta.key, members: structuredClone(state.team),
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
        <span class="meta">${esc(gameName(t.game))} · ${t.members.length} Pokémon · saved ${new Date(t.updated || t.created || 0).toLocaleDateString()}</span>
        <span class="icons">${t.members.map(m => `<img src="${SPRITES}${Number(m.id)}.png" alt="${esc(state.core.pokemon[m.id]?.name || "")}" loading="lazy">`).join("")}</span>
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
    const blob = new Blob([JSON.stringify({ app: "pokemon-team-planner", version: 1, teams: savedTeams() }, null, 1)],
      { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "pokemon-teams.json";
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
        !state.core.games.some(g => g.key === t.game)) continue;
    const members = t.members.filter(m => m && state.core.pokemon[m.id]).slice(0, 6).map(m => ({
      id: Number(m.id), ability: m.ability == null ? null : Number(m.ability),
      moves: Array.isArray(m.moves) ? m.moves.map(Number).filter(Number.isFinite).slice(0, 4) : [],
      tera: m.tera == null ? null : Number(m.tera) }));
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
  const pool = (state.visible || []).filter(p => !p.flags.includes("mega") && !p.flags.includes("battle"));
  if (!pool.length) { toast("No Pokémon match the filters."); return; }
  const picked = [], species = new Set();
  const left = [...pool];
  while (picked.length < 6 && left.length) {
    const p = left.splice(Math.floor(Math.random() * left.length), 1)[0];
    if (species.has(p.species)) continue;
    species.add(p.species);
    picked.push(newMember(state.game, p));
  }
  state.team = picked;
  render();
}

function populateGames() {
  const sel = $("#game");
  const games = state.core.games;
  const byGen = new Map();
  for (const g of games) if (g.key !== "national") {
    if (!byGen.has(g.gen)) byGen.set(g.gen, []);
    byGen.get(g.gen).push(g);
  }
  sel.innerHTML = `<option value="national">National Dex (all Pokémon)</option>` +
    [...byGen.entries()].sort((a, b) => b[0] - a[0]).map(([gen, list]) =>
      `<optgroup label="Generation ${gen}">${list.reverse().map(g =>
        `<option value="${g.key}">${esc(g.name)}</option>`).join("")}</optgroup>`).join("");
}

function parseHash() {
  let h;
  try { h = decodeURIComponent(location.hash.replace(/^#/, "")); } catch { return null; }
  if (!h) return null;
  const [key, rest = ""] = h.split("/");
  return { key, rest };
}

async function fromHash() {
  const h = parseHash();
  if (!h || !state.core.games.some(g => g.key === h.key)) return false;
  if (h.key === state.game?.meta.key && h.rest === encodeTeam(state.game, state.team).split("/")[1]) return true;
  let file = state.files.get(h.key);
  if (!file) { file = await fetchJSON(`data/games/${h.key}.json`); state.files.set(h.key, file); }
  const game = makeGame(state.core, file);
  const team = decodeTeam(game, h.rest);
  // Reloading the page: the link is the team we left, so it keeps its saved-team link.
  const cur = readJSON(STORE_CURRENT, null);
  state.savedId = cur?.game === h.key && encodeTeam(game, (cur.team || []).filter(m => game.pokemon.has(m.id))) === encodeTeam(game, team)
    ? cur.savedId ?? null : null;
  await loadGame(h.key, team);
  return true;
}

async function init() {
  try {
    state.core = await fetchJSON("data/core.json");
  } catch {
    $("#team").innerHTML = `<p class="empty-note">Couldn't load the Pokémon data. Check your connection and reload.</p>`;
    return;
  }
  populateGames();
  // Picking another game starts a new, empty team (saved teams are kept).
  // Ask first if the current team would be lost.
  $("#game").addEventListener("change", e => {
    const key = e.target.value;
    if (hasUnsavedTeam() && !confirm(`Your team isn't saved. Switch to ${gameName(key)} and clear it?`)) {
      e.target.value = state.game.meta.key;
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
  for (const id of ["search", "learns", "has-ability"]) $("#" + id).addEventListener("input", filterGrid);
  for (const id of ["sort", "regional", "final", "no-legend", "megas", "battle"])
    $("#" + id).addEventListener("change", filterGrid);
  setupMultis();
  trackHeaderHeight();
  $("#reset-filters").addEventListener("click", resetFilters);
  $("#editor").addEventListener("close", () => { state.editing = null; });
  window.addEventListener("hashchange", () => { fromHash(); });

  if (!(await fromHash())) {
    const cur = readJSON(STORE_CURRENT, null);
    state.savedId = cur?.savedId ?? null;
    await loadGame(cur?.game || DEFAULT_GAME, cur?.team || []);
  }
}

init();
