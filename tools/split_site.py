#!/usr/bin/env python3
"""Split the single-file shop page into a light index.html + data files.

Usage: python3 split_site.py <full-page.html> <output-dir>
Writes: index.html, data/books.json, data/characters.json, data/search.json, data/stories/<id>.json
"""
import sys, os, re, json, hashlib, subprocess, unicodedata, shutil

src, out = sys.argv[1], sys.argv[2]
here = os.path.dirname(os.path.abspath(__file__))
s = open(src, encoding="utf-8").read()

raw = subprocess.run(["node", os.path.join(here, "extract_data.js"), src], capture_output=True, check=True).stdout
data = json.loads(raw.decode("utf-8"))
CHAR, BOOKS = data["CHAR"], data["BOOKS"]

# ---------- data files
def norm(x):
    x = unicodedata.normalize("NFD", x or "")
    x = "".join(c for c in x if not ("\u0300" <= c <= "\u036f"))
    return x.lower()

index, stories, search = [], {}, {"fr": {}, "en": {}, "it": {}}
for b in BOOKS:
    pages = b.get("pages") or {}
    assert pages.get("fr") and len(pages["fr"]) == 8, b["id"]
    for l, arr in pages.items():
        assert l in search and len(arr) == 8, (b["id"], l)
        search[l][b["id"]] = norm(" ".join(arr))
    stories[b["id"]] = pages
    index.append({k: v for k, v in b.items() if k != "pages"})
ids = [b["id"] for b in index]
assert len(ids) == len(set(ids)), "duplicate book ids"
for a in {b["animal"] for b in index}:
    assert a in CHAR, "missing character " + a

def dumps(o):
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"))

if os.path.isdir(os.path.join(out, "data")):
    shutil.rmtree(os.path.join(out, "data"))
os.makedirs(os.path.join(out, "data", "stories"))
def write(path, text):
    with open(os.path.join(out, path), "w", encoding="utf-8") as f:
        f.write(text)
write("data/books.json", "[\n" + ",\n".join(dumps(b) for b in index) + "\n]\n")
write("data/characters.json", "{\n" + ",\n".join(dumps(k) + ":" + dumps(v) for k, v in CHAR.items()) + "\n}\n")
write("data/search.json", dumps(search) + "\n")
for i, p in stories.items():
    write("data/stories/%s.json" % i, dumps(p) + "\n")

h = hashlib.sha1()
for p in ["data/books.json", "data/characters.json", "data/search.json"]:
    h.update(open(os.path.join(out, p), "rb").read())
for i in sorted(stories):
    h.update(open(os.path.join(out, "data/stories/%s.json" % i), "rb").read())
V = h.hexdigest()[:8]

# ---------- page
def cut(text, start, end, repl):
    i, j = text.index(start), text.index(end)
    assert i < j
    return text[:i] + repl + text[j:]

def rep(old, new):
    global s
    assert s.count(old) == 1, (old[:80], s.count(old))
    s = s.replace(old, new)

s = cut(s, "var EYE", "var LANGS", 'var CHAR = {};\n  var DATA_V = "%s";\n\n  ' % V)
s = cut(s, "var BOOKS = [", "var BY_ID", "var BOOKS = [];\n  ")
rep("  BOOKS.forEach(function (b) { BY_ID[b.id] = b; });\n", "")

LOAD_ERR = {
    '        langLabel: "Langue", ': "Impossible de charger les livres. Rechargez la page ou ouvrez le site par son adresse web.",
    'langLabel: "Language", ': "Could not load the books. Reload the page or open the site from its web address.",
    'langLabel: "Lingua", ': "Impossibile caricare i libri. Ricarica la pagina o apri il sito dal suo indirizzo web.",
}
for k, v in LOAD_ERR.items():
    k = k.lstrip()
    rep(k, k + 'loadErr: "%s", ' % v)

rep("    return { title: BY_ID[q[0]].title[lang], price: PRICE[f], f: f, b: BY_ID[q[0]] };",
    "    var bk = BY_ID[q[0]];\n    if (!bk) return null;\n    return { title: bk.title[lang], price: PRICE[f], f: f, b: bk };")
rep("var q = cart[key], it = info(key);", "var q = cart[key], it = info(key);\n      if (!it) return;")
rep('if ((BY_ID[q[0]] || q[0] === "pack") &&', 'if (/^[\\w-]+$/.test(q[0]) &&')

rep("  var HAY = {};", """  var HAY = {}, SEARCH = null, searchP = null;
  function ensureSearch() {
    if (SEARCH || searchP) return;
    searchP = fetch("data/search.json?v=" + DATA_V).then(function (r) { if (!r.ok) throw 0; return r.json(); })
      .then(function (j) { SEARCH = j; HAY = {}; applyFilter(); })
      .catch(function () { searchP = null; });
  }""")
rep('if (!HAY[k]) HAY[k] = norm([b.name, b.title.fr, b.title.en, b.title.it, (b.pages[lang] || b.pages.fr).join(" ")].join(" "));',
    'if (!HAY[k]) HAY[k] = norm([b.name, b.title.fr, b.title.en, b.title.it].join(" ")) + " " + ((SEARCH && ((SEARCH[lang] && SEARCH[lang][b.id]) || SEARCH.fr[b.id])) || "");')
rep('$("q").addEventListener("input", function () { var was = document.body.classList.contains("searching"); applyFilter();',
    '$("q").addEventListener("focus", ensureSearch);\n  $("q").addEventListener("input", function () { var was = document.body.classList.contains("searching"); ensureSearch(); applyFilter();')

rep("t.firstChild.textContent = (b.pages[lang] || b.pages.fr)[p - 1]; }",
    'var pg = b.pages && (b.pages[lang] || b.pages.fr); t.firstChild.textContent = pg ? pg[p - 1] : "…"; }')
rep("""    renderPage();
    $("readerClose").focus();
  }""", """    renderPage();
    loadStory(BY_ID[id]);
    $("readerClose").focus();
  }
  function loadStory(b) {
    if (b.pages || b.loading) return;
    b.loading = true;
    fetch("data/stories/" + b.id + ".json?v=" + DATA_V).then(function (r) { if (!r.ok) throw 0; return r.json(); })
      .then(function (j) { b.pages = j; b.loading = false; if (!$("readerVeil").hidden && cur.b === b.id) renderPage(); })
      .catch(function () { b.loading = false; if (!$("readerVeil").hidden && cur.b === b.id) $("pageText").textContent = T("loadErr"); });
  }""")

rep("""  $("heroArt").innerHTML = scene(BOOKS[0], 0);
  $("minis").innerHTML = BOOKS.slice(0, 5).map(function (b) { return scene(b, 0); }).join("");
  setLang(initialLang());""", """  function getJSON(u) { return fetch(u + "?v=" + DATA_V).then(function (r) { if (!r.ok) throw new Error(u); return r.json(); }); }
  lang = initialLang(); applyStatic(); renderCart();
  Promise.all([getJSON("data/books.json"), getJSON("data/characters.json")]).then(function (r) {
    BOOKS = r[0]; CHAR = r[1];
    BOOKS.forEach(function (b) { BY_ID[b.id] = b; });
    $("heroArt").innerHTML = scene(BOOKS[0], 0);
    $("minis").innerHTML = BOOKS.slice(0, 5).map(function (b) { return scene(b, 0); }).join("");
    setLang(lang);
  }).catch(function () { grid.innerHTML = '<p class="empty">' + T("loadErr") + '</p>'; });""")

assert s.count("<html>") == 1
s = s.replace("<html>", '<html lang="fr">', 1)
write("index.html", s)
print("books %d | characters %d | page %d KB | data v=%s" % (len(index), len(CHAR), len(s) // 1024, V))
