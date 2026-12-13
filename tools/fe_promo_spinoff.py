"""Promotions and skills for the spin-off group: Three Houses (fe16), Three Hopes (fewa2),
Warriors (fewa), Heroes (feh), Tokyo Mirage Sessions (tms) and Shadows (fesh).

Cache only: fe_wiki's network call is replaced before anything is read. Titles that
would be needed but aren't cached are collected in NEEDED.

    python3 -I -B spinoff.py      # writes spinoff_out.json next to this file
"""
import html
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fe_wiki as W  # noqa: E402


import build_fe as B  # noqa: E402  (same fe_wiki module, so also cache only)

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fire-emblem", "data")
HERE = os.path.dirname(os.path.abspath(__file__))
KEYS = ["fe16", "fewa2", "fewa", "feh", "tms", "fesh"]
CODE = {"fe16": "FE16", "fewa2": "FEWA2", "fewa": "FEWA1", "feh": "FEH", "tms": "TMSFE", "fesh": "FESH"}
NEEDED = set()
_page_memo, _game_memo, _data_memo = {}, {}, {}


# ---- small helpers -------------------------------------------------------------

def page(title, need=True):
    """(real title, text) from the cache, or None (and the title noted as needed)."""
    if title not in _page_memo:
        try:
            _page_memo[title] = W.pages([title]).get(title)
        except RuntimeError:
            _page_memo[title] = None
    if _page_memo[title] is None and need:
        NEEDED.add(title)
    return _page_memo[title]


def data(key):
    if key not in _data_memo:
        with open(os.path.join(DATA, key + ".json"), encoding="utf-8") as f:
            _data_memo[key] = json.load(f)
    return _data_memo[key]


def text_of(s):
    s = re.sub(r"<br\s*/?>", " ", s or "")
    s = re.sub(r"<small>|</small>", " ", s)
    t = B.clean_text(s).replace("⁠", "").replace("\xa0", " ")
    return re.sub(r"\s+", " ", t).strip()


def cut(s, n):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[:n - 1].rstrip(" ,;:") + "…"


def desc(s):
    return cut(text_of(s), 160)


def name_of(s):
    """A skill or class name from a table cell or template value."""
    return re.sub(r"\s+", " ", html.unescape(text_of(s))).strip()


def link_names(cell):
    """Link labels in a cell ("[[Lockpick (ability)|Lockpick]]" -> "Lockpick"), else its text."""
    cell = re.sub(r"\[\[(?:File|Image):[^\]]*\]\]", "", cell or "")
    got = [re.sub(r"\s+", " ", x.replace("\xa0", " ")).strip() for x in B.links(cell)]
    got = [x for x in got if x]
    return got or ([name_of(cell)] if name_of(cell) else [])


def tables(text):
    """[(offset, rows)] for every wikitable in text."""
    return [(m.start(), B.parse_table(text[m.start():])) for m in re.finditer(r"^\s*\{\|", text, re.M)]


def header_index(rows, want):
    """(header row index, {lowercased header: column}) for the first row that has `want`."""
    for i, r in enumerate(rows[:4]):
        heads = [text_of(c).lower() for c in r]
        if want in heads:
            return i, {h: j for j, h in enumerate(heads)}
    return None, {}


def game_section(text, code):
    """The == {{CODE}} == section of a character page ('' if none)."""
    hs = W.headings(text)
    for i, (o, lv, h) in enumerate(hs):
        if lv == 2 and B.section_code(h) == code:
            end = next((o2 for o2, l2, _ in hs[i + 1:] if l2 <= 2), len(text))
            return text[o:end]
    return ""


def subsection(sect, title):
    """A === title === part of a game section."""
    hs = W.headings(sect)
    for i, (o, lv, h) in enumerate(hs):
        if lv >= 3 and text_of(h).lower() == title.lower():
            end = next((o2 for o2, l2, _ in hs[i + 1:] if l2 <= lv), len(sect))
            return sect[o:end]
    return ""


def item_names(v):
    """Names in a list of {{Item|16|Name|...}} templates (or plain links)."""
    out = []
    for t in W.templates(v or ""):
        if t.name.strip().lower() == "item" and t.params.get("2"):
            out.append(name_of(t.params["2"]))
    if not out:
        out = [x for x in link_names(v) if x]
    return [x for x in out if x]


def stat_block(key, unit, text):
    """The stat template the planner's build used for this unit (same choice as build_fe)."""
    found = B.find_blocks(key, CODE[key], [(unit["page"], text)])
    if not found:
        sub = page(unit["page"] + "/Stats", need=False)
        if sub:
            found = B.find_blocks(key, CODE[key], [sub])
    if not found:
        return None
    return B.pick_template(found)[0]


def skill_key(name, skills):
    """Match a unit's skill name to a game_data skill key: "Sword Prowess Lv 1" -> "Sword Prowess"."""
    if name in skills:
        return name, ""
    m = re.match(r"^(.*?)\s*Lv\.?\s*(\d+)$", name)
    if m and m.group(1) in skills:
        return m.group(1), "Lv " + m.group(2)
    low = {k.lower(): k for k in skills}
    if name.lower() in low:
        return low[name.lower()], ""
    return name, ""


class Skills:
    """Ordered, de-duplicated skill list for one unit."""

    def __init__(self, known):
        self.known, self.out, self.seen = known, [], set()

    def add(self, name, how):
        name = re.sub(r"\s+", " ", (name or "").replace("\xa0", " ")).strip()
        if not name or name in ("—", "-", "--", "N/A"):
            return
        name, lv = skill_key(name, self.known)
        if name in self.seen:
            return
        self.seen.add(name)
        how = f"{how}, {lv}" if lv and how else (how or lv)
        self.out.append({"name": name, "how": cut(how, 40)})


def skill_tables(text, skip_sections=()):
    """{name: description} from list-page tables with a name column and an Effect column."""
    out = {}
    heads = W.headings(text)
    for off, rows in tables(text):
        sect = text_of(W.section_at(heads, off) or "")
        if sect in skip_sections:
            continue
        hi = None
        for i, r in enumerate(rows[:4]):
            hs = [text_of(c).lower() for c in r]
            if any(h in ("effect", "description", "description (level 1)") for h in hs):
                hi = i
                break
        if hi is None:
            continue
        hs = [text_of(c).lower() for c in rows[hi]]
        ecol = next(j for j, h in enumerate(hs) if h in ("effect", "description", "description (level 1)"))
        for r in rows[hi + 1:]:
            # header "Ability" spans an icon column and a name column in some tables
            shift = len(r) - len(hs)
            if shift < 0 or len(r) <= ecol + shift:
                continue
            # the name is the column just before the effect ("Ability" spans icon + name)
            name_cell = r[ecol + shift - 1] if ecol + shift >= 1 else r[0]
            d = desc(r[ecol + shift])
            for n in link_names(re.sub(r"<br\s*/?>", "\n", name_cell)) if "[[" in name_cell else [name_of(name_cell)]:
                if n and n not in out:
                    out[n] = d
    return out


# ---- game data -----------------------------------------------------------------

FE16_WPN = ["Sword", "Lance", "Axe", "Bow", "Brawl", "Reason", "Faith"]  # skill bonus column order


def fe16_game():
    classes, skills = {}, {}
    got = page("List of classes in Fire Emblem: Three Houses")
    if got:
        for off, rows in tables(got[1]):
            for r in rows:
                if len(r) < 70 or not B.links(r[0]):
                    continue
                name, tier = name_of(r[0]), text_of(r[2])
                if not tier or re.search(r"\bUnused\b", text_of(r[-1])):
                    continue  # monsters and unused classes
                bonus = r[46:53]  # Sword, Lance, Axe, Bow, Brawling, Reason, Faith
                wpn = [w for w, v in zip(FE16_WPN, bonus) if re.match(r"\+?[1-9]", text_of(v))]
                classes[name] = {"promo": [], "wpn": wpn, "_tier": tier, "_note": text_of(r[-1])}
    generic = set()
    got = page("List of skills in Fire Emblem: Three Houses")  # redirects to List of abilities in ...
    if got:
        skills = skill_tables(got[1])
        # skill-level abilities everyone learns (no character named in "Learned at")
        heads = W.headings(got[1])
        for off, rows in tables(got[1]):
            if text_of(W.section_at(heads, off)) != "Skill level abilities":
                continue
            for r in rows[2:]:
                if len(r) >= 4 and ":" not in text_of(r[3]) and "certain units" not in text_of(r[3]):
                    generic.update(link_names(r[1]))
    page("List of combat arts in Fire Emblem: Three Houses")  # not cached: noted as needed
    return {"classes": classes, "skills": skills, "_generic": generic}


WA2_ICON = {"SwordWA2": "Sword", "LanceWA2": "Lance", "AxeWA2": "Axe", "BowWA2": "Bow",
            "TomeWA2": "Tome", "BrawlingWA2": "Brawl"}
WA_ICON = {"SwordWA": "Sword", "LanceWA": "Lance", "AxeWA": "Axe", "BowWA": "Bow", "TomeWA": "Tome",
           "StoneWA": "Stone"}  # StaffWA/ClawWA: not weapon types in the planner's Warriors data


def icons(cell, table, allowed):
    out = []
    for n in re.findall(r"\{\{\s*(\w+)\s*\}\}", cell or ""):
        w = table.get(n)
        if w and w in allowed and w not in out:
            out.append(w)
    return out


def fewa2_game():
    classes, skills = {}, {}
    allowed = set(data("fewa2")["weapons"])
    got = page("List of classes in Fire Emblem Warriors: Three Hopes")
    if got:
        heads = W.headings(got[1])
        for off, rows in tables(got[1]):
            sect = text_of(W.section_at(heads, off))
            if sect not in ("Generic classes", "Character-exclusive classes"):
                continue
            hi, col = header_index(rows, "class")
            if hi is None:
                continue
            for r in rows[hi + 1:]:
                if len(r) < 10:
                    continue
                name = link_names(r[0])[0]
                if "variant" in name.lower():
                    name = name_of(r[0])
                promo = [n for n in link_names(r[col["promotes to"]]) if n != "—"]
                classes[name] = {"promo": promo, "wpn": icons(r[6], WA2_ICON, allowed),
                                 "_tier": text_of(r[3]), "_from": link_names(r[col["promotes from"]]),
                                 "_unit": link_names(r[8]), "_note": text_of(r[9]),
                                 "_exclusive": sect.startswith("Character")}
    personal = {}
    got = page("List of skills in Fire Emblem Warriors: Three Hopes")
    if got:
        skills = skill_tables(got[1])
        # personal abilities and whose they are ("Reign" -> Dimitri); a row may list several
        # abilities with one effect, their owners in the same order
        heads = W.headings(got[1])
        for off, rows in tables(got[1]):
            top, sub = "", ""
            for o, lv, h in heads:
                if o > off:
                    break
                if lv == 2:
                    top, sub = text_of(h), ""
                elif lv == 3:
                    sub = text_of(h)
            if top != "Personal abilities":
                continue
            kind = (re.search(r"Unique (\w+) Abilities", sub) or [None, ""])[1].lower()
            hi, col = header_index(rows, "personal ability of")
            if hi is None:
                continue
            for r in rows[hi + 1:]:
                oc = col["personal ability of"] + (len(r) - len(rows[hi]))
                if oc >= len(r):
                    continue
                names = [link_names(x) for x in re.split(r"<br\s*/?>", r[oc - 2])]
                owners = [link_names(x) for x in re.split(r"<br\s*/?>", r[oc])]
                if len(names) == 1:
                    owners = [sum(owners, [])]
                for ns, os_ in zip(names, owners):
                    for o in os_:
                        for n in ns:
                            personal.setdefault(o, []).append((n, kind))
    return {"classes": classes, "skills": skills, "_personal": personal}


def wa_class_name(cell):
    """'[[Lord]] <small>(Marth)</small>' -> 'Lord (Marth)'."""
    base = link_names(re.sub(r"<small>.*?</small>", "", cell, flags=re.S))
    base = base[0] if base else name_of(cell)
    q = re.search(r"<small>\s*\(([^)]*)\)\s*</small>", cell)
    return f"{base} ({text_of(q.group(1))})" if q else base


def fewa_game():
    classes, skills = {}, {}
    allowed = set(data("fewa")["weapons"])
    got = page("List of classes in Fire Emblem Warriors")
    if got:
        heads = W.headings(got[1])
        rows_all = []
        for off, rows in tables(got[1]):
            if text_of(W.section_at(heads, off)) != "Playable classes":
                continue
            hi, col = header_index(rows, "class")
            for r in rows[hi + 1:]:
                if len(r) >= 9:
                    rows_all.append((r, col))
        for r, col in rows_all:
            classes[wa_class_name(r[0])] = {"promo": [], "wpn": icons(r[col["weapons"]], WA_ICON, allowed),
                                            "_chars": link_names(r[col["character(s)"]]),
                                            "_tier": text_of(r[col["tier"]])}
        keys = list(classes)

        def resolve(nm):
            if nm in classes:
                return nm
            base = re.sub(r"\s*\(.*\)$", "", nm)
            same = [k for k in keys if re.sub(r"\s*\(.*\)$", "", k) == base]
            if len(same) == 1:
                return same[0]
            words = set(re.findall(r"\w+", nm[len(base):]))
            best = [k for k in same if words & set(re.findall(r"\w+", k[len(base):]))]
            return best[0] if best else None

        # promotions from both "Promotes to" and the target's "Promotes from"
        for r, col in rows_all:
            me = wa_class_name(r[0])
            for cell, forward in ((r[col["promotes to"]], True), (r[col["promotes from"]], False)):
                for part in re.split(r"<br\s*/?>", cell):
                    if not B.links(part):
                        continue
                    other = resolve(wa_class_name(part))
                    if not other:
                        continue
                    src, dst = (me, other) if forward else (other, me)
                    if dst not in classes[src]["promo"]:
                        classes[src]["promo"].append(dst)
    got = page("List of skills in Fire Emblem Warriors")  # redirects to Crests (Warriors)
    if got:
        heads = W.headings(got[1])
        for off, rows in tables(got[1]):
            hi, col = header_index(rows, "effect")
            if hi is None:
                continue
            for r in rows[hi + 1:]:
                if len(r) <= col["effect"]:
                    continue
                for n in link_names(r[0]):
                    skills.setdefault(n, desc(r[col["effect"]]))
    return {"classes": classes, "skills": skills}


def feh_game():
    # The skills list is a stub pointing at subpages that aren't cached.
    for sub in ("Assist skills", "Special skills", "Passive skills"):
        page(f"List of skills in Fire Emblem Heroes/{sub}")
    return {"classes": {}, "skills": {}}


TMS_LIST = "List of skills in Tokyo Mirage Sessions ♯FE"


def tms_game():
    skills = {}
    got = page(TMS_LIST)
    if got:
        for off, rows in tables(got[1]):
            hi, col = header_index(rows, "effect")
            if hi is None:
                continue
            for r in rows[hi + 1:]:
                if len(r) <= col["effect"]:
                    continue
                n = (link_names(r[col["skill"]]) or [""])[0]
                if n and n not in skills:
                    skills[n] = desc(r[col["effect"]])
    page("List of classes in Tokyo Mirage Sessions ♯FE")  # not cached: noted as needed
    return {"classes": {}, "skills": skills}


def fesh_game():
    skills = {}
    got = page("List of skills in Fire Emblem Shadows")  # redirects to Magic Skills
    if got:
        for off, rows in tables(got[1]):
            hi, col = header_index(rows, "magic")
            if hi is None:
                continue
            dcol = next(j for h, j in col.items() if h.startswith("description"))
            for r in rows[hi + 1:]:
                if len(r) <= dcol:
                    continue
                n = (link_names(r[col["magic"]]) or [""])[0]
                if n:
                    skills.setdefault(n, desc(r[dcol]))
    return {"classes": {}, "skills": skills}


GAME_FN = {"fe16": fe16_game, "fewa2": fewa2_game, "fewa": fewa_game, "feh": feh_game,
           "tms": tms_game, "fesh": fesh_game}


def _game_full(key):
    if key not in _game_memo:
        _game_memo[key] = GAME_FN[key]()
    return _game_memo[key]


def game_data(key):
    g = _game_full(key)
    return {"classes": {k: {"promo": v["promo"], "wpn": v["wpn"]} for k, v in g["classes"].items()},
            "skills": dict(g["skills"])}


# ---- units ---------------------------------------------------------------------

FE16_RANKS = ["E", "E+", "D", "D+", "C", "C+", "B", "B+", "A", "A+", "S", "S+"]
FE16_SKILL = {"Sword": "Sword", "Lance": "Lance", "Axe": "Axe", "Bow": "Bow", "Brawl": "Brawling",
              "Reason": "Reason", "Faith": "Faith", "Auth": "Authority", "Armor": "Armor",
              "Riding": "Riding", "Flying": "Flying"}
FE16_ICON = {"Sword16": "Sword", "Lance16": "Lance", "Axe16": "Axe", "Bow16": "Bow", "Brawling16": "Brawling",
             "Reason16": "Reason", "Faith16": "Faith", "Authority16": "Authority", "Armor16": "Armor",
             "Riding16": "Riding", "Flying16": "Flying"}
# Skill-level slots that hold a character's own combat arts/spells/abilities (the rest
# of the rank list is the same for everyone): weapon C+ and A, all Reason, Faith C and up,
# Authority. Used for Linhardt's page, which still has the old full ability table.
FE16_OWN = {"Sword": {"E+", "C+", "A"}, "Lance": {"C+", "A"}, "Axe": {"C+", "A"}, "Bow": {"C+", "A"},
            "Brawling": {"C+", "A"}, "Reason": set(FE16_RANKS), "Faith": {"C", "B", "A", "A+"},
            "Authority": set(FE16_RANKS)}


def learned_at(cell):
    """'{{Reason16}} D' -> 'Reason D'."""
    m = re.search(r"\{\{\s*(\w+?)\s*\}\}\s*([SABCDE]\+?)", cell or "")
    if m and m.group(1) in FE16_ICON:
        return FE16_ICON[m.group(1)], m.group(2)
    return None, None


def fe16_unit(unit, text, g):
    sk = Skills(g["skills"])
    sect = game_section(text, "FE16")
    abl = next((t for t in W.templates(sect) if t.name.strip() == "AbilityListFE16"), None)
    if abl:
        p = {k.strip(): v for k, v in abl.params.items()}
        if p.get("Personal"):
            sk.add(name_of(p["Personal"]),
                   "Personal" + (" (Part I)" if p.get("Personal2") else ""))
        if p.get("Personal2"):
            sk.add(name_of(p["Personal2"]), "Personal (Part II)")
    tpl = stat_block("fe16", unit, text)
    if tpl is not None:
        for n in item_names(tpl.params.get("skills")):
            sk.add(n, "Starting")
        for n in item_names(tpl.params.get("combatarts")):
            sk.add(n, "Starting combat art")
    legacy = None
    if abl:
        p = {k.strip(): v for k, v in abl.params.items()}
        if p.get("BuddingSkill"):
            sk.add(name_of(p["BuddingSkill"]), f"Budding talent ({name_of(p.get('BuddingTalent', ''))})".replace(" ()", ""))
        rows = []
        for k, v in p.items():
            m = re.fullmatch(r"(Sword|Lance|Axe|Bow|Brawl|Reason|Faith|Auth|Armor|Riding|Flying)([SABCDE]\+?)", k)
            if m and v.strip():
                skl = FE16_SKILL[m.group(1)]
                rows.append((list(FE16_SKILL.values()).index(skl), FE16_RANKS.index(m.group(2)),
                             name_of(v), f"{skl} {m.group(2)}"))
        for _, _, n, how in sorted(rows):
            sk.add(n, how)
    else:
        # old-style table: "Ability set" with a "Learned at" column
        ab = subsection(sect, "Abilities")
        for off, rws in tables(ab):
            hi, col = header_index(rws, "learned at")
            if hi is None:
                continue
            for r in rws[hi + 1:]:
                if len(r) < 2:
                    continue
                n, at = link_names(r[-2])[0], r[-1]
                if re.search(r"Personal ability", at):
                    key = skill_key(n, g["skills"])[0]
                    sk.out = [x for x in sk.out if x["name"] != key]
                    sk.out.insert(0, {"name": key, "how": "Personal"})
                    sk.seen.add(key)
                elif re.search(r"Budding", at, re.I):
                    sk.add(n, "Budding talent")
                else:
                    skl, rk = learned_at(at)
                    generic = _game_full("fe16")["_generic"]
                    if skl and rk in FE16_OWN.get(skl, ()) and skill_key(n, g["skills"])[0] not in generic:
                        sk.add(n, f"{skl} {rk}")
        legacy = True
    # spells: the "Spell list" table
    for off, rws in tables(subsection(sect, "Spell list")):
        for r in rws:
            if len(r) >= 2 and B.links(r[0]):
                skl, rk = learned_at(r[1])
                if skl:
                    sk.add(link_names(r[0])[0], f"{skl} {rk}")
                elif text_of(r[1]).lower() == "innate":
                    sk.add(link_names(r[0])[0], "Innate spell")
    # promotions: the lords' automatic class change at Part II, and classes only this unit has
    promo = []
    for m in re.finditer(r"automatically reclassed into \[\[([^\]|]+)(?:\|[^\]]*)?\]\]", sect):
        route = re.search(r"Part II of the ([A-Z][a-z]+ [A-Z][a-z]+) route", sect[max(0, m.start() - 200):m.start()])
        promo.append({"cls": m.group(1).strip(), "how": cut("Automatic, Part II" + (f" ({route.group(1)})" if route else ""), 40)})
    first = unit["name"].split()[0]
    for cname, c in _game_full("fe16")["classes"].items():
        if c.get("_tier") != "Unique" or re.sub(r"\s*\(.*\)$", "", cname) == unit["cls"]:
            continue
        if re.match(rf"{re.escape(first)} only\b", c.get("_note", "")) and cname not in [x["cls"] for x in promo]:
            promo.append({"cls": cname, "how": "Exclusive class"})
    return {"promo": promo, "skills": sk.out}


def wa2_class_key(s, classes):
    s = s.strip()
    for k in classes:
        if k.lower() == s.lower():
            return k
    return s.title()


def stars(n):
    return "★" * int(n)


def fewa2_unit(unit, text, g):
    full = _game_full("fewa2")
    classes = full["classes"]
    sk = Skills(g["skills"])
    sect = game_section(text, "FEWA2")
    inn = next((t for t in W.templates(sect) if t.name.strip() == "InnateSkillsFEWA2"), None)
    if inn:
        for k, label in (("action", "Personal (action)"), ("support", "Personal (support)"),
                         ("tactical", "Personal (tactical)")):
            if inn.params.get(k):
                sk.add(name_of(inn.params[k]), label)
    for who in dict.fromkeys([unit["page"], unit["name"]]):
        for n, kind in full["_personal"].get(who, []):
            sk.add(n, f"Personal ({kind})" if kind else "Personal")
    tpl = stat_block("fewa2", unit, text)
    if tpl is not None:
        for n in item_names(tpl.params.get("skills")):
            sk.add(n, "Starting")
        for n in item_names(tpl.params.get("combatarts")):
            m = re.match(r"^(.*?)\s*Lv\.?\s*(\d+)$", n)  # combat arts have levels in Three Hopes
            sk.add(m.group(1) if m else n, "Starting combat art" + (f", Lv {m.group(2)}" if m else ""))
    if inn:
        for k in ("sword", "lance", "axe", "bow", "brawl", "reason", "faith"):
            if inn.params.get(k):
                sk.add(name_of(inn.params[k]), f"Innate ({k.capitalize()})")
    # "Innate ability" table: an ability learned in one class ("[[Great Knight]] (★★★)")
    for off, rws in tables(sect):
        hi, col = header_index(rws, "learned at")
        if hi is None or "ability" not in col:
            continue
        for r in rws[hi + 1:]:
            if len(r) > col["learned at"] and link_names(r[col["ability"]]):
                n = link_names(r[col["ability"]])[0]
                at = text_of(r[col["learned at"]]).replace("(", "").replace(")", "")
                sk.add(n, at)
    # class mastery abilities and arts (AbilityListFEWA2: "paladin3= Apex Lance")
    al = next((t for t in W.templates(sect) if t.name.strip() == "AbilityListFEWA2"), None)
    if al:
        rows = []
        for k, v in al.params.items():
            k, v = k.strip(), v.strip()
            if k.isdigit():  # "|gremory2 Pact" written without "="
                m = re.match(r"([a-z ]+?)\s*(\d)\s*(ability|art)?\s*(.+)$", v)
                if not m:
                    continue
                k, v = f"{m.group(1)}{m.group(2)} {m.group(3) or ''}".strip(), m.group(4)
            m = re.fullmatch(r"([a-z ]+?)\s*(\d)\s*(ability|art)?", k)
            if not m or not v:
                continue
            cls = wa2_class_key(m.group(1), classes)
            for n in re.split(r"\s*/\s*", re.sub(r"^Adds\s+", "", name_of(v))):
                n = re.sub(r"Lv(\d)", r"Lv \1", n)
                rows.append((n, f"{cls} {stars(m.group(2))}"))
        for n, how in rows:
            sk.add(n, how)
    # promotions: the character-exclusive classes (lords' automatic class changes...)
    promo = []
    page_names = {unit["page"], unit["name"], re.sub(r"\s*\(.*\)$", "", unit["page"])}
    for cname, c in classes.items():
        if not c.get("_exclusive") or "variant" in cname.lower() or cname == unit["cls"]:
            continue
        if not page_names & set(c.get("_unit", [])):
            continue
        note = c.get("_note", "")
        bits = []
        frm = [f for f in c.get("_from", []) if f != "—"]
        m = re.search(r"Automatically promotes at the start of (Chapter\s*\d+)", note)
        if m:
            bits.append("Automatic, " + m.group(1))
        m = re.search(r"Available from the start of (Chapter\s*\d+|Part\s*\d+)", note)
        if m:
            bits.append(("from " if frm else "From ") + m.group(1))
        # "Replaced with Saint for Rhea" sits on the generic class's row
        repl = [k for k, c2 in classes.items() if re.search(rf"Replaced with {re.escape(cname)}\b", c2.get("_note", ""))]
        m = re.search(r"Replaces ([A-Z][\w ]+?)\.", note)
        if repl:
            bits.append("replaces " + repl[0])
        elif m and m.group(1) != cname:
            bits.append("replaces " + m.group(1))
        how = ("Via " + "/".join(frm) + (", " if bits else "") if frm and not any("Automatic" in b for b in bits) else "") + ", ".join(bits)
        how = how[:1].upper() + how[1:] if how else "Exclusive class"
        promo.append({"cls": cname, "how": cut(how, 40)})
    return {"promo": promo, "skills": sk.out}


def fewa_unit(unit, text, g):
    full = _game_full("fewa")
    sk = Skills(g["skills"])
    promo = []
    tpl = stat_block("fewa", unit, text)
    if tpl is not None and (tpl.params.get("classadv") or "").strip():
        adv = name_of(tpl.params["classadv"])
        # the class list names a few classes per character ("Great Lord (Chrom/Lucina)")
        mine = [k for k, c in full["classes"].items()
                if re.sub(r"\s*\(.*\)$", "", k) == adv and unit["page"] in c.get("_chars", [])]
        same = [k for k in full["classes"] if re.sub(r"\s*\(.*\)$", "", k) == adv]
        cls = mine[0] if mine else (same[0] if len(same) == 1 else adv)
        promo.append({"cls": cls, "how": "Master Seal"})
    # personal skill: the "Skills" table of Crests (Warriors), one per character
    got = page("List of skills in Fire Emblem Warriors")
    if got:
        heads = W.headings(got[1])
        for off, rows in tables(got[1]):
            if text_of(W.section_at(heads, off)) != "Skills":
                continue
            hi, col = header_index(rows, "character")
            for r in rows[hi + 1:]:
                if len(r) > col["character"] and B.links(r[col["character"]]):
                    target = re.match(r"\[\[([^\]|#]+)", r[col["character"]].strip())
                    if target and target.group(1).strip() == unit["page"]:
                        sk.add(link_names(r[0])[0], "Personal")
    return {"promo": promo, "skills": sk.out}


FEH_SLOTS = [("assist", "Assist"), ("special", "Special"), ("passa", "A"), ("passb", "B"),
             ("passc", "C"), ("passx", "X")]
FEH_TYPO = {"specail": "special", "assit": "assist"}


def feh_template(unit, text):
    sources = [(unit["page"], text)]
    sub = page(unit["page"] + "/Heroes", need=False)  # Heroes' own characters have none
    if sub:
        sources.append(sub)
    for src_title, src_text in sources:
        for t in W.templates(src_text):
            if t.name.strip() != "CharStats FEH":
                continue
            p = t.params
            if B.clean_text(p.get("name") or p.get("character") or src_title) == unit["name"]:
                return t
    if sub is None:
        NEEDED.add(unit["page"] + "/Heroes")
    return None


def feh_unit(unit, text, g):
    sk = Skills(g["skills"])
    t = feh_template(unit, text)
    if t is None:
        return {"promo": [], "skills": []}
    p = {}
    for k, v in t.params.items():
        k = k.strip()
        for bad, good in FEH_TYPO.items():
            k = k.replace(bad, good)
        p[k] = v
    minr = (re.search(r"\d", p.get("minrarity", "")) or [None])[0]
    for slot, label in FEH_SLOTS:
        nums = sorted({int(m.group(1)) for k in p for m in [re.fullmatch(slot + r"(\d+)", k)] if m})
        for i in nums:
            n = name_of(p.get(f"{slot}{i}", ""))
            if not n:
                continue
            r = (re.search(r"\d", p.get(f"{slot}{i}unlock", "")) or re.search(r"\d", p.get(f"{slot}{i}auto", ""))
                 or None)
            r = r.group(0) if r else minr
            sk.add(n, f"{label} ({r}★)" if r else label)
    return {"promo": [], "skills": sk.out}


def tms_lists():
    """{character page: [(skill, how)]} from the TMS skills list's per-character sections."""
    got = page(TMS_LIST)
    out = {}
    if not got:
        return out
    text = got[1]
    hs = W.headings(text)
    for i, (o, lv, h) in enumerate(hs):
        name = text_of(h)
        path = [text_of(h2) for o2, l2, h2 in hs[:i] if l2 < lv]
        # nearest parents
        par = {}
        for o2, l2, h2 in hs[:i]:
            par = {k: v for k, v in par.items() if k < l2}
            par[l2] = text_of(h2)
        top = par.get(2, "")
        sub = par.get(3, "")
        if top == "Radiant Skills" and lv == 3:
            kind = "radiant"
        elif top == "Extra Skills" and lv == 4 and sub in ("Special Performance", "Ad-lib Performance"):
            kind = sub
        else:
            continue
        end = next((o2 for o2, l2, _ in hs[i + 1:] if l2 <= lv), len(text))
        for off, rows in tables(text[o:end]):
            hi, col = header_index(rows, "skill")
            if hi is None:
                continue
            for r in rows[hi + 1:]:
                if len(r) <= max(col.values()):
                    continue
                n = (link_names(r[col["skill"]]) or [""])[0]
                if not n:
                    continue
                if kind == "radiant":
                    how = text_of(r[col["availability"]])
                    how = "Radiant" + (f", {how}" if how and "??" not in how else "")
                else:
                    how = kind
                out.setdefault(name, []).append((n, how))
        # Duo Arts are handled separately
    # Duo Art: "Itsuki x Tsubasa"
    i = text.find("===Duo Art===")
    if i >= 0:
        end = text.find("\n===", i + 5)
        for off, rows in tables(text[i:end if end > 0 else len(text)]):
            hi, col = header_index(rows, "characters")
            if hi is None:
                continue
            for r in rows[hi + 1:]:
                if len(r) <= col["characters"]:
                    continue
                n = name_of(r[col["skill"]])
                pair = [x.strip() for x in re.split(r"\s+x\s+", text_of(r[col["characters"]]))]
                for a in pair:
                    others = [b for b in pair if b != a]
                    out.setdefault("@" + a, []).append((n, "Duo Art (with " + " & ".join(others) + ")"))
    return out


_tms_cache = {}


def tms_unit(unit, text, g):
    if "lists" not in _tms_cache:
        _tms_cache["lists"] = tms_lists()
        mod = page("Module:Carnage/Data")
        cdata = {}
        if mod:
            for name, body in re.findall(r'\["([^"]+)"\]\s*=\s*\{(.*?)\n\t\}', mod[1], re.S):
                cdata[name] = {k: v.strip('"') for k, v in re.findall(r'(\w+)\s*=\s*("[^"]*"|-?\d+)', body)}
        _tms_cache["carnage"] = cdata
    lists, cdata = _tms_cache["lists"], _tms_cache["carnage"]
    sk = Skills(g["skills"])
    tpl = stat_block("tms", unit, text)
    mirage = name_of(tpl.params.get("mirage", "")) if tpl is not None else ""
    if tpl is not None:
        for n in item_names(tpl.params.get("skills")):
            sk.add(n, "Starting")
    for n, how in lists.get(unit["page"], []) + lists.get(unit["name"], []):
        sk.add(n, how)
    for n, how in lists.get("@" + unit["name"].split()[0], []):
        sk.add(n, how)
    promo = []
    sub = page(f"Carnages in Tokyo Mirage Sessions ♯FE/{unit['page']}")
    if sub:
        for carn in re.findall(r"\{\{\s*CarnageTMS\s*\|\s*([^|}]+?)\s*[|}]", sub[1]):
            d = cdata.get(carn, {})
            for i in range(1, 6):
                if d.get(f"skill{i}"):
                    sk.add(d[f"skill{i}"], f"Carnage: {carn}")
        # the subpage notes a Mirage's class change where a Carnage needs it
        for m in re.finditer(r"\[\[([^\]|]+)\]\] has been promoted to \[\[([^\]|]+)(?:\|[^\]]*)?\]\]", sub[1]):
            if not mirage or m.group(1).strip() == mirage:
                cls = m.group(2).strip()
                if cls not in [x["cls"] for x in promo]:
                    promo.append({"cls": cls, "how": cut(f"Class change ({m.group(1).strip()})", 40)})
    return {"promo": promo, "skills": sk.out}


def fesh_unit(unit, text, g):
    sk = Skills(g["skills"])
    full = page("List of skills in Fire Emblem Shadows")
    cat = {}
    if full:
        for off, rows in tables(full[1]):
            hi, col = header_index(rows, "magic")
            if hi is None:
                continue
            for r in rows[hi + 1:]:
                if len(r) > col["category"]:
                    cat[(link_names(r[col["magic"]]) or [""])[0]] = text_of(r[col["category"]])
    tpl = stat_block("fesh", unit, text)
    if tpl is not None:
        for n in item_names(tpl.params.get("magic")):
            c = cat.get(n)
            if not c:
                # not in the cached list (newer disciples): in the list every "... EX" is EX
                # magic and every "Dark ..." is Shadow magic; other names can be either
                c = "EX" if re.search(r"\sEX$", n, re.I) else "Shadow" if re.match(r"(Final )?Dark ", n) else ""
            sk.add(n, f"{c} magic" if c else "Magic")
    return {"promo": [], "skills": sk.out}


UNIT_FN = {"fe16": fe16_unit, "fewa2": fewa2_unit, "fewa": fewa_unit, "feh": feh_unit,
           "tms": tms_unit, "fesh": fesh_unit}


def unit_data(key, unit, page_text):
    g = game_data(key)
    out = UNIT_FN[key](unit, page_text or "", g)
    if not out.get("reclass"):
        out.pop("reclass", None)
    return out


# ---- run -----------------------------------------------------------------------

def run():
    result = {}
    for key in KEYS:
        d = data(key)
        g = game_data(key)
        units = {}
        for u in d["units"]:
            got = page(u["page"])
            units[u["id"]] = unit_data(key, u, got[1] if got else "")
        result[key] = {"game": g, "units": units}
        n = len(units)
        print(f"{key:6s} units {n:4d}  with promo {sum(1 for v in units.values() if v['promo']):4d}  "
              f"with skills {sum(1 for v in units.values() if v['skills']):4d}  "
              f"classes {len(g['classes']):3d}  skills {len(g['skills']):4d}", file=sys.stderr)
    with open(os.path.join(HERE, "spinoff_out.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, separators=(",", ":"))
    if NEEDED:
        print("needed but not cached:", len(NEEDED), file=sys.stderr)
        for t in sorted(NEEDED):
            print("  ", t, file=sys.stderr)
    return result


if __name__ == "__main__":
    run()
