#!/usr/bin/env python3
"""Build the Fire Emblem planner's data from fireemblemwiki.org.

Usage: tools/build_fe.py [--refresh]

Reads the wiki through its API (cached in .cache/fe/, see fe_wiki.py) and writes:

  fire-emblem/data/games.json      the list of games
  fire-emblem/data/<game>.json     units, effective-damage groups, weapons

Units come from each game's "Playable characters in ..." category; their stats
come from the CharStats template in the game's section of each character page.
Effective-damage groups come from the "Bonus damage" page, and weapons from
the "List of weapons in ..." pages. The wiki's text is GFDL 1.3; the planner
credits it. Portraits are linked from the wiki, not copied.
"""
import html
import json
import os
import re
import sys
import unicodedata
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fe_wiki as W  # noqa: E402

ROOT = W.ROOT
OUT = os.path.join(ROOT, "fire-emblem", "data")

# key, section/template code, short name, full title (as in the wiki's category names),
# series ("main" or "spin"), release year, extra category names.
GAMES = [
    ("fe1", "FE1", "Shadow Dragon & the Blade of Light", "Fire Emblem: Shadow Dragon & the Blade of Light", "main", 1990),
    ("fe2", "FE2", "Gaiden", "Fire Emblem Gaiden", "main", 1992),
    ("fe3", "FE3", "Mystery of the Emblem", "Fire Emblem: Mystery of the Emblem", "main", 1994),
    ("fe4", "FE4", "Genealogy of the Holy War", "Fire Emblem: Genealogy of the Holy War", "main", 1996),
    ("febs", "FEBS", "Archanea Saga", "Fire Emblem: Archanea Saga", "spin", 1997),
    ("fe5", "FE5", "Thracia 776", "Fire Emblem: Thracia 776", "main", 1999),
    ("fe6", "FE6", "The Binding Blade", "Fire Emblem: The Binding Blade", "main", 2002),
    ("fe7", "FE7", "The Blazing Blade", "Fire Emblem: The Blazing Blade", "main", 2003),
    ("fe8", "FE8", "The Sacred Stones", "Fire Emblem: The Sacred Stones", "main", 2004),
    ("fe9", "FE9", "Path of Radiance", "Fire Emblem: Path of Radiance", "main", 2005),
    ("fe10", "FE10", "Radiant Dawn", "Fire Emblem: Radiant Dawn", "main", 2007),
    ("fe11", "FE11", "Shadow Dragon", "Fire Emblem: Shadow Dragon", "main", 2008),
    ("fe12", "FE12", "New Mystery of the Emblem", "Fire Emblem: New Mystery of the Emblem", "main", 2010),
    ("fe13", "FE13", "Awakening", "Fire Emblem Awakening", "main", 2012),
    ("fe14", "FE14", "Fates", "Fire Emblem Fates", "main", 2015),
    ("fe15", "FE15", "Echoes: Shadows of Valentia", "Fire Emblem Echoes: Shadows of Valentia", "main", 2017),
    ("fewa", "FEWA1", "Warriors", "Fire Emblem Warriors", "spin", 2017),
    ("feh", "FEH", "Heroes", "Fire Emblem Heroes", "spin", 2017),
    ("fe16", "FE16", "Three Houses", "Fire Emblem: Three Houses", "main", 2019),
    ("tms", "TMSFE", "Tokyo Mirage Sessions ♯FE", "Tokyo Mirage Sessions ♯FE", "spin", 2015),
    ("fewa2", "FEWA2", "Warriors: Three Hopes", "Fire Emblem Warriors: Three Hopes", "spin", 2022),
    ("fe17", "FE17", "Engage", "Fire Emblem Engage", "main", 2023),
    ("fesh", "FESH", "Shadows", "Fire Emblem Shadows", "spin", 2025),
    ("fe18", "FE18", "Fortune's Weave", "Fire Emblem: Fortune's Weave", "main", 2026),
]
EXTRA_CATS = {
    "fe6": ["Playable characters in Fire Emblem: Fuuin no Tsurugi"],
    "fe4": ["Playable characters in Fire Emblem: Seisen no Keifu"],
    "fe12": ["Playable characters in Fire Emblem: Shin Monshou no Nazo"],
    "fe9": ["Playable Characters in Fire Emblem: Path of Radiance"],
    "fe10": ["Playable Characters in Fire Emblem: Radiant Dawn"],
    "fe8": ["Playable Characters in Fire Emblem: The Sacred Stones"],
}
# Section headings that mean a game, besides {{CODE}}.
SECTION_ALIASES = {"{{title|The Binding Blade}}": "FE6"}

# Stat parameters -> label, in display order.
STATS = [("HP", ["HP", "hp"]), ("Str", ["str"]), ("Atk", ["atk"]), ("Mag", ["magic", "mag"]),
         ("Skl", ["skill", "skl"]), ("Dex", ["dex"]), ("Spd", ["spd"]), ("Lck", ["luck", "lck"]),
         ("Def", ["def"]), ("Res", ["res"]), ("Cha", ["cha"]), ("Wlv", ["wl"]), ("Con", ["con"]),
         ("Bld", ["build", "bld"]), ("Mov", ["move", "mov"]), ("EP", ["EP"])]
# Stat parameters that aren't stats in some games (Shadows' "magic" lists magic skills).
STAT_SKIP = {"fesh": {"magic"}}
# Games whose effective-damage groups and weapons come from another game's
# (Archanea Saga is a remake of Mystery of the Emblem's maps and has no pages of its own).
BORROW = {"febs": "fe3"}

WEAPONS = {"sw": "Sword", "la": "Lance", "ax": "Axe", "bo": "Bow", "kn": "Knife", "to": "Tome",
           "st": "Staff", "an": "Anima", "li": "Light", "da": "Dark", "dk": "Dark", "fi": "Fire",
           "th": "Thunder", "wi": "Wind", "bm": "Black magic", "wm": "White magic", "br": "Brawl",
           "re": "Reason", "fa": "Faith", "ga": "Gauntlets", "ba": "Ballista", "bs": "Beaststone",
           "ds": "Dragonstone", "sk": "Strike", "sp": "Spear", "ar": "Art"}
WEAPON_OVERRIDES = {"fe14": {"da": "Dagger"}, "fe17": {"sp": "Special"}, "fewa": {"st": "Stone"}}
# Proficiencies that aren't weapons (Three Houses, Fortune's Weave...).
OTHER_SKILLS = {"au": "Authority", "ri": "Riding", "fl": "Flying", "ha": "Heavy armor",
                "in": "Infantry"}
OTHER_OVERRIDES = {"fe16": {"ar": "Heavy armor"}, "fe18": {"ar": "Heavy armor"}}
NOT_WEAPONS = {"fe16": {"ar"}, "fe18": {"ar"}, "tms": set(WEAPONS) | set(OTHER_SKILLS)}
# Item types in the weapon lists that use another weapon rank ("Katana" uses swords).
ITEM_RANK = {
    "fe14": {"Katana": "Sword", "Naginata": "Lance", "Club": "Axe", "Yumi": "Bow", "Shuriken": "Dagger",
             "Scroll": "Tome", "Rod": "Staff"},
    "fe16": {"Gauntlet": "Brawl", "Black magic": "Reason", "Dark magic": "Reason", "White magic": "Faith"},
    "fewa2": {"Gauntlet": "Brawl"},
    "fe10": {"Crossbow": "Bow"},
}
HEALING = {"Staff", "Faith", "White magic"}
MAGIC = {"Tome", "Anima", "Light", "Dark", "Fire", "Thunder", "Wind", "Black magic", "White magic",
         "Reason", "Faith"}

EXTRA_RE = re.compile(r"SpotPass|DLC|[Dd]ownloadable|Einherjar|amiibo|Trial Map|Creature Campaign|"
                      r"Outrealm|Anna on the Run|Xenologue|Clear the game|after (?:beating|clearing|completing) the (?:game|main story)|"
                      r"Renown|Paid|Expansion Pass|Logbook|internet|StreetPass|Double Duel|"
                      r"Cindered Shadows|Ashen Wolves|Cipher", re.I)
DIFFICULTY = re.compile(r"^(Hard|Lunatic|Maniac|Hector Hard|.*Hard\b.*|Internal|NPC data|Trial Maps?)$", re.I)

def is_extra(join):
    """Bonus unit (DLC, SpotPass...), unless the note starts with how they join the main story."""
    return bool(EXTRA_RE.search(join or "")) and not re.match(r"\s*Main [Ss]tory", join or "")


ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}


def num(v, growth=False):
    """Number from a stat cell: {{Personal|5|21}} -> 26, {{h|12|...}} -> 12, '—' -> None.

    Growths written "+70" are only part of the rate (Genealogy's children add their
    father's share), so they count as unknown.
    """
    if v is None:
        return None
    if growth and W.plain(v).strip().startswith("+"):
        return None
    m = re.search(r"\{\{\s*[Pp]ersonal\s*\|([^}]*)\}\}", v)
    if m:
        parts = [p for p in m.group(1).split("|") if re.fullmatch(r"\s*[-−]?\d+\s*", p)]
        return sum(int(p.replace("−", "-")) for p in parts) if parts else None
    m = re.match(r"\s*\{\{\s*(?:h|hover|abbr)\s*\|([^|}]*)", v)
    if m:
        v = m.group(1)
    v = W.plain(v).replace("−", "-")
    m = re.search(r"-?\d+", v)
    return int(m.group(0)) if m else None


def rank(v):
    v = re.sub(r"\{\{\s*(?:h|hover|abbr)\s*\|([^|}]*)\|[^}]*\}\}", r"\1", v or "")
    v = W.plain(v)
    m = re.search(r"(?<![A-Za-z])(SS|[SABCDE]\+?|Pr)(?![A-Za-z0-9])|★", v)
    if m:
        return m.group(0)
    return "✓" if v.strip() and v.strip() not in ("—", "-", "–", "N/A") else ""


def slug(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = s.lower().replace("&", "and")
    s = re.sub(r"[’'`]", "", s)
    s = re.sub(r"[^a-z0-9à-ÿ]+", "-", s).strip("-")
    return s


def clean_text(s):
    """Plain text from wikitext, keeping what hover and name templates show."""
    s = s or ""
    for _ in range(3):
        s = re.sub(r"\{\{\s*(?:h|hover|abbr|nowrap|nwh|tooltip)\s*\|([^|{}]*)(?:\|[^{}]*)?\}\}", r"\1", s, flags=re.I)
        s = re.sub(r"\{\{\s*([A-Z][^|{}=]*?)\s*\}\}", r"\1", s)  # {{Azure Gleam}} -> Azure Gleam
        s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    s = html.unescape(W.plain(s))
    return re.sub(r"\s+", " ", s).strip()


# Games whose unnumbered chapters belong to a later part (Mystery of the Emblem's
# Book 2 units are noted "Chapter 5", Book 1 units "Part One, Chapter 3").
DEFAULT_PART = {"fe3": 2}


def join_key(text, key=""):
    """Rough story order from a recruitment note, for sorting."""
    t = text or ""
    if is_extra(t):
        return 9000
    m = re.search(r"Part\s+(I{1,3}|IV|V|One|Two|\d)\b[^.;]*?(Prologue|Chapter\s+(\d+)|Endgame|Final)", t)
    if m:
        p = m.group(1)
        part = int(p) if p.isdigit() else {"One": 1, "Two": 2}.get(p) or ROMAN.get(p, 1)
        sub = int(m.group(3)) if m.group(3) else (0 if m.group(2) == "Prologue" else 99)
        return part * 100 + sub
    m = re.search(r"Act\s+(\d)", t)
    if m:
        return int(m.group(1))
    m = re.search(r"Episode\s+(\d+)", t)
    if m:
        return int(m.group(1))
    if re.search(r"Prologue", t):
        return DEFAULT_PART.get(key, 0) * 100
    m = re.search(r"Chapter\s+(\d+)\s*([A-Za-z]?)", t)
    if m:
        return DEFAULT_PART.get(key, 0) * 100 + int(m.group(1)) + (0.5 if m.group(2).lower() == "x" else 0)
    m = re.search(r"Paralogue\s+(\d+)", t)
    if m:
        return 500 + int(m.group(1))
    if re.search(r"Final|Endgame", t):
        return 990
    return 2000


def section_code(heading):
    h = heading.strip()
    if h in SECTION_ALIASES:
        return SECTION_ALIASES[h]
    m = re.fullmatch(r"\{\{\s*([A-Z0-9]+)\s*\}\}", h)
    return m.group(1) if m else None


def infobox(text):
    for t in W.templates(text):
        if t.name.lower().startswith("character infobox"):
            return t
    return None


# ---- effective-damage groups ("Bonus damage" page) -----------------------------

def parse_table(block):
    """A wikitable as a list of rows of raw cell text (header rows included)."""
    rows, cur = [], None
    for line in block.split("\n"):
        s = line.strip()
        if s.startswith("{|"):
            continue
        if s.startswith("|}"):
            break
        if s.startswith("|-"):
            if cur is not None:
                rows.append(cur)
            cur = []
            continue
        if cur is None:
            cur = []
        if s.startswith("!") or s.startswith("|"):
            body = s[1:]
            sep = "!!" if s.startswith("!") else "||"
            for cell in body.split(sep):
                # drop "style=... |" attribute prefixes
                parts = W._split_top(cell)
                cur.append(parts[-1].strip() if len(parts) > 1 and "=" in parts[0] else cell.strip())
        elif cur:
            cur[-1] += "\n" + line
    if cur:
        rows.append(cur)
    return rows


LINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]*))?\]\]")


def links(s):
    out = []
    for m in LINK_RE.finditer(s):
        if m.group(1).strip().lower().startswith(("file:", "image:")):
            continue
        out.append(html.unescape((m.group(2) or m.group(1)).strip()))
    return out


MOVE_GROUPS = {"feh", "fesh"}
MOVE_NAMES = {"Armor": "Armored", "Armour": "Armored", "Flier": "Flying", "Flyer": "Flying"}
# Class names the wiki writes differently on character pages and the Bonus damage page.
CLASS_ALIASES = {"fe10": {"dragon prince": "black dragon"}}


def parse_classes(cell):
    """Classes in a Bonus damage cell, and the characters a class is limited to:
    "[[Noble]] ([[Alfred]])" means only Alfred's Noble class counts."""
    classes, only = [], {}
    for part in re.split(r"\s*•\s*|<br\s*/?>", cell):
        q = re.search(r"\(([^()]*)\)\s*$", part)
        head = part[:q.start()] if q else part
        names = []
        for m in LINK_RE.finditer(head):
            target, label = m.group(1).strip(), (m.group(2) or "").strip()
            if target.lower().startswith(("file:", "image:")):
                continue
            names += [html.unescape(n) for n in (label or target, re.sub(r"\s*\(.*\)$", "", target)) if n]
        # "Additionally, [[Corrin]] and their children retain their dragon weakness when
        # reclassed": these are characters, matched by name in unit_groups.
        for n in dict.fromkeys(names):
            classes.append(n)
            if q and LINK_RE.search(q.group(1)):
                only[n] = links(q.group(1))
    return list(dict.fromkeys(classes)), only


def parse_weapons(cell):
    """Weapons in a Bonus damage cell; "All bows except the Emblem Bow" gives the
    weapon type and its exceptions."""
    weapons, excepts = [], []
    for part in re.split(r"\s*•\s*|<br\s*/?>", cell):
        if re.search(r"\bexcept\b", part):
            a, b = re.split(r"\bexcept\b", part, maxsplit=1)
            weapons += links(a)
            excepts += links(b) or [re.sub(r"^the\s+", "", clean_text(b))]
        else:
            weapons += links(part)
    return [w for w in dict.fromkeys(weapons) if w not in excepts], list(dict.fromkeys(excepts))


def effective_groups():
    real, text = W.pages(["Bonus damage"])["Bonus damage"]
    heads = W.headings(text)
    titles = {g[2].lower(): g[0] for g in GAMES}
    out = defaultdict(list)
    for i, (off, lv, h) in enumerate(heads):
        name = W.plain(h).strip().lower()
        key = titles.get(name)
        if not key:
            continue
        end = next((o for o, l2, _ in heads[i + 1:] if l2 <= lv), len(text))
        sect = text[off:end]
        t0 = sect.find("{|")
        if t0 < 0:
            continue
        for row in parse_table(sect[t0:]):
            if len(row) < 3 or "Unit type" in row[0] or "Classes" in row[1]:
                continue
            g0 = re.sub(r"\[\[(?:File|Image):[^\]]*\]\]|\{\{[^{}]*\}\}|<wbr>", "", row[0])
            g0 = re.sub(r"^\s*\d+px(\|[^\s]*)?\s*", "", W.plain(g0))
            group = html.unescape(re.sub(r"\s+", " ", g0).strip())
            if key == "feh":
                # Heroes: the second column lists the effective weapons; the third lists
                # skills that cancel the weakness, which don't count here.
                (weapons, excepts), classes, only = parse_weapons(row[1]), [group], {}
            elif key == "fesh":
                # Shadows: effective weapons, then effective magic skills.
                w1, e1 = parse_weapons(row[1])
                w2, e2 = parse_weapons(row[2])
                weapons, excepts, classes, only = w1 + w2, e1 + e2, [group], {}
            else:
                classes, only = parse_classes(row[1])
                weapons, excepts = parse_weapons(row[2])
            note = clean_text(row[2]) if key not in MOVE_GROUPS and re.search(r"\bAll\b", row[2]) else ""
            if group and classes:
                g = {"name": group, "classes": classes, "weapons": weapons, "note": note}
                if excepts:
                    g["except"] = excepts
                if only:
                    g["only"] = only
                out[key].append(g)
    return out


def sing(s):
    s = str(s).lower().strip()
    return s[:-3] + "f" if s.endswith("ves") else s[:-1] if s.endswith("s") else s


def class_keys(name):
    """Ways of writing a class name, so "Dragon Tribe (Red)" meets "Red Dragon",
    "Falconknight" meets "Falcon Knight" and "Axe Armor" meets "Armored Axe"."""
    n = (name or "").lower().strip()
    if not n:
        return set()
    forms = {n, re.sub(r"\s*\(.*\)$", "", n)}
    m = re.search(r"\(([^)]+)\)", n)
    if m:
        forms |= {m.group(1).strip(), m.group(1).strip() + " " + n.split()[0]}
    out = set()
    for f in forms:
        f = f.replace("armored", "armor")
        out |= {f, re.sub(r"[^a-z]", "", f), " ".join(sorted(f.split()))}
    return out


def weapon_words(unit):
    return [sing(re.sub(r"\s*\(.*\)$", "", w)) for w in unit["ranks"]]


def unit_groups(key, unit, groups):
    """Indexes of the effective-damage groups a unit belongs to."""
    keys = class_keys(unit["cls"]) | class_keys(unit.get("classlink"))
    alias = CLASS_ALIASES.get(key, {}).get((unit["cls"] or "").lower())
    if alias:
        keys |= class_keys(alias)
    names = {unit["name"], unit["page"], re.sub(r"\s*\(.*\)$", "", unit["page"])}
    words = weapon_words(unit)
    move = sing(unit.get("move") or "")
    out = []
    for i, g in enumerate(groups):
        hit = False
        if key not in MOVE_GROUPS:
            for c in g["classes"]:
                only = g.get("only", {}).get(c)
                if only and not names & set(only):
                    continue
                if class_keys(c) & keys or c in names:
                    hit = True
                    break
        gname = sing(g["name"])
        m = re.match(r"(.+?)[- ](?:wielder|user)$", gname)
        gweapon = m.group(1) if m else gname if key in MOVE_GROUPS else None
        if gweapon and any(w == gweapon or w.endswith(" " + gweapon) for w in words):
            hit = True
        if key in MOVE_GROUPS and move and move in gname:
            hit = True
        if hit:
            out.append(i)
    return out


# ---- weapons ("List of weapons in ..." pages) ----------------------------------

COLS = {"weapon": "name", "name": "name", "item": "name", "type": "type", "level": "rank",
        "rank": "rank", "weapon level": "rank", "might": "mt", "mt": "mt", "weight": "wt", "wt": "wt",
        "hit": "hit", "crit": "crt", "range": "rng", "rng": "rng", "uses": "uses",
        "durability": "uses", "worth": "worth", "price": "worth", "cost": "worth"}


def weapons_for(title, key=None):
    page = "List of weapons in " + title
    got = W.pages([page]).get(page)
    if not got:
        return []
    text = got[1]
    heads = W.headings(text)
    out = []
    for m in re.finditer(r"\{\|", text):
        block = text[m.start():]
        rows = parse_table(block)
        hi = next((i for i, r in enumerate(rows[:3])
                   if any(W.plain(c).lower().strip() in ("might", "mt") for c in r)), None)
        if hi is None:
            continue
        header = [W.plain(c).lower().strip() for c in rows[hi]]
        rows = rows[hi:]
        cols = [COLS.get(h) or ("note" if re.search(r"effect|note", h) else None) for h in header]
        section = W.plain(W.section_at(heads, m.start()) or "")
        for row in rows[1:]:
            if len(row) < len(cols) - 1:
                continue
            w = {}
            for c, cell in zip(cols, row):
                if not c:
                    continue
                if c == "name":
                    ls = [x for x in links(cell) if not x.lower().startswith(("file:", "image:"))]
                    w["name"] = ls[0] if ls else W.plain(cell).split("\n")[0]
                elif c == "type":
                    t = W.plain(re.sub(r"\{\{[^}]*\}\}", "", cell)).strip()
                    if not t:
                        m2 = re.search(r"\{\{\s*([A-Za-z]+?)(?:\d+|GBA|DS|SNES|WA)?\s*\}\}", cell)
                        t = m2.group(1) if m2 else ""
                    w["type"] = t or section.rstrip("s")
                elif c == "note":
                    w["note"] = W.plain(re.sub(r"\{\{nwh\}\}", "", cell)).replace("\n", " ")[:220]
                elif c == "rank":
                    w["rank"] = W.plain(cell).strip()
                else:
                    w[c] = W.plain(cell).strip()
            if w.get("name"):
                if not w.get("type"):
                    w["type"] = section.rstrip("s") if section else ""
                rank_type = ITEM_RANK.get(key, {}).get(w["type"])
                if rank_type:
                    w["kind"], w["type"] = w["type"], rank_type
                if w.get("uses") and "{{" in w["uses"]:
                    w["uses"] = "—"
                out.append(w)
    return out


# ---- portraits the stat blocks don't name -----------------------------------------
# Fortune's Weave, Warriors and some Shadows stat blocks have no portrait field; the
# files are in the game's portrait category as "Portrait <name> <code>.png".
PORTRAIT_CATS = {"fe18": ("Fortune's Weave portraits", "fe18"), "fewa": ("Warriors portraits", "fewa"),
                 "fesh": ("Shadows portraits", "fesh"), "feh": ("Heroes portraits", "feh"),
                 "fe17": ("Engage portraits", "fe17")}
# Which file style each game's tiles use: Fortune's Weave's square "Medium portrait" busts
# (its plain "Portrait" files are tall full-body art), Engage's and Shadows' small portraits.
# Warriors only has full-body art, so its tiles crop to the face like Heroes ("artCrop").
PORTRAIT_STYLES = {"fe18": ["medium portrait", "portrait", "small portrait"],
                   "fe17": ["small portrait", "portrait"], "fesh": ["small portrait", "portrait"]}
ART_CROP = {"feh", "fewa"}
NOT_MAIN_ART = re.compile(r"\b(alt colou?r|shadow|dress up|costume|bond ring|celebration|r)\b")


def portrait_norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s.replace(":", " ").replace("_", " ")).strip()


def find_portrait(key, name, files_of):
    """The best file for a name in a game's portrait category: "Portrait <name> <code>.png",
    then the small one, then the shortest other match ("Portrait tobias 02 fe18.png",
    "Small portrait julia girl divided fesh.png"), skipping alternate colours and costumes."""
    if key not in PORTRAIT_CATS:
        return None
    files = files_of(key)
    code = PORTRAIT_CATS[key][1]
    n = portrait_norm(name)
    by_norm = {portrait_norm(f): f for f in files}
    styles = PORTRAIT_STYLES.get(key, ["portrait", "small portrait"])
    for style in styles:
        if f"{style} {n} {code}.png" in by_norm:
            return by_norm[f"{style} {n} {code}.png"]
    for style in styles:  # "Medium portrait tobias 02 fe18.png", "Small portrait julia girl divided fesh.png"
        rx = re.compile(rf"^{style} {re.escape(n)} (.+) {code}\.png$")
        other = [(len(f), f) for nf, f in by_norm.items() if (m := rx.match(nf)) and not NOT_MAIN_ART.search(m.group(1))]
        if other:
            return min(other)[1]
    return None


def fill_portraits(per_game):
    """Portraits for units whose stat block names none. Heroes entries with no Heroes art yet
    use the character's art from another game: Engage for its Emblems, or the game the
    character comes from (Catania, Rose); "imgFrom" says which."""
    cache = {}
    files_of = lambda k: cache.setdefault(k, [re.sub(r"^File:", "", t) for t in W.category_members(PORTRAIT_CATS[k][0], ns="6")])
    game_name = {g[0]: g[2] for g in GAMES}
    for key, units in per_game.items():
        for u in units:
            if not u.get("portrait") or (key == "fe18" and u["portrait"].lower().startswith("portrait ")):
                f = find_portrait(key, u["name"], files_of)
                if f:
                    u["portrait"] = f
    by_page = {}
    for key, units in per_game.items():
        if key != "feh":
            for u in units:
                if u.get("portrait"):
                    by_page.setdefault(u["page"], (key, u["portrait"]))
    for u in per_game["feh"]:
        if u.get("portrait"):
            continue
        m = re.match(r"Emblems? (.+?)(?:,| and |$)", u["name"])
        if m:  # Engage's Emblem Lyn: "Portrait lyn fe17.png"; the Three Houses trio: Edelgard's
            f = find_portrait("fe17", m.group(1), files_of)
            if f:
                u["portrait"], u["imgFrom"] = f, game_name["fe17"]
        elif u["page"] in by_page:
            k, f = by_page[u["page"]]
            u["portrait"], u["imgFrom"] = f, game_name[k]


# ---- Fortune's Weave stats the wiki doesn't have yet ---------------------------
FAN_STATS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fe18_fan_stats.json")


def fan_stats(units):
    """Fill wiki-less Fortune's Weave units from a fan guide (tools/fe18_fan_stats.json).
    Only units the wiki has no stats for; the page marks them as fan-guide numbers."""
    data = json.load(open(FAN_STATS, encoding="utf-8"))
    fan, adj = data["units"], data.get("classAdjusted", {})
    gmods, smods = data.get("classGrowths", {}), data.get("classStatMods", {})
    for u in units:
        if not u.get("nostats"):
            continue
        f = fan.get(u["page"])
        if f:
            base = dict(f["base"])
            if smods.get(f["cls"], {}).get("mov"):
                base["Mov"] = smods[f["cls"]]["mov"]
            u.update(cls=f["cls"], lv=f["lv"], base=base, grow=dict(f["growth"]),
                     fan="Stats from the fortunesweave.co.uk fan guide; the wiki has none yet")
            u["join"] = u["join"] or f.get("join", "")
            u.pop("nostats")
            continue
        g = adj.get(u["page"])
        if g:
            # The guide's stats and KeenGamer's growths leave out the class; the wiki's numbers
            # include it, so add the class's stat bonus and growth modifier.
            sm, gm = smods[g["cls"]], gmods[g["cls"]]["mods"]
            base = {k: v + (sm["mods"].get(k) or 0) for k, v in g["base"].items()}
            if sm.get("mov"):
                base["Mov"] = sm["mov"]
            grow = {k: (v + gm[k] if gm.get(k) is not None else None) for k, v in g["personal"].items()}
            partly = any(sm["mods"].get(k) is None for k in g["base"])
            u.update(cls=g["cls"], lv=g["lv"], base=base, grow=grow,
                     fan="Base stats from the fortunesweave.co.uk fan guide plus the class's stat bonus"
                         + (" (partly unknown, so some may be a point or two low)" if partly else "")
                         + "; growth rates from KeenGamer plus the class's modifier. The wiki has none yet")
            u["join"] = u["join"] or g.get("join", "")
            u.pop("nostats")


# ---- weapons for Heroes, Shadows and Tokyo Mirage Sessions ---------------------
# These games have no "might/hit" weapon table, so each gets its own reader.
# Picker columns per game: [field, label, "num" (always shown) or "cls" (hidden on phones)].
ITEM_COLS = {"feh": [["mt", "Mt", "num"], ["rng", "Rng", "num"], ["sp", "SP", "cls"]],
             "fesh": [["rank", "Rarity", "cls"], ["atk", "Atk", "num"], ["hp", "HP", "num"]],
             "tms": [["atk", "Atk", "num"]]}
# Heroes weapon types that every colour can use ("Bow" fits a Red bow user).
ANY_COLOUR = {"feh": ["Bow", "Dagger", "Breath", "Beast"]}


def note_text(v, limit=200):
    v = re.sub(r"\{\{\w+FEH\}\}\s*", "", v or "")  # icons: "{{BreathFEH}} dragon units"
    t = W.plain(clean_text(re.sub(r"<br\s*/?>", " ", v))).replace("\u2060", "")
    t = re.sub(r"\s+", " ", t).strip()
    return t if len(t) <= limit else t[:limit - 1].rstrip() + "…"


def feh_items(units):
    """Every weapon some hero starts with, with stats from its "WeaponDataCell FEH".
    Personal weapons (inherit=n) carry "only": the heroes who have them."""
    want = defaultdict(set)
    for u in units:
        for n, pg in u.get("_wp", []):
            want[(n, pg)].add(u["id"])
    got = W.pages(sorted({pg for _, pg in want}))
    pages_of = defaultdict(set)
    for n, pg in want:
        pages_of[n].add(pg)
    out = []
    for (n, pg), ids in sorted(want.items()):
        real, text = got.get(pg) or (None, "")
        cells = [t for t in W.templates(text) if t.name.strip() == "WeaponDataCell FEH"]
        mine = [t for t in cells if (clean_text(t.params.get("skill") or "").strip() or real) == n]
        mine.sort(key=lambda t: (t.params.get("refine") or "").strip() not in ("", "Unrefined"))
        if not mine:
            continue
        t = mine[0].params
        typ = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", (t.get("type") or "").strip()).capitalize()
        it = {"name": pg if len(pages_of[n]) > 1 and pg != n else n, "type": typ,
              "mt": W.plain(t.get("mt") or "").strip(), "rng": W.plain(t.get("rng") or "").strip(),
              "sp": W.plain(t.get("sp") or "").strip(), "note": note_text(t.get("notes"))}
        if (t.get("inherit") or "").strip().lower() == "n":
            it["only"] = sorted(ids)
        out.append(it)
    return out


FESH_TYPES = {"Swords": "Sword", "Lances": "Lance", "Axes": "Axe", "Claws": "Claws", "Tomes": "Tome",
              "Staves": "Staff", "Bows": "Bow", "Stones": "Stone"}


def fesh_items(units):
    """Shadows' weapon list: rarity, and the HP/Atk bonus in the plain "(-)" column.
    8-star weapons for one character say "([[Dietrich]] only)" or "(... exclusive)"."""
    title = "List of weapons in Fire Emblem Shadows"
    got = W.pages([title]).get(title)
    if not got:
        return []
    text = got[1]
    heads = W.headings(text)
    ids = {u["name"]: u["id"] for u in units}
    out = []
    for m in re.finditer(r"\{\|", text):
        rows = parse_table(text[m.start():])
        hi = next((i for i, r in enumerate(rows[:3]) if any(W.plain(c).strip().lower() == "rarity" for c in r)), None)
        if hi is None:
            continue
        typ = FESH_TYPES.get(W.plain(W.section_at(heads, m.start()) or "").strip())
        for row in rows[hi + 1:]:
            if len(row) < 6 or not typ:
                continue
            small = re.search(r"<small>(.*?)</small>", row[0], re.S)
            name = W.plain(re.sub(r"<small>.*?</small>|<br\s*/?>", "", row[0], flags=re.S)).strip()
            if not name:
                continue
            rar = re.search(r"\d+", W.plain(row[1].split("|")[-1]))
            base = W.plain(row[2].replace("<br>", " "))
            hp, atk = (re.search(rf"{k} \+?(\d+)%", base) for k in ("HP", "Atk"))
            skill = note_text(re.sub(r"<small>", " — ", row[5])) if W.plain(row[5]).strip() not in ("--", "—", "") else ""
            it = {"name": name, "type": typ, "rank": f"★{rar.group(0)}" if rar and rar.group(0) != "0" else "",
                  "atk": f"+{atk.group(1)}%" if atk else "", "hp": f"+{hp.group(1)}%" if hp else "", "note": skill}
            only = [ids[x] for x in links(small.group(1))] if small else []
            if only and all(only):
                it["only"] = only
            out.append(it)
    return out


def tms_items(units):
    """Tokyo Mirage Sessions' Carnages: stats from Module:Carnage/Data, owners from the
    "Carnages in Tokyo Mirage Sessions ♯FE/<character>" pages."""
    mod = W.pages(["Module:Carnage/Data"]).get("Module:Carnage/Data")
    if not mod:
        return []
    data = {}
    for name, body in re.findall(r'\["([^"]+)"\]\s*=\s*\{(.*?)\n\t\}', mod[1], re.S):
        data[name] = {k: v.strip('"') for k, v in re.findall(r'(\w+)\s*=\s*("[^"]*"|-?\d+)', body)}
    subs = W.pages([f"Carnages in Tokyo Mirage Sessions ♯FE/{u['page']}" for u in units])
    out, seen = [], set()
    for u in units:
        got = subs.get(f"Carnages in Tokyo Mirage Sessions ♯FE/{u['page']}")
        if not got:
            continue
        for name in re.findall(r"\{\{\s*CarnageTMS\s*\|\s*([^|}]+?)\s*[|}]", got[1]):
            d = data.get(name)
            if not d or name in seen:
                continue
            seen.add(name)
            skills = [d[f"skill{i}"] for i in range(1, 6) if d.get(f"skill{i}")]
            note = "Skills: " + ", ".join(skills) if skills else ""
            out.append({"name": name, "type": d.get("type", "").capitalize(), "atk": d.get("atk", ""),
                        "note": note_text(note + (". " if note and d.get("description") else "") + d.get("description", "")),
                        "skills": skills, "only": [u["id"]]})
    return out


# ---- units ---------------------------------------------------------------------

def stat_values(tpl, key, suffix=""):
    vals = {}
    skip = STAT_SKIP.get(key, set())
    for label, keys in STATS:
        for k in keys:
            if k in skip:
                continue
            if k + suffix in tpl.params:
                vals[label] = num(tpl.params[k + suffix], growth=bool(suffix))
                break
    return vals


GENERIC_HEADING = re.compile(r"^(Starting stats|Role|Playable|Base stats|Stats|Growth|Personal growth)", re.I)


def block_label(tpl, hs):
    """What a stat block is for: the headings above it inside the game's section
    (''Conquest'', SpotPass...) and its tab label ("Chapter 7 onward", "Hard")."""
    top = max((o for o, l2, _ in hs if l2 == 2 and o < tpl.start), default=-1)
    path = {}
    for o, lv, h in hs:
        if top < o < tpl.start and lv >= 3:
            path = {k: v for k, v in path.items() if k < lv}
            path[lv] = h
    parts = [clean_text(h) for _, h in sorted(path.items())]
    parts = [x for x in parts if x and not GENERIC_HEADING.match(x)]
    tab = tab_label(tpl)
    if tab:
        parts.append(tab)
    return " ".join(parts)


def pick_template(cands):
    """Of several CharStats blocks for one game, the one for normal play: unlabelled
    or Normal first, then route or chapter blocks, then hard modes, then bonus
    content; among equals the one with the most numbers filled in."""
    def score(c):
        tab = c[1] or ""
        if not tab:
            s = 0
        elif EXTRA_RE.search(tab):
            s = 6
        elif DIFFICULTY.match(tab) or re.search(r"\b(Hard|Lunatic|Maniac)\b", tab):
            s = 5
        elif re.search(r"^(Normal|Main [Ss]tory|Normal/.*|In-game|Playable)$", tab):
            s = 1
        else:
            s = 2
        if is_extra(clean_text(c[0].get("recruit") or "")):
            s = max(s, 6)
        filled = sum(1 for v in stat_values(c[0], "").values() if v is not None)
        return (s, -filled)
    return min(enumerate(cands), key=lambda ic: (score(ic[1]), ic[0]))[1]


def tab_label(tpl):
    p = tpl.parent
    while p is not None:
        if p.name.strip().lower() == "tab" and tpl.parent_key and tpl.parent_key.startswith("content"):
            n = tpl.parent_key[len("content"):]
            return clean_text(p.get("tab" + n))
        tpl = p
        p = p.parent
    return ""


def unit_from(key, page_title, tpl, all_tabs, info, code):
    p = tpl.params
    if key == "feh":
        name = clean_text(p.get("name") or p.get("character") or page_title)
    else:
        # The stat block's own name: Fates' Odin, not his page title "Owain".
        name = clean_text(p.get("character") or "") or page_title
        name = re.sub(r"\s*\((?:[^)]*)\)$", "", name)
    if key != "feh":
        # Fates' "Owain" page holds Odin, Echoes' "Camus" holds Zeke, Thracia's
        # "Brigid" holds Eyvel: the portrait file has the name used in the game.
        pm = re.match(r"(?:Small[ _])?Portrait[ _]([^ _.]+)", W.file_name(p.get("portrait", "")), re.I)
        flat = lambda x: re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode().lower())
        if pm and flat(pm.group(1)) and flat(pm.group(1)) != flat(name.split()[0] if name.split() else ""):
            name = pm.group(1).capitalize()
    cls = clean_text(p.get("class", "")).split("\n")[0]
    cls = re.sub(r"\s*\{\{.*", "", cls).strip()
    base = stat_values(tpl, key)
    grow = stat_values(tpl, key, "_gr" if key == "feh" else "1")
    ranks, other = {}, {}
    not_w = NOT_WEAPONS.get(key, set())
    wl = {**WEAPONS, **WEAPON_OVERRIDES.get(key, {})}
    ol = {**OTHER_SKILLS, **OTHER_OVERRIDES.get(key, {})}
    for k, v in p.items():
        if not re.fullmatch(r"[a-z]{2}", k):
            continue
        r = rank(v)
        if not r:
            continue
        if k in wl and k not in not_w:
            ranks[wl[k]] = r
        elif k in ol:
            other[ol[k]] = r
    if key in MOVE_GROUPS and p.get("wpntype"):
        # Shadows writes colours too ("Sword (red)"); the weapon type is what matters here.
        w = re.sub(r"\s*\(.*\)$", "", clean_text(p["wpntype"])).strip().capitalize()
        if w:
            ranks[w] = "✓"
    recruit = clean_text(p.get("recruit", ""))[:240]
    portrait = W.file_name(p.get("portrait", ""))
    u = {"name": name, "page": page_title, "cls": cls, "lv": num(p.get("lv") or p.get("lvl")),
         "base": base, "grow": grow, "ranks": ranks, "skills": other, "join": recruit,
         "portrait": portrait, "tabs": all_tabs}
    if p.get("classlink"):
        u["classlink"] = clean_text(p["classlink"])
    mv_raw = p.get("unittype") or p.get("movetype")
    if key in MOVE_GROUPS and mv_raw:
        mv = clean_text(mv_raw).strip().capitalize()
        u["move"] = MOVE_NAMES.get(mv, mv)
    if key == "feh":
        # The hero's own weapons; weaponNid/link/article name the page when the name is shared
        # (Falchion -> "Falchion (Valentia)").
        u["_wp"] = [(clean_text(p[f"weapon{i}"]).strip(),
                     clean_text(p.get(f"weapon{i}id") or p.get(f"weapon{i}link") or p.get(f"weapon{i}article")
                                or p[f"weapon{i}"]).strip())
                    for i in range(1, 6) if (p.get(f"weapon{i}") or "").strip()]
        # in-game portrait: "Portrait abel the panther feh.png" (158px, no thumbnail needed)
        u["portrait"] = "Portrait " + re.sub(r"\s+", " ", name.replace(":", " ")).strip().lower() + " feh.png"
    if info and key == "fe14":
        # Fates children: the paralogue comes from their fixed parent ("[[Odin]] <small>(father)</small>")
        m = re.search(r"\[\[([^\]|]+)(?:\|[^\]]*)?\]\]\s*<small>\((?:father|mother|parent)\)",
                      info.get("family") or "")
        if m and re.match(r"\s*Paralogue", recruit):
            u["parent"] = clean_text(m.group(1))
    if info:
        g = W.plain(info.get("gender")).lower()
        u["sex"] = "F" if g.startswith("female") else "M" if g.startswith("male") else ""
    return u


SUPPORT_KEY = re.compile(r"(?:support|partner|char)[a-z]?\d+")
MAIN_RE = re.compile(r"\{\{\s*Main\s*\|([^|{}]+)", re.I)


def supports_section(text, short, title, code):
    """(partner names, support subpages) for one game from a character page's
    ==Supports== section, which has a ===''Game''=== heading per game, or from a
    ===Supports=== heading inside the game's own section (Thracia 776)."""
    hs = W.headings(text)
    is_sup = lambda h: clean_text(h).strip("= ").lower() == "supports"
    start = next((o for o, lv, h in hs if lv == 2 and is_sup(h)), None)
    if start is None:
        game = next((o for o, lv, h in hs if lv == 2 and section_code(h) == code), None)
        start = next((o for o, lv, h in hs if lv == 3 and is_sup(h) and game is not None and o > game and
                      not any(lv2 == 2 and game < o2 < o for o2, lv2, _ in hs)), None)
        if start is None:
            return set(), []
        end = next((o for o, lv, h in hs if lv <= 3 and o > start), len(text))
        subs = []
    else:
        end = next((o for o, lv, h in hs if lv == 2 and o > start), len(text))
        subs = [(o, clean_text(h)) for o, lv, h in hs if lv == 3 and start < o < end]
    if subs:
        want = {short.lower(), title.lower()}
        seg = None
        for i, (o, h) in enumerate(subs):
            if h.lower() in want:
                seg = text[o:subs[i + 1][0] if i + 1 < len(subs) else end]
                break
        if seg is None:
            return set(), []
    else:
        seg = text[start:end]  # one game only
    names = set()
    for t in W.templates(seg):
        if re.match(r"Support(Sys|Bond)", t.name):
            for k, v in t.params.items():
                if SUPPORT_KEY.fullmatch(k):
                    n = clean_text(v)
                    if n:
                        names.add(re.sub(r"\s*\(.*\)$", "", n))
    mains = [m.group(1).strip() for m in MAIN_RE.finditer(seg)]
    return names, [m for m in mains if m.endswith("/Supports")][:1]


def subpage_partners(text):
    """Partner names on a "<name>/Supports" page: one ==heading== per partner."""
    out = set()
    for o, lv, h in W.headings(text):
        if lv == 2:
            n = re.sub(r"\s*\((?:M|F|male|female)\)\s*$", "", clean_text(h), flags=re.I).strip()
            if n:
                out.add(n)
    return out


# Routes (or houses) a unit can be in.
# key, name, pattern for stat-block labels (headings and tabs), pattern for join notes.
ROUTES = {
    "fe7": [("lyn", "Lyn's tale", r"Lyn", None),
            ("eliwood", "Eliwood's tale", r"Eliwood", None),
            ("hector", "Hector's tale", r"Hector", None)],
    "fe8": [("eirika", "Eirika's route", r"Eirika", r"Eirika's route"),
            ("ephraim", "Ephraim's route", r"Ephraim", r"Ephraim's route")],
    "fe14": [("birthright", "Birthright", r"Birthright", r"Birthright"),
             ("conquest", "Conquest", r"Conquest", r"Conquest"),
             ("revelation", "Revelation", r"Revelation", r"Revelation")],
    "fe16": [("eagles", "Black Eagles", r"Black Eagles|Crimson Flower", None),
             ("lions", "Blue Lions", r"Blue Lions|Azure Moon", None),
             ("deer", "Golden Deer", r"Golden Deer|Verdant Wind", None)],
    "fewa2": [("scarlet", "Scarlet Blaze", r"Scarlet Blaze", r"Scarlet Blaze"),
              ("azure", "Azure Gleam", r"Azure Gleam", r"Azure Gleam"),
              ("golden", "Golden Wildfire", r"Golden Wildfire", r"Golden Wildfire")],
    # Branching chapters: (key, name, -, -, split, letter). Routes in one split
    # exclude each other; separate splits combine (Binding Blade: 11B then 20A is fine).
    "fe5": [("16a", "Chapters 16A–17A", None, None, 0, "A"),
            ("16b", "Chapters 16B–17B", None, None, 0, "B")],
    "fe6": [("10a", "Chapters 10A–11A", None, None, 0, "A"),
            ("10b", "Chapters 10B–11B", None, None, 0, "B"),
            ("ilia", "Ilia route (19A–20A)", None, None, 1, "A"),
            ("sacae", "Sacae route (19B–20B)", None, None, 1, "B")],
}
# Which split each branching chapter number belongs to.
SPLIT_CHAPTERS = {"fe5": {16: 0, 17: 0}, "fe6": {10: 0, 11: 0, 19: 1, 20: 1}}
ROUTE_LABEL = {"fe16": "Starting house", "fewa2": "Route"}
# Three Houses: most students can be recruited into another house, so the house is
# where they start, not a limit on who can be on a team together.
SOFT_ROUTES = {"fe16"}
# Where a stat block from before the route split carries on. Fates' prologue is
# spent in Hoshido, so its prologue units carry on into Birthright (Rinkah, Kaze,
# Sakura) unless the note says otherwise (Gunter). Elsewhere: every route.
PRE_SPLIT = {"fe14": 0}


def fe7_routes(join):
    """Blazing Blade: Lyn's tale is chapters 1–10; later notes say "18E/19H",
    "25H" or "Hector's tale" when a unit joins in one tale only."""
    m = re.search(r"Chapter\s+(\d+)", join)
    if not m or int(m.group(1)) <= 10:
        return None
    e = re.search(r"\d+x?E\b|Eliwood's [Tt]ale|Eliwood [Mm]ode", join)
    h = re.search(r"\d+x?H\b|Hector's [Tt]ale|Hector [Mm]ode", join)
    if e and not h:
        return [1]
    if h and not e:
        return [2]
    return [1, 2]


def split_routes(key, rs, join):
    """Thracia 776 and The Binding Blade: "Chapter 16A" means the A branch only;
    a note naming both branches ("Chapter 10A/Chapter 11B") means either."""
    letters = defaultdict(set)
    for n, letter in re.findall(r"(\d+)([AB])\b", join):
        sp = SPLIT_CHAPTERS[key].get(int(n))
        if sp is not None:
            letters[sp].add(letter)
    out = [i for sp, ls in letters.items() if len(ls) == 1
           for i, r in enumerate(rs) if r[4] == sp and r[5] in ls]
    return sorted(out) or None


def routes_for(key, unit):
    rs = ROUTES.get(key)
    if not rs:
        return None
    join = unit["join"]
    if key in SPLIT_CHAPTERS:
        return split_routes(key, rs, join)
    if key == "fe16":
        m = (re.search(r"joining the (Black Eagles|Blue Lions|Golden Deer)", join) or
             re.search(r"if the (Black Eagles|Blue Lions|Golden Deer) (?:are|is) not chosen", join))
        hit = [i for i, r in enumerate(rs) if m and re.search(r[2], m.group(1))]
        return hit or None
    per = [{i for i, r in enumerate(rs) if re.search(r[2], lab)} for lab in unit.get("labels") or []]
    if any(per):
        got = set().union(*per)
        if not all(per):  # a block from before the split
            pre = PRE_SPLIT.get(key)
            if pre is None:
                return None
            if not re.search(r"does not return in the %s" % rs[pre][1], unit.get("alljoin", "")):
                got.add(pre)
        return sorted(got)
    if key == "fe7":
        return fe7_routes(join)
    hit = [i for i, r in enumerate(rs) if r[3] and re.search(r[3], join)]
    return hit or None


def find_blocks(key, code, sources):
    found = []
    for src_title, src_text in sources:
        hs = W.headings(src_text)
        game_headings = any(section_code(h) for _, lv, h in hs if lv == 2)
        for tpl in W.templates(src_text):
            if not tpl.name.startswith("CharStats"):
                continue
            if key == "feh":
                if tpl.name.strip() != "CharStats FEH":
                    continue
            elif section_code(W.section_at(hs, tpl.start)) != code:
                # "/Stats" subpages without game headings: go by the template's name
                if game_headings or tpl.name.split()[-1] != code:
                    continue
            found.append((tpl, block_label(tpl, hs)))
    return found


def build():
    os.makedirs(OUT, exist_ok=True)
    groups = effective_groups()
    games_index = []
    # which pages belong to which game ("Corrin/Stats" and the like are read with their page)
    members = {}
    for key, code, short, title, series, year in GAMES:
        cats = ["Playable characters in " + title] + EXTRA_CATS.get(key, [])
        members[key] = sorted({t for c in cats for t in W.category_members(c) if "/" not in t})
    all_pages = sorted({t for v in members.values() for t in v})
    pg = W.pages(all_pages)
    heroes_sub = W.pages([t + "/Heroes" for t in members["feh"]])
    # Characters whose stats for a game are on a "/Stats" subpage (Fortune's Weave lords...).
    missing = sorted({t for key, code, *_ in GAMES if key != "feh" for t in members[key]
                      if t in pg and not find_blocks(key, code, [pg[t]])})
    stats_sub = W.pages([t + "/Stats" for t in missing]) if missing else {}
    portraits_wanted = set()
    per_game = {}
    support_pages = set()
    for key, code, short, title, series, year in GAMES:
        units, seen_real, seen_heroes = [], set(), set()
        for t in members[key]:
            if t not in pg:
                continue
            real, text = pg[t]
            if real in seen_real:  # two titles for one page (Black Knight -> Zelgius)
                continue
            seen_real.add(real)
            info = infobox(text)
            sources = [(real, text)]
            if key == "feh" and (t + "/Heroes") in heroes_sub:
                sub_real, sub_text = heroes_sub[t + "/Heroes"]
                if sub_real not in seen_heroes:  # "Emblem Corrin/Heroes" redirects to Corrin's
                    seen_heroes.add(sub_real)
                    sources.append((sub_real, sub_text))
            found = find_blocks(key, code, sources)
            if not found and (t + "/Stats") in stats_sub:
                found = find_blocks(key, code, [stats_sub[t + "/Stats"]])
            if not found:
                units.append({"name": re.sub(r"\s*\(.*\)$", "", real), "page": real, "cls": "", "lv": None,
                              "base": {}, "grow": {}, "ranks": {}, "skills": {}, "join": "",
                              "portrait": "", "tabs": [], "nostats": True, "sex": ""})
                continue
            if key == "feh":
                new = [unit_from(key, real, tpl, [], info, code) for tpl, _ in found]
            else:
                tabs = [lab for _, lab in found if lab]
                tpl, lab = pick_template(found)
                u = unit_from(key, real, tpl, tabs, info, code)
                # every block's label; an empty one is a block from before any route split
                u["labels"] = [lab for _, lab in found] if any(lab for _, lab in found) else []
                u["alljoin"] = " ".join(clean_text(t2.get("recruit") or "") for t2, _ in found)
                new = [u]
            if series == "main":
                names, mains = supports_section(text, short, title, code)
                for u in new:
                    u["_sup"], u["_supmain"] = names, mains
                support_pages.update(mains)
            units.extend(new)
        # the same stat block on two pages (Radiant Dawn's Zelgius and Black Knight)
        if key != "feh":
            sig, kept = set(), []
            for u in units:
                k = (u["cls"], u["lv"], tuple(sorted(u["base"].items())))
                real_stats = sum(1 for v in u["base"].values() if v is not None) >= 6
                if real_stats and k in sig:
                    continue
                sig.add(k)
                kept.append(u)
            units = kept
        # a page with no stats that repeats another unit's name (the generic "Anna" page);
        # in Heroes, the character's name before the epithet ("Marth" for "Marth: Altean Prince")
        named = {u["name"] for u in units if not u.get("nostats")}
        if key == "feh":
            named |= {u["name"].split(":")[0] for u in units if not u.get("nostats")}
        units = [u for u in units if not (u.get("nostats") and u["name"] in named)]
        for u in units:
            if not u.get("nostats") and not any(v is not None for v in u["base"].values()):
                u["nostats"] = True  # a class but no numbers (Three Hopes' Balthus...)
        if key == "fe18":
            fan_stats(units)
        per_game[key] = units
    fill_portraits(per_game)
    portraits_wanted = {u["portrait"] for units in per_game.values() for u in units if u.get("portrait")}
    sub_pages = W.pages(sorted(support_pages)) if support_pages else {}
    # Heroes art is used full size (158px); everything else as a 128px thumbnail
    feh_files = {u["portrait"] for u in per_game["feh"] if u.get("portrait") and not u.get("imgFrom")}
    urls = W.image_urls(sorted(portraits_wanted - feh_files), width=128)
    urls.update(W.image_urls(sorted(feh_files)))

    for key, code, short, title, series, year in GAMES:
        units = per_game[key]
        # One attack stat (the GBA games, Gaiden, Mystery, Echoes...): the wiki puts a
        # mage's attack under Mag and everyone else's under Str; show them as one.
        strmag = (any(u["base"].get("Mag") is not None for u in units) and
                  not any(u["base"].get("Str") is not None and u["base"].get("Mag") is not None for u in units))
        if strmag:
            for u in units:
                for d in (u["base"], u["grow"]):
                    if d.get("Str") is None and d.get("Mag") is not None:
                        d["Str"] = d["Mag"]
                    d.pop("Mag", None)
        # ids
        seen = set()
        for u in units:
            base = slug(u["name"]) or slug(u["page"])
            i, uid = 2, base
            while uid in seen:
                uid = f"{base}-{i}"
                i += 1
            seen.add(uid)
            u["id"] = uid
        by_name = defaultdict(list)
        for u in units:
            for n in {u["page"], re.sub(r"\s*\(.*\)$", "", u["page"]), u["name"]}:
                by_name[n].append(u["id"])
        stat_labels = [lab for lab, _ in STATS if any(u["base"].get(lab) is not None for u in units)]
        grow_labels = [lab for lab, _ in STATS if any(u["grow"].get(lab) is not None for u in units)]
        weapon_types = []
        for u in units:
            for w in u["ranks"]:
                if w not in weapon_types:
                    weapon_types.append(w)
        order = list(WEAPONS.values())
        weapon_types.sort(key=lambda w: order.index(w) if w in order else 99)
        other_types = sorted({s for u in units for s in u["skills"]})
        rdefs = ROUTES.get(key, [])
        game_groups = groups.get(key) or groups.get(BORROW.get(key), [])
        # Routes; a Fates child follows their fixed parent, whose paralogue unlocks them.
        route_of = {u["name"]: routes_for(key, u) for u in units}
        by_page = {n: u["name"] for u in units for n in (u["page"], u["name"])}
        for u in units:
            parent = by_page.get(u.get("parent") or "")  # "Arthur (Fates)" -> Arthur
            if parent:
                route_of[u["name"]] = route_of[parent]
        out_units = []
        for u in units:
            names = set(u.pop("_sup", set()))
            for m in u.pop("_supmain", []):
                if m in sub_pages:
                    names |= subpage_partners(sub_pages[m][1])
            sup = sorted({i for n in names for i in by_name.get(n, []) if i != u["id"]})
            rec = {"id": u["id"], "name": u["name"], "page": u["page"], "cls": u["cls"],
                   "lv": u["lv"], "img": urls.get(u["portrait"]) if u.get("portrait") else None,
                   "b": [u["base"].get(s) for s in stat_labels],
                   "g": [u["grow"].get(s) for s in grow_labels],
                   "r": u["ranks"], "join": u["join"], "jk": join_key(u["join"], key)}
            grp = unit_groups(key, u, game_groups)
            if grp:
                rec["grp"] = grp
            if u["skills"]:
                rec["o"] = u["skills"]
            if u.get("sex"):
                rec["sex"] = u["sex"]
            if u.get("move"):
                rec["move"] = u["move"]
            if u.get("nostats"):
                rec["nostats"] = True
            if u.get("fan"):
                rec["fan"] = u["fan"]
            if u.get("imgFrom") and rec["img"]:
                rec["imgFrom"] = u["imgFrom"]
            if is_extra(u["join"]) and not u.get("nostats"):
                rec["extra"] = True
            rt = route_of[u["name"]]
            if rt is not None and len(rt) < len(rdefs):
                rec["routes"] = rt
            if sup:
                rec["sup"] = sup
            out_units.append(rec)
        out_units.sort(key=lambda r: (r["jk"], r["name"]))
        if key == "feh":
            weapons = feh_items(units)
        elif key == "fesh":
            weapons = fesh_items(out_units)
        elif key == "tms":
            weapons = tms_items(out_units)
            # A Carnage that teaches Horseslayer counts as effective against mounted units;
            # each character uses their own Carnages' weapon type.
            for g in game_groups:
                g["weapons"] += [w["name"] for w in weapons if set(w["skills"]) & set(g["weapons"])]
            for rec in out_units:
                rec["r"] = {w["type"]: "✓" for w in weapons if rec["id"] in w["only"]}
            weapon_types = sorted({w["type"] for w in weapons})
        else:
            weapons = weapons_for(title, key) or (
                weapons_for(next(g[3] for g in GAMES if g[0] == BORROW[key]), BORROW[key]) if key in BORROW else [])
        for w in weapons:
            w.pop("skills", None)
        # Promotions and skills (tools/fe_promo.py); descriptions and class weapons only for what's used
        import fe_promo
        gd = fe_promo.game_data(key)
        used_sk, used_cls = set(), set()
        for rec in out_units:
            ud = fe_promo.unit_data(key, rec, (pg.get(rec["page"]) or (None, ""))[1])
            for f in ("promo", "reclass", "sk"):
                if ud.get(f):
                    rec[f] = ud[f]
            used_sk |= {x["name"] for x in rec.get("sk", [])}
            used_cls |= {x["cls"] for x in rec.get("promo", [])}
        game_skills = {n: d for n, d in sorted(gd["skills"].items()) if n in used_sk and d}
        game_classes = {c: {"wpn": gd["classes"][c]["wpn"]} for c in sorted(used_cls)
                        if gd["classes"].get(c, {}).get("wpn")}
        game = {"key": key, "name": short, "title": title, "series": series, "year": year,
                "stats": stat_labels, "growths": grow_labels,
                "strmag": strmag,
                "weapons": weapon_types, "other": other_types,
                "healing": sorted(HEALING), "magic": sorted(MAGIC),
                "routes": [{"key": r[0], "name": r[1], **({"split": r[4]} if len(r) > 4 else {})} for r in rdefs],
                "routesSoft": key in SOFT_ROUTES,
                "routeLabel": ROUTE_LABEL.get(key, "Route"),
                "groups": game_groups,
                "items": weapons,
                "skills": game_skills, "classes": game_classes,
                **({"artCrop": True} if key in ART_CROP else {}),
                **({"itemCols": ITEM_COLS[key]} if key in ITEM_COLS else {}),
                **({"anyColour": ANY_COLOUR[key]} if key in ANY_COLOUR else {}),
                "units": out_units}
        with open(os.path.join(OUT, key + ".json"), "w", encoding="utf-8") as f:
            json.dump(game, f, ensure_ascii=False, separators=(",", ":"))
        games_index.append({"key": key, "name": short, "title": title, "series": series, "year": year,
                            "units": len(out_units),
                            "withStats": sum(1 for u in out_units if not u.get("nostats"))})
        print(f"{key:6s} {len(out_units):4d} units ({games_index[-1]['withStats']} with stats), "
              f"{len(game['groups'])} groups ({sum(1 for u in out_units if u.get('grp'))} units in one), "
              f"{len(weapons)} weapons, {sum(1 for u in out_units if u.get('sup'))} with supports, "
              f"{sum(1 for u in out_units if u.get('promo'))} promote, {sum(1 for u in out_units if u.get('sk'))} with skills, "
              f"strmag={strmag}", file=sys.stderr)
    with open(os.path.join(OUT, "games.json"), "w", encoding="utf-8") as f:
        json.dump({"source": "fireemblemwiki.org (GFDL 1.3)", "games": games_index}, f,
                  ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    build()
