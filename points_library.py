"""
BACnet points-list library for easybacnet.com.

Source data lives in points_data/<manufacturer_slug>/<model_slug>.json, one file
per model, re-keyed by hand (well, by careful extraction) from each
manufacturer's free public points-list PDF. We publish the FACTS (object type,
instance, name, units, access, state text) in our own tables and link to the
manufacturer's document; we never re-host their PDF or copy their prose.

Pages generated (clean URLs; write() in build_site strips .html/index.html):
  /bacnet-points-lists/                          hub: pick a manufacturer, search all models
  /bacnet-points-lists/<mfr>/                    every model we have for that manufacturer
  /bacnet-points-lists/<mfr>/<model>             the points table + downloads + source
  /bacnet-points-lists/<mfr>/<model>.csv         plain CSV
  /bacnet-points-lists/<mfr>/<model>-ede.csv     EDE (B.I.G.-EU engineering data exchange)
  /bacnet-points-lists/<mfr>/<model>.json        machine-readable, for tools and AI agents
  /bacnet-points-lists/index.json                catalogue of everything above

build_site.main() calls build(write) and folds the returned URLs into the
sitemap, llms.txt and IndexNow ping.
"""

import csv
import datetime
import glob
import html
import io
import json
import os
import re
import shutil
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
import carrier_insights
import device_remotes
DATA_DIR = os.path.join(HERE, "points_data")
BASE_URL = "https://easybacnet.com"
ROOT = "bacnet-points-lists"

# Template floor date: bump when the page TEMPLATES change meaningfully for every list.
# Each page's own date is max(UPDATED, last git commit of its data file) - see data_dates().
UPDATED = "2026-10-28"
UPDATED_HUMAN = "28 October 2026"

# {site-relative .html path: ISO date} for every page build() writes, so build_site can use
# accurate per-page sitemap <lastmod> values instead of one global date.
LASTMOD = {}
# {"<mfr>/<model>": [(calculator url, label)]}, filled by build_site from calculators.links().
CALC_LINKS = {}

# INDEX RULE (2026-11-24, after the November 2026 core update cut Google traffic to ~0).
# Only lists that have earned search traffic, or are high-confidence and were at least shown
# in Google, stay indexable. The rest stay on the site for people (and in the hub/category
# pages) but carry noindex and are left out of the sitemap, so Google judges the site by its
# strongest lists. Traffic comes from points_search_traffic.csv (a Search Console export).
TRAFFIC_FILE = os.path.join(HERE, "points_search_traffic.csv")
INDEX_MIN_CLICKS = 1          # any click in the 90-day window keeps a page indexed
INDEX_MIN_IMPRESSIONS = 10    # ...or this many impressions
INDEX_MIN_POINTS = 20         # high-confidence lists also need this many objects
# Tim's exceptions to the rule: new lists he chose to index from day one (no traffic data yet).
# 2026-12-16 batch 15: niches that earn traffic (drives, ABB, gensets).
INDEX_FORCE = {
    "abb/ach550-e-clipse-bypass", "abb/fusionair-bacnet-smart-sensor", "abb/erh-ec-motor",
    "schneider-electric/altivar-hvac-ath600", "eaton/h-max", "weg/cfw500",
    "fuji-electric/frenic-hvac-aqua", "kuhse/kea-3x0-bacnet-gateway",
    "danfoss/vlt-drivemotor-fcp-106-fcm-106", "yaskawa/z1000u", "mitsubishi-electric/fr-f700-na",
}
# Per-page "field quick reference" (points by job + commissioning checklist), hand-written
# for the busiest lists: points_guides/<mfr>/<model>.json. Every ref is checked against the list.
GUIDE_DIR = os.path.join(HERE, "points_guides")
# Alarm / error-code pages, one per controller family: points_alarms/<mfr>/<slug>.json, written to
# bacnet-points-lists/<mfr>/<slug>.html and linked from every model in its applies_to list.
ALARM_DIR = os.path.join(HERE, "points_alarms")
# {"<mfr>/<model_slug>": alarm set dict}, filled by build()
ALARMS_BY_MODEL = {}
# Hand-approved links to the SAME device on our sister sites (Easy Modbus register map, MbusLibrary).
# points_crosslinks.json: [{from_path "<mfr>/<model>", to_url, to_label, sentence_en with {a}}].
# Only genuinely useful same-device links go in that file; one short sentence per page, under the facts.
CROSSLINKS_FILE = os.path.join(HERE, "points_crosslinks.json")


def load_crosslinks():
    """{"<mfr>/<model>": [entry, ...]} from points_crosslinks.json (empty if the file is missing)."""
    if not os.path.exists(CROSSLINKS_FILE):
        return {}
    with io.open(CROSSLINKS_FILE, encoding="utf-8") as f:
        out = {}
        for e in json.load(f):
            out.setdefault(e["from_path"], []).append(e)
        return out


CROSSLINKS = load_crosslinks()
# Every list on the site, indexed or not (build()'s returned paths only hold the indexable ones).
MODEL_COUNT = 0

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December")


def human_date(iso):
    y, mo, d = (int(x) for x in iso.split("-"))
    return "%d %s %d" % (d, MONTHS[mo - 1], y)

# Google Play listing with UTM tags (same scheme as build_site.play_url), so
# Play Console credits installs that start from a points-list page.
PLAY_URL = ("https://play.google.com/store/apps/details?id=com.easybacnet.app"
            "&amp;utm_source=easybacnet.com&amp;utm_medium=%s&amp;utm_campaign=points")

# abbreviation -> (full object type name, BACnet object type number)
OBJECT_TYPES = {
    "AI": ("Analog Input", 0), "AO": ("Analog Output", 1), "AV": ("Analog Value", 2),
    "BI": ("Binary Input", 3), "BO": ("Binary Output", 4), "BV": ("Binary Value", 5),
    "CAL": ("Calendar", 6), "DEV": ("Device", 8), "FILE": ("File", 10),
    "LO": ("Loop", 12), "MI": ("Multi-state Input", 13), "MO": ("Multi-state Output", 14),
    "NC": ("Notification Class", 15), "SCH": ("Schedule", 17), "MV": ("Multi-state Value", 19),
    "TL": ("Trend Log", 20), "ACC": ("Accumulator", 23), "CSV": ("CharacterString Value", 40),
    "DTV": ("DateTime Value", 44), "IV": ("Integer Value", 45),
    "LAV": ("Large Analog Value", 46), "OSV": ("OctetString Value", 47),
    "PIV": ("Positive Integer Value", 48), "Other": ("Other", None),
}
TYPE_ORDER = list(OBJECT_TYPES)

# Common unit spellings -> BACnet engineering-units enumeration (matches the
# app's Names.kt table). Used for the EDE unit-code column; unknown -> blank.
_UNIT_CODES = {
    "°f": 64, "deg f": 64, "degf": 64, "f": 64, "degrees fahrenheit": 64, "degrees-fahrenheit": 64,
    "°c": 62, "deg c": 62, "degc": 62, "c": 62, "degrees celsius": 62, "degrees-celsius": 62,
    "k": 63, "%": 98, "percent": 98, "% rh": 29, "%rh": 29, "percent-relative-humidity": 29,
    "psi": 56, "psig": 56, "pa": 53, "kpa": 54, "bar": 55, "in wc": 58, "inwc": 58,
    "in. w.c.": 58, "in h2o": 58, "inh2o": 58, "in of water": 58, "inches-of-water": 58,
    "cfm": 84, "gpm": 89, "l/s": 87, "l/min": 88, "m3/s": 85, "kw": 48, "w": 47,
    "kwh": 19, "wh": 18, "btu/h": 50, "btu/hr": 50, "btuh": 50, "mbh": None, "tons": 52,
    "v": 5, "volts": 5, "a": 3, "amps": 3, "amperes": 3, "ma": 2, "hz": 27, "rpm": 104,
    "hp": 51, "hours": 71, "hrs": 71, "hr": 71, "h": 71, "minutes": 72, "min": 72,
    "seconds": 73, "sec": 73, "s": 73, "days": 70, "ppm": 96, "ppb": 97,
    "fpm": 77, "ft/min": 77, "m/s": 74, "ohms": 4, "kva": 9, "va": 8, "kvar": 12,
    "pf": 15, "power factor": 15, "lbs": 40, "lb/hr": 46, "kg": 39,
}


def unit_code(units):
    if not units:
        return ""
    c = _UNIT_CODES.get(units.strip().lower())
    return "" if c is None else str(c)


def esc(s):
    return html.escape("" if s is None else str(s), quote=True)


def jstr(s):
    return json.dumps("" if s is None else str(s), ensure_ascii=False).replace("<", "\\u003c")


def slug_ok(s):
    return bool(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", s or ""))


# ---------------------------------------------------------------------------
# Data loading + validation
# ---------------------------------------------------------------------------

def load_all():
    models = []
    for path in sorted(glob.glob(os.path.join(DATA_DIR, "*", "*.json"))):
        with io.open(path, encoding="utf-8") as f:
            d = json.load(f)
        problems = validate(d, path)
        if problems:
            print("SKIP %s:\n  - %s" % (os.path.relpath(path, HERE), "\n  - ".join(problems)))
            continue
        d["_path"] = path
        assign_row_ids(d["points"])
        models.append(d)
    return models


def load_traffic():
    """{"<mfr>/<model>": (clicks, impressions)} from points_search_traffic.csv."""
    out = {}
    if not os.path.exists(TRAFFIC_FILE):
        return out
    with io.open(TRAFFIC_FILE, encoding="utf-8") as f:
        for row in csv.DictReader(line for line in f if not line.startswith("#")):
            out[row["page"]] = (int(row["clicks"] or 0), int(row["impressions"] or 0))
    return out


def indexable(m, traffic):
    """INDEX RULE: see TRAFFIC_FILE above."""
    if m["manufacturer_slug"] + "/" + m["model_slug"] in INDEX_FORCE:
        return True
    clicks, impressions = traffic.get(m["manufacturer_slug"] + "/" + m["model_slug"], (0, 0))
    if clicks >= INDEX_MIN_CLICKS or impressions >= INDEX_MIN_IMPRESSIONS:
        return True
    high_confidence = (not m.get("access_inferred") and not is_unofficial(m)
                       and len(m["points"]) >= INDEX_MIN_POINTS)
    return high_confidence and impressions >= 1


def guide_of(m):
    """The validated field quick reference, or None. Drops refs that aren't in the list."""
    path = os.path.join(GUIDE_DIR, m["manufacturer_slug"], m["model_slug"] + ".json")
    if not os.path.exists(path):
        return None
    with io.open(path, encoding="utf-8") as f:
        g = json.load(f)
    index = {}
    for pt in m["points"]:
        index.setdefault((pt["type"].upper(), pt.get("instance")), pt)
    jobs = []
    for job in g.get("jobs") or []:
        pts = []
        for ref in job.get("points") or []:
            key = parse_ref(ref.get("ref"))
            pt = index.get(key) if key else None
            if pt is None:
                print("  WARN guide %s %s: %r not in list" % (m["manufacturer"], m["model"], ref.get("ref")))
                continue
            pts.append((pt, (ref.get("use") or "").strip()))
        if pts and (job.get("job") or "").strip():
            jobs.append(((job.get("job") or "").strip(), (job.get("how") or "").strip(), pts))
    def strs(k):
        return [x.strip() for x in g.get(k) or [] if isinstance(x, str) and x.strip()]
    steps, startup, field = strs("checklist"), strs("startup"), strs("field_notes")
    sources = [s for s in g.get("sources") or [] if isinstance(s, dict) and s.get("url") and s.get("title")]
    if not (jobs or steps or startup or field):
        return None
    return {"jobs": jobs, "checklist": steps, "startup": startup, "field_notes": field,
            "sources": sources, "alarm_set": g.get("alarm_set")}


def doc_cite(s):
    """'Title (doc no.), pp. x-y' with the title linked to the PDF."""
    return '<a href="%s" rel="nofollow noopener" target="_blank">%s</a>%s%s' % (
        esc(s["url"]), esc(s["title"]),
        (" (%s)" % esc(s["doc_number"])) if s.get("doc_number") else "",
        (", pages %s" % esc(s["pages"])) if s.get("pages") else "")


def guide_html(m):
    g = guide_of(m)
    a = ALARMS_BY_MODEL.get(m["manufacturer_slug"] + "/" + m["model_slug"])
    if not g:
        return alarm_callout(m, a)
    out = ['<section class="integ" id="quick-reference"><h2>Field quick reference: %s</h2>' % esc(full_name(m)),
           '<p class="count">The points you need for each job, picked from the full list below.</p>'
           if g["jobs"] else
           '<p class="count">Start-up and integration notes from %s&rsquo;s own manuals.</p>' % esc(m["manufacturer"])]
    out.append(alarm_callout(m, a))
    for job, how, pts in g["jobs"]:
        rows = "".join(
            '<tr><td class="t"><a href="#%s">%s %s</a></td><td class="n">%s</td><td>%s</td>'
            '<td><span class="acc %s">%s</span></td></tr>' % (
                row_id(pt), esc(pt["type"]), "" if pt.get("instance") is None else pt["instance"],
                esc(pt["name"]), esc(use), pt["access"], access_label(pt["access"]))
            for pt, use in pts)
        # each job is a collapsible group: open on wide screens, closed on phones (FILTER_JS)
        out.append('<details class="cgrp job" open><summary><h3>%s <small class="count">%d</small></h3></summary>'
                   '%s<div class="tablewrap"><table class="pts min"><thead><tr>'
                   '<th scope="col">Object</th><th scope="col">Name</th><th scope="col">Use</th>'
                   '<th scope="col">Access</th></tr></thead><tbody>%s</tbody></table></div></details>'
                   % (esc(job), len(pts), ('<p>%s</p>' % esc(how)) if how else "", rows))
    if g["checklist"]:
        out.append('<h3>Commissioning checklist</h3><ol class="notes">%s</ol>'
                   % "".join("<li>%s</li>" % esc(x) for x in g["checklist"]))
    if g["startup"]:
        out.append('<h3 id="startup">Unit start-up sequence</h3><p class="count">The order %s&rsquo;s start-up '
                   'instructions follow, in short. Use the manual itself for the full procedure, safety steps '
                   'and values.</p><ol class="notes">%s</ol>'
                   % (esc(m["manufacturer"]), "".join("<li>%s</li>" % esc(x) for x in g["startup"])))
    if g["field_notes"]:
        out.append('<h3 id="field-notes">Field notes for integrators</h3><ul class="notes">%s</ul>'
                   % "".join("<li>%s</li>" % esc(x) for x in g["field_notes"]))
    if g["sources"]:
        out.append('<p class="updated">From: %s. Wording is ours; check the current document before you rely on it.</p>'
                   % "; ".join(doc_cite(s) for s in g["sources"]))
    out.append("</section>")
    return "\n".join(out)


def alarm_count(a):
    return sum(len(gr["codes"]) for gr in a["groups"])


def alarm_callout(m, a):
    if not a:
        return ""
    return ('<div class="callout"><p><strong>Alarm codes:</strong> the <a href="/%s">%s</a> page lists all %d '
            'codes from %s&rsquo;s manual with what the unit does, how each one resets and what to check.</p></div>'
            % (alarm_path(a), esc(a["title"]), alarm_count(a), esc(m["manufacturer"])))


# ---------------------------------------------------------------------------
# Alarm / error-code pages
# ---------------------------------------------------------------------------

def alarm_path(a):
    return "%s/%s/%s.html" % (ROOT, a["_mfr"], a["slug"])


def load_alarms(models):
    """Alarm sets from ALARM_DIR, refs checked against the lists. Fills ALARMS_BY_MODEL and returns
    {mfr_slug: [sets]}."""
    by_key = {m["manufacturer_slug"] + "/" + m["model_slug"]: m for m in models}
    ALARMS_BY_MODEL.clear()
    out = {}
    for path in sorted(glob.glob(os.path.join(ALARM_DIR, "*", "*.json"))):
        mfr = os.path.basename(os.path.dirname(path))
        with io.open(path, encoding="utf-8") as f:
            a = json.load(f)
        slug = os.path.basename(path)[:-5]
        groups = [gr for gr in a.get("groups") or [] if gr.get("name") and gr.get("codes")]
        if a.get("slug") != slug or not slug.endswith("-alarm-codes") or not slug_ok(slug) or not groups \
                or not a.get("title") or not isinstance(a.get("source"), dict) or not a["source"].get("url"):
            print("SKIP alarm set %s: needs slug = file name (ending -alarm-codes), title, source.url and codes"
                  % os.path.relpath(path, HERE))
            continue
        models_of = [by_key[mfr + "/" + s] for s in a.get("applies_to") or [] if mfr + "/" + s in by_key]
        if not models_of:
            print("SKIP alarm set %s: applies_to matches no list" % slug)
            continue
        pts = []
        for bp in a.get("bacnet_points") or []:
            mm = by_key.get(mfr + "/" + (bp.get("model") or ""))
            key = parse_ref(bp.get("ref"))
            pt = next((p for p in mm["points"] if key and (p["type"].upper(), p.get("instance")) == key), None) if mm else None
            if pt is None:
                print("  WARN alarm set %s: %r %r not in that list" % (slug, bp.get("model"), bp.get("ref")))
                continue
            pts.append((mm, pt, (bp.get("use") or "").strip()))
        a.update({"_mfr": mfr, "_path": path, "_models": models_of, "_points": pts, "groups": groups})
        for mm in models_of:
            ALARMS_BY_MODEL.setdefault(mm["manufacturer_slug"] + "/" + mm["model_slug"], a)
        out.setdefault(mfr, []).append(a)
    # A guide's alarm_set wins over applies_to order when a model is listed in two sets.
    sets = {(a["_mfr"], a["slug"]): a for v in out.values() for a in v}
    for m in models:
        g = guide_of(m)
        if g and g.get("alarm_set") and (m["manufacturer_slug"], g["alarm_set"]) in sets:
            ALARMS_BY_MODEL[m["manufacturer_slug"] + "/" + m["model_slug"]] = sets[(m["manufacturer_slug"], g["alarm_set"])]
    return out


def alarm_page(a):
    relpath = alarm_path(a)
    url = clean(relpath)
    mfr = a["_models"][0]["manufacturer"]
    mfr_href = "/" + mfr_path(a["_mfr"])
    n = alarm_count(a)
    crumbs = [("Home", "/index.html"), ("BACnet points lists", "/" + hub_path()),
              (mfr, mfr_href), ("Alarm codes", None)]
    title = "%s (%d codes) | Easy BACnet" % (a["title"], n)
    if len(title) > 62:
        title = "%s (%d codes)" % (a["title"], n)
    if len(title) > 62:
        title = a["title"]
    first = [c for gr in a["groups"] for c in gr["codes"]][:3]
    desc = ("All %d %s with what the unit does, how each resets and what to check%s." % (
        n, a["title"].replace(mfr + " ", "", 1) if a["title"].startswith(mfr + " ") else a["title"],
        (", e.g. " + ", ".join(str(c["code"]) for c in first)) if first else ""))
    if len(desc) > 160:
        desc = "All %d %s, with what the unit does, how each resets and what to check." % (n, a["title"])
    src = a["source"]
    h1 = ('<p class="eyebrow">%s &middot; alarm and error codes</p><h1><span class="mfr">%s</span> %s</h1>'
          '<p class="updated">Updated %s</p>' % (
              esc(a.get("controller") or "Controller"), esc(mfr),
              esc(a["title"][len(mfr) + 1:] if a["title"].startswith(mfr + " ") else a["title"]),
              human_date(a.get("_modified") or UPDATED)))
    facts = [("Manufacturer", '<a href="%s">%s</a>' % (mfr_href, esc(mfr))),
             ("Controller", esc(a.get("controller") or "")),
             ("Codes", "%d in %d groups" % (n, len(a["groups"]))),
             ("Points lists", ", ".join('<a href="/%s">%s</a>' % (model_path(m), esc(m["model"])) for m in a["_models"])),
             ("Source", doc_cite(src))]
    facts_html = '<dl class="facts">%s</dl>' % "".join(
        "<div><dt>%s</dt><dd>%s</dd></div>" % (k, v) for k, v in facts if v)
    reading = [x for x in a.get("reading") or [] if isinstance(x, str) and x.strip()]
    reading_html = ('<h2 id="reading">Reading and resetting alarms</h2><ul class="notes">%s</ul>'
                    % "".join("<li>%s</li>" % esc(x) for x in reading)) if reading else ""
    pts_html = ""
    if a["_points"]:
        pts_html = ('<h2 id="bacnet">Alarm points over BACnet</h2><p class="count">Objects from our points lists that '
                    'carry alarm state, codes or resets. Instance numbers link to the full list.</p>'
                    '<div class="tablewrap"><table class="pts min"><thead><tr><th scope="col">List</th>'
                    '<th scope="col">Object</th><th scope="col">Name</th><th scope="col">Use</th></tr></thead><tbody>%s'
                    '</tbody></table></div>' % "".join(
                        '<tr><td>%s</td><td class="t"><a href="/%s#%s">%s %s</a></td><td class="n">%s</td><td>%s</td></tr>' % (
                            esc(m["model"]), model_path(m), row_id(pt), esc(pt["type"]),
                            "" if pt.get("instance") is None else pt["instance"], esc(pt["name"]), esc(use))
                        for m, pt, use in a["_points"]))
    has = {f: any((c.get(f) or "").strip() for gr in a["groups"] for c in gr["codes"]) for f in ("action", "reset", "causes")}
    heads = [("Code", True), ("Alarm", True), ("What the unit does", has["action"]), ("Reset", has["reset"]),
             ("Check", has["causes"])]
    thead = "".join('<th scope="col">%s</th>' % h for h, on in heads if on)
    groups_html = []
    for i, gr in enumerate(a["groups"]):
        rows = "".join(
            '<tr data-row id="code-%s"><td class="t">%s</td><td class="n">%s</td>%s%s%s</tr>' % (
                re.sub(r"[^a-z0-9]+", "-", str(c["code"]).lower()).strip("-") or str(i),
                esc(c["code"]), esc(c.get("name")),
                ('<td class="d">%s</td>' % esc(c.get("action") or "")) if has["action"] else "",
                ('<td>%s</td>' % esc(c.get("reset") or "")) if has["reset"] else "",
                ('<td class="d">%s</td>' % esc(c.get("causes") or "")) if has["causes"] else "")
            for c in gr["codes"])
        # one collapsible group per heading: open on wide screens, closed on phones (FILTER_JS)
        groups_html.append('<details class="cgrp" open><summary><h2>%s <small class="count">%d</small></h2></summary>'
                           '<div class="tablewrap"><table class="pts">'
                           '<thead><tr>%s</tr></thead><tbody>%s</tbody></table></div></details>'
                           % (esc(gr["name"]), len(gr["codes"]), thead, rows))
    notes = [x for x in a.get("notes") or [] if isinstance(x, str) and x.strip()]
    extra = [s for s in a.get("extra_sources") or [] if isinstance(s, dict) and s.get("url") and s.get("title")]
    body = """
<div class="answer"><b>Short answer</b><p>%(summary)s</p></div>
%(facts)s
%(reading)s
%(pts)s
<div class="tools"><input class="search" type="search" placeholder="Find a code or word&hellip;"
 aria-label="Filter alarm codes" data-filter="codes"><span class="count" data-count-for="codes">%(n)d of %(n)d shown</span></div>
<div id="codes">%(groups)s</div>
%(notes)s
<div class="callout"><p><strong>Reference only.</strong> Codes, conditions and resets can change with firmware and
installed options. Descriptions here are our own summaries of %(mfr)s&rsquo;s manual, not official %(mfr)s text:
check the unit&rsquo;s own documentation before you reset or bypass anything, and follow its safety steps
(<a href="/terms.html#content">terms</a>). <a href="/index.html">Easy BACnet</a> reads a unit&rsquo;s alarm points
over BACnet IP from an Android phone.</p></div>
<p class="updated">Source: %(src)s%(extra)s.</p>
""" % {"summary": esc(a.get("summary") or ""), "facts": facts_html, "reading": reading_html, "pts": pts_html,
       "n": n, "groups": "\n".join(groups_html), "mfr": esc(mfr), "src": doc_cite(src),
       "notes": ('<h2>Notes</h2><ul class="notes">%s</ul>' % "".join("<li>%s</li>" % esc(x) for x in notes)) if notes else "",
       "extra": ("; also " + "; ".join(doc_cite(s) for s in extra)) if extra else ""}
    page_ld = {"@type": "TechArticle", "@id": url, "url": url, "headline": a["title"], "name": title,
               "description": desc, "dateModified": a.get("_modified") or UPDATED,
               "isPartOf": {"@id": BASE_URL + "/#site"}, "publisher": {"@id": ORG["@id"]},
               "author": {"@id": ORG["@id"]},
               "about": [{"@type": "Thing", "name": "%s %s" % (mfr, m["model"])} for m in a["_models"]],
               "isBasedOn": {"@type": "CreativeWork", "name": src.get("title") or "", "url": src["url"]}}
    return shell(relpath, title, desc, h1, body, graph(ORG, page_ld, breadcrumb_ld(crumbs, url)), crumbs,
                 og_type="article")


def alarm_section(sets):
    if not sets:
        return ""
    return ('<h2 id="alarm-codes">Alarm and error codes</h2><p>Code lists from the controls manuals, with what each '
            'alarm does, how it resets and what to check.</p><ul class="grid">%s</ul>' % "".join(
                '<li><a class="card" href="/%s" data-row><span class="k">%s</span><h3>%s</h3><p>%s</p>'
                '<div class="meta">%d codes &middot; %d list%s</div></a></li>' % (
                    alarm_path(a), esc(a.get("controller") or "Alarm codes"), esc(a["title"]),
                    esc(", ".join(m["model"] for m in a["_models"])), alarm_count(a), len(a["_models"]),
                    "" if len(a["_models"]) == 1 else "s")
                for a in sorted(sets, key=lambda a: a["title"].lower())))


def _norm(p):
    return os.path.normcase(os.path.normpath(p))


def data_dates(folder=None):
    """{normalised data-file path: (first_commit_iso, last_commit_iso)} from git history.
    Untracked or locally modified files get today's date as their last date (they will be
    committed with the deploy). Returns {} when git isn't available, so callers fall back to
    UPDATED."""
    today = datetime.date.today().isoformat()
    folder = folder or DATA_DIR
    if not os.path.isdir(folder):
        return {}

    def git(*args):
        return subprocess.run(("git",) + args, cwd=folder, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=120, check=True).stdout
    try:
        top = git("rev-parse", "--show-toplevel").strip()
        log = git("log", "--format=%cs", "--name-only", "--", ".")
        status = git("status", "--porcelain", "--untracked-files=all", "--", ".")
    except Exception as e:  # no git, not a repo, timeout...
        print("points library: git dates unavailable (%s); using %s" % (e.__class__.__name__, UPDATED))
        return {}
    out, day = {}, None
    for line in log.splitlines():   # newest commit first
        line = line.strip()
        if not line:
            continue
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", line):
            day = line
            continue
        p = _norm(os.path.join(top, line))
        out[p] = (day, out[p][1]) if p in out else (day, day)
    for line in status.splitlines():  # porcelain paths are relative to the repo root
        rel = line[3:].split(" -> ")[-1].strip().strip('"')
        if rel:
            p = _norm(os.path.join(top, rel))
            out[p] = (out[p][0] if p in out else today, today)
    return out


def assign_dates(models):
    """Set m['_modified'] (never before the UPDATED template floor) and m['_published']."""
    dates = data_dates()
    dates.update(data_dates(GUIDE_DIR))
    dates.update(data_dates(ALARM_DIR))
    for m in models:
        first, last = dates.get(_norm(m["_path"]), (None, None))
        gpath = os.path.join(GUIDE_DIR, m["manufacturer_slug"], m["model_slug"] + ".json")
        glast = dates.get(_norm(gpath), (None, None))[1] if os.path.exists(gpath) else None
        m["_modified"] = max(UPDATED, last or UPDATED, glast or UPDATED)
        m["_published"] = first
    return dates


def newest(models):
    return max((m.get("_modified") or UPDATED) for m in models) if models else UPDATED


def validate(d, path):
    p = []
    for k in ("manufacturer", "manufacturer_slug", "model", "model_slug", "source", "points"):
        if not d.get(k):
            p.append("missing " + k)
    if p:
        return p
    folder = os.path.basename(os.path.dirname(path))
    stem = os.path.splitext(os.path.basename(path))[0]
    if d["manufacturer_slug"] != folder or not slug_ok(folder):
        p.append("manufacturer_slug %r doesn't match folder %r" % (d["manufacturer_slug"], folder))
    if d["model_slug"] != stem or not slug_ok(stem):
        p.append("model_slug %r doesn't match file %r" % (d["model_slug"], stem))
    if not str(d["source"].get("url", "")).startswith("http"):
        p.append("source.url missing")
    for i, pt in enumerate(d["points"]):
        if pt.get("type") not in OBJECT_TYPES:
            pt["type"] = "Other"
        if not pt.get("name"):
            p.append("point %d has no name" % i)
            break
        inst = pt.get("instance")
        if inst is not None and not isinstance(inst, int):
            try:
                pt["instance"] = int(str(inst).strip())
            except ValueError:
                p.append("point %d instance %r not an integer" % (i, inst))
                break
        if pt.get("access") not in ("R", "W", "C"):
            pt["access"] = "R"
        for k in ("description", "units", "states"):
            pt[k] = (pt.get(k) or "").strip()
    return p


def by_manufacturer(models):
    groups = {}
    for m in models:
        groups.setdefault(m["manufacturer_slug"], []).append(m)
    for v in groups.values():
        v.sort(key=lambda m: m["model"].lower())
    return dict(sorted(groups.items(), key=lambda kv: kv[1][0]["manufacturer"].lower()))


def type_counts(points):
    c = {}
    for pt in points:
        c[pt["type"]] = c.get(pt["type"], 0) + 1
    return [(t, c[t]) for t in TYPE_ORDER if t in c]


def writable_count(points):
    return sum(1 for pt in points if pt["access"] in ("W", "C"))


# ---------------------------------------------------------------------------
# URLs
# ---------------------------------------------------------------------------

def hub_path():
    return ROOT + "/index.html"


def mfr_path(mslug):
    return "%s/%s/index.html" % (ROOT, mslug)


def model_path(m, ext=".html"):
    return "%s/%s/%s%s" % (ROOT, m["manufacturer_slug"], m["model_slug"], ext)


def clean(relpath):
    """Absolute clean URL for a site-relative .html path."""
    u = re.sub(r"index\.html$", "", relpath)
    u = re.sub(r"\.html$", "", u)
    return BASE_URL + "/" + u


# ---------------------------------------------------------------------------
# Page shell
# ---------------------------------------------------------------------------

CSS = """
:root{color-scheme:dark;--bg:#14171a;--panel:#1d2227;--panel2:#191e22;--line:#2f363d;
  --fg:#f3f5f6;--mut:#9aa4ad;--accent:#ff9a1f;--ink:#0d0f11;--code:#101418;--ok:#5fd38d}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{overflow-wrap:break-word;margin:0;background:var(--bg);color:var(--fg);font-family:"Manrope",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
  font-size:16.5px;line-height:1.65;-webkit-font-smoothing:antialiased}
.wrap{max-width:1180px;margin:0 auto;padding:0 16px}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
h1,h2,h3{font-family:"Archivo",sans-serif;letter-spacing:-.01em;line-height:1.1}
h1{font-weight:900;text-transform:uppercase;font-size:clamp(1.7rem,4.6vw,2.9rem);margin:.4rem 0 .8rem}
h1 .mfr{color:var(--accent)}
h2{font-weight:800;font-size:clamp(1.2rem,2.6vw,1.55rem);margin:2.6rem 0 .9rem}
h3{font-weight:800;font-size:1.05rem;margin:0 0 .35rem}
p{margin:0 0 1rem}
strong{color:#fff}
.mono{font-family:"IBM Plex Mono",ui-monospace,monospace}
.top{border-bottom:1px solid var(--line);background:rgba(20,23,26,.9);backdrop-filter:blur(8px);position:sticky;top:0;z-index:20}
.top .wrap{display:flex;align-items:center;gap:.65rem;height:58px}
.brand{display:inline-flex;align-items:center;gap:.55rem;color:var(--fg)!important;text-decoration:none!important}
.brand img{width:28px;height:28px;border-radius:7px;display:block}
.brand b{font-family:"Archivo",sans-serif;font-weight:900;text-transform:uppercase;letter-spacing:.02em}
.top nav{margin-left:auto;display:flex;gap:1.1rem;font-family:"IBM Plex Mono",monospace;font-size:.72rem;letter-spacing:.12em;text-transform:uppercase}
.top nav a{color:var(--mut)}
.top nav a.on{color:var(--accent)}
.top nav a.getapp{background:var(--accent);color:#0d0f11;font-weight:700;padding:.3rem .65rem;border-radius:8px;text-decoration:none;white-space:nowrap}
.crumbs{font-family:"IBM Plex Mono",monospace;font-size:.74rem;letter-spacing:.06em;color:var(--mut);margin:1.6rem 0 0;padding:0;list-style:none;display:flex;flex-wrap:wrap;gap:.35rem}
.crumbs li:not(:last-child)::after{content:"/";margin-left:.35rem;color:var(--line)}
.crumbs a{color:var(--mut)}
.eyebrow{font-family:"IBM Plex Mono",monospace;font-weight:600;font-size:.72rem;letter-spacing:.2em;text-transform:uppercase;color:var(--accent);margin:1.4rem 0 0}
.lede{font-size:1.08rem;color:#e7ebee;max-width:70ch}
.updated{color:var(--mut);font-family:"IBM Plex Mono",monospace;font-size:.74rem;letter-spacing:.06em}
.unoff{position:relative;display:inline-flex;align-items:center;gap:.35rem;margin-left:.6rem;font-family:"IBM Plex Mono",monospace;font-size:.68rem;letter-spacing:.08em;text-transform:uppercase;font-weight:700;color:#ffb4a8;background:rgba(255,99,71,.12);border:1px solid rgba(255,99,71,.55);border-radius:6px;padding:.15rem .45rem;cursor:help;vertical-align:middle;white-space:nowrap}
.unoff-i{display:inline-grid;place-items:center;width:1rem;height:1rem;border-radius:50%;border:1px solid currentColor;font-size:.62rem;line-height:1}
.unoff:hover::after,.unoff:focus::after{content:attr(data-tip);position:absolute;left:0;top:calc(100% + .45rem);z-index:30;width:min(320px,calc(100vw - 3rem));white-space:normal;text-transform:none;letter-spacing:0;font-family:Manrope,system-ui,sans-serif;font-size:.86rem;font-weight:500;line-height:1.45;color:var(--fg);background:var(--panel);border:1px solid rgba(255,99,71,.55);border-radius:9px;padding:.7rem .85rem;box-shadow:0 10px 28px rgba(0,0,0,.45)}
.unoff:focus{outline:2px solid var(--accent);outline-offset:2px}
.unofftag{color:#ffb4a8}
.vnote{opacity:.75;font-weight:400}
.answer{background:var(--panel);border:1px solid var(--line);border-left:3px solid var(--accent);border-radius:12px;padding:1.1rem 1.3rem;margin:1.4rem 0;max-width:78ch}
.answer > b{display:block;font-family:"IBM Plex Mono",monospace;font-size:.7rem;letter-spacing:.18em;text-transform:uppercase;color:var(--accent);margin-bottom:.4rem}
.answer p:last-child{margin:0}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:1px;background:var(--line);border:1px solid var(--line);border-radius:12px;overflow:hidden;margin:1.4rem 0}
.facts div{background:var(--panel);padding:.85rem 1rem}
.facts dt{font-family:"IBM Plex Mono",monospace;font-size:.68rem;letter-spacing:.14em;text-transform:uppercase;color:var(--mut)}
.facts dd{margin:.2rem 0 0;font-weight:700;word-break:break-word}
.chips{display:flex;flex-wrap:wrap;gap:.45rem;margin:.6rem 0 0;padding:0;list-style:none}
.chip{font-family:"IBM Plex Mono",monospace;font-size:.76rem;border:1px solid var(--line);background:var(--panel2);border-radius:999px;padding:.25rem .7rem;color:var(--fg);cursor:pointer}
.chip b{color:var(--accent);margin-left:.3rem}
.chip[aria-pressed="true"]{border-color:var(--accent);background:rgba(255,154,31,.12)}
.dl{display:flex;flex-wrap:wrap;gap:.6rem;margin:1.2rem 0}
.btn{display:inline-flex;align-items:center;gap:.45rem;font-weight:700;font-size:.92rem;padding:.6rem 1rem;border-radius:9px;border:1px solid var(--line);background:var(--panel);color:var(--fg)!important;text-decoration:none!important}
.btn.primary{background:var(--accent);border-color:var(--accent);color:var(--ink)!important}
.btn.app{border-color:var(--accent);color:var(--accent)!important}
.btn small{font-family:"IBM Plex Mono",monospace;font-weight:500;font-size:.68rem;opacity:.75}
.tools{display:flex;flex-wrap:wrap;gap:.7rem;align-items:center;margin:1rem 0 .4rem}
.search{flex:1 1 260px;font:inherit;color:var(--fg);background:var(--code);border:1px solid var(--line);border-radius:9px;padding:.65rem .85rem}
.search:focus,select:focus{outline:2px solid var(--accent);outline-offset:1px}
select.pick{font:inherit;font-weight:700;color:var(--fg);background:var(--code);border:1px solid var(--line);border-radius:9px;padding:.7rem .85rem;min-width:min(100%,320px)}
.count{color:var(--mut);font-family:"IBM Plex Mono",monospace;font-size:.76rem}
.tablewrap{overflow-x:auto;border:1px solid var(--line);border-radius:12px;margin:.6rem 0 1rem;background:var(--panel2)}
table.pts{border-collapse:collapse;width:100%;font-size:.9rem;min-width:760px}
table.pts th,table.pts td{text-align:left;padding:.5rem .7rem;border-bottom:1px solid var(--line);vertical-align:top}
table.pts thead th{position:sticky;top:0;background:#20262c;font-family:"IBM Plex Mono",monospace;font-size:.68rem;letter-spacing:.12em;text-transform:uppercase;color:var(--accent);font-weight:600;white-space:nowrap}
table.pts td.t{font-family:"IBM Plex Mono",monospace;white-space:nowrap;color:#cfe1f2}
table.pts td.i{font-family:"IBM Plex Mono",monospace;text-align:right}
table.pts td.n{font-weight:600}
table.pts td.d,table.pts td.s{color:var(--mut)}
table.pts tr:hover td{background:rgba(255,255,255,.025)}
.acc{font-family:"IBM Plex Mono",monospace;font-size:.72rem;border-radius:5px;padding:.08rem .4rem;border:1px solid var(--line);white-space:nowrap}
.acc.C{color:var(--accent);border-color:rgba(255,154,31,.5)}
.acc.W{color:var(--ok);border-color:rgba(95,211,141,.45)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:1rem;margin:1rem 0;padding:0;list-style:none}
.card{display:block;background:var(--panel);border:1px solid var(--line);border-top:3px solid var(--accent);border-radius:12px;padding:1.05rem 1.1rem;color:var(--fg)!important;text-decoration:none!important;height:100%}
.card:hover{border-color:var(--accent)}
.card .k{font-family:"IBM Plex Mono",monospace;font-size:.7rem;letter-spacing:.12em;text-transform:uppercase;color:var(--accent)}
.card h3{margin:.35rem 0 .3rem;font-size:1.08rem}
.card p{color:var(--mut);font-size:.9rem;margin:0}
.card .meta{margin-top:.6rem;font-family:"IBM Plex Mono",monospace;font-size:.72rem;color:var(--mut)}
.notes{margin:0;padding-left:1.2rem}
.notes li{margin:.35rem 0}
.callout{background:var(--panel);border:1px solid var(--line);border-left:3px solid var(--accent);border-radius:12px;padding:1rem 1.2rem;margin:1.5rem 0;max-width:78ch}
.callout p:last-child{margin:0}
.faq details{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:.8rem 1rem;margin:.6rem 0;max-width:78ch}
.faq summary{cursor:pointer;font-weight:700}
.faq details p{margin:.6rem 0 0;color:#dfe4e8}
details.cgrp > summary{list-style:none;cursor:pointer}
details.cgrp > summary::-webkit-details-marker{display:none}
details.cgrp > summary :is(h2,h3){display:flex;align-items:baseline;gap:.5rem}
details.cgrp > summary :is(h2,h3)::after{content:"\\25BE";margin-left:auto;color:var(--accent);font-size:1rem;transition:transform .15s}
details.cgrp:not([open]) > summary :is(h2,h3)::after{transform:rotate(-90deg)}
details.job > summary h3{margin:1.6rem 0 .35rem}
@media (max-width:640px){
  details.cgrp{border-bottom:1px solid var(--line)}
  details.cgrp > summary h2{margin:0;padding:.85rem 0;min-height:44px;font-size:1.1rem}
  details.cgrp[open] > summary h2{padding-bottom:.4rem}
  details.job > summary h3{margin:0;padding:.8rem 0;min-height:44px;font-size:1.05rem}
  details.job[open] > summary h3{padding-bottom:.3rem}
}
.ibgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:1rem;margin:1.2rem 0}
.ib{background:var(--panel);border:1px solid var(--line);border-top:3px solid var(--accent);border-radius:12px;padding:1rem 1.1rem}
.ib p{margin:0;color:#dfe4e8;font-size:.95rem}
.integ h3{margin-top:1.4rem}
table.pts.min{min-width:560px}
.facets{display:flex;flex-wrap:wrap;gap:.5rem 1.2rem;align-items:center;margin:.2rem 0 .8rem}
.facets .lbl{font-family:"IBM Plex Mono",monospace;font-size:.68rem;letter-spacing:.14em;text-transform:uppercase;color:var(--mut)}
.facets .chips{margin:0}
select.mini{font:inherit;font-size:.85rem;color:var(--fg);background:var(--code);border:1px solid var(--line);border-radius:9px;padding:.45rem .6rem}
select.sortm{display:none}
table.cmp{border-collapse:collapse;width:100%;font-size:.92rem}
table.cmp th,table.cmp td{text-align:left;padding:.55rem .8rem;border-bottom:1px solid var(--line);vertical-align:middle}
table.cmp thead th{background:#20262c;font-family:"IBM Plex Mono",monospace;font-size:.68rem;letter-spacing:.12em;text-transform:uppercase;color:var(--mut);font-weight:600;white-space:nowrap}
table.cmp thead th button{all:unset;cursor:pointer;color:inherit}
table.cmp thead th button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
table.cmp thead th button::after{content:" \\2195";opacity:.35}
table.cmp thead th[aria-sort="ascending"] button,table.cmp thead th[aria-sort="descending"] button{color:var(--accent)}
table.cmp thead th[aria-sort="ascending"] button::after{content:" \\2191";opacity:1}
table.cmp thead th[aria-sort="descending"] button::after{content:" \\2193";opacity:1}
table.cmp tbody tr:nth-child(even) td{background:rgba(255,255,255,.015)}
table.cmp tbody tr:hover td{background:rgba(255,154,31,.05)}
table.cmp td.mf{font-weight:700;white-space:nowrap}
table.cmp td.md a{font-weight:700;color:var(--fg)}
table.cmp td.md a:hover{color:var(--accent)}
table.cmp td.md small{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;color:var(--mut);font-size:.8rem;line-height:1.35;margin-top:.15rem}
table.cmp td.md .doc{font-family:"IBM Plex Mono",monospace;font-size:.7rem;color:#7d8790}
.tag{display:inline-block;font-family:"IBM Plex Mono",monospace;font-size:.68rem;border:1px solid var(--line);border-radius:5px;padding:.05rem .4rem;margin:.1rem .25rem .1rem 0;color:#cfe1f2;white-space:nowrap}
table.cmp td.num{font-family:"IBM Plex Mono",monospace;text-align:right;white-space:nowrap}
table.cmp th.num{text-align:right}
.bar{display:block;height:4px;border-radius:2px;background:var(--line);margin-top:.3rem;overflow:hidden}
.bar i{display:block;height:100%;background:var(--accent)}
.bar.w i{background:var(--ok)}
table.cmp td.dls{white-space:nowrap}
table.cmp td.dls a{font-family:"IBM Plex Mono",monospace;font-size:.72rem;border:1px solid var(--line);border-radius:6px;padding:.15rem .45rem;margin-right:.3rem;color:var(--fg)}
table.cmp td.dls a:hover{border-color:var(--accent);text-decoration:none}
@media (max-width:760px){
  table.cmp thead{display:none}
  table.cmp,table.cmp tbody,table.cmp td{display:block;width:100%}
  table.cmp tr{display:grid;grid-template-columns:1fr 1fr;gap:.2rem .8rem;padding:.75rem .9rem;border-bottom:1px solid var(--line)}
  table.cmp td{border:0;padding:0;background:none!important}
  table.cmp td.mf{grid-column:1/-1;font-family:"IBM Plex Mono",monospace;font-size:.7rem;letter-spacing:.1em;text-transform:uppercase;color:var(--accent)}
  table.cmp td.md,table.cmp td.ty,table.cmp td.dls{grid-column:1/-1}
  table.cmp td.ty:empty{display:none}
  table.cmp td.num{text-align:left}
  table.cmp td.num::before{content:attr(data-l) " ";color:var(--mut)}
  table.cmp td.num .bar{display:none}
  select.sortm{display:inline-block}
}
.hn{font-family:"IBM Plex Mono",monospace;font-size:.8rem;font-weight:500;color:var(--mut);margin-left:.4rem;vertical-align:middle}
table.lst{border-collapse:collapse;width:100%;font-size:.92rem}
table.lst th,table.lst td{text-align:left;padding:.55rem .8rem;border-bottom:1px solid var(--line);vertical-align:middle}
table.lst thead th{background:#20262c;font-family:"IBM Plex Mono",monospace;font-size:.68rem;letter-spacing:.12em;text-transform:uppercase;color:var(--mut);font-weight:600;white-space:nowrap}
table.lst tbody tr:nth-child(even)>*{background:rgba(255,255,255,.015)}
table.lst tbody tr:hover>*{background:rgba(255,154,31,.05)}
table.lst tbody tr:last-child>*{border-bottom:0}
table.lst tbody th{font-weight:700;white-space:nowrap}
table.lst tbody th a{color:var(--fg)}
table.lst tbody th a:hover{color:var(--accent)}
table.lst .num{font-family:"IBM Plex Mono",monospace;text-align:right;white-space:nowrap;width:1%}
table.lst td.mk{color:var(--mut);font-size:.86rem}
table.lst td.mk span,table.lst .via{font-family:"IBM Plex Mono",monospace;font-size:.72rem;color:#7d8790}
@media (max-width:760px){
  table.lst thead{display:none}
  table.lst,table.lst tbody,table.lst tr,table.lst th,table.lst td{display:block;width:100%}
  table.lst tr{display:flex;flex-wrap:wrap;align-items:baseline;gap:.15rem .9rem;padding:.65rem .9rem;border-bottom:1px solid var(--line)}
  table.lst tbody tr:last-child{border-bottom:0}
  table.lst th,table.lst td{border:0;padding:0;background:none!important}
  table.lst tbody th{flex:1 1 auto;width:auto;white-space:normal}
  table.lst .num{width:auto;text-align:left;color:var(--mut);font-size:.78rem}
  table.lst .num::before{content:attr(data-l) " "}
  table.lst td.mk,table.lst td.ty{order:5;flex-basis:100%}
}
.hidden{display:none!important}
.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
.fbar{padding:.2rem 0 .5rem;margin:.6rem 0 0}
.frow{display:flex;gap:.55rem;align-items:center;flex-wrap:wrap}
.sbox{position:relative;flex:1 1 260px;display:flex}
.sbox .search{flex:1;padding:.55rem 2.2rem .55rem .8rem}
.sclear{position:absolute;right:.35rem;top:50%;transform:translateY(-50%);width:1.7rem;height:1.7rem;border:0;border-radius:6px;background:transparent;color:var(--mut);font-size:1.15rem;cursor:pointer}
.sclear:hover{color:var(--fg);background:var(--panel)}
.fbtn,.freset,.tog,.tgl,.seg button,.linkbtn{font:inherit;cursor:pointer}
.fbtn{display:none;align-items:center;gap:.4rem;font-family:"IBM Plex Mono",monospace;font-size:.74rem;letter-spacing:.08em;text-transform:uppercase;color:var(--fg);background:var(--panel);border:1px solid var(--line);border-radius:9px;padding:.55rem .8rem}
.fbtn b,.tog b,.seg b{font-weight:600;color:var(--accent);margin-left:.35rem}
.fbtn b{margin:0;background:var(--accent);color:var(--ink);border-radius:999px;padding:0 .4rem;font-size:.68rem}
.freset{font-family:"IBM Plex Mono",monospace;font-size:.72rem;color:var(--accent);background:none;border:1px solid rgba(255,154,31,.45);border-radius:8px;padding:.3rem .65rem}
.freset:hover{background:rgba(255,154,31,.1)}
.fpanel{display:flex;flex-wrap:wrap;gap:.45rem 1.4rem;align-items:center;margin-top:.55rem}
.fg{display:flex;align-items:center;gap:.5rem;flex-wrap:wrap}
.fl{font-family:"IBM Plex Mono",monospace;font-size:.64rem;letter-spacing:.16em;text-transform:uppercase;color:var(--mut)}
.fc{display:flex;flex-wrap:wrap;gap:.35rem;align-items:center}
.tg{display:inline-flex;align-items:center;gap:.25rem;padding:.12rem .3rem .12rem .15rem;border:1px dashed var(--line);border-radius:999px}
.tgl{font-family:"IBM Plex Mono",monospace;font-size:.66rem;color:var(--mut);background:none;border:0;padding:.15rem .35rem;border-radius:999px}
button.tgl:hover{color:var(--fg)}
.fbar .chip{padding:.18rem .55rem;font-size:.72rem}
.chip:hover,.tog:hover,.seg button:hover{border-color:#4a535c}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:9px;overflow:hidden;background:var(--panel2)}
.seg button{font-family:"IBM Plex Mono",monospace;font-size:.7rem;color:var(--mut);background:none;border:0;border-left:1px solid var(--line);padding:.32rem .6rem}
.seg button:first-child{border-left:0}
.seg button[aria-checked="true"]{background:rgba(255,154,31,.14);color:var(--fg)}
.tog{font-family:"IBM Plex Mono",monospace;font-size:.7rem;color:var(--mut);background:var(--panel2);border:1px solid var(--line);border-radius:8px;padding:.3rem .6rem}
.tog::before{content:"";display:inline-block;width:.55rem;height:.55rem;border:1px solid var(--mut);border-radius:2px;margin-right:.4rem;vertical-align:-1px}
.tog[aria-pressed="true"]{color:var(--fg);border-color:var(--accent)}
.tog[aria-pressed="true"]::before{background:var(--accent);border-color:var(--accent)}
.fbar select.mini{font-size:.78rem;padding:.3rem .5rem;max-width:12rem}
.chip:focus-visible,.tog:focus-visible,.seg button:focus-visible,.tgl:focus-visible,.fbtn:focus-visible,.freset:focus-visible,table.pts th button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
table.pts th button{all:unset;cursor:pointer;color:inherit}
table.pts th button::after{content:" \\2195";opacity:.3}
table.pts th[aria-sort="ascending"] button,table.pts th[aria-sort="descending"] button{color:#fff}
table.pts th[aria-sort="ascending"] button::after{content:" \\2191";opacity:1}
table.pts th[aria-sort="descending"] button::after{content:" \\2193";opacity:1}
table.pts th.r{text-align:right}
.minmark{display:inline-block;margin-left:.35rem;font-size:.58rem;letter-spacing:.08em;text-transform:uppercase;color:var(--ink);background:var(--accent);border-radius:4px;padding:0 .25rem;vertical-align:1px}
.idx{margin:1rem 0}
.idx summary{cursor:pointer;font-weight:700}
.idx ul{list-style:none;margin:.6rem 0 0;padding:0;columns:16rem;column-gap:1.5rem;font-size:.86rem}
.idx li{break-inside:avoid;padding:.12rem 0}
.idx code{font-family:"IBM Plex Mono",ui-monospace,monospace;color:var(--accent);margin-right:.4rem}
table.pts.compact td{padding:.28rem .6rem;font-size:.84rem}
table.pts.compact td.d,table.pts.compact td.s{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:20rem}
table.pts.compact td.n{white-space:nowrap}
table.pts.compact tr:hover td.d,table.pts.compact tr:hover td.s{white-space:normal}
/* Phones: a 7-column table squeezed to 375px gave one-word-wide cells and
   rows hundreds of pixels tall. Each point becomes a card instead; the
   sortable headings stay as a row of sort buttons above the cards. */
@media (max-width:760px){
  table.pts,table.pts.min{min-width:0}
  table.pts,table.pts tbody,table.pts thead{display:block}
  table.pts thead tr{display:flex;flex-wrap:wrap;gap:.35rem 1.1rem;padding:.65rem .9rem;border-bottom:1px solid var(--line);background:#20262c}
  table.pts thead th{border:0;padding:0;position:static;background:none}
  table.pts thead th:not(:has(button)){display:none}
  table.pts.min thead{display:none}
  table.pts tbody tr{display:grid;grid-template-columns:auto 1fr auto;align-items:baseline;gap:.2rem .7rem;padding:.7rem .9rem;border-bottom:1px solid var(--line)}
  table.pts tbody tr:last-child{border-bottom:0}
  table.pts td{display:block;border:0;padding:0;background:none!important}
  table.pts td:empty{display:none}
  table.pts td.i{text-align:left;color:#cfe1f2}
  table.pts td.n,table.pts td.d,table.pts td.u,table.pts td.s{grid-column:1/-1}
  table.pts:not(.min) td:nth-child(6){grid-column:3;grid-row:1}
  table.pts td.u::before{content:"Units: ";color:var(--mut)}
  table.pts td.s::before{content:"States: ";color:var(--mut)}
  table.pts td.s{font-size:.84rem}
  table.pts.compact td.d,table.pts.compact td.s{max-width:none}
  table.pts.min td.t{grid-column:1/3;grid-row:1}
  table.pts.min td:nth-child(4){grid-column:3;grid-row:1}
  table.pts.min td.n,table.pts.min td:nth-child(3){grid-column:1/-1}
  table.pts.min td:nth-child(3){color:var(--mut);font-size:.9rem}
}
.fnone{color:var(--mut);margin:.4rem 0 1rem}
.linkbtn{background:none;border:0;padding:0;color:var(--accent);text-decoration:underline}
@media (max-width:640px){
  .fbtn{display:inline-flex}
  .fpanel{display:none;flex-direction:column;align-items:stretch;gap:.7rem;padding:.7rem;border:1px solid var(--line);border-radius:10px;background:var(--panel2)}
  .fbar.open .fpanel{display:flex}
  .fg{align-items:flex-start;flex-direction:column;gap:.35rem}
  .count{order:3;flex-basis:100%}
  .seg{display:flex;flex-wrap:wrap;max-width:100%}
  .seg button{flex:1 1 auto;white-space:nowrap;border-top:1px solid var(--line);margin-top:-1px}
  .fbar select.mini{max-width:100%}
}
.share{background:var(--panel);border:1px solid var(--line);border-left:3px solid var(--accent);border-radius:12px;padding:1.1rem 1.3rem;margin:3rem 0 0;max-width:78ch}
.share p{margin:0}
.share b{color:#fff}
footer{border-top:1px solid var(--line);margin-top:3.5rem;padding:2rem 0 3rem;color:var(--mut);font-size:.9rem}
footer a{color:var(--mut);text-decoration:underline}
@media (max-width:640px){.top nav a:not(.getapp){display:none}body{font-size:16px}}
"""

FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">\n'
         '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
         '<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@600;800;900&family=Manrope:wght@400;500;600;700&family=IBM+Plex+Mono:wght@500;600&display=swap" rel="stylesheet">')


def shell(relpath, title, description, h1_html, body, jsonld, crumbs, og_type="website",
          robots="index, follow, max-snippet:-1, max-image-preview:large"):
    url = clean(relpath)
    crumb_html = "".join(
        '<li><a href="%s">%s</a></li>' % (esc(href), esc(name)) if href else
        '<li aria-current="page">%s</li>' % esc(name)
        for name, href in crumbs)
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s</title>
<meta name="description" content="%(desc)s">
<link rel="canonical" href="%(url)s">
<meta name="robots" content="%(robots)s">
<meta name="theme-color" content="#14171a">
<link rel="icon" type="image/svg+xml" href="/icon.svg">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<meta property="og:type" content="%(ogtype)s">
<meta property="og:site_name" content="Easy BACnet">
<meta property="og:title" content="%(title)s">
<meta property="og:description" content="%(desc)s">
<meta property="og:url" content="%(url)s">
<meta property="og:image" content="%(base)s/img/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="%(title)s">
<meta name="twitter:description" content="%(desc)s">
<meta name="twitter:image" content="%(base)s/img/og-image.png">
%(fonts)s
<style>%(css)s</style>
<script type="application/ld+json">
%(jsonld)s
</script>
</head>
<body>
<div class="top"><div class="wrap">
  <a class="brand" href="/index.html"><img src="/icon.svg" alt="" width="28" height="28"><b>Easy BACnet</b></a>
  <nav aria-label="Site"><a href="/bacnet-points-lists/index.html" class="on">Points lists</a><a href="/bacnet-instance-calculators/index.html">Calculators</a><a href="/index.html#guides">Guides</a><a href="/index.html">The app</a><a href="/view.html">Enter a code</a><a class="getapp" href="%(play_nav)s" rel="noopener">Get the app</a></nav>
</div></div>
<main class="wrap">
<ol class="crumbs" aria-label="Breadcrumb">%(crumbs)s</ol>
%(h1)s
%(body)s
<aside class="share">
  <p><b>Have a list to share?</b> Got a BACnet points list or integration notes for
  equipment that isn&rsquo;t here, or a newer version of one that is? Spotted an error or a problem?
  Send it to us at
  <a href="mailto:webmaster@easybacnet.com?subject=Points%%20list%%20to%%20share">webmaster@easybacnet.com</a>
  and we&rsquo;ll take a look.</p>
</aside>
</main>
<footer><div class="wrap">
  <p><strong>Disclaimer:</strong> everything on this site is provided as-is for reference only, with no warranty, and may
  contain errors or be out of date; point availability varies by model, firmware, options and configuration. You are responsible
  for confirming every point against the manufacturer&rsquo;s current documentation and the live device before you rely
  on it, and Easy BACnet accepts no liability for its use &mdash; see our <a href="/terms.html#content">Terms of use</a>.
  Brand names identify the equipment only; Easy BACnet is not affiliated with or endorsed by any manufacturer listed.
  Spotted an error, or want a list removed? Email <a href="mailto:webmaster@easybacnet.com">webmaster@easybacnet.com</a>.</p>
  <p><a href="/index.html">Easy BACnet</a> &middot; <a href="%(play_footer)s" rel="noopener">Get it on Google Play</a> &middot;
  <a href="/bacnet-points-lists/index.html">Points lists</a> &middot;
  <a href="/index.html#guides">Guides</a> &middot; <a href="/about.html">About</a> &middot; <a href="/terms.html">Terms of use</a> &middot; <a href="/privacy.html">Privacy policy</a></p>
</div></footer>
%(script)s
</body>
</html>
""" % {
        "title": esc(title), "desc": esc(description), "url": url, "base": BASE_URL,
        "ogtype": og_type, "robots": robots, "fonts": FONTS, "css": CSS, "jsonld": jsonld,
        "crumbs": crumb_html, "h1": h1_html, "body": body, "script": FILTER_JS,
        "play_nav": PLAY_URL % "nav", "play_footer": PLAY_URL % "footer",
    }


# One small script for every page: free-text filter + object-type chips on a
# points table, free-text filter on card grids, and the manufacturer picker.
# Pages are fully rendered without it (crawlers and no-JS readers see all rows).
FILTER_JS = """<script>
(function(){
  // Alarm-code groups start closed on phones; a link to a code (#code-a140) opens its group.
  var phone=window.matchMedia&&matchMedia('(max-width:640px)').matches;
  function opento(){var e=null;try{e=location.hash.length>1&&document.getElementById(decodeURIComponent(location.hash.slice(1)));}catch(x){}
    var d=e&&e.closest&&e.closest('details');if(d&&!d.open){d.open=true;e.scrollIntoView();}}
  if(phone)[].forEach.call(document.querySelectorAll('details.cgrp'),function(d){d.open=false;});
  opento();window.addEventListener('hashchange',opento);
  var pick=document.getElementById('mfr-pick');
  if(pick){pick.addEventListener('change',function(){if(pick.value)location.href=pick.value;});}
  document.querySelectorAll('[data-filter]').forEach(function(box){
    var scope=document.getElementById(box.getAttribute('data-filter'));if(!scope)return;
    var rows=[].slice.call(scope.querySelectorAll('[data-row]'));
    var chips=[].slice.call(document.querySelectorAll('[data-chip-for="'+scope.id+'"]'));
    var out=document.querySelector('[data-count-for="'+scope.id+'"]');
    var type='';
    function run(){
      var q=box.value.trim().toLowerCase(),n=0;
      rows.forEach(function(r){
        var ok=(!q||r.textContent.toLowerCase().indexOf(q)>=0)&&(!type||r.getAttribute('data-type')===type);
        r.classList.toggle('hidden',!ok);if(ok)n++;
      });
      if(out)out.textContent=n+' of '+rows.length+' shown';
      scope.classList.toggle('mt-filtering',!!q||!!type);
      [].forEach.call(scope.querySelectorAll('details.cgrp'),function(d){
        var hit=d.querySelector('[data-row]:not(.hidden)');d.hidden=!hit;d.open=(q||type)?!!hit:!phone;});
    }
    chips.forEach(function(c){c.addEventListener('click',function(){
      var t=c.getAttribute('data-type');type=(type===t)?'':t;
      chips.forEach(function(x){x.setAttribute('aria-pressed',x.getAttribute('data-type')===type?'true':'false');});run();});});
    box.addEventListener('input',run);
  });
  (function(){
    var T=document.getElementById('pts'),bar=document.getElementById('pts-fbar');if(!T||!bar)return;
    var tb=T.tBodies[0],rows=[].slice.call(tb.rows),ths=[].slice.call(T.tHead.rows[0].cells);
    var q=document.getElementById('pts-q'),clr=document.getElementById('pts-clear'),us=document.getElementById('pts-u');
    var out=document.getElementById('pts-count'),rst=document.getElementById('pts-reset'),none=document.getElementById('pts-none');
    var fb=document.getElementById('pts-fbtn'),nact=document.getElementById('pts-nact');
    var chips=[].slice.call(bar.querySelectorAll('[data-t]')),grps=[].slice.call(bar.querySelectorAll('[data-g]'));
    var segs=[].slice.call(bar.querySelectorAll('[data-a]')),togs=[].slice.call(bar.querySelectorAll('[data-x]'));
    var S={types:{},acc:'',unit:'*',min:false,st:false,cmp:false,sort:''};
    rows.forEach(function(r){r._t=r.textContent.toLowerCase();});
    function apply(){
      var s=q.value.trim().toLowerCase(),ty=Object.keys(S.types),n=0;
      rows.forEach(function(r){
        var a=r.getAttribute('data-acc');
        var ok=(!s||r._t.indexOf(s)>=0)&&(!ty.length||S.types[r.getAttribute('data-type')])&&
          (!S.acc||S.acc.indexOf(a)>=0)&&(S.unit==='*'||r.getAttribute('data-u')===S.unit)&&
          (!S.min||r.hasAttribute('data-min'))&&(!S.st||r.hasAttribute('data-st'));
        r.classList.toggle('hidden',!ok);if(ok)n++;
      });
      T.classList.toggle('compact',S.cmp);T.classList.toggle('mt-filtering',n<rows.length);
      out.textContent=n+' of '+rows.length+' shown';
      var act=ty.length+(S.acc?1:0)+(S.unit!=='*'?1:0)+(S.min?1:0)+(S.st?1:0);
      nact.hidden=!act;nact.textContent=act;
      rst.hidden=!(act||s||S.cmp||S.sort);clr.hidden=!s;none.hidden=n>0;
      chips.forEach(function(c){c.setAttribute('aria-pressed',S.types[c.getAttribute('data-t')]?'true':'false');});
      segs.forEach(function(b){b.setAttribute('aria-checked',b.getAttribute('data-a')===S.acc?'true':'false');});
      togs.forEach(function(b){b.setAttribute('aria-pressed',S[b.getAttribute('data-x')]?'true':'false');});
      if(us)us.value=S.unit;
      save(s);
    }
    function key(r,k){
      if(k==='t')return [+r.getAttribute('data-to'),+(r.getAttribute('data-i')||0)];
      if(k==='i')return [+(r.getAttribute('data-i')||-1),0];
      if(k==='a')return ['RWC'.indexOf(r.getAttribute('data-acc')),+r.getAttribute('data-o')];
      if(k==='u')return [r.getAttribute('data-u').toLowerCase(),+r.getAttribute('data-o')];
      return [r.cells[2].textContent.toLowerCase(),0];
    }
    function sort(){
      var p=S.sort.split(':'),k=p[0],d=p[1]==='d'?-1:1;
      ths.forEach(function(h){var b=h.querySelector('button');if(b)h.setAttribute('aria-sort',b.getAttribute('data-k')===k?(d>0?'ascending':'descending'):'none');});
      rows.slice().sort(function(x,y){
        if(!k)return x.getAttribute('data-o')-y.getAttribute('data-o');
        var a=key(x,k),b=key(y,k);
        for(var i=0;i<2;i++){if(a[i]<b[i])return -d;if(a[i]>b[i])return d;}return 0;
      }).forEach(function(r){tb.appendChild(r);});
    }
    function save(s){
      try{var u=new URL(location.href),P=u.searchParams;
        ['q','type','access','units','min','states','compact','sort'].forEach(function(x){P.delete(x);});
        if(s)P.set('q',s);var ty=Object.keys(S.types);if(ty.length)P.set('type',ty.join(','));
        if(S.acc)P.set('access',S.acc);if(S.unit!=='*')P.set('units',S.unit);
        if(S.min)P.set('min','1');if(S.st)P.set('states','1');if(S.cmp)P.set('compact','1');if(S.sort)P.set('sort',S.sort);
        history.replaceState(null,'',u.pathname+(P.toString()?'?'+P.toString():'')+u.hash);}catch(e){}
    }
    try{var P=new URLSearchParams(location.search);
      if(P.get('q'))q.value=P.get('q');
      (P.get('type')||'').split(',').forEach(function(t){if(t&&bar.querySelector('[data-t="'+t+'"]'))S.types[t]=1;});
      if(P.get('access')&&bar.querySelector('[data-a="'+P.get('access')+'"]'))S.acc=P.get('access');
      if(P.has('units')&&us){var v=P.get('units');if([].some.call(us.options,function(o){return o.value===v;}))S.unit=v;}
      S.min=P.get('min')==='1'&&!!bar.querySelector('[data-x="min"]');S.st=P.get('states')==='1'&&!!bar.querySelector('[data-x="st"]');
      S.cmp=P.get('compact')==='1';S.sort=P.get('sort')||'';
      if(S.sort)sort();}catch(e){}
    chips.forEach(function(c){c.addEventListener('click',function(){var t=c.getAttribute('data-t');
      if(S.types[t])delete S.types[t];else S.types[t]=1;apply();});});
    grps.forEach(function(g){g.addEventListener('click',function(){var ts=g.getAttribute('data-g').split(' ');
      var all=ts.every(function(t){return S.types[t];});ts.forEach(function(t){if(all)delete S.types[t];else S.types[t]=1;});apply();});});
    segs.forEach(function(b){b.addEventListener('click',function(){S.acc=b.getAttribute('data-a');apply();});});
    togs.forEach(function(b){b.addEventListener('click',function(){var x=b.getAttribute('data-x');S[x]=!S[x];apply();});});
    if(us)us.addEventListener('change',function(){S.unit=us.value;apply();});
    ths.forEach(function(h){var b=h.querySelector('button');if(!b)return;b.addEventListener('click',function(){
      var k=b.getAttribute('data-k'),p=S.sort.split(':');
      S.sort=p[0]!==k?k+':a':(p[1]==='a'?k+':d':'');sort();apply();});});
    q.addEventListener('input',apply);
    q.addEventListener('keydown',function(e){if(e.key==='Escape'){q.value='';apply();}});
    clr.addEventListener('click',function(){q.value='';apply();q.focus();});
    function reset(){q.value='';S={types:{},acc:'',unit:'*',min:false,st:false,cmp:false,sort:''};sort();apply();}
    rst.addEventListener('click',reset);
    [].forEach.call(document.querySelectorAll('[data-reset]'),function(b){b.addEventListener('click',reset);});
    fb.addEventListener('click',function(){var o=bar.classList.toggle('open');fb.setAttribute('aria-expanded',o?'true':'false');});
    document.addEventListener('keydown',function(e){
      if(e.key==='/'&&!/input|select|textarea/i.test((document.activeElement||{}).tagName||'')){e.preventDefault();q.focus();}});
    apply();
  })();
  var t=document.getElementById('cmp');if(!t)return;
  var tb=t.tBodies[0],rows=[].slice.call(tb.rows),ths=[].slice.call(t.tHead.rows[0].cells);
  var q=document.getElementById('cmp-q'),mf=document.getElementById('cmp-mf'),sm=document.getElementById('cmp-sort');
  var out=document.getElementById('cmp-count'),kchips=[].slice.call(document.querySelectorAll('[data-kind]')),kind='';
  function filt(){
    var s=q.value.trim().toLowerCase(),n=0;
    rows.forEach(function(r){
      var ok=(!s||r.textContent.toLowerCase().indexOf(s)>=0)&&(!mf.value||r.getAttribute('data-mf')===mf.value)&&
        (!kind||(' '+r.getAttribute('data-kinds')+' ').indexOf(' '+kind+' ')>=0);
      r.classList.toggle('hidden',!ok);if(ok)n++;
    });
    out.textContent=n+' of '+rows.length+' shown';t.classList.toggle('mt-filtering',n<rows.length);
  }
  function sortBy(k,dir){
    var num=k==='o'||k==='w';
    ths.forEach(function(h){if(h.getAttribute('data-k'))h.setAttribute('aria-sort',h.getAttribute('data-k')===k?dir:'none');});
    rows.sort(function(a,b){
      var x=a.getAttribute('data-'+k),y=b.getAttribute('data-'+k),c=num?(+x)-(+y):x.localeCompare(y);
      return dir==='ascending'?c:-c;
    });
    rows.forEach(function(r){tb.appendChild(r);});
    if(sm)sm.value=k+':'+dir;
  }
  ths.forEach(function(h){var b=h.querySelector('button'),k=h.getAttribute('data-k');if(!b)return;
    b.addEventListener('click',function(){var cur=h.getAttribute('aria-sort'),num=k==='o'||k==='w';
      sortBy(k,cur==='none'?(num?'descending':'ascending'):(cur==='ascending'?'descending':'ascending'));});});
  kchips.forEach(function(c){c.addEventListener('click',function(){
    var k=c.getAttribute('data-kind');kind=(kind===k)?'':k;
    kchips.forEach(function(x){x.setAttribute('aria-pressed',x.getAttribute('data-kind')===kind?'true':'false');});filt();});});
  q.addEventListener('input',filt);mf.addEventListener('change',filt);
  if(sm)sm.addEventListener('change',function(){var p=sm.value.split(':');sortBy(p[0],p[1]);});
})();
</script>"""


def graph(*nodes):
    return json.dumps({"@context": "https://schema.org", "@graph": list(nodes)},
                      ensure_ascii=False, indent=1).replace("</", "<\\/")


def breadcrumb_ld(crumbs, last_url):
    items = []
    for i, (name, href) in enumerate(crumbs, 1):
        u = clean(href.lstrip("/")) if href else last_url
        items.append({"@type": "ListItem", "position": i, "name": name, "item": u})
    return {"@type": "BreadcrumbList", "itemListElement": items}


ORG = {"@type": "Organization", "@id": BASE_URL + "/#org", "name": "Easy BACnet",
       "url": BASE_URL + "/", "logo": BASE_URL + "/logo-512.png"}


# ---------------------------------------------------------------------------
# Equipment categories (cross-manufacturer landing pages)
# ---------------------------------------------------------------------------

# (slug, plural heading, singular noun, keywords matched against equipment_type) - first match wins.
CATEGORIES = [
    ("dehumidifiers", "Dehumidifiers", "dehumidifier", ["dehumidif"]),
    ("humidifiers", "Humidifiers", "humidifier", ["humidif", "evaporative cooler", "reverse osmosis"]),
    ("cooling-towers", "Cooling towers & fluid coolers", "cooling tower", ["cooling tower", "fluid cooler"]),
    ("chillers", "Chillers", "chiller", ["chiller"]),
    ("heat-pumps", "Heat pumps", "heat pump", ["heat pump"]),
    ("vrf-split-ac", "VRF & split air conditioners", "VRF / split AC", ["vrf", "vrv", "split"]),
    ("rooftop-ahu-doas", "Rooftop units, AHUs & DOAS", "rooftop / AHU", ["rooftop", "air handl", "self-contained", "make-up air", "energy recovery", "doas"]),
    ("boilers", "Boilers & water heaters", "boiler", ["boiler", "water heater"]),
    ("drives-pumps", "VFDs & pumps", "drive / pump", ["frequency drive", "pump", "vfd"]),
    ("valves-actuators", "Valves & actuators", "valve / actuator", ["valve", "actuator"]),
    ("terminal-units", "VAV boxes & fan coils", "terminal unit", ["vav", "fan coil", "diffuser", "terminal"]),
    ("sensors-thermostats", "Thermostats, sensors & meters", "sensor / thermostat", ["thermostat", "sensor", "room", "airflow", "meter"]),
]
OTHER_CAT = ("other-equipment", "Other equipment", "equipment", [])


def category_of(m):
    et = (m.get("equipment_type") or "").lower()
    for c in CATEGORIES:
        if any(k in et for k in c[3]):
            return c
    return OTHER_CAT


def cat_path(cslug):
    return "%s/equipment/%s/index.html" % (ROOT, cslug)


def short_model(m):
    """Model name trimmed for <title>: explicit short_model, else drop parentheticals,
    ' - ' tails and a trailing 'BACnet' so titles stay near 60 characters."""
    if m.get("short_model"):
        return m["short_model"]
    if m.get("_full_title"):
        return re.sub(r"^%s\s+" % re.escape(m["manufacturer"]), "", m["model"], flags=re.I)
    s = re.sub(r"\s*\([^)]*\)", "", m["model"])
    s = re.sub(r"^%s\s+" % re.escape(m["manufacturer"]), "", s, flags=re.I)
    s = re.split(r"\s+[-\u2013]\s+", s)[0]
    s = re.sub(r"(?i)\s+bacnet(\s+(ip|module|option|gateway|controller))?$", "", s).strip()
    return s or m["model"]


def page_title(m, n):
    # short_manufacturer (optional) is used in <title> only, for long names such as
    # "Rockwell Automation (Allen-Bradley)"; everywhere else shows the full name.
    mm = "%s %s" % (m.get("short_manufacturer") or m["manufacturer"], short_model(m))
    for t in ("%s BACnet Points List (%d Objects) | Easy BACnet" % (mm, n),
              "%s BACnet Points List | Easy BACnet" % mm,
              "%s BACnet Points List" % mm):
        if len(t) <= 62:
            return t
    if m.get("_full_title"):
        return "%s BACnet Points List" % mm
    out = ""
    for w in mm.split():
        if len(out) + len(w) + 1 > 40:
            break
        out = (out + " " + w).strip()
    return "%s BACnet Points List" % out


# Unit-type filter chips on each category page: (key, label, keywords matched against
# equipment_type). A model can carry several tags; the chip row is hidden under two tags.
CAT_TAGS = {
    "rooftop-ahu-doas": [("rtu", "Rooftop unit", ["rooftop"]), ("ahu", "Air handler", ["air handl", "ahu"]),
                         ("doas", "DOAS", ["doas"]), ("mua", "Make-up air", ["make-up air"]),
                         ("erv", "Energy recovery", ["energy recovery"]), ("sc", "Self-contained", ["self-contained"])],
    "drives-pumps": [("vfd", "Drive", ["frequency drive"]), ("pump", "Pump", ["pump"]),
                     ("card", "Option card / module", ["option card", "module"])],
    "boilers": [("boiler", "Boiler", ["boiler"]), ("wh", "Water heater", ["water heater"]),
                ("cond", "Condensing", ["condensing"])],
    "sensors-thermostats": [("room", "Room / thermostat", ["thermostat", "room"]), ("duct", "Duct / outdoor", ["duct"]),
                            ("meter", "Energy meter", ["meter"]), ("air", "Airflow", ["airflow"]),
                            ("flow", "Liquid flow", ["flow sensor"])],
    "valves-actuators": [("picv", "Control valve", ["control valve"]), ("em", "Energy meter", ["energy meter"]),
                         ("vav", "VAV actuator", ["vav"])],
    "terminal-units": [("vav", "VAV", ["vav"]), ("dd", "Dual duct", ["dual duct"]), ("fcu", "Fan coil", ["fan coil"]),
                       ("diff", "Diffuser", ["diffuser"])],
    "heat-pumps": [("wshp", "Water-source", ["water-source", "water source"]),
                   ("ww", "Water-to-water", ["water-to-water"])],
    "chillers": [("ac", "Air-cooled", ["air-cooled"]), ("wc", "Water-cooled", ["water-cooled"]),
                 ("screw", "Screw", ["screw"]), ("scroll", "Scroll", ["scroll"]),
                 ("cent", "Centrifugal", ["centrifugal"]), ("hp", "Heat pump", ["heat pump"])],
    "dehumidifiers": [("pool", "Indoor pool", ["pool"]), ("grow", "Grow room", ["grow room"]),
                      ("ind", "Industrial", ["industrial"]), ("oa", "Outdoor air / DOAS", ["outdoor air", "doas"])],
    "humidifiers": [("steam", "Steam", ["steam"]), ("evap", "Evaporative", ["evaporative"]),
                    ("hp", "High-pressure", ["high-pressure", "atomizing"]), ("hyb", "Hybrid", ["hybrid"]),
                    ("gw", "BACnet gateway", ["gateway"]), ("ro", "Water treatment", ["reverse osmosis"])],
    "vrf-split-ac": [("vrf", "VRF / VRV", ["vrf", "vrv"]), ("split", "Split AC", ["split"]),
                     ("gw", "Gateway / interface", ["gateway", "interface"]),
                     ("cc", "Central controller", ["central controller"])],
    "cooling-towers": [("ct", "Cooling tower", ["cooling tower"]), ("fc", "Fluid cooler", ["fluid cooler"])],
}


def tags_of(m, tags):
    et = (m.get("equipment_type") or "").lower()
    return [t for t in tags if any(k in et for k in t[2])]


def cat_row(m, tags, maxo, show_type=False):
    pts = m["points"]
    n, w = len(pts), writable_count(pts)
    mt = tags_of(m, tags)
    doc = m["source"].get("doc_number")
    return ('<tr data-mf="%(mf)s" data-md="%(md)s" data-o="%(n)d" data-w="%(w)d" data-kinds="%(kinds)s">'
            '<td class="mf">%(mf)s</td>'
            '<td class="md"><a href="/%(href)s">%(mfa)s%(md)s</a><small>%(ap)s%(doc)s</small>%(al)s</td>'
            '%(ty)s'
            '<td class="num" data-l="Objects">%(n)d<span class="bar" aria-hidden="true"><i style="width:%(po).0f%%"></i></span></td>'
            '<td class="num" data-l="Writable">%(w)d<span class="bar w" aria-hidden="true"><i style="width:%(pw).0f%%"></i></span></td>'
            '<td class="dls"><a href="/%(csv)s" aria-label="%(fn)s CSV">CSV</a>'
            '<a href="/%(ede)s" aria-label="%(fn)s EDE">EDE</a></td></tr>') % {
        "mf": esc(m["manufacturer"]), "md": esc(m["model"]), "fn": esc(full_name(m)), "n": n, "w": w,
        "mfa": "" if m["model"].lower().startswith(m["manufacturer"].lower()) else
               '<span class="sr-only">%s </span>' % esc(m["manufacturer"]),
        "kinds": category_of(m)[0] if show_type else " ".join(t[0] for t in mt), "href": model_path(m), "ap": esc(m.get("applies_to") or ""),
        "doc": ((' <span class="doc">&middot; %s</span>' % esc(doc)) if doc else "")
               + (' <span class="unofftag">&middot; unofficial source</span>' if is_unofficial(m) else ""),
        "al": ('<span class="sr-only"> Also known as: %s</span>' % esc(", ".join(m["aliases"])))
              if m.get("aliases") else "",
        "ty": ('<td class="ty">%s</td>' % "".join('<span class="tag">%s</span>' % esc(t[1]) for t in mt)) if tags else
              ('<td class="ty"><span class="tag">%s</span></td>' % esc(category_of(m)[1])) if show_type else "",
        "po": 100.0 * n / maxo, "pw": 100.0 * w / maxo,
        "csv": model_path(m, ".csv"), "ede": model_path(m, "-ede.csv")}


def cat_page(cat, models, all_cats):
    cslug, heading, noun, _ = cat
    models = sorted(models, key=lambda m: (m["manufacturer"].lower(), m["model"].lower()))
    tags = CAT_TAGS.get(cslug, [])
    relpath = cat_path(cslug)
    url = clean(relpath)
    crumbs = [("Home", "/index.html"), ("BACnet points lists", "/" + hub_path()), (heading, None)]
    mfrs = sorted({m["manufacturer"] for m in models})
    maxo = max(len(m["points"]) for m in models) or 1
    chip_counts = [(t, sum(1 for m in models if t in tags_of(m, tags))) for t in tags]
    chip_counts = [tc for tc in chip_counts if tc[1]]
    if not chip_counts:
        tags = []
    title = "%s BACnet Points Lists | Easy BACnet" % heading.replace(" & ", " and ")
    if len(title) > 62:
        title = "%s BACnet Points Lists" % heading
    desc = ("Free BACnet points lists for %d %s models from %s: object types, instances, units, "
            "minimum BMS points and CSV/EDE downloads." % (
                len(models), noun, ", ".join(mfrs[:4]) + (" and more" if len(mfrs) > 4 else "")))
    if len(desc) > 160:
        desc = ("Free BACnet points lists for %d %s models: object types, instances, units, minimum BMS "
                "points and CSV/EDE downloads." % (len(models), noun))
    h1 = ('<p class="eyebrow">Equipment type</p><h1><span class="mfr">%s</span> BACnet points lists</h1>'
          '<p class="updated">Updated %s</p>' % (esc(heading), human_date(newest(models))))
    body = """
<p class="lede">%(n)d %(heading_l)s BACnet points lists from %(nm)d manufacturer%(nms)s &mdash; %(mfrs)s. Each one has the
full object table, the minimum points an integrator needs, enable and heartbeat notes, and CSV/EDE downloads.
Click a column heading to sort.</p>
<div class="tools"><input class="search" id="cmp-q" type="search" placeholder="Search model, part number or alias&hellip;"
 aria-label="Filter models">
<select class="mini" id="cmp-mf" aria-label="Manufacturer"><option value="">All manufacturers (%(nm)d)</option>%(opts)s</select>
<select class="mini sortm" id="cmp-sort" aria-label="Sort by"><option value="mf:ascending">Sort: manufacturer</option>
<option value="md:ascending">Sort: model</option><option value="o:descending">Sort: most objects</option>
<option value="w:descending">Sort: most writable</option></select>
<span class="count" id="cmp-count" aria-live="polite">%(n)d of %(n)d shown</span></div>
%(chips)s<div class="tablewrap"><table class="cmp" id="cmp"><thead><tr>
<th scope="col" data-k="mf" aria-sort="ascending"><button type="button">Manufacturer</button></th>
<th scope="col" data-k="md" aria-sort="none"><button type="button">Model</button></th>
%(tyh)s
<th scope="col" class="num" data-k="o" aria-sort="none"><button type="button">Objects</button></th>
<th scope="col" class="num" data-k="w" aria-sort="none"><button type="button">Writable</button></th>
<th scope="col">Download</th></tr></thead>
<tbody>%(rows)s</tbody></table></div>
""" % {"n": len(models), "heading_l": esc(heading[0].lower() + heading[1:]), "nm": len(mfrs),
       "nms": "" if len(mfrs) == 1 else "s", "mfrs": esc(", ".join(mfrs)),
       "opts": "".join('<option>%s</option>' % esc(x) for x in mfrs),
       "chips": ('<div class="facets"><span class="lbl">Unit type</span><ul class="chips">%s</ul></div>\n'
                 % "".join('<li><button class="chip" type="button" data-kind="%s" aria-pressed="false">%s<b>%d</b>'
                           '</button></li>' % (t[0], esc(t[1]), c) for t, c in chip_counts)) if len(chip_counts) > 1 else "",
       "tyh": '<th scope="col">Type</th>' if tags else "",
       "rows": "".join(cat_row(m, tags, maxo) for m in models)}
    item_list = {"@type": "ItemList", "itemListElement": [
        {"@type": "ListItem", "position": i, "url": clean(model_path(m)), "name": model_title(m)}
        for i, m in enumerate(models, 1)]}
    page_ld = {"@type": "CollectionPage", "@id": url, "url": url, "name": title, "description": desc,
               "dateModified": newest(models), "isPartOf": {"@id": BASE_URL + "/#site"}, "mainEntity": item_list,
               "publisher": {"@id": ORG["@id"]}}
    return shell(relpath, title, desc, h1, body, graph(ORG, page_ld, breadcrumb_ld(crumbs, url)), crumbs)


def cat_item(cat, models):
    mf = sorted({m["manufacturer"] for m in models}, key=str.lower)
    return ('<tr><th scope="row"><a href="/%s">%s</a></th><td class="mk">%s</td><td class="num" data-l="Models">%d</td></tr>'
            % (cat_path(cat[0]), esc(cat[1]),
               esc(", ".join(mf[:6])) + (" <span>+%d more</span>" % (len(mf) - 6) if len(mf) > 6 else ""),
               len(models)))


def group_by_category(models):
    order = list(CATEGORIES) + [OTHER_CAT]
    buckets = {c[0]: [] for c in order}
    for m in models:
        buckets[category_of(m)[0]].append(m)
    return [(c, sorted(buckets[c[0]], key=lambda m: (m["manufacturer"].lower(), m["model"].lower())))
            for c in order if buckets[c[0]]]


# ---------------------------------------------------------------------------
# Model page
# ---------------------------------------------------------------------------

def access_label(a):
    return {"R": "Read", "W": "Write", "C": "Command"}[a]


def model_rest(m):
    """Model name without a leading brand that repeats the manufacturer ("Condair RS" -> "RS")."""
    mf, md = m["manufacturer"], m["model"]
    return md[len(mf) + 1:] if md.lower().startswith(mf.lower() + " ") else md


def full_name(m):
    """Manufacturer + model without doubling the brand ("Condair Condair RS" -> "Condair RS")."""
    return "%s %s" % (m["manufacturer"], model_rest(m))


def model_title(m):
    return "%s BACnet Points List" % full_name(m)


def model_desc(m):
    n = len(m["points"])
    w = writable_count(m["points"])
    eq = m.get("equipment_type") or "equipment"
    mm = "%s %s" % (m["manufacturer"], short_model(m))
    integ = bool(m.get("integration"))
    ex = example_point(m)
    ex = "%s %s = %s" % (ex["type"], ex["instance"], ex["name"]) if ex else ""
    for s in (
        "%s BACnet points list: %d objects by ID and name (e.g. %s), %d writable, free CSV/EDE."
        % (mm, n, ex, w) if ex else None,
        "%s BACnet points list: %d objects by ID and name, e.g. %s." % (mm, n, ex) if ex else None,
        "%s BACnet points list: %d objects (%d writable), minimum BMS points, enable and heartbeat notes, "
        "plus free CSV and EDE downloads." % (mm, n, w) if integ else None,
        "%s BACnet points list: %d objects (%d writable) with minimum BMS points and free CSV/EDE "
        "downloads." % (mm, n, w) if integ else None,
        "%s BACnet points list: %d objects (%d writable) for the %s. Object type, instance, name, units "
        "and access, plus free CSV and EDE downloads." % (mm, n, w, eq.lower()),
    ):
        if s and len(s) <= 160:
            return s
    return s[:157].rsplit(" ", 1)[0] + "..."


def source_line(m):
    s = m["source"]
    bits = [esc(s.get("title") or "Manufacturer documentation")]
    if s.get("doc_number"):
        bits.append(esc(s["doc_number"]))
    if s.get("revision_date"):
        bits.append("rev. " + esc(s["revision_date"]))
    return " &middot; ".join(bits)


def versions_html(m):
    """Optional m["versions"]: other revisions of this list's source document.
    Each entry: title, doc_number, revision_date, url (null when not posted online), changes (own words)."""
    vs = [v for v in m.get("versions") or [] if v.get("title") and v.get("changes")]
    if not vs:
        return ""
    items = []
    for v in vs:
        bits = [esc(v["title"])]
        if v.get("doc_number"):
            bits.append(esc(v["doc_number"]))
        if v.get("revision_date"):
            bits.append("rev. " + esc(v["revision_date"]))
        head = " &middot; ".join(bits)
        if v.get("url"):
            head = '<a href="%s" rel="nofollow noopener" target="_blank">%s</a>' % (esc(v["url"]), head)
        else:
            head += ' <span class="vnote">(not posted online by %s as far as we know)</span>' % esc(m["manufacturer"])
        items.append("<li><b>%s</b><br>%s</li>" % (head, esc(v["changes"])))
    return ('<h2 id="versions">Other versions of this document</h2>'
            '<p>%s has published this %s BACnet list in more than one version. The table on this page follows '
            '<a href="%s" rel="nofollow noopener" target="_blank">%s</a>. Other versions we know of:</p>'
            '<ul class="notes">%s</ul>'
            '<p class="count">Check which version matches the firmware or program on your unit before mapping points.</p>'
            % (esc(m["manufacturer"]), esc(m["model"]), esc(m["source"]["url"]), source_line(m), "".join(items)))


def is_unofficial(m):
    """source.unofficial = true: the maker doesn't host the doc; we used a third-party copy
    (distributor, rep or manual site). source.host names that site."""
    return bool(m["source"].get("unofficial"))


def unofficial_host(m):
    return m["source"].get("host") or "a third-party website"


def unofficial_tip(m):
    return ("%s doesn't publish this document on its own website. This list was re-typed from a "
            "copy hosted by %s, so it may be an older revision. Check it against the live unit "
            "before you rely on it." % (m["manufacturer"], unofficial_host(m)))


def unofficial_badge(m):
    tip = esc(unofficial_tip(m))
    return ('<span class="unoff" tabindex="0" role="note" aria-label="Unofficial source. %s" data-tip="%s">'
            'Unofficial source<span class="unoff-i" aria-hidden="true">?</span></span>' % (tip, tip))


def row_id(pt):
    return pt.get("_rid") or "obj-%s-%s" % (pt["type"].lower(), "" if pt.get("instance") is None else pt["instance"])


def assign_row_ids(points):
    used = set()
    for pt in points:
        base = "obj-%s-%s" % (pt["type"].lower(), "" if pt.get("instance") is None else pt["instance"])
        rid, n = base, 2
        while rid in used:
            rid, n = "%s-%d" % (base, n), n + 1
        used.add(rid)
        pt["_rid"] = rid


def parse_ref(ref):
    m = re.fullmatch(r"\s*([A-Za-z]+)[\s:_-]*(\d+)\s*", ref or "")
    return (m.group(1).upper(), int(m.group(2))) if m else None


def integration_of(m):
    """The validated integration block, or None. Drops minimum_points whose ref isn't in the list."""
    it = m.get("integration")
    if not isinstance(it, dict):
        return None
    index = {}
    for pt in m["points"]:
        index.setdefault((pt["type"].upper(), pt.get("instance")), pt)
    mins = []
    for mp in it.get("minimum_points") or []:
        key = parse_ref(mp.get("ref"))
        pt = index.get(key) if key else None
        if pt is None:
            print("  WARN %s %s: minimum point %r not in list" % (m["manufacturer"], m["model"], mp.get("ref")))
            continue
        mins.append((pt, (mp.get("why") or "").strip()))
    clean_it = {
        "summary": (it.get("summary") or "").strip(),
        "minimum_points": mins,
        "enable": (it.get("enable") or "").strip() or None,
        "heartbeat": (it.get("heartbeat") or "").strip() or None,
        "remote_sensors": (it.get("remote_sensors") or "").strip() or None,
        "setup": [x.strip() for x in it.get("setup") or [] if x and x.strip()],
        "gotchas": [x.strip() for x in it.get("gotchas") or [] if x and x.strip()],
    }
    if not (clean_it["summary"] or mins or clean_it["enable"] or clean_it["heartbeat"]):
        return None
    return clean_it


def integration_html(m):
    it = integration_of(m)
    if not it:
        return ""
    out = ['<section class="integ" id="bms-integration"><h2>BMS integration notes: %s</h2>' % esc(full_name(m))]
    if it["summary"]:
        out.append('<div class="answer"><b>Integration in brief</b><p>%s</p></div>' % esc(it["summary"]))
    if it["minimum_points"]:
        rows = "".join(
            '<tr><td class="t"><a href="#%s">%s %s</a></td><td class="n">%s</td><td>%s</td>'
            '<td><span class="acc %s">%s</span></td></tr>' % (
                row_id(pt), esc(pt["type"]), "" if pt.get("instance") is None else pt["instance"],
                esc(pt["name"]), esc(why), pt["access"], access_label(pt["access"]))
            for pt, why in it["minimum_points"])
        out.append('<h3>Minimum points to map</h3><p class="count">The short list most integrators start with &mdash; '
                   'enough to run the unit from a BMS. Map more as the job needs.</p>'
                   '<div class="tablewrap"><table class="pts min"><thead><tr><th scope="col">Object</th>'
                   '<th scope="col">Name</th><th scope="col">Why</th><th scope="col">Access</th></tr></thead>'
                   '<tbody>%s</tbody></table></div>' % rows)
    blocks = [("Enable &amp; remote start", it["enable"]),
              ("Heartbeat &amp; communication loss", it["heartbeat"]),
              ("Sensors &amp; values from the BMS", it["remote_sensors"])]
    cards = "".join('<div class="ib"><h3>%s</h3><p>%s</p></div>' % (h, esc(t)) for h, t in blocks if t)
    if cards:
        out.append('<div class="ibgrid">%s</div>' % cards)
    if it["setup"]:
        out.append('<h3>Network setup</h3><ul class="notes">%s</ul>' % "".join("<li>%s</li>" % esc(x) for x in it["setup"]))
    if it["gotchas"]:
        out.append('<h3>Watch out for</h3><ul class="notes">%s</ul>' % "".join("<li>%s</li>" % esc(x) for x in it["gotchas"]))
    out.append("</section>")
    return "\n".join(out)


def min_point_ids(m):
    """ids of the point dicts named in the minimum list (by identity, so duplicate instances stay distinct)."""
    it = integration_of(m)
    return {id(pt) for pt, _ in it["minimum_points"]} if it else set()


def points_table(m, tid="pts"):
    rows = []
    mins = min_point_ids(m)
    for k, pt in enumerate(m["points"]):
        full = OBJECT_TYPES[pt["type"]][0]
        inst = "" if pt.get("instance") is None else str(pt["instance"])
        rows.append(
            '<tr data-row data-type="%s" data-to="%d" data-o="%d" data-i="%s" data-acc="%s" data-u="%s"%s%s id="%s">'
            '<td class="t"><abbr title="%s">%s</abbr>%s</td><td class="i">%s</td>'
            '<td class="n">%s</td><td class="d">%s</td><td class="u">%s</td>'
            '<td><span class="acc %s">%s</span></td><td class="s">%s</td></tr>'
            % (esc(pt["type"]), TYPE_ORDER.index(pt["type"]), k, inst, pt["access"], esc(pt["units"]),
               ' data-min="1"' if id(pt) in mins else "", ' data-st="1"' if pt["states"] else "",
               row_id(pt), esc(full), esc(pt["type"]),
               '<span class="minmark" title="In the minimum points list">min</span>' if id(pt) in mins else "",
               inst, esc(pt["name"]), esc(pt["description"]), esc(pt["units"]), pt["access"],
               access_label(pt["access"]), esc(pt["states"])))
    head = "".join(
        '<th scope="col"%s><button type="button" data-k="%s">%s</button></th>' % (cls, k, label)
        if k else '<th scope="col">%s</th>' % label
        for k, label, cls in (("t", "Type", ""), ("i", "Instance", ' class="r"'), ("n", "Object name", ""),
                              ("", "Description", ""), ("u", "Units", ""), ("a", "Access", ""), ("", "States", "")))
    return ('<div class="tablewrap"><table class="pts" id="%s">'
            '<caption class="sr-only">%s</caption>'
            '<thead><tr>%s</tr></thead><tbody>\n%s\n</tbody></table></div>'
            % (tid, esc(model_title(m)), head, "\n".join(rows)))


def example_point(m):
    """One point to quote as an ID example: the first minimum point, else the first point with an instance."""
    it = integration_of(m)
    for pt in ([p for p, _ in it["minimum_points"]] if it else []) + m["points"]:
        if pt.get("instance") is not None and pt["name"] and pt["type"] not in ("DEV", "Other"):
            return pt
    return None


def id_index(m):
    """Every point as a compact ID ("AI15068") next to its name. Techs search the raw ID they
    read off a BMS screen; this puts the ID and its meaning side by side for search snippets."""
    items = ['<li><a href="#%s"><code>%s%s</code></a>%s</li>' % (row_id(pt), esc(pt["type"]), pt["instance"],
                                                               esc(pt["name"]))
             for pt in m["points"] if pt.get("instance") is not None and pt["type"] not in ("DEV", "Other")]
    if not items:
        return ""
    return ('<details class="idx" id="object-ids"><summary>Object ID lookup: %s %s point IDs by name</summary>'
            '<ul>%s</ul></details>' % (esc(m["manufacturer"]), esc(short_model(m)), "".join(items)))


TYPE_GROUPS = (("Analog", ("AI", "AO", "AV")), ("Binary", ("BI", "BO", "BV")), ("Multi-state", ("MI", "MO", "MV")))


def filter_bar(m):
    """Compact filter toolbar for the full points table (wired up by FILTER_JS)."""
    pts = m["points"]
    n = len(pts)
    tc = dict(type_counts(pts))
    groups, used = [], set()
    for label, ts in TYPE_GROUPS:
        present = [t for t in ts if t in tc]
        if present:
            groups.append((label, present))
            used.update(present)
    other = [t for t, _ in type_counts(pts) if t not in used]
    if other:
        groups.append(("Other", other))

    def chip(t):
        return ('<button type="button" class="chip" data-t="%s" aria-pressed="false" title="%s">%s<b>%d</b></button>'
                % (t, esc(OBJECT_TYPES[t][0]), t, tc[t]))

    type_html = "".join(
        '<span class="tg">%s%s</span>' % (
            ('<button type="button" class="tgl" data-g="%s" title="Toggle all %s types">%s</button>'
             % (" ".join(ts), label.lower(), label)) if len(ts) > 1 else '<span class="tgl">%s</span>' % label,
            "".join(chip(t) for t in ts))
        for label, ts in groups)
    out = ['<div class="fg"><span class="fl">Type</span><div class="fc">%s</div></div>' % type_html]

    acc = {a: sum(1 for p in pts if p["access"] == a) for a in ("R", "W", "C")}
    if sum(1 for v in acc.values() if v) > 1:
        segs = [("", "All", n), ("R", "Read-only", acc["R"])]
        if acc["W"] and acc["C"]:
            segs.append(("WC", "Writable", acc["W"] + acc["C"]))
        if acc["W"]:
            segs.append(("W", "Write", acc["W"]))
        if acc["C"]:
            segs.append(("C", "Command", acc["C"]))
        out.append('<div class="fg"><span class="fl">Access</span><div class="seg" role="radiogroup" aria-label="Access">%s'
                   '</div></div>' % "".join(
                       '<button type="button" role="radio" data-a="%s" aria-checked="%s">%s<b>%d</b></button>'
                       % (k, "true" if not k else "false", label, c) for k, label, c in segs))

    units = {}
    for p in pts:
        units[p["units"]] = units.get(p["units"], 0) + 1
    if len([u for u in units if u]) > 1:
        opts = ['<option value="*">Any units</option>']
        if units.get(""):
            opts.append('<option value="">No units (%d)</option>' % units[""])
        opts += ['<option value="%s">%s (%d)</option>' % (esc(u), esc(u), c)
                 for u, c in sorted(units.items(), key=lambda x: (-x[1], x[0].lower())) if u]
        out.append('<div class="fg"><label class="fl" for="pts-u">Units</label>'
                   '<select class="mini" id="pts-u">%s</select></div>' % "".join(opts))

    toggles = []
    nmin = len(min_point_ids(m))
    if nmin:
        toggles.append(('min', "Minimum points", nmin))
    nst = sum(1 for p in pts if p["states"])
    if 0 < nst < n:
        toggles.append(('st', "Has states", nst))
    toggles.append(('cmp', "Compact rows", None))
    out.append('<div class="fg"><span class="fl">Show</span><div class="fc">%s</div></div>' % "".join(
        '<button type="button" class="tog" data-x="%s" aria-pressed="false">%s%s</button>'
        % (k, label, "" if c is None else "<b>%d</b>" % c) for k, label, c in toggles))

    return ('<div class="fbar" id="pts-fbar">'
            '<div class="frow"><div class="sbox"><input class="search" id="pts-q" type="search" autocomplete="off"'
            ' placeholder="Search name, description, units, states&hellip;  ( / )" aria-label="Search points">'
            '<button type="button" class="sclear" id="pts-clear" aria-label="Clear search" hidden>&times;</button></div>'
            '<button type="button" class="fbtn" id="pts-fbtn" aria-expanded="false" aria-controls="pts-panel">'
            'Filters<b id="pts-nact" hidden></b></button>'
            '<span class="count" id="pts-count" aria-live="polite">%d of %d shown</span>'
            '<button type="button" class="freset" id="pts-reset" hidden>Reset</button></div>'
            '<div class="fpanel" id="pts-panel">%s</div></div>' % (n, n, "".join(out)))


def model_faq(m):
    n = len(m["points"])
    w = writable_count(m["points"])
    tc = ", ".join("%d %s" % (c, OBJECT_TYPES[t][0].lower() + ("s" if c != 1 else ""))
                   for t, c in type_counts(m["points"]))
    s = m["source"]
    qa = [
        ("How many BACnet points does the %s have?" % full_name(m),
         "This list has %d BACnet objects: %s. The exact set on a given unit depends on its "
         "firmware, installed options and configuration." % (n, tc)),
        ("Which %s BACnet points are writable?" % full_name(m),
         (("%d of the %d objects accept a write. Points marked Command have a priority array: a write "
           "holds until it is released, so release it back to automatic when you are done." % (w, n))
          if w else "None of the listed objects are marked writable in the source documentation.")
         + (" The source has no read/write column, so this is inferred from object type."
            if m.get("access_inferred") else "")),
        ("Where is the official %s BACnet documentation?" % full_name(m),
         ("%s does not publish it on its own website. This list comes from %s%s%s, a copy hosted by %s "
          "at %s. Ask %s or its representative for the current revision." % (
             m["manufacturer"], s.get("title") or "the manufacturer's BACnet documentation",
             (" (" + s["doc_number"] + ")") if s.get("doc_number") else "",
             (", revision " + s["revision_date"]) if s.get("revision_date") else "",
             unofficial_host(m), s["url"], m["manufacturer"]))
         if is_unofficial(m) else
         "The source is %s%s%s, published free by %s at %s." % (
             s.get("title") or "the manufacturer's BACnet documentation",
             (" (" + s["doc_number"] + ")") if s.get("doc_number") else "",
             (", revision " + s["revision_date"]) if s.get("revision_date") else "",
             m["manufacturer"], s["url"])),
    ] + integration_faq(m) + [
        ("How do I check these points on the real %s?" % m["model"],
         "Scan the network with a BACnet IP browser such as Easy BACnet, open the device and compare "
         "its object list with this table. Anything missing is usually an option that isn't installed "
         "or a point that is disabled in the controller's configuration."),
    ]
    return qa


def integration_faq(m):
    it = integration_of(m)
    if not it:
        return []
    mm = full_name(m)
    qa = []
    if it["minimum_points"]:
        qa.append(("What are the minimum BACnet points to integrate the %s?" % mm,
                   "Start with " + "; ".join(
                       "%s %s %s (%s)" % (pt["type"], "" if pt.get("instance") is None else pt["instance"],
                                         pt["name"], why.rstrip(".")) if why else
                       "%s %s %s" % (pt["type"], pt.get("instance"), pt["name"])
                       for pt, why in it["minimum_points"]) + "."))
    if it["enable"]:
        qa.append(("How do I enable BMS control of the %s?" % mm, it["enable"]))
    if it["heartbeat"]:
        qa.append(("Does the %s need a BACnet heartbeat or have a communication timeout?" % mm, it["heartbeat"]))
    if it["remote_sensors"]:
        qa.append(("Can the BMS supply sensor values to the %s?" % mm, it["remote_sensors"]))
    return qa


def calc_callout(m):
    """Link a points list to the instance calculator(s) that use it."""
    calcs = CALC_LINKS.get(m["manufacturer_slug"] + "/" + m["model_slug"]) or []
    if not calcs:
        return ""
    return ('<div class="callout"><p><strong>Instance calculator.</strong> This list prints one unit; the other '
            'units follow a formula. %s</p></div>' % " ".join(
                '<a class="btn primary" href="%s">%s instance calculator &rarr;</a>' % (esc(u), esc(lab))
                for u, lab in calcs))


def crosslink_html(m):
    """One plain sentence linking to the same device on a sister site. Entries for one page that
    share a sentence are joined into it ("... 403 and 603 on MbusLibrary.") instead of repeating it."""
    groups = []
    for e in CROSSLINKS.get(m["manufacturer_slug"] + "/" + m["model_slug"]) or []:
        for g in groups:
            if g[0] == e["sentence_en"]:
                g[1].append(e)
                break
        else:
            groups.append((e["sentence_en"], [e]))
    out = []
    for sentence, es in groups:
        links = ['<a href="%s">%s</a>' % (esc(e["to_url"]), esc(e["to_label"])) for e in es]
        a = links[0] if len(links) == 1 else ", ".join(links[:-1]) + " and " + links[-1]
        if len(links) > 1:
            sentence = sentence.replace(" register map on ", " register maps on ").replace(" points list on ", " points lists on ")
        out.append(esc(sentence).replace("{a}", a))
    return '\n<p class="also">%s</p>' % " ".join(out) if out else ""


def model_page(m, siblings):
    relpath = model_path(m)
    url = clean(relpath)
    pts = m["points"]
    n, w = len(pts), writable_count(pts)
    mfr_href = "/" + mfr_path(m["manufacturer_slug"])
    crumbs = [("Home", "/index.html"), ("BACnet points lists", "/" + hub_path()),
              (m["manufacturer"], mfr_href), (m["model"], None)]
    title = page_title(m, n)
    desc = model_desc(m)
    s = m["source"]
    faq = model_faq(m)

    aliases = [a for a in (m.get("aliases") or []) if a and a != m["model"]]
    facts = [
        ("Manufacturer", '<a href="%s">%s</a>' % (mfr_href, esc(m["manufacturer"]))),
        ("Model", esc(m["model"])),
        ("Equipment", esc(m.get("equipment_type") or "")),
        ("BACnet objects", "%d (%d writable)" % (n, w)),
        ("Transport", esc(", ".join(m.get("bacnet_transport") or [])) or "&mdash;"),
        ("Firmware", esc(m.get("firmware") or "Not stated")),
    ]
    if m.get("default_device_instance") not in (None, ""):
        facts.append(("Default device instance", esc(m["default_device_instance"])))
    if aliases:
        facts.append(("Also known as", esc(", ".join(aliases))))
    alarms = ALARMS_BY_MODEL.get(m["manufacturer_slug"] + "/" + m["model_slug"])
    if alarms:
        facts.append(("Alarm codes", '<a href="/%s">%s</a> (%d)' % (alarm_path(alarms), esc(alarms["title"]),
                                                                   alarm_count(alarms))))
    if m.get("covers_brands"):
        # Every covered brand has a page at mfr_path(brand_slug(b)): its own manufacturer page,
        # or a gateway-only brand page written by build().
        facts.append(("Brands covered", ", ".join(
            '<a href="/%s">%s</a>' % (mfr_path(brand_slug(b)), esc(b)) for b in m["covers_brands"])))
    cat = category_of(m)
    facts.insert(3, ("Equipment type", '<a href="/%s">%s</a>' % (cat_path(cat[0]), esc(cat[1]))))
    facts.append(("Source document", '<a href="%s" rel="nofollow noopener" target="_blank">%s</a>%s'
                  % (esc(s["url"]), source_line(m),
                     (' <span class="unofftag">(unofficial copy, hosted by %s)</span>'
                      % esc(unofficial_host(m))) if is_unofficial(m) else "")))
    if m.get("versions"):
        facts.append(("Other versions", '<a href="#versions">%d more &darr;</a>' % len(m["versions"])))
    facts_html = '<dl class="facts">%s</dl>' % "".join(
        "<div><dt>%s</dt><dd>%s</dd></div>" % (k, v) for k, v in facts)

    notes = m.get("notes") or []
    notes_html = ""
    if notes:
        notes_html = "<h2>Integration notes</h2><ul class=\"notes\">%s</ul>" % "".join(
            "<li>%s</li>" % esc(x) for x in notes)

    sib = [x for x in siblings if x is not m]
    sib_html = ""
    if sib:
        sib_html = ('<h2>More %s BACnet points lists</h2><ul class="grid">%s</ul>'
                    % (esc(m["manufacturer"]), "".join(card(x) for x in sib)))

    faq_html = '<h2>Questions about the %s</h2><div class="faq">%s</div>' % (
        esc(full_name(m)),
        "".join("<details%s><summary>%s</summary><p>%s</p></details>"
                % (" open" if i == 0 else "", esc(q), esc(a)) for i, (q, a) in enumerate(faq)))

    h1 = ('<p class="eyebrow">%s &middot; BACnet points list</p>'
          '<h1><span class="mfr">%s</span> %s BACnet points list</h1>'
          '<p class="updated">Updated %s%s</p>' % (
              esc(m.get("equipment_type") or "Equipment"), esc(m["manufacturer"]), esc(model_rest(m)),
              human_date(m.get("_modified") or UPDATED),
              unofficial_badge(m) if is_unofficial(m) else ""))

    base = "/" + model_path(m, "")
    body = """
<div class="answer"><b>Short answer</b><p>%(summary)s</p>
<p>This page lists <strong>%(n)d BACnet objects</strong> for the %(full)s &mdash; %(w)d of them
writable &mdash; with each object&rsquo;s type, instance number, name, engineering units and access.
%(srcsent)s</p></div>
%(facts)s%(also)s%(calc)s
<div class="dl">
  <a class="btn primary" href="%(base)s.csv" rel="nofollow" download>Download CSV <small>%(n)d rows</small></a>
  <a class="btn" href="%(base)s-ede.csv" rel="nofollow" download>Download EDE <small>B.I.G.-EU</small></a>
  <a class="btn" href="%(base)s.json" rel="nofollow">JSON</a>
  <a class="btn" href="%(src)s" rel="nofollow noopener" target="_blank">%(srcbtn)s &#8599;</a>
  <a class="btn" href="/bacnet-points-list-compare.html?list=%(rel)s">Compare with your scan</a>
  <a class="btn app" href="%(play_pdf)s" rel="noopener" target="_blank">Download Easy BACnet Mobile App <small>Google Play</small></a>
</div>
%(picker)s%(devremote)s<p class="count">Reference only, provided as-is: verify against %(mfr)s&rsquo;s current documentation and the live
device before use. Not official %(mfr)s information. <a href="/terms.html#content">Terms of use</a>.</p>
%(versions)s%(guide)s%(errata)s%(integ)s
<h2 id="points">%(full)s BACnet objects</h2>
<p class="count">Type: <abbr title="Analog Input">AI</abbr>, AO, AV, BI, BO, BV, MI/MO/MV (multi-state) &middot;
Access: <span class="acc">Read</span> read-only, <span class="acc W">Write</span> writable,
<span class="acc C">Command</span> writable with a priority array.</p>
%(inferred)s%(fbar)s
%(table)s
<p class="fnone" id="pts-none" hidden>No points match these filters. <button type="button" class="linkbtn" data-reset>Clear filters</button></p>
%(ids)s
%(notes)s%(carsib)s
<div class="callout"><p><strong>Check it against the live device.</strong> A points list tells you what the
controller <em>can</em> expose; the unit in front of you may differ by firmware or installed options. This list is
provided as-is for reference only and may contain mistakes &mdash; confirming it before you write,
map or commission anything is up to you (<a href="/terms.html#content">terms</a>).
<a href="/index.html">Easy BACnet</a> scans a network for BACnet IP devices from an Android phone, reads every
object on the %(model)s and exports what it actually has to Excel &mdash; free. It can also
turn those points into a custom remote, or a control panel that covers several units. New to BACnet?
Start with <a href="/guides/what-is-a-bacnet-points-list.html">what a BACnet points list is</a> and
<a href="/guides/bacnet-object-types-explained.html">what the object types mean</a>.</p></div>
%(faq)s
%(sib)s
<p class="updated">Source: <a href="%(src)s" rel="nofollow noopener" target="_blank">%(srcline)s</a>.
Object names, instances and units are reproduced as published; descriptions are our own.</p>
""" % {
        "summary": esc(m.get("summary") or ""), "n": n, "w": w,
        "mfr": esc(m["manufacturer"]), "model": esc(m["model"]), "full": esc(full_name(m)), "facts": facts_html,
        "srcsent": ("It is re-typed from a copy of %s&rsquo;s documentation hosted by %s, not by %s "
                    "itself, so treat it as unofficial." % (
                        esc(m["manufacturer"]), esc(unofficial_host(m)), esc(m["manufacturer"]))
                    if is_unofficial(m) else
                    "It is re-typed from %s&rsquo;s own free documentation, linked below." % esc(m["manufacturer"])),
        "srcbtn": "Source PDF (unofficial copy)" if is_unofficial(m) else "Manufacturer PDF",
        "calc": calc_callout(m), "also": crosslink_html(m), "rel": esc(m["manufacturer_slug"] + "/" + m["model_slug"]),
        "devremote": (device_remotes.button_html(m, m["_remote"]) if m.get("_remote") else ""),
        "base": base, "src": esc(s["url"]), "play_pdf": PLAY_URL % "pdf", "fbar": filter_bar(m), "table": points_table(m),
        "notes": notes_html, "faq": faq_html, "integ": integration_html(m), "versions": versions_html(m), "guide": guide_html(m), "ids": id_index(m),
        "inferred": ('<p class="count"><strong>Note:</strong> the source document has no read/write column, so access '
                     'here is inferred from the object type (inputs read-only, values writable). Confirm on the live '
                     'controller before writing.</p>') if m.get("access_inferred") else "", "sib": sib_html, "srcline": source_line(m),
        "picker": carrier_insights.picker_callout(m) if carrier_insights.is_carrier(m) else "",
        "errata": carrier_insights.errata_html(m), "carsib": carrier_insights.siblings_html(m),
    }

    keywords = [model_title(m), "%s BACnet objects" % full_name(m),
                "%s BACnet" % m["manufacturer"]] + ["%s BACnet points list" % a for a in aliases]
    dataset = {
        "@type": "Dataset", "@id": url + "#dataset", "name": model_title(m),
        "description": (m.get("summary") or "") + " " + desc,
        "url": url, "keywords": keywords, "isAccessibleForFree": True,
        "creator": {"@id": ORG["@id"]}, "publisher": {"@id": ORG["@id"]},
        "dateModified": m.get("_modified") or UPDATED,
        "isBasedOn": {"@type": "CreativeWork", "name": s.get("title") or "", "url": s["url"],
                      "author": {"@type": "Organization", "name": m["manufacturer"]}},
        # The equipment the list describes. Not "Product": nothing is sold on these pages.
        "about": {"@type": "Thing", "name": full_name(m),
                  "description": "%s %s" % (m["manufacturer"], m.get("equipment_type") or "equipment")},
        "variableMeasured": ["Object type", "Object instance", "Object name", "Engineering units",
                             "Access (read / write / command)", "State text"],
        "distribution": [
            {"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": BASE_URL + base + ".csv"},
            {"@type": "DataDownload", "encodingFormat": "text/csv", "name": "EDE (B.I.G.-EU)",
             "contentUrl": BASE_URL + base + "-ede.csv"},
            {"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": BASE_URL + base + ".json"},
        ],
        "includedInDataCatalog": {"@id": clean(hub_path()) + "#catalog"},
    }
    faq_ld = {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}
    if m.get("_published"):
        dataset["datePublished"] = m["_published"]
    page_ld = {"@type": "WebPage", "@id": url, "url": url, "name": title, "description": desc,
               "dateModified": m.get("_modified") or UPDATED, "isPartOf": {"@id": BASE_URL + "/#site"},
               "mainEntity": {"@id": url + "#dataset"}, "publisher": {"@id": ORG["@id"]}}
    jsonld = graph(ORG, page_ld, dataset, faq_ld, breadcrumb_ld(crumbs, url))
    return shell(relpath, title, desc, h1, body, jsonld, crumbs, og_type="article",
                 robots=("index, follow, max-snippet:-1, max-image-preview:large" if m.get("_index", True)
                         else "noindex, follow"))


def card(m):
    pts = m["points"]
    return ('<li><a class="card" href="/%s" data-row><span class="k">%s</span>'
            '<h3>%s %s</h3><p>%s</p><div class="meta">%d objects &middot; %d writable%s%s</div>%s</a></li>'
            % (model_path(m), esc(m.get("equipment_type") or ""), esc(m["manufacturer"]), esc(model_rest(m)),
               esc(m.get("applies_to") or ""), len(pts), writable_count(pts),
               (" &middot; " + esc(m["source"]["doc_number"])) if m["source"].get("doc_number") else "",
               ' &middot; <span class="unofftag">unofficial source</span>' if is_unofficial(m) else "",
               ('<span class="sr-only"> Also known as: %s</span>' % esc(", ".join(m["aliases"])))
               if m.get("aliases") else ""))


# ---------------------------------------------------------------------------
# Manufacturer page
# ---------------------------------------------------------------------------

def mfr_page(mslug, models, all_groups, gws=(), index=True, alarm_sets=()):
    name = models[0]["manufacturer"]
    relpath = mfr_path(mslug)
    url = clean(relpath)
    crumbs = [("Home", "/index.html"), ("BACnet points lists", "/" + hub_path()), (name, None)]
    total = sum(len(m["points"]) for m in models)
    kinds = sorted({m.get("equipment_type") or "" for m in models} - {""})
    title = "%s BACnet Points Lists (%d Model%s) | Easy BACnet" % (name, len(models), "" if len(models) == 1 else "s")
    if len(title) > 62:
        title = "%s BACnet Points Lists | Easy BACnet" % name
    if len(title) > 62:
        title = "%s BACnet Points Lists" % name
    desc = ("Free %s BACnet points lists for %d models%s: object types, instances, names, units and "
            "access, with CSV and EDE downloads." % (
                name, len(models), (" including " + ", ".join(m["model"] for m in models[:3])) if models else ""))
    if len(desc) > 160:
        desc = "Free %s BACnet points lists for %d models: object types, instances, names, units and access, with CSV and EDE downloads." % (name, len(models))
    h1 = ('<p class="eyebrow">Manufacturer</p><h1><span class="mfr">%s</span> BACnet points lists</h1>'
          '<p class="updated">Updated %s</p>' % (esc(name), human_date(newest(models))))
    body = """
<p class="lede">Every %(name)s BACnet points list we have: %(nm)d models, %(total)s BACnet objects in all.
Pick a model to see its full object table with types, instance numbers, units and read/write access,
and download it as CSV or EDE.</p>
<div class="answer"><b>What&rsquo;s here</b><p>%(kinds)s. Each list is re-typed from %(name)s&rsquo;s own free
documentation and links back to the original PDF.</p></div>
%(picker)s<div class="tools"><input class="search" type="search" placeholder="Filter %(name)s models&hellip;"
 aria-label="Filter models" data-filter="models"><span class="count" data-count-for="models">%(nm)d of %(nm)d shown</span></div>
<ul class="grid" id="models">%(cards)s</ul>%(alarms)s
%(gws)s
""" % {"name": esc(name), "nm": len(models), "total": "{:,}".format(total), "alarms": alarm_section(alarm_sets), "picker": carrier_insights.picker_callout() if mslug == carrier_insights.MFR else "",
       "gws": gateway_section(name, [g for g in gws if g["manufacturer_slug"] != mslug]),
       "kinds": esc("Covers " + ", ".join(k.lower() for k in kinds)) if kinds else "BACnet equipment",
       "cards": "".join(card(m) for m in models)}
    item_list = {"@type": "ItemList", "itemListElement": [
        {"@type": "ListItem", "position": i, "url": clean(model_path(m)), "name": model_title(m)}
        for i, m in enumerate(models, 1)]}
    page_ld = {"@type": "CollectionPage", "@id": url, "url": url, "name": title, "description": desc,
               "dateModified": newest(models), "isPartOf": {"@id": BASE_URL + "/#site"},
               "about": {"@type": "Brand", "name": name}, "mainEntity": item_list,
               "publisher": {"@id": ORG["@id"]}}
    return shell(relpath, title, desc, h1, body, graph(ORG, page_ld, breadcrumb_ld(crumbs, url)), crumbs,
                 robots=HUB_ROBOTS[index])


def mfr_rows(groups, gw_only):
    """Manufacturer table: name, equipment types covered, model count, total objects. Gateway-only
    brands (no list of their own, only third-party gateway lists) sort in with a 'via gateway' note."""
    rows = []
    for sl, g in groups.items():
        cats = sorted({category_of(m)[1] for m in g})
        rows.append((g[0]["manufacturer"], sl, "".join('<span class="tag">%s</span>' % esc(c) for c in cats),
                     str(len(g)), "{:,}".format(sum(len(m["points"]) for m in g))))
    for sl, (b, gws) in gw_only.items():
        rows.append((b, sl, '<span class="via">via %s</span>' % esc(" / ".join(sorted({m["manufacturer"] for m in gws}))),
                     "&ndash;", "&ndash;"))
    return "".join('<tr><th scope="row"><a href="/%s">%s</a></th><td class="ty">%s</td>'
                   '<td class="num" data-l="Models">%s</td><td class="num" data-l="Objects">%s</td></tr>'
                   % (mfr_path(sl), esc(n), ty, nm, ob) for n, sl, ty, nm, ob in sorted(rows, key=lambda r: r[0].lower()))


# ---------------------------------------------------------------------------
# Brands covered by third-party gateways (Intesis, CoolAutomation...)
# ---------------------------------------------------------------------------

def brand_slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def brand_map(models):
    """{brand_slug: (brand name, [gateway models])} from each model's covers_brands."""
    out = {}
    for m in models:
        for b in m.get("covers_brands") or []:
            out.setdefault(brand_slug(b), (b, []))[1].append(m)
    for _, ms in out.values():
        ms.sort(key=lambda m: (m["manufacturer"].lower(), m["model"].lower()))
    return dict(sorted(out.items(), key=lambda kv: kv[1][0].lower()))


def gateway_section(brand, gws):
    if not gws:
        return ""
    return ('<h2>Third-party BACnet gateways for %s</h2>'
            '<p>%s equipment can also be brought onto BACnet through a protocol gateway. These lists show the '
            'objects each gateway exposes for %s units.</p><ul class="grid">%s</ul>'
            % (esc(brand), esc(brand), esc(brand), "".join(card(m) for m in gws)))


def brand_page(bslug, brand, gws, groups, brands, index=True):
    relpath = mfr_path(bslug)
    url = clean(relpath)
    crumbs = [("Home", "/index.html"), ("BACnet points lists", "/" + hub_path()), (brand, None)]
    makers = sorted({m["manufacturer"] for m in gws})
    title = "%s BACnet Points Lists (via Gateways) | Easy BACnet" % brand
    if len(title) > 62:
        title = "%s BACnet Points Lists | Easy BACnet" % brand
    desc = ("%s BACnet points lists: the BACnet objects exposed for %s air conditioners by %s gateways, with "
            "minimum BMS points and CSV/EDE downloads." % (brand, brand, " and ".join(makers)))
    if len(desc) > 160:
        desc = ("%s BACnet points lists through gateways: objects, minimum BMS points and CSV/EDE downloads."
                % brand)
    h1 = ('<p class="eyebrow">Brand &middot; via BACnet gateways</p><h1><span class="mfr">%s</span> BACnet '
          'points lists</h1><p class="updated">Updated %s</p>' % (esc(brand), human_date(newest(gws))))
    body = """
<p class="lede">We haven&rsquo;t found a public BACnet points list published by %(brand)s itself. %(brand)s
units are usually put on BACnet through a protocol gateway, and the gateway makers do publish their object
tables. These are the gateways we have for %(brand)s, each with its full object list, the minimum points to map,
and CSV/EDE downloads.</p>
<div class="answer"><b>Short answer</b><p>To read or control %(brand)s equipment from a BACnet BMS, fit a
BACnet gateway on the unit&rsquo;s own bus. Each indoor unit then appears as a set of BACnet objects (on/off,
mode, setpoint, room temperature, fan speed, alarm) whose instance numbers follow the gateway&rsquo;s numbering
rule &mdash; see the integration notes on each list.</p></div>
<ul class="grid">%(cards)s</ul>
""" % {"brand": esc(brand), "cards": "".join(card(m) for m in gws)}
    item_list = {"@type": "ItemList", "itemListElement": [
        {"@type": "ListItem", "position": i, "url": clean(model_path(m)), "name": model_title(m)}
        for i, m in enumerate(gws, 1)]}
    page_ld = {"@type": "CollectionPage", "@id": url, "url": url, "name": title, "description": desc,
               "dateModified": newest(gws), "isPartOf": {"@id": BASE_URL + "/#site"},
               "about": {"@type": "Brand", "name": brand}, "mainEntity": item_list,
               "publisher": {"@id": ORG["@id"]}}
    return shell(relpath, title, desc, h1, body, graph(ORG, page_ld, breadcrumb_ld(crumbs, url)), crumbs,
                 robots=HUB_ROBOTS[index])


# ---------------------------------------------------------------------------
# Hub
# ---------------------------------------------------------------------------

def hub_page(groups, brands=None):
    brands = brands or {}
    gw_only = {b: v for b, v in brands.items() if b not in groups}
    relpath = hub_path()
    url = clean(relpath)
    crumbs = [("Home", "/index.html"), ("BACnet points lists", None)]
    models = [m for g in groups.values() for m in g]
    total = sum(len(m["points"]) for m in models)
    models_sorted = sorted(models, key=lambda m: (m["manufacturer"].lower(), m["model"].lower()))
    maxo = max(len(m["points"]) for m in models) or 1
    cats = group_by_category(models)
    title = "BACnet Points Lists by Manufacturer | Easy BACnet"
    desc = ("Free BACnet points lists for %d models from %d manufacturers, including %s. Object types, "
            "instances, units and access, with CSV and EDE downloads." % (
                len(models), len(groups), ", ".join(g[0]["manufacturer"] for g in list(groups.values())[:3])))
    if len(desc) > 160:
        desc = ("Free BACnet points lists for %d models from %d manufacturers: object types, instances, "
                "units and access, with CSV and EDE downloads." % (len(models), len(groups)))
    opts = [(g[0]["manufacturer"], '<option value="%s">%s (%d)</option>' % (
        clean(mfr_path(s))[len(BASE_URL):], esc(g[0]["manufacturer"]), len(g))) for s, g in groups.items()]
    opts += [(b, '<option value="%s">%s (via gateways)</option>' % (clean(mfr_path(s))[len(BASE_URL):], esc(b)))
             for s, (b, gws) in gw_only.items()]
    options = "".join(o for _, o in sorted(opts, key=lambda x: x[0].lower()))
    h1 = ('<p class="eyebrow">Free library</p><h1>BACnet points lists <span class="mfr">by manufacturer</span></h1>'
          '<p class="updated">Updated %s</p>' % human_date(newest(models)))
    body = """
<p class="lede">Need a BACnet points list before you get to site? This library has <strong>%(nm)d models from
%(ng)d manufacturers</strong> &mdash; %(total)s BACnet objects &mdash; each with object type, instance number,
name, engineering units and read/write access, ready to download as CSV or EDE.</p>
<p class="count">Every list is provided as-is for reference only. It may contain errors or be out
of date &mdash; confirm each point against the manufacturer&rsquo;s current documentation and the live device before
you rely on it. Not affiliated with any manufacturer. <a href="/terms.html#content">Terms of use</a>.</p>
<form class="tools" action="#" onsubmit="return false" aria-label="Choose a manufacturer">
  <label class="mono count" for="mfr-pick">Select manufacturer</label>
  <select class="pick" id="mfr-pick"><option value="">Choose a manufacturer&hellip;</option>%(options)s</select>
</form>
<h2>Equipment types</h2>
<div class="tablewrap"><table class="lst types"><thead><tr><th scope="col">Equipment type</th>
<th scope="col">Manufacturers</th><th scope="col" class="num">Models</th></tr></thead>
<tbody>%(types)s</tbody></table></div>
<h2>Manufacturers</h2>
<div class="tablewrap"><table class="lst mfrs"><thead><tr><th scope="col">Manufacturer</th>
<th scope="col">Equipment</th><th scope="col" class="num">Models</th><th scope="col" class="num">Objects</th></tr></thead>
<tbody>%(mrows)s</tbody></table></div>
""" % {"nm": len(models), "ng": len(groups),
       "total": "{:,}".format(total), "options": options,
       "mrows": mfr_rows(groups, gw_only),
       "types": "".join(cat_item(c, ms) for c, ms in cats)}
    catalog = {"@type": "DataCatalog", "@id": url + "#catalog", "name": "Easy BACnet points-list library",
               "url": url, "description": desc, "publisher": {"@id": ORG["@id"]},
               "dataset": [{"@id": clean(model_path(m)) + "#dataset"} for m in models]}
    item_list = {"@type": "ItemList", "itemListElement": [
        {"@type": "ListItem", "position": i, "url": clean(mfr_path(s)),
         "name": "%s BACnet points lists" % g[0]["manufacturer"]}
        for i, (s, g) in enumerate(groups.items(), 1)]}
    page_ld = {"@type": "CollectionPage", "@id": url, "url": url, "name": title, "description": desc,
               "dateModified": newest(models), "isPartOf": {"@id": BASE_URL + "/#site"}, "mainEntity": item_list,
               "publisher": {"@id": ORG["@id"]}}
    return shell(relpath, title, desc, h1, body,
                 graph(ORG, page_ld, catalog, breadcrumb_ld(crumbs, url)), crumbs)


# ---------------------------------------------------------------------------
# Downloads
# ---------------------------------------------------------------------------

DISCLAIMER_TXT = ("# DISCLAIMER: reference only, provided AS IS with no warranty. May contain errors or be out of date. You must verify every point against the "
                  "manufacturer's current documentation and the live device before use. easybacnet.com accepts no "
                  "liability for its use and is not affiliated with the manufacturer. Terms: "
                  "https://easybacnet.com/terms#content")


def csv_text(m):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["# %s BACnet points list - easybacnet.com - source: %s" %
                (full_name(m), m["source"]["url"])])
    w.writerow([DISCLAIMER_TXT])
    w.writerow(["Object type", "Type code", "Instance", "Object name", "Description", "Units", "Access", "States"])
    for pt in m["points"]:
        w.writerow([OBJECT_TYPES[pt["type"]][0], pt["type"],
                    "" if pt.get("instance") is None else pt["instance"],
                    pt["name"], pt["description"], pt["units"], access_label(pt["access"]), pt["states"]])
    return "\ufeff" + buf.getvalue()   # BOM so Excel reads UTF-8 (°F etc.)


def ede_text(m):
    dev = m.get("default_device_instance")
    dev = "" if dev in (None, "") else str(dev)
    lines = [
        "#Engineering-Data-Exchange - B.I.G.-EU",
        "PROJECT_NAME;%s" % full_name(m),
        "VERSION_OF_REFERENCEFILE;1",
        "TIMESTAMP_OF_LAST_CHANGE;%s" % (m.get("_modified") or UPDATED),
        "AUTHOR_OF_LAST_CHANGE;easybacnet.com",
        "VERSION_OF_LAYOUT;2.3",
        "#mandatory;mandatory;mandatory;mandatory;mandatory;optional;optional;optional;optional;optional;optional;optional;optional;optional;optional;optional",
        "# keyname;device obj.-instance;object-name;object-type;object-instance;description;present-value-default;min-present-value;max-present-value;settable;supports COV;hi-limit;low-limit;state-text-reference;unit-code;vendor-specific-address",
    ]

    def cell(s):
        return (s or "").replace(";", ",").replace("\n", " ")
    for pt in m["points"]:
        code = OBJECT_TYPES[pt["type"]][1]
        if code is None:
            continue
        inst = "" if pt.get("instance") is None else str(pt["instance"])
        key = "%s_%s" % (pt["type"], inst)
        lines.append(";".join([
            cell(key), dev, cell(pt["name"]), str(code), inst, cell(pt["description"]),
            "", "", "", "Y" if pt["access"] in ("W", "C") else "N", "", "", "", "",
            unit_code(pt["units"]), ""]))
    return "\r\n".join(lines) + "\r\n"


def json_text(m):
    out = {k: v for k, v in m.items() if not k.startswith("_")}
    out["points"] = [{k: v for k, v in pt.items() if not k.startswith("_")} for pt in m["points"]]
    out["page"] = clean(model_path(m))
    out["note"] = ("Provided as-is. Point availability varies by firmware and options; verify against the live "
                   "device.")
    out["disclaimer"] = DISCLAIMER_TXT[2:]
    return json.dumps(out, ensure_ascii=False, indent=1) + "\n"


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

# Model pages built with noindex. build_site.py lists them in a TEMPORARY
# sitemap-noindex.xml so Google recrawls them and drops them from the index sooner
# (2026-12-08: GSC had processed only 20 of the 1,188 noindexed on 2026-11-24).
# Remove that sitemap once Search Console shows them under "Excluded by 'noindex' tag".
NOINDEX_PATHS = []
NOINDEX_SINCE = "2026-11-24"

# Manufacturer and brand hub pages are noindex when they link to fewer than
# HUB_MIN_INDEXED indexable lists (2026-12-09: after the Nov 24 cleanup, 138 hubs linked
# only to noindexed lists). They stay live for visitors and go in sitemap-noindex.xml too.
HUB_MIN_INDEXED = 2
HUB_NOINDEX_SINCE = "2026-12-09"
HUB_ROBOTS = {True: "index, follow, max-snippet:-1, max-image-preview:large", False: "noindex, follow"}


def hub_indexable(lists):
    return len({id(m) for m in lists if m["_index"]}) >= HUB_MIN_INDEXED



def build(write):
    """Generate every library page and download via build_site.write().
    Returns (sitemap_paths, llms_lines)."""
    models = load_all()
    if not models:
        print("points library: no data yet, skipped")
        return [], []
    # Everything under ROOT is generated: clear it so renamed/removed models leave no stale pages.
    out_dir = os.path.join(HERE, ROOT)
    if os.path.isdir(out_dir):
        shutil.rmtree(out_dir)
    rem_dir = os.path.join(HERE, device_remotes.ROOT)
    if os.path.isdir(rem_dir):
        shutil.rmtree(rem_dir)
    remotes = 0
    for m in models:
        m["_remote"] = device_remotes.template(m, clean(model_path(m))) if device_remotes.ENABLED else None
        remotes += m["_remote"] is not None
    dates = assign_dates(models)
    global MODEL_COUNT
    MODEL_COUNT = len(models)
    traffic = load_traffic()
    for m in models:
        m["_index"] = indexable(m, traffic)
    LASTMOD.clear()
    NOINDEX_PATHS.clear()
    carrier_insights.prepare(models)
    groups = by_manufacturer(models)
    seen = {}
    for m in models:
        seen.setdefault(page_title(m, len(m["points"])), []).append(m)
    for ms in seen.values():
        if len(ms) > 1:
            for m in ms:
                m["_full_title"] = True
    paths = [hub_path()]
    LASTMOD[hub_path()] = newest(models)
    brands = brand_map(models)
    alarm_sets = load_alarms(models)
    for v in alarm_sets.values():
        for a in v:
            a["_modified"] = max(UPDATED, dates.get(_norm(a["_path"]), (None, None))[1] or UPDATED)
    write(hub_path(), hub_page(groups, brands))
    hubs_noindex = 0
    for mslug, ms in groups.items():
        gws = brands.get(mslug, ("", []))[1]
        hub_index = hub_indexable(list(ms) + [g for g in gws if g["manufacturer_slug"] != mslug])
        write(mfr_path(mslug), mfr_page(mslug, ms, groups, gws, index=hub_index,
                                        alarm_sets=alarm_sets.get(mslug, ())))
        if hub_index:
            paths.append(mfr_path(mslug))
            LASTMOD[mfr_path(mslug)] = newest(ms)
        else:
            NOINDEX_PATHS.append(mfr_path(mslug))
            LASTMOD[mfr_path(mslug)] = max(newest(ms), HUB_NOINDEX_SINCE)
            hubs_noindex += 1
        for a in alarm_sets.get(mslug, ()):
            write(alarm_path(a), alarm_page(a))
            paths.append(alarm_path(a))
            LASTMOD[alarm_path(a)] = a.get("_modified") or UPDATED
        for m in ms:
            LASTMOD[model_path(m)] = m["_modified"]
            write(model_path(m), model_page(m, ms))
            write(model_path(m, ".csv"), csv_text(m))
            write(model_path(m, "-ede.csv"), ede_text(m))
            write(model_path(m, ".json"), json_text(m))
            if m.get("_remote"):
                write(device_remotes.path_of(m), device_remotes.text_of(m["_remote"]))
            if m["_index"]:
                paths.append(model_path(m))
            else:
                NOINDEX_PATHS.append(model_path(m))
    for bslug, (bname, gws) in brands.items():
        if bslug not in groups:
            hub_index = hub_indexable(gws)
            write(mfr_path(bslug), brand_page(bslug, bname, gws, groups, brands, index=hub_index))
            if hub_index:
                paths.append(mfr_path(bslug))
                LASTMOD[mfr_path(bslug)] = newest(gws)
            else:
                NOINDEX_PATHS.append(mfr_path(bslug))
                LASTMOD[mfr_path(bslug)] = max(newest(gws), HUB_NOINDEX_SINCE)
                hubs_noindex += 1
    carrier_insights.build(write, paths, LASTMOD, datetime.date.today().isoformat())
    cats = group_by_category(models)
    for c, ms in cats:
        write(cat_path(c[0]), cat_page(c, ms, cats))
        paths.append(cat_path(c[0]))
        LASTMOD[cat_path(c[0])] = newest(ms)
    catalogue = {
        "name": "Easy BACnet points-list library", "url": clean(hub_path()), "updated": newest(models),
        "models": [{
            "manufacturer": m["manufacturer"], "model": m["model"], "aliases": m.get("aliases") or [],
            "equipment_type": m.get("equipment_type"), "objects": len(m["points"]),
            "writable": writable_count(m["points"]), "page": clean(model_path(m)),
            "csv": BASE_URL + "/" + model_path(m, ".csv"), "json": BASE_URL + "/" + model_path(m, ".json"),
            "source": m["source"]["url"]} for g in groups.values() for m in g]}
    write(ROOT + "/index.json", json.dumps(catalogue, ensure_ascii=False, indent=1) + "\n")

    llms = ["", "## BACnet points lists (free library, by manufacturer)",
            "- Library home: %s" % clean(hub_path()),
            "- Machine-readable catalogue: %s/%s/index.json" % (BASE_URL, ROOT)]
    for c, ms in cats:
        llms.append("- %s BACnet points lists (%d models): %s" % (c[1], len(ms), clean(cat_path(c[0]))))
    for bslug, (bname, gws) in brands.items():
        if bslug not in groups:
            llms.append("- %s BACnet points lists (via gateways): %s" % (bname, clean(mfr_path(bslug))))
    for mslug, ms in groups.items():
        llms.append("- %s BACnet points lists: %s" % (ms[0]["manufacturer"], clean(mfr_path(mslug))))
        for m in ms:
            llms.append("  - %s (%d objects): %s" % (model_title(m), len(m["points"]), clean(model_path(m))))
        for a in alarm_sets.get(mslug, ()):
            llms.append("  - %s (%d codes): %s" % (a["title"], alarm_count(a), clean(alarm_path(a))))
    print("points library: %d manufacturers, %d models, %d objects" % (
        len(groups), len(models), sum(len(m["points"]) for m in models)))
    print("points library: %d lists indexable, %d noindex; %d with a field quick reference" % (
        sum(m["_index"] for m in models), sum(not m["_index"] for m in models),
        sum(1 for m in models if guide_of(m))))
    print("points library: %d manufacturer/brand hubs noindex (fewer than %d indexable lists)" % (
        hubs_noindex, HUB_MIN_INDEXED))
    print("alarm-code pages: %d sets, %d codes" % (
        sum(len(v) for v in alarm_sets.values()), sum(alarm_count(a) for v in alarm_sets.values() for a in v)))
    print("device remotes: %d templates (high-confidence lists only)" % remotes)
    return paths, llms
