# Pokémon Team Planner

Plan a team for any main-series Pokémon game, from Red & Blue to Legends: Z-A and Champions, or across the National Dex.

- **Weaknesses** for each team member against every attacking type, counting abilities (Levitate, Thick Fat, Wonder Guard, Dry Skin, Filter and others) and Tera types.
- **Coverage** from the moves you pick, with ability effects like Scrappy and Pixilate. Pokémon without damaging moves fall back to their own types.
- **Stats**: base stats, team averages, and who leans physical or special.
- **Saved teams** in the browser, with share links and export/import between devices.
- **Version filter**: show only Pokémon you can catch in the versions you tick (Scarlet, Violet...), or those you can only get by trade or transfer. Cards note version exclusives.
- Each game uses its own type chart, Pokémon types, abilities, stats and move types, so Gen 1 has no Dark, Steel or Fairy and Clefairy is Normal before Gen 6. Let's Go and the Legends games have no abilities; Tera appears only in Scarlet & Violet.

It's a static site (plain HTML, CSS and JavaScript modules) with no build step.

## Data

`data/` is generated from [PokéAPI](https://pokeapi.co/)'s CSV tables:

```sh
python3 tools/build_data.py --fetch   # download the CSVs into .cache/, then build
python3 tools/build_data.py           # rebuild from the cached CSVs
```

- `data/core.json`: types, type charts by generation, games, Pokémon, moves and abilities (current values).
- `data/games/<game>.json`: which Pokémon are in that game (regional dex first), their learnsets, and values that were different in that game.
- `tools/versions.json`: which versions of each game a Pokémon can be caught in, adapted from richi3f's lists by `tools/convert_versions.py <richi3f's static/js folder>` (run it after a build so it can report mismatches, then build again). Corrections go in `FIXES` in that script.

A Pokémon counts as in a game when PokéAPI has a learnset for it there. Forms identical to another form in types, abilities and stats (cosmetic forms) are dropped. Sprites load from the [PokéAPI sprites](https://github.com/PokeAPI/sprites) repository.

## Publishing

The site is served by GitHub Pages from `main` (root). With no git on the home server, `python3 -I tools/publish.py "message"` uploads every file except `.cache/` as one commit through the GitHub API, using a token read from `/root/.config/pokemon-planner/token`.

## Tests

`tests/test_logic.mjs` checks the battle maths and version data against the real data, and `tests/test_page.mjs` clicks through the page in jsdom. On the home server, `sh tests/run.sh` runs both with Node in CT 104's Homepage container.

## Credits

Inspired by richi3f's [Pokémon Team Planner](https://github.com/richi3f/pokemon-team-planner); this is a separate implementation. The version-exclusive lists are adapted from that project under the MIT licence (`tools/LICENSE-richi3f.txt`). Unofficial fan tool: Pokémon and Pokémon names are trademarks of Nintendo, Creatures and Game Freak.
