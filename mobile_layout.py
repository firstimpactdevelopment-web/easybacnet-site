"""
Phone layout pass for every page the build writes (build_site.write() calls transform() last).

Started from the shared mobile_tables.py used by mbuslibrary.com, n2kdeckhand.com and ocpplibrary.com, but this copy
is Easy BACnet's own: it knows the site's table families and its filter scripts, so do not sync it back.

Wide screens see the same pages as before. Below 640 px:
  * Plain data tables with a header row (guides, calculators, reference, alarm codes, tools) become cards: the key
    column is the card title, a "#"/Number/Code column a small badge, an Access column a chip, the rest label/value
    pairs (class "mt-cards"; every body cell gets data-label="<its column name>"). Two-column tables
    (term + explanation) stack instead: the first cell as a bold line, the second under it ("mt-stack").
    Guide tables whose first row is all <th> get that row moved into a <thead>, so they are handled the same way.
  * Tables that already have their own phone layout (table.pts#pts, the "pts min" quick-reference tables,
    table.cmp, table.lst, the vendor table) keep it.
  * Long tables and the model card grid (more than LONG rows) get class "mt-long" + data-mt-rows; the script at the
    end of the page shows the first SHOW on phones with a "Show all N ..." button. A page's own filter script adds
    class "mt-filtering" to the table while a search or filter is active, which lifts the clipping and hides the
    button. A link to a row inside a clipped table (#obj-av-3, #u62 ...) opens the table first.
  * Opt out: class "mt-keep" on a table leaves its layout alone (it can still be clipped when long).
Nothing inside <script> is touched (some scripts build tables from HTML strings).
"""
import html as _html
import re

LONG = 14
SHOW = 10
BADGE = {"#", "no.", "nr.", "number", "code", "código", "nummer"}
CHIP = {"access", "zugriff", "acceso"}

_SCRIPT = re.compile(r"(<script\b.*?</script>)", re.S | re.I)
_TABLE = re.compile(r"<table\b([^>]*)>(.*?)</table>", re.S)
_ROW = re.compile(r"<tr\b([^>]*)>(.*?)</tr>", re.S)
_CELL = re.compile(r"<(td|th)\b([^>]*)>", re.S)
_TAGS = re.compile(r"<[^>]+>")
_CLASS = re.compile(r'\sclass\s*=\s*"([^"]*)"')
_ID = re.compile(r'\sid\s*=\s*"([^"]*)"')
_SPAN = re.compile(r'\scolspan\s*=\s*"?(\d+)')
_GRID = re.compile(r'<ul class="grid"( id="models")?>(.*?)</ul>', re.S)
DASH = {"", "-", "–", "—", "n/a", "−"}
# own phone layouts already in the page CSS
KEEP = {"mt-keep", "cmp", "lst", "adm"}


def _text(s):
    return " ".join(_html.unescape(_TAGS.sub(" ", s)).split())


def _classes(attrs):
    m = _CLASS.search(attrs)
    return m.group(1).split() if m else []


def _add_class(attrs, *cls):
    cls = [c for c in cls if c]
    if not cls:
        return attrs
    m = _CLASS.search(attrs)
    if m:
        have = m.group(1).split()
        new = have + [c for c in cls if c not in have]
        return attrs[:m.start()] + ' class="%s"' % " ".join(new) + attrs[m.end():]
    return attrs + ' class="%s"' % " ".join(cls)


def _cells(row):
    """[(start, end, tag, attrs, inner)] for the cells of one row (start/end span the opening tag)."""
    ms = list(_CELL.finditer(row))
    out = []
    for i, m in enumerate(ms):
        stop = ms[i + 1].start() if i + 1 < len(ms) else len(row)
        out.append((m.start(), m.end(), m.group(1), m.group(2), row[m.end():stop]))
    return out


def _header(thead):
    rows = list(_ROW.finditer(thead))
    if not rows:
        return []
    cols = []
    for _, _, _, attrs, inner in _cells(rows[-1].group(2)):
        span = int((_SPAN.search(attrs) or [0, 1])[1])
        cols += [(_text(inner.replace("</th>", "")), _classes(attrs))] * max(span, 1)
    return cols


def _body_rows(body):
    i = body.find("</thead>")
    return [r for r in _ROW.finditer(body[i + 8 if i >= 0 else 0:]) if _CELL.search(r.group(2))]


def _what(cols):
    names = [n.lower() for n, _ in cols]
    if names and names[0] == "code" and "alarm" in names:
        return "codes"
    if names[:1] == ["number"]:
        return "entries"
    if names[:1] == ["manufacturer"] and "model" in names:
        return "models"
    if names[:1] == ["manufacturer"]:
        return "manufacturers"
    if names[:1] == ["id"] and "organization" in names:
        return "vendors"
    return ""


def _long(attrs, body, what=""):
    """Mark a table long enough to clip on phones (tables a script fills are left alone)."""
    if "<tbody id=" in body:
        return attrs
    n = len(_body_rows(body))
    if n <= LONG:
        return attrs
    attrs = _add_class(attrs, "mt-long") + ' data-mt-rows="%d"' % n
    if what:
        attrs += ' data-mt-what="%s"' % what
    return attrs


def _wordy(cols, rows):
    """A 3-column table is worth a card on a phone when its headings or its rows hold a lot of text."""
    if sum(len(n) for n, _ in cols) > 34:
        return True
    texts = [_text(r.group(2)) for r in rows]
    return bool(texts) and max(len(t) for t in texts) > 48


def _promote_header(body):
    """Guide tables put the header row first with <th> cells and no <thead>: move it into one."""
    rows = list(_ROW.finditer(body))
    if len(rows) < 2:
        return None
    cells = _cells(rows[0].group(2))
    if not cells or any(c[2] != "th" for c in cells):
        return None
    r0 = rows[0]
    return body[:r0.start()] + "<thead>" + r0.group(0) + "</thead><tbody>" + body[r0.end():] + "</tbody>"


def _cards(attrs, body, cols):
    names = [c[0] for c in cols]
    low = [n.lower() for n in names]
    badge = [i for i, (n, cl) in enumerate(cols) if ("mt-badge" in cl or n.lower() in BADGE) and i == 0]
    title = [i for i, (n, cl) in enumerate(cols) if "mt-title" in cl]
    if not title and names and not names[0]:
        title = [0]                                    # comparison table: the row label column
    if not title:
        title = [i for i, n in enumerate(low) if i not in badge and (re.search(r"\bname\b", n) or n == "alarm")][:1]
    if not title:
        title = [i for i in range(len(cols)) if i not in badge and names[i]][:1]
    chips = {i for i, (n, cl) in enumerate(cols) if "mt-chip" in cl or n.lower() in CHIP}
    tb1 = body.find("</thead>")
    head, rest = body[:tb1 + 8], body[tb1 + 8:]

    def row(m):
        rattrs, inner = m.group(1), m.group(2)
        cells = _cells(inner)
        if not cells:
            return m.group(0)
        if len(cells) == 1 and int((_SPAN.search(cells[0][3]) or [0, 1])[1]) > 1:
            return "<tr%s>%s</tr>" % (_add_class(rattrs, "mt-grp"), inner)
        out, pos, col = [], 0, 0
        for start, end, tag, cattrs, content in cells:
            span = int((_SPAN.search(cattrs) or [0, 1])[1])
            cls = []
            if col in badge:
                cls.append("mt-n")
            elif title and col == title[0]:
                cls.append("mt-t")
            elif col in chips:
                cls.append("mt-chip")
            if _text(content.replace("</%s>" % tag, "")).lower() in DASH and not re.search(r"<(input|button|select|img|svg)", content):
                cls.append("mt-e")
            a = _add_class(cattrs, *cls)
            if col < len(names) and names[col] and "data-label=" not in a:
                a += ' data-label="%s"' % _html.escape(names[col], quote=True)
            out.append(inner[pos:start])
            # the value goes in one span so the label and the value are exactly two grid items
            close = content.rfind("</%s>" % tag)
            val, tail = (content[:close], content[close:]) if close >= 0 else (content.rstrip(), content[len(content.rstrip()):])
            out.append('<%s%s><span class="mt-v">%s</span>%s' % (tag, a, val, tail))
            pos = end + len(content)
            col += max(span, 1)
        out.append(inner[pos:])
        return "<tr%s>%s</tr>" % (rattrs, "".join(out))

    rest = _ROW.sub(row, rest)
    return "<table%s>%s%s</table>" % (_long(_add_class(attrs, "mt-cards"), body, _what(cols)), head, rest)


def transform_table(m):
    attrs, body = m.group(1), m.group(2)
    cl = _classes(attrs)
    if "<table" in body or "mt-cards" in cl or "mt-stack" in cl or "mt-long" in cl or "display:none" in attrs:
        return m.group(0)
    if "<tbody id=" in body:                           # filled by a script (decoder results, viewer)
        return m.group(0)
    if "<thead" not in body:
        promoted = _promote_header(body)
        if promoted is None:
            return m.group(0)
        body = promoted
    cols = _header(body[body.find("<thead"):body.find("</thead>")])
    what = _what(cols)
    # tables with their own phone layout: only the "show the first rows" treatment
    if set(cl) & KEEP or _ID.search(attrs) and _ID.search(attrs).group(1) in ("pts", "vtab"):
        if _ID.search(attrs) and _ID.search(attrs).group(1) == "pts":
            what = "points"
        return "<table%s>%s</table>" % (_long(attrs, body, what), body)
    if "pts" in cl and "min" in cl and [c[0] for c in cols][:2] == ["Object", "Name"]:
        return "<table%s>%s</table>" % (_long(attrs, body, what), body)
    rows = _body_rows(body)
    if len(cols) == 2:
        return "<table%s>%s</table>" % (_long(_add_class(attrs, "mt-stack"), body, what), body)
    if len(cols) >= 4 or (len(cols) == 3 and (_wordy(cols, rows) or "reftab" in cl)) or "pts" in cl:
        return _cards(attrs, body, cols)
    return "<table%s>%s</table>" % (_long(_add_class(attrs, "mt-fit"), body, what), body)


def _grid(m):
    """Card grids of models (a maker's page, "more lists" under a list) are clipped like long tables."""
    n = len(re.findall(r"<li\b", m.group(2)))
    if n <= LONG:
        return m.group(0)
    return '<ul class="grid mt-long"%s data-mt-rows="%d" data-mt-what="%s">%s</ul>' % (
        m.group(1) or "", n, "models" if m.group(1) else "lists", m.group(2))


# "Show all N ..." for long tables and lists, in the page language. window.mtClip(root) also sets up tables a
# script renders later (the instance calculators call it after each render).
JS = ("<script>(function(){var T={en:['Show all %n rows','Show fewer'],de:['Alle %n Zeilen zeigen','Weniger zeigen'],"
      "es:['Mostrar las %n filas','Mostrar menos']},W={points:'Show all %n points',models:'Show all %n models',lists:'Show all %n lists',"
      "codes:'Show all %n codes',entries:'Show all %n entries',vendors:'Show all %n vendors',manufacturers:'Show all %n manufacturers',"
      "objects:'Show all %n objects'},lang=(document.documentElement.lang||'en').slice(0,2),t=T[lang]||T.en;"
      "function one(el){var n=el.getAttribute('data-mt-rows'),"
      "k=el.getAttribute('data-mt-what'),more=(lang==='en'&&W[k])||t[0],b=document.createElement('button'),"
      "w=el.parentNode&&/(^| )(tablewrap|vwrap)( |$)/.test(el.parentNode.className)?el.parentNode:el;el.classList.add('mt-ready');"
      "b.type='button';b.className='mt-more';function s(c){el.classList.toggle('mt-clip',c);b.setAttribute('aria-expanded',c?'false':'true');"
      "b.textContent=c?more.replace('%n',Number(n).toLocaleString('en-US')):t[1];}el._mt=s;s(true);"
      "b.addEventListener('click',function(){var c=!el.classList.contains('mt-clip');s(c);if(c&&w.getBoundingClientRect().top<0)w.scrollIntoView();});"
      "w.parentNode.insertBefore(b,w.nextSibling);function y(){b.hidden=!!el.closest('.mt-filtering');}"
      "if(window.MutationObserver){var mo=new MutationObserver(y),o=el;while(o&&o!==document.body){mo.observe(o,{attributes:true,attributeFilter:['class']});o=o.parentNode;}}y();}"
      "window.mtClip=function(r){[].forEach.call((r||document).querySelectorAll('.mt-long:not(.mt-ready)'),one);};mtClip(document);"
      "function h(){var e=null;try{e=location.hash.length>1&&document.getElementById(decodeURIComponent(location.hash.slice(1)));}catch(x){}"
      "var c=e&&e.closest&&e.closest('.mt-clip');if(c&&c._mt){c._mt(false);e.scrollIntoView();}}"
      "window.addEventListener('hashchange',h);h();})();</script>")


def transform(page):
    """Phone layout for one finished HTML page."""
    if "<body" not in page:
        return page
    parts = _SCRIPT.split(page)
    for i in range(0, len(parts), 2):                  # odd parts are <script> blocks
        p = parts[i]
        if "<table" in p:
            p = _TABLE.sub(transform_table, p)
        if '<ul class="grid"' in p:
            p = _GRID.sub(_grid, p)
        parts[i] = p
    new = "".join(parts)
    if "mt-long" in new and "</body>" in new and "window.mtClip=" not in new:
        i = new.rfind("</body>")
        new = new[:i] + JS + "\n" + new[i:]
    if "</head>" in new and 'id="mt-css"' not in new:
        new = new.replace("</head>", '<style id="mt-css">%s</style>\n</head>' % CSS, 1)
    return new


# Phone CSS: card tables, clipping, tap targets, type sizes and the cookie banner for every page family
# (guides/about/tools use header.site + body max-width; home uses .top/.band/.linklist; the points library,
# calculators and reference share points_library.CSS with .top/.crumbs/.tablewrap).
_CARDS = """
.mt-more{display:none}
@media (max-width:640px){
table.mt-cards{display:block;width:100%;border:0;background:none;margin:1rem 0;font-size:1rem;overflow:visible;min-width:0}
.tablewrap:has(> table.mt-cards),.tablewrap:has(> table.mt-stack){border:0;background:none;overflow:visible;border-radius:0}
table.mt-cards thead{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
table.mt-cards tbody{display:flex;flex-direction:column;gap:.7rem;background:none}
table.mt-cards tbody tr{display:flex;flex-wrap:wrap;align-items:center;gap:.4rem;position:relative;margin:0;padding:.7rem .9rem .75rem;
  border:1px solid #2f363d;border-radius:12px;background:#1d2227;color:#f3f5f6}
table.mt-cards tbody tr[hidden],table.mt-cards tbody tr.hidden{display:none}
table.mt-cards td,table.mt-cards tbody th{display:grid;grid-template-columns:minmax(5.5rem,34%) minmax(0,1fr);gap:.15rem .75rem;align-items:baseline;
  width:100%;min-width:0;max-width:none;margin:0;padding:.45rem 0 0;border:0;border-top:1px solid #2f363d;background:none;color:inherit;
  font-family:inherit;font-weight:400;font-size:.97rem;line-height:1.5;text-align:left;text-transform:none;letter-spacing:normal;white-space:normal;overflow-wrap:anywhere;box-shadow:none}
table.mt-cards td::before,table.mt-cards tbody th::before{content:attr(data-label);font:600 .68rem/1.5 "IBM Plex Mono",ui-monospace,monospace;
  letter-spacing:.1em;text-transform:uppercase;color:#9aa4ad;overflow-wrap:normal;padding-top:.15rem}
table.mt-cards :is(td,th).mt-t{display:block;order:-1;border-top:0;padding:0 0 .15rem;font-family:"Archivo",sans-serif;font-weight:700;font-size:1.06rem;line-height:1.35;color:#f3f5f6}
table.mt-cards :is(td,th).mt-n + .mt-t,table.mt-cards :is(td,th).mt-t:has(+ .mt-n){padding-right:5.5rem}
table.mt-cards :is(td,th).mt-t::before{content:none}
table.mt-cards :is(td,th).mt-t code{font-size:1em;white-space:normal;overflow-wrap:anywhere}
table.mt-cards :is(td,th).mt-n{position:absolute;top:.6rem;right:.65rem;display:inline-flex;justify-content:center;align-items:center;width:auto;min-width:2.2rem;
  padding:.1rem .45rem;border:0;border-radius:6px;font:600 .82rem/1.5 "IBM Plex Mono",ui-monospace,monospace;background:rgba(255,154,31,.14);color:#ff9a1f;text-align:center}
table.mt-cards :is(td,th).mt-n::before{content:none}
table.mt-cards :is(td,th).mt-chip{display:inline-flex;gap:.4rem;align-items:baseline;width:auto;flex:none;max-width:100%;margin:.15rem 0 0;padding:0;border:0;background:none}
table.mt-cards :is(td,th).mt-chip::before{content:none}
table.mt-cards :is(td,th).mt-e{display:none}
table.mt-cards code{white-space:normal;overflow-wrap:anywhere;word-break:normal}
table.mt-cards td.num,table.mt-cards td.i,table.mt-cards td.m{text-align:left;white-space:normal}
table.mt-cards tr.mt-grp{display:block;padding:.5rem .1rem;border:0;background:none}
table.mt-cards tr.mt-grp > *{display:block;border:0;padding:0;font-weight:700}
table.mt-cards tr.mt-grp > *::before{content:none}
table.mt-stack{display:block;width:100%;border:0;margin:1rem 0;overflow:visible;min-width:0}
table.mt-stack thead{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
table.mt-stack tbody,table.mt-stack tr{display:block}
table.mt-stack tbody tr{padding:.7rem 0 .75rem;border-bottom:1px solid #2f363d}
table.mt-stack tbody tr[hidden]{display:none}
table.mt-stack td,table.mt-stack tbody th{display:block;width:auto;padding:0;border:0;background:none;text-align:left;text-transform:none;letter-spacing:normal;
  font-family:inherit;font-size:1rem;line-height:1.55;color:inherit;white-space:normal;overflow-wrap:anywhere}
table.mt-stack td:first-child,table.mt-stack tbody th:first-child{font-family:"Archivo",sans-serif;font-weight:700;font-size:1.04rem;color:#f3f5f6;margin-bottom:.2rem}
table.mt-fit{display:table;width:100%;overflow:visible;min-width:0;table-layout:auto}
table.mt-fit td,table.mt-fit th{overflow-wrap:anywhere;white-space:normal}
.mt-clip:not(.mt-filtering):not(.mt-filtering *) > tbody > tr:nth-child(n+%(show1)d),.mt-clip:not(.mt-filtering):not(.mt-filtering *) > li:nth-child(n+%(show1)d){display:none!important}
.mt-more{display:flex;align-items:center;justify-content:center;width:100%%;min-height:48px;margin:.2rem 0 1.4rem;padding:.6rem 1rem;cursor:pointer;
  font:700 1rem/1.2 "Manrope",system-ui,sans-serif;border:1px solid rgba(255,154,31,.55);border-radius:10px;background:#1d2227;color:#ff9a1f}
.mt-more[hidden]{display:none}
.mt-more[aria-expanded=true]{margin-top:.8rem}
}
""".replace("%(show1)d", str(SHOW + 1)).replace("%%", "%")

_SITE = """
@media (max-width:640px){
/* tap targets: 44 px rows for every stacked or standalone link and control */
header.site{row-gap:.3rem}
header.site > a:first-child,.top .brand{min-height:44px}
header.site .getapp,.top .getapp,.top nav a.getapp{display:inline-flex;align-items:center;min-height:44px;padding:0 .85rem}
.langs{gap:.1rem}
.langs a{display:inline-flex;align-items:center;justify-content:center;min-width:44px;min-height:44px;padding:0 .3rem;font-size:.8rem}
.crumbs{margin-top:.6rem;font-size:.8rem;row-gap:0}
.crumbs a{display:inline-flex;align-items:center;min-height:44px}
nav.more li{padding:0}
nav.more a{display:block;padding:.7rem 0}
footer a{display:inline-block;padding:.55rem .1rem;min-height:44px}
footer{font-size:.95rem}
.linklist li{padding:.55rem 0}
.linklist li > a:first-child{display:inline-flex;align-items:center;min-height:44px}
.notes li > a:first-child:last-child,article ul li > a:first-child:last-child,.tool ~ ul li > a:first-child:last-child{display:inline-block;padding:.5rem 0}
main ul:not([class]) > li > a:first-child:last-child{display:inline-block;padding:.5rem 0}
.idx summary,.faq summary,details > summary{min-height:44px;display:flex;align-items:center}
.idx li{padding:0}
.idx li a{display:inline-flex;align-items:center;min-height:44px}
input[type=search],input[type=text],input[type=file],input:not([type]),select,.search,.qbox input,.cin input,.cin select{min-height:44px;font-size:16px}
button,.btn,.chip,.tog,.seg button,.freset,.fbtn{min-height:44px}
.sclear{width:2.6rem;height:2.6rem}
table.pts thead th button{display:inline-flex;align-items:center;min-height:44px}
table.pts thead tr{padding-top:0;padding-bottom:0}
table.cmp td.dls a{display:inline-flex;align-items:center;min-height:44px;padding:0 .7rem}
table.cmp td.md a{display:inline-block;padding:.35rem 0}
table.lst tbody th a{display:flex;align-items:center;min-height:44px}
.cres button{min-height:44px}
.dl .btn{min-height:48px}
/* type: body text 15-16 px on phones */
p.count{font-family:"Manrope",system-ui,sans-serif;font-size:.95rem;line-height:1.55}
.card p,.cell p,.ib p{font-size:.97rem}
.card .meta,.facts dt{font-size:.78rem}
table.pts td{font-size:.97rem}
table.pts td.s{font-size:.92rem}
table.lst{font-size:1rem}
table.lst .num,table.cmp td.num{font-size:.85rem}
table.lst td.mk{font-size:.95rem}
table.cmp{font-size:1rem}
table.cmp td.md small{font-size:.92rem}
.linklist .muted{font-size:.97rem}
.calclist span,.cuse,.hits .t{font-size:.97rem}
.calclist code{font-size:.85rem}
.notes li{font-size:1rem}
table.fx{font-size:1rem}
.formula,code,pre{overflow-wrap:anywhere}
pre{white-space:pre-wrap}
/* the vendor list: no inner scroll box on a phone, clipped to the first rows instead */
.vwrap{max-height:none;overflow:visible;border:0}
#vtab{display:block;border:0}
#vtab thead{display:none}
#vtab tbody{display:block}
#vtab tr{display:grid;grid-template-columns:4.2rem 1fr;gap:0 .6rem;padding:.6rem .2rem;border-bottom:1px solid #2f363d}
#vtab td{display:block;padding:0;border:0;overflow-wrap:anywhere}
#vtab td:first-child{grid-row:1/3;width:auto;color:#ff9a1f;font-weight:600}
#vtab td:nth-child(3){color:#9aa4ad;font-size:.92rem}
#vtab td:nth-child(3):empty{display:none}
/* cookie banner: compact, full-width buttons, and the page can scroll clear of it (body padding set by the banner script) */
.cookie-consent{left:.5rem;right:.5rem;bottom:.5rem;padding:.75rem .85rem;font-size:.9rem;line-height:1.45}
.cookie-consent p{margin:0 0 .6rem}
.cookie-consent button{flex:1;min-height:44px}
}
"""

def _boost(css):
    """Prefix every selector inside the phone block with "html " so these rules win over page styles that come
    later in the page (the calculators and reference pages add their own <style> in the body)."""
    head, _, body = css.partition("@media (max-width:640px){")
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    out = []
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", body):
        sels = ",".join("html " + x.strip() for x in m.group(1).split(","))
        out.append("%s{%s}" % (sels, m.group(2)))
    return head + "@media (max-width:640px){" + "".join(out) + "}"


CSS = (_CARDS.replace("table.mt-cards", "table.mt-cards.mt-cards") + _boost(_SITE)).replace("\n", "")
