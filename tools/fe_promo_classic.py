"""Promotions and skills for the classic Fire Emblem games (group "classic").

Games: fe1, fe2, fe3, febs, fe4, fe5, fe6, fe7, fe8, fe9, fe10, fe11, fe12.

Reads only the planner's wiki cache (/root/pokemon-planner/.cache/fe); the wiki API
is disabled below. Sources:
  * "List of classes in <title>"   -> classes (promotions, weapons, class skills,
                                      base stats for automatic promotion gains)
  * "Skills" (what the "List of skills in ..." titles redirect to) -> skill descriptions
  * each character page's game section -> {{PromotionGains}} / {{PromotionGains Auto}}
    and the {{CharStats ...}} "skills" field.
  * Shadow Dragon / New Mystery reclass options come from the class lists' "Reclass set".

Run as a script to write classic_out.json next to this file.
"""
import copy
import html
import json
import os
import re
import sys
from collections import OrderedDict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fe_wiki as W  # noqa: E402


import build_fe as B  # noqa: E402  (only builds when run as a script)

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fire-emblem", "data")
KEYS = ["fe1", "fe2", "fe3", "febs", "fe4", "fe5", "fe6", "fe7", "fe8", "fe9", "fe10", "fe11", "fe12"]
GAMES = {g[0]: g for g in B.GAMES}
# Archanea Saga has no list pages; it runs on Mystery of the Emblem's data in this project.
BORROW = {"febs": "fe3"}
# Games whose {{PromotionGains Auto}} equals "promoted class base - unpromoted class base".
# Checked with verify() below against the hand-written {{PromotionGains}}: fe6 29 of 29,
# fe5 1 of 1, fe12 14 of 19 (the other 5 are copy slips on two pages); fe11 shares fe12's
# rules; fe3 agrees with what its pages say ("Snipers gaining 5 skill upon promotion",
# Arlen's "+2 bonus to his strength" as a Bishop). Genealogy is not like this (HP never
# rises on promotion there), nor are The Blazing Blade / The Sacred Stones / Radiant Dawn.
AUTO_IS_BASE_DIFF = {"fe3", "fe5", "fe6", "fe11", "fe12"}
# Shadow Dragon & the Blade of Light raises each stat to the promoted class's base instead
# (its hand-written {{PromotionGains}} all say "x to 22" etc.), so its "Auto" ones have no gains.
AUTO_IS_FLOOR = {"fe1"}
# Where a later tier in one {{PromotionGains}} can't be placed from the class list,
# these games list tiers in order (class1 -> class2 -> class); others list alternatives.
SEQUENTIAL = {"fe2", "fe10"}
# Skills-page game names (for per-game descriptions) and table columns.
SKILL_GAME = {"fe4": "Genealogy of the Holy War", "fe5": "Thracia 776", "fe8": "The Sacred Stones",
              "fe9": "Path of Radiance", "fe10": "Radiant Dawn"}
# When a game's own skill table lacks a class skill (Canto, Steal, Dance...), borrow the
# description from these games' rows, in order.
BORROW_DESC = {
    "fe2": ["fe8", "fe5", "fe10"], "fe4": ["fe10", "fe5"], "fe5": ["fe10", "fe4"],
    "fe6": ["fe8", "fe5", "fe10"], "fe7": ["fe8", "fe5", "fe10"], "fe8": ["fe5", "fe10"],
    "fe9": ["fe10"], "fe10": ["fe9"], "fe11": ["fe8", "fe5", "fe10"], "fe12": ["fe8", "fe5", "fe10"],
    "fe1": [], "fe3": [], "febs": [],
}

# Path of Radiance's class list calls the mounted units' Canto "Move Again" (its own
# "Canto" is the herons' song); borrow Radiant Dawn's Canto text for it.
DESC_ALIAS = {"move again": "canto"}

# Skills whose rules on the Skills page belong to other games (Thracia/Tellius Steal takes
# weapons, the GBA one doesn't): left without a description rather than a wrong one.
NO_BORROW = {"steal", "play"}

# Slips in the class lists, checked against the character pages.
FIXES = {
    # "Cavalier (M) -> Paladin (M), Great Lord (M)": there is no male Great Lord row, and
    # Franz/Kyle/Forde's pages give Cavalier -> Great Knight (like the female row).
    "fe8": {("Cavalier", "Great Lord"): "Great Knight"},
}

_cache = {}


def _memo(key, fn):
    if key not in _cache:
        _cache[key] = fn()
    return _cache[key]


def page(title):
    """(real title, text) from the cache, or None when the page isn't cached."""
    try:
        return W.pages([title])[title]
    except Exception:
        return None


def game_json(key):
    return _memo(("json", key), lambda: json.load(open(os.path.join(DATA, key + ".json"), encoding="utf-8")))


def stat_labels(key):
    return game_json(key)["stats"]


def weapon_names(key):
    return game_json(key)["weapons"]


def clip(s, n=160):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def nb(s):
    return html.unescape((s or "").replace("&nbsp;", " ")).replace(" ", " ")


# ---- class names -------------------------------------------------------------------

UNUSED_RE = re.compile(r"unused|cutscene|not used in gameplay", re.I)
TRIBES = {"Beast Tribe", "Bird Tribe", "Dragon Tribe"}


def split_class(cell):
    """'[[Lord]] (Lyn)' -> ('Lord', 'Lyn'); '[[Beast Tribe (Cat)|Beast Tribe]] (cat; M)' ->
    ('Beast Tribe (Cat)', 'M'). Returns (name, qualifier) or (None, None)."""
    s = re.sub(r"<ref[^>]*/>|<ref.*?</ref>", "", cell or "", flags=re.S)
    s = nb(s).replace("†", "").replace("*", "").strip()
    s = re.split(r"<br\s*/?>", s)[0].strip()
    m = re.match(r"\[\[([^\]|]+)(?:\|([^\]]*))?\]\]\s*(?:\(([^)]*)\))?", s)
    if m:
        target, label, q = m.group(1).strip(), (m.group(2) or "").strip(), (m.group(3) or "").strip()
        name = label or re.sub(r"\s*\((?:class|laguz|skill|[A-Z][^)]*)\)$", "", target)
        if not label:
            name = target if not re.search(r"\(", target) else re.sub(r"\s*\([^)]*\)$", "", target)
        name = re.sub(r"\s+", " ", name).strip()
        species = q.split(";")[0].split(",")[0].strip() if q else ""
        if label and species and norm(label) == norm(species):
            # '[[Lion|Giffca]] (Giffca; shifted)': the label is the character, not the class
            name = re.sub(r"\s*\([^)]*\)$", "", target).strip()
        if name in TRIBES and species and species not in ("M", "F"):
            if species[:1].isupper() and species.lower() not in ("hawk", "raven", "heron"):
                # a character's own row ('Bird Tribe (Tibarn)'): keep the species from the link
                tm = re.match(r".*\(([^)]*)\)$", target)
                if tm:
                    name = f"{name} ({tm.group(1)})"
            else:
                name = f"{name} ({species[:1].upper() + species[1:]})"
        return name, q
    t = B.clean_text(s)
    if not t or t in ("—", "-", "--"):
        return None, None
    m = re.match(r"(.*?)\s*\(([^)]*)\)$", t)
    return (m.group(1).strip(), m.group(2).strip()) if m else (t, "")


def class_key(name, q):
    """Key for a class row: gender, weapon, character and part qualifiers are merged into
    the plain name; numbered tiers ('Journeyman (2)') and dismounted rows stay apart."""
    if not name:
        return None
    if re.fullmatch(r"[2-9]", q or ""):
        return f"{name} ({q})"
    if q and "dismounted" in q:
        return f"{name} (dismounted)"
    return name


def norm(s):
    """Loose name for matching: 'Falcon Knight' == 'Falcoknight', 'Bow Fighter F' == 'Bow Fighter'."""
    s = nb(s or "").lower()
    s = re.sub(r"\s+[mf]$", "", s.strip())
    s = re.sub(r"\((?:[mf]|\d)\)", lambda m: m.group(0) if m.group(0)[1].isdigit() and m.group(0) != "(1)" else "", s)
    s = s.replace("falcon knight", "falcoknight").replace("falcon knight", "falcoknight")
    return re.sub(r"[^a-z0-9()]+", "", s)


def gender_of(q):
    if not q:
        return ""
    parts = [p.strip() for p in re.split(r"[;,]", q)]
    return "M" if "M" in parts else ("F" if "F" in parts else "")


# ---- class list tables --------------------------------------------------------------

def _attrs_and_body(cell):
    parts = W._split_top(cell)
    if len(parts) > 1 and re.search(r"\b(?:rowspan|colspan|style|class|data-sort-value)\s*=", parts[0]):
        return parts[0], "|".join(parts[1:]).strip()
    return "", cell.strip()


def _span(attrs, kind):
    m = re.search(kind + r'\s*=\s*"?(\d+)', attrs)
    return int(m.group(1)) if m else 1


def _header_name(s):
    m = re.fullmatch(r"\{\{\s*([A-Za-z]+?)(?:GBA|SNES|DS|9|10)?\s*\}\}", s.strip())
    return m.group(1) if m else B.clean_text(s)


def parse_class_table(text):
    """(column names like 'Base stats/HP', data rows as lists of raw cells)."""
    t0 = text.find("{|")
    rows, cur = [], None
    for line in text[t0:].split("\n")[1:]:
        s = line.strip()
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
            hdr = s.startswith("!")
            for cell in s[1:].split("!!" if hdr else "||"):
                a, b = _attrs_and_body(cell)
                cur.append((hdr, a, b))
        elif cur:
            h, a, b = cur[-1]
            cur[-1] = (h, a, b + "\n" + line)
    if cur:
        rows.append(cur)
    heads = []
    while rows and rows[0] and all(c[0] for c in rows[0]):
        heads.append(rows.pop(0))
    groups = []  # [group name, span or 0 for single, [sub names]]
    for h, a, b in (heads[0] if heads else []):
        cs = _span(a, "colspan")
        groups.append([_header_name(b), cs if cs > 1 else 0, []])
    sub = iter([_header_name(b) for h, a, b in heads[1]] if len(heads) > 1 else [])
    for g in groups:
        for _ in range(g[1]):
            g[2].append(next(sub, "?"))
    # Some headers get two neighbouring colspans wrong (The Blazing Blade: growth rates
    # say 6 and promotion gains 7, but the cells are 7 and 6): a stat group that
    # doesn't start with HP gives its leading cells back to the group before it.
    for i in range(1, len(groups)):
        g, p = groups[i], groups[i - 1]
        if g[1] and p[1] and "HP" in g[2] and "HP" in p[2]:
            while g[2] and g[2][0] != "HP" and g[2][0] not in p[2]:
                p[2].append(g[2].pop(0))
    names = []
    for name, span, subs in groups:
        names += [f"{name}/{s}" for s in subs] if span else [name]
    body = [[b for h, a, b in r] for r in rows if r and not all(c[0] for c in r)]
    return names, body


STAT_WORDS = {"HP": "HP", "Strength": "Str", "Str": "Str", "Str/Mag": "Str", "Magic": "Mag", "Mag": "Mag",
              "Skill": "Skl", "Skl": "Skl", "Wpn. LV.": "Wlv", "Wlv": "Wlv", "Speed": "Spd", "Spd": "Spd",
              "Luck": "Lck", "Lck": "Lck", "Defense": "Def", "Def": "Def", "Resistance": "Res", "Res": "Res",
              "Con": "Con", "Bld": "Bld", "Movement": "Mov", "Mov": "Mov"}


def stat_label(key, word):
    lab = STAT_WORDS.get(word)
    if not lab:
        return None
    have = stat_labels(key)
    if lab in have:
        return lab
    alt = {"Con": "Bld", "Bld": "Con", "Mag": "Str"}.get(lab)
    return alt if alt in have else None


def _int(v):
    v = B.clean_text(v).replace("−", "-").replace("%", "")
    m = re.fullmatch(r"\s*([-+]?\d+)\s*", v)
    return int(m.group(1)) if m else None


def _weapon_list(key, cell, first_class=""):
    """Weapon types from a 'Weapon' cell ('[[Sword]], [[lance]]'), in the game's own names.
    Entries marked '{{h|*|Arcanists only}}' count only for the row's first class."""
    have = {w.lower(): w for w in weapon_names(key)}
    out = []
    for part in re.split(r",|<br\s*/?>", nb(cell)):
        m = re.search(r"\{\{\s*h\s*\|\s*\*\s*\|\s*([^}]*?)\s+only\s*\}\}", part)
        if m and not m.group(1).lower().startswith(first_class.lower()[:5]):
            continue
        for w in B.links(part) or [B.clean_text(part)]:
            w = re.sub(r"\s*\(.*\)$", "", nb(w)).strip().lower()
            w = {"ballistae": "ballista", "tomes": "tome", "staves": "staff"}.get(w, w)
            if w in have:
                out.append(have[w])
    return out


NOT_SKILLS = {"critical rate", "critical hit", "crit", "hp", "range", "aid", "fog of war", "experience",
              "lockpick", "ballista", "seize", "hit rate", "avoid", "supply", "chest", "stone", "breath",
              "monster weapon", "hit"}


def _skill_links(cell, first_class=""):
    """Named skills in a class list 'Skills'/'Mastery skill' cell. Gaiden rows pair a playable
    class with a monster: entries marked for the other class only are dropped."""
    s = nb(re.sub(r"<ref[^>]*/>|<ref.*?</ref>", "", cell or "", flags=re.S))
    m = re.match(r"\s*All (.+?) only:", s)
    if m and not m.group(1).lower().startswith(first_class.lower()[:5]):
        return []
    out = []
    for part in re.split(r",|<br\s*/?>|•", s):
        m = re.search(r"\{\{\s*h(?:over)?\s*\|\s*\*\s*\|\s*([^}]*?)\s+only\s*\}\}", part)
        if m and not m.group(1).lower().startswith(first_class.lower()[:5]):
            continue
        bare = re.sub(r"\[\[[^\]]*\]\]|\{\{[^{}]*\}\}", "", part)
        if re.search(r"[A-Za-z]{2,}", bare):
            continue  # a sentence ("Increases maximum range with the unequipped Bow to 5.")
        for mm in B.LINK_RE.finditer(part):
            target, label = mm.group(1).strip(), (mm.group(2) or "").strip()
            name = nb(label or target).strip()
            name = re.sub(r"\s*\((?:skill|Path of Radiance|Radiant Dawn|The Sacred Stones)\)$", "", name)
            if target.lower().startswith(("file:", "image:")) or name.lower() in NOT_SKILLS:
                continue
            mastery = "†" in part[mm.end():mm.end() + 2]
            out.append((re.sub(r"\s+", " ", name), mastery))
    return out


def _note_skills(cell):
    """'Has the [[Steal]] and [[Pick]] skills' / 'Can [[Imitate]]' in a Notes cell."""
    out = []
    s = nb(cell or "")
    for m in re.finditer(r"Has the ((?:\[\[[^\]]+\]\](?:,\s*| and )?)+)\s*(?:skills?|abilit(?:y|ies))", s):
        out += [(n, False) for n in B.links(m.group(1))]
    for m in re.finditer(r"\bCan \[\[([^\]|]+)(?:\|([^\]]*))?\]\]\s*[.;]", s):
        n = (m.group(2) or m.group(1)).strip()
        if n.lower() not in NOT_SKILLS:
            out.append((n[:1].upper() + n[1:], False))
    return [(re.sub(r"\s*\(skill\)$", "", n), ms) for n, ms in out]


# Class skills that the class list doesn't name but the Skills page assigns to classes
# (The Sacred Stones table: Great Shield -> General, ...).
def _fe8_table_classes():
    rows = _skill_rows().get("fe8", [])
    out = {}
    for name, desc, classes in rows:
        for c in classes:
            out.setdefault(c, []).append(name)
    return out


def class_rows(key):
    """Parsed class list rows: dicts with key, name, qualifier, gender, promo, wpn, skills,
    base, gains (class promotion gains, where the list has them)."""
    def build():
        src = BORROW.get(key, key)
        p = page("List of classes in " + GAMES[src][3])
        if not p:
            return []
        cols, rows = parse_class_table(p[1])
        ix = {c: i for i, c in enumerate(cols)}
        out = []
        for r in rows:
            cell = lambda c: r[ix[c]] if c in ix and ix[c] < len(r) else ""
            raw = cell("Class")
            name, q = split_class(raw)
            if not name or name.startswith("JID_"):
                continue
            if UNUSED_RE.search(" ".join(re.findall(r"<ref[^>]*>(?:.*?</ref>)?", raw))) \
                    or B.clean_text(cell("Notes")).rstrip(".").lower() == "unused":
                continue
            full = len(r) == len(cols)
            promo = []
            for c in ("Changes to", "Changes into"):
                for part in re.split(r",|<br\s*/?>", re.sub(r"<ref[^>]*/>|<ref.*?</ref>", "", cell(c), flags=re.S)):
                    n2, q2 = split_class(part)
                    if n2:
                        promo.append(class_key(n2, q2))
            frm = []
            for part in re.split(r",|<br\s*/?>", re.sub(r"<ref[^>]*/>|<ref.*?</ref>", "", cell("Changes from"), flags=re.S)):
                n2, q2 = split_class(part)
                if n2:
                    frm.append((class_key(n2, q2), gender_of(q2)))
            wpn = []
            if "Weapon" in ix:
                wpn = _weapon_list(key, cell("Weapon"), name)
            elif full:
                have = set(weapon_names(key))
                for c in cols:
                    if "weapon levels/" in c.lower():
                        w = c.split("/")[-1]
                        v = B.clean_text(cell(c))
                        if w in have and v and v not in ("—", "-", "–", "--") and w not in wpn:
                            wpn.append(w)
            skills = []
            for c in ("Skills", "Mastery skill"):
                for n2, ms in _skill_links(cell(c), name):
                    skills.append((n2, ms or c == "Mastery skill"))
            skills += _note_skills(cell("Notes"))
            base, gains = {}, {}
            if full:
                for c in cols:
                    head, word = "", c
                    for h in ("Base stats", "Promotion gains"):
                        if c.startswith(h + "/"):
                            head, word = h, c[len(h) + 1:]
                    if head in ("Base stats", "") and (head or word in ("Mov", "Con", "Bld")):
                        lab = stat_label(key, word)
                        v = _int(cell(c))
                        if lab and v is not None:
                            base.setdefault(lab, v)
                    elif head == "Promotion gains":
                        lab = stat_label(key, word)
                        v = _int(cell(c))
                        if lab and v is not None:
                            gains[lab] = v
            out.append({"key": class_key(name, q), "name": name, "q": q, "sex": gender_of(q), "promo": promo,
                        "from": frm, "wpn": wpn, "skills": skills, "base": base, "gains": gains,
                        "tier": B.clean_text(cell("Tier")), "adv": B.clean_text(cell("Advanced")),
                        "rset": nb(B.clean_text(cell("Reclass set"))).strip()})
        if key in ("fe8",):
            extra = _fe8_table_classes()
            for row in out:
                for n2 in extra.get(row["name"], []):
                    if all(n2 != s for s, _ in row["skills"]):
                        row["skills"].append((n2, False))
        return out
    return _memo(("rows", key), build)


def page_promotions(key):
    """{start class key: [target class keys]} gathered from every character page of the game
    (Genealogy and Thracia's class lists have no 'Changes to' column)."""
    def build():
        out = OrderedDict()
        for u in game_json(key)["units"]:
            p = page(u["page"])
            if not p:
                continue
            for e in promo_entries(key, u, p[1], use_class_map=False):
                src = e["from"] or u["cls"]
                for t in [e["cls"]]:
                    lst = out.setdefault(src, [])
                    if t not in lst:
                        lst.append(t)
        return out
    return _memo(("pagepromo", key), build)


def class_map(key):
    """{class key: {"promo": [...], "wpn": [...], "skills": [(name, mastery)]}} merged over rows."""
    def build():
        out = OrderedDict()
        rows = class_rows(key)
        fixes = FIXES.get(key, {})
        for row in rows:
            c = out.setdefault(row["key"], {"promo": [], "wpn": [], "skills": []})
            for t in row["promo"]:
                t = fixes.get((row["key"], t), t)
                if t not in c["promo"] and t != row["key"]:
                    c["promo"].append(t)
            for w in row["wpn"]:
                if w not in c["wpn"]:
                    c["wpn"].append(w)
            same = [r for r in rows if r["key"] == row["key"]]
            generic = [r for r in same if not _personal_q(r["q"])]
            if _personal_q(row["q"]) and generic:
                continue  # one character's skills (Caineghis's Formshift) aren't the class's
            for s_ in row["skills"]:
                if not generic and not all(s_[0] in [x[0] for x in r["skills"]] for r in same):
                    continue  # only characters' rows: keep what they all share
                if s_[0] not in [x[0] for x in c["skills"]]:
                    c["skills"].append(s_)
        pages = page_promotions(key)
        page_pairs = {(norm(_alias(key, a)), norm(_alias(key, b))) for a, bs in pages.items() for b in bs}
        # "Changes from" the other way round (Falcoknight <- Pegasus Knight in Shadow Dragon),
        # only when a character page confirms it (The Blazing Blade's Archsage says
        # "from Mage", but no mage can become one).
        for row in rows:
            for src, _ in row["from"]:
                if src in out and row["key"] not in out[src]["promo"] and row["key"] != src \
                        and (norm(src), norm(row["key"])) in page_pairs:
                    out[src]["promo"].append(row["key"])
        if key in ("fe4", "fe5"):
            # Genealogy and Thracia's lists have no "Changes to": use the character pages.
            for src, targets in pages.items():
                k2 = _find_class(out, src, key)
                if not k2:
                    continue
                for t in targets:
                    t2 = _find_class(out, t, key) or t
                    if t2 not in out[k2]["promo"] and t2 != k2:
                        out[k2]["promo"].append(t2)
        return out
    return _memo(("cmap", key), build)


def class_aliases(key):
    """{loose name: class key} for rows written 'Mage (Wind)' that pages call 'Wind Mage'."""
    def build():
        out = {}
        for r in class_rows(key):
            q = r["q"]
            if q and re.fullmatch(r"[A-Za-z]+", q) and q not in ("M", "F"):
                out.setdefault(norm(q + " " + r["name"]), r["key"])   # "Wind Mage"
                out.setdefault(norm(r["name"] + " " + q), r["key"])   # "Bishop Merric"
        return out
    return _memo(("alias", key), build)


def _alias(key, name):
    if not key or not name:
        return name
    return class_aliases(key).get(norm(name), name)


def _find_class(cmap, name, key=None):
    if not name:
        return None
    if name in cmap:
        return name
    for nm in ([name, _alias(key, name)] if key else [name]):
        n = norm(nm)
        for k in cmap:
            if norm(k) == n:
                return k
    return None


def class_row(key, name, sex=""):
    """The class list row for a class name, preferring the given gender."""
    n = norm(name)
    m = re.search(r"\s([MF])$", (name or "").strip())
    if m:
        sex = m.group(1)
    cands = [r for r in class_rows(key) if norm(r["key"]) == n] \
        or [r for r in class_rows(key) if norm(r["name"]) == n]
    qn = [r for r in class_rows(key) if re.fullmatch(r"[A-Za-z]+", r["q"] or "") and r["q"] not in ("M", "F")
          and n in (norm(r["q"] + " " + r["name"]), norm(r["name"] + " " + r["q"]))]
    if qn:
        cands = qn
    for r in cands:
        if r["sex"] == sex and r["base"]:
            return r
    for r in cands:
        if r["base"]:
            return r
    return cands[0] if cands else None


# ---- the Skills page ----------------------------------------------------------------

def _variant_text(desc, game):
    """Pick a game's version of a Skills-page description with hover notes like
    'A{{h|*|Genealogy of the Holy War}}/B{{h|*|Thracia 776}}' or '{{h|all*|G}}/{{h|one*|T}}'."""
    s = nb(desc)
    marker = r"\{\{\s*h(?:over)?\s*\|\s*([^{}|]*?)\s*\|\s*([^{}]*?)\s*\}\}"
    games = list(SKILL_GAME.values())
    DROP = "\x00"

    def mentions(t):
        return any(g in t for g in games)

    # 1) text hovers that say which game: keep for this game, drop for others
    def repl_text(m):
        txt, note = m.group(1), m.group(2)
        if not mentions(note):
            return txt.rstrip("*")
        if txt.strip() in ("*", ""):
            return m.group(0)  # handled below
        return txt.rstrip("*") if game in note else DROP
    s = re.sub(marker, repl_text, s)
    # 2) empty markers: 'A{{h|*|G1}}/B{{h|*|G2}}' alternatives, or a G1-only phrase
    pat = re.compile(r"\{\{\s*h(?:over)?\s*\|\s*\*?\s*\|\s*([^{}]*?)\s*\}\}")
    for _ in range(10):
        m = pat.search(s)
        if not m:
            break
        note = m.group(1)
        before, after = s[:m.start()], s[m.end():]
        if re.match(r"\s*/", after):
            # alternatives: a whole description (ends with '.') or the last word/link
            if before.rstrip().endswith("."):
                start = 0
            else:
                mm = re.search(r"(\[\[[^\]]*\]\]|\S+)\s*$", before)
                start = mm.start() if mm else len(before)
            chunk = before[start:]
            after = re.sub(r"^\s*/\s*(?:<br\s*/?>)?\s*", "", after)
            m2 = pat.search(after)
            other = after[:m2.start()] if m2 else after
            rest = after[m2.end():] if m2 else ""
            note2 = m2.group(1) if m2 else ""
            keep = chunk if game in note else (other if game in note2 else chunk)
            s = before[:start] + keep + rest
        else:
            k = max(before.rfind(","), before.rfind("."))
            start = k if k >= 0 else 0
            s = (before if game in note else before[:start] + DROP) + after
    # tidy what dropped variants leave behind: 'all/' , 'vendor, by', '. .'
    s = re.sub(r"\s*/\s*" + DROP + "|" + DROP + r"\s*/\s*", "", s)
    s = re.sub(r",\s*" + DROP + r"\s*", " ", s)
    s = s.replace(DROP, "")
    s = re.sub(r"\s*<br\s*/?>\s*", " ", s)
    s = B.clean_text(s)
    s = re.sub(r"\s+([.,])", r"\1", s)
    s = re.sub(r"\.(\s*\.)+", ".", s)
    return s


def _tellius_desc(s, game):
    """Path of Radiance drops sentences about Radiant Dawn; Radiant Dawn keeps them, unprefixed."""
    if game == "fe9":
        return " ".join(x for x in re.split(r"(?<=\.)\s+", s) if "Radiant Dawn" not in x)
    s = s.replace("Radiant Dawn also", "Also").replace(" in Radiant Dawn", "")
    s = re.sub(r"In Radiant Dawn, (\w)", lambda m: "In Radiant Dawn: " + m.group(1), s)
    s = re.sub(r"In Radiant Dawn: (\w)", lambda m: m.group(1).upper(), s)
    return s[:1].upper() + s[1:]


def _tellius_name(cell, game):
    """'[[Guard|Guard <small>(GCN)</small>/<wbr>Cancel <small>(Wii)</small>]]' -> Guard / Cancel."""
    m = B.LINK_RE.search(re.sub(r"\[\[File:[^\]]*\]\]", "", cell))
    if not m:
        return B.clean_text(cell)
    label = re.sub(r"</?small>|<wbr\s*/?>", "", nb(m.group(2) or m.group(1)))
    if "/" in label and ("GCN" in label or "Wii" in label):
        parts = re.split(r"/(?:<wbr>)?", label)
        want = "GCN" if game == "fe9" else "Wii"
        for p_ in parts:
            if want in p_:
                label = p_
                break
        else:
            label = parts[0]
    label = re.sub(r"<small>.*?</small>", "", label)
    label = re.sub(r"\s*\((?:skill|Path of Radiance|Radiant Dawn|GCN|Wii)\)$", "", label.strip())
    return re.sub(r"\s+", " ", B.clean_text(label)).strip()


def _skill_rows():
    """{game key: [(skill name, description, [classes])]} from the Skills page."""
    def build():
        p = page("List of skills in Fire Emblem: Thracia 776")  # redirects to "Skills"
        out = {k: [] for k in SKILL_GAME}
        if not p:
            return out
        text = p[1]
        hs = W.headings(text)
        for i, (off, lv, h) in enumerate(hs):
            if lv != 3:
                continue
            end = next((o for o, l2, _ in hs[i + 1:] if l2 <= 3), len(text))
            sect = text[off:end]
            title = B.clean_text(re.sub(r"\{\{\s*title\s*\|([^}|]*)[^}]*\}\}", r"\1", h))
            for t0 in [m.start() for m in re.finditer(r"^\{\|", sect, re.M)]:
                table = sect[t0:]
                rows = B.parse_table(table)
                header = next((r for r in rows if any("Skill" in c for c in r)), None)
                if not header:
                    continue
                hdr = [B.clean_text(c) for c in header]
                for r in rows:
                    if r is header or len(r) < 3 or r == rows[0] or B.clean_text(r[0]) == "Skill":
                        continue
                    if "Genealogy" in title:
                        name = B.clean_text(re.sub(r"\[\[File:[^\]]*\]\]", "", r[0]))
                        name = re.sub(r"^Item\s*", "", name)
                        im = re.search(r"\{\{\s*Item\s*\|\s*\d+\s*\|\s*([^|}]+)", r[0])
                        if im:
                            name = im.group(1).strip()
                        for gk, col in (("fe4", 2), ("fe5", 3)):
                            if len(r) > col and "{{Y}}" in r[col]:
                                out[gk].append((name, _variant_text(r[1], SKILL_GAME[gk]), []))
                    elif "Sacred Stones" in title:
                        name = re.sub(r"\s*\(.*\)$", "", B.links(r[0])[0] if B.links(r[0]) else B.clean_text(r[0]))
                        classes = [re.sub(r"\s*\(.*\)$", "", c) for c in B.links(r[3])] if len(r) > 3 else []
                        out["fe8"].append((name, B.clean_text(r[2]), classes))
                    elif "Path of Radiance" in title:
                        for gk, col in (("fe9", 2), ("fe10", 3)):
                            if len(r) > col and "{{Y}}" in r[col]:
                                name = _tellius_name(r[0], gk)
                                classes = [re.sub(r"\s*\(.*\)$", "", nb(c)) for c in B.links(r[col])]
                                out[gk].append((name, _tellius_desc(_variant_text(r[1], SKILL_GAME[gk]), gk), classes))
        return out
    return _memo("skillrows", build)


def _all_skill_descs():
    """{name lower: {game key: description}} over every table, for borrowing."""
    def build():
        out = {}
        for gk, rows in _skill_rows().items():
            for name, desc, _ in rows:
                out.setdefault(name.lower(), {}).setdefault(gk, desc)
        return out
    return _memo("alldesc", build)


# ---- game_data ----------------------------------------------------------------------

def game_data(key):
    def build():
        cmap = class_map(key)
        classes = OrderedDict()
        for name, c in cmap.items():
            entry = {"promo": list(c["promo"]), "wpn": list(c["wpn"])}
            if c["skills"]:
                entry["skills"] = [n for n, _ in c["skills"]]
            classes[name] = entry
        # one character's own version of a class ("Lord (Lyn)", "Great Lord (Eirika)"),
        # where it differs from the merged entry above
        who = {norm(u["name"]): u["name"] for u in game_json(BORROW.get(key, key))["units"]}
        fixes = FIXES.get(key, {})
        for r in class_rows(key):
            pq = _personal_q(r["q"])
            if pq and norm(pq) in who and r["key"] in classes:
                promo = [fixes.get((r["key"], t), t) for t in r["promo"] if t != r["key"]]
                base = classes[r["key"]]
                if promo != base["promo"] or r["wpn"] != base["wpn"] or \
                        [n for n, _ in r["skills"]] != base.get("skills", []):
                    v = {"promo": promo, "wpn": list(r["wpn"])}
                    if r["skills"]:
                        v["skills"] = [n for n, _ in r["skills"]]
                    classes.setdefault(f"{r['key']} ({who[norm(pq)]})", v)
        skills = OrderedDict()
        own = _skill_rows().get(key, [])
        for name, desc, _ in own:
            if name not in skills:
                skills[name] = clip(re.sub(r"\bone adjacent allies\b", "one adjacent ally", desc))
        # class skills the game's table lacks (Canto, Steal, Dance, Silencer...)
        wanted = []
        for c in cmap.values():
            wanted += [n for n, _ in c["skills"]]
        for u in game_json(key)["units"]:
            p = page(u["page"])
            if p:
                wanted += [s["name"] for s in unit_data(key, u, p[1]).get("skills", [])]
        descs = _all_skill_descs()
        for n in wanted:
            if n in skills:
                continue
            d = ""
            if n.lower() not in NO_BORROW:
                for gk in BORROW_DESC.get(key, []):
                    d = descs.get(DESC_ALIAS.get(n.lower(), n.lower()), {}).get(gk, "")
                    if d:
                        break
            # the wiki's own slip in Thracia's Dance text ("one adjacent allies")
            skills[n] = clip(re.sub(r"\bone adjacent allies\b", "one adjacent ally", d))
        return {"classes": classes, "skills": skills}
    return copy.deepcopy(_memo(("game", key), build))


# ---- character pages ----------------------------------------------------------------

def game_sections(text, key):
    code = GAMES[key][1]
    hs = W.headings(text)
    out = []
    for i, (off, lv, h) in enumerate(hs):
        if lv == 2 and B.section_code(h) == code:
            end = next((o for o, l2, _ in hs[i + 1:] if l2 <= 2), len(text))
            out.append((off, text[off:end]))
    return out


PARAM_STAT = {"hp": "HP", "str": "Str", "mag": "Mag", "magic": "Mag", "skill": "Skl", "skl": "Skl",
              "spd": "Spd", "luck": "Lck", "lck": "Lck", "def": "Def", "res": "Res", "con": "Con",
              "build": "Bld", "bld": "Bld", "move": "Mov", "mov": "Mov", "wl": "Wlv"}


def _manual_gains(key, tpl, suffix):
    """Gains from {{PromotionGains}} fields with this suffix ('', '1', '2'...).
    Returns (gains dict, has_floor) - Gaiden writes 'x to 36' (stat raised to the class base)."""
    gains, floor = {}, False
    have = stat_labels(key)
    for p_, lab in PARAM_STAT.items():
        if p_ + suffix not in tpl.params:
            continue
        raw = tpl.params[p_ + suffix]
        txt = B.clean_text(raw).replace("−", "-")
        if re.search(r"\bx\b", txt):
            floor = True
            continue
        m = re.fullmatch(r"\s*([-+]?\d+)\s*", txt)
        if not m:
            continue
        v = int(m.group(1))
        if tpl.params.get(p_ + suffix + "+", "").strip() in ("−", "-", "–"):
            v = -abs(v)
        if lab not in have:
            lab = {"Mag": "Str", "Con": "Bld", "Bld": "Con"}.get(lab)
            if lab not in have:
                continue
            if lab in gains:
                continue
        gains[lab] = v
    order = {s: i for i, s in enumerate(have)}
    return dict(sorted(gains.items(), key=lambda kv: order.get(kv[0], 99))), floor


def _item_skills(key, raw):
    """[(name, note)] from a skills field: '{{Item|10|Astra|lock=y}}<br>{{Item|5|Nihil}}{{hover|*|Granted by...}}'."""
    out = []
    if not raw:
        return out
    for part in re.split(r"<br\s*/?>", raw):
        note = ""
        hm = re.search(r"\{\{\s*h(?:over)?\s*\|\s*\*\s*\|\s*([^{}]*)\}\}", part)
        if hm:
            note = B.clean_text(hm.group(1))
        names = []
        for t in W.templates(part):
            if t.name.strip().lower() == "item" and t.params.get("2"):
                names.append((t.params["2"].strip(), t.params.get("lock", "") == "y"))
        if not names:
            for n in B.links(part):
                names.append((re.sub(r"\s*\(.*\)$", "", n), False))
        for n, locked in names:
            n = nb(n).strip()
            if n and n not in ("--", "—"):
                out.append((n, note, locked))
    return out


def _context(text, tpl, heads):
    """(tab label, 'From X' heading class) around a template."""
    tab = ""
    p_ = tpl.parent
    child = tpl
    while p_ is not None:
        if p_.name.strip().lower() == "tab":
            k = child.parent_key or ""
            m = re.match(r"content(\d+)", k)
            if m:
                tab = B.clean_text(p_.params.get("tab" + m.group(1), ""))
            break
        child, p_ = p_, p_.parent
    frm = ""
    sec = ""
    for off, lv, h in heads:
        if off > tpl.start:
            break
        if lv >= 3:
            sec = h
            if lv == 3:
                frm = ""
            m = re.match(r"From (.+)$", B.clean_text(h))
            if m and lv >= 4:
                frm = re.sub(r"\s*\(1\)$", "", m.group(1).strip())
    return tab, frm


def promo_entries(key, unit, text, use_class_map=True):
    """Every promotion step a page gives in this game's section:
    [{"from": class or None, "cls", "gains", "floor", "skills", "auto"}]."""
    out = []
    cmap = class_map(key) if use_class_map else {}
    sex = unit.get("sex", "")
    for off, sect in game_sections(text, key):
        heads = W.headings(sect)
        for tpl in W.templates(sect):
            nm = tpl.name.strip()
            if nm == "PromotionGains Auto":
                prm = [tpl.params.get(str(i), "").strip() for i in range(1, 8)]
                frm, targets = prm[1], [t for t in prm[2:] if t]
                if not frm or not targets:
                    continue
                fr = class_row(key, frm, sex) if use_class_map else None
                for t in targets:
                    gains = {}
                    if use_class_map and key in AUTO_IS_BASE_DIFF:
                        tr = class_row(key, t, sex)
                        if fr and tr and fr["base"] and tr["base"]:
                            gains = {s: tr["base"][s] - fr["base"][s] for s in stat_labels(key)
                                     if s in tr["base"] and s in fr["base"]}
                    out.append({"from": _strip_sex(frm), "cls": _strip_sex(t), "gains": gains,
                                "floor": key in AUTO_IS_FLOOR,
                                "skills": [], "auto": True, "first": True})
            elif nm == "PromotionGains":
                suffixes = [s for s in ("1", "2", "3", "4", "") if "class" + s in tpl.params]
                tab, frm_head = _context(sect, tpl, heads)
                steps = []
                for s in suffixes:
                    n2, q2 = split_class(tpl.params["class" + s])
                    if not n2:
                        continue
                    gains, floor = _manual_gains(key, tpl, s)
                    steps.append({"cls": class_key(n2, q2) if q2 and re.fullmatch(r"[2-9]", q2) else n2,
                                  "gains": gains, "floor": floor,
                                  "skills": _item_skills(key, tpl.params.get("skills" + s, ""))})
                if not steps:
                    continue
                frm = frm_head or None
                if not frm and tab and norm(tab) not in [norm(st["cls"]) for st in steps]:
                    frm = tab
                # place each later step: after the previous one (tiers) or beside it (choices)
                prev_parent = frm
                for i, st in enumerate(steps):
                    if i == 0:
                        parent = frm
                    else:
                        before = steps[i - 1]["cls"]
                        bk = _find_class(cmap, before, key)
                        pk = _find_class(cmap, prev_parent, key) if prev_parent else _find_class(cmap, unit["cls"], key)
                        if bk and _find_class({t: 1 for t in cmap[bk]["promo"]}, st["cls"], key):
                            parent = before
                        elif pk and _find_class({t: 1 for t in cmap[pk]["promo"]}, st["cls"], key):
                            parent = prev_parent
                        elif key in SEQUENTIAL:
                            parent = before
                        else:
                            parent = prev_parent
                    out.append({"from": parent, "cls": st["cls"], "gains": st["gains"], "floor": st["floor"],
                                "skills": st["skills"], "auto": False, "first": i == 0})
                    prev_parent = parent
    return out


def _strip_sex(name):
    return re.sub(r"\s+[MF]$", "", (name or "").strip())


def first_charstats(text, key):
    for off, sect in game_sections(text, key):
        for t in W.templates(sect):
            if t.name.startswith("CharStats"):
                return t
    return None


def reclass_classes(text, key):
    """Classes in the page's reclass tabs ({{GrowthRates Auto|FE11|Abel|Archer|Sniper}})."""
    out = []
    for off, sect in game_sections(text, key):
        for t in W.templates(sect):
            if t.name.strip() == "GrowthRates Auto":
                for i in range(4, 8):
                    v = t.params.get(str(i), "").strip()
                    if v and not re.fullmatch(r"\d+", v):
                        out.append(_strip_sex(v))
    return list(dict.fromkeys(out))


def _personal_q(q):
    """The character a row belongs to ('Zelgius' in 'Marshall (Zelgius)'), else ''."""
    head = (q or "").split(";")[0].split(",")[0].strip()
    if head and head[0].isupper() and head not in ("M", "F", "Part IV"):
        return head
    return ""


def class_skills(key, name, sex="", who=""):
    """Class skills for a class, from the rows that fit the unit: its own row when the list
    has one ('Paladin (Titania)'), never another character's ('Marshall (Zelgius)'), and the
    unit's gender when the list splits them (Path of Radiance's male Bow Knight has Sol as
    mastery skill, the female one doesn't)."""
    cmap = class_map(key)
    k = _find_class(cmap, name, key)
    if not k:
        return []
    rows = [r for r in class_rows(key) if r["key"] == k]
    mine = [r for r in rows if who and norm(_personal_q(r["q"])) == norm(who)]
    if mine:
        rows = mine
    else:
        rows = [r for r in rows if not _personal_q(r["q"])] or rows
        if sex and any(r["sex"] == sex for r in rows):
            rows = [r for r in rows if r["sex"] in (sex, "")]
    out = []
    for r in rows:
        for n, ms in r["skills"]:
            if n not in [x[0] for x in out]:
                out.append((n, ms))
    return out


NO_PROMO_RE = re.compile(r"[^.\n]*\b(?:inability to promote|unable to promote|cannot be promoted|cannot promote|"
                         r"can never promote|has no promotion)\b[^.\n]*", re.I)


def cannot_promote(key, unit, page_text):
    """The page says this unit can't promote in this game (Sothe in Path of Radiance,
    Deirdre in Genealogy) - then the class list's promotions don't apply to them."""
    first = re.escape(unit.get("name", "").split()[0]) if unit.get("name") else "@@"
    for off, sect in game_sections(page_text, key):
        sect = re.sub(r"==+[^=\n]*(?:Support|Conversation)[^=\n]*==+.*", "", sect, flags=re.S | re.I)
        for m in NO_PROMO_RE.finditer(sect):
            sent = m.group(0)
            if re.search(r"\buntil\b", sent, re.I):
                continue
            # the phrase is about this unit ("he", "she", the unit's name just before it),
            # not a support partner
            pos = re.search(r"inability|unable|cannot|can never|has no", sent, re.I).start()
            before = sent[max(0, pos - 80):pos]
            others = {norm(u["name"]) for u in game_json(key)["units"]} - {norm(unit.get("name", ""))}
            names = {norm(x) for x in re.findall(r"\[\[([^\]|#]+)", before)}
            if names & others or not re.search(r"\b(?:he|she|his|her)\b|" + first, before, re.I):
                continue
            return True
    return False


def _char_row(key, unit):
    """A class row kept for this character ('Lord (Lyn)', 'Great Lord (Eirika)')."""
    who = {norm(unit.get("name", "")), norm(unit.get("page", ""))}
    for r in class_rows(key):
        if r["q"] and norm(r["q"]) in who and norm(r["name"]) == norm(_alias(key, unit.get("cls", ""))):
            return r
    return None


def _start_class(key, unit, page_text):
    """The unit's class as the class list names it: the data's name, else the CharStats
    'classlink' (Altena's "Wyvern Knight" -> Wyvern Rider), else a loose match
    (Meg's "Armor Sword" -> Armored Sword)."""
    cmap = class_map(key)
    cls = unit.get("cls", "")
    if _find_class(cmap, cls, key) or not page_text:
        return cls
    cs = first_charstats(page_text, key)
    link = B.clean_text(cs.params.get("classlink", "")) if cs is not None else ""
    if link and _find_class(cmap, link, key):
        return _find_class(cmap, link, key)
    stem = lambda x: re.sub(r"(ed|s)\b", "", nb(x).lower())  # noqa: E731
    for k in cmap:
        if stem(k) == stem(cls):
            return k
    return cls


def unit_data(key, unit, page_text):
    cmap = class_map(key)
    nk = lambda x: norm(_alias(key, x))  # noqa: E731
    start = _start_class(key, unit, page_text)
    sk = _find_class(cmap, start, key) or start
    entries = promo_entries(key, unit, page_text) if page_text else []
    crow = _char_row(key, unit)
    # --- promotions on the unit's own class line
    promo, seen = [], set()
    own = {nk(start)}
    known_targets = {nk(t) for t in (crow["promo"] if crow else cmap.get(sk, {}).get("promo", []))}
    pending = list(entries)
    for _ in range(6):
        nxt = []
        for e in pending:
            par = e["from"]
            if par is None:
                # no "from" on the page: it's the unit's own class, unless the class list
                # says the unit's class can't become this (a reclass option's promotion)
                ok = (not known_targets) or nk(e["cls"]) in known_targets or not e["first"]
                par_n = nk(start) if ok else None
            else:
                par_n = nk(par)
            if par_n in own:
                k = (par_n, nk(e["cls"]))
                if k in seen:
                    continue
                seen.add(k)
                item = {"cls": _display_class(cmap, e["cls"], key)}
                if e["gains"]:
                    # Gaiden pages give 'x to 36' for some stats (raised to the class base)
                    # and plain numbers for the rest: keep the plain ones
                    item["gains"] = e["gains"]
                hows = []
                if par_n != nk(start):
                    hows.append("from " + _display_class(cmap, par, key))
                if nk(e["cls"]) == nk(start) == par_n:
                    hows.append("same class, new title")
                if e["floor"]:
                    hows.append(("rest" if e["gains"] else "stats") + " rise to class base")
                if hows:
                    h = "; ".join(hows)
                    if len(h) > 40:
                        h = h.replace(" rise to class base", " to class base")
                    item["how"] = h[:40]
                item["_skills"] = e["skills"]
                promo.append(item)
                own.add(nk(e["cls"]))
            else:
                nxt.append(e)
        if len(nxt) == len(pending):
            break
        pending = nxt
    srow = class_row(key, start, unit.get("sex", ""))
    advanced = bool(srow) and srow["adv"] in ("Yes", "Advanced") and key != "fe10"
    if not promo and not advanced and not (page_text and cannot_promote(key, unit, page_text)):
        # fall back on the class list: targets, and gains only where the list has class
        # promotion gains (The Blazing Blade, The Sacred Stones, Radiant Dawn). Classes the
        # list marks as advanced get none (Perne's Thief Fighter -> Dancer is Lara's alone).
        visited = {nk(start)}
        queue = [(sk, None, crow["promo"] if crow else None)]
        while queue:
            c, par, targets = queue.pop(0)
            ck = _find_class(cmap, c, key)
            if targets is None:
                targets = cmap[ck]["promo"] if ck else []
            for t in targets:
                if nk(t) in visited:
                    continue
                visited.add(nk(t))
                item = {"cls": _display_class(cmap, t, key)}
                tr = class_row(key, t, unit.get("sex", ""))
                if tr and tr["gains"]:
                    item["gains"] = _order(key, tr["gains"])
                if par is not None:
                    item["how"] = ("from " + _display_class(cmap, c, key))[:40]
                elif key in AUTO_IS_FLOOR or key == "fe2":
                    item["how"] = "stats rise to class base"
                item["_skills"] = []
                promo.append(item)
                queue.append((t, c, None))
    # --- reclass options (Shadow Dragon / New Mystery reclass sets, from the class list's
    # "Reclass set" column: e.g. "Base male A" units can take any "Base/Advanced male A" class)
    reclass = []
    if key in ("fe11", "fe12") and srow and re.match(r"(Base|Advanced) ", srow["rset"]):
        group = srow["rset"].split(" ", 1)[1]
        if key == "fe12":
            # New Mystery's character pages give male units classes from both male sets
            # (Draug the Knight: Sniper, Swordmaster...): only the gender counts there
            group = group.split(" ")[0]
        line = {nk(start)} | {nk(p_["cls"]) for p_ in promo}
        for r in class_rows(key):
            rg = r["rset"].split(" ", 1)[-1]
            if key == "fe12":
                rg = rg.split(" ")[0]
            if rg != group or not re.match(r"(Base|Advanced) ", r["rset"]):
                continue
            if r["sex"] and unit.get("sex") and r["sex"] != unit["sex"]:
                continue
            if srow["rset"].startswith("Advanced") and not r["rset"].startswith("Advanced"):
                continue  # promoted units only reclass into promoted classes
            c = _display_class(cmap, r["key"], key)
            if nk(c) not in line and c not in reclass:
                reclass.append(c)
    # --- skills
    skills = []
    names = set()

    def add(n, how):
        if n.lower() in names:
            return
        names.add(n.lower())
        skills.append({"name": n, "how": how[:40]})
    sex = unit.get("sex", "")
    start_sk = class_skills(key, start, sex, unit.get("name", ""))
    class_sk = {n.lower(): (n, ms) for n, ms in start_sk}
    cs = first_charstats(page_text, key) if page_text else None
    own_skills = _item_skills(key, cs.params.get("skills", "")) if cs is not None else []
    personal, from_class = [], []
    for n, note, locked in own_skills:
        if re.match(r"hidden", note, re.I):
            continue
        n = _skill_name(key, n)
        m = re.match(r"Granted by (.+)", note)
        if m:
            personal.append((n, "Weapon (" + m.group(1).strip().rstrip(".") + ")"))
        elif n.lower() in class_sk and "personal" not in note.lower():
            from_class.append((n, "Class (" + _display_class(cmap, start, key) + ")"))
        else:
            personal.append((n, "Personal"))
    for n, how in personal + from_class:
        add(n, how)
    # class skills of the starting class (from the class list)
    for n, ms in start_sk:
        kind = {"fe9": "Occult scroll", "fe10": "Mastery"}.get(key, "Class") if ms else "Class"
        add(n, kind + " (" + _display_class(cmap, start, key) + ")")
    # skills gained on promotion (page), then the promoted classes' class skills (class list)
    for p_ in promo:
        for n, note, locked in p_.get("_skills", []):
            if re.match(r"hidden", note, re.I):
                continue
            add(_skill_name(key, n), "Promotion (" + p_["cls"] + ")")
    for p_ in promo:
        for n, ms in class_skills(key, p_["cls"], sex, unit.get("name", "")):
            if key == "fe9" and ms:
                add(n, "Occult scroll (" + p_["cls"] + ")")
            else:
                add(n, ("Mastery" if ms and key == "fe10" else "Class") + " (" + p_["cls"] + ")")
    for p_ in promo:
        p_.pop("_skills", None)
    out = {"promo": promo}
    if reclass:
        out["reclass"] = reclass
    out["skills"] = skills
    return out


def _skill_name(key, n):
    n = re.sub(r"\s+", " ", nb(n)).strip()
    return n


def _order(key, gains):
    order = {s: i for i, s in enumerate(stat_labels(key))}
    return dict(sorted(gains.items(), key=lambda kv: order.get(kv[0], 99)))


def _display_class(cmap, name, key=None):
    """The class list's key for a name when there is one ('Falcon Knight' -> 'Falcoknight')."""
    k = _find_class(cmap, name, key)
    return k or re.sub(r"\s+", " ", nb(name)).strip()


# ---- checks -------------------------------------------------------------------------

def verify(keys=("fe1", "fe4", "fe5", "fe6", "fe7", "fe8", "fe9", "fe10", "fe12")):
    """How often a hand-written {{PromotionGains}} equals the class base difference."""
    res = {}
    for key in keys:
        same = diff = 0
        examples = []
        for u in game_json(key)["units"]:
            p = page(u["page"])
            if not p:
                continue
            for e in promo_entries(key, u, p[1]):
                if e["auto"] or not e["gains"] or e["floor"]:
                    continue
                fr = class_row(key, e["from"] or u["cls"], u.get("sex", ""))
                tr = class_row(key, e["cls"], u.get("sex", ""))
                if not (fr and tr and fr["base"] and tr["base"]):
                    continue
                calc = {s: tr["base"][s] - fr["base"][s] for s in e["gains"] if s in tr["base"] and s in fr["base"]}
                ok = all(calc[s] == e["gains"][s] for s in calc) and calc
                if ok:
                    same += 1
                else:
                    diff += 1
                    if len(examples) < 3:
                        examples.append((u["name"], e["cls"], e["gains"], calc))
        res[key] = (same, diff, examples)
    return res


def build_all():
    out = OrderedDict()
    for key in KEYS:
        units = OrderedDict()
        for u in game_json(key)["units"]:
            p = page(u["page"])
            units[u["id"]] = unit_data(key, u, p[1] if p else "")
        out[key] = {"game": game_data(key), "units": units}
    return out


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "verify":
        for k, v in verify().items():
            print(k, v[0], "same,", v[1], "different", v[2])
        sys.exit()
    res = build_all()
    path = os.path.join(HERE, "classic_out.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    for k, v in res.items():
        us = v["units"].values()
        print(k, "units", len(v["units"]), "promo", sum(1 for u in us if u["promo"]),
              "skills", sum(1 for u in us if u["skills"]), "classes", len(v["game"]["classes"]),
              "skilldefs", len(v["game"]["skills"]))
