#!/usr/bin/env python3
"""Split the single-file shop page into a light index.html + data files.

Usage: python3 split_site.py <full-page.html> <output-dir> [--excerpt 3] [--private <dir>]
Writes: index.html, data/books.json, data/characters.json, data/search.json,
        data/payments.json (kept if it exists), data/stories/<id>.json (EXCERPT pages only).
The full stories are NOT written to the public output; with --private <dir> they go to
<dir>/stories/<id>.json (keep that folder out of the public repository).
"""
import sys, os, re, json, hashlib, subprocess, unicodedata, shutil

import argparse
ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("out")
ap.add_argument("--excerpt", type=int, default=3)
ap.add_argument("--private", default=None)
args = ap.parse_args()
src, out, EXC = args.src, args.out, args.excerpt
assert 1 <= EXC <= 7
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

index, stories, full, search = [], {}, {}, {"fr": {}, "en": {}, "it": {}}
for b in BOOKS:
    pages = b.get("pages") or {}
    assert pages.get("fr") and len(pages["fr"]) == 8, b["id"]
    for l, arr in pages.items():
        assert l in search and len(arr) == 8, (b["id"], l)
        search[l][b["id"]] = norm(" ".join(arr[:EXC]))
    stories[b["id"]] = {l: arr[:EXC] for l, arr in pages.items()}
    full[b["id"]] = pages
    assert re.fullmatch(r"[A-Za-z0-9_-]+", b["id"]), "book id not usable as Stripe client_reference_id: " + b["id"]
    index.append(dict({k: v for k, v in b.items() if k != "pages"}, langs=[l for l in ("fr", "en", "it") if l in pages]))
ids = [b["id"] for b in index]
assert len(ids) == len(set(ids)), "duplicate book ids"
for a in {b["animal"] for b in index}:
    assert a in CHAR, "missing character " + a

def dumps(o):
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"))

_pay = os.path.join(out, "data", "payments.json")
_keep = open(_pay, encoding="utf-8").read() if os.path.exists(_pay) else "{}\n"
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
write("data/payments.json", _keep)
if args.private:
    os.makedirs(os.path.join(args.private, "stories"), exist_ok=True)
    for i, p in full.items():
        with open(os.path.join(args.private, "stories", i + ".json"), "w", encoding="utf-8") as f:
            f.write(dumps(p) + "\n")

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
    """var pg = b.pages && (b.pages[lang] || b.pages.fr);
      if (pg && p - 1 >= pg.length) { t.innerHTML = '<p class="locked-msg"></p>'; t.firstChild.textContent = T("locked"); }
      else t.firstChild.textContent = pg ? pg[p - 1] : "…"; }""")
rep("else if (p === 9) t.innerHTML",
    "else if (p === 9 && !(b.pages && (b.pages[lang] || b.pages.fr).length < 8)) t.innerHTML")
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

# ---------- shop: free excerpt + Stripe payment links (digital PDF only)
TXT = [
 # fr
 ('booksP: "Touchez une couverture pour feuilleter les 10 pages."', 'booksP: "Touchez une couverture pour lire un extrait gratuit."'),
 ('cardMeta: "10 pages, dont 8 d\'histoire. À télécharger ou en livre papier.", flip: "Feuilleter"',
  'cardMeta: "Extrait gratuit. Livre complet en PDF à télécharger après achat.", flip: "Lire l\'extrait"'),
 ('a3h: "Numérique ou papier", a3p: "Le livre à télécharger coûte {d}. Le livre papier, à feuilleter au lit, coûte {p}."',
  'a3h: "Un PDF à garder", a3p: "Le livre complet coûte {d}, à télécharger juste après le paiement. La collection des cinq coûte {p}."'),
 ('footer: "Les Petits Dodos. Prix indicatifs : le paiement en ligne n\'est pas encore activé sur cette boutique."',
  'footer: "Les Petits Dodos. Livres illustrés à télécharger en PDF. Paiement sécurisé par Stripe."'),
 # en
 ('booksP: "Tap a cover to flip through the 10 pages."', 'booksP: "Tap a cover to read a free excerpt."'),
 ('cardMeta: "10 pages, 8 of them story. Download or paper book.", flip: "Flip through"',
  'cardMeta: "Free excerpt. Full book as a PDF to download after purchase.", flip: "Read the excerpt"'),
 ('a3h: "Digital or paper", a3p: "The downloadable book costs {d}. The paper book, to flip through in bed, costs {p}."',
  'a3h: "A PDF to keep", a3p: "The full book costs {d}, to download right after payment. The collection of five costs {p}."'),
 ('footer: "Les Petits Dodos. Indicative prices: online payment is not yet active on this shop."',
  'footer: "Les Petits Dodos. Illustrated books to download as PDF. Secure payment by Stripe."'),
 # it
 ('booksP: "Tocca una copertina per sfogliare le 10 pagine."', 'booksP: "Tocca una copertina per leggere un estratto gratuito."'),
 ('cardMeta: "10 pagine, 8 di storia. Da scaricare o in libro di carta.", flip: "Sfoglia"',
  'cardMeta: "Estratto gratuito. Libro completo in PDF da scaricare dopo l\'acquisto.", flip: "Leggi l\'estratto"'),
 ('a3h: "Digitale o di carta", a3p: "Il libro da scaricare costa {d}. Il libro di carta, da sfogliare a letto, costa {p}."',
  'a3h: "Un PDF da conservare", a3p: "Il libro completo costa {d}, da scaricare subito dopo il pagamento. La collezione dei cinque costa {p}."'),
 ('footer: "Les Petits Dodos. Prezzi indicativi: il pagamento online non è ancora attivo su questo negozio."',
  'footer: "Les Petits Dodos. Libri illustrati da scaricare in PDF. Pagamento sicuro con Stripe."'),
]
for old, new in TXT:
    rep(old, new)

NEWKEYS = {
 'langLabel: "Langue", ': 'buyBook: "Livre complet (PDF)", buyPack: "Collection des cinq (PDF)", soon: "Achat bientôt disponible", locked: "La suite de l\'histoire est dans le livre complet, à télécharger après achat.", ',
 'langLabel: "Language", ': 'buyBook: "Full book (PDF)", buyPack: "Collection of five (PDF)", soon: "Buying opens soon", locked: "The rest of the story is in the full book, available to download after purchase.", ',
 'langLabel: "Lingua", ': 'buyBook: "Libro completo (PDF)", buyPack: "Collezione dei cinque (PDF)", soon: "Acquisto presto disponibile", locked: "Il resto della storia è nel libro completo, da scaricare dopo l\'acquisto.", ',
}
for k, v in NEWKEYS.items():
    rep(k, k + v)

# buy buttons: one payment link per kind (book / pack); the book id and language go in client_reference_id
rep("""        '<div class="card-foot"><button class="btn btn-ghost wide" type="button" data-read="' + b.id + '">' + T("flip") + '</button>' +
        '<button class="btn buy" type="button" data-add="' + b.id + ':d"><span>' + T("fmtD") + '</span><b>' + money(PRICE.d) + '</b></button>' +
        '<button class="btn btn-moon buy" type="button" data-add="' + b.id + ':p"><span>' + T("fmtP") + '</span><b>' + money(PRICE.p) + '</b></button></div></div>';""",
    """        '<div class="card-foot"><button class="btn btn-ghost wide" type="button" data-read="' + b.id + '">' + T("flip") + '</button>' +
        buyLink("book", b, "wide") + '</div></div>';""")
rep("""    $("readerBuy").innerHTML = ["d", "p"].map(function (f) {
      return '<button class="btn buy' + (f === "p" ? " btn-moon" : "") + '" type="button" data-from="reader" data-add="' + b.id + ':' + f + '"><span>' + T(f === "d" ? "fmtD" : "fmtP") + '</span><b>' + money(PRICE[f]) + '</b></button>';
    }).join("");""", """    $("readerBuy").innerHTML = buyLink("book", b, "");""")
rep("""    $("packBuy").innerHTML =
      '<button class="btn buy" type="button" data-add="pack:d"><span>' + T("fmtDLong") + '</span><b>' + money(PACKP.d) + '</b><s class="old">' + money(PACKOLD.d) + '</s></button>' +
      '<button class="btn btn-moon buy" type="button" data-add="pack:p"><span>' + T("packPap") + '</span><b>' + money(PACKP.p) + '</b><s class="old">' + money(PACKOLD.p) + '</s></button>';
    $("aboutPrices").textContent = fill(T("a3p"), { d: money(PRICE.d), p: money(PRICE.p) });""",
    """    $("packBuy").innerHTML = buyLink("pack", { id: "pack", langs: ["fr", "en", "it"] }, "") + '<s class="old">' + money(PACKOLD.d) + '</s>';
    $("aboutPrices").textContent = fill(T("a3p"), { d: money(PRICE.d), p: money(PACKP.d) });""")
rep("  function renderPack() {", """  var PAY = {};
  function buyLink(kind, b, cls) {
    var base = PAY[kind];
    if (!base) return '<span class="btn buy soon ' + cls + '" aria-disabled="true"><span>' + T("soon") + '</span></span>';
    var l = b.langs.indexOf(lang) > -1 ? lang : "fr";
    var url = base + (base.indexOf("?") > -1 ? "&" : "?") + "client_reference_id=" + encodeURIComponent(b.id + "-" + l);
    return '<a class="btn btn-moon buy ' + cls + '" href="' + url + '" target="_blank" rel="noopener"><span>' + T(kind === "pack" ? "buyPack" : "buyBook") +
      '</span><b>' + money(kind === "pack" ? PACKP.d : PRICE.d) + '</b></a>';
  }
  function renderPack() {""")
rep("""  Promise.all([getJSON("data/books.json"), getJSON("data/characters.json")]).then(function (r) {
    BOOKS = r[0]; CHAR = r[1];""", """  Promise.all([getJSON("data/books.json"), getJSON("data/characters.json"), getJSON("data/payments.json").catch(function () { return {}; })]).then(function (r) {
    BOOKS = r[0]; CHAR = r[1]; PAY = r[2] || {};""")
# locked pages are blurred
rep('    $("count").textContent = (p + 1) + " / 10";', """    var lk = b.pages && (b.pages[lang] || b.pages.fr);
    $("pageArt").classList.toggle("locked", !!lk && p >= 1 && p - 1 >= lk.length);
    $("count").textContent = (p + 1) + " / 10";""")
CSS_ADD = """.page-art.locked svg { filter: blur(8px); }
.locked-msg { font-family: var(--font-display); font-weight: 500; font-size: 1.15rem; line-height: 1.4; color: var(--fg); }
.btn.soon { background: var(--line); color: var(--muted); cursor: default; }
.btn.soon span { font-size: .95rem; }
a.btn.buy { text-decoration: none; }
.cart-btn { display: none !important; }
"""
k = s.rindex("</style>")
s = s[:k] + CSS_ADD + s[k:]
shutil.copy(os.path.join(here, "merci.html"), os.path.join(out, "merci.html"))

assert s.count("<html>") == 1
s = s.replace("<html>", '<html lang="fr">', 1)
write("index.html", s)
print("books %d | characters %d | page %d KB | data v=%s" % (len(index), len(CHAR), len(s) // 1024, V))
