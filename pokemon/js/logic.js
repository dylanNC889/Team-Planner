// Team maths: type matchups, abilities, move coverage, stats and share links.
// Pure functions with no DOM, so tests can run them in Node.

// Abilities that change how much damage a Pokémon takes from a type.
// gen: the first generation where the effect applies.
const IMMUNE = {
  "levitate": ["ground"], "earth-eater": ["ground"],
  "flash-fire": ["fire"], "well-baked-body": ["fire"],
  "water-absorb": ["water"], "dry-skin": ["water"],
  "storm-drain": ["water", 5], "volt-absorb": ["electric"],
  "lightning-rod": ["electric", 5], "motor-drive": ["electric"],
  "sap-sipper": ["grass"],
};
const SCALE = {
  "thick-fat": { fire: 0.5, ice: 0.5 }, "heatproof": { fire: 0.5 },
  "water-bubble": { fire: 0.5 }, "purifying-salt": { ghost: 0.5 },
  "fluffy": { fire: 2 }, "dry-skin": { fire: 1.25 },
};
const SOFTEN_SUPER = new Set(["filter", "solid-rock", "prism-armor"]);
// Abilities that change the type of the Pokémon's Normal moves.
const ATE = { refrigerate: "ice", pixilate: "fairy", aerilate: "flying",
  galvanize: "electric" };
// Damaging moves whose damage ignores type matchups (apart from
// immunities), so they don't count as coverage.
const FIXED_DAMAGE = new Set(["seismic-toss", "night-shade", "dragon-rage",
  "sonic-boom", "super-fang", "endeavor", "psywave", "counter", "mirror-coat",
  "metal-burst", "final-gambit", "bide", "ruination", "natures-madness",
  "guardian-of-alola", "fissure", "sheer-cold", "horn-drill", "guillotine",
  "comeuppance"]);
export const ABILITY_NOTES = { IMMUNE, SCALE, SOFTEN_SUPER, ATE };

export const STAT_NAMES = ["HP", "Atk", "Def", "SpA", "SpD", "Spe"];

// Combine the core data with one game's file into what the page uses.
export function makeGame(core, file) {
  const meta = core.games.find(g => g.key === file.key);
  const chart = core.charts[String(meta.gen)];
  const typeById = new Map(core.types.map(t => [t.id, t]));
  const typeBySlug = new Map(core.types.map(t => [t.slug, t]));
  const index = new Map(chart.types.map((id, i) => [id, i]));
  const pokemon = new Map();
  file.dex.forEach((id, order) => {
    const base = core.pokemon[id];
    const fix = file.fix[id] || {};
    const abilities = meta.abilities ? (fix.a || base.abilities) : [null, null, null];
    pokemon.set(id, {
      id, order, slug: base.slug, name: base.name, form: base.form,
      species: base.species, gen: base.gen, flags: base.flags,
      types: fix.t || base.types,
      abilities: abilities.filter(a => a != null),
      hidden: abilities[2] ?? null,
      stats: fix.s || base.stats,
      regional: order < file.regional,
      learn: file.learn[id] || [],
      // Indexes into versions it can be caught in; null = every version,
      // [] = only by trading from another game or transferring.
      ver: file.avail?.[id] ?? null,
    });
  });
  const moves = new Map();
  for (const [id, [type, power, cls]] of Object.entries(file.moves)) {
    const m = core.moves[id];
    if (!m) continue;
    moves.set(Number(id), { id: Number(id), slug: m.slug, name: m.name,
      type, power, cls, acc: m.acc });
  }
  const abilities = new Map(Object.entries(core.abilities)
    .map(([id, a]) => [Number(id), { id: Number(id), ...a }]));
  return { meta, chart, typeById, typeBySlug, index, pokemon, moves,
    abilities, types: chart.types.map(id => typeById.get(id)),
    versions: file.versions || [] };
}

// Multiplier of one attacking type against a list of defending types.
export function typeEffect(game, atk, defs) {
  const i = game.index.get(atk);
  if (i == null) return 1;
  let m = 1;
  for (const d of defs) {
    const j = game.index.get(d);
    if (j != null) m *= game.chart.eff[i][j] / 100;
  }
  return m;
}

function slugOf(game, typeId) { return game.typeById.get(typeId)?.slug; }

// A team member: { id, ability, moves: [moveIds], tera }.
export function memberTypes(game, member) {
  const p = game.pokemon.get(member.id);
  if (!p) return [];
  const tera = game.meta.tera && member.tera ? game.typeById.get(member.tera) : null;
  if (tera && tera.slug !== "stellar") return [tera.id];
  return p.types;
}

export function abilitySlug(game, member) {
  if (!game.meta.abilities || member.ability == null) return null;
  return game.abilities.get(member.ability)?.slug || null;
}

// How much damage a member takes from an attacking type, with abilities.
export function defend(game, member, atk) {
  const types = memberTypes(game, member);
  let m = typeEffect(game, atk, types);
  const ab = abilitySlug(game, member);
  const atkSlug = slugOf(game, atk);
  if (ab) {
    const imm = IMMUNE[ab];
    if (imm && imm[0] === atkSlug && game.meta.gen >= (imm[1] || 3)) return 0;
    if (ab === "wonder-guard" && m <= 1) return 0;
    if (SCALE[ab]?.[atkSlug]) m *= SCALE[ab][atkSlug];
    if (SOFTEN_SUPER.has(ab) && m > 1) m *= 0.75;
    if (ab === "delta-stream") {
      const flying = game.typeBySlug.get("flying")?.id;
      if (types.includes(flying) && typeEffect(game, atk, [flying]) > 1) m /= 2;
    }
  }
  return m;
}

// The type a move has when this member uses it.
export function moveType(game, member, move) {
  const p = game.pokemon.get(member.id);
  const ab = abilitySlug(game, member);
  const normal = game.typeBySlug.get("normal").id;
  let t = move.type;
  if (move.slug === "tera-blast" && game.meta.tera && member.tera) {
    const tera = game.typeById.get(member.tera);
    if (tera && tera.slug !== "stellar") t = tera.id;
  }
  if (move.slug === "revelation-dance") t = memberTypes(game, member)[0];
  if ((move.slug === "raging-bull" || move.slug === "ivy-cudgel") && p.types.length > 1)
    t = p.types[1];
  if (ab === "normalize") t = normal;
  else if (ATE[ab] && t === normal) t = game.typeBySlug.get(ATE[ab]).id;
  return t;
}

export function isDamaging(move) {
  return move.cls > 0 && !FIXED_DAMAGE.has(move.slug);
}

// Multiplier of a member's move against a list of defending types.
export function attack(game, member, move, defs) {
  const t = moveType(game, member, move);
  const ab = abilitySlug(game, member);
  let m;
  if (ab === "scrappy" || ab === "minds-eye") {
    const ghost = game.typeBySlug.get("ghost")?.id;
    const tSlug = slugOf(game, t);
    const rest = (tSlug === "normal" || tSlug === "fighting")
      ? defs.filter(d => d !== ghost) : defs;
    m = typeEffect(game, t, rest);
  } else {
    m = typeEffect(game, t, defs);
  }
  if (ab === "tinted-lens" && m > 0 && m < 1) m *= 2;
  return m;
}

// What a member threatens: its damaging moves, or its own types (STAB)
// when no damaging move is chosen. Each entry: { type, label, move }.
export function attackers(game, member) {
  const chosen = (member.moves || []).map(id => game.moves.get(id))
    .filter(m => m && isDamaging(m));
  if (chosen.length) return chosen.map(m => ({ move: m, label: m.name }));
  const p = game.pokemon.get(member.id);
  const own = new Set(p ? p.types : []);
  if (game.meta.tera && member.tera) {
    const tera = game.typeById.get(member.tera);
    if (tera && tera.slug !== "stellar") own.add(tera.id);
  }
  return [...own].map(t => ({
    move: { id: 0, slug: "", name: game.typeById.get(t).name, type: t, cls: 1 },
    label: game.typeById.get(t).name + " (STAB)", stab: true }));
}

// Defence table: for each attacking type, each member's multiplier.
export function teamDefense(game, team) {
  return game.types.map(t => {
    const cells = team.map(m => defend(game, m, t.id));
    return {
      type: t, cells,
      weak: cells.filter(x => x > 1).length,
      resist: cells.filter(x => x > 0 && x < 1).length,
      immune: cells.filter(x => x === 0).length,
    };
  });
}

// Coverage table: for each defending type, each member's best hit.
export function teamCoverage(game, team) {
  const lists = team.map(m => attackers(game, m));
  return game.types.map(t => {
    const cells = team.map((m, i) => {
      let best = null;
      for (const a of lists[i]) {
        const x = attack(game, m, a.move, [t.id]);
        if (!best || x > best.mult) best = { mult: x, label: a.label, stab: !!a.stab };
      }
      return best || { mult: null, label: "" };
    });
    return { type: t, cells,
      superCount: cells.filter(c => c.mult > 1).length,
      best: Math.max(0, ...cells.map(c => c.mult ?? 0)) };
  });
}

// Short summaries for the analysis panel.
export function summarize(game, team) {
  const def = teamDefense(game, team);
  const cov = teamCoverage(game, team);
  return {
    // Types that hit half the team or more, or where weaknesses outnumber
    // resistances with nothing that resists.
    threats: def.filter(r => r.weak >= Math.max(2, Math.ceil(team.length / 2)) ||
      (r.weak >= 2 && r.resist + r.immune === 0)).map(r => r.type),
    uncovered: team.length ? cov.filter(r => r.best <= 1).map(r => r.type) : [],
  };
}

// Stats table and team summary.
export function teamStats(game, team) {
  const rows = team.map(m => {
    const p = game.pokemon.get(m.id);
    const s = p.stats;
    const total = s.reduce((a, b) => a + b, 0);
    const role = s[1] >= s[3] * 1.15 ? "Physical" : s[3] >= s[1] * 1.15 ? "Special" : "Mixed";
    return { member: m, pokemon: p, stats: s, total, role };
  });
  const avg = STAT_NAMES.map((_, i) =>
    rows.length ? Math.round(rows.reduce((a, r) => a + r.stats[i], 0) / rows.length) : 0);
  const avgTotal = rows.length ? Math.round(rows.reduce((a, r) => a + r.total, 0) / rows.length) : 0;
  const count = role => rows.filter(r => r.role === role).length;
  const sorted = [...rows].sort((a, b) => b.stats[5] - a.stats[5]);
  return { rows, avg, avgTotal,
    physical: count("Physical"), special: count("Special"), mixed: count("Mixed"),
    fastest: sorted[0] || null, slowest: sorted[sorted.length - 1] || null };
}

// ---- share links ---------------------------------------------------------
// #<game>/<pokemon>~<ability>~<move>.<move>~<tera>+<next member>...

export function encodeTeam(game, team) {
  const parts = team.map(m => {
    const p = game.pokemon.get(m.id);
    const ab = m.ability != null ? game.abilities.get(m.ability)?.slug || "" : "";
    const mv = (m.moves || []).map(id => game.moves.get(id)?.slug).filter(Boolean).join(".");
    const tera = m.tera ? game.typeById.get(m.tera)?.slug || "" : "";
    return [p.slug, ab, mv, tera].join("~").replace(/~+$/, "");
  });
  return game.meta.key + (parts.length ? "/" + parts.join("+") : "");
}

export function decodeTeam(game, text) {
  const bySlug = new Map([...game.pokemon.values()].map(p => [p.slug, p]));
  const abBySlug = new Map([...game.abilities.values()].map(a => [a.slug, a]));
  const mvBySlug = new Map([...game.moves.values()].map(m => [m.slug, m]));
  const team = [];
  for (const part of (text || "").split("+")) {
    if (!part) continue;
    const [ps, as = "", ms = "", ts = ""] = part.split("~");
    const p = bySlug.get(ps);
    if (!p || team.length >= 6) continue;
    const ab = abBySlug.get(as);
    const learn = new Set(p.learn);
    team.push({
      id: p.id,
      ability: ab && p.abilities.includes(ab.id) ? ab.id : defaultAbility(game, p),
      moves: ms.split(".").map(s => mvBySlug.get(s)).filter(m => m && learn.has(m.id))
        .map(m => m.id).slice(0, 4),
      tera: game.meta.tera ? game.typeBySlug.get(ts)?.id ?? null : null,
    });
  }
  return team;
}

export function defaultAbility(game, p) {
  return game.meta.abilities && p.abilities.length ? p.abilities[0] : null;
}

export function newMember(game, p) {
  return { id: p.id, ability: defaultAbility(game, p), moves: [], tera: null };
}

// Fit a saved team to a game: drop Pokémon, moves and abilities that
// aren't in it.
export function fitTeam(game, members) {
  const out = [];
  for (const m of members || []) {
    const p = game.pokemon.get(m.id);
    if (!p) continue;
    const learn = new Set(p.learn);
    out.push({
      id: p.id,
      ability: p.abilities.includes(m.ability) ? m.ability : defaultAbility(game, p),
      moves: (m.moves || []).filter(id => learn.has(id)).slice(0, 4),
      tera: game.meta.tera ? m.tera ?? null : null,
    });
  }
  return out.slice(0, 6);
}

export function multLabel(x) {
  if (x == null) return "";
  if (x === 0) return "0";
  if (x === 0.25) return "¼";
  if (x === 0.5) return "½";
  if (x === 1) return "1";
  if (Number.isInteger(x)) return x + "×";
  return (Math.round(x * 100) / 100) + "×";
}

// Version filter. picked holds version indexes and/or "trade" (Pokémon you
// can't catch in any version of this game). Nothing picked shows everything.
export function inVersions(p, picked) {
  if (!picked.size) return true;
  if (p.ver === null) return [...picked].some(v => v !== "trade");
  if (!p.ver.length) return picked.has("trade");
  return p.ver.some(i => picked.has(i));
}

