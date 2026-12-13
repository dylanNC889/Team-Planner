# Team Planner

Team planners for two series, each on its own page:

- `pokemon/`: Pokémon, every main-series game and the National Dex.
- `fire-emblem/`: Fire Emblem, every main game and the spin-offs.

The front page (`index.html`) links both and sends links from before the split (`#game/...`) to `pokemon/`. `shared/style.css` is used by every page.

## Pokémon

Plan a team for any main-series Pokémon game, from Red & Blue to Legends: Z-A and Champions, or across the National Dex.

- **Weaknesses** for each team member against every attacking type, counting abilities (Levitate, Thick Fat, Wonder Guard, Dry Skin, Filter and others) and Tera types.
- **Coverage** from the moves you pick, with ability effects like Scrappy and Pixilate. Pokémon without damaging moves fall back to their own types.
- **Stats**: base stats, team averages, and who leans physical or special.
- **Saved teams** in the browser, with share links and export/import between devices.
- **Version filter**: show only Pokémon you can catch in the versions you tick (Scarlet, Violet...), or those you can only get by trade or transfer. Cards note version exclusives.
- Each game uses its own type chart, Pokémon types, abilities, stats and move types, so Gen 1 has no Dark, Steel or Fairy and Clefairy is Normal before Gen 6. Let's Go and the Legends games have no abilities; Tera appears only in Scarlet & Violet.

It's a static site (plain HTML, CSS and JavaScript modules) with no build step.

### Pokémon data

`pokemon/data/` is generated from [PokéAPI](https://pokeapi.co/)'s CSV tables:

```sh
python3 tools/build_data.py --fetch   # download the CSVs into .cache/, then build
python3 tools/build_data.py           # rebuild from the cached CSVs
```

- `pokemon/data/core.json`: types, type charts by generation, games, Pokémon, moves and abilities (current values).
- `pokemon/data/games/<game>.json`: which Pokémon are in that game (regional dex first), their learnsets, and values that were different in that game.
- `tools/versions.json`: which versions of each game a Pokémon can be caught in, adapted from richi3f's lists by `tools/convert_versions.py <richi3f's static/js folder>` (run it after a build so it can report mismatches, then build again). Corrections go in `FIXES` in that script.

A Pokémon counts as in a game when PokéAPI has a learnset for it there. Forms identical to another form in types, abilities and stats (cosmetic forms) are dropped. Sprites load from the [PokéAPI sprites](https://github.com/PokeAPI/sprites) repository.

## Fire Emblem

Plan a team for any of 24 Fire Emblem games: the main series from Shadow Dragon & the Blade of Light to Fortune's Weave, plus Archanea Saga, Heroes, both Warriors games, Shadows and Tokyo Mirage Sessions ♯FE.

- **Weapons**: which weapon types the team can use, with starting ranks, and who can deal effective damage to each unit type (fliers, armour, cavalry, dragons and so on). Weapons picked for a unit count first.
- **Weaknesses**: which team members take effective damage, from their starting class (or movement type in Heroes and Shadows).
- **Stats**: base stats when each unit joins and growth rates, with team averages.
- **Joins**: when each unit joins and on which route (Blazing Blade tales, Sacred Stones routes, Fates paths, Three Houses houses, Three Hopes routes, and the A/B branch chapters of Thracia 776 and The Binding Blade, where the two Binding Blade splits combine), and the routes the whole team shares. Fates children follow their fixed parent's paths.
- **Skills**: each unit's own skills (personal, innate, starting), then ones learned through its class or levels, with descriptions on hover, and its promotion options.
- **Supports**: pairs on the team who can support each other (main series).

The unit editor shows promotions (with stat gains where the wiki gives them, and the weapon types the new class adds), reclass options (Awakening, Fates, Engage, the DS remakes) and skills. The Weapons tab marks types a unit can use after promoting with ↑, and the search box also matches skills and promoted classes.
- Unit list filters for weapon types, route, unit type, bonus units (DLC, SpotPass...) and healers; sorting by join order, level, any base stat or growth.
- Saved teams, links and export/import work like the Pokémon page (keys `fep.teams` and `fep.current`).

### Fire Emblem data

`fire-emblem/data/` is generated from the [Fire Emblem Wiki](https://fireemblemwiki.org/) through its API (text under the GNU FDL 1.3):

```sh
python3 -I -B tools/build_fe.py   # pages are cached in .cache/fe/; delete it to fetch again
```

- Units come from each game's "Playable characters in ..." category, and their class, level, base stats, growths, weapon ranks and recruitment note from the `CharStats` template in the game's section of each character page (the Normal-mode or first tab when there are several). Heroes variants come from each character's `/Heroes` subpage.
- Effective-damage groups come from the wiki's "Bonus damage" page and weapons from the "List of weapons in ..." pages.
- Portraits are the wiki's own in-game portraits (Heroes: each hero's face art), loaded from the wiki rather than copied. When a stat block names no portrait (Fortune's Weave, Warriors, some Shadows units), the builder finds it in the game's "<game> portraits" category ("Portrait <name> <code>.png"; Fortune's Weave uses its square "Medium portrait" busts, and Warriors' full-body art is cropped to the face). Heroes entries with no Heroes art yet borrow the character's art from another game (Engage for its Emblems; Catania and Rose from their own games), marked "Portrait from …" on hover. Every unit in every game has a portrait.
- `tools/fe_wiki.py` is the API reader and wikitext parser. Serenes Forest isn't used: its robots.txt asks AI agents not to fetch it.

- Effective-damage groups are worked out per unit by the builder (`grp` in the data): class names in their different spellings, laguz tribes, "Noble (Alfred)" style limits, characters who keep a weakness when reclassed, and movement or weapon types in Heroes and Shadows.
- Supports come from the game's own part of the ==Supports== section, or from "<name>/Supports" subpages (Awakening, Fates, Three Houses).

- Promotions and skills come from `tools/fe_promo.py`, which combines three extractors over the cached pages (`fe_promo_classic.py`, `fe_promo_modern.py`, `fe_promo_spinoff.py`): PromotionGains and Reclass3DS templates, character stat blocks' skills, skill-set and spell tables, and each game's "List of classes" and skills list pages (class promotions, weapons and skill descriptions). Three Hopes' class-mastery abilities and Tokyo Mirage Sessions' Carnage skills are left out of the per-unit lists (the first are the same for everyone in a class; the second are in each Carnage's notes).
- Weapons for the spin-offs: Heroes from each hero's own weapons and the wiki's "WeaponDataCell FEH" on each weapon page (personal weapons only for their owners; bows, daggers, breaths and beasts fit any colour); Shadows from its weapon list (rarity, HP and Atk bonus); Tokyo Mirage Sessions from `Module:Carnage/Data` and each character's Carnage page.
- Fortune's Weave: 27 characters the wiki has no stats for yet use fan-guide numbers (`tools/fe18_fan_stats.json`), marked * on the page with their source. Base stats come from fortunesweave.co.uk and growth rates from KeenGamer. Both leave out the starting class, while the wiki's numbers include it, so the builder adds the class's stat bonus and growth modifier from the wiki's class pages (Commoner adds nothing). Checked against wiki characters: growths match for 23 of 32; base stats match where the levels agree, apart from a few. Where a class bonus isn't documented it counts as 0, so a stat may be a point or two low. A unit stops using that file as soon as the wiki has its stats.

Known gaps: Fortune's Weave has stats for 63 of its 66 characters (Aurora, Jurah and Smyrnos have none anywhere) and no Bld for the fan-guide ones; Archanea Saga borrows Mystery of the Emblem's weapons and unit types, as nothing documents its own; promotion gains are left out where a promotion raises stats to the new class's bases (Gaiden, Echoes, the first game), Heroes and Fortune's Weave skills have no descriptions (the wiki has no list for them), and Three Houses' open class system has no fixed promotions beyond the lords' and unique classes.

## Publishing

The site is served by GitHub Pages from `main` (root). With no git on the home server, `python3 -I tools/publish.py "message"` uploads every file except `.cache/` as one commit through the GitHub API, using a token read from `/root/.config/pokemon-planner/token`.

## Tests

`tests/test_logic.mjs` checks the Pokémon battle maths and version data against the real data, and `tests/test_page.mjs` clicks through the Pokémon page in jsdom. `tests/test_fe_logic.mjs` and `tests/test_fe_page.mjs` do the same for Fire Emblem (every game's file is checked, and every game is loaded in the page). On the home server, `sh tests/run.sh` runs them all with Node in CT 104's Homepage container.

## Credits

Fire Emblem data and portraits: the [Fire Emblem Wiki](https://fireemblemwiki.org/) (GFDL 1.3). Extra Fortune's Weave stats: the [fortunesweave.co.uk](https://fortunesweave.co.uk/guide/growth-check) fan guide and [KeenGamer](https://www.keengamer.com/articles/guides/fire-emblem-fortunes-weave-growth-rates-for-all-characters-and-classes/) (growth rates), with scouting conditions from [RPG Site](https://www.rpgsite.net/guide/21391-fire-emblem-fortunes-weave-recruitment-guide-all-characters-in-game-how-to-recruit-them). Fire Emblem is a trademark of Nintendo and Intelligent Systems.

Pokémon page inspired by richi3f's [Pokémon Team Planner](https://github.com/richi3f/pokemon-team-planner); this is a separate implementation. The version-exclusive lists are adapted from that project under the MIT licence (`tools/LICENSE-richi3f.txt`). Unofficial fan tool: Pokémon and Pokémon names are trademarks of Nintendo, Creatures and Game Freak.
