"""Promotions and skills for each game, from three extractors that read the cached wiki pages:
fe_promo_classic (Famicom to Tellius and the DS remakes), fe_promo_modern (Awakening, Fates,
Echoes, Engage, Fortune's Weave) and fe_promo_spinoff (Three Houses, the Warriors games, Heroes,
Tokyo Mirage Sessions, Shadows). Each has game_data(key) and unit_data(key, unit, page_text);
they read the previous build's fire-emblem/data/<key>.json for weapon and stat names."""
import re

import fe_promo_classic as classic
import fe_promo_modern as modern
import fe_promo_spinoff as spinoff

GROUPS = {**{k: classic for k in ["fe1", "fe2", "fe3", "febs", "fe4", "fe5", "fe6", "fe7", "fe8", "fe9", "fe10", "fe11", "fe12"]},
          **{k: modern for k in ["fe13", "fe14", "fe15", "fe17", "fe18"]},
          **{k: spinoff for k in ["fe16", "fewa2", "fewa", "feh", "tms", "fesh"]}}


def game_data(key):
    mod = GROUPS.get(key)
    gd = mod.game_data(key) if mod else {}
    skills = {n: ("" if re.search(r"no effect text", d or "", re.I) else d or "") for n, d in (gd.get("skills") or {}).items()}
    return {"classes": gd.get("classes") or {}, "skills": skills}


def keep_skill(key, s):
    how = s.get("how") or ""
    if key == "fewa2" and "★" in how and not how.startswith("Personal"):
        return False  # class mastery: the same for everyone in that class
    if key == "tms" and how.startswith("Carnage"):
        return False  # already in each Carnage's notes
    return bool(s.get("name"))


def unit_data(key, unit, page_text):
    mod = GROUPS.get(key)
    if not mod:
        return {}
    d = mod.unit_data(key, unit, page_text) or {}
    promo = []
    for p in d.get("promo") or []:
        q = {"cls": p["cls"]}
        gains = {k: v for k, v in (p.get("gains") or {}).items() if isinstance(v, int)}
        if gains:
            q["gains"] = gains
        if p.get("how"):
            q["how"] = p["how"]
        promo.append(q)
    seen, skills = set(), []
    for s in d.get("skills") or []:
        if keep_skill(key, s) and (s["name"], s.get("how")) not in seen:
            seen.add((s["name"], s.get("how")))
            skills.append({"name": s["name"], **({"how": s["how"]} if s.get("how") else {})})
    return {"promo": promo, "reclass": list(dict.fromkeys(d.get("reclass") or [])), "sk": skills}
