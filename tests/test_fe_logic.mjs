// Fire Emblem data and team maths. Run from the project folder: node tests/test_fe_logic.mjs
import { readFileSync } from "node:fs";
import * as L from "../fire-emblem/js/logic.js";

let passed = 0, failed = 0;
function ok(name, cond, extra = "") {
  if (cond) passed++; else { failed++; console.log(`FAIL ${name}${extra ? ": " + extra : ""}`); }
}
const load = key => L.makeGame(JSON.parse(readFileSync(`fire-emblem/data/${key}.json`, "utf8")));
const index = JSON.parse(readFileSync("fire-emblem/data/games.json", "utf8"));

// ---- every game's file ------------------------------------------------------------
ok("24 games", index.games.length === 24, index.games.length);
for (const g of index.games) {
  const game = load(g.key);
  const units = [...game.units.values()];
  ok(`${g.key}: has units`, units.length >= 7, units.length);
  ok(`${g.key}: count matches index`, units.length === g.units);
  ok(`${g.key}: ids unique and url-safe`, units.every(u => /^[a-z0-9-]+$/.test(u.id)) && new Set(units.map(u => u.id)).size === units.length);
  ok(`${g.key}: stat arrays line up`, units.every(u => u.b.length === game.stats.length && u.g.length === game.growths.length));
  ok(`${g.key}: supports point at real units`, units.every(u => (u.sup || []).every(id => game.units.has(id) && id !== u.id)));
  ok(`${g.key}: routes in range`, units.every(u => !u.routes || u.routes.every(r => r >= 0 && r < game.routes.length)));
  ok(`${g.key}: portraits are wiki URLs`, units.every(u => !u.img || u.img.startsWith("https://cdn.fireemblemwiki.org/")));
  ok(`${g.key}: group names are clean`, game.groups.every(x => x.name && !/px|File:|\{\{|\|/.test(x.name)), game.groups.map(x => x.name).join("; "));
  ok(`${g.key}: weapon names are clean`, [...game.items.values()].every(i => i.name && !/^File:|\[\[|\]\]/.test(i.name)));
}

// ---- The Blazing Blade, checked against the game ----------------------------------------
const fe7 = load("fe7");
const u7 = n => [...fe7.units.values()].find(u => u.name === n);
const lyn = u7("Lyn"), lowen = u7("Lowen"), florina = u7("Florina"), canas = u7("Canas"), serra = u7("Serra");
ok("fe7: Lyn's base HP 16, Str 4", lyn.b[fe7.stats.indexOf("HP")] === 16 && lyn.b[fe7.stats.indexOf("Str")] === 4);
ok("fe7: Lyn's HP growth 70", lyn.g[fe7.growths.indexOf("HP")] === 70);
ok("fe7: Str covers magic (no Mag column)", !fe7.stats.includes("Mag") && fe7.strmag);
ok("fe7: Canas has a Str value (his magic)", canas.b[fe7.stats.indexOf("Str")] === 10);
ok("fe7: Lowen is a Cavalier with swords and lances", lowen.cls === "Cavalier" && lowen.r.Sword && lowen.r.Lance);
ok("fe7: Lowen is cavalry", L.unitGroups(fe7, lowen).some(g => /Cavalry/.test(g.name)));
ok("fe7: Florina is a flier", L.unitGroups(fe7, florina).some(g => g.name === "Flying"));
ok("fe7: Lyn joins in the Prologue", L.joinShort(lyn.join) === "Prologue" && lyn.jk === 0);
ok("fe7: Lowen only on Eliwood's and Hector's tales", JSON.stringify(lowen.routes) === "[1,2]", JSON.stringify(lowen.routes));
ok("fe7: Lyn on every tale", !lyn.routes);
ok("fe7: Serra is a healer", L.isHealer(fe7, serra));
ok("fe7: Lyn and Florina can support", lyn.sup.includes(florina.id));
ok("fe7: has weapons list", fe7.items.size > 80 && fe7.items.has("iron-sword"));
ok("fe7: Iron Bow is a bow", fe7.items.get("iron-bow")?.type === "Bow", fe7.items.get("iron-bow")?.type);

const team = [{ id: lyn.id, items: [] }, { id: lowen.id, items: [] }, { id: florina.id, items: [] }];
const eff = L.teamEffective(fe7, team);
const flying = eff.find(e => e.group.name === "Flying");
ok("effective: no one with a bow means no answer to fliers", flying && flying.count === 0, JSON.stringify(flying?.who));
const wil = u7("Wil");
const eff2 = L.teamEffective(fe7, [...team, { id: wil.id, items: [] }]);
ok("effective: an archer counts against fliers", eff2.find(e => e.group.name === "Flying").who[3] === true);
const armored = eff.find(e => e.group.name === "Armored");
ok("effective: lance users count as able to use Heavy Spear", armored.who[1] === true && armored.who[2] === true);
const picked = L.teamEffective(fe7, [{ id: lowen.id, items: ["iron-sword"] }]);
ok("effective: picked items replace 'could use'", picked.find(e => e.group.name === "Armored").who[0] === false);
const picked2 = L.teamEffective(fe7, [{ id: lowen.id, items: ["iron-sword", "heavy-spear"] }]);
ok("effective: a picked Heavy Spear counts", picked2.find(e => e.group.name === "Armored").who[0] === true);

const th = L.teamThreats(fe7, team);
ok("threats: one flier in three isn't flagged", th.find(t => t.group.name === "Flying").threat === false);
const fliers = [...fe7.units.values()].filter(u => L.unitGroups(fe7, u).some(g => g.name === "Flying")).slice(0, 3);
const th2 = L.teamThreats(fe7, fliers.map(u => ({ id: u.id, items: [] })));
ok("threats: three fliers are flagged", th2.find(t => t.group.name === "Flying").threat === true);

const w = L.teamWeapons(fe7, team);
ok("weapons: Lyn's sword rank shown", w.find(r => r.type === "Sword").ranks[0] === "D");
ok("roles: no healer, staves missing not listed", L.teamRoles(fe7, team).healers.length === 0 &&
  !L.teamRoles(fe7, team).missing.includes("Staff"));
ok("supports: Lyn–Florina pair found", L.teamSupports(fe7, team).some(p => p.includes(lyn.id) && p.includes(florina.id)));
ok("routes: Lyn + Lowen share Eliwood's and Hector's tales", JSON.stringify(L.sharedRoutes(fe7, team)) === "[1,2]");
const lynOnly = [...fe7.units.values()].find(u => u.routes && u.routes.length === 1 && u.routes[0] === 0);
if (lynOnly) ok("routes: Lyn's-tale-only unit + Lowen share nothing", L.sharedRoutes(fe7, [{ id: lynOnly.id }, { id: lowen.id }]).length === 0);
const st = L.teamStats(fe7, team);
ok("stats: team average HP", st.base[0] === Math.round((16 + 23 + florina.b[0]) / 3 * 10) / 10);

// ---- links ---------------------------------------------------------------------
const link = L.encodeTeam(fe7, [{ id: lyn.id, items: ["mani-katti", "iron-sword"] }, { id: lowen.id, items: [] }]);
ok("link format", link === `fe7/${lyn.id}~mani-katti.iron-sword+${lowen.id}`, link);
const back = L.decodeTeam(fe7, link.split("/")[1]);
ok("link round trip", back.length === 2 && back[0].items.join() === "mani-katti,iron-sword" && back[1].items.length === 0);
ok("link drops unknown units and items", L.decodeTeam(fe7, `nobody+${lyn.id}~fake-item`).length === 1 &&
  L.decodeTeam(fe7, `nobody+${lyn.id}~fake-item`)[0].items.length === 0);
ok("link drops repeats", L.decodeTeam(fe7, `${lyn.id}+${lyn.id}`).length === 1);
ok("team limited to deployment", L.fitTeam(fe7, [...fe7.units.values()].map(u => ({ id: u.id }))).length === fe7.max);

// ---- other games ----------------------------------------------------------------
const fe14 = load("fe14");
const takumi = [...fe14.units.values()].find(u => u.name === "Takumi");
ok("fe14: Takumi is Birthright and Revelation only", JSON.stringify(takumi.routes) === "[0,2]", JSON.stringify(takumi.routes));
const effie = [...fe14.units.values()].find(u => u.name === "Effie");
ok("fe14: Effie is Conquest and Revelation", JSON.stringify(effie.routes) === "[1,2]", JSON.stringify(effie.routes));
ok("fe14: route names", fe14.routes.map(r => r.name).join() === "Birthright,Conquest,Revelation");

const fe8 = load("fe8");
const eirika = [...fe8.units.values()].find(u => u.name === "Eirika");
ok("fe8: Eirika on both routes", !eirika.routes, JSON.stringify(eirika.routes));

const fe16 = load("fe16");
ok("fe16: starting houses", fe16.routeLabel === "Starting house" && fe16.routes.length === 3 && fe16.routesSoft);
const dimitri = [...fe16.units.values()].find(u => u.name === "Dimitri");
ok("fe16: Dimitri in the Blue Lions", JSON.stringify(dimitri.routes) === "[1]", JSON.stringify(dimitri.routes));
const bernadetta = [...fe16.units.values()].find(u => u.name === "Bernadetta");
ok("fe16: students from different houses can still team up", L.sharedRoutes(fe16, [{ id: dimitri.id }, { id: bernadetta.id }]) === null);
ok("fe16: Ashen Wolves are bonus units", [...fe16.units.values()].find(u => u.name === "Yuri")?.extra === true);
const fe12 = load("fe12");
ok("fe12: Merric isn't a bonus unit", ![...fe12.units.values()].find(u => u.name === "Merric").extra);
const gunter = [...fe14.units.values()].find(u => u.name === "Gunter");
ok("fe14: Gunter is Conquest and Revelation", JSON.stringify(gunter.routes) === "[1,2]", JSON.stringify(gunter.routes));
ok("fe7: Lyn on every tale (Eliwood/Hector tab)", !u7("Lyn").routes);
ok("fe7: Karla in Hector's tale only", JSON.stringify(u7("Karla").routes) === "[2]");
ok("fe14: Hinoka's yumi count against fliers", (() => {
  const yumi = [...fe14.items.values()].find(i => i.kind === "Yumi");
  return yumi && yumi.type === "Bow";
})());
ok("fe16: Authority is a skill, not a weapon", !fe16.weapons.includes("Authority") && fe16.other.includes("Authority"));

const feh = load("feh");
ok("feh: team of 4", feh.max === 4);
const fehUnits = [...feh.units.values()];
ok("feh: most heroes have pictures", fehUnits.filter(u => u.img).length > fehUnits.length * 0.9,
  `${fehUnits.filter(u => u.img).length} of ${fehUnits.length}`);
ok("feh: weapon types tidy", feh.weapons.every(w => w[0] === w[0].toUpperCase()) && feh.weapons.length <= 30, feh.weapons.join());
const armor = fehUnits.find(u => u.move === "Armored");
ok("feh: armoured heroes are in the Armored group", armor && L.unitGroups(feh, armor).some(g => /Armored/.test(g.name)));
const tomeUser = fehUnits.find(u => u.r["Blue tome"]);
ok("feh: blue tome users are in the Tome group", L.unitGroups(feh, tomeUser).some(g => g.name === "Tome"));
ok("feh: groups list their effective weapons", feh.groups.find(g => g.name === "Armored").weapons.includes("Armorslayer"));

const fe17 = load("fe17");
ok("fe17: has a weapons list", fe17.items.size > 50, fe17.items.size);
ok("fe17: Iron Sword is a sword", fe17.items.get("iron-sword")?.type === "Sword", fe17.items.get("iron-sword")?.type);

// ---- checks from the data review ---------------------------------------------------
const unit = (game, name) => [...game.units.values()].find(u => u.name === name);
const groupsOf = (game, name) => L.unitGroups(game, unit(game, name)).map(g => g.name);
ok("fe16: ranks keep their plus", unit(fe16, "Edelgard").r.Sword === "E+");
ok("fe16: Flayn and Seteth have no starting house", !unit(fe16, "Flayn").routes && !unit(fe16, "Seteth").routes);
const fe9 = load("fe9"), fe10 = load("fe10"), fe13 = load("fe13"), fe15 = load("fe15"), fe4 = load("fe4"), fe5 = load("fe5"), fe6 = load("fe6"), fe3 = load("fe3");
ok("fe9: laguz have unit types", groupsOf(fe9, "Lethe").includes("Beast") && groupsOf(fe9, "Reyson").includes("Flying"));
ok("fe10: Falconknight is a flier", groupsOf(fe10, "Marcia").includes("Flying"));
ok("fe10: Zelgius and Black Knight not both listed", !(unit(fe10, "Zelgius") && unit(fe10, "Black Knight")));
ok("fe14: Corrin is a dragon", groupsOf(fe14, "Corrin").includes("Dragons"));
ok("fe14: sword wielders group has members", [...fe14.units.values()].some(u => L.unitGroups(fe14, u).some(g => g.name === "Sword wielders")));
ok("fe14: children use their Fates names", !!unit(fe14, "Odin") && !!unit(fe14, "Laslow") && !!unit(fe14, "Selena") && !unit(fe14, "Owain"));
ok("fe14: Rinkah is Birthright and Revelation", JSON.stringify(unit(fe14, "Rinkah").routes) === "[0,2]");
ok("fe14: Kaze on every path", !unit(fe14, "Kaze").routes);
ok("fe14: Elise is Conquest and Revelation", JSON.stringify(unit(fe14, "Elise").routes) === "[1,2]");
ok("fe14: Hinoka is Birthright and Revelation", JSON.stringify(unit(fe14, "Hinoka").routes) === "[0,2]");
ok("fe13: Tiki's Paralogue stats, not SpotPass", unit(fe13, "Tiki").lv === 20 && !unit(fe13, "Tiki").extra);
ok("fe13: Chrom's supports from the subpage", unit(fe13, "Chrom").sup?.includes(unit(fe13, "Lissa").id));
ok("fe7: Farina in Hector's tale only", JSON.stringify(u7("Farina").routes) === "[2]");
ok("fe7: Merlinus not in Lyn's tale", JSON.stringify(u7("Merlinus").routes) === "[1,2]");
ok("fe6: Marcus has no Blazing Blade supports", !unit(fe6, "Marcus").sup.includes("eliwood"));
ok("fe3: Marth supports Caeda", unit(fe3, "Marth").sup?.includes(unit(fe3, "Caeda").id));
ok("fe5: Dagdar supports Marty", unit(fe5, "Dagdar").sup?.includes(unit(fe5, "Marty").id));
ok("fe5: Eyvel under her own name", !!unit(fe5, "Eyvel"));
ok("fe4: children's partial growths left blank", unit(fe4, "Lana").g.every(v => v == null));
ok("fe4: Chulainn isn't a bonus unit", !unit(fe4, "Chulainn").extra);
ok("fe4: Altena is a flier", groupsOf(fe4, "Altena").includes("Flying"));
ok("fe15: one attack stat", fe15.strmag && !fe15.stats.includes("Mag") && unit(fe15, "Celica").b[1] != null);
ok("fe15: Zeke under his own name", !!unit(fe15, "Zeke"));
ok("fe15: Cipher units are bonus units", unit(fe15, "Emma")?.extra === true);
const fe17b = load("fe17");
ok("fe17: Noble is cavalry only for Alfred", groupsOf(fe17b, "Alfred").includes("Cavalry") && !groupsOf(fe17b, "Céline").includes("Cavalry"));
ok("fewa: Tiki uses a stone", load("fewa").units.get("tiki")?.r.Stone === "E");
const fewa2 = load("fewa2");
ok("fewa2: Shamir has stats", unit(fewa2, "Shamir").lv === 6 && unit(fewa2, "Shamir").b[0] > 0);
ok("fewa2: join notes have no template code", [...fewa2.units.values()].every(u => !/\{\{/.test(u.join)));
const fesh = load("fesh");
ok("fesh: no bogus Mag column", !fesh.stats.includes("Mag"));
ok("fesh: healers found", [...fesh.units.values()].some(u => L.isHealer(fesh, u)));
ok("feh: no duplicate variants", ![...feh.units.keys()].some(id => /-2$/.test(id)));
ok("feh: shields aren't effective weapons", !feh.groups.find(g => g.name === "Armored").weapons.includes("Svalinn Shield"));
ok("tms: only the seven playable characters", load("tms").units.size === 7);
ok("fe18: stats from /Stats pages", [...load("fe18").units.values()].filter(u => !u.nostats).length >= 30);
ok("every game: no template code in join notes", index.games.every(g => [...load(g.key).units.values()].every(u => !/\{\{|\}\}/.test(u.join))));
const eff9 = L.teamEffective(fe9, [{ id: unit(fe9, "Soren").id, items: [] }]);
ok("fe9: wind magic counts against fliers", eff9.find(e => e.group.name === "Flying")?.who[0] === true);
const emblem = L.teamEffective(fe7, [{ id: u7("Wil").id, items: ["emblem-bow"] }]);
if (fe7.items.has("emblem-bow")) ok("fe7: the Emblem Bow isn't effective against fliers", emblem.find(e => e.group.name === "Flying").who[0] === false);

// ---- branching chapters and Fates children -----------------------------------------
const fe6b = load("fe6"), fe5b = load("fe5");
const id6 = n => unit(fe6b, n).id;
ok("fe6: two splits", fe6b.routes.length === 4 && fe6b.routes[0].split === 0 && fe6b.routes[3].split === 1);
ok("fe6: Echidna on the A branch, Juno on the Ilia route", JSON.stringify(unit(fe6b, "Echidna").routes) === "[0]" &&
  JSON.stringify(unit(fe6b, "Juno").routes) === "[2]");
ok("fe6: Geese and Klein on both branches", !unit(fe6b, "Geese").routes && !unit(fe6b, "Klein").routes);
const bartreJuno = L.sharedRoutes(fe6b, [{ id: id6("Bartre") }, { id: id6("Juno") }]);
ok("fe6: different splits combine (11B, then Ilia)", !L.routesClash(fe6b, bartreJuno) && JSON.stringify(bartreJuno) === "[1,2]");
ok("fe6: same split clashes (Echidna 11A, Bartre 11B)", L.routesClash(fe6b, L.sharedRoutes(fe6b, [{ id: id6("Echidna") }, { id: id6("Bartre") }])));
ok("fe6: filter on Ilia keeps Echidna (other split)", L.onPickedRoutes(fe6b, unit(fe6b, "Echidna"), new Set([2])));
ok("fe6: filter on Ilia hides Dayan", !L.onPickedRoutes(fe6b, unit(fe6b, "Dayan"), new Set([2])));
ok("fe5: Ilios on 16A, Miranda on 16B", JSON.stringify(unit(fe5b, "Ilios").routes) === "[0]" && JSON.stringify(unit(fe5b, "Miranda").routes) === "[1]");
ok("fe5: Sara on both branches", !unit(fe5b, "Sara").routes);
ok("fe14: Ophelia follows Odin", JSON.stringify(unit(fe14, "Ophelia").routes) === JSON.stringify(unit(fe14, "Odin").routes));
ok("fe14: Shiro follows Ryoma", JSON.stringify(unit(fe14, "Shiro").routes) === "[0,2]");
ok("fe14: Percy follows Arthur", JSON.stringify(unit(fe14, "Percy").routes) === "[1,2]");
ok("fe14: Kana on every path", !unit(fe14, "Kana").routes);
ok("routes: single-split clash still works", L.routesClash(fe7, L.sharedRoutes(fe7, [{ id: u7("Karla").id }, { id: lynOnly?.id || u7("Karla").id }])) === !!lynOnly);

// ---- spin-off weapons and Fortune's Weave fan stats -------------------------------
const abel = unit(feh, "Abel: The Panther"), takumiH = unit(feh, "Takumi: Wild Card");
const abelItems = L.usableItems(feh, abel).map(i => i.name);
ok("feh: hundreds of weapons", feh.items.size > 1500);
ok("feh: Abel's own Panther Lance first", abelItems[0] === "Panther Lance", abelItems.slice(0, 3));
ok("feh: Abel can take generic lances", abelItems.includes("Brave Lance+") && abelItems.includes("Iron Lance"));
ok("feh: no swords or other heroes' personal lances for Abel", !abelItems.includes("Iron Sword") &&
  [...feh.items.values()].filter(i => i.only && !i.only.includes(abel.id)).every(i => !abelItems.includes(i.name)));
ok("feh: a plain Bow fits a Colorless bow user", L.usableItems(feh, takumiH).some(i => i.name === "Iron Bow"));
ok("feh: Fujin Yumi is Takumi's", feh.items.get("fujin-yumi").only.includes(takumiH.id));
ok("feh: Falchions kept apart", feh.items.has("falchion-valentia") && feh.items.has("falchion"));
ok("feh: notes have no icon template names", [...feh.items.values()].every(i => !/\w+FEH\b/.test(i.note)));
const fehFly = L.teamEffective(feh, [{ id: takumiH.id }]).find(e => e.group.name === "Flying");
ok("feh: bows count against fliers", fehFly && fehFly.count === 1 && fehFly.types.includes("Bow"), fehFly?.types);
const fehArm = L.teamEffective(feh, [{ id: abel.id }]).find(e => e.group.name === "Armored");
ok("feh: Abel can't use another hero's personal armour-effective weapon", fehArm.count === 0 ||
  L.usableItems(feh, abel).some(i => fehArm.group.weapons.includes(i.name)));
ok("fesh: weapons with rarity and bonuses", fesh.items.size > 100 && fesh.items.get("steel-sword")?.rank === "★3" &&
  fesh.items.get("steel-sword").atk === "+25%" && fesh.itemCols.length === 3);
ok("fesh: Answerer+ is Dietrich's only", JSON.stringify(fesh.items.get("answerer-plus")?.only) === JSON.stringify([unit(fesh, "Dietrich").id]) &&
  !fesh.items.get("answerer").only);
ok("+ weapons kept apart from the plain ones", L.itemId("Brave Lance+") === "brave-lance-plus" && feh.items.has("brave-lance") &&
  load("fe16").items.has("iron-sword-plus") && load("fe16").items.has("iron-sword"));
ok("fesh: staves resolve as a weapon type", L.teamEffective(fesh, [{ id: [...fesh.units.values()].find(u => u.r.Staff).id }])
  .find(e => e.group.name === "Armored").types.includes("Staff"));
const tmsG = load("tms"), itsuki = unit(tmsG, "Itsuki Aoi"), yashiro = unit(tmsG, "Yashiro Tsurugi");
ok("tms: Carnages per character", tmsG.items.size > 100 && L.usableItems(tmsG, itsuki).every(i => i.only.includes(itsuki.id)) &&
  L.usableItems(tmsG, itsuki).length > 5);
ok("tms: Yashiro doesn't get Itsuki's swords", !L.usableItems(tmsG, yashiro).some(i => i.only.includes(itsuki.id)));
ok("tms: weapon types per character", itsuki.r.Sword && tmsG.weapons.includes("Sword"));
ok("tms: Horseslayer Carnages count against mounted units",
  L.teamEffective(tmsG, [{ id: itsuki.id }, { id: yashiro.id }]).find(e => e.group.name === "Mounted").count >= 1);
const fe18 = load("fe18"), catania = unit(fe18, "Catania");
ok("fe18: fan-guide stats for Commoners", catania.fan && !catania.nostats && catania.b[0] === 26 && catania.cls === "Commoner");
ok("fe18: wiki units are not marked fan", !unit(fe18, "Tialla").fan);
ok("fe18: 27 units with fan-guide stats", [...fe18.units.values()].filter(u => u.fan && !u.nostats).length === 27);
ok("fe18: 49 or more with stats", [...fe18.units.values()].filter(u => !u.nostats).length >= 49);
const mikaela = unit(fe18, "Mikaela"), creek = unit(fe18, "Creek");
ok("fe18: guide bases plus the Gladiator bonus (HP+1, Str+1), Mov from the class", !mikaela.nostats &&
  mikaela.b[0] === 30 && mikaela.b[1] === 14 && mikaela.b[2] === 4 && mikaela.b[10] === 4, mikaela.b);
ok("fe18: KeenGamer growths plus the Gladiator modifier", mikaela.cls === "Gladiator" &&
  JSON.stringify(mikaela.g) === "[60,55,30,35,40,30,40,25,40]" && /KeenGamer/.test(mikaela.fan), mikaela.g);
ok("fe18: Bardinger Dex/Spd growth modifiers (0) from the guide's class table", creek.g[3] === 50 && creek.g[4] === 60 && creek.g[0] === 55);
ok("fe18: unknown class bonus noted", /partly unknown/.test(creek.fan) && !/partly unknown/.test(mikaela.fan));
ok("fe18: bases for 63 of 66", [...fe18.units.values()].filter(u => !u.nostats).length === 63);
ok("fe18: Commoner fan units get Mov 4", catania.b[10] === 4);
ok("fe18: growths for 63 of 66", [...fe18.units.values()].filter(u => u.g.some(v => v != null)).length === 63);
ok("fe18: Commoner fan growths agree with KeenGamer", JSON.stringify(unit(fe18, "Catania").g) === "[35,35,35,50,55,40,30,35,45]");

// ---- portraits ------------------------------------------------------------------------
const allKeys = JSON.parse(readFileSync("fire-emblem/data/games.json", "utf8")).games.map(g => g.key);
const noImg = allKeys.flatMap(k => [...load(k).units.values()].filter(u => !u.img).map(u => `${k}:${u.name}`));
ok("every unit in every game has a portrait", noImg.length === 0, noImg.slice(0, 10));
ok("Fortune's Weave uses the square busts", [...fe18.units.values()].every(u => /Medium_portrait/.test(u.img)));
const fewaG = load("fewa");
ok("Warriors: own portraits, cropped to the face", fewaG.artCrop && /Portrait_chrom_fewa/.test(unit(fewaG, "Chrom").img));
ok("Shadows: Julia's portrait", /julia_girl_divided_fesh/.test(unit(fesh, "Julia").img));
ok("Heroes: Emblem Lyn uses Engage's portrait", unit(feh, "Emblem Lyn")?.imgFrom === "Engage" && /lyn_fe17/.test(unit(feh, "Emblem Lyn").img));
ok("Heroes: Catania uses her Fortune's Weave portrait", unit(feh, "Catania")?.imgFrom === "Fortune's Weave");
ok("Heroes: Kiran's own Heroes art", /kiran_hero_summoner/.test(unit(feh, "Kiran")?.img) && !unit(feh, "Kiran").imgFrom);
ok("Heroes: no stat-less duplicates of heroes (Marth, Roy, Anna...)", ["Marth", "Roy", "Anna", "Leif", "Micaiah", "Zelgius", "Ivy"]
  .every(n => !unit(feh, n)) && !!unit(feh, "Marth: Altean Prince"));

// ---- promotions and skills --------------------------------------------------------------
const lynP = L.promotions(fe7, u7("Lyn"));
ok("fe7: Lyn promotes to Blade Lord with gains, adding bows", lynP.length === 1 && lynP[0].cls === "Blade Lord" &&
  lynP[0].gains.HP === 3 && lynP[0].adds.includes("Bow"), lynP);
const fe8G = load("fe8"), franz = unit(fe8G, "Franz");
ok("fe8: Franz chooses Paladin or Great Knight; Great Knight adds axes", JSON.stringify(franz.promo.map(p => p.cls)) === '["Paladin","Great Knight"]' &&
  L.promotedTypes(fe8G, franz).get("Axe")?.includes("Great Knight"));
const twLyn = L.teamWeapons(fe7, [{ id: u7("Lyn").id }]).find(r => r.type === "Bow");
ok("fe7: weapons table marks Lyn's bow as after promotion", twLyn.count === 0 && twLyn.after === 1 && twLyn.promo[0][0] === "Blade Lord");
const fe13G = load("fe13"), chromA = unit(fe13G, "Chrom");
ok("fe13: Chrom reclasses and has Charm with a description", chromA.reclass.includes("Cavalier") &&
  L.unitSkills(fe13G, chromA).some(s => s.name === "Charm" && /Hit/.test(s.desc)));
ok("fe9: Rhys has Serenity (personal) and Lumina on promotion", unit(fe9, "Rhys").sk.map(s => s.name).join() === "Serenity,Lumina");
ok("fe10: Micaiah's two promotion tiers", unit(load("fe10"), "Micaiah").promo.length === 2);
ok("fewa2: class mastery trimmed", unit(load("fewa2"), "Dimitri").sk.length <= 20 && !unit(load("fewa2"), "Dimitri").sk.some(s => /★/.test(s.how || "")));
ok("tms: Carnage skills left to the Carnages", !unit(tmsG, "Itsuki Aoi").sk.some(s => /^Carnage/.test(s.how || "")));
ok("feh: hero skills by slot", unit(feh, "Abel: The Panther").sk.some(s => s.name === "Aegis" && s.how === "Special (4★)"));
ok("every game: promotion and skill names are non-empty", allKeys.every(k => [...load(k).units.values()].every(u =>
  (u.promo || []).every(p => p.cls) && (u.sk || []).every(s => s.name))));
ok("most games have promotions or skills", allKeys.filter(k => [...load(k).units.values()].some(u => u.promo || u.sk)).length >= 22);

console.log(failed ? `${failed} failed, ${passed} passed` : `all passed (${passed})`);
process.exit(failed ? 1 : 0);
