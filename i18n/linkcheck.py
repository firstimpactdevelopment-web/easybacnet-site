"""Every internal href/src on the /de and /es pages must resolve to a built file."""
import glob, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
bad = 0; n = 0
for lang in ("de", "es"):
    for f in glob.glob(os.path.join(ROOT, lang, "**", "*.html"), recursive=True):
        rel = os.path.relpath(f, ROOT).replace(os.sep, "/")
        h = open(f, encoding="utf-8").read()
        for u in re.findall(r'(?:href|src)="([^"#?]*)', h):
            if not u or "+" in u or u.startswith(("http", "mailto:", "data:", "javascript:")):
                continue
            n += 1
            if not u.startswith("/"):
                print("RELATIVE", rel, u); bad += 1; continue
            p = os.path.join(ROOT, u.lstrip("/"))
            if not any(os.path.isfile(x) for x in (p, p + ".html", os.path.join(p, "index.html"))):
                print("BROKEN", rel, u); bad += 1
        if 'lang="%s"' % lang not in h[:300]:
            print("NO LANG", rel); bad += 1
        body = re.sub(r"<[^>]*hreflang=[^>]*>", "", h)   # switcher + alternates
        for u in re.findall(r'href="(/(?!%s/)[^"]*guides/[^".]*)"' % lang, body):
            if u.startswith("/guides/share-bacnet-scan-results"): continue  # English-only guide (share_view.py)
            print("EN GUIDE LINK", rel, u); bad += 1
print(n, "links checked,", bad, "problems")
sys.exit(1 if bad else 0)
