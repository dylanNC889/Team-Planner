"""Promotions and skills for the "modern" games: Awakening (fe13), Fates (fe14),
Echoes: Shadows of Valentia (fe15), Engage (fe17) and Fortune's Weave (fe18).

Reads only the fireemblemwiki.org cache in /root/pokemon-planner/.cache/fe (no network).

  game_data(key)               -> {"classes": {...}, "skills": {...}}
  unit_data(key, unit, text)   -> {"promo": [...], "reclass": [...], "skills": [...]}

Sources, per game:
  classes  "List of classes in <title>" (Changes to, weapon levels, class skills, base stats)
  skills   "List of skills in <title>" (Echoes: the Echoes part of the general "Skills" page;
           Fortune's Weave: no list cached, so the ability names in its class list), plus the
           spells of "List of weapons in <title>" for Echoes and Fortune's Weave
  units    the game's section of the character page (=={{FE13}}== ...): Reclass3DS,
           PromotionGains Auto, CharStats skills=, the "Skill set" / "Spell list" /
           "Blaze arts" tables, "Growth rates when reclassed" tabs.
Promotion gains are the difference between the two classes' base stats in the class list
(Awakening, Fates and Engage add exactly that on promotion; checked against the pages'
hand-written PromotionGains tables). Echoes raises each stat *to* the new class's base
instead, so it has no fixed gains and none are given.
"""
import html
import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fe_wiki as W  # noqa: E402


import build_fe as B  # noqa: E402

KEYS = ["fe13", "fe14", "fe15", "fe17", "fe18"]
GAME = {g[0]: g for g in B.GAMES}  # key -> (key, code, short, title, series, year)
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fire-emblem", "data")
NEEDED = set()  # titles that would be needed but aren't cached


def page(title):
    try:
        return W.pages([title])[title]
    except Exception:  # uncached: the API stub raises
        NEEDED.add(title)
        return None


_meta = {}


def meta(key):
    if key not in _meta:
        _meta[key] = json.load(open(os.path.join(DATA, key + ".json"), encoding="utf-8"))
    return _meta[key]


def cut(s, n):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def clean(s):
    return B.clean_text(s or "").replace("\u00a0", " ").replace("\u2060", "").strip()


def link_labels(s):
    """Labels of [[links]] in s, files skipped, "&nbsp;" made a space."""
    return [clean(x) for x in B.links(s or "") if clean(x)]


def item_names(v):
    """[(name, text after it)] for each {{Item|NN|Name|...}} in a stat-block field."""
    out = []
    ts = [t for t in W.templates(v or "") if t.name.lower() == "item"]
    for i, t in enumerate(ts):
        nxt = ts[i + 1].start if i + 1 < len(ts) else len(v)
        tail = v[t.end:nxt] if t.end <= len(v) else ""
        name = clean(t.get("2"))
        if name:
            out.append((name, clean(re.sub(r"\{\{[^{}]*\}\}", "", tail))))
    return out


# ---- wikitables -----------------------------------------------------------------

def table_rows(block):
    """Rows of a wikitable: each a list of [is_header, attrs, text] cells."""
    rows, cur, started = [], None, False
    for line in block.split("\n"):
        s = line.strip()
        if s.startswith("{|"):
            if started:  # a nested table: not used in these lists
                break
            started, cur = True, []
            continue
        if s.startswith("|}"):
            break
        if s.startswith("|-"):
            if cur:
                rows.append(cur)
            cur = []
            continue
        if s.startswith("|+"):
            continue
        if s.startswith("!") or s.startswith("|"):
            hdr = s.startswith("!")
            body = s[1:]
            for cell in body.split("!!" if hdr else "||"):
                parts = W._split_top(cell)
                if len(parts) > 1 and "=" in parts[0] and "[[" not in parts[0] and "{{" not in parts[0]:
                    attrs, text = parts[0], "|".join(parts[1:])
                else:
                    attrs, text = "", cell
                cur.append([hdr, attrs, text.strip()])
        elif cur:
            cur[-1][2] += "\n" + line
    if cur:
        rows.append(cur)
    return rows


def _span(attrs, kind):
    m = re.search(kind + r'\s*=\s*"?(\d+)', attrs or "")
    return int(m.group(1)) if m else 1


def header_columns(rows, nhead):
    """Column names from the first nhead header rows, rowspan/colspan expanded:
    'Base stats/HP', 'Class', 'Weapon levels/Sword13'..."""
    grid = {}
    for ri, row in enumerate(rows[:nhead]):
        ci = 0
        for hdr, attrs, text in row:
            while (ri, ci) in grid:
                ci += 1
            cs, rs = _span(attrs, "colspan"), _span(attrs, "rowspan")
            name = clean(re.sub(r"<ref.*?(?:/>|</ref>)", "", text, flags=re.S))
            for dr in range(rs):
                for dc in range(cs):
                    grid[(ri + dr, ci + dc)] = name
            ci += cs
    ncol = max((c for _, c in grid), default=-1) + 1
    cols = []
    for c in range(ncol):
        parts = []
        for r in range(nhead):
            n = grid.get((r, c))
            if n and n not in parts:
                parts.append(n)
        cols.append("/".join(parts))
    return cols


def tables_in(text):
    """(offset, rows) for every top-level table in text."""
    out, i = [], 0
    while True:
        i = text.find("{|", i)
        if i < 0:
            return out
        out.append((i, table_rows(text[i:])))
        j = text.find("\n|}", i)
        i = j + 3 if j > 0 else len(text)


def sections(text, level=2):
    """[(start, end, heading)] for headings of the given level."""
    hs = W.headings(text)
    out = []
    for i, (o, lv, h) in enumerate(hs):
        if lv != level:
            continue
        end = next((o2 for o2, l2, _ in hs[i + 1:] if l2 <= level), len(text))
        out.append((o, end, h))
    return out


def game_section(text, code):
    for st, en, h in sections(text, 2):
        if B.section_code(h) == code:
            return text[st:en]
    return ""


def sub_section(text, name):
    """Body of the ===name=== (any level >= 3) subsection, up to the next heading of that level or higher."""
    hs = W.headings(text)
    for i, (o, lv, h) in enumerate(hs):
        if lv >= 3 and clean(h).lower() == name.lower():
            end = next((o2 for o2, l2, _ in hs[i + 1:] if l2 <= lv), len(text))
            return text[o:end]
    return ""


# ---- weapons --------------------------------------------------------------------

WEAPON_WORDS = {"brawling": "Gauntlets", "brawl": "Gauntlets", "reason": "Black magic", "faith": "White magic",
                "black magic": "Black magic", "white magic": "White magic", "spear": "Spear", "lance": "Lance"}


def icon_weapon(name, key):
    """'Sword13' -> 'Sword', 'BlackMagic15' -> 'Black magic' (only the game's own weapon names)."""
    m = re.match(r"([A-Za-z]+?)\d+$", name.strip())
    if not m:
        return None
    w = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", m.group(1)).capitalize()
    return w


def norm_weapons(names, key):
    game_w = meta(key)["weapons"]
    out = []
    for w in names:
        cand = WEAPON_WORDS.get(w.lower(), w)
        cand = cand[0].upper() + cand[1:] if cand else cand
        if cand in game_w and cand not in out:
            out.append(cand)
    return out


# ---- class lists ----------------------------------------------------------------

STAT_NAME = {"Atk": "Str", "Strength": "Str"}
VARIANT = re.compile(r"\s*\(([^()]*)\)\s*$")


def base_name(name):
    return VARIANT.sub("", name).strip()


def split_classes(cell):
    s = re.sub(r"<ref.*?(?:/>|</ref>)", "", cell or "", flags=re.S)
    s = clean(s)
    parts = re.split(r",|\n|•|\bor\b|;", s)
    return [re.sub(r"\s+", " ", p).strip() for p in parts if p.strip() and p.strip() not in ("--", "—", "-")]


_classes = {}


def class_rows(key):
    """Every row of the class list: {"name", "tier", "from", "to", "wpn", "skills", "bases", "notes", "row"}."""
    if key in _classes:
        return _classes[key]
    title = "List of classes in " + GAME[key][3]
    got = page(title)
    out = []
    if not got:
        _classes[key] = out
        return out
    text = got[1]
    for off, rows in tables_in(text):
        nhead = 0
        for r in rows:
            if r and all(c[0] for c in r):
                nhead += 1
            else:
                break
        if not nhead:
            continue
        cols = header_columns(rows, nhead)
        if not cols or cols[0] != "Class":
            continue
        for r in rows[nhead:]:
            if not r or r[0][0]:
                continue
            cells = {}
            for c, cell in zip(cols, r):
                cells.setdefault(c, cell[2])
            name = re.sub(r"\s+", " ", clean(cells.get("Class", ""))).strip()
            if not name:
                continue
            rec = {"name": name, "tier": clean(cells.get("Tier", "")),
                   "from": split_classes(cells.get("Changes from", "")),
                   "to": split_classes(cells.get("Changes to", "")),
                   "notes": clean(cells.get("Notes", "")), "row": cells}
            # weapons
            wl = []
            for c, v in cells.items():
                if c.startswith(("Weapon levels/", "Maximum weapon levels/")):
                    val = clean(v)
                    if val and val not in ("--", "—"):
                        w = icon_weapon(c.split("/", 1)[1], key)
                        if w == "Stone":  # Fates: dragonstones for the dragon classes, else beaststones
                            w = "Dragonstone" if re.search(r"dragonstone", rec["notes"], re.I) else "Beaststone"
                        if w:
                            wl.append(w)
            if "Useable weapons" in cells:  # Echoes: {{Sword15}}{{Lance15}}
                wl += [icon_weapon(t.name, key) or "" for t in W.templates(cells["Useable weapons"])]
            if "Weapon Skills" in cells:  # Fortune's Weave: "[[Sword]]s (+1), ''[[Lance|Spear]]s''"
                ws = cells["Weapon Skills"]
                if clean(ws).lower() == "all":
                    wl += list(meta(key)["weapons"])
                else:
                    wl += [re.sub(r"s$", "", x) for x in link_labels(ws)]
            rec["wpn"] = norm_weapons(wl, key)
            # class skills
            sk = []
            for c in cols:
                if re.match(r"^(Skill( \d)?|Class Skill|Innate abilities|Mastery)$", c) and c in cells:
                    sk += link_labels(cells[c])
            rec["skills"] = list(dict.fromkeys(sk))
            rec["innate"] = link_labels(cells.get("Innate abilities", ""))
            rec["mastery"] = link_labels(cells.get("Mastery", ""))
            # base stats (+ movement)
            bases = {}
            for c, v in cells.items():
                if c.startswith("Base stats/") or c == "Mov":
                    lab = c.split("/")[-1]
                    lab = STAT_NAME.get(lab, lab)
                    n = B.num(v)
                    if n is not None:
                        bases[lab] = n
            rec["bases"] = bases
            out.append(rec)
    _classes[key] = out
    return out


def find_class(key, name, sex="", frm=None, who=None):
    """The class-list row for a class name: the unit's own variant ("Priestess (Celica)"),
    exact ("Noble (Alfred)"), then the variant whose 'Changes from' includes frm, then the
    unit's gender variant, then any."""
    rows = class_rows(key)
    name = (name or "").strip()
    if who:
        own = [r for r in rows if r["name"].lower() == f"{name} ({who})".lower()]
        if own:
            return own[0]
    exact = [r for r in rows if r["name"].lower() == name.lower()]
    if exact:
        return exact[0]
    m = re.match(r"^(.*\S)\s+([A-ZÀ-ÿ][\w'é-]+)$", name)  # "Noble Alfred" -> "Noble (Alfred)"
    if m:
        ex2 = [r for r in rows if r["name"].lower() == f"{m.group(1)} ({m.group(2)})".lower()]
        if ex2:
            return ex2[0]
        if m.group(2) in ("M", "F"):
            name = m.group(1)
            sex = m.group(2)
    cands = [r for r in rows if base_name(r["name"]).lower() == name.lower()]
    if not cands:
        return None
    if frm:
        f = [r for r in cands if any(base_name(x).lower() == base_name(frm).lower() or x.lower() == frm.lower()
                                     for x in r["from"])]
        if len(f) == 1:
            return f[0]
        if f:
            cands = f
    if sex:
        want = {"M": ("m", "male"), "F": ("f", "female")}.get(sex, ())
        g = [r for r in cands if (VARIANT.search(r["name"]) or [None, ""])[1].lower() in want]
        if g:
            return g[0]
    return cands[0]


def promo_targets(key, row):
    """Names a class changes to: its 'Changes to' cell where those are real rows, plus any
    row whose 'Changes from' names it (Awakening's Pegasus Knight says "Dark Falcon"; the
    class is Dark Flier)."""
    rows = class_rows(key)
    names = {r["name"].lower() for r in rows} | {base_name(r["name"]).lower() for r in rows}
    out = [t for t in row["to"] if t.lower() in names or base_name(t).lower() in names]
    me = {row["name"].lower(), base_name(row["name"]).lower()}
    listed = {base_name(t).lower() for r in rows for t in r["to"]}
    for r in rows:
        if r is row or r["name"] in out or base_name(r["name"]).lower() in listed:
            continue
        if any(f.lower() in me or (f.lower() == base_name(row["name"]).lower()) for f in r["from"]):
            # a gendered "from" ("Cavalier (F)") must match this row's own variant
            if any(f.lower() == row["name"].lower() or (not VARIANT.search(f) and base_name(f).lower() in me) or
                   (VARIANT.search(f) and not VARIANT.search(row["name"]) and base_name(f).lower() in me)
                   for f in r["from"]):
                if base_name(r["name"]).lower() not in {base_name(x).lower() for x in out}:
                    out.append(r["name"])
    return out


def gains(key, frm_row, to_row):
    labels = meta(key)["stats"]
    if not frm_row or not to_row:
        return None
    g = {}
    for lab in labels:
        a, b = frm_row["bases"].get(lab), to_row["bases"].get(lab)
        if a is not None and b is not None:
            g[lab] = b - a
    return g or None


# ---- skill lists ----------------------------------------------------------------

SKILL_SECTIONS = {
    "fe13": {"Base game skills"},
    "fe14": {"Personal skills", "Class skills", "Other skills"},
    "fe17": {"Personal skills", "Class skills", "Sync skills", "Inheritable skills"},
}


def skill_table(rows):
    """{name: (description, extra column text)} from a skill-list table (header row with 'Skill')."""
    out = {}
    hi = next((i for i, r in enumerate(rows) if r and r[0][0] and any(clean(c[2]) == "Skill" for c in r)), None)
    if hi is None:
        return out
    cols = header_columns(rows[hi:hi + 1], 1)
    name_i = max(i for i, c in enumerate(cols) if c == "Skill")
    eff_i = next((i for i, c in enumerate(cols) if c in ("Effect", "Special effect")), None)
    extra_i = len(cols) - 1
    for r in rows[hi + 1:]:
        if not r or r[0][0] or len(r) <= max(name_i, eff_i or 0):
            continue
        names = link_labels(r[name_i][2]) or [clean(r[name_i][2])]
        name = names[0] if names else ""
        if not name:
            continue
        desc = clean(r[eff_i][2]) if eff_i is not None else ""
        extra = clean(r[extra_i][2]) if extra_i < len(r) else ""
        out.setdefault(name, (desc, extra))
    return out


def spell_skills(key):
    """Spells from the weapons list (Echoes and Fortune's Weave learn them like skills)."""
    out = {}
    for w in B.weapons_for(GAME[key][3], key):
        if w.get("type") not in ("Black magic", "White magic", "Dark magic"):
            continue
        bits = [f"{lab} {w[k]}" for k, lab in (("rank", "Rank"), ("mt", "Mt"), ("hit", "Hit"), ("rng", "Rng"))
                if w.get(k) and w[k] not in ("{{nwh}}", "—", "--", "?")]
        d = f"{w['type']} spell" + (": " + ", ".join(bits) if bits else "") + "."
        if w.get("note") and w["note"].strip() not in ("?", "—"):
            d += " " + w["note"].strip()
        out.setdefault(w["name"], cut(d, 160))
    return out


def game_skills(key):
    title = GAME[key][3]
    out = {}
    if key in SKILL_SECTIONS:
        got = page("List of skills in " + title)
        if got:
            text = got[1]
            for st, en, h in sections(text, 2):
                if clean(h) not in SKILL_SECTIONS[key]:
                    continue
                for off, rows in tables_in(text[st:en]):
                    for name, (desc, extra) in skill_table(rows).items():
                        if re.search(r"Enemy-only|Unused", extra):
                            continue
                        out.setdefault(name, cut(desc, 160))
    elif key == "fe15":
        got = page("List of skills in " + title)  # redirects to "Skills"
        if got:
            text = got[1]
            for st, en, h in sections(text, 3):
                if "Echoes" in h:
                    for off, rows in tables_in(text[st:en]):
                        for name, (desc, extra) in skill_table(rows).items():
                            out.setdefault(name, cut(desc, 160))
        for k, v in spell_skills(key).items():
            out.setdefault(k, v)
    elif key == "fe18":
        page("List of skills in " + title)  # not cached: recorded as needed
        innate, mastery = defaultdict(list), defaultdict(list)
        for r in class_rows(key):
            for s in r["innate"]:
                innate[s].append(r["name"])
            for s in r["mastery"]:
                mastery[s].append(r["name"])
        for s in list(innate) + list(mastery):
            parts = []
            if mastery.get(s):
                parts.append("Mastery ability of " + ", ".join(mastery[s]))
            if innate.get(s):
                parts.append("Innate ability of " + ", ".join(innate[s]))
            out.setdefault(s, cut("; ".join(parts) + " (class list; no effect text cached).", 160))
        for k, v in spell_skills(key).items():
            out.setdefault(k, v)
    return out


# ---- game_data --------------------------------------------------------------------

def game_data(key):
    rows = class_rows(key)
    groups = defaultdict(list)
    for r in rows:
        groups[base_name(r["name"])].append(r)
    classes = {}
    for base, rs in groups.items():
        entries = []
        for r in rs:
            promo = [] if key == "fe18" else list(dict.fromkeys(base_name(x) for x in promo_targets(key, r)))
            entries.append((r["name"], {"promo": promo, "wpn": r["wpn"]}))
        same = all(e[1] == entries[0][1] for e in entries)
        if len(entries) == 1 or same:
            classes[base] = entries[0][1]
        else:  # variants differ (Villager (M)/(F), Noble (Alfred)/(Céline)): each, plus the union
            for n, e in entries:
                classes[n] = e
            if base not in classes:  # a plain row ("Priestess" beside "Priestess (Celica)") keeps its own data
                classes[base] = {"promo": list(dict.fromkeys(p for _, e in entries for p in e["promo"])),
                                 "wpn": list(dict.fromkeys(w for _, e in entries for w in e["wpn"]))}
    return {"classes": classes, "skills": game_skills(key)}


# ---- how units promote ---------------------------------------------------------------

_methods = {}


def class_change_methods():
    """{(code, from, to): method} from the cached class pages' {{Class Change N}} boxes
    (sprite files name the game: "Ma fe15 archer playable.gif")."""
    if _methods:
        return _methods
    pdir = os.path.join(W.CACHE, "page")
    for f in os.listdir(pdir):
        try:
            raw = open(os.path.join(pdir, f), encoding="utf-8").read()
        except OSError:
            continue
        if "Class Change" not in raw:
            continue
        text = json.loads(raw)["text"]
        for t in W.templates(text):
            if not t.name.startswith("Class Change"):
                continue
            blob = " ".join(t.params.values()).lower()
            m = re.search(r"\bfe(13|14|15|17|18)\b", blob) or re.search(r"\{\{item\|(13|14|15|17|18)\|", blob)
            if not m:
                continue
            code = "FE" + m.group(1)
            p = t.params
            chain = [p.get("trainee class"), p.get("basic class")] + [p.get(f"promoted class {i}") or (p.get("promoted class") if i == 1 else None) for i in range(1, 5)]
            meths = [p.get("promotion method 1") or p.get("promotion method")] + [p.get(f"promotion method {i}") for i in range(2, 6)]
            chain = [clean(c.split("|")[0]) if c else None for c in chain]
            seq = [c for c in chain if c]
            ms = [clean(_items_to_names(x)) for x in meths if x]
            for i in range(len(seq) - 1):
                if i < len(ms):
                    _methods.setdefault((code, seq[i], seq[i + 1]), ms[i])
    return _methods


def _items_to_names(s):
    """'Using a {{Item|13|Master Seal}} ...' -> 'Using a Master Seal ...'."""
    return re.sub(r"\{\{\s*[Ii]tem\s*\|[^|{}]*\|([^|{}]*)[^{}]*\}\}", r"\1", s or "")


def short_method(s):
    """'Using a Master Seal after reaching level 10.' -> 'Master Seal, Lv 10+';
    'After reaching level 7, at any Mila Shrine.' -> 'Lv 7, Mila Shrine'."""
    s = clean(s)
    m = re.match(r"Using an? (.+?) after reaching level (\d+)", s)
    if m:
        return f"{m.group(1)}, Lv {m.group(2)}+"
    m = re.match(r"After reaching level (\d+), at (?:any |the )?(.+?)\.?$", s)
    if m:
        return cut(f"Lv {m.group(1)}, {m.group(2)}", 40)
    return cut(s, 40)


def default_method(code):
    """The usual promotion for a game: the most common method on its class pages."""
    c = Counter(short_method(v) for (cd, a, b), v in class_change_methods().items() if cd == code)
    c = Counter({k: n for k, n in c.items() if "Master Seal" in k}) or c
    return c.most_common(1)[0][0] if c else ""


def how_for(key, frm, to, note=""):
    code = GAME[key][1]
    meth = class_change_methods()
    m = meth.get((code, base_name(frm), base_name(to)))
    if not m:  # Villager -> Cleric: every Villager change on the cached pages is "level 3, Mila Shrine"
        same = {v for (cd, a, b), v in meth.items() if cd == code and a == base_name(frm)}
        if len(same) == 1:
            m = same.pop()
    if m:
        h = short_method(m)
    elif key == "fe15":
        h = "Altar" if note == "DLC" else "Mila Shrine"
    else:
        h = default_method(code)
    if note:
        h = f"{h} ({note})"
    return cut(h, 40)


# ---- per-unit helpers -------------------------------------------------------------------

def stat_block(key, unit, text):
    """The CharStats block the planner's data came from (same choice as build_fe)."""
    code = GAME[key][1]
    found = B.find_blocks(key, code, [(unit["page"], text)])
    if not found:
        # build_fe fetched "<page>/Stats" for every page without a stat block, so an
        # uncached one doesn't exist; it only counts as needed if the section links it
        sec = game_section(text, code)
        want = re.search(r"\{\{\s*[Mm]ain\s*\|\s*" + re.escape(unit["page"]) + r"/Stats\s*[|}]", sec)
        try:
            sub = W.pages([unit["page"] + "/Stats"])[unit["page"] + "/Stats"]
        except Exception:
            sub = None
            if want:
                NEEDED.add(unit["page"] + "/Stats")
        if sub:
            found = B.find_blocks(key, code, [sub])
    if not found:
        return None
    return B.pick_template(found)[0]


LV_RE = re.compile(r"^(?P<cls>.*?),?\s+(?:starting\s+from\s+)?[Ll]evel\s*(?P<n>\d+)"
                   r"(?:\s*or\s+(?:later|above|higher))?\s*(?:\((?P<x>[^()]*)\))?\.?$")


def level_how(s):
    """'Lord, level 10' -> 'Lv 10 (Lord)'; 'Strategist, level 5 or later / Innate' ->
    'Lv 5 (Strategist) / Innate'; 'Hero, starting from level 5' -> 'Lv 5 (Hero)'."""
    parts = []
    for p in re.split(r"\s+/\s+|(?<=\d)\s+(?=[A-Z])", clean(s)):
        p = p.strip()
        m = LV_RE.match(p)
        if m:
            x = (m.group("x") or "").strip()
            x = re.sub(r"Not available in (?:the )?(.+?)(?: campaigns?)?$", r"not in \1", x)
            x = re.sub(r"Innate (in|upon return in) (?:the )?(.+?)(?: campaigns?)?$", r"innate in \2", x)
            extra = ("; " + x) if x else ""
            parts.append(f"Lv {m.group('n')} ({m.group('cls').strip()}{extra})")
        elif re.match(r"Personal skill", p):
            parts.append("Personal")
        else:
            parts.append(p)
    return cut(" / ".join(x for x in parts if x), 40)


def table_after(text, heading):
    sec = sub_section(text, heading)
    if not sec:
        return []
    t = tables_in(sec)
    return t[0][1] if t else []


def add_skill(out, seen, name, how):
    if not name or name in seen:
        return
    seen.add(name)
    out.append({"name": name, "how": cut(how, 40)})


def personal_names(key):
    """Skills in the game's 'Personal skills' list (Fates, Engage)."""
    if key not in ("fe14", "fe17"):
        return set()
    got = page("List of skills in " + GAME[key][3])
    if not got:
        return set()
    for st, en, h in sections(got[1], 2):
        if clean(h) == "Personal skills":
            return {n for _, rows in tables_in(got[1][st:en]) for n in skill_table(rows)}
    return set()


_personal = {}


def is_personal(key, name):
    if key not in _personal:
        _personal[key] = personal_names(key)
    return name in _personal[key]


# ---- Awakening and Fates ---------------------------------------------------------------------

def reclass_name(v):
    """Reclass3DS cell -> (class name, is current, note)."""
    v = v or ""
    note = ""
    m = re.search(r"<small>(.*?)</small>", v, flags=re.S)
    if m:
        note = clean(m.group(1)).strip("() ")
        v = v[:m.start()] + v[m.end():]
    bold = "'''" in v
    v = re.sub(r"<br\s*/?>", "", v)
    if "{{!}}" in v:
        v = v.split("{{!}}")[-1]
    v = v.replace("'''", "")
    return clean(v), bold, note


def unit_3ds(key, unit, text):
    sec = game_section(text, GAME[key][1])
    cls, sex = unit.get("cls") or "", unit.get("sex") or ""
    if not sex and re.search(r"\b(Princess|Maid|Shrine Maiden)\b", cls):
        sex = "F"
    out = {"promo": [], "reclass": [], "skills": []}
    rcs = [t for t in W.templates(sec) if t.name == "Reclass3DS"]
    rc = next((t for t in rcs if not t.get("spotpass")), rcs[0] if rcs else None)
    if rc:
        base, base_bold, _ = reclass_name(rc.get("baseb"))
        pa = [reclass_name(rc.get(k)) for k in ("basepA", "basepB") if rc.get(k)]
        current_is_base = base_bold or (base.lower() == cls.lower()) or not any(b for _, b, _ in pa)
        if current_is_base and base.lower() == cls.lower():
            frm_row = find_class(key, cls, sex)
            for name, _, note in pa:
                if not name or name in ("--", "—"):
                    continue
                to_row = find_class(key, name, sex, frm=cls)
                p = {"cls": name}
                g = gains(key, frm_row, to_row)
                if g:
                    p["gains"] = g
                p["how"] = how_for(key, cls, name, re.sub(r"^Not in\s+", "not in ", note))
                out["promo"].append(p)
        bases = [base] + [reclass_name(rc.get(f"set{i}b"))[0] for i in range(1, 6) if rc.get(f"set{i}b")]
        out["reclass"] = [b for b in dict.fromkeys(bases) if b and b.lower() != cls.lower()]
        if not any(rc.get(f"set{i}b") for i in range(1, 6)):
            # Robin: no class sets, can take (almost) any class; the reclass growth tables list them
            g = sub_section(sec, "Growth rates when reclassed")
            names = []
            for t in W.templates(g):
                if t.name == "GrowthRates" and t.get("class"):
                    names += link_labels(t.get("class"))
            tiers = {base_name(r["name"]): r["tier"] for r in class_rows(key)}
            names = [n for n in dict.fromkeys(names) if tiers.get(n) in ("Base", "Special") and n.lower() != cls.lower()]
            out["reclass"] = list(dict.fromkeys(out["reclass"] + names))
    # skills: the starting ones first, then the "Skill set" table
    tpl = stat_block(key, unit, text)
    start = [n for n, _ in item_names(tpl.get("skills"))] if tpl else []
    start = [n for n in start if not re.search(r"inherited skill", n, re.I)]  # children's placeholders
    rows = table_after(sec, "Skill set")
    learned = {}
    for r in rows:
        # icon | skill | learned at; two-cell rows are "can inherit one of these" lists
        if not r or r[0][0] or len(r) < 3:
            continue
        cells = [c[2] for c in r]
        name_cell = next((c for c in cells[:-1] if B.links(c)), "")
        names = link_labels(name_cell)
        if not names:
            continue
        learned.setdefault(names[0], cells[-1])
    seen = set()
    for n in start:
        raw = learned.get(n, "")
        if re.search(r"Personal skill", raw) or is_personal(key, n):
            how = "Personal"
        elif "Innate" in raw:
            how = "Innate"
        else:
            how = "Starting"
        add_skill(out["skills"], seen, n, how)
    for n, raw in learned.items():
        if re.match(r"\s*Personal skill", clean(raw)):
            how = "Personal"
        else:
            how = level_how(raw)
        add_skill(out["skills"], seen, n, how)
    return out


# ---- Echoes ---------------------------------------------------------------------------

def class_tree(key, cls, sex, depth=4, who=None):
    """Classes reachable by promotion from cls (class-list rows), nearest first."""
    out, frontier, seen = [], [(cls, None)], {cls.lower()}
    for _ in range(depth):
        nxt = []
        for c, frm in frontier:
            row = find_class(key, c, sex, frm=frm, who=who if c == cls else None)
            if not row:
                continue
            for t in promo_targets(key, row):
                b = base_name(t)
                if b.lower() in seen:
                    continue
                if VARIANT.search(t) and VARIANT.search(t).group(1) in ("M", "F") and sex and VARIANT.search(t).group(1) != sex:
                    continue
                seen.add(b.lower())
                out.append(b)
                nxt.append((b, c))
        frontier = nxt
    return out


_regular = {}


def regular_promotions(key):
    """Classes named in the PromotionGains tables of the game's character pages: the
    promotions available without DLC (Echoes' altar classes never appear there)."""
    if key not in _regular:
        names = set()
        for u in meta(key)["units"]:
            got = page(u["page"])
            if not got:
                continue
            for t in W.templates(game_section(got[1], GAME[key][1])):
                if t.name.startswith("PromotionGains"):
                    for k, v in t.params.items():
                        if re.fullmatch(r"class\d*", k):
                            names |= {base_name(x) for x in link_labels(v)}
        _regular[key] = names
    return _regular[key]


def is_dlc_class(key, name):
    """Echoes: a class reached from an advanced class that no character page lists as a
    promotion, or whose class change is at an Altar (Lost Altars DLC)."""
    r = find_class(key, name)
    if not r:
        return False
    if re.search(r"DLC|downloadable", r["notes"], re.I):
        return True
    code = GAME[key][1]
    if any(cd == code and b == base_name(name) and "Altar" in v for (cd, a, b), v in class_change_methods().items()):
        return True
    froms = [find_class(key, f) for f in r["from"]]
    froms += [x for x in class_rows(key) if any(base_name(t) == base_name(name) for t in x["to"])]
    return (base_name(name) not in regular_promotions(key) and
            any(f and f["tier"] == "Advanced" for f in froms))


def spell_rows(sec):
    """Rows of every table under ===Spell list=== (Echoes puts some in {{tab}}s as
    {{tablebegin}} ... {{!}} ... {{tableend}})."""
    body = sub_section(sec, "Spell list")
    body = body.replace("{{tablebegin}}", "\n{|").replace("{{tableend}}", "\n|}").replace("{{!}}", "|")
    body = re.sub(r"\|content\d+=", "\n", body)
    return [r for _, rows in tables_in(body) for r in rows]


def unit_fe15(key, unit, text):
    sec = game_section(text, GAME[key][1])
    cls, sex = unit.get("cls") or "", unit.get("sex") or ""
    out = {"promo": [], "skills": []}
    row = find_class(key, cls, sex, who=unit.get("name"))
    if row:
        for t in promo_targets(key, row):
            v = VARIANT.search(t)
            if v and v.group(1) in ("M", "F") and sex and v.group(1) != sex:
                continue
            name = base_name(t)
            note = "DLC" if is_dlc_class(key, name) else ""
            out["promo"].append({"cls": name, "how": how_for(key, cls, name, note)})
    skills = game_skills_cached(key)
    seen = set()
    tpl = stat_block(key, unit, text)
    for n, _ in (item_names(tpl.get("skills")) if tpl else []):
        if n in skills:  # weapon icons ("Sword", "Lance") also sit in this field
            add_skill(out["skills"], seen, n, "Starting")
    for r in spell_rows(sec):
        if not r or r[0][0] or len(r) < 2:
            continue
        names = link_labels(r[0][2])
        if names:
            add_skill(out["skills"], seen, names[0], level_how(r[1][2]))
    # class skills of the starting class and the classes it can promote into (class list)
    start_row = row
    for c in [cls] + [x for x in class_tree(key, cls, sex, who=unit.get("name")) if not is_dlc_class(key, x)]:
        cr = start_row if c == cls else find_class(key, c, sex)
        for s in (cr["skills"] if cr else []):
            if s in skills:
                add_skill(out["skills"], seen, s, f"Class ({c})")
    return out


_gs = {}


def game_skills_cached(key):
    if key not in _gs:
        _gs[key] = game_skills(key)
    return _gs[key]


# ---- Engage ---------------------------------------------------------------------------

CLASS_SKILL_LV = {"Advanced": 5, "Special": 25}  # class list note: advanced Lv 5, special Lv 25


def unit_fe17(key, unit, text):
    sec = game_section(text, GAME[key][1])
    cls, sex = unit.get("cls") or "", unit.get("sex") or ""
    out = {"promo": [], "reclass": [], "skills": []}
    pg = next((t for t in W.templates(sec) if t.name == "PromotionGains Auto"), None)
    start_name = cls
    if pg:
        start_name = clean(pg.get("2")) or cls
        targets = [clean(pg.get(k)) for k in ("3", "4") if clean(pg.get(k))]
    else:
        r0 = find_class(key, cls, sex)
        targets = [base_name(x) for x in promo_targets(key, r0)] if r0 and r0["tier"] == "Base" else []
    frm_row = find_class(key, start_name, sex)
    for name in targets:
        to_row = find_class(key, name, sex, frm=base_name(frm_row["name"]) if frm_row else cls)
        p = {"cls": name}
        g = gains(key, frm_row, to_row)
        if g:
            p["gains"] = g
        p["how"] = how_for(key, cls, name)
        out["promo"].append(p)
    # reclass: the classes in "Growth rates when reclassed", base ones (their promotions are in game_data)
    g = sub_section(sec, "Growth rates when reclassed")
    names = []
    for t in W.templates(g):
        if t.name == "GrowthRates Auto":
            names += [clean(v) for k, v in t.params.items() if k.isdigit() and int(k) >= 3 and clean(v)]
    names = list(dict.fromkeys(names))
    own = {cls.lower()} | {n.lower() for n in targets}
    keep = []
    for n in names:
        if n.lower() in own:
            continue
        r = find_class(key, n, sex)
        if r and r["tier"] == "Advanced" and any(base_name(f) in names for f in r["from"]):
            continue
        keep.append(n)
    out["reclass"] = keep
    # skills: stat-block skills (personal first), then class skills of the class line
    seen = set()
    tpl = stat_block(key, unit, text)
    start_skills = item_names(tpl.get("skills")) if tpl else []
    cls_skills = set(frm_row["skills"]) if frm_row else set()
    for n, tail in start_skills:
        if is_personal(key, n):
            how = "Personal"
        elif "(Sync)" in tail:
            how = "Sync skill (starting)"
        elif n in cls_skills:
            how = f"Class ({cls})"
        else:
            how = "Starting"
        add_skill(out["skills"], seen, n, how)
    for c, row in [(cls, frm_row)] + [(n, find_class(key, n, sex, frm=cls)) for n in targets]:
        if not row:
            continue
        lv = CLASS_SKILL_LV.get(row["tier"])
        for s in row["skills"]:
            add_skill(out["skills"], seen, s, f"Lv {lv} ({c})" if lv else f"Class ({c})")
    return out


# ---- Fortune's Weave ---------------------------------------------------------------------

def unit_fe18(key, unit, text):
    sec = game_section(text, GAME[key][1])
    out = {"promo": [], "skills": []}
    seen = set()
    row = find_class(key, (unit.get("cls") or "").strip())
    innate = set(row["innate"]) if row else set()
    tpl = stat_block(key, unit, text)
    if tpl:
        first = True
        for n, _ in item_names(tpl.get("skills")):
            if n in innate:
                how = f"Class ({row['name']})"
            elif re.search(r"\bLv\.\s*\d+$", n):
                how = "Weapon rank"
            elif first:
                how, first = "Personal", False
            else:
                how = "Starting"
            add_skill(out["skills"], seen, n, how)
        for n, _ in item_names(tpl.get("spells")):
            add_skill(out["skills"], seen, n, "Starting spell")
        for n, _ in item_names(tpl.get("combatarts")):
            add_skill(out["skills"], seen, n, "Combat art")
    for r in table_after(sec, "Spell list"):
        if not r or r[0][0] or len(r) < 2:
            continue
        names = link_labels(r[0][2])
        if not names:
            continue
        lv = r[1][2]
        lv = re.sub(r"\{\{\s*(BlackMagic|WhiteMagic|DarkMagic)18\s*\}\}",
                    lambda m: {"BlackMagic": "Black magic", "WhiteMagic": "White magic",
                               "DarkMagic": "Dark magic"}[m.group(1)], lv)
        add_skill(out["skills"], seen, names[0], clean(lv))
    for r in table_after(sec, "Blaze arts"):
        if not r or r[0][0]:
            continue
        name_cell = next((c for c in r if link_labels(c[2])), None)
        if not name_cell:
            continue
        add_skill(out["skills"], seen, link_labels(name_cell[2])[0], "Blaze art, " + clean(r[-1][2]))
    return out


# ---- entry points ---------------------------------------------------------------------------

def unit_data(key, unit, page_text):
    if key in ("fe13", "fe14"):
        d = unit_3ds(key, unit, page_text)
    elif key == "fe15":
        d = unit_fe15(key, unit, page_text)
    elif key == "fe17":
        d = unit_fe17(key, unit, page_text)
    elif key == "fe18":
        d = unit_fe18(key, unit, page_text)
    else:
        raise KeyError(key)
    if not d.get("reclass"):
        d.pop("reclass", None)
    return d


def run(out_path=None):
    res = {}
    for key in KEYS:
        gd = game_data(key)
        units = {}
        for u in meta(key)["units"]:
            got = page(u["page"])
            units[u["id"]] = unit_data(key, u, got[1] if got else "")
        res[key] = {"game": gd, "units": units}
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
    return res


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    r = run(os.path.join(here, "modern_out.json"))
    for key in KEYS:
        us = r[key]["units"].values()
        print(key, "classes", len(r[key]["game"]["classes"]), "skills", len(r[key]["game"]["skills"]),
              "units", len(us), "promo", sum(1 for u in us if u["promo"]),
              "reclass", sum(1 for u in us if u.get("reclass")), "skills", sum(1 for u in us if u["skills"]))
    print("needed:", sorted(NEEDED))
