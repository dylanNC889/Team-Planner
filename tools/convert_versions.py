#!/usr/bin/env python3
"""Turn richi3f's version-exclusive lists into tools/versions.json.

Usage: tools/convert_versions.py <path to richi3f's static/js folder>

richi3f's Pokémon Team Planner (github.com/richi3f/pokemon-team-planner, MIT
licence, see tools/LICENSE-richi3f.txt) lists, for each version, the Pokémon
you can get in that version but not in every version of its game, plus a
"transfer" list of Pokémon you can only bring in from another game. This script
maps those to PokéAPI identifiers and works out, for each game here, which
versions each listed Pokémon can be caught in. Pokémon not listed can be
caught in every version. An empty list means trade or transfer only.

Run after build_data.py has made data/, so the report can check each game's
Pokémon; then run build_data.py again to put the result in the game files.
"""
import csv
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV_DIR = os.path.join(ROOT, ".cache", "csv")
OUT = os.path.join(ROOT, "tools", "versions.json")

# Our game -> (richi3f game, the versions of it that our game covers).
GAMES = {
    "rb": ("rby", ["red", "blue"]), "yellow": ("rby", ["yellow"]),
    "gs": ("gsc", ["gold", "silver"]), "crystal": ("gsc", ["crystal"]),
    "rs": ("rse", ["ruby", "sapphire"]), "emerald": ("rse", ["emerald"]),
    "frlg": ("frlg", ["firered", "leafgreen"]),
    "dp": ("dppt", ["diamond", "pearl"]), "platinum": ("dppt", ["platinum"]),
    "hgss": ("hgss", ["heartgold", "soulsilver"]),
    "bw": ("bw", ["black", "white"]), "b2w2": ("b2w2", ["black2", "white2"]),
    "xy": ("xy", ["x", "y"]),
    "oras": ("oras", ["omega_ruby", "alpha_sapphire"]),
    "sm": ("sm", ["sun", "moon"]),
    "usum": ("usum", ["ultra_sun", "ultra_moon"]),
    "lgpe": ("lgpe", ["lets_go_pikachu", "lets_go_eevee"]),
    "swsh": ("swsh", ["sword", "shield"]),
    "bdsp": ("bdsp", ["brilliant_diamond", "shining_pearl"]),
    "sv": ("sv", ["scarlet", "violet"]),
}
# richi3f version slug -> PokéAPI version identifier, where they differ.
VERSION_IDS = {"black2": "black-2", "white2": "white-2"}
# richi3f Pokémon slugs that don't match a PokéAPI identifier by name. Cosmetic
# forms (Unown letters, Vivillon patterns, Arceus types...) are left unmatched:
# PokéAPI has one entry for those and it is listed under its own name too.
ALIASES = {"darmanitan-galar": "darmanitan-galar-standard"}
# Corrections to richi3f's lists: game -> {identifier: versions it's caught in}.
FIXES = {
    # Kantonian Meowth is a Let's Go Eevee exclusive, so its evolution is too.
    "lgpe": {"persian": ["lets-go-eevee"]},
}


def load_js(path):
    s = open(path, encoding="utf-8").read()
    s = s[s.index("{"):s.rindex("}") + 1]
    return json.loads(re.sub(r",(\s*[\]}])", r"\1", s))


def rows(table):
    with open(os.path.join(CSV_DIR, table + ".csv"), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main():
    src = sys.argv[1]
    ref_mons = load_js(os.path.join(src, "pokemon.js"))
    ref_versions = load_js(os.path.join(src, "versions.js"))
    ref_games = load_js(os.path.join(src, "games.js"))
    by_ref_id = {(m["base_id"], m["form_id"]): slug for slug, m in ref_mons.items()}
    form_gen = {(m["base_id"], m["form_id"]): m.get("generation", 0) for m in ref_mons.values()}

    pokemon = rows("pokemon")
    idents = {r["identifier"]: r for r in pokemon}

    def match(ref_slug, species):
        ref_slug = ALIASES.get(ref_slug, ref_slug)
        if ref_slug in idents:
            return ref_slug
        same = [r for r in pokemon if r["species_id"] == str(species)
                and r["identifier"].startswith(ref_slug + "-")]
        default = [r for r in same if r["is_default"] == "1"]
        if len(default) == 1:
            return default[0]["identifier"]
        if len(same) == 1:
            return same[0]["identifier"]
        return None

    default_of = {r["species_id"]: r["identifier"] for r in pokemon if r["is_default"] == "1"}

    # Each richi3f form belongs to one of our entries: the one with its name,
    # or, for cosmetic forms PokéAPI doesn't list separately, the species'
    # default entry (which then stands for all those forms).
    owner, unmatched = {}, set()
    for (base_id, form_id), ref_slug in by_ref_id.items():
        ident = match(ref_slug, base_id)
        if ident is None:
            unmatched.add(ref_slug)
            ident = default_of.get(str(base_id))
        owner[(base_id, form_id)] = ident
    members = {}
    for ref_id, ident in owner.items():
        members.setdefault(ident, []).append(ref_id)

    out = {}
    for key, (ref_game, ours) in GAMES.items():
        group = [v["slug"] for v in ref_games[ref_game]["versions"]]
        listed = {}  # richi3f form -> versions of the group it's listed under
        for ver in group:
            for ref_id in ref_versions.get(ver, []):
                listed.setdefault(tuple(ref_id), set()).add(ver)
        for ref_id in ref_versions.get("transfer_" + ref_game, []):
            listed[tuple(ref_id)] = set()  # only by transfer
        avail = {}
        for ident in sorted({owner[r] for r in listed}):
            # An entry standing for several forms can be caught wherever any
            # of them can; a form that isn't listed can be caught everywhere.
            # Forms newer than the game (Mega Meowstic, Fairy Arceus in Gen 4)
            # don't exist there, so they don't count.
            caught = set()
            for r in members[ident]:
                if r in listed:
                    caught |= listed[r]
                elif form_gen.get(r, 0) <= ref_games[ref_game]["gen"]:
                    caught |= set(group)
            here = [VERSION_IDS.get(v, v).replace("_", "-") for v in ours if v in caught]
            if len(here) < len(ours):
                avail[ident] = here
        avail.update(FIXES.get(key, {}))
        avail = dict(sorted(avail.items()))
        out[key] = {"versions": [VERSION_IDS.get(v, v).replace("_", "-") for v in ours],
                    "avail": avail}

    with open(OUT, "w", encoding="utf-8") as f:
        f.write(json.dumps({
            "source": "Adapted from richi3f's Pokémon Team Planner "
                      "(github.com/richi3f/pokemon-team-planner), MIT licence: "
                      "see tools/LICENSE-richi3f.txt",
            "note": "avail: Pokémon -> versions of the game it can be caught in. "
                    "Not listed: every version. Empty: trade or transfer only.",
            "games": out}, ensure_ascii=False, indent=1) + "\n")
    print("wrote", OUT, file=sys.stderr)
    if unmatched:
        print("no PokéAPI match for:", ", ".join(sorted(unmatched)), file=sys.stderr)

    # Report: forms in each game that share a species with a listed Pokémon but
    # aren't listed themselves (they count as catchable in every version).
    core_path = os.path.join(ROOT, "pokemon", "data", "core.json")
    if not os.path.exists(core_path):
        return
    core = json.load(open(core_path, encoding="utf-8"))
    for key, g in out.items():
        game = json.load(open(os.path.join(ROOT, "pokemon", "data", "games", key + ".json"),
                              encoding="utf-8"))
        dex = {core["pokemon"][str(p)]["slug"]: core["pokemon"][str(p)]["species"]
               for p in game["dex"]}
        listed_species = {dex[s] for s in g["avail"] if s in dex}
        missing = [s for s in g["avail"] if s not in dex]
        loose = [s for s, sp in dex.items() if sp in listed_species and s not in g["avail"]]
        if missing or loose:
            print(f"{key}: listed but not in game: {missing}; same species, not listed: {loose}",
                  file=sys.stderr)


if __name__ == "__main__":
    main()
