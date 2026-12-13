"""Read fireemblemwiki.org through its API, with a local cache, and parse wikitext templates.

The wiki's text is under the GNU Free Documentation License 1.3; the planner
credits it. Pages are cached in .cache/fe/ so rebuilding doesn't hit the wiki
again; delete that folder (or pass refresh=True) to fetch fresh copies.
"""
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://fireemblemwiki.org/w/api.php"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, ".cache", "fe")
AGENT = "team-planner-data-builder/0.1 (fan-made team planner; python urllib)"
PAUSE = 0.6  # seconds between API calls


def _cache_path(kind, key):
    h = hashlib.sha1(key.encode()).hexdigest()[:16]
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", key)[:60]
    return os.path.join(CACHE, kind, f"{safe}-{h}.json")


_last = [0.0]


def api(params):
    params = dict(params, format="json", formatversion="2")
    url = API + "?" + urllib.parse.urlencode(params)
    for attempt in range(4):
        wait = PAUSE - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": AGENT})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            if attempt == 3:
                raise
            time.sleep(3 * (attempt + 1))
    return None


def category_members(cat, refresh=False, ns="0"):
    """Titles in a category: articles (namespace 0) by default, files with ns="6"."""
    path = _cache_path("cat", cat if ns == "0" else f"{cat}@ns{ns}")
    if os.path.exists(path) and not refresh:
        return json.load(open(path, encoding="utf-8"))
    titles, cont = [], {}
    while True:
        d = api({"action": "query", "list": "categorymembers", "cmtitle": "Category:" + cat,
                 "cmlimit": "500", "cmnamespace": ns, **cont})
        titles += [m["title"] for m in d["query"]["categorymembers"]]
        if "continue" not in d:
            break
        cont = {"cmcontinue": d["continue"]["cmcontinue"]}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(titles, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    return titles


def pages(titles, refresh=False):
    """Wikitext of pages, following redirects: {asked title: (real title, wikitext)}."""
    out, need = {}, []
    for t in dict.fromkeys(titles):
        path = _cache_path("page", t)
        if os.path.exists(path) and not refresh:
            d = json.load(open(path, encoding="utf-8"))
            out[t] = (d["title"], d["text"])
        else:
            need.append(t)
    for i in range(0, len(need), 50):
        batch = need[i:i + 50]
        d = api({"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main",
                 "redirects": "1", "titles": "|".join(batch)})
        q = d.get("query", {})
        alias = {}
        for kind in ("normalized", "redirects"):
            for r in q.get(kind, []):
                alias[r["from"]] = r["to"]
        found = {}
        for p in q.get("pages", []):
            if p.get("missing") or "revisions" not in p:
                continue
            found[p["title"]] = p["revisions"][0]["slots"]["main"]["content"]
        for t in batch:
            real = t
            while real in alias and alias[real] != real:
                real = alias[real]
            text = found.get(real)
            if text is None:
                continue
            out[t] = (real, text)
            path = _cache_path("page", t)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            json.dump({"title": real, "text": text}, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    return out


def image_urls(files, width=None, refresh=False):
    """{file name: URL} for wiki files ("Portrait lowen fe07.png"). With width, a resized copy's URL.

    Resized URLs must come from the API: ones built by hand 404 on the wiki's CDN.
    """
    out, need = {}, []
    for f in dict.fromkeys(files):
        path = _cache_path("img", f"{f}@{width}")
        if os.path.exists(path) and not refresh:
            out[f] = json.load(open(path, encoding="utf-8"))["url"]
        else:
            need.append(f)
    for i in range(0, len(need), 50):
        batch = need[i:i + 50]
        params = {"action": "query", "prop": "imageinfo", "iiprop": "url|size",
                  "titles": "|".join("File:" + f for f in batch), "redirects": "1"}
        if width:
            params["iiurlwidth"] = str(width)
        d = api(params)
        q = d.get("query", {})
        alias = {}
        for kind in ("normalized", "redirects"):
            for r in q.get(kind, []):
                alias[r["from"]] = r["to"]
        info = {}
        for p in q.get("pages", []):
            ii = (p.get("imageinfo") or [None])[0]
            if ii:
                small = width and ii.get("thumburl") and ii.get("width", 0) > width
                info[p["title"]] = ii["thumburl"] if small else ii["url"]
        for f in batch:
            t = "File:" + f
            while t in alias and alias[t] != t:
                t = alias[t]
            url = info.get(t)
            path = _cache_path("img", f"{f}@{width}")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            json.dump({"url": url}, open(path, "w", encoding="utf-8"))
            out[f] = url
    return out


# ---- wikitext parsing ---------------------------------------------------------

class Template:
    __slots__ = ("name", "params", "start", "end", "parent", "parent_key")

    def __init__(self, name, params, start, end, parent=None, parent_key=None):
        self.name, self.params, self.start, self.end = name, params, start, end
        self.parent, self.parent_key = parent, parent_key

    def __repr__(self):
        return f"<{self.name} {list(self.params)[:6]}>"

    def get(self, key, default=""):
        return self.params.get(key, default)


def _match_braces(text, i):
    """text[i:i+2] == '{{'. Returns the index just past the matching '}}'."""
    depth, j, n = 0, i, len(text)
    while j < n:
        if text.startswith("{{", j):
            depth += 1
            j += 2
        elif text.startswith("}}", j):
            depth -= 1
            j += 2
            if depth == 0:
                return j
        else:
            j += 1
    return n


def _split_top(s):
    """Split on '|' that isn't inside {{ }} or [[ ]]."""
    parts, depth_t, depth_l, cur, i = [], 0, 0, [], 0
    while i < len(s):
        two = s[i:i + 2]
        if two == "{{":
            depth_t += 1; cur.append(two); i += 2; continue
        if two == "}}":
            depth_t -= 1; cur.append(two); i += 2; continue
        if two == "[[":
            depth_l += 1; cur.append(two); i += 2; continue
        if two == "]]":
            depth_l -= 1; cur.append(two); i += 2; continue
        if s[i] == "|" and depth_t == 0 and depth_l == 0:
            parts.append("".join(cur)); cur = []; i += 1; continue
        cur.append(s[i]); i += 1
    parts.append("".join(cur))
    return parts


def templates(text, offset=0, parent=None, parent_key=None):
    """Every template in text, nested ones included (each knows its parent)."""
    out, i = [], 0
    text_no_comments = re.sub(r"<!--.*?-->", lambda m: " " * len(m.group(0)), text, flags=re.S)
    t = text_no_comments
    while True:
        i = t.find("{{", i)
        if i < 0:
            break
        if t.startswith("{{{", i):  # template parameter, not a template
            i += 3
            continue
        end = _match_braces(t, i)
        inner = t[i + 2:end - 2]
        parts = _split_top(inner)
        name = parts[0].strip()
        params, pos = {}, 0
        tpl = Template(name, params, offset + i, offset + end, parent, parent_key)
        for part in parts[1:]:
            if "=" in part and not part.split("=", 1)[0].strip().startswith(("{", "[")):
                k, v = part.split("=", 1)
                k = k.strip()
            else:
                pos += 1
                k, v = str(pos), part
            params[k] = v.strip()
        out.append(tpl)
        # nested templates inside parameter values
        body_start = i + 2 + len(parts[0]) + 1
        for k, v in params.items():
            if "{{" in v:
                vi = t.find(v, body_start) if v else -1
                out += templates(v, offset + (vi if vi >= 0 else i), tpl, k)
        i = end
    return out


def headings(text):
    """[(offset, level, heading text)] for == headings ==."""
    return [(m.start(), len(m.group(1)), m.group(2).strip())
            for m in re.finditer(r"^(={2,6})\s*(.*?)\s*\1\s*$", text, flags=re.M)]


def section_at(heads, offset, level=2):
    """The closest heading of the given level above offset."""
    best = ""
    for off, lv, h in heads:
        if off > offset:
            break
        if lv == level:
            best = h
    return best


def plain(s):
    """Wikitext to plain text, roughly: links to their label, templates dropped, tags removed."""
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"<ref[^>]*/>|<ref.*?</ref>", "", s, flags=re.S)
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"<br\s*/?>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("&nbsp;", " ").replace("'''", "").replace("''", "")
    return s.strip()


def file_name(s):
    """'[[File:Portrait lowen fe07.png|96px]]' -> 'Portrait lowen fe07.png'."""
    m = re.search(r"\[\[\s*(?:File|Image)\s*:\s*([^|\]]+)", s, flags=re.I)
    return m.group(1).strip() if m else ""
