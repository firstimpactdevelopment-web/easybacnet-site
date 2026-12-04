"""Check translated guide JSON against the English source.

    python i18n/check.py de [name ...]

Fails if a translation drops or changes HTML structure, links, image paths,
{{placeholders}}, or <code> text. Prose is free; markup must match.
"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
FIELDS = ("title", "question", "description", "answer_html", "body_html")

def tags(h):
    return [m.group(1).lower() for m in re.finditer(r"</?([a-zA-Z0-9]+)", h)]

def attrs(h, name):
    return re.findall(r'%s="([^"]*)"' % name, h)

def codes(h):
    # <pre><code> blocks are example text (e.g. an email template) and may be translated
    h = re.sub(r"<pre><code>.*?</code></pre>", "", h, flags=re.S)
    return re.findall(r"<code>(.*?)</code>", h, re.S)

def check(lang, name, kind="guides"):
    src = json.load(open(os.path.join(HERE, "src", kind, name + ".json"), encoding="utf-8"))
    p = os.path.join(HERE, lang, kind, name + ".json")
    if not os.path.exists(p):
        return ["missing file"]
    try:
        tr = json.load(open(p, encoding="utf-8"))
    except Exception as e:
        return ["bad JSON: %s" % e]
    errs = []
    for f in src:
        if not tr.get(f, "").strip():
            errs.append("%s empty" % f); continue
        a, b = src[f], tr[f]
        if tags(a) != tags(b):
            ta, tb = tags(a), tags(b)
            i = next((i for i in range(min(len(ta), len(tb))) if ta[i] != tb[i]), min(len(ta), len(tb)))
            errs.append("%s: tag sequence differs at #%d (en %s / %s %s)" % (f, i, ta[i:i+3], lang, tb[i:i+3]))
        for at in ("href", "src", "class", "id"):
            if attrs(a, at) != attrs(b, at):
                errs.append("%s: %s attributes differ" % (f, at))
        if re.findall(r"\{\{[^}]+\}\}", a) != re.findall(r"\{\{[^}]+\}\}", b):
            errs.append("%s: {{placeholders}} differ" % f)
        if codes(a) != codes(b):
            errs.append("%s: <code> text changed" % f)
    if len(tr.get("description", "")) > 165:
        errs.append("description %d chars (max 160)" % len(tr["description"]))
    if len(tr.get("title", "")) > 70:
        errs.append("title %d chars (aim <=65)" % len(tr["title"]))
    return errs

if __name__ == "__main__":
    lang = sys.argv[1]
    kind = "guides"
    args = sys.argv[2:]
    if args[:1] == ["--pages"]:
        kind, args = "pages", args[1:]
    names = args or sorted(n[:-5] for n in os.listdir(os.path.join(HERE, "src", kind)))
    bad = 0
    for n in names:
        e = check(lang, n, kind)
        if e:
            bad += 1
            print("FAIL", n, "|", "; ".join(e))
        else:
            print("ok  ", n)
    print("%d/%d ok" % (len(names) - bad, len(names)))
    sys.exit(1 if bad else 0)
