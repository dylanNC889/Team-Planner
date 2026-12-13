// Fire Emblem team maths. Pure functions, no DOM; the tests import this file.

// Team size limits: deployment in the main games, party size in spin-offs.
const TEAM_MAX = { feh: 4, tms: 3, fewa: 4, fewa2: 4, fesh: 4 };
export const teamMax = key => TEAM_MAX[key] || 16;

export function makeGame(file) {
  const units = new Map();
  file.units.forEach((u, order) => units.set(u.id, { ...u, order }));
  const items = new Map();
  for (const it of file.items || []) {
    const id = itemId(it.name);
    if (!items.has(id)) items.set(id, { ...it, id });
  }
  // "yumi" -> "Bow": item kinds that use another weapon rank
  const kinds = new Map();
  for (const it of items.values()) if (it.kind) kinds.set(singular(it.kind), it.type);
  return { ...file, units, items, kinds, max: teamMax(file.key) };
}

export const itemId = name => String(name).normalize("NFKD").replace(/[̀-ͯ]/g, "")
  .toLowerCase().replace(/&/g, "and").replace(/\+/g, " plus").replace(/['’`]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

function singular(s) { return String(s).toLowerCase().replace(/staves$/, "staff").replace(/(ves)$/, "f").replace(/s$/, ""); }

// Whether a unit's weapon type takes an item type. In Heroes a plain "Bow" fits a
// "Red bow" user (the game's anyColour list).
export const fits = (game, unitType, itemType) => unitType === itemType ||
  (!!game.anyColour?.includes(itemType) && unitType.toLowerCase().endsWith(" " + itemType.toLowerCase()));

// Effective-damage groups a unit belongs to. The data builder works these out
// (class names, laguz tribes, movement and weapon types, "Noble (Alfred)"...).
export const unitGroups = (game, unit) => (unit.grp || []).map(i => game.groups[i]).filter(Boolean);

// Weapon types a team member can use (with their rank).
export const weaponsOf = unit => unit.r || {};

export const isHealer = (game, unit) => Object.keys(weaponsOf(unit)).some(w => game.healing.includes(w.replace(/\s*\(.*\)$/, "")));
export const isMagic = (game, unit) => Object.keys(weaponsOf(unit)).some(w => game.magic.includes(w));

// Weapon type of a named weapon, from the game's weapon list; or a weapon type
// itself when the group lists one ("All bows" is stored as a link to "bow").
function weaponTypeOf(game, name) {
  const it = game.items.get(itemId(name));
  if (it) return it.type;
  const s = singular(name), t = s.replace(/ (magic|tome)$/, "");  // "wind magic" -> Wind
  return game.weapons.find(w => singular(w) === s || singular(w) === t) ||
    game.anyColour?.find(w => singular(w) === s) ||
    game.kinds?.get(s) || game.kinds?.get(t) || null;
}

// For each effective-damage group: team members who can use something effective against it.
// Picked items count first; otherwise any weapon of the right type the unit can use.
export function teamEffective(game, members) {
  return game.groups.map(g => {
    const types = new Set(g.weapons.map(n => weaponTypeOf(game, n)).filter(Boolean));
    // weapon types listed as a whole ("All bows"), as opposed to named weapons
    const wide = new Set(g.weapons.filter(n => !game.items.has(itemId(n)))
      .map(n => weaponTypeOf(game, n)).filter(Boolean));
    const named = new Set(g.weapons.map(itemId));
    const except = new Set((g.except || []).map(itemId));  // "All bows except the Emblem Bow"
    const who = members.map(m => {
      const u = game.units.get(m.id);
      if (!u) return false;
      const picked = m.items || [];
      if (picked.length) return picked.some(i => !except.has(i) && (named.has(i) || wide.has(game.items.get(i)?.type)));
      // Could carry one: a named weapon it can use (personal weapons only for their owners),
      // or any weapon of a type the group lists as a whole.
      return usableItems(game, u).some(it => named.has(it.id) && !except.has(it.id)) ||
        Object.keys(weaponsOf(u)).some(w => [...wide].some(t => fits(game, w, t)));
    });
    return { group: g, types: [...types], who, count: who.filter(Boolean).length };
  });
}

// For each group: which team members are in it (and so take effective damage).
export function teamThreats(game, members) {
  const n = members.length;
  return game.groups.map(g => {
    const who = members.map(m => {
      const u = game.units.get(m.id);
      return !!u && unitGroups(game, u).includes(g);
    });
    const count = who.filter(Boolean).length;
    return { group: g, who, count, threat: n > 0 && count >= Math.max(2, Math.ceil(n / 3)) };
  });
}

// Weapon types across the team: rows of [type, ranks per member, count].
export function teamWeapons(game, members) {
  const types = [...game.weapons];
  const gains = members.map(m => promotedTypes(game, game.units.get(m.id) || {}));
  return types.map(t => {
    const ranks = members.map(m => weaponsOf(game.units.get(m.id) || {})[t] || "");
    // classes that would add this type, for members who can't use it yet
    const promo = members.map((m, i) => ranks[i] ? null : gains[i].get(t) || null);
    return { type: t, ranks, promo, count: ranks.filter(Boolean).length,
      after: ranks.filter((r, i) => r || promo[i]).length };
  });
}

// ---- promotions and skills ------------------------------------------------------
// Promotion options for a unit ({cls, gains, how} from the data), each with the weapon
// types that class adds (from the game's class list).
export function promotions(game, unit) {
  const have = new Set(Object.keys(weaponsOf(unit)));
  return (unit.promo || []).map(p => ({ ...p,
    adds: (game.classes?.[p.cls]?.wpn || []).filter(w => !have.has(w) && game.weapons.includes(w)) }));
}

// Weapon type -> promoted classes that add it.
export function promotedTypes(game, unit) {
  const out = new Map();
  for (const p of promotions(game, unit))
    for (const w of p.adds) out.set(w, [...(out.get(w) || []), p.cls]);
  return out;
}

// A unit's skills with descriptions from the game's skill list.
export const unitSkills = (game, unit) =>
  (unit.sk || []).map(s => ({ ...s, desc: game.skills?.[s.name] || "" }));

export function teamRoles(game, members) {
  const us = members.map(m => game.units.get(m.id)).filter(Boolean);
  const healers = us.filter(u => isHealer(game, u));
  const magic = us.filter(u => isMagic(game, u));
  const physical = us.filter(u => Object.keys(weaponsOf(u)).some(w => !game.magic.includes(w) && !game.healing.includes(w)));
  const ranged = us.filter(u => Object.keys(weaponsOf(u)).some(w => /bow|tome|anima|light|dark|fire|thunder|wind|magic|reason|faith|ballista|yumi|knife|dagger/i.test(w)));
  const missing = game.weapons.filter(t => !us.some(u => weaponsOf(u)[t]) && !game.healing.includes(t));
  return { healers, magic, physical, ranged, missing };
}

const avg = xs => {
  const v = xs.filter(x => typeof x === "number");
  return v.length ? Math.round(v.reduce((a, b) => a + b, 0) / v.length * 10) / 10 : null;
};

export function teamStats(game, members) {
  const us = members.map(m => game.units.get(m.id)).filter(Boolean);
  return {
    base: game.stats.map((s, i) => avg(us.map(u => u.b[i]))),
    grow: game.growths.map((s, i) => avg(us.map(u => u.g[i]))),
  };
}

export const total = xs => xs.reduce((a, b) => a + (typeof b === "number" ? b : 0), 0);

// Pairs of team members who can support each other.
export function teamSupports(game, members) {
  const ids = members.map(m => m.id);
  const pairs = [];
  for (let i = 0; i < ids.length; i++) {
    const u = game.units.get(ids[i]);
    for (let j = i + 1; j < ids.length; j++) {
      const v = game.units.get(ids[j]);
      if (!u || !v) continue;
      if ((u.sup || []).includes(v.id) || (v.sup || []).includes(u.id)) pairs.push([u.id, v.id]);
    }
  }
  return pairs;
}

// Routes in one split exclude each other (Thracia's 16A or 16B); separate splits
// combine (Binding Blade: 11B, then the Ilia route). Games with one split have no split field.
const splitOf = (game, i) => game.routes[i]?.split ?? 0;

// Routes still open to the whole team. null when the game has no routes.
export function sharedRoutes(game, members) {
  if (!game.routes.length || game.routesSoft) return null;
  let ok = game.routes.map((_, i) => i);
  for (const m of members) {
    const u = game.units.get(m.id);
    if (!u?.routes) continue;
    const limited = new Set(u.routes.map(i => splitOf(game, i)));
    ok = ok.filter(i => !limited.has(splitOf(game, i)) || u.routes.includes(i));
  }
  return ok;
}

// True when some split has no route left: these units are never together.
export function routesClash(game, open) {
  if (!open) return false;
  const splits = new Set(game.routes.map((_, i) => splitOf(game, i)));
  return [...splits].some(s => !open.some(i => splitOf(game, i) === s));
}

// Whether a unit can be on the routes picked in the filter: in each split where
// something is picked and the unit is limited, it needs one of the picked routes.
export function onPickedRoutes(game, unit, picked) {
  if (!picked.size || !unit.routes) return true;
  for (const s of new Set([...picked].map(i => splitOf(game, i)))) {
    const mine = unit.routes.filter(i => splitOf(game, i) === s);
    if (mine.length && !mine.some(i => picked.has(i))) return false;
  }
  return true;
}

// "Chapter 11" style short label from a join note.
export function joinShort(text) {
  const t = text || "";
  let m = t.match(/Part\s+(I{1,3}|IV|V|One|Two)\b[^,]*?Chapter\s+(\d+)/);
  if (m) return `Part ${m[1]} Ch. ${m[2]}`;
  m = t.match(/\b(Prologue(?:\s+[IVX]+)?|Chapter\s+\d+[A-Za-z]?|Paralogue\s+\d+|Act\s+\d|Episode\s+[IVX\d]+|Final Chapter|Endgame)\b/);
  if (m) return m[1].replace(/^Chapter\s+/, "Ch. ");
  return "";
}

// ---- share links ------------------------------------------------------------
// Format: game/unit~item.item+unit
export function encodeTeam(game, team) {
  return game.key + "/" + team.map(m =>
    [m.id, (m.items || []).join(".")].filter((x, i) => i === 0 || x).join("~")).join("+");
}

export function decodeTeam(game, text) {
  const out = [];
  for (const part of String(text || "").split("+")) {
    if (!part) continue;
    const [id, items = ""] = part.split("~");
    if (!game.units.has(id) || out.some(m => m.id === id)) continue;
    out.push({ id, items: items.split(".").filter(i => game.items.has(i)).slice(0, 5) });
    if (out.length >= game.max) break;
  }
  return out;
}

export function fitTeam(game, members) {
  return (members || []).filter(m => game.units.has(m.id))
    .map(m => ({ id: m.id, items: (m.items || []).filter(i => game.items.has(i)).slice(0, 5) }))
    .slice(0, game.max);
}

// Items a unit can carry: weapons of types it can use. Personal weapons ("only") are
// for their owners, and come first.
export function usableItems(game, unit) {
  const types = Object.keys(weaponsOf(unit));
  const list = [...game.items.values()].filter(it =>
    (!it.only || it.only.includes(unit.id)) && types.some(w => fits(game, w, it.type)));
  return [...list.filter(it => it.only), ...list.filter(it => !it.only)];
}
