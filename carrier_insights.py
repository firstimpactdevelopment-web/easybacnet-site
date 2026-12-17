"""Carrier-only extras for the points library (easybacnet.com/bacnet-points-lists/carrier/...).

1. "Which Carrier list do I have?" picker page, built from our own Carrier object tables.
2. Sibling comparison on every Carrier model page: which other Carrier lists share its objects,
   what a BAS template built for one would get right or wrong on the other.
3. "Errors in Carrier's documents": misprints, self-contradictions and cross-document
   disagreements, each checked against the PDF (data in points_errata/carrier/<slug>.json).

The picker is linked only from Carrier pages (model pages + the Carrier hub), by request.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
MFR = "carrier"
PICKER_SLUG = "which-carrier-list-do-i-have"
ERRATA_DIR = os.path.join(HERE, "points_errata", MFR)

# Picker groups: (key, label). Order is the order of the buttons.
GROUPS = [
    ("rtu", "Rooftop / packaged unit"),
    ("chiller", "Chiller or heat pump plant"),
    ("cond", "Condensing unit"),
    ("zone", "Terminal or zone unit (fan coil, VAV, VVT, WSHP, UV)"),
    ("doas", "DOAS or air handler"),
    ("stat", "Thermostat"),
    ("vrf", "VRF system"),
]

SIB_MIN_SHARED = 10      # a sibling must share at least this many object IDs
SIB_MIN_JACCARD = 0.08   # ... and this much of the combined object table
SIB_SHOW = 3
INSIGHTS_DATE = "2026-12-16"  # date the sibling + document-error sections went in

_STATE = {"ready": False}


def is_carrier(m):
    return m.get("manufacturer_slug") == MFR


def group_of(m):
    s, e = m["model_slug"], (m.get("equipment_type") or "").lower()
    if s.startswith("40vm"):
        return "vrf"
    if "thermostat" in e:
        return "stat"
    if s.startswith("62") or s.startswith("ccu"):
        return "doas"
    if s.startswith("38"):
        return "cond"
    if "chiller" in e or "sequencer" in e or s.startswith(("aqua", "19xr", "30")):
        return "chiller"
    if "rooftop" in e or "self-contained" in e:
        return "rtu"
    return "zone"


def _id(p):
    return "%s %s" % (p["type"], p["instance"])


def _name(p):
    return (p.get("name") or "").strip()


def prepare(models):
    """Compute sibling comparisons for every Carrier model. Call once per build."""
    cs = [m for m in models if is_carrier(m)]
    for m in cs:
        # The comparison and document-error sections are new content on every Carrier page.
        if (m.get("_modified") or "") < INSIGHTS_DATE:
            m["_modified"] = INSIGHTS_DATE
    ids, names = {}, {}
    for m in cs:
        d = {}
        for p in m["points"]:
            d.setdefault(_id(p), _name(p))
        names[m["model_slug"]] = d
        ids[m["model_slug"]] = set(d)
    sib = {}
    for m in cs:
        a = m["model_slug"]
        rows = []
        for o in cs:
            b = o["model_slug"]
            if a == b:
                continue
            both = ids[a] & ids[b]
            if len(both) < SIB_MIN_SHARED:
                continue
            same = {i for i in both if names[a][i].lower() == names[b][i].lower()}
            renamed = sorted(both - same, key=_sortkey)
            j = len(same) / float(len(ids[a] | ids[b]))
            if j < SIB_MIN_JACCARD:
                continue
            rows.append({
                "m": o, "jac": j, "same": len(same), "renamed": renamed,
                "only_here": sorted(ids[a] - ids[b], key=_sortkey),
                "only_there": sorted(ids[b] - ids[a], key=_sortkey),
                "identical": not renamed and ids[a] == ids[b],
            })
        rows.sort(key=lambda r: (-r["jac"], r["m"]["model"]))
        sib[a] = rows[:SIB_SHOW]
    _STATE.update(ready=True, models=cs, names=names, sib=sib)


def _sortkey(i):
    t, n = i.split(" ")
    return (t, int(n) if n.isdigit() else 0)


# ---------------------------------------------------------------------------
# Picker link (Carrier pages only)
# ---------------------------------------------------------------------------

def picker_path():
    return "bacnet-points-lists/%s/%s.html" % (MFR, PICKER_SLUG)


def picker_callout(m=None):
    href = "/" + picker_path() + ("?from=" + m["model_slug"] if m else "")
    if m:
        txt = ("<strong>Not sure this is the right list?</strong> Carrier publishes several lists for the same "
               "equipment, one per controller and software version, and they don&rsquo;t match. Answer a few "
               "questions, or paste your scan, and we&rsquo;ll match it against all %d Carrier lists."
               % len(_STATE.get("models") or []))
    else:
        txt = ("<strong>Not sure which list fits your unit?</strong> The same Carrier equipment can have two or three "
               "different lists depending on the controller and its software. Answer a few questions, or paste your "
               "scan, and we&rsquo;ll match it for you.")
    return ('<style>' + CSS.strip() + '</style><div class="callout picker-cta"><p>%s</p><p><a class="btn primary" href="%s">'
            'Which Carrier list do I have? &rarr;</a></p></div>' % (txt, href))


# ---------------------------------------------------------------------------
# 2. Sibling comparison
# ---------------------------------------------------------------------------

def _ex(ids, nm, k=6):
    out = ["<code>%s</code> %s" % (i, _esc(nm.get(i, ""))) for i in ids[:k]]
    more = len(ids) - k
    return ", ".join(out) + (" and %d more" % more if more > 0 else "")


def _esc(s):
    import points_library as PL
    return PL.esc(s)


def siblings_html(m):
    if not (is_carrier(m) and _STATE["ready"]):
        return ""
    import points_library as PL
    a = m["model_slug"]
    rows = _STATE["sib"].get(a) or []
    nm = _STATE["names"][a]
    n = len(nm)
    head = '<h2 id="carrier-siblings">How this list compares with other Carrier lists</h2>'
    if not rows:
        return (head + '<p>We compared this object table with all %d Carrier lists we hold. None of them shares a '
                'meaningful part of it (at least %d object IDs with the same names), so a BAS template built for '
                'another Carrier controller won&rsquo;t carry over. Map this one from its own list.</p>'
                % (len(_STATE["models"]), SIB_MIN_SHARED))
    trs, det = [], []
    for r in rows:
        o = r["m"]
        on = _STATE["names"][o["model_slug"]]
        link = '<a href="/%s">%s</a>' % (PL.model_path(o), _esc(o["model"]))
        pct = 100.0 * r["same"] / n
        trs.append("<tr><td>%s</td><td class=\"i\">%d</td><td class=\"i\">%s</td><td class=\"i\">%d</td>"
                   "<td class=\"i\">%d</td><td class=\"i\">%d%%</td></tr>"
                   % (link, r["same"], ('<b class="warn">%d</b>' % len(r["renamed"])) if r["renamed"] else "0",
                      len(r["only_here"]), len(r["only_there"]), round(pct)))
        if r["identical"]:
            body = ("<p>The two object tables are identical: same object IDs, same names. Either list works, and a "
                    "template built for one fits the other.</p>")
        else:
            parts = ["<p>A BAS template built for the %s would map <b>%d of this list&rsquo;s %d objects</b> "
                     "(%d%%) without changes.</p>" % (_esc(o["model"]), r["same"], n, round(pct))]
            if r["renamed"]:
                parts.append('<p><b class="warn">Check by hand:</b> %d object ID%s in both lists under a '
                             "<em>different name</em>. Some are spelling variants of the same point, others are "
                             "different points, so check each one before reusing a template. %s: %s.</p>" % (
                                 len(r["renamed"]), " exists" if len(r["renamed"]) == 1 else "s exist",
                                 "Here it is" if len(r["renamed"]) == 1 else "For example",
                                 "; ".join("<code>%s</code> is <i>%s</i> here, <i>%s</i> there"
                                           % (i, _esc(nm[i]), _esc(on[i])) for i in r["renamed"][:4])))
            if r["only_here"]:
                parts.append("<p>Only in this list (%d): %s.</p>" % (len(r["only_here"]), _ex(r["only_here"], nm)))
            if r["only_there"]:
                parts.append("<p>Only in the %s list (%d): %s.</p>" % (
                    _esc(o["model"]), len(r["only_there"]), _ex(r["only_there"], on)))
            body = "".join(parts)
        det.append("<details><summary>vs %s%s</summary>%s</details>"
                   % (_esc(o["model"]), " &mdash; identical" if r["identical"] else "", body))
    return """%(head)s
<p>We compared this object table, object by object, with all %(nall)d Carrier lists we hold. These are the closest.
&ldquo;Same&rdquo; means the same object type, instance and name. &ldquo;Same ID, other name&rdquo; needs a look before you reuse a
template: the object exists on both controllers but is named differently, sometimes because it is a different point.</p>
<div class="tablewrap"><table class="pts sib"><thead><tr><th>Other Carrier list</th><th>Same</th>
<th>Same ID, other name</th><th>Only here</th><th>Only there</th><th>Template fit</th></tr></thead>
<tbody>%(trs)s</tbody></table></div>
<div class="faq sibdet">%(det)s</div>
<p class="count">Compared on object type, instance and name only, as printed in each Carrier document. Units,
access and installed options can still differ; check the live controller.</p>
""" % {"head": head, "nall": len(_STATE["models"]), "trs": "".join(trs), "det": "".join(det)}


# ---------------------------------------------------------------------------
# 3. Errors in Carrier's documents
# ---------------------------------------------------------------------------

KIND_LABEL = {
    "misprint": "Misprint",
    "self_contradiction": "Contradicts itself",
    "cross_document": "Documents disagree",
    "gap": "Missing from the document",
    "alarm_table": "Alarm table",
}


def load_errata(slug):
    p = os.path.join(ERRATA_DIR, slug + ".json")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def errata_html(m):
    if not is_carrier(m):
        return ""
    import points_library as PL
    e = load_errata(m["model_slug"])
    if not e or not e.get("items"):
        return ""
    by_slug = {x["model_slug"]: x for x in _STATE.get("models") or []}
    lis = []
    for it in e["items"]:
        ol = it.get("objects") or []
        objs = ", ".join("<code>%s</code>" % _esc(o) for o in ol[:8]) + (
            " and %d more" % (len(ol) - 8) if len(ol) > 8 else "")
        others = []
        for od in it.get("other_docs") or []:
            om = by_slug.get(od.get("slug"))
            nm = ('<a href="/%s">%s</a>' % (PL.model_path(om), _esc(om["model"]))) if om else _esc(od.get("slug", ""))
            bits = [nm]
            if od.get("doc"):
                bits.append(_esc(od["doc"]) + (" p. " + _esc(od["pages"]) if od.get("pages") else ""))
            if od.get("prints"):
                bits.append("prints " + _esc(od["prints"]))
            others.append(" &middot; ".join(bits))
        cite = ""
        if it.get("doc") or it.get("pages"):
            cite = '<span class="cite">%s%s</span>' % (
                _esc(it.get("doc") or ""), (" p. " + _esc(it["pages"])) if it.get("pages") else "")
        lis.append("<li><span class=\"tag\">%s</span>%s %s%s%s%s</li>" % (
            KIND_LABEL.get(it.get("kind"), "Note"), (" " + objs + ":") if objs else "",
            _esc(it.get("text") or ""),
            (" " + _esc(it["what_to_do"])) if it.get("what_to_do") else "", " " + cite if cite else "",
            ('<details class="odocs"><summary>Other Carrier document%s (%d)</summary><ul>%s</ul></details>'
             % ("s" if len(others) > 1 else "", len(others), "".join("<li>%s</li>" % o for o in others)))
            if others else ""))
    return ('<h2 id="carrier-doc-errors">Errors in Carrier&rsquo;s documents</h2>'
            "<p>While re-typing this list we found these problems in Carrier&rsquo;s own documentation, and checked "
            "each one against the PDF (page numbers given). Where we could tell what was meant, the table below "
            "uses that and says so.</p><ul class=\"errata\">%s</ul>" % "".join(lis))


# ---------------------------------------------------------------------------
# 1. Picker page
# ---------------------------------------------------------------------------

def _hint(m):
    return m.get("default_device_instance") or ""


def picker_data():
    import points_library as PL
    lists = []
    for m in _STATE["models"]:
        lists.append({
            "s": m["model_slug"], "m": m["model"], "e": m.get("equipment_type") or "", "g": group_of(m),
            "t": m.get("bacnet_transport") or [], "h": _hint(m), "n": len(m["points"]),
            "u": "/" + PL.model_path(m),
            "o": ["%s|%s" % (i, nm) for i, nm in _STATE["names"][m["model_slug"]].items()],
            "same": [r["m"]["model_slug"] for r in _STATE["sib"].get(m["model_slug"], []) if r["identical"]],
        })
    return {"lists": lists, "groups": GROUPS}


def picker_page():
    import points_library as PL
    relpath = picker_path()
    url = PL.clean(relpath)
    nl = len(_STATE["models"])
    nobj = sum(len(v) for v in _STATE["names"].values())
    title = "Which Carrier BACnet Points List Do I Have? | Easy BACnet"
    desc = ("Match your Carrier controller to the right BACnet points list: answer a few questions or paste a scan, "
            "and we compare it with %d Carrier object tables." % nl)
    crumbs = [("Home", "/index.html"), ("BACnet points lists", "/" + PL.hub_path()),
              ("Carrier", "/" + PL.mfr_path(MFR)), ("Which list do I have?", None)]
    h1 = ('<p class="eyebrow">Carrier &middot; list finder</p>'
          '<h1>Which <span class="mfr">Carrier</span> BACnet points list do I have?</h1>')
    groups = "".join('<button type="button" class="chip" data-grp="%s" aria-pressed="false">%s</button>'
                     % (k, PL.esc(v)) for k, v in GROUPS)
    body = """
<div class="answer"><b>Short answer</b><p>Carrier publishes different BACnet lists for the same equipment: one for
each controller (Open, UPC Open, SystemVu, SmartVu, PIC6, Touch Pilot, translators) and sometimes one per software
version, and the object numbers don&rsquo;t carry over. This finder compares what you know about your unit with all
%(nl)d Carrier lists we hold (%(nobj)s objects) and ranks the matches. It runs in your browser; nothing you paste is
sent anywhere.</p></div>

<div class="pk" id="pk">
<section class="pkstep"><h2>1. What kind of equipment?</h2><div class="chips">%(groups)s</div></section>
<section class="pkstep"><h2>2. How does it connect?</h2><div class="chips">
<button type="button" class="chip" data-net="ip" aria-pressed="false">BACnet IP (Ethernet)</button>
<button type="button" class="chip" data-net="mstp" aria-pressed="false">MS/TP or ARC156 (RS-485 twisted pair)</button>
</div></section>
<section class="pkstep"><h2>3. Device instance <small>(optional)</small></h2>
<p class="count">The Device object&rsquo;s instance number. Carrier controllers often keep a pattern from the factory
(1600001 on PIC6 and Carrier Controller chillers, 16101xx on Open and UPC Open controllers), but it is often changed on
site, so this only nudges the ranking.</p>
<input class="search" id="pk-inst" inputmode="numeric" placeholder="e.g. 1610120" aria-label="Device instance"></section>
<section class="pkstep"><h2>4. Paste your scan <small>(optional, best)</small></h2>
<p class="count">Paste an object list from Easy BACnet (CSV export), a BAS discovery or any text with object IDs
such as <code>AV 1003</code>, <code>AV:1003</code> or <code>analog-value,1003</code>. Object names help too.</p>
<textarea class="search pkpaste" id="pk-paste" rows="6" placeholder="AV 1003, oa_temp&#10;BV 2008, occ_status&#10;..."></textarea>
<p class="count" id="pk-parsed"></p></section>
<section class="pkstep" id="pk-q" hidden><h2>5. Narrow it down</h2><div id="pk-qbody"></div></section>
</div>

<h2>Best matches</h2>
<p class="count" id="pk-sum"></p>
<ol class="pkres" id="pk-res"><li>Loading the Carrier lists&hellip;</li></ol>
<p><button type="button" class="btn" id="pk-reset">Start over</button></p>

<div class="callout"><p><strong>Read it off the device.</strong> The quickest way to answer step 5 is to scan the unit
with <a href="/index.html">Easy BACnet</a>, open the device and look for the object IDs we ask about. The app can also
export the whole object list to paste into step 4.</p></div>

<h2>How the matching works</h2>
<p>Every Carrier list in our library is broken down into its object IDs (type and instance) and names. Your answers
filter by equipment type and connection; the device instance and pasted objects score each list by how many of your
objects it has and how many of its objects you have. In step 5 we pick an object that splits the remaining lists
roughly in half, so each answer rules out as many as possible. A few lists are identical to each other (same objects,
same names); for those, either one is right.</p>
<style>%(css)s</style>
<script type="application/json" id="pk-meta">%(meta)s</script>
<script>%(js)s</script>
""" % {"nl": nl, "nobj": "{:,}".format(nobj), "groups": groups,
       "meta": json.dumps({"data": "/" + data_path()}), "js": PICKER_JS, "css": CSS.strip()}
    page_ld = {"@type": "WebPage", "@id": url, "url": url, "name": title, "description": desc,
               "isPartOf": {"@id": PL.BASE_URL + "/#site"}, "publisher": {"@id": PL.ORG["@id"]}}
    app_ld = {"@type": "WebApplication", "name": "Which Carrier BACnet points list do I have?", "url": url,
              "applicationCategory": "UtilitiesApplication", "operatingSystem": "Any (web browser)",
              "isAccessibleForFree": True, "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"}}
    jsonld = PL.graph(PL.ORG, page_ld, app_ld, PL.breadcrumb_ld(crumbs, url))
    return PL.shell(relpath, title, desc, h1, body, jsonld, crumbs)


def data_path():
    return "bacnet-points-lists/%s/%s.json" % (MFR, PICKER_SLUG)


def build(write, paths, lastmod, today):
    """Write the picker page and its data file. Called from points_library.build()."""
    if not _STATE["ready"] or not _STATE["models"]:
        return
    write(picker_path(), picker_page())
    write(data_path(), json.dumps(picker_data(), ensure_ascii=False, separators=(",", ":")))
    paths.append(picker_path())
    lastmod[picker_path()] = INSIGHTS_DATE


CSS = """
.picker-cta .btn{margin-top:.2rem}
.pkstep{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:1rem 1.2rem;margin:1rem 0;max-width:78ch}
.pkstep h2{margin:0 0 .6rem;font-size:1.05rem}
.pkstep h2 small{font-weight:500;color:var(--mut);font-size:.8rem}
.pkstep .chips{display:flex;flex-wrap:wrap;gap:.45rem}
.chip[aria-pressed=true]{background:var(--accent);border-color:var(--accent);color:var(--ink)}
.pkpaste{width:100%;box-sizing:border-box;font-family:"IBM Plex Mono",monospace;font-size:.85rem;resize:vertical}
#pk-inst{max-width:260px}
.pkres{padding-left:1.4rem;max-width:78ch}
.pkres li{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:.7rem 1rem;margin:.5rem 0}
.pkres li.top{border-left:3px solid var(--accent)}
.pkres .why{display:block;color:var(--mut);font-size:.88rem;margin-top:.2rem}
.pkres .bar{display:inline-block;height:.45rem;background:var(--accent);border-radius:3px;vertical-align:middle;margin-left:.4rem}
.pkq p{margin:.3rem 0 .6rem}
.pkq .btn{margin:.2rem .3rem .2rem 0}
table.pts.sib{min-width:620px}
table.pts.sib td.i{text-align:right}
.warn{color:#ffb35c}
.sibdet details summary{font-weight:700}
ul.errata{padding-left:1.2rem;max-width:80ch}
ul.errata li{margin:.55rem 0}
ul.errata .tag{font-family:"IBM Plex Mono",monospace;font-size:.68rem;letter-spacing:.08em;text-transform:uppercase;border:1px solid var(--line);border-radius:5px;padding:.05rem .4rem;margin-right:.35rem;color:var(--accent)}
ul.errata details.odocs{margin:.3rem 0 0;font-size:.88rem;color:var(--mut)}
ul.errata details.odocs summary{cursor:pointer}
ul.errata details.odocs ul{margin:.3rem 0 0;padding-left:1.1rem}
ul.errata details.odocs li{margin:.15rem 0}
ul.errata .cite{font-family:"IBM Plex Mono",monospace;font-size:.75rem;color:var(--mut);white-space:nowrap}
"""

PICKER_JS = r"""
(function(){
  var meta=JSON.parse(document.getElementById('pk-meta').textContent);
  var res=document.getElementById('pk-res'),sum=document.getElementById('pk-sum');
  var inst=document.getElementById('pk-inst'),paste=document.getElementById('pk-paste'),parsed=document.getElementById('pk-parsed');
  var qbox=document.getElementById('pk-q'),qbody=document.getElementById('pk-qbody');
  var D=null,S={grp:'',net:'',ans:{},skip:{}};
  var TY={'ANALOG-INPUT':'AI','ANALOG-OUTPUT':'AO','ANALOG-VALUE':'AV','BINARY-INPUT':'BI','BINARY-OUTPUT':'BO',
    'BINARY-VALUE':'BV','MULTI-STATE-INPUT':'MI','MULTI-STATE-OUTPUT':'MO','MULTI-STATE-VALUE':'MV',
    'MSI':'MI','MSO':'MO','MSV':'MV','AI':'AI','AO':'AO','AV':'AV','BI':'BI','BO':'BO','BV':'BV','MI':'MI','MO':'MO','MV':'MV'};
  function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
  function parse(txt){
    var ids={},names={},t=txt.toUpperCase().replace(/OBJECT_/g,'').replace(/_/g,'-').replace(/MULTISTATE/g,'MULTI-STATE')
      .replace(/(ANALOG|BINARY|MULTI-STATE) (INPUT|OUTPUT|VALUE)/g,'$1-$2');
    var re=/\b(ANALOG-INPUT|ANALOG-OUTPUT|ANALOG-VALUE|BINARY-INPUT|BINARY-OUTPUT|BINARY-VALUE|MULTI-STATE-INPUT|MULTI-STATE-OUTPUT|MULTI-STATE-VALUE|MSI|MSO|MSV|AI|AO|AV|BI|BO|BV|MI|MO|MV)[\s:,;#._-]*(\d{1,7})\b/g,m;
    while((m=re.exec(t)))ids[TY[m[1]]+' '+(+m[2])]=1;
    (txt.toLowerCase().match(/[a-z][a-z0-9_]{3,}/g)||[]).forEach(function(w){if(w.indexOf('_')>0)names[w]=1;});
    return {ids:ids,names:names};
  }
  function instScore(L,v){
    if(!v)return 0;var n=+v,h=L.h||'';
    if(n===1600001)return /1600001/.test(h)?1:-.3;
    if(n>=1610100&&n<=1610199)return /16101/.test(h)?1:-.3;
    if(n===1602)return /^1602$/.test(h)?1:0;
    if(n===1003)return /^1003$/.test(h)?1:0;
    if(n>315000&&n<=315127)return /315000/.test(h)?1:0;
    if(n>=160000&&n<=169999)return /^16 followed/.test(h)?.6:0;
    return 0;
  }
  function netOk(L){
    if(!S.net)return true;var t=L.t.join(' ');
    return S.net==='ip'?/IP/.test(t):/MS\/TP|ARC156/.test(t);
  }
  function score(){
    var v=inst.value.replace(/\D/g,''),P=parse(paste.value),np=Object.keys(P.ids).length,nn=Object.keys(P.names).length;
    parsed.textContent=np?('Read '+np+' object ID'+(np>1?'s':'')+(nn?' and '+nn+' object names':'')+' from your paste.'):'';
    return D.lists.map(function(L){
      var s=0,why=[],out=false;
      if(S.grp&&L.g!==S.grp)out=true;
      if(!netOk(L))out=true;
      var is=instScore(L,v);if(is>0){s+=is;why.push('device instance fits its factory pattern ('+esc(L.h)+')');}else if(is<0)s+=is;
      if(np){
        var hit=0,nh=0;L._set=L._set||(function(){var o={},q={};L.o.forEach(function(x){var p=x.split('|');o[p[0]]=1;q[p[1].toLowerCase()]=1;});return [o,q];})();
        Object.keys(P.ids).forEach(function(i){if(L._set[0][i])hit++;});
        Object.keys(P.names).forEach(function(w){if(L._set[1][w])nh++;});
        var prec=hit/np,rec=hit/L.n,f=prec+rec?2*prec*rec/(prec+rec):0;
        s+=4*f+2*prec+(nn?2*nh/nn:0);
        why.push(hit+' of your '+np+' objects are in this list'+(nn?', '+nh+' of '+nn+' names match':''));
      }
      var bad=0,good=0;
      Object.keys(S.ans).forEach(function(i){var has=L.o.some(function(x){return x.split('|')[0]===i;});
        if(has===S.ans[i])good++;else bad++;});
      if(good)why.push(good+' answer'+(good>1?'s':'')+' fit');
      if(bad){s-=3*bad;why.push(bad+' answer'+(bad>1?'s':'')+' don’t fit');}
      return {L:L,s:s,out:out,bad:bad,why:why};
    }).sort(function(a,b){return (a.out-b.out)||(a.bad-b.bad)||(b.s-a.s)||a.L.m.localeCompare(b.L.m);});
  }
  function question(live){
    var c=live.filter(function(r){return !r.bad;});
    if(c.length>1&&c[0].s>0)c=c.filter(function(r){return r.s>=c[0].s-1.5;});
    var seen={},ident=c.every(function(r){return r.L.same.indexOf(c[0].L.s)>=0||r.L.s===c[0].L.s;});
    if(c.length<2||c.length>40||ident){qbox.hidden=true;return;}
    var cnt={},nm={};
    c.forEach(function(r){r.L.o.forEach(function(x){var p=x.split('|');if(S.ans.hasOwnProperty(p[0])||S.skip[p[0]])return;
      cnt[p[0]]=(cnt[p[0]]||0)+1;(nm[p[0]]=nm[p[0]]||{})[p[1]]=1;});});
    var best=null,bd=1e9,half=c.length/2;
    Object.keys(cnt).forEach(function(i){var d=Math.abs(cnt[i]-half);if(cnt[i]<c.length&&(d<bd||(d===bd&&i<best))){bd=d;best=i;}});
    if(!best){qbox.hidden=true;return;}
    var names=Object.keys(nm[best]).slice(0,3).map(esc).join(', ');
    qbox.hidden=false;
    qbody.innerHTML='<div class="pkq"><p>Read <b><code>'+best+'</code></b> on your device. Does it exist?</p>'+
      '<p class="count">In '+cnt[best]+' of the '+c.length+' lists still in the running it is called: '+names+'.</p>'+
      '<button type="button" class="btn primary" data-a="1">Yes, it exists</button>'+
      '<button type="button" class="btn" data-a="0">No such object</button>'+
      '<button type="button" class="btn" data-a="s">Can’t check</button></div>';
    [].forEach.call(qbody.querySelectorAll('[data-a]'),function(b){b.addEventListener('click',function(){
      var a=b.getAttribute('data-a');if(a==='s')S.skip[best]=1;else S.ans[best]=(a==='1');run();});});
  }
  function run(){
    if(!D)return;
    var r=score(),live=r.filter(function(x){return !x.out;});
    var top=live.slice(0,8),max=Math.max(1,top.length?top[0].s:1);
    res.innerHTML=top.length?top.map(function(x,k){
      var w=Math.max(4,Math.round(80*Math.max(0,x.s)/max));
      return '<li'+(k===0&&!x.bad?' class="top"':'')+'><a href="'+x.L.u+'"><b>'+esc(x.L.m)+'</b></a>'+
        (x.s>0?'<span class="bar" style="width:'+w+'px"></span>':'')+
        '<span class="why">'+esc(x.L.e)+' &middot; '+x.L.n+' objects &middot; '+esc(x.L.t.join(', '))+
        (x.why.length?'<br>'+x.why.join('; '):'')+
        (x.L.same.length?'<br>Identical object table to: '+x.L.same.map(function(s){var o=D.lists.filter(function(l){return l.s===s;})[0];return o?esc(o.m):s;}).join(', '):'')+
        '</span></li>';}).join(''):'<li>No Carrier list fits these answers. Try clearing step 1 or 2.</li>';
    sum.textContent=live.length+' of '+D.lists.length+' Carrier lists fit your answers so far'+(live.length>8?'; showing the top 8.':'.');
    question(live);
  }
  function chips(attr,key){
    [].forEach.call(document.querySelectorAll('['+attr+']'),function(b){b.addEventListener('click',function(){
      var v=b.getAttribute(attr);S[key]=S[key]===v?'':v;
      [].forEach.call(document.querySelectorAll('['+attr+']'),function(x){x.setAttribute('aria-pressed',x.getAttribute(attr)===S[key]?'true':'false');});
      run();});});
  }
  chips('data-grp','grp');chips('data-net','net');
  inst.addEventListener('input',run);paste.addEventListener('input',run);
  document.getElementById('pk-reset').addEventListener('click',function(){
    S={grp:'',net:'',ans:{},skip:{}};inst.value='';paste.value='';
    [].forEach.call(document.querySelectorAll('[aria-pressed]'),function(x){x.setAttribute('aria-pressed','false');});run();});
  fetch(meta.data).then(function(r){return r.json();}).then(function(d){D=d;
    try{var f=new URLSearchParams(location.search).get('from'),L=f&&D.lists.filter(function(l){return l.s===f;})[0];
      if(L){var b=document.querySelector('[data-grp="'+L.g+'"]');if(b)b.click();}}catch(e){}
    run();}).catch(function(){res.innerHTML='<li>Could not load the Carrier lists. Reload the page to try again.</li>';});
})();
"""
