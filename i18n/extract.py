"""Dump the English source text that the German/Spanish pages translate.

    python i18n/extract.py

Writes i18n/src/guides/<name>.json (one per guide) and i18n/src/diagrams.json
(every label drawn in a diagram, plus captions). Translators write the same
files under i18n/<lang>/.
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
SITE = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(HERE)
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "src")
sys.path.insert(0, SITE)
os.chdir(SITE)
import build_site as B
import diagrams as D

out = os.path.join(OUT, "guides")
os.makedirs(out, exist_ok=True)
for g in B.GUIDES:
    name = g["slug"].split("/")[-1]
    data = {k: g[k] for k in ("title", "question", "description", "answer_html", "body_html")}
    json.dump(data, open(os.path.join(out, name + ".json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

labels = []
real = D.text
def spy(x, y, s, *a, **k):
    if s not in labels:
        labels.append(s)
    return real(x, y, s, *a, **k)
D.text = spy
for name, (fn, cap) in D.DIAGRAMS.items():
    fn()
D.text = real
caps = {n: c for n, (fn, c) in D.DIAGRAMS.items()}
shots = sorted({cap for v in B.SCREENSHOTS.values() for _, cap in v})
json.dump({"labels": {s: "" for s in labels}, "captions": caps,
           "screenshot_captions": {s: "" for s in shots},
           "guide_groups": {h: "" for h, _ in B.GUIDE_GROUPS}},
          open(os.path.join(OUT, "diagrams.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print(len(B.GUIDES), "guides,", len(labels), "diagram labels,", len(shots), "screenshot captions")

# Homepage and About page
pages = os.path.join(OUT, "pages")
os.makedirs(pages, exist_ok=True)
home = dict(B.HOME)
home["tools_html"] = B.home_tools_html()
json.dump(home, open(os.path.join(pages, "index.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(dict(B.ABOUT), open(os.path.join(pages, "about.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("pages: index, about")
