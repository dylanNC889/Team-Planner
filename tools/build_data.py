#!/usr/bin/env python3
"""Build the planner's data files from PokéAPI's CSV tables.

Usage: tools/build_data.py [--fetch]

--fetch downloads the CSVs into .cache/csv first (from the PokeAPI/pokeapi
repository on GitHub). Output goes to pokemon/data/:

  data/core.json          types, type charts, games, abilities, moves, Pokémon
  data/games/<key>.json   one per game: which Pokémon are in it, their
                          learnsets, and values that differ in that game
                          (old types, abilities, stats, move types/power)
"""
import csv
import json
import os
import sys
import urllib.request
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV_DIR = os.path.join(ROOT, ".cache", "csv")
OUT = os.path.join(ROOT, "pokemon", "data")
SOURCE = "https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv/"
EN = "9"

TABLES = """pokemon pokemon_species pokemon_species_names pokemon_forms
pokemon_form_names pokemon_types pokemon_types_past pokemon_abilities
pokemon_abilities_past pokemon_stats pokemon_stats_past abilities
ability_names ability_prose moves move_names move_changelog pokemon_moves
types type_names type_efficacy type_efficacy_past version_groups versions
version_names pokedexes pokedex_version_groups pokemon_dex_numbers
generations""".split()

# Games offered, oldest first. Each is one or more version groups: the
# first one holds the learnsets, later ones (DLC) only add regional dexes.
GAMES = [
    ("rb", [1]), ("yellow", [2]), ("gs", [3]), ("crystal", [4]),
    ("rs", [5]), ("emerald", [6]), ("frlg", [7]), ("colosseum", [12]),
    ("xd", [13]), ("dp", [8]), ("platinum", [9]), ("hgss", [10]),
    ("bw", [11]), ("b2w2", [14]), ("xy", [15]), ("oras", [16]),
    ("sm", [17]), ("usum", [18]), ("lgpe", [19]), ("swsh", [20, 21, 22]),
    ("bdsp", [23]), ("pla", [24]), ("sv", [25, 26, 27]),
    ("za", [30, 31]), ("champions", [32]),
]
# Games where Terastallization exists (Champions has it planned, not live).
TERA_GAMES = {"sv"}
# Games without abilities: Let's Go, and both Legends games.
NO_ABILITY_GAMES = {"lgpe", "pla", "za"}
STAT_ORDER = ["1", "2", "3", "4", "5", "6"]  # hp atk def spa spd spe
# Which versions of each game a Pokémon can be caught in (convert_versions.py).
VERSIONS_FILE = os.path.join(ROOT, "tools", "versions.json")


def fetch():
    os.makedirs(CSV_DIR, exist_ok=True)
    for t in TABLES:
        print("fetching", t, file=sys.stderr)
        urllib.request.urlretrieve(SOURCE + t + ".csv",
                                   os.path.join(CSV_DIR, t + ".csv"))


def rows(name):
    with open(os.path.join(CSV_DIR, name + ".csv"), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(v):
    return int(v) if v not in ("", None) else None


def main():
    if "--fetch" in sys.argv:
        fetch()

    # ---- types and charts -------------------------------------------------
    type_rows = [r for r in rows("types") if int(r["id"]) < 10000]
    type_name = {r["type_id"]: r["name"] for r in rows("type_names")
                 if r["local_language_id"] == EN}
    types = [{"id": int(r["id"]), "slug": r["identifier"],
              "name": type_name.get(r["id"], r["identifier"].title()),
              "gen": int(r["generation_id"]),
              # before gen 4, a move's type decided physical or special
              "cls": {"2": 1, "3": 2}.get(r["damage_class_id"], 0)}
             for r in type_rows]
    battle_types = [t["id"] for t in types if t["slug"] != "stellar"]

    current = {}
    for r in rows("type_efficacy"):
        current[(int(r["damage_type_id"]), int(r["target_type_id"]))] = \
            int(r["damage_factor"])
    past = defaultdict(dict)  # gen -> {(atk, def): factor} valid up to gen
    for r in rows("type_efficacy_past"):
        past[int(r["generation_id"])][
            (int(r["damage_type_id"]), int(r["target_type_id"]))] = \
            int(r["damage_factor"])

    def chart_for(gen):
        """Matrix [attacking][defending] as multipliers x100, for a gen."""
        eff = dict(current)
        for g in sorted(past, reverse=True):
            if gen <= g:
                eff.update(past[g])
        ids = [t for t in battle_types
               if next(x for x in types if x["id"] == t)["gen"] <= gen]
        return {"types": ids,
                "eff": [[eff.get((a, d), 100) for d in ids] for a in ids]}

    charts = {str(g): chart_for(g) for g in range(1, 10)}

    # ---- version groups, games -------------------------------------------
    vgs = {r["id"]: r for r in rows("version_groups")}
    vg_order = {k: int(v["order"]) for k, v in vgs.items()}
    vname = {r["version_id"]: r["name"] for r in rows("version_names")
             if r["local_language_id"] == EN}
    versions_of = defaultdict(list)
    for r in rows("versions"):
        versions_of[r["version_group_id"]].append(vname.get(r["id"],
                                                              r["identifier"]))
    version_name = {r["identifier"]: vname.get(r["id"], r["identifier"])
                    for r in rows("versions")}
    version_data = {}
    if os.path.exists(VERSIONS_FILE):
        with open(VERSIONS_FILE, encoding="utf-8") as f:
            version_data = json.load(f)["games"]
    dex_ident = {r["id"]: r["identifier"] for r in rows("pokedexes")}
    dexes_of = defaultdict(list)
    for r in rows("pokedex_version_groups"):
        dexes_of[r["version_group_id"]].append(r["pokedex_id"])

    # ---- Pokémon ------------------------------------------------------------
    species = {r["id"]: r for r in rows("pokemon_species")}
    species_name = {r["pokemon_species_id"]: r["name"]
                    for r in rows("pokemon_species_names")
                    if r["local_language_id"] == EN}
    evolves = {r["evolves_from_species_id"] for r in species.values()
               if r["evolves_from_species_id"]}
    pokemon = {r["id"]: r for r in rows("pokemon")}
    default_form = {}
    for r in rows("pokemon_forms"):
        if r["is_default"] == "1":
            default_form[r["pokemon_id"]] = r
    form_names = {r["pokemon_form_id"]: r for r in rows("pokemon_form_names")
                  if r["local_language_id"] == EN}

    ptypes = defaultdict(list)
    for r in sorted(rows("pokemon_types"), key=lambda r: int(r["slot"])):
        ptypes[r["pokemon_id"]].append(int(r["type_id"]))
    ptypes_past = defaultdict(lambda: defaultdict(list))
    for r in sorted(rows("pokemon_types_past"), key=lambda r: int(r["slot"])):
        ptypes_past[r["pokemon_id"]][int(r["generation_id"])].append(
            int(r["type_id"]))

    pabil = defaultdict(dict)  # pid -> slot -> (ability, hidden)
    for r in rows("pokemon_abilities"):
        pabil[r["pokemon_id"]][int(r["slot"])] = int(r["ability_id"])
    pabil_past = defaultdict(lambda: defaultdict(dict))
    for r in rows("pokemon_abilities_past"):
        pabil_past[r["pokemon_id"]][int(r["generation_id"])][
            int(r["slot"])] = num(r["ability_id"])

    pstats = defaultdict(dict)
    for r in rows("pokemon_stats"):
        pstats[r["pokemon_id"]][r["stat_id"]] = int(r["base_stat"])
    pstats_past = defaultdict(lambda: defaultdict(dict))
    for r in rows("pokemon_stats_past"):
        pstats_past[r["pokemon_id"]][int(r["generation_id"])][
            r["stat_id"]] = int(r["base_stat"])

    def types_at(pid, gen):
        out = ptypes[pid]
        for g in sorted(ptypes_past[pid], reverse=True):
            if gen <= g:
                out = ptypes_past[pid][g]
        return out

    def abilities_at(pid, gen):
        """[slot1, slot2, hidden] ability ids (None where absent)."""
        if gen < 3:
            return [None, None, None]
        slots = dict(pabil[pid])
        for g in sorted(pabil_past[pid], reverse=True):
            if gen <= g:
                slots.update(pabil_past[pid][g])
        if gen < 5:
            slots[3] = None  # hidden abilities arrived in gen 5
        return [slots.get(1), slots.get(2), slots.get(3)]

    def stats_at(pid, gen):
        st = dict(pstats[pid])
        for g in sorted(pstats_past[pid], reverse=True):
            if gen <= g:
                st.update(pstats_past[pid][g])
        if gen == 1 and "9" in st:  # gen 1 had one Special stat
            st["4"] = st["5"] = st["9"]
        return [st.get(s, 0) for s in STAT_ORDER]

    def display_name(pid):
        p = pokemon[pid]
        base = species_name.get(p["species_id"], p["identifier"].title())
        f = default_form.get(pid)
        if not f or f["is_default"] != "1" or not f["form_identifier"]:
            return base, ""
        fn = form_names.get(f["id"], {})
        if fn.get("pokemon_name"):
            return fn["pokemon_name"], fn.get("form_name", "")
        if fn.get("form_name"):
            return base, fn["form_name"]
        return base, f["form_identifier"].replace("-", " ").title()

    # ---- learnsets -------------------------------------------------------
    learn = defaultdict(lambda: defaultdict(set))  # vg -> pid -> moves
    for r in rows("pokemon_moves"):
        learn[r["version_group_id"]][r["pokemon_id"]].add(int(r["move_id"]))
    latest_vg = {}  # pid -> vg with the newest learnset
    for vg, by_pid in learn.items():
        for pid in by_pid:
            if pid not in latest_vg or vg_order[vg] > vg_order[latest_vg[pid]]:
                latest_vg[pid] = vg

    # ---- moves -------------------------------------------------------------
    move_name = {r["move_id"]: r["name"] for r in rows("move_names")
                 if r["local_language_id"] == EN}
    moves = {}
    for r in rows("moves"):
        if int(r["id"]) >= 10000:
            continue
        moves[r["id"]] = r
    changes = defaultdict(list)
    for r in rows("move_changelog"):
        changes[r["move_id"]].append(r)
    type_cls = {t["id"]: t["cls"] for t in types}

    def move_at(mid, vg):
        """(type, power, class) of a move in a version group."""
        m = moves[mid]
        t, p = num(m["type_id"]), num(m["power"])
        for c in sorted(changes[mid], key=lambda c: -vg_order[
                c["changed_in_version_group_id"]]):
            if vg_order[c["changed_in_version_group_id"]] > vg_order[vg]:
                if c["type_id"]:
                    t = int(c["type_id"])
                if c["power"]:
                    p = int(c["power"])
        cls = {"1": 0, "2": 1, "3": 2}[m["damage_class_id"]]
        if cls and int(vgs[vg]["generation_id"]) < 4:
            cls = type_cls.get(t, cls)
        return [t, p, cls]

    # ---- abilities -------------------------------------------------------
    ab_name = {r["ability_id"]: r["name"] for r in rows("ability_names")
               if r["local_language_id"] == EN}
    ab_text = {r["ability_id"]: r["short_effect"] for r in rows("ability_prose")
               if r["local_language_id"] == EN}
    ab_slug = {r["id"]: r["identifier"] for r in rows("abilities")}

    # ---- per game ------------------------------------------------------------
    used_pokemon, used_moves, used_abilities = set(), set(), set()
    games_meta, game_files = [], {}
    dex_numbers = defaultdict(dict)  # pokedex -> species -> number
    for r in rows("pokemon_dex_numbers"):
        dex_numbers[r["pokedex_id"]][r["species_id"]] = int(r["pokedex_number"])

    def build_game(key, vg_ids, national=False):
        vg = None if national else str(vg_ids[0])
        gen = 9 if national else int(vgs[vg]["generation_id"])
        if national:
            pids = sorted(latest_vg, key=lambda p: int(p))
            learnset = {p: learn[latest_vg[p]][p] for p in pids}
            dex_ids = []
        else:
            learnset = dict(learn[vg])
            pids = list(learnset)
            dex_ids = list(dict.fromkeys(d for v in vg_ids
                                         for d in dexes_of[str(v)]))
        # Drop forms that are identical to one already kept (cosmetic forms).
        pids.sort(key=lambda p: (int(pokemon[p]["species_id"]),
                                 pokemon[p]["is_default"] != "1", int(p)))
        seen, kept = set(), []
        for p in pids:
            sig = (pokemon[p]["species_id"], tuple(types_at(p, gen)),
                   tuple(abilities_at(p, gen)), tuple(stats_at(p, gen)))
            if sig in seen:
                continue
            seen.add(sig)
            kept.append(p)
        # Order: regional dex(es) first, in dex order, then the rest.
        regional = {}
        for i, d in enumerate(dex_ids):
            for sp, n in dex_numbers[d].items():
                regional.setdefault(sp, (i, n))
        def order(p):
            sp = pokemon[p]["species_id"]
            r = regional.get(sp)
            return (0, r[0], r[1]) if r else (1, int(sp), 0)
        kept.sort(key=lambda p: (order(p), pokemon[p]["is_default"] != "1",
                                 int(p)))
        in_regional = [int(p) for p in kept
                       if pokemon[p]["species_id"] in regional]
        game = {"key": key, "gen": gen,
                "dex": [int(p) for p in kept],
                "regional": len(in_regional) if dex_ids else 0,
                "learn": {}, "fix": {}, "moves": {}}
        for p in kept:
            ms = sorted(learnset[p])
            game["learn"][p] = ms
            used_moves.update(ms)
            fix = {}
            if types_at(p, gen) != ptypes[p]:
                fix["t"] = types_at(p, gen)
            ab = abilities_at(p, gen)
            if ab != abilities_at(p, 9):
                fix["a"] = ab
            st = stats_at(p, gen)
            if st != stats_at(p, 9):
                fix["s"] = st
            if fix:
                game["fix"][p] = fix
            used_abilities.update(a for a in ab if a)
            used_pokemon.add(p)
        mvg = max(learn, key=lambda v: vg_order[v]) if national else vg
        for mid in sorted({m for ms in game["learn"].values() for m in ms}):
            mid = str(mid)
            if mid not in moves:
                continue
            game["moves"][mid] = move_at(mid, mvg)
        vdata = version_data.get(key)
        if vdata:
            vkeys = vdata["versions"]
            game["versions"] = [{"key": v, "name": version_name[v]} for v in vkeys]
            pid_of = {pokemon[p]["identifier"]: p for p in kept}
            avail = {}
            for ident, vs in vdata["avail"].items():
                if ident in pid_of:
                    avail[pid_of[ident]] = [vkeys.index(v) for v in vs]
            # Megas and battle-only forms follow their species' default form
            # unless they are listed themselves.
            base = {pokemon[p]["species_id"]: p for p in kept
                    if pokemon[p]["is_default"] == "1"}
            for p in kept:
                f = default_form.get(p, {})
                special = (f.get("is_mega") == "1" or f.get("is_battle_only") == "1"
                           or pokemon[p]["identifier"].endswith("-primal"))
                b = base.get(pokemon[p]["species_id"])
                if special and p not in avail and b in avail:
                    avail[p] = avail[b]
            game["avail"] = {p: avail[p] for p in kept if p in avail}
        names = versions_of[vg] if not national else []
        return game, {
            "key": key, "gen": gen,
            "name": "National Dex" if national else " & ".join(names),
            "versions": names,
            "dexes": [dex_ident[d] for d in dex_ids],
            "abilities": gen >= 3 and key not in NO_ABILITY_GAMES,
            "tera": key in TERA_GAMES,
            "count": len(kept),
        }

    for key, vg_ids in GAMES:
        g, meta = build_game(key, vg_ids)
        game_files[key] = g
        games_meta.append(meta)
    g, meta = build_game("national", [], national=True)
    game_files["national"] = g
    games_meta.append(meta)

    # ---- core --------------------------------------------------------------
    core_pokemon = {}
    for p in sorted(used_pokemon, key=int):
        sp = species[pokemon[p]["species_id"]]
        name, form = display_name(p)
        f = default_form.get(p, {})
        flags = []
        if sp["is_legendary"] == "1":
            flags.append("legendary")
        if sp["is_mythical"] == "1":
            flags.append("mythical")
        if sp["is_baby"] == "1":
            flags.append("baby")
        ident = pokemon[p]["identifier"]
        if f.get("is_mega") == "1" or ident.endswith("-primal"):
            flags.append("mega")
        elif f.get("is_battle_only") == "1":
            flags.append("battle")
        if sp["id"] not in evolves or "mega" in flags:
            flags.append("final")
        core_pokemon[p] = {
            "slug": ident, "name": name, "form": form,
            "species": int(sp["id"]), "gen": int(sp["generation_id"]),
            "types": ptypes[p], "abilities": abilities_at(p, 9),
            "stats": stats_at(p, 9), "flags": flags,
        }
    core_moves = {}
    for mid in sorted(used_moves):
        m = moves.get(str(mid))
        if not m:
            continue
        core_moves[str(mid)] = {
            "slug": m["identifier"],
            "name": move_name.get(str(mid), m["identifier"]),
            "acc": num(m["accuracy"]), "pri": int(m["priority"] or 0),
        }
    core_abilities = {str(a): {"slug": ab_slug[str(a)],
                               "name": ab_name.get(str(a), ab_slug[str(a)]),
                               "text": ab_text.get(str(a), "")}
                      for a in sorted(used_abilities)}

    core = {"source": "PokéAPI (pokeapi.co)", "types": types,
            "charts": charts, "games": games_meta, "pokemon": core_pokemon,
            "moves": core_moves, "abilities": core_abilities}
    os.makedirs(os.path.join(OUT, "games"), exist_ok=True)
    with open(os.path.join(OUT, "core.json"), "w", encoding="utf-8") as f:
        json.dump(core, f, ensure_ascii=False, separators=(",", ":"))
    for key, g in game_files.items():
        with open(os.path.join(OUT, "games", key + ".json"), "w",
                  encoding="utf-8") as f:
            json.dump(g, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(core_pokemon)} Pokémon, {len(core_moves)} moves, "
          f"{len(core_abilities)} abilities, {len(games_meta)} games",
          file=sys.stderr)


if __name__ == "__main__":
    main()
