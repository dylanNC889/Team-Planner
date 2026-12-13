// Unit tests for js/logic.js against the real data files.
// Run: node tests/test_logic.mjs   (from the project folder)
import { readFileSync } from "node:fs";
import * as L from "../pokemon/js/logic.js";

const core = JSON.parse(readFileSync("pokemon/data/core.json", "utf8"));
const game = key => L.makeGame(core, JSON.parse(readFileSync(`pokemon/data/games/${key}.json`, "utf8")));
const T = slug => core.types.find(t => t.slug === slug).id;
const P = (g, slug) => [...g.pokemon.values()].find(p => p.slug === slug);
const A = slug => Number(Object.entries(core.abilities).find(([, a]) => a.slug === slug)[0]);
const M = slug => Number(Object.entries(core.moves).find(([, m]) => m.slug === slug)[0]);
const mem = (g, slug, ability = null, moves = [], tera = null) =>
  ({ id: P(g, slug).id, ability: ability ? A(ability) : null, moves: moves.map(M), tera: tera ? T(tera) : null });

let passed = 0, failed = 0;
function eq(name, got, want) {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (ok) passed++; else { failed++; console.log(`FAIL ${name}: got ${JSON.stringify(got)}, want ${JSON.stringify(want)}`); }
}

const sv = game("sv"), rb = game("rb"), dp = game("dp"), bw = game("bw"), nat = game("national");

// Type charts by generation.
eq("gen1 ghost vs psychic", L.typeEffect(rb, T("ghost"), [T("psychic")]), 0);
eq("gen9 ghost vs psychic", L.typeEffect(sv, T("ghost"), [T("psychic")]), 2);
eq("gen1 has 15 types", rb.types.length, 15);
eq("gen9 has 18 types", sv.types.length, 18);
eq("gen4 steel resists dark", L.typeEffect(dp, T("dark"), [T("steel")]), 0.5);
eq("gen9 steel takes neutral dark", L.typeEffect(sv, T("dark"), [T("steel")]), 1);

// Old types, stats and moves.
eq("Clefairy is Normal in Gen 1", P(rb, "clefairy").types, [T("normal")]);
eq("Clefairy is Fairy in SV", P(sv, "clefairy").types, [T("fairy")]);
eq("Gen 1 Special stat", P(rb, "mewtwo").stats.slice(3, 5), [154, 154]);
eq("Bite is Normal in Gen 1", rb.moves.get(M("bite")).type, T("normal"));
eq("Bite is Dark in SV", sv.moves.get(M("bite")).type, T("dark"));
eq("Gen 1 Fire moves are special", rb.moves.get(M("fire-punch")).cls, 2);
eq("No abilities in Gen 1", P(rb, "gengar").abilities, []);
eq("Gengar has Levitate in Gen 4", P(dp, "gengar").abilities.map(id => core.abilities[id].slug), ["levitate"]);
eq("Gengar has Cursed Body in SV", P(sv, "gengar").abilities.map(id => core.abilities[id].slug), ["cursed-body"]);
eq("No hidden abilities in Gen 4", P(dp, "snorlax").hidden, null);

// Defence with types, abilities and Tera.
eq("Charizard 4x Rock", L.defend(sv, mem(sv, "charizard"), T("rock")), 4);
eq("Tera Steel Charizard takes ½ from Rock", L.defend(sv, mem(sv, "charizard", null, [], "steel"), T("rock")), 0.5);
eq("Tera Stellar keeps types", L.defend(sv, mem(sv, "charizard", null, [], "stellar"), T("rock")), 4);
eq("Levitate: Ground immune", L.defend(nat, mem(nat, "bronzong", "levitate"), T("ground")), 0);
eq("Heatproof Bronzong takes 1x Fire", L.defend(nat, mem(nat, "bronzong", "heatproof"), T("fire")), 1);
eq("Heavy Metal Bronzong takes 2x Ground", L.defend(nat, mem(nat, "bronzong", "heavy-metal"), T("ground")), 2);
eq("Thick Fat halves Fire", L.defend(nat, mem(nat, "snorlax", "thick-fat"), T("fire")), 0.5);
eq("Wonder Guard blocks Water", L.defend(nat, mem(nat, "shedinja", "wonder-guard"), T("water")), 0);
eq("Wonder Guard lets Fire through", L.defend(nat, mem(nat, "shedinja", "wonder-guard"), T("fire")), 2);
eq("Dry Skin: Water immune", L.defend(nat, mem(nat, "toxicroak", "dry-skin"), T("water")), 0);
eq("Dry Skin: Fire 1.25x", L.defend(nat, mem(nat, "toxicroak", "dry-skin"), T("fire")), 1.25);
eq("Storm Drain gives no immunity in Gen 4", L.defend(dp, mem(dp, "gastrodon", "storm-drain"), T("water")), 1);
eq("Storm Drain gives immunity in Gen 5", L.defend(bw, mem(bw, "gastrodon", "storm-drain"), T("water")), 0);
eq("Delta Stream: Ice 2x not 4x", L.defend(nat, mem(nat, "rayquaza-mega", "delta-stream"), T("ice")), 2);
eq("Delta Stream: Rock neutral", L.defend(nat, mem(nat, "rayquaza-mega", "delta-stream"), T("rock")), 1);
eq("Abilities ignored when the game has none",
  L.defend(game("pla"), { id: P(game("pla"), "bronzong").id, ability: A("levitate"), moves: [], tera: null }, T("ground")), 2);

// Coverage: moves, abilities, STAB fallback.
eq("Scrappy Normal move hits Ghost",
  L.attack(nat, mem(nat, "kangaskhan", "scrappy"), nat.moves.get(M("tackle")), [T("ghost")]), 1);
eq("Without Scrappy Normal misses Ghost",
  L.attack(nat, mem(nat, "kangaskhan", "early-bird"), nat.moves.get(M("tackle")), [T("ghost")]), 0);
eq("Pixilate Hyper Voice is Fairy",
  L.attack(nat, mem(nat, "sylveon", "pixilate"), nat.moves.get(M("hyper-voice")), [T("dragon")]), 2);
eq("Tera Blast takes the Tera type",
  L.moveType(sv, mem(sv, "charizard", null, ["tera-blast"], "ground"), sv.moves.get(M("tera-blast"))), T("ground"));
const covStab = L.teamCoverage(sv, [mem(sv, "charizard")]);
eq("STAB fallback: Charizard hits Grass 2x",
  covStab.find(r => r.type.slug === "grass").cells[0].mult, 2);
eq("STAB fallback is marked", covStab.find(r => r.type.slug === "grass").cells[0].stab, true);
const covMoves = L.teamCoverage(sv, [mem(sv, "charizard", null, ["earthquake"])]);
eq("Chosen moves replace STAB: Earthquake vs Fire",
  covMoves.find(r => r.type.slug === "fire").cells[0].mult, 2);
eq("Chosen moves replace STAB: Earthquake vs Grass",
  covMoves.find(r => r.type.slug === "grass").cells[0].mult, 0.5);
eq("Status moves don't count",
  L.attackers(sv, mem(sv, "charizard", null, ["roost"]))[0].stab, true);
eq("Fixed-damage moves don't count", L.isDamaging(sv.moves.get(M("seismic-toss"))), false);

// Team tables and summaries.
const team = [mem(sv, "charizard"), mem(sv, "volcarona"), mem(sv, "talonflame")];
const def = L.teamDefense(sv, team);
eq("Rock hits all three", def.find(r => r.type.slug === "rock").weak, 3);
eq("Rock is a threat", L.summarize(sv, team).threats.map(t => t.slug).includes("rock"), true);
eq("Stats roles", L.teamStats(nat, [mem(nat, "machamp"), mem(nat, "alakazam")]).rows.map(r => r.role), ["Physical", "Special"]);

// Share links.
const t1 = [mem(sv, "charizard", "solar-power", ["flamethrower", "air-slash"], "fire"), mem(sv, "bronzong", "levitate")];
const text = L.encodeTeam(sv, t1);
eq("encode", text, "sv/charizard~solar-power~flamethrower.air-slash~fire+bronzong~levitate");
eq("decode round trip", L.decodeTeam(sv, text.split("/")[1]), t1);
eq("decode skips unknown Pokémon and moves",
  L.decodeTeam(sv, "notapokemon+charizard~blaze~flamethrower.notamove").map(m => m.moves.length), [1]);
eq("decode caps at 6", L.decodeTeam(sv, Array(8).fill("pikachu").join("+")).length, 6);

// Moving a team between games.
const fitted = L.fitTeam(game("pla"), [mem(sv, "charizard"), mem(sv, "bronzong", "levitate", ["earthquake"])]);
eq("fitTeam drops Pokémon not in the game", fitted.map(m => m.id), [P(sv, "bronzong").id]);
eq("fitTeam clears abilities in a game without them", fitted[0].ability, null);
eq("fitTeam drops Tera outside SV", L.fitTeam(dp, [mem(sv, "gengar", null, [], "fire")])[0].tera, null);

// Versions and exclusives.
const swsh = game("swsh"), xy = game("xy"), yellow = game("yellow");
eq("SV versions", sv.versions.map(v => v.name), ["Scarlet", "Violet"]);
eq("Koraidon is Scarlet only", P(sv, "koraidon").ver, [0]);
eq("Iron Bundle is Violet only", P(sv, "iron-bundle").ver, [1]);
eq("Pikachu is in both", P(sv, "pikachu").ver, null);
eq("Hisuian Zorua is transfer only in SV", P(sv, "zorua-hisui").ver, []);
eq("Mega Charizard X is X only", P(xy, "charizard-mega-x").ver, [0]);
eq("Shellos counts as catchable (East Sea) in SwSh", P(swsh, "shellos").ver, null);
eq("Ekans is trade only in Yellow", P(yellow, "ekans").ver, []);
eq("Persian is Let's Go Eevee only", P(game("lgpe"), "persian").ver, [1]);
eq("No versions for National Dex", nat.versions, []);
eq("Black 2 named", game("b2w2").versions.map(v => v.name), ["Black 2", "White 2"]);
const pick = (...v) => new Set(v);
eq("nothing picked shows all", [P(sv, "koraidon"), P(sv, "zorua-hisui")].map(p => L.inVersions(p, pick())), [true, true]);
eq("Scarlet picked", ["koraidon", "iron-bundle", "pikachu", "zorua-hisui"].map(s => L.inVersions(P(sv, s), pick(0))),
  [true, false, true, false]);
eq("trade picked", ["koraidon", "pikachu", "zorua-hisui"].map(s => L.inVersions(P(sv, s), pick("trade"))),
  [false, false, true]);
eq("Violet + trade", ["koraidon", "iron-bundle", "zorua-hisui"].map(s => L.inVersions(P(sv, s), pick(1, "trade"))),
  [false, true, true]);

// Every game builds and has sensible data.
for (const g of core.games) {
  const gm = game(g.key);
  const bad = [...gm.pokemon.values()].filter(p => !p.types.length || p.stats.some(s => !s));
  eq(`${g.key}: every Pokémon has types and stats`, bad.map(p => p.slug), []);
  eq(`${g.key}: has Pokémon`, gm.pokemon.size > 100, true);
}

console.log(failed ? `${failed} failed, ${passed} passed` : `all passed (${passed})`);
process.exit(failed ? 1 : 0);
