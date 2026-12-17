#!/usr/bin/env python3
"""
Generates the Easy BACnet public site (GitHub Pages).

The pages are written for two audiences at once. A technician who lands here
from a search gets a direct answer at the top. An AI assistant answering
someone's BACnet question gets clean semantic HTML, a one-paragraph answer
immediately after each heading, and FAQPage/Article JSON-LD it can parse.

Run:  python build_site.py
Then commit and push the generated .html files.

BASE_URL below is the only thing that needs changing once the GitHub Pages
URL is known. Everything else is relative.
"""

import datetime
import io
import json
import os
import re
import sys
import urllib.error
import urllib.request
import html as html_module

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import diagrams
import points_library
import calculators
import reftools
import printable_guides
import share_view
import remote_designer
import mobile_layout
import site_i18n

BASE_URL = "https://easybacnet.com"

# IndexNow (Bing, Yandex, Seznam, Naver, …) instant-recrawl key. The key file
# below is served at BASE_URL/<key>.txt and IS the ownership proof — its
# contents must equal the key. Google does not consume IndexNow, so this is a
# free supplement to the sitemap, not a Google-ranking lever. Ping AFTER a
# deploy is live:  python build_site.py --ping
INDEXNOW_KEY = "e9a7c4f20b8d46139f5c1a7e63d02b8f"

# Freshness signal. Bump when guide content is meaningfully revised.
UPDATED = "2026-10-11"            # ISO, for JSON-LD and sitemap <lastmod>
UPDATED_HUMAN = "11 October 2026"  # for the visible "Updated" line


def human_date(iso):
    """2026-11-04 -> 4 November 2026 (for the visible "Updated" line)."""
    d = datetime.date.fromisoformat(iso)
    return "%d %s %d" % (d.day, d.strftime("%B"), d.year)


def guide_lastmod(g):
    return g.get("updated") or g.get("published") or UPDATED


def play_url(medium, campaign="site"):
    # Google Play listing with UTM tags, so Play Console (Store analysis ->
    # traffic sources) credits installs to the site and to the placement.
    # GA4 enhanced measurement logs the outbound "click" event on its own.
    # Returned HTML-escaped (&amp;) for use straight inside href="...".
    return ("https://play.google.com/store/apps/details?id=com.easybacnet.app"
            "&amp;utm_source=easybacnet.com&amp;utm_medium=%s&amp;utm_campaign=%s"
            % (medium, campaign))


HERE = os.path.dirname(os.path.abspath(__file__))

# Google Analytics 4 measurement ID for easybacnet.com (GA4 property under
# tim.bruhn89 "Default Account for Firebase", created 2026-09-20).
GA_MEASUREMENT_ID = "G-BH9W9B8YRJ"

# Google AdSense (web ads) publisher -- firstimpactdevelopment@gmail.com, same
# account as xivprofitability.com. Auto ads: placement is chosen in the AdSense
# console, so pages only need the loader. EEA/UK/CH ad consent is handled by
# Google's own certified CMP (AdSense > Privacy & messaging > GDPR message).
ADSENSE_CLIENT = "ca-pub-8667608030467156"

# USB-C Ethernet adapter we have tested on a phone. Guides insert it with {{ADAPTER}};
# change it here only. Results per adapter: ../docs/usb-ethernet-adapters.md (app repo).
ADAPTER_NAME = "Amazon Basics Aluminum USB-C to RJ45 Gigabit Ethernet Adapter (UTC-GE-AL)"
ADAPTER_URL = "https://www.amazon.com/dp/B08989MYQ2"
ADAPTER_HTML = (
    'We test with the <a href="%s" rel="nofollow noopener" target="_blank">%s</a>. '
    'A link light only means you are plugged in: check that the phone&rsquo;s IP address is in '
    'the same range as the controllers (<a href="subnets.html">why the switch can give you the wrong network</a>).'
    % (ADAPTER_URL, ADAPTER_NAME)
)

# GA4 with Consent Mode v2 + the AdSense loader. Analytics storage defaults to
# DENIED and only loads gtag/config after the visitor accepts the cookie banner
# (GDPR/ePrivacy). Ad consent is left to Google's CMP, so no ad_* default here
# (a global "denied" would also throttle AdSense). Self-contained (own <style>,
# own banner DOM) so it can be dropped into any page after the <meta charset>
# line. IP anonymisation is on; GA gets no Google-signals/ad-personalisation.
ANALYTICS = ("""
<meta name="google-adsense-account" content="%(ads)s">
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=%(ads)s" crossorigin="anonymous"></script>
<!-- Google Analytics 4 (Consent Mode v2) — analytics cookies gated by the banner -->
<script>
(function(){
  var ID="%(ga)s", KEY="ga-consent", P="%(privacy)s";
  window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}window.gtag=gtag;
  gtag('js',new Date());
  gtag('consent','default',{analytics_storage:'denied',wait_for_update:500});
  var v=null;try{v=localStorage.getItem(KEY);}catch(e){}
  function load(){if(window.__ga)return;window.__ga=1;var s=document.createElement('script');s.async=true;s.src='https://www.googletagmanager.com/gtag/js?id='+ID;document.head.appendChild(s);gtag('config',ID,{anonymize_ip:true,allow_google_signals:false,allow_ad_personalization_signals:false});}
  function grant(){gtag('consent','update',{analytics_storage:'granted'});load();}
  if(v==='granted'){grant();}
  function banner(){
    if(v==='granted'||v==='denied')return;
    var d=document.createElement('div');d.className='cookie-consent';
    d.innerHTML='<p>We use Google Analytics and Google AdSense. Please consider allowing tracking to let Google know we helped you. Thank you! <a href="'+P+'">Privacy policy</a>.</p><div class="cc-row"><button type="button" id="cc-no">Decline</button><button type="button" id="cc-yes">Accept</button></div>';
    document.body.appendChild(d);
    // Room under the page so its last lines and buttons can scroll clear of the banner.
    var pad=document.body.style.paddingBottom;
    function fit(){document.body.style.paddingBottom=(d.offsetHeight+24)+'px';}
    function close(){d.remove();document.body.style.paddingBottom=pad;window.removeEventListener('resize',fit);}
    fit();window.addEventListener('resize',fit);
    d.querySelector('#cc-yes').onclick=function(){try{localStorage.setItem(KEY,'granted');}catch(e){}grant();close();};
    d.querySelector('#cc-no').onclick=function(){try{localStorage.setItem(KEY,'denied');}catch(e){}close();};
  }
  if(document.readyState==='loading'){document.addEventListener('DOMContentLoaded',banner);}else{banner();}
  // "Get the app" taps: one named event per Google Play link click, with the
  // placement (nav/hero/guide_cta/footer, from the link's utm_medium) and page.
  // Queued in dataLayer, so it is only sent for visitors who accepted analytics.
  document.addEventListener('click',function(e){
    var a=e.target&&e.target.closest&&e.target.closest('a[href*="play.google.com/store/apps"]');if(!a)return;
    var m=/[?&]utm_medium=([^&#]+)/.exec(a.href);
    gtag('event','play_store_click',{placement:m?decodeURIComponent(m[1]):'other',page_path:location.pathname,link_url:a.href,transport_type:'beacon'});
  },true);
})();
</script>
<style>
.cookie-consent{position:fixed;left:1rem;right:1rem;bottom:1rem;max-width:660px;margin:0 auto;z-index:9999;background:#1d2227;color:#f3f5f6;border:1px solid #2f363d;border-radius:12px;padding:1rem 1.15rem;box-shadow:0 14px 44px rgba(0,0,0,.55);font-family:"Manrope",system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif;font-size:.92rem;line-height:1.5}
.cookie-consent p{margin:0 0 .8rem}
.cookie-consent a{color:#ff9a1f}
.cookie-consent .cc-row{display:flex;gap:.6rem;justify-content:flex-end}
.cookie-consent button{font:inherit;font-weight:700;padding:.5rem 1.15rem;border-radius:8px;border:1px solid #3a424c;background:transparent;color:#f3f5f6;cursor:pointer}
.cookie-consent #cc-yes{background:#ff9a1f;border-color:#ff9a1f;color:#0d0f11}
</style>
""" % {"ga": GA_MEASUREMENT_ID, "privacy": BASE_URL + "/privacy", "ads": ADSENSE_CLIENT})

CSS = """
  :root { color-scheme: dark; --fg:#f3f5f6; --bg:#14171a; --muted:#9aa4ad;
          --accent:#ff9a1f; --box:#1d2227; --line:#2f363d; --code:#101418; --ink:#0d0f11; }
  * { box-sizing: border-box; }
  img { max-width:100%; height:auto; }
  body{overflow-wrap:break-word; max-width: 48rem; margin: 0 auto; padding: 2rem 1.25rem 5rem;
         font-family:"Manrope",system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
         font-size:17px; line-height:1.7; color:var(--fg); background:var(--bg);
         -webkit-font-smoothing:antialiased; }
  header.site { display:flex; align-items:center; gap:.6rem; flex-wrap:wrap;
                padding-bottom:1.25rem; border-bottom:1px solid var(--line); margin-bottom:2.25rem; }
  header.site a { color:var(--fg); text-decoration:none; }
  header.site .brand { font-family:"Archivo",sans-serif; font-weight:900;
                       text-transform:uppercase; letter-spacing:.02em; font-size:1.05rem; }
  header.site .muted { margin-left:auto; font-family:"IBM Plex Mono",ui-monospace,monospace;
                       font-size:.7rem; letter-spacing:.14em; text-transform:uppercase; }
  h1, h2, h3 { font-family:"Archivo",sans-serif; letter-spacing:-.01em; line-height:1.12; }
  h1 { font-weight:900; text-transform:uppercase; font-size:clamp(1.7rem,4.5vw,2.5rem);
       margin:0 0 .6rem; }
  .updated { color:var(--muted); font-size:.8rem; margin:0 0 1.5rem;
             font-family:"IBM Plex Mono",ui-monospace,monospace; letter-spacing:.06em; }
  h2 { font-weight:800; font-size:1.35rem; margin:2.6rem 0 .6rem; }
  h3 { font-weight:800; font-size:1.06rem; margin:1.8rem 0 .4rem; }
  a { color:var(--accent); }
  strong { color:#fff; }
  .answer { background:var(--box); border:1px solid var(--line); border-left:3px solid var(--accent);
            border-radius:12px; padding:1.1rem 1.3rem; margin:1.5rem 0 2rem; }
  .answer > strong { display:block; margin-bottom:.5rem; text-transform:uppercase;
                   font-family:"IBM Plex Mono",ui-monospace,monospace; font-weight:600;
                   font-size:.72rem; letter-spacing:.18em; color:var(--accent); }
  .answer p { margin:.6rem 0; }
  .answer p strong { color:#fff; font-weight:700; }
  code { background:var(--code); padding:.1rem .4rem; border-radius:4px; font-size:.9em;
         font-family:"IBM Plex Mono",ui-monospace,monospace; }
  pre { background:var(--code); padding:1rem; border-radius:10px; overflow-x:auto;
        border:1px solid var(--line); }
  pre code { background:none; padding:0; }
  table { border-collapse:collapse; width:100%; margin:1.25rem 0; display:block; overflow-x:auto; }
  th, td { text-align:left; padding:.55rem .75rem; border-bottom:1px solid var(--line); }
  th { font-family:"IBM Plex Mono",ui-monospace,monospace; font-size:.72rem;
       text-transform:uppercase; letter-spacing:.1em; color:var(--accent); font-weight:600; }
  ul, ol { padding-left:1.3rem; }
  li { margin:.45rem 0; }
  .muted { color:var(--muted); font-size:.92rem; }
  nav.more { margin-top:3rem; padding-top:1.5rem; border-top:1px solid var(--line); }
  nav.more h2 { margin-top:0; }
  nav.more ul { list-style:none; padding:0; }
  nav.more li { margin:0; border-bottom:1px solid var(--line); padding:.85rem 0; }
  nav.more li:last-child { border-bottom:none; }
  nav.more a { font-family:"Archivo",sans-serif; font-weight:600; }
  footer { margin-top:3.5rem; padding-top:1.5rem; border-top:1px solid var(--line);
           color:var(--muted); font-size:.9rem; }
  footer a { color:var(--accent); }
  .shotkey { margin:.2rem 0 1.6rem; padding-left:1.1rem; font-size:.95rem; }
  .shotkey li { margin:.25rem 0; }
  .shotrow.big figure { flex:0 1 300px; }
  .shotrow { display:flex; flex-wrap:wrap; gap:1rem; margin:1.75rem 0; }
  .shotrow figure { margin:0; flex:0 1 200px; }
  .shotrow img { width:100%; height:auto; border:1px solid var(--line);
                 border-radius:16px; display:block; background:var(--ink); }
  .shotrow figcaption { color:var(--muted); font-size:.82rem; margin-top:.5rem;
                        text-align:center; line-height:1.35; }
  .callout { background:var(--box); border:1px solid var(--line);
             border-left:3px solid var(--accent); border-radius:12px;
             padding:1rem 1.25rem; margin:1.75rem 0; }
  .callout p:last-child { margin-bottom:0; }
  header.site .getapp { margin-left:.9rem; padding:.3rem .7rem; border-radius:8px;
                        background:var(--accent); color:var(--ink); font-weight:700;
                        font-family:"IBM Plex Mono",ui-monospace,monospace; font-size:.7rem;
                        letter-spacing:.1em; text-transform:uppercase; }
  .appcta { background:var(--box); border:1px solid var(--line);
            border-left:3px solid var(--accent); border-radius:12px;
            padding:1.1rem 1.3rem; margin:2.5rem 0 0; display:flex; gap:1rem;
            align-items:center; flex-wrap:wrap; }
  .appcta p { margin:0; flex:1 1 18rem; }
  .appcta a.btn { background:var(--accent); color:var(--ink); text-decoration:none;
                  font-weight:700; padding:.6rem 1rem; border-radius:10px; white-space:nowrap; }
  /* Phones: the tagline wrapped onto its own line and the nav onto a third;
     the footer already links the points library. */
  @media (max-width:520px) {
    header.site .muted, header.site .navl { display:none; }
    header.site .getapp { margin-left:auto; }
    code { overflow-wrap:anywhere; }
  }
""" + diagrams.CSS


SCREENSHOTS = {
    "guides/how-to-use-easy-bacnet": [("picker.png","Choose a mode: five cards"),
        ("scan.png","A finished scan"),
        ("devices.png","Every device found"),("points.png","One device\u2019s points")],
    "guides/how-to-write-to-a-bacnet-point": [("point.png","Point detail, showing who is commanding it"),
        ("write.png","Choosing a value and priority"),("release.png","Releasing back to auto")],
    "guides/how-to-build-a-control-panel": [("remote-edit.png","Edit mode \u2014 drag to arrange"),
        ("control-types.png","Pick a control type"),("remote-use.png","A finished panel, live")],
    "guides/how-to-build-a-custom-remote": [("remote-edit.png","Edit mode \u2014 drag to arrange"),
        ("add-control.png","Add a control"),("control-types.png","Pick a control type"),
        ("remote-use.png","The finished panel, live")],
    "guides/cant-find-what-im-looking-for": [("no-devices.png","When a scan finds nothing")],
    "guides/why-cant-i-find-my-bacnet-devices": [("no-devices.png","When a scan finds nothing")],
    "guides/what-is-a-bacnet-points-list": [("points.png","A device\u2019s point list in Easy BACnet")],
    "guides/how-to-find-your-bacnet-points-list": [("devices.png","Devices found"),
        ("points.png","Points on one device")],
    "guides/vendor-asking-for-bacnet-information": [("points.png","The point list you can export")],
    "guides/bacnet-priority-and-stuck-overrides": [("point.png","\u201cCommanded At\u201d shows the active priority"),
        ("write.png","Writing at a priority you choose")],
    "guides/bacnet-object-types-explained": [("points.png","Object types shown for every point")],
    "guides/bacnet-device-id-explained": [("devices.png","Each device with its Device ID")],
    "guides/who-is-i-am-explained": [("scan.png","A Who-Is scan and the devices that answered"),
        ("devices.png","Each I-Am becomes a row")],
    "guides/what-is-bacnet": [("scan.png","A scan finds every BACnet IP device"),
        ("devices.png","Each device that answered"),("points.png","One device’s points, named and typed")],
    "guides/bacnet-engineering-units-explained": [("points.png","Units shown next to every value")],
    "guides/duplicate-bacnet-device-id": [("devices.png","Each device with its Device ID")],
    "guides/is-it-safe-to-write-to-bacnet": [("write.png","Choosing a value and priority"),
        ("release.png","Releasing back to auto")],
    "guides/export-bacnet-points-to-csv": [("scan.png","A finished scan, ready to export"),
        ("devices.png","Every device found goes into the spreadsheet")],
    "guides/bacnet-scanner-app-android": [("scan.png","A finished scan"),("devices.png","Every device found")],
}


def screenshot_block(slug, prefix, lang="en"):
    imgs = SCREENSHOTS.get(slug)
    if not imgs:
        return ""
    dt = site_i18n.diagram_text(lang)
    if dt:
        imgs = [(f, dt["screenshot_captions"].get(cap) or cap) for f, cap in imgs]
    figs = "".join(
        '<figure><img src="%simg/%s" alt="%s" width="480" height="1068" loading="lazy"><figcaption>%s</figcaption></figure>'
        % (prefix, f, cap, cap) for f, cap in imgs
    )
    return '<div class="shotrow">%s</div>' % figs


def page(slug, title, question, answer_html, body_html, related, description,
         published=None, updated=None, lang="en"):
    """One guide page: semantic HTML plus FAQPage JSON-LD.
    lang="de"/"es" renders the translated copy served at /<lang>/<slug>."""
    adapter = site_i18n.ui(lang, "adapter") % {"url": ADAPTER_URL, "name": ADAPTER_NAME}
    answer_html = answer_html.replace("{{ADAPTER}}", adapter)
    body_html = body_html.replace("{{ADAPTER}}", adapter)
    prefix = "../" if slug.startswith("guides/") else ""
    uslug = site_i18n.path(lang, slug)          # where this copy is served
    T = lambda k: site_i18n.ui(lang, k)
    rel = ""
    if related:
        rows = []
        for r in related:
            label = r[1]
            if lang != "en":
                tr = (site_i18n.text(lang, "guides", r[0].split("/")[-1])
                      if r[0].startswith("guides/") else None)
                if tr:
                    label = tr["question"]
                elif not site_i18n.has(lang, r[0] + ".html"):
                    label = r[1] + T("english")
            rows.append('      <li><a href="%s%s.html">%s</a></li>' % (prefix, r[0], label))
        rel = (
            '\n  <nav class="more">\n    <h2>%s</h2>\n    <ul>\n%s\n    </ul>\n  </nav>'
            % (T("related"), "\n".join(rows))
        )

    jsonld = """{
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "FAQPage",
      "datePublished": "%(pub)s",
      "dateModified": "%(mod)s",
      "mainEntity": [{
        "@type": "Question",
        "name": %(q)s,
        "acceptedAnswer": { "@type": "Answer", "text": %(a)s }
      }]
    },
    {
      "@type": "Article",
      "headline": %(q)s,
      "datePublished": "%(pub)s",
      "dateModified": "%(mod)s",
      "inLanguage": "%(lang)s",
      "mainEntityOfPage": "%(base)s/%(uslug)s",
      "image": "%(base)s/img/og-image.png",
      "author": { "@id": "%(base)s/#org" },
      "publisher": {
        "@type": "Organization",
        "@id": "%(base)s/#org",
        "name": "Easy BACnet",
        "url": "%(base)s/",
        "logo": { "@type": "ImageObject", "url": "%(base)s/logo-512.png" }
      }
    },
    {
      "@type": "BreadcrumbList",
      "itemListElement": [
        { "@type": "ListItem", "position": 1, "name": "%(home)s", "item": "%(base)s/%(home_path)s" },
        { "@type": "ListItem", "position": 2, "name": %(q)s, "item": "%(base)s/%(uslug)s.html" }
      ]
    }
  ]
}""" % {
        "q": jstr(html_module.unescape(question)),
        "a": jstr(html_module.unescape(strip_tags(answer_html))),
        "pub": published or UPDATED,
        "mod": updated or published or UPDATED,
        "base": BASE_URL,
        "slug": slug,
        "uslug": uslug,
        "lang": lang,
        "home": T("home"),
        "home_path": site_i18n.path(lang, "index.html"),
    }

    html = """<!doctype html>
<html lang="%(lang)s">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" type="image/svg+xml" href="icon.svg">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<title>%(title)s</title>
<meta name="description" content="%(description)s">
<link rel="canonical" href="%(base)s/%(uslug)s.html">
%(hreflang)s<meta name="robots" content="index, follow">
<meta name="theme-color" content="#14171a">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@600;800;900&family=Manrope:wght@400;500;600;700&family=IBM+Plex+Mono:wght@500;600&display=swap" rel="stylesheet">
<meta property="og:type" content="article">
<meta property="og:site_name" content="Easy BACnet">
<meta property="og:locale" content="%(og_locale)s">
<meta property="og:title" content="%(title)s">
<meta property="og:description" content="%(description)s">
<meta property="og:url" content="%(base)s/%(uslug)s.html">
<meta property="og:image" content="%(base)s/img/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="%(title)s">
<meta name="twitter:description" content="%(description)s">
<meta name="twitter:image" content="%(base)s/img/og-image.png">
<style>%(css)s</style>
<script type="application/ld+json">
%(jsonld)s
</script>
</head>
<body>

<header class="site">
  <a href="%(prefix)sindex.html" style="display:inline-flex;align-items:center;gap:.5rem;text-decoration:none"><img src="icon.svg" alt="" width="28" height="28" style="border-radius:7px"><b class="brand">Easy BACnet</b></a>
  <span class="muted">&middot; %(t_tagline)s</span>
  <a class="navl" href="%(prefix)sbacnet-points-lists/index.html" style="margin-left:1rem;font-family:'IBM Plex Mono',monospace;font-size:.72rem;letter-spacing:.12em;text-transform:uppercase;color:#ff9a1f">%(t_nav_points)s</a>
  <a class="navl" href="%(prefix)sview.html" style="margin-left:1rem;font-family:'IBM Plex Mono',monospace;font-size:.72rem;letter-spacing:.12em;text-transform:uppercase">%(t_nav_code)s</a>
  %(switcher)s<a class="getapp" href="%(play_nav)s" rel="noopener">%(t_get_app)s</a>
</header>

<article>
  <h1>%(question)s</h1>
  <p class="updated">%(updated_line)s</p>

  <div class="answer">
    <strong>%(t_short_answer)s</strong>
    %(answer)s
  </div>
%(shots)s
%(body)s
  <div class="appcta">
    %(t_cta)s
    <a class="btn" href="%(play_cta)s" rel="noopener">%(t_cta_btn)s</a>
  </div>
</article>%(rel)s

<footer>
  <p>%(t_footer_lead)s</p>
  <p><a href="%(prefix)sindex.html#guides">%(t_all_guides)s</a> &middot;
  <a href="%(prefix)sguides/bacnet-glossary.html">%(t_glossary)s</a> &middot;
  <a href="%(prefix)sbacnet-points-lists/index.html">%(t_lists_by_maker)s</a> &middot;
  <a href="%(prefix)sabout.html">%(t_about)s</a> &middot;
  <a href="%(prefix)sterms.html">%(t_terms)s</a> &middot;
  <a href="%(prefix)sprivacy.html">%(t_privacy)s</a></p>
</footer>

</body>
</html>
"""
    fields = {
        "title": title,
        "description": description,
        "base": BASE_URL,
        "slug": slug,
        "css": CSS + site_i18n.SWITCH_CSS,
        "jsonld": jsonld,
        "lang": lang,
        "uslug": uslug,
        "og_locale": site_i18n.OG_LOCALE[lang],
        "hreflang": site_i18n.head_links(slug + ".html"),
        "switcher": site_i18n.switcher(slug + ".html", lang),
        "updated_line": T("updated") % site_i18n.human_date(lang, updated or published or UPDATED),
        "t_footer_lead": T("footer_lead") % {"home": prefix + "index.html",
                                             "play": play_url("footer" + ("" if lang == "en" else "_" + lang), slug.split("/")[-1])},
        "question": question,
        "answer": answer_html,
        "shots": screenshot_block(slug, prefix, lang),
        "body": re.sub(r"\{\{fig:(\w+)\}\}", lambda m: diagrams.figure(m.group(1), site_i18n.diagram_text(lang)), body_html) + (printable_guides.box(slug) if slug != printable_guides.HUB and lang == "en" else ""),
        "rel": rel,
        "prefix": prefix,
        "updated_h": human_date(updated or published or UPDATED),
        "play_nav": play_url("nav" + ("" if lang == "en" else "_" + lang), slug.split("/")[-1]),
        "play_cta": play_url("guide_cta" + ("" if lang == "en" else "_" + lang), slug.split("/")[-1]),
    }
    for k in ("tagline", "nav_points", "nav_code", "get_app", "short_answer", "cta", "cta_btn",
              "all_guides", "glossary", "lists_by_maker", "about", "terms", "privacy"):
        fields["t_" + k] = T(k)
    html = html % fields
    return site_i18n.localize(html, lang, slug + ".html")


def strip_tags(html):
    out, depth = [], 0
    for ch in html:
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth -= 1
        elif depth == 0:
            out.append(ch)
    return " ".join("".join(out).split())


def jstr(s):
    return ('"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("<", "\\u003c")
            + '"')


def _to_clean_url(u):
    # Cloudflare Pages serves extensionless clean URLs and 301-redirects any
    # ".html" to them. So every internal URL we emit — links, canonical, og:url,
    # breadcrumb items, sitemap <loc> — must be the extensionless form, or it
    # points at a redirect (Google Search Central: link consistently to the
    # canonical URL and keep sitemaps/canonicals in agreement). Same-site and
    # relative URLs only; external hosts (e.g. easymodbus.com) are left alone.
    if u.startswith(("http://", "https://")) and "easybacnet.com" not in u:
        return u
    if u.startswith(("mailto:", "tel:", "#", "javascript:", "data:")):
        return u
    u = re.sub(r'index\.html(?=$|[#?])', "", u)   # ".../index.html" -> ".../"
    u = re.sub(r'\.html(?=$|[#?])', "", u)          # ".../page.html"  -> ".../page"
    return u or "/"                                  # bare "index.html" -> "/"


def _clean_internal_urls(text):
    text = re.sub(r'href="([^"]*)"',
                  lambda m: 'href="%s"' % _to_clean_url(m.group(1)), text)
    text = re.sub(r'(<meta property="og:url" content=")([^"]*)(")',
                  lambda m: m.group(1) + _to_clean_url(m.group(2)) + m.group(3), text)
    text = re.sub(r'("item":\s*")([^"]*)(")',
                  lambda m: m.group(1) + _to_clean_url(m.group(2)) + m.group(3), text)
    text = re.sub(r'(<loc>)([^<]*)(</loc>)',
                  lambda m: m.group(1) + _to_clean_url(m.group(2)) + m.group(3), text)
    return text


def write(relpath, content):
    # Inject the analytics + consent banner into every HTML page, right after
    # the charset meta so it never pushes charset past the first 1 KB.
    # Pages carrying <!--no-analytics--> (the shared-scan viewer) get no
    # analytics, consent banner or ads.
    if "<head>" in content and "googletagmanager" not in content and "<!--no-analytics-->" not in content:
        marker = '<meta charset="utf-8">'
        m = re.search(r'<html lang="(\w+)"', content)
        snippet = site_i18n.consent_banner(ANALYTICS, m.group(1) if m else "en")
        if marker in content:
            content = content.replace(marker, marker + snippet, 1)
        else:
            content = content.replace("<head>", "<head>" + snippet, 1)
    content = _clean_internal_urls(content)
    if relpath.endswith(".html") and "<!--no-mobile-layout-->" not in content:
        content = mobile_layout.transform(content)   # phone layout: cards, long-list clipping, tap targets
    full = os.path.join(HERE, relpath)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    io.open(full, "w", encoding="utf-8", newline="\n").write(content)
    print("wrote", relpath)


# ---------------------------------------------------------------------------
# Guides
# ---------------------------------------------------------------------------

GUIDES = []

GUIDES.append(dict(
    slug="guides/what-is-a-bacnet-points-list",
    title="What is a BACnet IP points list? | Easy BACnet",
    question="What is a BACnet IP points list?",
    description="A BACnet IP points list inventories every object a device exposes: type, instance, name, present value and units. What it contains and why.",
    answer_html="""<p>A BACnet IP points list is a spreadsheet of the data objects your
    controllers expose on the network. Each row is one point (a sensor reading, a
    setpoint, a command or a status) identified by the device it lives on, its
    <em>object type</em> (Analog Input, Binary Output and so on) and its <em>instance
    number</em>, usually with the point name, present value and units. Integrators,
    analytics vendors and new head-end contractors ask for it before they map
    anything.</p>""",
    body_html="""
  <h2>What a point is</h2>
  <p>BACnet models a controller as a set of <strong>objects</strong>, and each object
  has properties. The one most people care about is <code>Present_Value</code>: what
  the point reads or is commanded to right now. A packaged RTU controller might
  expose sixty to a hundred objects: supply air temp, fan status, economizer damper
  position, occupancy, a handful of setpoints, and a pile of internal values only the
  manufacturer's tech will ever look at.</p>
{{fig:objects}}
  <p>A point is addressed by its type plus instance. Analog Input 3 and Binary Input
  3 are different points on the same controller. That pair, together with the device
  instance, is what an integrator maps, so a list that only gives names isn't much
  use to them.</p>

  <h2>What a points list contains</h2>
  <p>A usable points list has at least these columns:</p>
  <table>
    <tr><th>Column</th><th>Why it matters</th></tr>
    <tr><td>Device ID (instance)</td><td>Which controller the point lives on. Must be unique across the whole BACnet internetwork.</td></tr>
    <tr><td>Device name / IP address</td><td>How a person and a machine find the controller. MS/TP devices behind a router show the router's IP plus a network number and MAC.</td></tr>
    <tr><td>Object type</td><td>Analog Input, Binary Value, Multi-State Output, etc. Tells you the data type and whether the point can be commanded.</td></tr>
    <tr><td>Object instance</td><td>The number within that type. Type plus instance is the point's address on the device.</td></tr>
    <tr><td>Point name</td><td>The <code>Object_Name</code> property, e.g. <code>RTU-3 SA-T</code> or <code>VAV-2-14 ZN-T</code>. Often the only clue to what the point does.</td></tr>
    <tr><td>Present value</td><td>What it reads right now. Shows the point is live and lets the reader sanity-check the units.</td></tr>
    <tr><td>Units</td><td>&deg;F, %, CFM, in. W.C. A number without units is a guess.</td></tr>
    <tr><td>Status flags</td><td>In alarm, fault, overridden, out of service. Tells you whether to trust the value.</td></tr>
  </table>

  <h2>The object types you'll see most</h2>
  <ul>
    <li><strong>Analog</strong> (Input, Output, Value): temperatures, pressures,
    valve and damper positions, setpoints.</li>
    <li><strong>Binary</strong> (Input, Output, Value): fan status, start/stop
    commands, enable flags, alarm contacts.</li>
    <li><strong>Multi-state</strong> (Input, Output, Value): a short list of named
    states, such as Off / Low / High or Occupied / Unoccupied / Standby.</li>
  </ul>
  <p>Roughly, <em>Input</em> is a wired sensor, <em>Output</em> a wired
  actuator and <em>Value</em> a software point, though gateways and equipment
  controllers bend that rule often. Outputs and many Values can be commanded; see
  <a href="bacnet-priority-and-stuck-overrides.html">BACnet priority and stuck overrides</a>
  before anyone writes to one.</p>

  <h2>Why people ask for one</h2>
  <ul>
    <li><strong>Integration.</strong> An analytics or FDD platform, a metering or
    tenant billing system, or a new head-end needs to know what exists before it can
    map anything.</li>
    <li><strong>Commissioning and troubleshooting.</strong> Checking the list against
    the sequence of operations turns up the sensor that was never wired or the point
    that's been out of service since startup.</li>
    <li><strong>Turnover.</strong> When a building changes owners or controls
    contractors, the points list is the closest thing to a map of the system.</li>
  </ul>

  <p>If someone has asked you for one, see
  <a href="vendor-asking-for-bacnet-information.html">what to send when a vendor
  asks for your BACnet information</a>. To pull one from a live system, see
  <a href="how-to-find-your-bacnet-points-list.html">how to find your BACnet IP points list</a>.
  For packaged equipment, the manufacturer's own list is often in our
  <a href="../bacnet-points-lists/index.html">free points list library</a>.</p>
""",
    related=[
        ("bacnet-points-lists/index", "Free BACnet points lists by manufacturer"),
        ("guides/how-to-find-your-bacnet-points-list", "How do I find my BACnet IP points list?"),
        ("guides/vendor-asking-for-bacnet-information", "A vendor asked for my BACnet information &mdash; what do I send?"),
        ("guides/bacnet-object-types-explained", "BACnet object types explained"),
        ("guides/bacnet-engineering-units-explained", "What do the units on a BACnet point mean?"),
    ],
))

GUIDES.append(dict(
    slug="guides/how-to-find-your-bacnet-points-list",
    updated="2026-11-27",
    title="How do I find my BACnet IP points list? | Easy BACnet",
    question="How do I find my BACnet IP points list?",
    description="Five ways to get a BACnet IP points list: contractor submittals, a BMS export, the manufacturer's published list, a network scan, or reading Object_List.",
    answer_html="""<p>Five routes, roughly easiest first: ask your controls contractor
    for the submittals or as-builts, export a point report from the BMS head-end,
    look up the manufacturer's published list for the equipment, scan the network with a
    BACnet IP discovery tool, or read the <code>Object_List</code> property from each
    controller yourself. A scan is the one that shows what's actually on the network today
    rather than what was drawn up at the start of the job.</p>""",
    body_html="""
  <h2>1. Ask the controls contractor</h2>
  <p>Whoever installed or services the BAS usually has a points list in the
  submittals or as-built package, often as a spreadsheet. When it exists it's the
  quickest answer. Two catches: it describes the design, which isn't always what got
  installed, and it goes stale the first time someone adds a VAV or swaps a
  controller.</p>

  <h2>2. Export from the BMS head-end</h2>
  <p>Niagara (a JACE or Supervisor), Metasys, Desigo CC, EcoStruxure Building
  Operation, WebCTRL and the rest can all produce a point report or database export.
  Look under reports or the database/point manager views, not the graphics. You get
  what the head-end has mapped, which is usually a subset: anything nobody brought
  into the front end won't be there.</p>

  <h2>3. Look up the manufacturer's list</h2>
  <p>Packaged equipment (rooftops, chillers, boilers, VRF gateways, drives) ships with a
  fixed object list that the manufacturer publishes, usually in an integration guide
  rather than anything called a points list. It tells you what each instance means, which
  a scan can't. Our <a href="../bacnet-points-lists/index.html">free points list
  library</a> has hundreds of them searchable by model or controller; see
  <a href="find-bacnet-points-list-for-your-equipment.html">finding the points list for
  your equipment</a> for what to search for when it isn't there.</p>

  <h2>4. Scan the network</h2>
  <p>A scanning tool finds every BACnet IP device on the network you're connected to,
  then reads each one's list of points. It finds the undocumented controllers too.</p>
  <p>You need:</p>
  <ul>
    <li>A connection on <strong>the same IP subnet</strong> as the controllers
    (typically a port on the controls switch or BAS VLAN), or a BBMD that will accept
    you as a foreign device.</li>
    <li>UDP port <strong>47808</strong> (0xBAC0) open between you and the devices.
    Some sites run a second BACnet network on 47809 or nearby.</li>
    <li>Permission. A scan only reads, but it's still someone's production control
    system.</li>
  </ul>

  <p><a href="../index.html">Easy BACnet</a> does this from an Android phone. Plug a
  USB-C Ethernet adapter into the controls switch (or join the controls Wi-Fi if the
  site has one), tap <strong>Scan for Devices</strong>, then <strong>Export
  Results</strong>. It reads every point on each device it found and builds an Excel
  spreadsheet (<code>.xlsx</code>) you can email from the phone. {{ADAPTER}}</p>

  <h2>5. Read Object_List directly</h2>
  <p>If you're writing your own tooling: every device object has an
  <code>Object_List</code> property (property ID 76) listing every object on that
  device. Read array index 0 to get the count, then each index in turn, then
  <code>Object_Name</code> (77) and <code>Present_Value</code> (85) for each object you
  care about.</p>

  <p>Reading index by index matters. Plenty of controllers and gateways don't support
  segmentation, so asking for the whole <code>Object_List</code> in one read fails
  once the list is too big for a single packet. A few devices reject the indexed
  read, so it's worth falling back to the whole-array read when that happens. Easy
  BACnet does both, and stops auto-loading at 2,000 objects on very large devices.</p>

  <h2>If the scan finds nothing</h2>
  <p>That's common. Start by confirming your phone or laptop is on the same network as
  the controllers before looking at the controllers themselves; the steps are in
  <a href="why-cant-i-find-my-bacnet-devices.html">why can't I find my BACnet IP devices</a>.</p>
""",
    related=[
        ("bacnet-points-lists/index", "Free BACnet points lists by manufacturer"),
        ("guides/what-is-a-bacnet-points-list", "What is a BACnet IP points list?"),
        ("guides/find-bacnet-points-list-for-your-equipment", "How do I find the BACnet points list for my equipment?"),
        ("guides/why-cant-i-find-my-bacnet-devices", "Why can't I find my BACnet IP devices?"),
        ("guides/vendor-asking-for-bacnet-information", "A vendor asked for my BACnet information &mdash; what do I send?"),
    ],
))

GUIDES.append(dict(
    slug="guides/find-bacnet-points-list-for-your-equipment",
    title="Find a BACnet Points List by Equipment Model | Easy BACnet",
    question="How do I find the BACnet points list for my equipment?",
    description="Where a manufacturer's BACnet points list hides, how to tell which controller you have, and how to check the list against the live unit before mapping.",
    answer_html="""<p>Work out which <strong>controller</strong> the unit has, not just the
    unit model, because the points list belongs to the controller. Then look for that
    controller's integration guide or protocol document, not the brochure or the IOM
    front section. Our <a href="../bacnet-points-lists/index.html">free points list
    library</a> already has hundreds of them re-typed, searchable by model, controller or
    document number. Whatever list you end up with, check it against the live unit
    before you map anything.</p>""",
    body_html="""
  <h2>1. Identify the controller, not just the unit</h2>
  <p>The same rooftop or chiller can ship with different controllers, and each one
  has its own object list. A Carrier 48/50LC can have SystemVu or, on the VAV "B"
  models, a VAV-RTU Open board. The two lists share almost nothing. Get these off the
  unit before you start searching:</p>
  <ul>
    <li><strong>Full model number</strong> from the nameplate, including the
    revision or vintage letter. Daikin and York lists change between vintages.</li>
    <li><strong>Controller name</strong> from the board, the display or the start-up
    sheet: SystemVu, Symbio 800, MicroTech, UPC Open, Prodigy, CORE and so on.</li>
    <li><strong>Firmware or software version</strong> if the display shows it. Newer
    software often adds points, and sometimes renumbers them.</li>
    <li><strong>Any gateway</strong> between the unit and the network. If BACnet
    comes from a ProtoNode, an Intesis box or a VRF gateway, the list belongs to that
    gateway and often numbers points per unit.</li>
  </ul>

  <h2>2. Search the library first</h2>
  <p>The <a href="../bacnet-points-lists/index.html">BACnet points list library</a>
  covers everything from rooftops and chillers to VAV boxes, boilers, drives,
  humidifiers and meters. Type a model number, a controller name or a manufacturer
  document number into the search box. Other names a product is sold under are
  searchable too, so <code>48LC</code>, <code>SystemVu</code> and
  <code>S-VU-LC-4-26-06T</code> all land on the same list. You can also browse by
  manufacturer or by <a href="../bacnet-points-lists/equipment/rooftop-ahu-doas/index.html">equipment type</a>.</p>
  <p>Each list page gives you:</p>
  <ul>
    <li>Every object with its type, instance, name, units and read/write access,
    filterable by object type and access.</li>
    <li>A short set of <strong>minimum points to map</strong> (enable, mode,
    setpoints, key temperatures, alarm), plus notes on network setup and things
    that catch integrators out.</li>
    <li>An <strong>object ID lookup</strong>, handy when a front end shows you only
    <code>AV 7012</code> and you need to know what it is.</li>
    <li>Downloads as CSV and as an EDE file for tools that import one.</li>
    <li>A link straight to the manufacturer's own PDF, so you can check the source.</li>
  </ul>

  <h2>3. If it isn't there, know what the document is called</h2>
  <p>Manufacturers rarely call it a "points list". Search their documentation site
  for these instead:</p>
  <table>
    <tr><th>Look for</th><th>Where you'll see it</th></tr>
    <tr><td>Integration guide</td><td>Carrier i-Vu Open controllers, Trane Tracer and Symbio, many gateways.</td></tr>
    <tr><td>Protocol information / protocol data</td><td>Daikin Applied (ED 15xxx and ED 19xxx documents).</td></tr>
    <tr><td>Appendix in the controls or start-up manual</td><td>Packaged rooftops: the table is often hundreds of pages in, titled "BACnet Points List".</td></tr>
    <tr><td>Start-up guide for a ProtoNode or FieldServer</td><td>Boilers, water heaters, pumps and lighting panels that use an add-on gateway.</td></tr>
    <tr><td>Object list / data point list</td><td>European makers, often in the BMS or communication manual.</td></tr>
  </table>
  <p>A <strong>PICS</strong> (Protocol Implementation Conformance Statement) is not a
  points list. It says which BACnet services and object types the device supports,
  usually with no instance numbers (see <a href="bacnet-pics-explained.html">how to
  read a PICS</a>). If the manufacturer only publishes a PICS, the device itself is your
  list: scan it.</p>
  <p>If you call the rep, ask for the "BACnet integration guide" for the exact
  controller and software version. You'll get the right document faster than asking
  for "the points".</p>

  <h2>4. Check the list against the live unit</h2>
  <p>A published list tells you what the controller <em>can</em> expose. The unit on
  the roof exposes what was ordered and configured. Points for options that aren't
  installed are often missing or out of service, and some controllers switch between
  English and metric units with a single setting.</p>
  <p><a href="../index.html">Easy BACnet</a> does this check from an Android phone.
  Connect to the controls network, scan, open the device and you'll see every object
  it actually has, with live values. Compare that with the published list, then
  export the result to a spreadsheet for whoever is doing the mapping. If the scan
  finds nothing, see <a href="why-cant-i-find-my-bacnet-devices.html">why can't I find
  my BACnet IP devices</a>.</p>

  <h2>Things that trip people up</h2>
  <ul>
    <li><strong>Wrong revision.</strong> Match the document's software version to the
    unit's. A newer list on an older controller shows points that don't exist.</li>
    <li><strong>Gateway formulas.</strong> Multi-unit gateways (VRF, boiler cascades,
    ProtoNodes) number each unit's points with a formula. The document prints one
    unit; work out the rest from the formula, not by guessing.</li>
    <li><strong>Network inputs need refreshing.</strong> Many controllers drop a
    BMS-written value back to its own default if it isn't rewritten within a
    timeout. The library notes say so where the manufacturer documents it.</li>
    <li><strong>Writing is not free.</strong> Read
    <a href="is-it-safe-to-write-to-bacnet.html">is it safe to write to BACnet</a>
    before commanding anything off a list you just found.</li>
  </ul>
""",
    related=[
        ("bacnet-points-lists/index", "Free BACnet points lists by manufacturer"),
        ("guides/what-is-a-bacnet-points-list", "What is a BACnet IP points list?"),
        ("guides/how-to-find-your-bacnet-points-list", "How do I find my BACnet IP points list?"),
        ("guides/vendor-asking-for-bacnet-information", "A vendor asked for my BACnet information &mdash; what do I send?"),
    ],
))

GUIDES.append(dict(
    slug="guides/vendor-asking-for-bacnet-information",
    title="What BACnet info to send a vendor | Easy BACnet",
    question="A vendor asked for my BACnet information &mdash; what do I send them?",
    description="What to hand a vendor or integrator who asks for your BACnet details: device IDs, IPs, a full points list, and how to export it as a spreadsheet.",
    answer_html="""<p>Usually four things: a <strong>points list</strong> (device,
    object type, instance and name for each point), the <strong>device instances and
    IP addresses</strong> of the controllers, the <strong>network layout</strong>
    (subnets, BACnet routers, MS/TP trunks, any BBMD), and whether they're getting
    <strong>read-only or read-write</strong> access. An export from a network scan
    covers the first two.</p>""",
    body_html="""
  <h2>The checklist</h2>
  <ol>
    <li><strong>Points list.</strong> Device, object type, object instance, point
    name, current value and units. This is most of what they need. See
    <a href="what-is-a-bacnet-points-list.html">what a points list is</a> and
    <a href="how-to-find-your-bacnet-points-list.html">how to produce one</a>.</li>

    <li><strong>Device instances.</strong> Every BACnet device has a Device ID that
    should be unique on the site. Integrators map by that number, so a list of names
    alone will come straight back to you.</li>

    <li><strong>IP addresses and port.</strong> Which subnet the controllers are on
    (say 10.20.30.0/24) and whether they use the standard UDP 47808.</li>

    <li><strong>Topology.</strong> Is everything on one IP subnet, or are some
    devices on MS/TP trunks behind BACnet routers? Is there a BBMD, and at what
    address? If the vendor's gateway or VPN lands on a different subnet, this decides
    whether their discovery works.</li>

    <li><strong>Access.</strong> Say plainly whether they get read-only or will be
    commanding points. If they'll write, agree on the priority they use up front.
    Integrations writing at the wrong priority, and never releasing, are a common
    source of stuck equipment. See
    <a href="bacnet-priority-and-stuck-overrides.html">BACnet priority and stuck overrides</a>.</li>

    <li><strong>A contact.</strong> Whoever maintains the controls, so the vendor
    can ask what <code>AHU1_MAD_O</code> means instead of guessing.</li>
  </ol>

  <h2>The fastest way to produce it</h2>
  <p>If your documentation is current, send it. If not, a scan gets you items 1 and 2
  in a few minutes. With <a href="../index.html">Easy BACnet</a>, connect the phone to
  the controls network, scan, export, and email the Excel file (<code>.xlsx</code>) to
  the vendor. The export has a device summary on top, then one row per point with
  Device ID, Device Name, Device IP, Object Type, Object Number, Point Name, Present
  Value, Units and Status.</p>

  <h2>Things to watch</h2>
  <ul>
    <li><strong>Don't put the controls network on the internet</strong> to make a
    vendor's life easier. If they need remote access, give them a VPN account you can
    shut off.</li>
    <li><strong>Send it to a person.</strong> A points list isn't secret on its own,
    but together with remote access it's a full description of what can be
    commanded. Email a named contact, not a shared inbox.</li>
    <li><strong>Treat write access as a scheduled job.</strong> Read-only
    integration is low risk. Commanding a live plant deserves a window and someone on
    site.</li>
    <li><strong>Check for duplicate Device IDs first.</strong> Two devices with the
    same instance will break the vendor's mapping and cost a site visit. Easy BACnet
    warns about duplicates after a scan.</li>
  </ul>

  <h2>A reply template</h2>
  <pre><code>Attached is a points list (Excel) from a live scan on [date].
It covers [N] BACnet IP devices on subnet [10.20.30.0/24], UDP 47808.

Columns: Device ID, Device Name, Device IP, Object Type,
Object Number, Point Name, Present Value, Units, Status.

Topology: [all devices on one IP subnet] / [VAV controllers
20101-20124 are on MS/TP network 201 behind the router at 10.20.30.5].

Access: read-only for now. If you need write access, we'll schedule
a window and agree on a priority.

Technical contact: [name, email].</code></pre>
""",
    related=[
        ("bacnet-points-lists/index", "Free BACnet points lists by manufacturer"),
        ("guides/what-is-a-bacnet-points-list", "What is a BACnet IP points list?"),
        ("guides/how-to-find-your-bacnet-points-list", "How do I find my BACnet IP points list?"),
        ("guides/bacnet-device-id-explained", "What is a BACnet Device ID?"),
        ("guides/bacnet-vs-modbus", "BACnet vs Modbus — what is the difference?"),
        ("guides/bacnet-glossary", "BACnet glossary: what do all the terms mean?"),
    ],
))

GUIDES.append(dict(
    slug="guides/why-cant-i-find-my-bacnet-devices",
    updated="2026-11-27",
    title="Why can't I find my BACnet IP devices? | Easy BACnet",
    question="Why can't I find my BACnet IP devices?",
    description="Why a BACnet IP scan finds nothing, in plain terms: usually the wrong network, or BACnet IP is turned off in the device. How to tell which and fix it.",
    answer_html="""<p>Usually because your phone isn't on the same network as the
    equipment. A scan can only see devices on the network you're connected to, and
    building controls often have their own separate network, not the office or guest
    Wi-Fi. So first make sure you're on the right one. If you are, check that BACnet
    IP is actually turned on in the device, because some ship with it off. A quick ping
    tells the two apart: if the device answers a ping but not a scan, BACnet IP is
    probably off. If it doesn't answer at all, you're probably on the wrong
    network.</p>""",
    body_html="""
  <h2>Check these in order</h2>
{{fig:scanflow}}
  <h3>1. Are you on the right network?</h3>
  <p>Your phone has to be on the same network as the equipment. Building controls
  usually have their own network, separate from the office and guest Wi-Fi, so being
  on the building's Wi-Fi isn't enough. Ask whoever runs the site which network the
  controls are on. If there's no controls Wi-Fi, plug in: a USB-C Ethernet adapter
  into a spare port on the controls switch (often inside the JACE or supervisory
  panel) gets you there. {{ADAPTER}}</p>
  <p>A quick check: Easy BACnet shows your phone's IP address on the scan screen.
  Compare it with a controller's IP from its label, its display or the site drawings.
  On most sites the first three numbers should match: a phone on 10.20.30.250 can find
  a controller on 10.20.30.41, but not one on 192.168.1.41. An address starting
  <code>169.254</code> means the network didn't hand you an address at all, which is
  common on controls networks; you'll need a static address from the controls
  contractor. See <a href="subnets.html">what is a subnet, and why doesn't the switch
  give me the right one?</a></p>

  <h3>2. Is BACnet IP turned on in the device?</h3>
  <p>Plenty of controllers ship with BACnet IP switched off, or set up for MS/TP
  wiring only. In the device's setup (its web page, display or the manufacturer's
  tool), check that BACnet IP is enabled, that it uses the standard port 47808, and
  that it has a Device ID. If you don't have access to that, it's a job for the
  controls contractor.</p>

  <h3>3. Does the device answer a ping?</h3>
  <p>Easy BACnet has a ping tool right on the "No devices found" screen: type the
  controller's IP address and tap <strong>Ping</strong>.</p>
  <ul>
    <li><strong>It answers:</strong> the network is fine. The problem is the device
    itself, so check step 2.</li>
    <li><strong>No answer:</strong> you're probably on the wrong network (step 1), or
    the device is switched off or unplugged. Some devices ignore ping, so also check
    its power and the link light on its network port.</li>
  </ul>
  <p>More on this in <a href="is-my-bacnet-device-online-ping-test.html">is my BACnet
  device online?</a></p>

  <h3>4. Is it on a different subnet?</h3>
  <p>If the ping worked but the device's address doesn't match your phone's (step 1),
  a normal scan can't reach it. Use <strong>Add device by IP&hellip;</strong> to go
  straight to it, or enter the site's BBMD if it has one (see below).</p>

  <h3>Still nothing?</h3>
  <p>Some Wi-Fi networks block the kind of traffic a scan uses, or have a firewall
  between networks. If Easy BACnet says devices <em>only answered when contacted
  directly</em>, that's what is happening, and a wired connection on the controls
  switch fixes it. Otherwise, it's time to call IT or the controls contractor with
  your phone's IP address.</p>

  <h2>If you find some devices but not others</h2>
  <ul>
    <li><strong>They're on another subnet.</strong> The ones you found share your
    subnet; the missing ones are behind a router. Add one by IP, or register with the
    site's BBMD (below).</li>
    <li><strong>A whole MS/TP trunk is missing.</strong> MS/TP devices answer through
    their BACnet router, showing a network number and MAC instead of their own IP. If
    every device on a trunk is missing, look at the router or the trunk itself
    (wiring, baud rate, a duplicate MAC). That's a controls job.</li>
    <li><strong>The device is down.</strong> Check power and the link light first.</li>
    <li><strong>Two devices share a Device ID.</strong> One can seem to vanish, or the
    two trade places between scans. Easy BACnet warns about duplicates after a scan.
    See <a href="duplicate-bacnet-device-id.html">duplicate Device IDs</a>.</li>
  </ul>

  <h2>If a device shows no name or no points</h2>
  <p>It answered the scan, but reading its details is failing or slow. Give a large
  controller a minute, then back out and open it again. A device behind a busy
  MS/TP router can take a while. If the scan marks it <em>needs commissioning</em>,
  it's reporting Device ID 4194303, which isn't a valid ID, and it needs setting up
  before anything can address it reliably.</p>

  <h2>Reaching devices on another subnet</h2>
  <p>Two options in the menu (three dots, top right):</p>
  <ul>
    <li><strong>Add device by IP&hellip;</strong> contacts one controller directly. It
    goes straight to that address, so it works across routers as long as the phone can
    reach it (a ping is a quick way to check).</li>
    <li><strong>BBMD for remote networks&hellip;</strong> registers the phone with the
    site's BBMD as a foreign device so scans reach the subnets it serves. Get the
    BBMD's address from whoever manages the controls network.</li>
  </ul>
""",
    related=[
        ("guides/subnets", "What is a subnet, and why doesn&rsquo;t the switch give me the right one?"),
        ("guides/how-to-find-your-bacnet-points-list", "How do I find my BACnet IP points list?"),
        ("guides/bacnet-device-id-explained", "What is a BACnet Device ID?"),
        ("guides/test-bacnet-device-without-bms", "How do I test a BACnet IP device without a BMS?"),
    ],
))

GUIDES.append(dict(
    slug="guides/usb-ethernet-adapter-for-bacnet",
    title="Which USB-C Ethernet Adapter Works for BACnet IP?",
    updated="2026-11-27",
    question="Which USB-C Ethernet adapter works with Easy BACnet?",
    description="The USB-C Ethernet adapter we test Easy BACnet with, which adapter chips Android phones usually support, and how to check you landed on the controls network.",
    answer_html="""<p>We test Easy BACnet with the
    <a href="%(url)s" rel="nofollow noopener" target="_blank">%(name)s</a>. Most adapters
    built on a Realtek (RTL8152, RTL8153, RTL8156) or ASIX (AX88179, AX88772) chip work too,
    because most Android phones include drivers for those. Your phone has to recognize the
    adapter, though: when it does, the app's network card says <em>Ethernet (USB
    adapter)</em>. Plugging in only gets you a link. You still need an IP address on the same
    network as the controllers.</p>""" % dict(url=ADAPTER_URL, name=ADAPTER_NAME),
    body_html="""
  <h2>Tested adapters</h2>
  <table>
    <tr><th>Adapter</th><th>Chip</th><th>Phone</th><th>Result</th></tr>
    <tr><td><a href="%(url)s" rel="nofollow noopener" target="_blank">%(name)s</a></td><td>ASIX AX88179A</td><td>Google Pixel 9 Pro XL</td><td>Works: scan, points, writes, remotes, control panels and the Device Emulator all ran over the cable</td></tr>
  </table>
  <p>We add adapters to this table as we test them.</p>

  <h2>Will my adapter work?</h2>
  <p>It depends on the phone more than the app. Android only sees an adapter if the phone
  ships with a driver for the chip inside it, and you can't add one yourself. Easy BACnet
  uses whatever wired connection Android gives it, so if your phone recognizes the adapter,
  the app works with it.</p>
  <ul>
    <li><strong>Usually fine:</strong> adapters with a Realtek RTL8152 / RTL8153 / RTL8156 or
    ASIX AX88179 / AX88772 chip. Most name-brand USB-C Ethernet adapters and the Ethernet
    port on most USB-C hubs use one of these. The product listing usually names the chip.</li>
    <li><strong>Often not:</strong> very cheap adapters with less common chips (for example
    CoreChip SR9900 or Davicom DM9601). Many phones have no driver for them.</li>
    <li><strong>Check before site day.</strong> Plug it in at home or the office and look at
    the network card in Easy BACnet. <em>Ethernet (USB adapter)</em> means the phone
    accepted it. Still showing Wi-Fi with the cable in means it didn't.</li>
  </ul>

  <h2>Plugged in is not the same as on the network</h2>
  <p>A link light on the switch only means the cable is connected. Which network you land
  on depends on the port's VLAN and the IP address you get. Many buildings run the office,
  cameras, guest Wi-Fi and controls on one switch, on separate networks. A scan only finds
  devices on the network the phone is actually on.</p>
  <p>The quick check: Easy BACnet shows the phone's IP address on the network card.
  Compare it with a controller's address from its label, display or the drawings. On most
  sites the first three numbers should match (phone 10.20.30.250, controller 10.20.30.12).
  If they don't, you're on the wrong network. See <a href="subnets.html">what is a subnet,
  and why doesn't the switch give me the right one?</a></p>

  <h2>Getting an IP address</h2>
  <p>If the controls network has DHCP, the phone gets an address by itself within a few
  seconds. Many controls networks don't. Then you need a free static address in the
  controls range from the controls contractor, and a phone that lets you set one on a USB
  Ethernet adapter. Not every Android phone does, so check yours before you go. If the
  app says <em>Ethernet has no IP address</em>, this is why.</p>

  <h2>What to expect when you plug in</h2>
  <ul>
    <li>Some phones drop Wi-Fi while the adapter is in. That's normal, and Easy BACnet uses
    the wired connection first anyway.</li>
    <li>An Ethernet adapter gets you onto BACnet IP. It doesn't connect to an MS/TP (RS-485)
    trunk; for that the app uses a USB RS-485 adapter instead. See
    <a href="usb-rs485-adapter-for-bacnet-mstp.html">USB RS-485 adapter for BACnet MS/TP</a>.</li>
    <li>Your phone has one USB-C port, so it can't charge while the adapter is in, unless you use
    a hub with power pass-through.</li>
  </ul>""" % dict(url=ADAPTER_URL, name=ADAPTER_NAME),
    related=[
        ("guides/subnets", "Why am I on the wrong network even though I'm plugged into the switch?"),
        ("guides/why-cant-i-find-my-bacnet-devices", "Why can't I find my BACnet IP devices?"),
        ("guides/how-to-use-easy-bacnet", "How do I scan for my BACnet points list?"),
    ],
))

GUIDES.append(dict(
    slug="guides/usb-rs485-adapter-for-bacnet-mstp",
    title="USB RS-485 adapter for BACnet MS/TP | Easy BACnet",
    published="2026-12-03",
    updated="2026-12-03",
    question="Which USB RS-485 adapter works for BACnet MS/TP with Easy BACnet?",
    description="Wire your phone straight to a BACnet MS/TP trunk with a USB RS-485 adapter: which chips the app supports, how to connect, and setting baud rate and MAC.",
    answer_html="""<p><a href="../index.html">Easy BACnet</a> can join a BACnet MS/TP trunk
    directly through a USB RS-485 adapter plugged into the phone. The app has drivers for
    adapters built on <strong>FTDI</strong>, <strong>Silicon Labs CP210x</strong>,
    <strong>WCH CH340/CH341</strong> and <strong>Prolific PL2303</strong> chips, plus standard
    USB serial (CDC-ACM) adapters; FTDI should work best. <strong>We have not tested any
    adapter on a real MS/TP trunk yet</strong>, so treat this as new and tell us how yours
    does. Plugging in only gets you on the wire: the phone still needs the trunk's baud rate
    and a free MS/TP address.</p>""",
    body_html="""
  <h2>Tested adapters</h2>
  <table>
    <tr><th>Adapter</th><th>Chip</th><th>Phone</th><th>Result</th></tr>
    <tr><td colspan="4">None yet. The app's MS/TP code has been checked against other BACnet
    stacks on a simulated wire, not on real hardware.</td></tr>
  </table>
  <p>We add adapters to this table as we test them. If you try one, email
  <a href="mailto:webmaster@easybacnet.com">webmaster@easybacnet.com</a> with the adapter,
  the phone and what happened.</p>

  <h2>Which adapter to get</h2>
  <ul>
    <li><strong>FTDI first.</strong> MS/TP passes a token between controllers on tight
    timing. The app sets an FTDI adapter's latency timer to 1&nbsp;ms, which is why FTDI-based
    adapters should keep up best. The product listing usually names the chip.</li>
    <li><strong>CP210x, CH340/CH341 and PL2303</strong> adapters are supported too. Many cheap
    no-name adapters use one of these.</li>
    <li><strong>USB-A adapters</strong> need a USB-C OTG adapter between them and the phone.
    The phone powers the adapter, so no extra supply is needed.</li>
    <li><strong>Check before site day.</strong> Plug it in with Easy BACnet open. A card that
    says <em>An RS-485 adapter is plugged in</em> means the app found it. Menu &rarr;
    <strong>RS-485 adapter (MS/TP)&hellip;</strong> shows <em>No USB RS-485 adapter found</em>
    if it didn't.</li>
  </ul>

  <h2>Wiring it to the trunk</h2>
  <ul>
    <li>Land on the trunk at a controller's MS/TP terminals or a spare drop, without
    opening the daisy chain. Opening it cuts off every controller past that point.</li>
    <li><strong>A/+ to A/+, B/&minus; to B/&minus;</strong>, and the reference/ground
    terminal if the adapter has one. Manufacturers label A and B the other way round often
    enough that swapping them is the first thing to try when nothing is heard.</li>
    <li>Some adapters have a 120&nbsp;&Omega; terminating resistor built in or on a
    jumper. A trunk is terminated at its two ends only, so leave the adapter's terminator off
    unless you are at an end that has none. See the
    <a href="bacnet-mstp-troubleshooting.html">MS/TP troubleshooting checklist</a>.</li>
  </ul>

  <h2>Connecting in the app</h2>
  <ol>
    <li>Menu &rarr; <strong>RS-485 adapter (MS/TP)&hellip;</strong>, in Easy BACnet Mode or
    Browser Mode.</li>
    <li>Leave <strong>Baud rate</strong> on <em>Auto-detect</em> and the phone's
    <strong>MS/TP address</strong> on <em>Auto</em> unless you know the values. Auto listens to
    the wire first to find its speed and an address nobody is using.</li>
    <li>Tap <strong>Connect</strong> and allow the phone to use the USB device when it
    asks. The app shows <em>On the RS-485 wire at &hellip; baud as MAC &hellip;</em>, and the
    RS-485 card lists the adapter, baud rate, the phone's MAC and the masters it hears.</li>
    <li>Scan as usual. MS/TP devices show <em>RS-485 MAC</em> and their address, and every
    screen (points, writes, remotes, control panels) works the same as over IP.</li>
    <li>Slave-only devices never answer a scan. In Easy BACnet Mode, menu &rarr; <strong>Add
    device by MS/TP address&hellip;</strong> takes one address, a range like 1-30 or a list.
    Each address that doesn't answer takes a second or two.</li>
    <li>Tap <strong>Disconnect</strong>, or unplug the adapter, and the app goes back to BACnet
    IP.</li>
  </ol>

  <h2>Wired in is not the same as on the trunk</h2>
  <p>Like a link light on a switch, a wired adapter only means you are connected. Every
  device on an MS/TP trunk shares one baud rate, and each one needs its own address. The
  phone has to fit in:</p>
  <ul>
    <li><strong>Baud rate.</strong> 38,400 and 76,800 are common; 9,600, 19,200 and 115,200
    turn up too. At the wrong speed the phone hears only garbage and the scan finds nothing.
    Auto-detect normally finds it; if you set it by hand, use the value from the drawings or a
    controller's settings.</li>
    <li><strong>MS/TP address (MAC).</strong> The phone needs a number no other device on the
    trunk uses. Two devices on one address knock each other off, and the app warns if it hears
    another device using its address. The address also has to be no higher than the other
    controllers' Max_Master (often 127), or nobody passes the phone the token: the app then
    says so, and a lower address fixes it.</li>
    <li><strong>One trunk at a time.</strong> You see the trunk you are wired to, not the
    other trunks on the router's other ports. Check the RS-485 card: <em>Masters heard</em>
    lists the controllers on this wire. <em>None yet</em> means you are not on the trunk:
    check the wiring, A and B, and the baud rate.</li>
  </ul>
  <div class="callout">
  <p>Joining a trunk adds a node to a live control network. Do it only on a site you are
  authorised to work on, and tell the controls contractor before you connect to a trunk
  their front end relies on.</p>
  </div>

  <h2>What to expect</h2>
  <ul>
    <li>MS/TP is slow next to IP. A scan can take up to about 20 seconds, and reading every
    point on a big trunk takes a while.</li>
    <li>Your phone has one USB-C port, so it can't charge while the adapter is in, unless you
    use a hub with power pass-through.</li>
    <li>If the trunk has a BACnet router onto IP, plugging into the controls switch with a
    <a href="usb-ethernet-adapter-for-bacnet.html">USB-C Ethernet adapter</a> is often the
    easier way in. See <a href="does-easy-bacnet-support-mstp-rs485.html">does Easy BACnet
    support MS/TP?</a></li>
  </ul>
""",
    related=[
        ("guides/does-easy-bacnet-support-mstp-rs485", "Does Easy BACnet support MS/TP or RS-485?"),
        ("guides/bacnet-mstp-troubleshooting", "BACnet MS/TP troubleshooting checklist"),
        ("guides/bacnet-mstp-vs-bacnet-ip", "BACnet MS/TP vs BACnet/IP"),
        ("guides/usb-ethernet-adapter-for-bacnet", "Which USB-C Ethernet adapter works with Easy BACnet?"),
    ],
))

GUIDES.append(dict(
    slug="guides/subnets",
    updated="2026-11-27",
    title="What is a subnet? BACnet/IP discovery | Easy BACnet",
    question="Why am I on the wrong network even though I'm plugged into the switch?",
    description="A switch port doesn't mean you're on the controls network. What a subnet is, why a port hands you the wrong one (VLANs, DHCP), and how to fix it.",
    answer_html="""<p>A cable in a switch only gets you a link. Which
    <strong>subnet</strong> you land on depends on the VLAN that port is assigned to and
    the IP address you end up with, from DHCP or set by hand. One managed switch often
    carries the office, cameras, guest Wi-Fi and controls on separate VLANs. BACnet IP
    discovery only reaches your own subnet, so on the wrong one a scan finds nothing
    even with the link light on.</p>""",
    body_html="""
  <h2>What a subnet is</h2>
  <p>A subnet is a group of addresses that can reach each other directly, without a
  router. On most sites you can tell by the IP address: <code>10.20.30.42</code> is on
  the 10.20.30.x network, and a device at <code>192.168.1.55</code> is on a different
  one. The two only talk through a router. A BACnet scan only covers your own subnet
  (unless the site has a BBMD to pass it on), so being on the wrong one means it finds
  nothing.</p>
{{fig:subnets}}

  <h2>Why being plugged in isn't enough</h2>
  <p>In commercial buildings the switches are managed. Each port is assigned to a
  VLAN, and each VLAN is usually its own subnet. The controls, offices, cameras and
  guest Wi-Fi can all share one switch. The port you picked decides where you land,
  and a link light only tells you the cable is good.</p>

  <h2>Common reasons you land on the wrong subnet</h2>
  <h3>1. The port is on a different VLAN</h3>
  <p>The most common one. The wall jack or switch port is on the office or guest
  VLAN. Use a port in the controls panel or JACE enclosure, or have IT move your port
  to the controls VLAN.</p>
  <h3>2. DHCP gave you an address from another network</h3>
  <p>If the VLAN you're on has DHCP, you get a perfectly good address on the wrong
  subnet.</p>
  <h3>3. No DHCP answered</h3>
  <p>Many controls networks have no DHCP server; every controller is set by hand.
  A phone or laptop expecting DHCP gives up after a while and picks a
  <code>169.254.x.x</code> address, which reaches nothing useful. That's your cue to
  set a static address on the controls subnet.</p>
  <h3>4. A leftover static IP</h3>
  <p>A laptop still set for the last job's controls network will sit on that
  address here and see nothing.</p>

  <h2>How to tell which subnet you're on</h2>
  <p>Easy BACnet shows the phone's IP address on the scan screen, for example
  <code>192.168.1.42</code>. Compare that with the controllers' addresses. If they're on <code>10.20.30.x</code> and you're on
  <code>192.168.1.x</code> or <code>169.254.x.x</code>, that's why nothing was
  found.</p>

  <h2>How to get onto the right subnet</h2>
  <ul>
    <li><strong>Use a controls switch port.</strong> Most controls panels and JACE
    enclosures have a small switch with a spare port. A USB-C Ethernet adapter on the
    phone gets you onto it. {{ADAPTER}}</li>
    <li><strong>Get an address.</strong> If the controls VLAN has DHCP you'll get one
    automatically. If not, ask the controls contractor for a free static IP address in
    that range (an address like 10.20.30.250 that nothing else uses). Not
    every Android phone lets you set a static IP on a USB Ethernet adapter, so check
    yours before you're on site; a laptop or small travel router set to the static
    address is a common workaround.</li>
    <li><strong>Ask about a BBMD.</strong> If the site has one, Easy BACnet can
    register with it from another subnet and discover through it.</li>
    <li><strong>Add a known device by IP.</strong> If a controller's address is
    reachable through a router, <strong>Add device by IP&hellip;</strong> in the menu
    goes straight to it.</li>
  </ul>

  <h2>What to tell IT or the controls contractor</h2>
  <p>Three things usually settle it quickly: the IP address Easy BACnet shows for the
  phone, the subnet the controllers should be on (if you know it), and which
  switch and port you're plugged into. That tells them straight away whether you're
  on the wrong VLAN.</p>
""",
    related=[
        ("guides/why-cant-i-find-my-bacnet-devices", "Why can't I find my BACnet IP devices?"),
        ("guides/who-to-call-it-hvac-or-controls", "Who do I call &mdash; IT, HVAC, or controls/BMS?"),
        ("guides/cant-find-what-im-looking-for", "What do I do if I can&rsquo;t find my BACnet devices?"),
    ],
))

GUIDES.append(dict(
    slug="guides/bacnet-priority-and-stuck-overrides",
    title="BACnet priority array and stuck overrides | Easy BACnet",
    question="Why is my BACnet point stuck, and how do I release an override?",
    description="How the BACnet priority array works, why a commanded point stays commanded, and how to release an override by writing NULL at the same priority level.",
    answer_html="""<p>A value written to a commandable BACnet point is held at the
    priority it was written at until something releases it. It doesn't time out, and
    closing or disconnecting the tool that wrote it changes nothing. To release it,
    write <code>NULL</code> to <code>Present_Value</code> at the <em>same priority</em>
    that's holding the point. Control then drops to the next occupied priority, or to
    <code>Relinquish_Default</code> if nothing else is commanding it.</p>""",
    body_html="""
  <h2>How the priority array works</h2>
  <p>Commandable objects have a <code>Priority_Array</code> of 16 slots. Analog,
  Binary and Multi-state Outputs are always commandable; the matching Value objects
  often are, but not always. Slot 1 is highest, 16 lowest. <code>Present_Value</code>
  is whatever sits in the lowest-numbered slot that isn't NULL. When every slot is
  empty the object uses <code>Relinquish_Default</code>.</p>
{{fig:priority}}
  <table>
    <tr><th>Priority</th><th>Standard meaning</th></tr>
    <tr><td>1</td><td>Manual Life Safety</td></tr>
    <tr><td>2</td><td>Automatic Life Safety</td></tr>
    <tr><td>5</td><td>Critical Equipment Control</td></tr>
    <tr><td>6</td><td>Minimum On/Off</td></tr>
    <tr><td>8</td><td>Manual Operator</td></tr>
    <tr><td>3, 4, 7, 9&ndash;16</td><td>Available; each vendor and integrator uses them their own way</td></tr>
  </table>

  <p>Outside the slots the standard names, which slot is used for what is decided
  site by site. The controls contractor or the building's controls standard sets it,
  and the head-end, the programs, the schedules and any integration usually each have
  their own. A WriteProperty that carries no priority goes to 16. Before anyone
  commands anything, find out from whoever manages the controls which slot is theirs
  to use.</p>

  <h2>Why the point is stuck</h2>
  <p>Someone wrote at a priority and never released it. The usual suspects:</p>
  <ul>
    <li>A tech overrode a point during a service call and never released it.</li>
    <li>A graphic has an override button but no obvious release.</li>
    <li>An integration that commands points stopped running and left its last value
    in place.</li>
  </ul>
  <p>Read the priority array to see which slot is active, then find out who uses
  that slot on this site; the controls contractor or the site's standard will know.
  The standard reserves 1 and 2 for life safety, 5 for critical equipment control and
  6 for minimum on/off, so if one of those is holding the point, find out why before
  anything is released.</p>
  <p>A related case: the program is still writing at its usual slot, but a higher
  slot is outranking it. The logic looks broken when it isn't. Clearing the higher
  slot puts it back in control.</p>

  <h2>How to release it</h2>
  <p>Write <code>NULL</code> to <code>Present_Value</code> at the priority holding the
  point. Writing a normal value at a lower priority doesn't help, because the higher
  slot still wins, and writing NULL to an empty slot does nothing. Then re-read the
  point and check it dropped to the next slot or to <code>Relinquish_Default</code>.</p>
{{fig:release}}

  <h2>Release before you leave</h2>
  <p>A damper commanded to 100% to stroke-test the actuator stays at 100% until
  someone clears it, and nothing tells the operator it's overridden unless they look
  at the status flags or priority array. Release everything you commanded before you
  leave site.</p>
  <p>In <a href="../index.html">Easy BACnet</a> the point screen shows
  <strong>Commanded At</strong> (the active priority and its value) and
  <strong>Falls Back To</strong> (the relinquish default). With Write mode on,
  <strong>Release to Auto</strong> writes NULL to a priority slot that is actually held:
  it starts on the one you last wrote (or the one in control) and lets you pick if several
  are held. The Easy BACnet Mode menu &rarr; <strong>Session write log</strong> lists
  every write and release since the app started, so you can check nothing was left
  behind.</p>
""",
    related=[
        ("guides/what-is-a-bacnet-points-list", "What is a BACnet IP points list?"),
        ("guides/bacnet-object-types-explained", "BACnet object types explained"),
        ("guides/vendor-asking-for-bacnet-information", "A vendor asked for my BACnet information &mdash; what do I send?"),
        ("guides/bacnet-write-access-denied", "What does BACnet 'Write Access Denied' mean, and how do I fix it?"),
        ("guides/bacnet-value-does-not-change-when-written", "Why doesn't my BACnet value change when I write to it?"),
        ("guides/bacnet-glossary", "BACnet glossary: what do all the terms mean?"),
    ],
))

GUIDES.append(dict(
    slug="guides/bacnet-object-types-explained",
    title="BACnet Object Types List: Type Numbers, AI/AO/AV/BI/BV",
    updated="2026-12-02",
    question="What do the BACnet object types mean?",
    description="Reference table of BACnet object types: Analog and Binary Input/Output/Value, Multi-state, Device, Schedule, Trend Log and the rest, with what each is for.",
    answer_html="""<p>BACnet describes everything in a controller as an
    <em>object</em>, and the type tells you what kind of data it holds and how it
    behaves. The ones you'll see on every job are <strong>Analog</strong> (numbers),
    <strong>Binary</strong> (two states) and <strong>Multi-state</strong> (a short list
    of named states), each in Input, Output and Value form. Roughly, Input is a sensor,
    Output drives something, and Value is a software point inside the controller.</p>""",
    body_html="""
  <p>Every type number, including the rare ones, is in the <a href="../bacnet-reference/object-types.html">BACnet object types list</a>.</p>
  <h2>The common types</h2>
  <table>
    <tr><th>#</th><th>Type</th><th>What it is</th></tr>
    <tr><td>0</td><td>Analog Input</td><td>A measured value: a temperature, pressure, flow, or a reading passed through from a drive or meter.</td></tr>
    <tr><td>1</td><td>Analog Output</td><td>An analog command: valve or damper position, fan speed reference.</td></tr>
    <tr><td>2</td><td>Analog Value</td><td>A number in the controller's logic: a setpoint, a calculated value, a tuning parameter.</td></tr>
    <tr><td>3</td><td>Binary Input</td><td>A two-state input: fan status, flow switch, filter or freezestat contact.</td></tr>
    <tr><td>4</td><td>Binary Output</td><td>A two-state command: a relay starting a fan or pump, a two-position valve.</td></tr>
    <tr><td>5</td><td>Binary Value</td><td>A two-state software point: an enable, an occupancy flag, a software alarm.</td></tr>
    <tr><td>6</td><td>Calendar</td><td>A list of dates (holidays) that schedules refer to. <a href="bacnet-trend-logs-and-schedules.html">View and edit one</a>.</td></tr>
    <tr><td>8</td><td>Device</td><td>The controller itself: name, vendor, model, firmware, and the <code>Object_List</code> of everything else.</td></tr>
    <tr><td>10</td><td>File</td><td>A file on the device, used by some vendors for programs, configuration or logs.</td></tr>
    <tr><td>12</td><td>Loop</td><td>A PID loop: setpoint, controlled variable, output and tuning.</td></tr>
    <tr><td>13</td><td>Multi-State Input</td><td>An input with named states, such as a drive's Run / Stop / Fault status.</td></tr>
    <tr><td>14</td><td>Multi-State Output</td><td>A command with named states: Off / Low / High.</td></tr>
    <tr><td>15</td><td>Notification Class</td><td>Where alarms are routed and who gets them.</td></tr>
    <tr><td>16</td><td>Program</td><td>A control program running on the device.</td></tr>
    <tr><td>17</td><td>Schedule</td><td>A weekly schedule with exceptions that writes to other points. <a href="bacnet-trend-logs-and-schedules.html">View and change one</a>.</td></tr>
    <tr><td>19</td><td>Multi-State Value</td><td>A software point with named states: Occupied / Unoccupied / Standby.</td></tr>
    <tr><td>20</td><td>Trend Log</td><td>Samples of another point, logged inside the controller. <a href="bacnet-trend-logs-and-schedules.html">Read one as a chart</a>.</td></tr>
    <tr><td>23</td><td>Accumulator</td><td>A running total, typically pulses from a utility meter.</td></tr>
  </table>
  <p>The numbers are the type codes sent on the wire. Type and instance are packed
  together into a 32-bit Object Identifier: 10 bits of type, 22 bits of instance. Our
  <a href="../bacnet-object-id-decoder.html">decoder tool</a> splits one apart.</p>
{{fig:objectid}}

  <h2>Input, Output, Value: what it means for writing</h2>
  <ul>
    <li><strong>Input</strong> objects follow their source. A write to
    <code>Present_Value</code> is normally refused (write access denied) unless
    <code>Out_Of_Service</code> is set true first, which disconnects the object from
    the sensor so you can simulate a reading. Handy during commissioning, and easy to
    forget to undo.</li>
    <li><strong>Output</strong> objects are always commandable through the priority
    array.</li>
    <li><strong>Value</strong> objects live in software. Many are commandable; others
    are plain writable values with no priority array, and some are read-only.</li>
  </ul>
  <p>The Input/Output/Value split is a convention, not a guarantee. A BACnet card on a
  VFD or a packaged unit controller may expose plenty of AIs and BIs that aren't wired
  sensors at all. See <a href="bacnet-priority-and-stuck-overrides.html">BACnet
  priority and stuck overrides</a> for what commandable means in practice.</p>

  <h2>How tools write an object address</h2>
  <p>A point is type plus instance, so Analog Input 4 and Binary Input 4 are two
  different points on the same controller. Tools write it as <code>AI:4</code>,
  <code>AI-4</code>, <code>AI 4</code> or <code>analog-input,4</code>; all the same
  thing.</p>
""",
    related=[
        ("guides/what-is-a-bacnet-points-list", "What is a BACnet IP points list?"),
        ("guides/bacnet-priority-and-stuck-overrides", "Why is my BACnet point stuck?"),
        ("guides/bacnet-engineering-units-explained", "What do the units on a BACnet point mean?"),
        ("guides/bacnet-glossary", "BACnet glossary: what do all the terms mean?"),
    ],
))

GUIDES.append(dict(
    slug="guides/bacnet-device-id-explained",
    title="BACnet Device ID (Instance): Range 0-4194302 and Duplicates",
    updated="2026-11-17",
    question="What is a BACnet Device ID, and why do duplicates matter?",
    description="A BACnet Device ID (device instance) is 0 to 4194302 and must be unique across the whole internetwork; 4194303 is the wildcard. How to find and fix duplicates.",
    answer_html="""<p>The Device ID, properly the <em>device instance number</em>, is a
    number from 0 to 4194302 that identifies one controller across the whole BACnet
    internetwork, not just its own subnet or MS/TP trunk. Integrators and head-ends
    map devices by this number rather than by name or IP, so it has to be unique.
    Two devices with the same ID cause confusing, intermittent problems. The value
    4194303 is reserved as a wildcard and isn't a valid Device ID.</p>""",
    body_html="""
  <h2>Why it exists</h2>
  <p>IP addresses change, names get edited, and MS/TP devices have no IP address of
  their own. The device instance is the identifier that stays put across the whole
  internetwork, including controllers behind routers on RS-485 trunks. When a vendor
  asks for your BACnet information, this is the number they're after.</p>

  <p>Every device reports its Device ID when it answers a scan, which is why a scan
  list shows it next to each device's name and IP address.</p>

  <h2>Why duplicates break things</h2>
  <p>The standard requires every Device ID on the internetwork to be unique. When two
  controllers share one:</p>
  <ul>
    <li>Discovery gets unpredictable. The head-end binds the ID to whichever device
    answered, and it may not be the same one next time.</li>
    <li>An integration mapped to that ID can read from, or write to, the wrong
    controller without any error.</li>
    <li>One device can seem to drop off the network, or the two trade places.</li>
  </ul>
  <p>Duplicates usually come from controllers loaded from the same template or
  backup, or a replacement controller that went in with the old unit's settings on
  another trunk. Check before you hand a points list to anyone. Easy BACnet flags any
  instance it sees at two different addresses as a <em>duplicate ID</em>.</p>

  <h2>4194303 and factory defaults</h2>
  <p>4194303 (0x3FFFFF, the largest 22-bit number) is reserved: a client uses it as a
  wildcard meaning &ldquo;whichever device I'm talking to&rdquo;, and a real device may
  not use it as its own ID. Factory defaults vary by vendor. Some ship as 0 or 1,
  some derive the ID from the MAC address or a serial number, and some MS/TP devices
  default to a number tied to their MAC. That's why a new controller can collide with
  another out of the box. If a device does report 4194303, it hasn't been set up
  properly; Easy BACnet marks it <em>needs commissioning</em>.</p>

  <h2>Choosing numbers</h2>
  <p>Most integrators use a scheme that encodes something useful. A common one for
  MS/TP is network number plus MAC: device 14 on network 201 becomes 20114. Others
  use building and floor, such as 21001&ndash;21099 for building 2, floor 1. Any scheme
  works if it's written down and actually unique. The sites that hurt are the ones
  where every contractor started at 1.</p>
""",
    related=[
        ("guides/vendor-asking-for-bacnet-information", "A vendor asked for my BACnet information &mdash; what do I send?"),
        ("guides/why-cant-i-find-my-bacnet-devices", "Why can't I find my BACnet IP devices?"),
        ("guides/bacnet-glossary", "BACnet glossary: what do all the terms mean?"),
    ],
))


# ---------------------------------------------------------------------------
# Index
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# How-to guides for the app itself (added 2026-09-15)
# ---------------------------------------------------------------------------

GUIDES.append(dict(
    slug="guides/how-to-use-easy-bacnet",
    title="How to Scan for Your BACnet Points List | Easy BACnet",
    updated="2026-12-02",
    question="How do I scan for my BACnet points list?",
    description="Step by step: get on the controls network, scan for BACnet IP devices, check their points, and share the whole lot as an Excel report from your phone.",
    answer_html="""<p>Get the phone onto the same network as the building controls
    (usually a USB-C Ethernet adapter into the controls switch), open the app and tap
    the <strong>Easy BACnet Mode</strong> card, tap <strong>Scan for Devices</strong>,
    let the scan finish, then tap <strong>Export Results</strong>. The app reads every
    point on every device it found, builds an Excel spreadsheet (<code>.xlsx</code>) and
    opens your phone's share sheet so you can email it or save it. Tap
    <strong>View Results</strong> instead if you want to look through the devices and
    points on the phone first.</p>""",
    body_html="""
  <h2>Before you start</h2>
  <ul>
    <li><strong>Get on the controls network.</strong> On most sites the BAS lives on
    its own VLAN or a flat network behind the supervisory controller, not on the
    office Wi-Fi. The usual way in is a USB-C Ethernet adapter plugged into a spare
    port on the controls switch (often in the JACE or supervisory panel), with a static
    IP in the controls range or DHCP if that VLAN has it. {{ADAPTER}} If the site has a Wi-Fi access
    point on the controls network, that works too. Guest Wi-Fi or mobile data will find
    nothing. See <a href="why-cant-i-find-my-bacnet-devices.html">why can't I find my
    BACnet devices?</a> if the scan comes back empty.</li>
    <li><strong>Get permission.</strong> BACnet IP itself has no login, so reading
    points needs no password, but you still need the owner's or IT's OK to plug into
    their network.</li>
    <li><strong>MS/TP (RS-485) devices</strong> show up when a BACnet router puts them on
    IP, or you can wire the phone to the trunk with a USB RS-485 adapter &mdash; see
    <a href="does-easy-bacnet-support-mstp-rs485.html">does Easy BACnet support
    MS/TP?</a></li>
  </ul>
{{fig:network}}

  <h2>Step 1 &mdash; Open Easy BACnet Mode</h2>
  <p>The first time you open the app it asks you to <strong>Choose your
  language</strong> (English, Espa&ntilde;ol, Deutsch, Fran&ccedil;ais, Portugu&ecirc;s
  or Thai) and to accept a short safety notice (<strong>I Agree</strong>). After that
  it opens on <em>Choose how you want to work today</em> with five cards:</p>
  <ul>
    <li><strong>Easy BACnet Mode</strong> &mdash; the scan, read and export flow
    this guide covers.</li>
    <li><strong>Browser Mode</strong> &mdash; a diagnostic view with routing and
    vendor detail: each device's trend logs as a chart, its schedules and holiday
    calendars (<a href="bacnet-trend-logs-and-schedules.html">guide</a>), and a tool to read any property of any object by
    number.</li>
    <li><strong>Custom Remotes</strong> &mdash; your own control screen for one device
    (<a href="how-to-build-a-custom-remote.html">guide</a>).</li>
    <li><strong>Control Panel Builder</strong> &mdash; one control screen for up to 32
    devices (<a href="how-to-build-a-control-panel.html">guide</a>).</li>
    <li><strong>Device Emulator</strong> &mdash; the phone answers as a BACnet IP device
    with the Device ID you choose and logs every write sent to it
    (<a href="bacnet-device-emulator-check-writes.html">guide</a>).</li>
  </ul>
  <p>Tap <strong>Easy BACnet Mode</strong>.</p>

  <h2>Step 2 &mdash; Scan</h2>
  <p>The scan screen shows the network your phone is on and its IP address, so you
  can check you're on the right one before you start. If the phone isn't on Wi-Fi or
  Ethernet at all, it tells you to connect first instead of scanning.</p>
  <p>Tap <strong>Scan for Devices</strong>. The app calls out to every BACnet IP
  device on your network and keeps asking, because a single call is easily missed,
  especially over Wi-Fi. It finishes a few seconds after the last device answers, or
  after about 30 seconds if nothing does. A counter shows the seconds elapsed
  and how many devices have answered; then it reads each device's name and model.
  Allow up to a minute on a big site.</p>
  <p>When it finishes you get a green banner &mdash; <em>Success! Found 6
  device(s)</em> &mdash; or a red one, <em>No devices found</em>. On success two
  buttons appear: <strong>View Results</strong> and <strong>Export Results</strong>.
  If it comes back red, the screen shows the network that was scanned, a short
  checklist and a ping tool to test a controller's IP address; see also
  <a href="cant-find-what-im-looking-for.html">what do I do if I can't find my
  BACnet devices?</a>.</p>
  <div class="callout">
  <p>The summary may warn about <strong>unconfigured devices</strong> or
  <strong>duplicate Device IDs</strong>. Unconfigured means the device answered with
  instance 4194303, the reserved wildcard number no commissioned device should use, so
  it was probably never given an ID. Duplicates mean two controllers share an ID. Both
  are commissioning problems to pass to whoever looks after the system. See
  <a href="bacnet-device-id-explained.html">BACnet Device IDs explained</a> and
  <a href="duplicate-bacnet-device-id.html">duplicate Device IDs</a>.</p>
  </div>

  <h3>Devices on another subnet</h3>
  <p>A scan only reaches your own subnet. For anything further away, open
  the menu (three dots, top right):</p>
  <ul>
    <li><strong>Add device by IP&hellip;</strong> &mdash; type the controller's
    <em>IP address or host name</em> and <em>UDP port</em> (47808 is standard) and tap
    <strong>Add</strong>.</li>
    <li><strong>BBMD for remote networks&hellip;</strong> &mdash; enter the site's BBMD
    address once and every scan goes through it, so it reaches the other subnets the
    BBMD serves.</li>
  </ul>

  <h2>Step 3 &mdash; Look at what it found (optional)</h2>
  <p>Tap <strong>View Results</strong>. Each device shows its name, Device ID
  and IP address, plus the model when the device reports one. Tap a device and the
  app reads its list of points. On a big controller this takes a while: the app reads
  one item at a time, because plenty of small controllers and gateways struggle with
  bigger requests. It loads
  up to 2,000 objects automatically; past that, use <strong>Add object by
  number</strong> in the device screen's menu (three dots).</p>
  <p>Tap a point to see its <strong>Present Value</strong>, <strong>Units</strong>,
  <strong>Status</strong> and <strong>Description</strong>, with a
  <strong>Refresh</strong> button for a fresh read. On commandable points you also
  see <strong>Commanded At</strong> and <strong>Falls Back To</strong>: whether
  something is holding the point at a priority, and what it will go to when released.
  When a damper won't close or a fan won't stop, check this first.</p>

  <h2>Step 4 &mdash; Export</h2>
  <p>Back on the Easy BACnet Mode screen, tap <strong>Export Results</strong>. On the
  free version the app first asks <em>Watch a short ad?</em> &mdash; choose
  <strong>Watch ad</strong> to continue, <strong>Remove ads</strong> to see Easy
  BACnet Pro, or <strong>Cancel</strong>. No ad plays unless you choose it, and if
  no ad can load (no signal in the mechanical room) the export goes ahead anyway.</p>
  <p>The app then reads every point on every device: names, present values,
  units and status. A progress box (<em>Exporting BACnet IP Results</em>) shows which
  device and point it is on; <strong>Cancel</strong> stops it. Keep the phone
  connected until it finishes.</p>
  <p>When it finishes, Android's share sheet opens titled <em>Send export by
  email</em>, with a file named like <code>EasyBACnet_20260930_1415.xlsx</code>
  attached, the subject <em>BACnet IP Export</em> plus the date, and a line saying
  how many devices and points it holds. Pick your email app, or any other app
  (Drive, Files, a messenger) to save or send it. The app never sends anything by
  itself.</p>

  <h2>What is in the spreadsheet</h2>
  <p>One sheet, two tables:</p>
  <ul>
    <li><strong>Device summary</strong> at the top: <em>Devices Found</em>, then one row
    per device with Device ID, Device Name, Device IP and the number of Points.</li>
    <li><strong>Point detail</strong> below it, one row per point: Device ID, Device
    Name, Device IP, Object Type, Object Number, Point Name, Present Value, Units,
    Status. Each device also gets its own bold row, so every device and its IP is
    listed even if it has no points.</li>
  </ul>
  <p>Any point whose Status is not <em>Normal</em> (in alarm, fault, overridden or out
  of service) is shaded red. IDs and object numbers are stored as numbers, so you can
  sort and filter straight away. That covers what an integrator or analytics vendor
  usually means by a points list &mdash; see
  <a href="vendor-asking-for-bacnet-information.html">a vendor asked for my BACnet
  information</a> and <a href="export-bacnet-points-to-csv.html">exporting to Excel
  or CSV</a>.</p>

  <h2>Good to know</h2>
  <ul>
    <li><strong>Nothing is uploaded unless you choose to.</strong> The app has no account.
    The spreadsheet exists on your phone and wherever you send it. <strong>Share with code</strong>
    uploads an encrypted copy that only people with the code can open, and it deletes itself after
    7 days. See <a href="share-bacnet-scan-results-with-a-code.html">sharing scan results with a code</a>.</li>
    <li><strong>Scanning and reading don't change anything</strong> on the
    equipment. Writing has to be switched on separately &mdash; see
    <a href="how-to-write-to-a-bacnet-point.html">how to write to a BACnet
    point</a>.</li>
    <li><strong>Dark screen by default.</strong> Change it under
    <strong>Appearance</strong> in the menu (Dark, Light or Follow system) if you are
    working outside. <strong>Language</strong> is in the same menu.</li>
    <li><strong>Scan results are not saved.</strong> They stay in memory while the
    app is open; export them if you want a record.</li>
  </ul>
""",
    related=[
        ("guides/export-bacnet-points-to-csv", "How do I export a BACnet IP points list to Excel or CSV?"),
        ("guides/how-to-write-to-a-bacnet-point", "How do I write to a BACnet point with Easy BACnet, and release it?"),
        ("guides/how-to-build-a-custom-remote", "How do I build a custom remote in Easy BACnet?"),
        ("guides/why-cant-i-find-my-bacnet-devices", "Why can't I find my BACnet IP devices?"),
    ],
))

GUIDES.append(dict(
    slug="guides/how-to-write-to-a-bacnet-point",
    title="How to write to a BACnet point | Easy BACnet",
    question="How do I write to a BACnet point with Easy BACnet, and release it afterwards?",
    description="Turn on write mode, choose a priority, confirm the write, then the part people forget: release the point back to automatic control before you leave.",
    answer_html="""<p>In <strong>Easy BACnet Mode</strong>, open the menu (three dots),
    tap <strong>Write mode</strong> and accept the warning. Open the point, tap
    <strong>Write Value</strong>, enter the new value, set the priority to the slot
    the site uses (the controls contractor can tell you which), tap
    <strong>Review&hellip;</strong>, check the summary, then <strong>Write it</strong>.
    When you are done, tap <strong>Release to Auto</strong> on the same point. A BACnet
    command does not expire; if you don't release it, the point stays where you left it
    after you leave site.</p>""",
    body_html="""
  <h2>Write mode is off every time the app starts</h2>
  <p>Easy BACnet opens with writing disabled, every time. It is not a setting it
  remembers. Someone who opened the app to check a temperature shouldn't be two taps
  from commanding a damper. Turn it on when you need it; it is off again the next
  time the app starts.</p>

  <h2>Step 1 &mdash; Turn on write mode</h2>
  <p>On the Easy BACnet Mode screen, open the menu (three dots, top right) and tap
  <strong>Write mode</strong>. The warning says, in short: a value you write is held
  at the priority you choose until it is released, it does not time out, and closing
  the app does not undo it. Tap <strong>I understand &mdash; turn it on</strong>.</p>
  <p>Already on a point? With write mode off, a writable point shows <em>Write mode is
  off, so this point can be read but not changed</em> and an <strong>Enable Write
  Mode</strong> button that opens the same warning.</p>

  <h2>Step 2 &mdash; Look before you write</h2>
  <p>Open the point. Two rows matter here:</p>
  <ul>
    <li><strong>Commanded At</strong> &mdash; the highest priority currently holding
    the point. <em>Not commanded &mdash; following its own program</em> means every
    slot in the priority array is empty and the point is sitting at its relinquish
    default. A priority number with a value in brackets means that value is sitting
    in that slot and is in control.</li>
    <li><strong>Falls Back To</strong> &mdash; the relinquish default: what the point
    goes to once every slot is released.</li>
  </ul>
  <p>If the point is already held at a <em>higher</em> priority than yours (a lower
  number, say 5 or 6), the controller will accept your write and store it in your
  slot, but Present_Value won't change until that higher priority releases. That is
  normal BACnet behaviour &mdash; see
  <a href="bacnet-priority-and-stuck-overrides.html">BACnet priority and stuck
  overrides</a>.</p>
{{fig:priority}}

  <h2>Step 3 &mdash; Write</h2>
  <p>Tap <strong>Write Value</strong>. Enter the new value; for a binary point you
  pick <em>Active (On)</em> or <em>Inactive (Off)</em> from a list instead of typing.
  Then set the <strong>Priority</strong>. The field comes filled in so it is never
  blank, but which slot a manual command belongs in is the site's decision, not the
  app's: the controls contractor, the building's controls standard or whoever manages
  the system will know. If nobody can tell you, find out before you write. (For
  reference, the BACnet standard reserves 1 and 2 for life safety.)</p>
  <p>Priority slots don't belong to anyone. If Commanded At already shows the slot
  you're about to use, that may be an override someone left from the head-end; writing
  to that slot replaces their value, and releasing it clears theirs too. Note what was
  there before you touch it.</p>
  <p>Tap <strong>Review&hellip;</strong>. The <em>Confirm write</em> summary shows the
  point, the device, the old value, the new value and the priority. Tap <strong>Write
  it</strong>. The app sends the write, waits for the acknowledgement, then re-reads
  the point so you see what the device actually did. If the controller refuses, you
  get its error in plain words; <a href="bacnet-write-access-denied.html">what to do
  when a write is denied</a> covers the common ones. If the write is accepted but the
  value doesn't move, see <a href="bacnet-value-does-not-change-when-written.html">why
  a BACnet value doesn't change after a write</a>.</p>
{{fig:writeflow}}

  <h2>Step 4 &mdash; Release it before you leave</h2>
  <p>Tap <strong>Release to Auto</strong> on the point. The confirmation shows which
  priority it will clear and what the point should fall back to; tap <strong>Release
  it</strong> and the app writes NULL to that slot. It only offers slots that are
  actually held, starting on the one you wrote (or the one in control); if several are
  held, pick the one to clear and check the number before you tap. A
  <strong>Release</strong> control on a
  <a href="how-to-build-a-custom-remote.html">custom remote</a> does the same at that
  control's priority. The point then follows the next priority down, or its
  <em>Falls Back To</em> value if the array is empty, and <strong>Commanded
  At</strong> should read <em>Not commanded</em> again.</p>
  <div class="callout">
  <p>A supply fan commanded on and never released keeps running until
  someone finds the override, which can be months. Releasing is part of the job, not
  an extra.</p>
  </div>

  <h2>Checking what you did</h2>
  <p>The Easy BACnet Mode menu &rarr; <strong>Session write log</strong> lists every
  write and release this session, with the time, the point, old and new values, the priority, and
  whether the controller accepted it. Go through it before you leave. Anything you
  wrote that has no matching release is still commanded.</p>

  <h2>Points that will not accept a write</h2>
  <ul>
    <li><strong>Input points</strong> (Analog Input, Binary Input, Multi-State
    Input) normally reject a Present_Value write, often with
    <a href="bacnet-write-access-denied.html">Write Access Denied</a>,
    unless the point is <em>Out Of Service</em>, because their value comes from the
    physical sensor. The app warns you about this in the write dialog.</li>
    <li><strong>Points with no priority array</strong> (many plain Analog and Binary
    Values) take a write straight into Present_Value. There is nothing to release, so
    the app only shows <em>Release to Auto</em> on points it has confirmed are
    commandable. Put the old value back by hand if you change one.</li>
  </ul>
""",
    related=[
        ("guides/bacnet-priority-and-stuck-overrides", "BACnet priority and stuck overrides"),
        ("guides/how-to-use-easy-bacnet", "How do I scan for my BACnet points list?"),
        ("guides/how-to-build-a-custom-remote", "How do I build a custom remote in Easy BACnet?"),
        ("guides/bacnet-object-types-explained", "BACnet object types explained"),
        ("guides/bacnet-write-access-denied", "What does BACnet 'Write Access Denied' mean, and how do I fix it?"),
        ("guides/bacnet-value-does-not-change-when-written", "Why doesn't my BACnet value change when I write to it?"),
    ],
))

GUIDES.append(dict(
    slug="guides/how-to-build-a-custom-remote",
    title="How to build a custom remote in Easy BACnet",
    question="How do I build a custom remote for a BACnet IP device in Easy BACnet?",
    description="Step by step: build a drag-and-drop control screen for one BACnet IP device. All seven control types, edit mode, the grid, .ebremote sharing, free limit.",
    answer_html="""<p>Scan, open a device, tap the menu (three dots) and choose
    <strong>Custom Remote</strong>. Tap <strong>Edit</strong>, then <strong>Add Control</strong>:
    pick a point from the device's list (or <strong>Enter a point by hand</strong>), then
    choose a control type &mdash; <strong>Readout</strong>, <strong>Indicator</strong>,
    <strong>Setpoint</strong>, <strong>Toggle</strong>, <strong>Button</strong>,
    <strong>Multi-state</strong> or <strong>Release</strong>. Drag controls around the
    four-column grid, tap one to rename, resize, recolour or set its write priority, then tap
    <strong>Done</strong>. Saved remotes live under <strong>My Remotes</strong>; long-press one
    to export it as an <code>.ebremote</code> file. The free version keeps one remote (opening
    it asks to show a short ad); Easy BACnet Pro, a $12-a-year subscription, removes the ads
    and the limit.</p>""",
    body_html="""
  <h2>What a custom remote is for</h2>
  <p>The point list shows everything a controller has, which can be eighty-odd objects on a
  rooftop unit controller. A custom remote is the handful you actually touch, laid out as big
  controls on one screen: zone temperature, occupied setpoint, fan command, mode, supply air
  temperature. You build it once per device and it is there on every visit. Each device has
  one remote, saved against its <strong>Device ID</strong> along with its last known address.</p>

  <h2>Step 1 &mdash; Open (or create) the device's remote</h2>
  <p>Any of these gets you there:</p>
  <ul>
    <li><strong>From a scan:</strong> in <strong>Easy BACnet Mode</strong> tap <strong>Scan for
    Devices</strong>, then <strong>View Results</strong>, tap the device, open the menu (three
    dots) and tap <strong>Custom Remote</strong>.</li>
    <li><strong>From the opening screen:</strong> tap the <strong>Custom Remotes</strong> card.
    The <strong>My Remotes</strong> screen lists your saved remotes. With none yet it offers
    <strong>Scan for Devices</strong> (no scan this session) or <strong>Choose a Device</strong>
    (pick from <em>Build a remote for which device?</em>).</li>
  </ul>
  <p>A new remote opens empty: <em>No controls yet. Tap Edit, then Add Control.</em></p>

  <h2>Step 2 &mdash; Turn on Edit mode and add a control</h2>
  <p>Tap <strong>Edit</strong> in the top bar. The hint reads <em>Drag controls to rearrange
  them. Tap one to change it.</em> Nothing is sent to the device while you edit. Tap
  <strong>Add Control</strong>; under <em>Add a control</em> choose how to pick the point:</p>
  <ul>
    <li><strong>Pick from this device&rsquo;s points</strong> &mdash; the list the app already
    read, under <em>Choose a point</em>. If you see <em>This device&rsquo;s point list has not
    loaded yet</em>, go back and open the device's point list once, or enter the point by
    hand.</li>
    <li><strong>Enter a point by hand</strong> &mdash; an <strong>Object type</strong> and
    <strong>Object instance</strong>. Use it for a point beyond the 2,000-object load limit or
    one you know from a points list (for example AV 12).</li>
  </ul>
  <p>Then <strong>Choose a control type</strong> (each row shows a small picture of the
  control):</p>
  <table>
    <tr><th>Control</th><th>What it does</th><th>Use it for</th></tr>
    <tr><td>Readout</td><td>Live value, never writes.</td><td>Supply air temp, duct static, anything you just want to see.</td></tr>
    <tr><td>Indicator</td><td>Status light, read-only. Lit when the value is at or above a threshold.</td><td>Fan status, filter alarm, freezestat &mdash; usually binary inputs.</td></tr>
    <tr><td>Setpoint</td><td>Minus / value / plus. Tap the value to type an exact number.</td><td>Occupied setpoint, minimum OA damper position.</td></tr>
    <tr><td>Toggle</td><td>Switches between on and off.</td><td>Fan command, occupancy override, pump enable.</td></tr>
    <tr><td>Button</td><td>Sends one fixed value when tapped (after a confirmation).</td><td>An alarm reset, a valve to 100%.</td></tr>
    <tr><td>Multi-state</td><td>Pick a named state.</td><td>Fan speed Off/Low/High, Occupied/Unoccupied/Standby.</td></tr>
    <tr><td>Release</td><td>Hands the point back to automatic at this control's priority.</td><td>Put one next to every control that writes.</td></tr>
  </table>
  <p>The control lands in the first free spot on the grid, labelled with the point name. A new
  multi-state control reads the point's own state names (State_Text) when the device has
  them.</p>

  <h2>Step 3 &mdash; Arrange it on the grid</h2>
  <p>A remote is a <strong>four-column grid</strong>. In Edit mode, <strong>press and
  drag</strong> a control to move it: it snaps to the grid and will not land on top of another
  control. To make a control wider, tap it and choose <strong>Width</strong>; if there is no
  room at that width you will see <em>No room at that width. Move the control first.</em></p>

  <h2>Step 4 &mdash; Configure each control</h2>
  <p>In Edit mode, <strong>tap</strong> a control for its options. Every control has:</p>
  <ul>
    <li><strong>Rename control</strong> &mdash; label it by what it does
    (&ldquo;Boiler 2 enable&rdquo; beats &ldquo;BO-3&rdquo;).</li>
    <li><strong>Width</strong> &mdash; 1 to 4 columns (setpoints and multi-state pickers need
    at least 2).</li>
    <li><strong>Write priority</strong> &mdash; the BACnet priority (1&ndash;16) its writes and
    releases use. Set it to the slot the site uses for this kind of command; the
    controls contractor or site standard decides that. See
    <a href="bacnet-priority-and-stuck-overrides.html">BACnet priority</a>.</li>
    <li><strong>Colour</strong> &mdash; Theme default, Blue, Green (running / normal), Amber
    (caution) or Red (stops equipment).</li>
    <li><strong>Card style</strong> &mdash; Filled (default), Outlined (quieter, good for
    readouts) or Bold (tinted, for controls that act).</li>
    <li><strong>Toggle large value text</strong> &mdash; bigger digits for the value you want
    to read at a glance.</li>
    <li><strong>Delete control</strong>.</li>
  </ul>
  <p>Plus, by type:</p>
  <ul>
    <li><strong>Setpoint:</strong> <strong>Step size</strong> &mdash; how far one press of minus
    or plus moves it.</li>
    <li><strong>Button:</strong> <strong>Value to send</strong>.</li>
    <li><strong>Multi-state:</strong> <strong>State names</strong> &mdash; one per line, the
    first line is state 1.</li>
    <li><strong>Indicator:</strong> <strong>Indicator style</strong> (Lamp, LED, Pill, Bar or
    Ring), <strong>On colour</strong> and <strong>Off colour</strong> (green, red, amber or blue;
    default green on, red off), and <strong>On at / above</strong> &mdash; the threshold that
    lights it (0.5 by default, so a binary 1 is on).</li>
  </ul>
  <div class="callout">
  <p>Use colour to mark what acts. Make the control that stops a fan <strong>red</strong> and
  leave readouts plain, so it is obvious which tiles change something.</p>
  </div>
  <p>Everything saves as you go. In Edit mode the menu also has <strong>Rename remote</strong>
  and <strong>Delete remote</strong> (which removes the controls from this phone only; nothing
  on the device changes). Tap <strong>Done</strong> when it looks right.</p>

  <h2>Step 5 &mdash; Use it</h2>
  <p>Out of Edit mode the remote is live. The status line at the top shows the connection:
  <strong>Online</strong> with the time of the last reply, <strong>Some points not
  answering</strong>, or <strong>No response from device</strong>. When the device stops
  answering, values grey out instead of showing stale numbers. Tap <strong>Refresh</strong>
  for a fresh read of everything.</p>
  <p>Controls that write need <strong>Write mode</strong> turned on from the menu on the Easy
  BACnet Mode screen, the same as for the point screen &mdash; see
  <a href="how-to-write-to-a-bacnet-point.html">how to write to a BACnet point</a>. Until then
  the remote says <em>Read-only</em>. With write mode on, know what acts at once and what asks
  first: the setpoint's <strong>minus/plus</strong>, a <strong>toggle</strong> and picking a
  <strong>multi-state</strong> state write immediately; a <strong>typed setpoint
  value</strong>, a <strong>button</strong> and a <strong>release</strong> ask you to confirm.
  A toggle or step won't act until the point has been read (<em>No value read yet &mdash;
  tap Refresh first</em>), so it never writes based on a guess. Every write and release appears
  in the <strong>Session write log</strong> in the Easy BACnet Mode menu.</p>
  <p>After every write the remote reads the point back, and every control on that point
  updates. If the device accepted the write but the value didn't move, the remote says so:
  <em>Sent 1.5 at priority 10, but it still reads 2.50</em>. Something at a higher priority
  (another operator, a schedule, the BMS) or the controller's own logic is holding the point.
  See <a href="bacnet-priority-and-stuck-overrides.html">BACnet priority and stuck
  overrides</a> for how to find out what.</p>

  <h2>Coming back to it</h2>
  <p>Saved remotes appear under <strong>My Remotes</strong>, one per device, showing the device
  name, how many controls it has and its last known IP address. Open one and it talks to the
  controller directly at that address, no scan needed. If the controller's IP has changed, the
  remote shows it as not responding; scan again so the app finds the device at its new
  address.</p>

  <h2>Sharing a remote: export and import</h2>
  <ul>
    <li><strong>Export:</strong> on <strong>My Remotes</strong>, <strong>long-press</strong> a
    remote. Android's save dialog opens with a file named after the device
    (<code>Device&nbsp;name.ebremote</code>); save it to Downloads, Drive or wherever you like,
    then send it as you would any file.</li>
    <li><strong>Import:</strong> on <strong>My Remotes</strong>, menu &rarr; <strong>Import
    remote</strong>, then pick the <code>.ebremote</code> file. If you already have a remote for
    that device, the app asks <em>Replace the existing remote?</em> first. Control-panel files
    (<code>.ebpanel</code>, from the Control Panel Builder) can't be opened here.</li>
  </ul>
  <p>The file is plain JSON holding the layout, the device's ID and its last known address. It
  holds no values from the building.</p>

  <h2>Free vs Easy BACnet Pro</h2>
  <p>Scanning, reading, writing and exporting are free (on the free version each export
  asks to show a short ad first). On the free version you can keep
  <strong>one</strong> custom remote. Opening that saved remote asks <em>Watch a short
  ad?</em> &mdash; choose <strong>Watch ad</strong>, <strong>Remove ads</strong> or
  <strong>Cancel</strong>; no ad plays unless you choose it. If no ad can load (common in a
  mechanical room with no signal) the remote just opens, so you are never locked out of your
  own controls. Building or importing a second remote shows <em>One remote on the free
  version</em> with an <strong>Unlock</strong> button.</p>
  <p><strong>Easy BACnet Pro</strong> is a Google Play subscription: $12 a year (Play shows
  the price in your currency). It
  removes the ads and the limit: as many remotes as you like, on as many devices as you look
  after. Cancel any time in Google Play &rsaquo; Subscriptions; Pro stays on until the end of
  the year you paid for. If it ends, your remotes are kept, but the free limit and the ads
  come back.</p>
""",
    related=[
        ("guides/how-to-build-a-control-panel", "How do I build a control panel for several devices?"),
        ("guides/how-to-write-to-a-bacnet-point", "How do I write to a BACnet point with Easy BACnet, and release it?"),
        ("guides/how-to-use-easy-bacnet", "How do I scan for my BACnet points list?"),
        ("guides/bacnet-priority-and-stuck-overrides", "BACnet priority and stuck overrides"),
        ("guides/bacnet-write-access-denied", "What does BACnet 'Write Access Denied' mean, and how do I fix it?"),
    ],
))

GUIDES.append(dict(
    slug="guides/how-to-build-a-control-panel",
    title="Build a multi-device BACnet control panel | Easy BACnet",
    question="How do I build a custom BACnet control panel for several devices in Easy BACnet?",
    updated="2026-11-21",
    description="Build one live control screen for up to 32 BACnet IP devices with the Control Panel Builder: devices, grid width, controls and sharing.",
    answer_html="""<p>Tap <strong>Control Panel Builder</strong> on the opening screen, then <strong>New
    panel</strong> (the <strong>+</strong> in the top bar, or <strong>Create a Panel</strong>).
    Pick the first device from your scan and name the panel; it opens in Edit mode. Tap
    <strong>Add Control</strong> to place a readout, setpoint, toggle, button, multi-state picker
    or release button, each bound to one point on one device. Add more devices from the menu's
    <strong>Devices&hellip;</strong> (up to 32 per panel), set the <strong>Grid width</strong>,
    drag controls into place, then tap <strong>Done</strong> to use it live. The free version
    keeps one panel driving one device; Easy BACnet Pro ($12 a year) allows unlimited panels
    with up to 32 devices each.</p>""",
    body_html="""
  <div class="callout">
  <p><strong>Check each control the first time.</strong> Before you rely on a new panel,
  check every control against the equipment it drives. Panels are saved on your phone and
  can be shared as <code>.ebpanel</code> files.</p>
  </div>

  <h2>Remote or control panel?</h2>
  <p>A <a href="how-to-build-a-custom-remote.html">custom remote</a> is one screen for
  <strong>one</strong> device. A <strong>control panel</strong> uses the same drag-and-drop
  designer, but each control can point at a <strong>different</strong> device, up to 32 on one
  panel. Build a remote for the rooftop unit you check every week; build a control panel for a
  heating plant where the plant controller, each boiler's controller and the pump controllers
  are separate BACnet devices and you want the enables, supply water temperature and setpoint
  on one screen. Devices behind a BACnet router (MS/TP) work too, as long as the scan found
  them.</p>

  <h2>Before you start</h2>
  <ul>
    <li><strong>Scan first.</strong> The builder picks devices from your last scan. If you have
    not scanned this session it says <em>Scan for devices first, then build a panel from what you
    find</em> and takes you to Easy BACnet Mode. Devices on another subnet can be added with
    <strong>Add device by IP&hellip;</strong> or a <strong>BBMD</strong> before you start, or typed in by hand later.</li>
    <li><strong>Load the point lists</strong> of the devices you want to control (open each one
    from <strong>View Results</strong>) if you want to pick points by name. Otherwise you can
    enter any point by object type and instance number.</li>
    <li><strong>Know which points are commandable.</strong> Readouts work on anything; setpoints,
    toggles, buttons and multi-state pickers need a point that accepts writes &mdash; see
    <a href="how-to-write-to-a-bacnet-point.html">how to write to a BACnet point</a>.</li>
  </ul>

  <h2>Step 1 &mdash; Create the panel</h2>
  <p>On the opening screen tap the <strong>Control Panel Builder</strong> card. The
  <strong>Control Panels</strong> screen lists your saved panels. Tap the <strong>+</strong>
  (<strong>New panel</strong>) in the top bar; with no panels yet, the screen offers
  <strong>Create a Panel</strong> (or <strong>Scan for Devices</strong> if you haven't scanned).
  Choose the first device in <strong>Start the panel with which device?</strong> &mdash; this
  becomes the panel's <em>primary</em> device, the one controls use unless you point them
  elsewhere. Give it a name in <strong>Name this panel</strong> (the device name is pre-filled)
  and tap OK. The panel opens in Edit mode with a four-column grid.</p>

  <h2>Step 2 &mdash; Add the other devices</h2>
  <p>In Edit mode open the menu (three dots) and tap <strong>Devices&hellip;</strong>. The
  dialog title shows how many devices the panel drives (<em>Devices &mdash; 1 of 32</em>); the
  list shows <em>Primary: &hellip;</em> first, then any extra devices with their IP addresses,
  and <strong>Add a device</strong> at the bottom. Add a device by either:</p>
  <ul>
    <li><strong>Picking it from your scan</strong> &mdash; devices already on the panel are left
    out of the list; or</li>
    <li><strong>Enter a device by hand</strong> &mdash; <em>Name (optional)</em>, <em>Device
    ID</em>, and <em>IP address (optional)</em>. Use this for a controller the scan cannot see.
    A device with no address cannot be reached until a scan finds it (the control shows
    <em>This control's device isn't reachable</em>).</li>
  </ul>
  <p>A panel can drive up to <strong>32 devices</strong>, including the primary; past that you
  see <em>A control panel can drive up to 32 devices</em>. Adding the same Device ID twice is
  refused. To remove an extra device, tap it in the list: <em>Remove this device?</em> warns how
  many of its controls will be disconnected; they command nothing until you use
  <strong>Change device</strong> to point them at another device. The primary device cannot be removed.</p>

  <h2>Step 3 &mdash; Add controls</h2>
  <p>Tap <strong>Add Control</strong>. When the panel has more than one device you first choose
  <strong>Add a control for which device?</strong>. Then pick the point:</p>
  <ul>
    <li><strong>Pick from this device&rsquo;s points</strong> &mdash; the list from your scan
    (open the device's point list once first if it says the list has not loaded).</li>
    <li><strong>Enter a point by hand</strong> &mdash; <strong>Object type</strong> plus
    <strong>Object instance</strong>, for a point you know but did not enumerate.</li>
  </ul>
  <p>Next, <strong>Choose a control type</strong>:</p>
  <table>
    <tr><th>Control</th><th>What it does</th><th>Typical point</th></tr>
    <tr><td>Readout</td><td>Shows the live value. Never writes.</td><td>Supply water temp, boiler status, differential pressure.</td></tr>
    <tr><td>Setpoint</td><td>Minus / value / plus; tap the value to type one.</td><td>Hot water supply setpoint, pump speed.</td></tr>
    <tr><td>Toggle</td><td>Flips between an on and an off value.</td><td>Boiler enable, pump command.</td></tr>
    <tr><td>Button</td><td>Sends one fixed value when pressed (with a confirmation).</td><td>An alarm reset.</td></tr>
    <tr><td>Multi-state</td><td>Pick one of several named states.</td><td>Lead/lag selection, Occupied/Unoccupied.</td></tr>
    <tr><td>Release</td><td>Hands the point back to automatic at the control's priority.</td><td>Put one next to every control that writes.</td></tr>
  </table>
  <p>The new control lands in the first free slot, labelled with the point name. (The
  status-light <em>Indicator</em> is only on single-device custom remotes; on a panel, use a
  Readout for an input.)</p>

  <h2>Step 4 &mdash; Set the grid width and arrange</h2>
  <p>Menu &rarr; <strong>Grid width</strong> sets the panel from <strong>2 to 6 columns</strong>
  (new panels start at 4). Wider fits more small readouts per row; narrower gives bigger
  controls. Controls are refitted to the new width automatically. In Edit mode <strong>press and
  drag</strong> a control to move it; it snaps to the grid and will not land on another
  control. The hint at the top reminds you: <em>Nothing is sent to any device while
  editing.</em></p>

  <h2>Step 5 &mdash; Configure each control</h2>
  <p><strong>Tap</strong> a control to open its options: <strong>Rename control</strong>,
  <strong>Width</strong>, <strong>Write priority</strong> (1&ndash;16, the slot the site uses),
  <strong>Step size</strong> for a setpoint, <strong>Value to send</strong> for a button,
  <strong>State names</strong> for a multi-state (one per line, first line = state 1),
  <strong>Change device</strong> when the panel has several devices, <strong>Colour</strong>,
  <strong>Card style</strong>, <strong>Toggle large value text</strong>, or <strong>Delete
  control</strong>. Everything saves as you go; there is no Save button. The same Edit-mode
  menu has <strong>Rename panel</strong> and <strong>Delete panel</strong> (which cannot be
  undone).</p>

  <h2>Step 6 &mdash; Use it</h2>
  <p>Tap <strong>Done</strong>. The panel reads every control once and shows
  <strong>Online</strong>, <strong>Some points not answering</strong> or <strong>No response
  from device</strong> at the top; <strong>Refresh</strong> reads them again. Controls that
  write need <strong>Write mode</strong> turned on from the menu on the Easy BACnet Mode
  screen; until then the panel is read-only. A toggle won't act until it has read the point's
  current state, so it never writes based on a guess. Opening a saved panel later talks to
  each device at its last known address, so no scan is needed unless a device's IP has
  changed.</p>

  <h2>Sharing panels: export and import</h2>
  <ul>
    <li><strong>Export:</strong> on the <strong>Control Panels</strong> list,
    <strong>long-press</strong> a panel. Android's save dialog opens with
    <code>Panel&nbsp;name.ebpanel</code>; save it and send it like any file.</li>
    <li><strong>Import:</strong> menu &rarr; <strong>Import panel</strong>, then choose the
    file. An imported panel is always added as a new panel; it never overwrites one you have.
    A single-device remote file (<code>.ebremote</code>) belongs in Custom Remotes instead.</li>
  </ul>

  <h2>Free vs Easy BACnet Pro</h2>
  <p>The free version keeps <strong>one</strong> control panel, driving its primary device only;
  trying to add a second device shows <em>Multiple devices is a Pro feature</em>, and a second
  panel shows <em>One panel on the free version</em>. Importing a multi-device panel on the free
  version keeps the layout and the primary device's controls; controls for the other devices
  are disconnected. Opening a saved panel on the free version asks to show one short ad, as a
  remote does; if no ad loads, the panel just opens. Easy BACnet Pro, the same $12-a-year subscription that removes ads and
  lifts the remotes limit, allows unlimited panels with up to 32 devices each. If the
  subscription ends, your panels are kept, but the free limits apply again.</p>

  <h2>Tips from the field</h2>
  <ul>
    <li><strong>Colour what acts.</strong> Make the control that stops a pump red and
    leave readouts plain, so the controls that change something are obvious at a glance.</li>
    <li><strong>One Release per writer.</strong> Anything you can command you should be able to
    hand back. A release button next to each setpoint or toggle keeps a temporary override from
    becoming a permanent one &mdash; see
    <a href="bacnet-priority-and-stuck-overrides.html">BACnet priority and stuck overrides</a>.</li>
    <li><strong>Label by equipment, not by object.</strong> &ldquo;B-2 Enable&rdquo; beats
    &ldquo;BO-3&rdquo; when the panel spans six controllers that all have a BO-3.</li>
    <li><strong>Duplicate Device IDs break panels.</strong> A panel follows each device by its
    ID (and remembers its IP). If two controllers share an ID, fix that first &mdash; see
    <a href="duplicate-bacnet-device-id.html">duplicate BACnet device IDs</a>.</li>
  </ul>
""",
    related=[
        ("guides/how-to-build-a-custom-remote", "How do I build a custom remote in Easy BACnet?"),
        ("guides/how-to-write-to-a-bacnet-point", "How do I write to a BACnet point with Easy BACnet, and release it?"),
        ("guides/duplicate-bacnet-device-id", "Two devices have the same BACnet Device ID"),
        ("guides/bacnet-write-access-denied", "What does BACnet 'Write Access Denied' mean, and how do I fix it?"),
    ],
))

GUIDES.append(dict(
    slug="guides/cant-find-what-im-looking-for",
    updated="2026-12-02",
    title="Can't find your BACnet devices? What to do | Easy BACnet",
    question="What do I do if I can't find my BACnet devices?",
    description="A plain-English checklist for when a scan finds nothing, misses a device, shows a device with no points, or a point with no value.",
    answer_html="""<p>Work through the same four checks the app shows: are you on the right
    network, is BACnet IP turned on in the device, can you ping it, and is it on another
    subnet? The most common cause is that the phone is not on the same network as the
    controllers. Compare the phone's IP address (shown in the app) with a controller's;
    on most sites the first three numbers should match. If they don't, get onto the
    controls network, usually with a USB-C Ethernet adapter into the controls switch, and
    scan again. For a missing device, an empty point list or a blank value, see the
    matching section below.</p>""",
    body_html="""
  <h2>The scan finds nothing at all</h2>
  <p>You tapped <strong>Scan for Devices</strong> and got the red <em>No devices
  found</em> banner. The app shows the same four checks on that screen.</p>
  <ol>
    <li><strong>Are you on the right network?</strong> This phone has to be on the same
    network as the controllers. Building controls usually have their own network, not
    the office or guest Wi-Fi. Ask IT which one, or plug into the controls switch with a
    USB-C Ethernet adapter. The app shows your phone's IP address; on most sites the
    first three numbers should match a controller's (phone 192.168.10.20, controller
    192.168.10.50).</li>
    <li><strong>Is BACnet IP turned on in the device?</strong> Many controllers ship with
    BACnet IP off, or set up for MS/TP only. In the device's setup (web page, display or
    the manufacturer's tool), check that BACnet IP is enabled on port 47808 and that it
    has a Device ID.</li>
    <li><strong>Can you ping it?</strong> Type the device's IP address into the ping box
    on the <em>No devices found</em> screen and tap <strong>Ping</strong>. If it answers,
    the network path is fine, so BACnet IP is probably off in the device or set to a
    different UDP port (step 2). If it
    doesn't, this phone probably isn't on the same network as the device (step 1), or the
    device is off. If it answers but is on a different subnet, the app says so; go to
    step 4. <a href="is-my-bacnet-device-online-ping-test.html">Is my BACnet device
    online?</a> explains each result.</li>
    <li><strong>Another subnet or a BBMD.</strong> For a controller on another subnet,
    use <strong>Add device by IP&hellip;</strong> on that screen (or in the menu). If the
    site has a BBMD, enter it once with <strong>BBMD for remote networks&hellip;</strong>
    and every scan will use it.</li>
  </ol>
  <p>If the phone isn't on Wi-Fi or Ethernet at all, the app doesn't scan; it tells you
  to connect to Wi-Fi first and has a button straight to Wi-Fi settings.</p>
{{fig:scanflow}}
  <p>For more background, see
  <a href="why-cant-i-find-my-bacnet-devices.html">why can't I find my BACnet IP
  devices?</a></p>

  <h2>It finds some devices, but not the one I want</h2>
  <ul>
    <li><strong>Look at the Device ID, not just the name.</strong> Every device shows
    its ID and IP address under the name. The unit you want may have a default name
    like the controller model, with the right ID.</li>
    <li><strong>Check it is powered and connected.</strong> A controller with no link
    light on its Ethernet port can't answer.</li>
    <li><strong>It may be on another subnet.</strong> Devices near you answered; this
    one is behind an IP router. Add it by IP, plug into its switch, or use the site's
    BBMD.</li>
    <li><strong>It may be an MS/TP device whose router isn't passing it through.</strong>
    From the IP side, MS/TP devices only appear via a BACnet router. If a whole trunk is
    missing, that is a controls question (router config, a trunk wiring fault, or a bad
    device dragging the trunk down). You can also check the trunk itself with a
    <a href="usb-rs485-adapter-for-bacnet-mstp.html">USB RS-485 adapter</a> on the phone. See
    <a href="does-easy-bacnet-support-mstp-rs485.html">does Easy BACnet support MS/TP?</a></li>
    <li><strong>Two devices may share an ID.</strong> Easy BACnet lists both and flags
    them <em>duplicate ID</em>, but the head-end and other tools often show only one
    and talk to whichever answers first. See
    <a href="duplicate-bacnet-device-id.html">duplicate Device IDs</a>.</li>
  </ul>

  <h2>I opened a device but it shows no points</h2>
  <ul>
    <li><strong>Give it a minute.</strong> The app reads one property at a time, so a
    large controller takes a while. Watch the <em>Loading points</em> counter.</li>
    <li><strong>Back out and open it again.</strong> A run of dropped replies can stop
    the load; reopening starts it fresh.</li>
    <li><strong>Small devices have few objects.</strong> A thermostat or a meter
    gateway may expose only a handful. That is the device, not a fault.</li>
    <li><strong>A big controller shows only part of its list.</strong> The app
    loads the first 2,000 objects and says so. Reach the rest with the device
    screen's menu &rarr; <strong>Add object by number</strong>.</li>
  </ul>

  <h2>I see a point but no value</h2>
  <ul>
    <li><strong>Tap Refresh.</strong> Values are read live; one missed reply shows a
    dash until the next read.</li>
    <li><strong>If every point on the device shows dashes</strong>, it has stopped
    answering. Scan again to confirm it is still there.</li>
    <li><strong>Some objects have no Present_Value.</strong> Trend logs, notification
    classes, programs and files hold configuration or history, not a live reading. Trend
    logs and schedules open in Browser Mode instead
    (<a href="bacnet-trend-logs-and-schedules.html">how</a>).</li>
  </ul>

  <h2>Who to call</h2>
  <p>In short: if you can't reach the equipment on the network, call
  <strong>IT / network</strong> and have the phone's IP address ready. If you can
  reach it but the points, IDs or values are wrong, call the <strong>controls /
  BAS</strong> contractor and send them the exported spreadsheet. If the point
  reads correctly but the equipment isn't doing what it says, call the
  <strong>HVAC / mechanical</strong> contractor. The full breakdown, with what to
  have ready for each, is in <a href="who-to-call-it-hvac-or-controls.html">who do I
  call &mdash; IT, HVAC, or controls/BMS?</a></p>
""",
    related=[
        ("guides/is-my-bacnet-device-online-ping-test", "Is my BACnet device actually online? Ping it first"),
        ("guides/who-to-call-it-hvac-or-controls", "Who do I call &mdash; IT, HVAC, or controls/BMS?"),
        ("guides/why-cant-i-find-my-bacnet-devices", "Why can't I find my BACnet IP devices?"),
        ("guides/bacnet-device-id-explained", "BACnet Device IDs explained"),
    ],
))

GUIDES.append(dict(
    slug="guides/is-my-bacnet-device-online-ping-test",
    title="Is my BACnet device online? Ping test | Easy BACnet",
    question="How do I tell if a BACnet device is online?",
    description="A hands-on test that separates a network problem from a BACnet problem: find the device IP, ping it, then add it by IP, and what each result means.",
    answer_html="""<p><strong>Ping it.</strong> Easy BACnet has a ping tool on the
    <em>No devices found</em> screen: type the controller's IP address and tap Ping. No
    reply means the phone can't reach it at all: you're on the wrong network, the
    address is wrong, or the device is off or unplugged. A reply means the network is
    fine and the device is on, so if a scan still can't see it, BACnet IP is probably
    turned off in the device, set to a different port, or the device is on another
    subnet (try <strong>Add device by IP&hellip;</strong>).</p>""",
    body_html="""
  <h2>Why test this way</h2>
  <p>A scan can fail for plenty of reasons that have nothing to do with the device. A
  ping proves the phone can reach the address at all. Adding the device by IP proves it
  is speaking BACnet. Together they tell you whether you have a network problem or a
  device-setup problem, and so who to call.</p>

  <h2>Step 1 &mdash; find the device's IP address</h2>
  <p>If the device has ever appeared in a scan, its IP is shown under its name. If
  not, check the head-end's device or network list, the as-built drawings or the
  controller's label, ask the controls contractor, or ask the network team to look it up
  in the switch's ARP or DHCP tables.</p>

  <h2>Step 2 &mdash; ping it</h2>
  <p>After a scan that finds nothing, Easy BACnet's <em>No devices found</em> screen has a
  <strong>Can you ping it?</strong> box. Type the address and tap <strong>Ping</strong>.
  The app pings over the same Wi-Fi or Ethernet connection it scans on, and tells you
  whether the device answered and whether it's on your subnet. A laptop on the same
  network works too: open a command prompt and type <code>ping 10.20.30.41</code>. You
  want replies, not &ldquo;request timed out&rdquo;.</p>
{{fig:subnets}}

  <h2>Step 3 &mdash; add it by IP</h2>
  <p>If the ping worked, in Easy BACnet Mode open the menu (three dots) &rarr;
  <strong>Add device by IP&hellip;</strong>, type the address and port (47808 unless the
  site uses another) and tap <strong>Add</strong>. The app contacts that address
  directly.</p>
  <ul>
    <li><strong>It answers.</strong> The device is online and speaking BACnet. Your scan
    missed it because it's on another subnet or the network is filtering scan traffic. To
    scan a whole remote subnet you need the site's BBMD; for this one device, you are
    done.</li>
    <li><strong>It does not answer</strong> (<em>No BACnet IP device answered
    at&hellip;</em>). See <em>The ping works, but Add by IP doesn't</em> below.</li>
  </ul>

  <h3>The ping fails</h3>
  <p>The device can't be reached over IP, so no BACnet tool will see it until that is
  fixed. Common causes:</p>
  <ul>
    <li>You are on a <a href="subnets.html">different subnet</a> with no route to it.
    Get onto the controls network and try again.</li>
    <li>The controller has no default gateway set, or the wrong one, so it can't reply
    to anything outside its own subnet. Common on controls networks that were set up
    flat and later routed.</li>
    <li>The IP is wrong, or the device picked up a new DHCP address.</li>
    <li>A cable is unplugged, a switch port is dead or disabled, or the unit is powered
    down.</li>
    <li>A firewall or VLAN access list blocks the path. Some networks block ping on
    purpose and allow BACnet, so on a managed network a failed ping is not final
    proof.</li>
  </ul>
  <p>This is usually an <strong>IT / network</strong> conversation, unless you can see
  the device itself is dead.</p>

  <h3>The ping works, but Add by IP doesn't</h3>
  <p>The device is on the network but not answering BACnet at that address and port.
  Possible reasons:</p>
  <ul>
    <li><strong>Wrong UDP port.</strong> Some sites run BACnet/IP on another port in the
    47808&ndash;47823 range, most often 47809. Ping doesn't use ports; BACnet does. Try the
    add again with the right port. See <a href="what-port-does-bacnet-use.html">what port
    does BACnet use?</a></li>
    <li><strong>A firewall allows ping but blocks UDP 47808.</strong> They are separate
    rules and it is common to have one without the other. Network team.</li>
    <li><strong>The address belongs to a router or gateway, not the device.</strong> An
    MS/TP controller has no IP of its own; the IP you have may be its BACnet router, which
    answers ping but only reaches MS/TP devices on trunks that are configured and healthy.
    See <a href="does-easy-bacnet-support-mstp-rs485.html">does Easy BACnet support
    MS/TP?</a></li>
    <li><strong>BACnet/IP isn't set up on that interface.</strong> It may be disabled,
    bound to the controller's other Ethernet port, or not yet configured on a new
    gateway. Controls contractor.</li>
  </ul>

  <h3>Both work, but the device shows no points or no values</h3>
  <p>Communication is fine. The device is slow to enumerate, refusing some property
  reads, or has very little to show. See
  <a href="cant-find-what-im-looking-for.html">the app can't find what I'm looking
  for</a>.</p>

  <h2>What to tell whoever you call</h2>
  <p>One sentence with both results saves a lot of back-and-forth:
  <em>&ldquo;10.20.30.41 answers a ping from the controls network, but doesn't answer
  BACnet on port 47808.&rdquo;</em> That rules out the cable, the
  power and the network path, and points at the port, a firewall rule, or the
  device's BACnet settings.</p>
""",
    related=[
        ("guides/cant-find-what-im-looking-for", "What do I do if I can&rsquo;t find my BACnet devices?"),
        ("guides/why-cant-i-find-my-bacnet-devices", "Why can't I find my BACnet IP devices?"),
        ("guides/bacnet-device-shows-offline", "Why does my BACnet IP device show offline?"),
        ("guides/who-to-call-it-hvac-or-controls", "Who do I call &mdash; IT, HVAC, or controls/BMS?"),
        ("guides/test-bacnet-device-without-bms", "How do I test a BACnet IP device without a BMS?"),
    ],
))

GUIDES.append(dict(
    slug="guides/bacnet-vs-modbus",
    title="BACnet vs Modbus: Key Differences Compared | Easy BACnet",
    updated="2026-11-17",
    question="BACnet vs Modbus — what is the difference?",
    description="BACnet vs Modbus side by side: discovery, point names and units, BACnet IP and MS/TP vs Modbus TCP and RTU, and which one HVAC equipment uses.",
    answer_html="""<p>Both move data to and from building and industrial equipment, but
    they work at different levels. <strong>BACnet</strong> is object-oriented and
    self-describing: devices can be discovered on the network, and every point carries a
    type, a name and units. <strong>Modbus</strong> is a simple register protocol: it
    gives you numbered registers and nothing else &mdash; no discovery, no names, no
    units. As a rule of thumb, BACnet runs the HVAC controls and the building management
    system; Modbus is common on meters, VFDs, generators, PLCs and packaged equipment.</p>""",
    body_html="""
  <h2>Discovery: ask the network vs sweep it</h2>
  <p>BACnet has discovery built in. A tool broadcasts a
  <a href="who-is-i-am-explained.html">Who-Is</a> and each device that receives it
  answers with an I-Am, so you can build a device list in seconds without knowing what
  is out there. Modbus has nothing like it: you must already know a device's IP address
  and unit ID (or its slave address on an RS-485 bus), or poll address by address until
  something answers.</p>

  <h2>Meaning: named points vs bare registers</h2>
  <p>A BACnet point is an object such as <code>Analog Input 3</code> with an
  <code>Object_Name</code> (say <code>AHU-1 SA-T</code>), a <code>Present_Value</code>,
  engineering units and status flags, so the device tells you what the number means. A
  Modbus holding register is just address 40007 containing 685; whether that is
  68.5&nbsp;&deg;F, 685&nbsp;kPa or half of a 32-bit value split across two registers is
  something you work out from the vendor's register map.</p>
{{fig:bacnetvsmodbus}}

  <h2>Addressing</h2>
  <table>
    <tr><th></th><th>BACnet</th><th>Modbus</th></tr>
    <tr><td>Identity</td><td>Device instance (must be unique across the whole BACnet internetwork)</td><td>IP + unit ID (TCP), or slave address 1&ndash;247 (RTU)</td></tr>
    <tr><td>A point</td><td>Object type + instance (e.g. AI 3)</td><td>Register type + number (e.g. holding register 40007)</td></tr>
    <tr><td>Self-describing</td><td>Yes &mdash; name, units, status</td><td>No &mdash; just a number</td></tr>
    <tr><td>Discovery</td><td>Who-Is / I-Am</td><td>None</td></tr>
    <tr><td>Wiring</td><td>BACnet/IP on Ethernet, MS/TP on RS-485</td><td>Modbus TCP on Ethernet, Modbus RTU on RS-485</td></tr>
  </table>

  <h2>Where you meet each</h2>
  <p>BACnet dominates air handlers, VAV boxes, rooftop units, chillers and the BAS
  head-end (Niagara, Metasys, Desigo CC, WebCTRL and the rest). Modbus is everywhere on
  power and BTU meters, generators, PV inverters and OEM skids; many VFDs and boilers
  offer both. Plenty of buildings run both, with the head-end or a protocol gateway
  mapping Modbus registers onto BACnet objects.</p>

  <h2>Which app do I use?</h2>
  <p>Use <a href="../index.html">Easy BACnet</a> for BACnet IP equipment. For Modbus gear
  there is a sister app, <a href="https://easymodbus.com">Easy Modbus</a>, built the same
  way &mdash; and its own write-up of
  <a href="https://easymodbus.com/guides/modbus-vs-bacnet.html">Modbus vs BACnet</a> covers
  the same ground from the Modbus side.</p>
""",
    related=[
        ("guides/what-is-a-bacnet-points-list", "What is a BACnet IP points list?"),
        ("guides/who-is-i-am-explained", "BACnet Who-Is and I-Am explained"),
        ("guides/bacnet-object-types-explained", "BACnet object types explained"),
    ],
))

GUIDES.append(dict(
    slug="guides/who-is-i-am-explained",
    title="BACnet Who-Is and I-Am explained | Easy BACnet",
    question="What are BACnet Who-Is and I-Am?",
    description="Who-Is is a broadcast asking which devices exist; each replies I-Am with its instance, vendor and capabilities. How BACnet IP discovery works.",
    answer_html="""<p><strong>Who-Is</strong> and <strong>I-Am</strong> are the two
    messages behind BACnet discovery. A tool broadcasts a <em>Who-Is</em>, and each device
    that hears it (and falls inside the instance range asked for, if there is one) answers
    with an <em>I-Am</em> carrying its Device Instance, its vendor ID, its maximum message
    size and whether it supports segmentation. Collect the replies and you have a device
    list. That is what Easy BACnet does when you tap <strong>Scan for Devices</strong>.</p>""",
    body_html="""
  <h2>The exchange</h2>
  <p>On BACnet IP a Who-Is goes to the subnet's broadcast address on UDP 47808, so every
  device on that subnet gets it at once. A Who-Is can be <em>unconstrained</em> (everyone
  answer) or carry a low and high instance limit, which is how a head-end asks for device
  20114 alone without hearing from the whole building. Many devices broadcast their I-Am
  back rather than replying only to the sender, which is why a busy site's I-Ams are seen
  by every tool on the subnet.</p>
{{fig:whois}}

  <h2>What an I-Am carries</h2>
  <ul>
    <li><strong>Device Instance</strong> &mdash; the device's number, which has to be unique
    across the whole BACnet internetwork, not just the subnet. Two devices sharing one makes
    discovery and reads unreliable: see
    <a href="bacnet-device-id-explained.html">BACnet Device IDs explained</a>.</li>
    <li><strong>Max APDU length accepted</strong> and <strong>segmentation supported</strong>
    &mdash; the largest message the device takes (50 to 1476 bytes; small MS/TP controllers
    are often 480 or less) and whether it can split a long reply into segments. A tool uses
    these to decide how to read; Easy BACnet reads one property at a time, so it works with
    devices that support neither.</li>
    <li><strong>Vendor ID</strong> &mdash; the ASHRAE-assigned number for the manufacturer.
    Look any number up with our <a href="../bacnet-vendor-id-lookup.html">BACnet Vendor ID lookup</a>.</li>
  </ul>
  <p>The source address of the I-Am matters too. A device behind a BACnet router answers
  through the router, so its reply comes from the router's IP with a
  <a href="bacnet-network-numbers-and-routers.html">network number</a> and MAC address
  inside the BACnet header.</p>

  <h2>Why a scan sometimes finds nothing</h2>
  <p>Who-Is is a broadcast, and IP routers do not forward broadcasts, so a device on a
  different subnet never hears it unless a BBMD carries
  it across. That is the usual reason a scan comes back empty: see
  <a href="why-cant-i-find-my-bacnet-devices.html">why can't I find my BACnet IP devices?</a>.
  Devices on an <a href="bacnet-mstp-vs-bacnet-ip.html">MS/TP</a> trunk answer too, because
  the BACnet router passes the Who-Is down the trunk and the I-Ams back up. Some devices also
  answer badly or late, so Easy BACnet repeats the Who-Is through the scan and, if nothing
  answers, probes the subnet's addresses directly.</p>
""",
    related=[
        ("guides/why-cant-i-find-my-bacnet-devices", "Why can't I find my BACnet IP devices?"),
        ("guides/bacnet-device-id-explained", "BACnet Device IDs explained"),
        ("guides/bacnet-glossary", "BACnet glossary: what do all the terms mean?"),
    ],
))

GUIDES.append(dict(
    slug="guides/bacnet-mstp-vs-bacnet-ip",
    title="BACnet IP vs MS/TP: Wiring, Speed and Addressing Compared",
    updated="2026-11-17",
    question="BACnet IP vs MS/TP — what is the difference?",
    description="BACnet IP vs MS/TP side by side: Ethernet on UDP 47808 vs an RS-485 pair at 9600-115200 baud, IP addresses vs MAC 0-127, and how a router joins them.",
    answer_html="""<p><strong>BACnet/IP</strong> carries BACnet over Ethernet using
    <a href="what-port-does-bacnet-use.html">UDP&nbsp;47808</a>.
    <strong>BACnet MS/TP</strong> (Master-Slave/Token-Passing; recent editions of the
    standard say Manager-Subordinate) carries it over an RS-485
    twisted pair daisy-chained between controllers. IP is fast and needs a switch port per
    device; MS/TP is slow but cheap to wire. That is why on many sites the supervisory
    controllers and plant controllers are on IP, while VAV boxes, fan coils and unit
    controllers sit on MS/TP trunks behind a BACnet router.</p>""",
    body_html="""
  <h2>BACnet IP vs MS/TP at a glance</h2>
  <table>
    <tr><th></th><th>BACnet IP</th><th>BACnet MS/TP</th></tr>
    <tr><td>Wiring</td><td>Ethernet, a switch port per device</td><td>RS-485 shielded pair daisy-chained controller to controller, terminated at both ends</td></tr>
    <tr><td>Speed</td><td>10/100/1000 Mbit/s</td><td>9600 to 115200 baud; 38400 and 76800 are common</td></tr>
    <tr><td>Address</td><td>IP address and UDP port (default 47808)</td><td>One-byte MAC on the trunk: 0&ndash;127 for masters</td></tr>
    <tr><td>Device ID</td><td colspan="2">Same on both: a Device Instance unique across the whole internetwork</td></tr>
    <tr><td>Typical devices</td><td>Supervisory controllers, plant controllers, gateways</td><td>VAV boxes, fan coils, unit controllers, VFDs</td></tr>
    <tr><td>Reached from a laptop or phone</td><td>Directly, on the same subnet</td><td>Through a BACnet router onto BACnet IP, or directly with a USB RS-485 adapter</td></tr>
  </table>

  <h2>Different wires, same BACnet</h2>
  <p>The objects, properties and services are the same on both; only the lower layers
  differ. BACnet/IP rides on an Ethernet network, usually a dedicated controls network or
  VLAN. MS/TP rides on a shielded RS-485 pair (plus a reference conductor) run from
  controller to controller, with end-of-line termination at each end. Common baud rates are
  38400 and 76800; older trunks run 9600 or 19200.</p>
{{fig:network}}

  <h2>Token passing</h2>
  <p>MS/TP devices share one pair, so masters take turns: a token passes from one master MAC
  address to the next, and only the holder may transmit. It works well when the trunk is
  healthy, but it limits throughput. A heavily loaded trunk (40 to 60 devices), a bad
  termination or a duplicate MAC address slows every device on it. That is part of why
  reading a large MS/TP controller from the IP side takes a while. When a trunk misbehaves,
  work through the <a href="bacnet-mstp-troubleshooting.html">MS/TP troubleshooting
  checklist</a>.</p>

  <h2>Addressing and how they meet</h2>
  <p>On MS/TP a device has a one-byte <strong>MAC address</strong> on its trunk (0&ndash;127
  for masters), and the trunk has its own BACnet
  <a href="bacnet-network-numbers-and-routers.html"><strong>network number</strong></a>. A
  <strong>BACnet router</strong> (often built into the JACE or supervisory controller) joins
  the trunk to BACnet/IP. From the IP side each MS/TP device still has its own Device
  Instance and answers scans through the router. That is one way Easy BACnet lists and reads
  MS/TP controllers: over BACnet IP, through a router on the subnet your phone is on. The
  other is to wire the phone to the trunk itself with a
  <a href="usb-rs485-adapter-for-bacnet-mstp.html">USB RS-485 adapter</a>; the phone then joins the token ring as
  one more MS/TP master.</p>

  <h2>Which am I looking at?</h2>
  <p>In Easy BACnet's device list, MS/TP devices behind a router show the
  <strong>router's IP address</strong>, so a dozen devices sharing one IP are almost
  certainly on a trunk behind that router. A device with its own IP address is BACnet/IP.
  Devices found through a USB RS-485 adapter show <em>RS-485 MAC</em> and their address
  on the trunk.
  If the scan warns that two controllers share one MS/TP address behind a router, that trunk
  has a duplicate MAC to fix.</p>
""",
    related=[
        ("guides/does-easy-bacnet-support-mstp-rs485", "Does Easy BACnet support MS/TP or RS-485?"),
        ("guides/bacnet-mstp-troubleshooting", "How do I troubleshoot a BACnet MS/TP trunk?"),
        ("guides/bacnet-network-numbers-and-routers", "BACnet network numbers and routers"),
        ("guides/what-port-does-bacnet-use", "What port does BACnet IP use?"),
        ("guides/why-cant-i-find-my-bacnet-devices", "Why can't I find my BACnet IP devices?"),
        ("guides/bacnet-vs-modbus", "BACnet vs Modbus — what is the difference?"),
    ],
))

GUIDES.append(dict(
    slug="guides/what-port-does-bacnet-use",
    title="BACnet Port 47808 (0xBAC0): UDP, Firewall Rules and 47809+",
    updated="2026-11-17",
    question="What port does BACnet IP use?",
    description="The default BACnet port is UDP 47808 (0xBAC0). Why it is UDP, when sites use 47809 and up, what to open in a firewall, and how to check a device answers.",
    answer_html="""<p>BACnet/IP uses <strong>UDP port 47808</strong> by default. That is
    <code>0xBAC0</code> in hex, which is where the number comes from. It is UDP, not TCP,
    and discovery relies on broadcasts to that port. When more than one BACnet/IP network
    shares an IP subnet, the others use other ports, normally from the
    <strong>47808&ndash;47823</strong> range (0xBAC0&ndash;0xBACF).</p>""",
    body_html="""
  <h2>47808, and why</h2>
  <p>The default port is 47808 decimal, which reads <code>0xBAC0</code> in hexadecimal.
  BACnet/IP sends connectionless UDP datagrams; a
  <a href="who-is-i-am-explained.html">Who-Is</a> goes out as a broadcast to that port so
  every device on the subnet hears it, and reads and writes go to each device's IP on the
  same port.</p>
{{fig:packet}}

  <h2>When it is not 47808</h2>
  <p>Each UDP port on a subnet is a separate BACnet/IP network, and a router is needed to
  pass traffic between them. Some sites use this to split, for example, lighting onto 47809
  or a third-party gateway onto 47810. A device on 47809 never answers a scan on 47808, so
  you have to know the port. Easy BACnet always scans 47808 and also tries 47809,
  47810 and 47817; for any other port, use <strong>Add device by IP&hellip;</strong> and type
  the port in.</p>

  <h2>Firewalls, BBMDs and MS/TP</h2>
  <p>If an access list between VLANs or a host firewall drops UDP 47808, discovery and reads
  fail even though the devices are fine; the network team needs to allow it in both
  directions. Broadcasts on 47808 do not cross a router at all; that takes a
  BBMD on each subnet, and the BBMDs need unicast 47808
  open between them. <a href="bacnet-mstp-vs-bacnet-ip.html">MS/TP</a> devices have no IP
  port; they sit on an RS-485 trunk and reach IP through a BACnet router. BACnet Secure
  Connect (BACnet/SC) is different again: it runs over TLS on TCP, often port 443, and
  is not something Easy BACnet speaks. See <a href="what-is-bacnet-sc.html">what is
  BACnet/SC?</a></p>
""",
    related=[
        ("guides/bacnet-mstp-vs-bacnet-ip", "BACnet MS/TP vs BACnet/IP"),
        ("guides/what-is-bacnet-sc", "What is BACnet/SC, and is BACnet IP secure?"),
        ("guides/why-cant-i-find-my-bacnet-devices", "Why can't I find my BACnet IP devices?"),
        ("guides/bacnet-vs-modbus", "BACnet vs Modbus — what is the difference?"),
    ],
))

GUIDES.append(dict(
    slug="guides/bacnet-scanner-app-android",
    title="BACnet IP scanner app for Android | Easy BACnet",
    updated="2026-11-27",
    question="Is there a BACnet IP scanner app for Android?",
    description="Yes. How to discover, read and command BACnet/IP devices from an Android phone, what a phone can and cannot reach, and the subnet and MS/TP catches.",
    answer_html="""<p>Yes. <a href="../index.html">Easy BACnet</a> is an Android app that
    scans the network for BACnet IP devices, lists every one that answers, reads their
    points, and can write to them at a priority you choose and release them afterwards.
    BACnet has discovery built in, so once the phone is on the same subnet as the controllers
    a scan usually finds them within a minute. Getting the phone onto that subnet is the part
    that takes thought.</p>""",
    body_html="""
  <h2>Where a phone fits</h2>
  <p>A lot of service calls only need a few answers: is the controller talking, what is
  the discharge air temperature, is someone holding the damper at 100%. Opening a laptop
  and a full engineering tool for that is slow. With a USB-C Ethernet adapter, a phone
  plugged into the controls switch in the panel answers those questions in a couple of
  minutes.</p>

  <h2>Getting on the network</h2>
  <p>Controls networks are rarely on the building Wi-Fi. The usual way in is a spare port on
  the controls switch, or the BAS VLAN at an IT closet, with the adapter set to a static IP
  in the controls range (or DHCP, if that VLAN has it). {{ADAPTER}} A scan only covers the network
  the phone is on, so a phone on guest Wi-Fi or the office network finds nothing. See <a href="why-cant-i-find-my-bacnet-devices.html">why can't I find
  my BACnet IP devices?</a> and <a href="subnets.html">what is a subnet, and why doesn't
  the switch give me the right one?</a></p>

  <h2>What a phone can and cannot reach</h2>
  <table>
    <tr><th>Situation</th><th>Works from the phone?</th></tr>
    <tr><td>BACnet/IP devices on the same subnet as the phone</td><td>Yes &mdash; the normal case, found by a scan</td></tr>
    <tr><td>A specific device you can reach by IP but a scan misses</td><td>Yes &mdash; add it directly by IP address</td></tr>
    <tr><td>MS/TP devices on an RS-485 trunk behind a BACnet router</td><td>Yes, through the router. See <a href="bacnet-mstp-vs-bacnet-ip.html">MS/TP vs BACnet/IP</a></td></tr>
    <tr><td>Devices on another subnet, through the site's BBMD</td><td>Yes &mdash; enter the BBMD address and the app registers as a foreign device</td></tr>
    <tr><td>Devices on another subnet, with no BBMD</td><td>Only one at a time, by IP &mdash; a scan doesn't cross a router</td></tr>
    <tr><td>An MS/TP trunk wired straight to the phone</td><td>Yes, with a USB RS-485 adapter (no adapters tested yet). See <a href="usb-rs485-adapter-for-bacnet-mstp.html">USB RS-485 adapter for BACnet MS/TP</a></td></tr>
  </table>
  <p>Menu &rarr; Add device by IP&hellip; and
  menu &rarr; <strong>BBMD for remote networks&hellip;</strong> cover the other-subnet cases.</p>

  <h2>Reading is safe; writing has rails</h2>
  <p>Discovering and reading change nothing on the equipment. Writing is off every time the
  app starts and has to be turned on from the menu. Each write goes out at the priority you
  set (which slot to use is the site's call), the point is read back afterwards so you can see
  which priority is in command, and <strong>Release to Auto</strong> writes NULL to the
  priority slot holding the point (you pick it if several are held) to hand it back. See
  <a href="bacnet-priority-and-stuck-overrides.html">BACnet priority and stuck
  overrides</a> and <a href="how-to-write-to-a-bacnet-point.html">how to write to a
  BACnet point</a>.</p>

  <h2>Remotes and control panels for repeat visits</h2>
  <p>If you go back to the same equipment often, scrolling the point list every time gets
  old. A <strong>custom remote</strong> puts the handful of points you use on a unit
  (discharge setpoint, occupancy, fan status, alarms) on one screen you lay out yourself.
  A <strong>control panel</strong> does the same across up to 32 devices, so a floor of
  VAVs or a plant room fits on one page. Both use the same write rails as the rest of the
  app. See <a href="how-to-build-a-custom-remote.html">building a custom remote</a> and
  <a href="how-to-build-a-control-panel.html">building a control panel</a>.</p>

  <h2>The phone can be a device, too</h2>
  <p>In <strong>Device Emulator</strong> mode the phone answers on the network as a BACnet
  IP device with any Device ID you choose, and lists every write a supervisor or controller
  sends it. That answers &ldquo;is the BMS really commanding this unit?&rdquo; without
  the unit. See <a href="bacnet-device-emulator-check-writes.html">how to check what a BMS writes</a>.</p>

  <h2>What you walk away with</h2>
  <p>The devices and points the scan finds, with present values, units and status, can be
  exported as an Excel spreadsheet, which is a quick way to put a points list together on a
  site with no documentation. Walk through a full scan in
  <a href="how-to-use-easy-bacnet.html">how to use Easy BACnet</a>.</p>
""",
    related=[
        ("guides/how-to-use-easy-bacnet", "How do I scan for my BACnet points list?"),
        ("guides/why-cant-i-find-my-bacnet-devices", "Why can't I find my BACnet IP devices?"),
        ("guides/subnets", "What is a subnet, and why doesn't the switch give me the right one?"),
        ("guides/how-to-write-to-a-bacnet-point", "How do I write to a BACnet point?"),
        ("guides/what-is-bacnet", "What is BACnet?"),
        ("guides/test-bacnet-device-without-bms", "How do I test a BACnet IP device without a BMS?"),
        ("guides/bacnet-vs-modbus", "BACnet vs Modbus — what is the difference?"),
    ],
))

GUIDES.append(dict(
    slug="guides/read-bacnet-values-from-phone",
    updated="2026-11-27",
    title="How to read BACnet values from a phone | Easy BACnet",
    question="How do I read BACnet values from a phone?",
    description="Step by step: join the controls network, discover BACnet IP devices, then open a point and read its live value, units and status on an Android phone.",
    answer_html="""<p>Get your phone onto the controls network, open
    <a href="../index.html">Easy BACnet</a>, tap <strong>Scan for Devices</strong>, then
    open the device and the point you want. Its live <strong>Present Value</strong>,
    <strong>Units</strong> and <strong>Status</strong> are shown, with a
    <strong>Refresh</strong> button for a fresh read. Reading changes nothing on the
    equipment, so it is safe on a live system. Once the phone is on the right subnet the
    whole thing takes a minute or two.</p>""",
    body_html="""
  <h2>What you need</h2>
  <ul>
    <li><strong>Your phone on the controls network.</strong> Usually that means a USB-C
    Ethernet adapter plugged into the controls switch (in a JACE or supervisory panel, or the
    BAS VLAN), with a static IP in the controls range or DHCP if that VLAN has it. {{ADAPTER}} A few sites
    have a controls Wi-Fi network. Guest Wi-Fi or mobile data reaches nothing. See
    <a href="why-cant-i-find-my-bacnet-devices.html">why can't I find my
    BACnet IP devices?</a> and <a href="subnets.html">the subnet guide</a> if the scan
    is empty.</li>
    <li><strong>No login.</strong> BACnet IP reads do not need a password. If the phone is on
    the right subnet and nothing is filtering UDP 47808, the controllers will answer.</li>
  </ul>

  <h2>Step 1 &mdash; Scan for devices</h2>
  <p>Open the app, tap the <strong>Easy BACnet Mode</strong> card, then <strong>Scan for
  Devices</strong>. The app finds every BACnet IP device on your network, then reads each
  one's name. It can take up to a minute; it keeps asking through the scan in case a reply
  gets lost, and a counter shows devices as they answer.</p>
  <figure class="shot">
    <img src="../img/scan.png" alt="Easy BACnet scanning a network and listing the BACnet IP devices that answered" loading="lazy">
    <figcaption>A scan in progress &mdash; devices appear as they answer.</figcaption>
  </figure>

  <h2>Step 2 &mdash; Open the device</h2>
  <p>Tap <strong>View Results</strong>. Each device shows its name, Device ID and IP
  address (devices behind a BACnet router show the router's IP). Tap one and the app reads
  its object list. It reads one entry at a time, which works on small controllers that
  cannot send the whole list in one reply, but a large controller takes a little while.</p>
  <figure class="shot">
    <img src="../img/devices.png" alt="A list of discovered BACnet IP devices with names, Device IDs and IP addresses" loading="lazy">
    <figcaption>Discovered devices, each with its name, Device ID and IP.</figcaption>
  </figure>

  <h2>Step 3 &mdash; Find the point</h2>
  <p>The device opens to its list of points: analog inputs, binary outputs, setpoints and
  so on. Names come from each object's <em>Object_Name</em>, so a well-commissioned
  controller shows names like <code>RTU-3 SA-T</code> and a factory-fresh one shows
  <code>AI-3</code>. On a very large controller only the first 2,000 objects load; if you
  know the object you want, menu &rarr; <strong>Add object by number</strong> reads it
  directly. For what the object types mean, see
  <a href="bacnet-object-types-explained.html">BACnet object types explained</a>.</p>
  <figure class="shot">
    <img src="../img/points.png" alt="The point list for a BACnet IP device showing analog and binary objects with live values" loading="lazy">
    <figcaption>A device's points, each showing its live value.</figcaption>
  </figure>

  <h2>Step 4 &mdash; Read the value</h2>
  <p>Tap the point. You get its <strong>Present Value</strong>, the <strong>Units</strong>
  the controller reports, the <strong>Status</strong> flags (in alarm, fault, overridden,
  out of service) and the <strong>Description</strong> if the device has one.
  <strong>Refresh</strong> reads it again.</p>
  <figure class="shot">
    <img src="../img/point.png" alt="A single BACnet point showing present value, units, status flags and description" loading="lazy">
    <figcaption>One point: present value, units, status, and whether anything is overriding it.</figcaption>
  </figure>
  <div class="callout">
  <p>On a commandable point you also see <strong>Commanded At</strong> and
  <strong>Falls Back To</strong>: which priority is currently in control and with what
  value, and the Relinquish_Default it goes to when every priority is released. See
  <a href="bacnet-priority-and-stuck-overrides.html">BACnet priority and stuck
  overrides</a>.</p>
  </div>

  <h2>Reading is safe; writing is separate</h2>
  <p>Nothing above changes the equipment. Writing is a separate mode that is off every time
  the app starts. When you need it, see <a href="how-to-write-to-a-bacnet-point.html">how
  to write to a BACnet point</a>.</p>

  <h2>Getting every value at once</h2>
  <p>If you need more than a few points, <strong>Export Results</strong> reads every point
  on every device found and builds an Excel spreadsheet you can email or save, with names,
  present values, units and status. The full walkthrough is in
  <a href="how-to-use-easy-bacnet.html">how to use Easy BACnet</a>.</p>
""",
    related=[
        ("guides/how-to-use-easy-bacnet", "How do I scan for my BACnet points list?"),
        ("guides/bacnet-scanner-app-android", "Is there a BACnet IP scanner app for Android?"),
        ("guides/bacnet-object-types-explained", "BACnet object types explained"),
        ("guides/how-to-write-to-a-bacnet-point", "How do I write to a BACnet point?"),
        ("guides/bacnet-engineering-units-explained", "What do the units on a BACnet point mean?"),
        ("guides/test-bacnet-device-without-bms", "How do I test a BACnet IP device without a BMS?"),
    ],
))

GUIDES.append(dict(
    slug="guides/bacnet-device-shows-offline",
    title="BACnet IP device shows offline? Causes & fixes | Easy BACnet",
    question="Why does my BACnet IP device show offline?",
    description="A BACnet IP device showing offline is usually a network problem, not dead hardware: wrong subnet, dropped scan traffic, a firewall, or a duplicate ID.",
    answer_html="""<p>&ldquo;Offline&rdquo; means the head-end or your tool stopped getting
    answers from the device. More often than not that is a network or addressing problem
    rather than dead hardware. The usual causes: you are on a different subnet, the network
    is dropping scan traffic, an access list or firewall is blocking UDP 47808, two devices share a
    Device ID or MS/TP MAC, or the device has really lost power or its network link. First
    make sure the device itself is not answering; a point with a <em>Fault</em> flag on a
    device that does answer is a different problem.</p>""",
    body_html="""
  <h2>Offline or fault?</h2>
  <p>People use &ldquo;offline&rdquo; for two different things. A device that does not
  answer discovery or reads is a <strong>communication</strong> problem, and the rest of
  this guide covers that. A device that answers but has a point showing <em>Fault</em> or
  an impossible value (a zone temperature of -40, say) has a <strong>sensor or wiring</strong>
  problem. If you can open the device and read its points, it is not offline.</p>

  <h2>Work through these in order</h2>

  <h3>1. Are you on the same subnet?</h3>
  <p>Controls equipment normally sits on its own subnet or VLAN. A phone on guest Wi-Fi or
  the office network never hears the device, so everything looks offline. When a scan
  finds nothing, Easy BACnet shows the phone's IP address; compare it with the
  controller's. If they differ, see
  <a href="subnets.html">what is a subnet, and why doesn't the switch give me the
  right one?</a> A device on another subnet needs a
  BBMD or a direct add by IP (step 3).</p>

  <h3>2. Scan again</h3>
  <p>Scan traffic gets dropped, especially over Wi-Fi. A device that appears in one scan
  and not the next is usually this. The app keeps asking through the scan, but a second
  scan or a wired connection settles it.</p>

  <h3>3. Add it directly by IP</h3>
  <p>Menu &rarr; <strong>Add device by IP&hellip;</strong> goes straight to the device's
  address. If it answers, it is online and the scan just isn't reaching it: it's on another
  subnet, or the Wi-Fi is blocking scan traffic. If it does not answer, ping it from the
  <em>No devices found</em> screen: no reply means a network problem, a reply means the
  device's BACnet settings. Then carry on.</p>

  <h3>4. Is UDP 47808 blocked, or is the device on another port?</h3>
  <p>An access list between VLANs, or a device set to 47809 or another non-standard port,
  keeps it unreachable even from the right subnet. You can type the port in when adding by
  IP; the access list is a question for the network team. See
  <a href="what-port-does-bacnet-use.html">what port does BACnet use?</a></p>

  <h3>5. Does another device share its Device ID or MAC?</h3>
  <p>Two devices with the same Device Instance, or two MS/TP controllers with the same MAC
  on one trunk, answer for each other. The symptom is a device that drops in and out, or
  whose name and IP change between scans; a duplicate MAC also slows or breaks the whole
  trunk. The scan summary warns about both. See
  <a href="duplicate-bacnet-device-id.html">duplicate Device IDs</a>.</p>

  <h3>6. It really is down</h3>
  <p>Lost power, a pulled patch cable, a dead switch port, or an MS/TP trunk that has gone
  quiet behind its router (open wire, missing termination, a shorted device; see the
  <a href="bacnet-mstp-troubleshooting.html">MS/TP checklist</a>). If routed devices come
  and go across several trunks, ask whether two routers share a
  <a href="bacnet-network-numbers-and-routers.html">network number</a>. Check the
  controller's power and link lights. A ping from a laptop on the same network shows
  whether the IP side is alive: see
  <a href="is-my-bacnet-device-online-ping-test.html">is my BACnet device online?</a></p>
""",
    related=[
        ("guides/why-cant-i-find-my-bacnet-devices", "Why can't I find my BACnet IP devices?"),
        ("guides/subnets", "What is a subnet, and why doesn't the switch give me the right one?"),
        ("guides/bacnet-device-id-explained", "What is a BACnet Device ID?"),
        ("guides/test-bacnet-device-without-bms", "How do I test a BACnet IP device without a BMS?"),
    ],
))

GUIDES.append(dict(
    slug="guides/bacnet-write-access-denied",
    title="BACnet Write Access Denied — what it means | Easy BACnet",
    question="What does BACnet 'Write Access Denied' mean, and how do I fix it?",
    description="Write Access Denied means the BACnet property cannot be written that way: usually an input point, a read-only object, or a vendor lock on the point.",
    answer_html="""<p>&ldquo;Write Access Denied&rdquo; means the device received your write
    and refused it. Communication is fine. The common reasons: you wrote the Present_Value of
    an input point that is not Out Of Service; the object or property is read-only on that
    device (or on the gateway or JACE exposing it); or the vendor has locked the point.
    Retrying the same write will not help. Write to a different point, or change the
    device's configuration.</p>""",
    body_html="""
  <h2>What the error is</h2>
  <p>It is a BACnet Error reply to your WriteProperty with error class <em>property</em> and
  error code <em>write-access-denied</em>. Easy BACnet shows it as <em>Write failed: Write
  access denied</em>. It tells you the network and the device are working, and that the
  problem is the target of the write, not the value. Other error codes are explained in the
  <a href="../bacnet-reference/error-codes.html">BACnet error, reject and abort codes</a> list.</p>
  <p>Other codes point elsewhere. <em>invalid-data-type</em> means the value was the wrong
  kind (a REAL sent to a binary point, for example); <em>value-out-of-range</em> means the
  number is outside what the point accepts, such as state 5 on a three-state Multi-state
  Value; <em>unknown-object</em> or <em>unknown-property</em> means you addressed something
  that is not there.</p>

  <h2>Why a device refuses</h2>

  <h3>1. It is an input point</h3>
  <p>The Present_Value of an Analog Input, Binary Input or Multi-state Input comes from the
  physical input. The standard makes it writable only while <em>Out_Of_Service</em> is true,
  which disconnects the object from the sensor; otherwise the device refuses the write.
  Easy BACnet warns you before you try. Some devices also refuse Out_Of_Service writes from
  the network. If you meant to change a setpoint or command an output, look for the matching
  Analog Value, Binary Output or Analog Output instead. See
  <a href="bacnet-object-types-explained.html">BACnet object types explained</a>.</p>

  <h3>2. The object or property is read-only</h3>
  <p>Not every Value object is writable; the vendor or the programmer decides. Points
  exported from a JACE or a protocol gateway are often exposed read-only unless someone set
  them writable. Configuration properties such as Object_Name, Units and Description are
  commonly read-only too. If the device or gateway marks it read-only, there is no way
  round it over BACnet; it has to be changed in the device's configuration.</p>

  <h3>3. The vendor or the program has locked it</h3>
  <p>Some controllers lock points that their own logic drives, or only accept writes at
  certain priorities. Pushing past that on live equipment without knowing what the program
  expects is a bad idea. Ask the
  <a href="who-to-call-it-hvac-or-controls.html">controls contractor</a> which points are
  meant to be commanded from outside.</p>

  <h2>What does not cause it</h2>
  <p>Leaving the priority out does not. A WriteProperty to a commandable Present_Value with
  no priority is stored at priority 16, the lowest; it is accepted but may be outranked. That
  is the &ldquo;I wrote it and nothing changed&rdquo; case, covered in
  <a href="bacnet-value-does-not-change-when-written.html">why doesn't my BACnet
  value change when I write to it?</a> Easy BACnet always sends the priority you
  set.</p>
""",
    related=[
        ("guides/how-to-write-to-a-bacnet-point", "How do I write to a BACnet point?"),
        ("guides/bacnet-priority-and-stuck-overrides", "BACnet priority and stuck overrides"),
        ("guides/bacnet-object-types-explained", "BACnet object types explained"),
        ("guides/bacnet-value-does-not-change-when-written", "Why doesn't my BACnet value change when I write to it?"),
    ],
))

GUIDES.append(dict(
    slug="guides/bacnet-value-does-not-change-when-written",
    title="BACnet value won't change when written? | Easy BACnet",
    updated="2026-11-19",
    question="Why doesn't my BACnet value change when I write to it?",
    description="You wrote a BACnet point and nothing changed. Usually a higher priority already commands it, the program overwrites it, or the output is overridden locally.",
    answer_html="""<p>You wrote the point, the device accepted it, and nothing happened.
    Re-read the point. If the <strong>Present Value did not change</strong>, a higher
    priority is in command and your write is sitting in its slot underneath it. If the
    <strong>value changed but the equipment did not</strong>, the output is overridden at
    the equipment, the point is Out Of Service, or the equipment has a fault. If the value
    <strong>changed and then went back</strong>, the controller's program is writing it.
    In Easy BACnet, <strong>Commanded At</strong> on the point screen shows which priority is
    in control, which usually tells you which case you have.</p>""",
    body_html="""
  <h2>First, re-read the point</h2>
  <p>Easy BACnet re-reads the point after every write, so the value on screen is what the
  device reports, not what you sent. Compare it with what you wrote and look at
  <strong>Commanded At</strong>. Then pick the case below.</p>

  <h2>Case 1 &mdash; the value did not change</h2>
  <p>A commandable point has a 16-slot priority array and follows the highest-priority slot
  that is not NULL (1 is highest). If something holds a lower-numbered slot than the one you
  wrote, your value is stored but the point keeps following that slot. <strong>Commanded At</strong> shows
  the winning priority and its value.</p>
{{fig:priority}}
  <p>Two things to check:</p>
  <ul>
    <li><strong>Which slot is winning?</strong> By the standard, 1 and 2 are manual and
    automatic life safety, 5 is critical equipment control, and 6 is minimum on/off (a
    fan's minimum run time holding a Binary Output, for example). If one of those holds the
    point there is usually a reason; leave it until you know what it is. Any other slot may
    be a head-end, a sequence, or an override another tech left behind; the site's controls
    contractor can tell you who uses which.</li>
    <li><strong>Did your write carry a priority?</strong> A WriteProperty with no priority
    lands at 16, the lowest, so almost anything outranks it. Easy BACnet always sends the
    one you set; some other tools and scripts do not.</li>
  </ul>
  <p>Usually the right fix is to <strong>release</strong> the slot that should not be held
  (write NULL at that priority) so the point goes back to its program, rather than writing
  at a higher priority and stacking another override on top. See
  <a href="bacnet-priority-and-stuck-overrides.html">BACnet priority and stuck
  overrides</a>.</p>

  <h2>Case 2 &mdash; the value changed, the equipment did not</h2>
  <p>The controller shows your value but the fan did not start or the valve did not move.
  The command got through; look past the BACnet side:</p>
  <ul>
    <li><strong>The point is Overridden.</strong> The <em>Overridden</em> status flag means
    something local is forcing the output, typically a hand/off/auto switch on the controller
    or the starter. Nothing written over the network moves it.</li>
    <li><strong>The point is Out Of Service.</strong> The object is disconnected from its
    hardware, so Present_Value changes but drives nothing.</li>
    <li><strong>The equipment has a fault.</strong> A tripped overload, a compressor on
    lockout, a failed actuator, a VFD in fault. The command is right; the mechanical or
    electrical side is not.</li>
  </ul>
  <p>Check the point's status flags. Overridden and
  Out Of Service are for the controls side; a healthy point driving dead equipment is for
  the mechanical or electrical side.</p>

  <h2>Case 3 &mdash; the value changed, then went back</h2>
  <p>The controller's program is writing the same point. Often it is a non-commandable
  Analog Value that the program sets every scan, so the last write wins and the program
  writes last. Or the sequence commands it at a priority at or above yours. Either way you
  cannot hold it from outside, and on a live system you should not try. The program needs
  changing, or the sequence needs a proper override point, which is a job for the
  <a href="who-to-call-it-hvac-or-controls.html">controls contractor</a>.</p>

  <h2>If the supervisor's write never seems to arrive</h2>
  <p>When the write comes from a head-end rather than from you, first check that it
  arrives at all. With the real device disconnected, Easy BACnet's
  <strong>Device Emulator</strong> can answer as that Device ID and log every write it
  receives: point, value, priority and sender. A write with no priority shows as 16, which
  explains a lot of commands that &ldquo;do nothing&rdquo;. See <a href="bacnet-device-emulator-check-writes.html">how to check what a BMS writes</a>.</p>

  <h2>If the write was refused instead</h2>
  <p>If the device answered with an error rather than accepting the write, see
  <a href="bacnet-write-access-denied.html">what does BACnet Write Access Denied
  mean?</a> Input points and read-only objects fall there.</p>
""",
    related=[
        ("guides/bacnet-priority-and-stuck-overrides", "BACnet priority and stuck overrides"),
        ("guides/how-to-write-to-a-bacnet-point", "How do I write to a BACnet point?"),
        ("guides/bacnet-write-access-denied", "What does BACnet Write Access Denied mean?"),
        ("guides/bacnet-object-types-explained", "BACnet object types explained"),
    ],
))

GUIDES.append(dict(
    slug="guides/export-bacnet-points-to-csv",
    updated="2026-11-27",
    title="Export BACnet IP points to Excel or CSV | Easy BACnet",
    question="How do I export a BACnet IP points list to Excel or CSV, and what is an EDE file?",
    description="Scan a building from your phone and export every BACnet IP device and point as an Excel spreadsheet to share or save as CSV. Plus how EDE files differ.",
    answer_html="""<p>Scan the network, then export. <a href="../index.html">Easy BACnet</a>
    reads every point on every device it found and builds an Excel spreadsheet
    (<code>.xlsx</code>): a device summary at the top, then one row per point with Device ID,
    Device Name, Device IP, Object Type, Object Number, Point Name, Present Value, Units and
    Status. Your phone's share sheet opens so you can email it or save it to Drive or Files.
    The app does not write CSV directly; open the file in Excel or Google Sheets and save it
    as CSV if that is what was asked for. An <strong>EDE file</strong> (Engineering Data
    Exchange) is a fixed-column CSV layout used to import points into another BACnet tool or
    head-end.</p>""",
    body_html="""
  <h2>What people mean by &ldquo;a points list&rdquo;</h2>
  <p>When an integrator, an analytics vendor or a new service contractor asks for a points
  list, they want a table of what is on each controller: object name, object type and
  instance, and usually the live value and units. BACnet devices can be asked what objects
  they contain, so the list can be read off the devices instead of dug out of old
  submittals. See
  <a href="what-is-a-bacnet-points-list.html">what is a BACnet IP points list?</a></p>

  <h2>Step by step: collect and export from a phone</h2>
  <ol>
    <li><strong>Get on the controls network.</strong> Usually a USB-C Ethernet adapter into
    the controls switch or BAS VLAN, with an IP in the controls range. {{ADAPTER}}</li>
    <li><strong>Scan.</strong> Open Easy BACnet, tap <strong>Easy BACnet Mode</strong>, then
    <strong>Scan for Devices</strong>. Wait for <em>Success! Found N device(s)</em> (up to a
    minute). For controllers on other subnets, add them with menu &rarr; <strong>Add device
    by IP&hellip;</strong> or set <strong>BBMD for remote networks&hellip;</strong> and scan
    again. Everything in the device list is exported.</li>
    <li><strong>Check it (optional).</strong> <strong>View Results</strong> lists every device;
    tap one to see its points. Very large controllers load the first 2,000 objects; reach a
    specific object beyond that with <strong>Add object by number</strong>.</li>
    <li><strong>Export.</strong> Tap <strong>Export Results</strong>. On the free version you
    are asked <em>Watch a short ad?</em> first (<strong>Watch ad</strong> / <strong>Remove
    ads</strong> / <strong>Cancel</strong>); if no ad can load, the export just runs. The app
    re-reads each device's object list and every present value, one property at a time; the
    progress box shows <em>Point list: x of y</em> then <em>Values: x of y</em> for each
    device. A site with big MS/TP controllers takes a while. Stay connected until it
    finishes, or tap <strong>Cancel</strong>.</li>
    <li><strong>Share or save.</strong> The share sheet opens (<em>Send export by email</em>)
    with <code>EasyBACnet_YYYYMMDD_HHMM.xlsx</code> attached, the subject <em>BACnet IP
    Export</em> plus the date, and a line giving the device and point counts. Pick an email
    app and add the recipient, or pick Drive, Files or a messenger. Nothing is sent until you
    send it.</li>
  </ol>

  <h2>Or skip the email: share with a code</h2>
  <p>Instead of attaching a file, tap <strong>Share with code</strong> under the results. The app
  reads the points the same way, then gives you an 8-character code like <code>K7QM-4XPR</code>.
  Whoever needs the list types it at <a href="../view.html">easybacnet.com/view</a> and sees every
  device and point, with the values read at scan time, and can download it as a CSV. The scan is
  encrypted on your phone with the code, so we can't read it, and it deletes itself 7 days after
  the last scan you add. You can keep adding scans to the same code from the same phone. See
  <a href="share-bacnet-scan-results-with-a-code.html">sharing scan results with a code</a>.</p>

  <h2>What the spreadsheet contains</h2>
  <p>One sheet with two tables:</p>
  <table>
    <tr><th>Section</th><th>Columns</th></tr>
    <tr><td>Device summary (top)</td><td><em>Devices Found</em> count, then per device: Device ID, Device Name, Device IP, Points (how many)</td></tr>
    <tr><td>Point detail (below)</td><td>Device ID, Device Name, Device IP, Object Type, Object Number, Point Name, Present Value, Units, Status</td></tr>
  </table>
  <ul>
    <li>Each device gets a bold row of its own in the detail table (Object Type
    <em>Device</em>), so every controller and its IP is listed even if it returned no
    points.</li>
    <li>Any point whose <strong>Status</strong> is not <em>Normal</em> (in alarm, fault,
    overridden or out of service) is shaded red.</li>
    <li>Device IDs, object numbers and counts are stored as numbers, so sorting and filtering
    work straight away. Present values keep the app's formatting (e.g. <em>Active (On)</em> for a
    binary point) and units use short symbols such as °F, % RH or kW.</li>
    <li>Descriptions and priority arrays are not exported; open a point in the app to see
    those.</li>
  </ul>

  <h2>Need a CSV?</h2>
  <p>Open the <code>.xlsx</code> in Excel and use <em>File &rarr; Save As &rarr; CSV UTF-8</em>
  (Google Sheets: <em>File &rarr; Download &rarr; CSV</em>). If you only want the point detail,
  delete the summary rows above the detail header first so the file has a single header row,
  which is what most import tools expect.</p>

  <h2>Excel/CSV versus EDE</h2>
  <table>
    <tr><th></th><th>Easy BACnet export</th><th>EDE file</th></tr>
    <tr><td>What it is</td><td>A plain table of the network's devices, objects and live values</td><td>A CSV in a fixed column layout meant for importing</td></tr>
    <tr><td>Opens in Excel</td><td>Yes (.xlsx; save as CSV if needed)</td><td>Yes</td></tr>
    <tr><td>Best for</td><td>A site survey, a vendor request, records, troubleshooting</td><td>Bulk-importing points into another BACnet tool, head-end or analytics platform</td></tr>
    <tr><td>Contains</td><td>Names, live values, units, status, object IDs, device IPs</td><td>Device and object names, object type and instance, description, settable, COV support, unit code, state-text references and similar engineering fields</td></tr>
  </table>
  <p>EDE came out of the European BACnet Interest Group as a common way to hand a point
  list between tools. If someone specifically asks for &ldquo;an EDE&rdquo;, they mean that
  layout. If they just say &ldquo;send me the points&rdquo;, a spreadsheet with clear names
  and values is usually what they want, and it can be reshaped into an EDE template later
  if needed. For packaged equipment, the lists in our
  <a href="../bacnet-points-lists/index.html">points list library</a> can each be
  downloaded as an EDE file.</p>

  <div class="callout">
  <p>An export read from the live devices shows what the controllers actually contain
  today, which is often not what the original submittal says. See
  <a href="vendor-asking-for-bacnet-information.html">a vendor asked for my BACnet
  information</a>.</p>
  </div>

  <h2>Privacy</h2>
  <p>The export is built on your phone and kept in the app's private cache, and the app sends
  nothing itself. Once you share it, it goes wherever you send it. (<strong>Share with code</strong>
  is the one exception you choose: it uploads an encrypted copy that only people with the code can
  open.) A points
  list is a map of a building's controls, so send it to a named person, not a shared inbox.
  Details are in the <a href="../privacy.html">privacy policy</a>.</p>
""",
    related=[
        ("guides/how-to-use-easy-bacnet", "How do I scan for my BACnet points list?"),
        ("guides/what-is-a-bacnet-points-list", "What is a BACnet IP points list?"),
        ("guides/vendor-asking-for-bacnet-information", "A vendor asked for my BACnet information"),
        ("guides/share-bacnet-scan-results-with-a-code", "How do I share BACnet scan results with a code?"),
        ("guides/read-bacnet-values-from-phone", "How do I read BACnet values from a phone?"),
    ],
))

GUIDES.append(dict(
    slug="guides/troubleshoot-bacnet-with-remotes-and-emulator",
    title="Troubleshoot BACnet HVAC Faults with a Phone | Easy BACnet",
    published="2026-11-21",
    updated="2026-11-21",
    question="How can a custom remote or the device emulator help me troubleshoot a BACnet IP system?",
    description="Field fixes with Easy BACnet: a custom remote shows command, status and setpoint side by side; the Device Emulator shows if the BMS sends writes at all.",
    answer_html="""<p>Most BACnet service calls come down to one question: <strong>is the command
    leaving the BMS, reaching the controller, and moving the equipment?</strong> Easy BACnet
    gives you a tool for each half. A <a href="how-to-build-a-custom-remote.html">custom
    remote</a> puts the command, its proof (status or feedback) and the setpoint on one screen,
    so you can watch the controller react while you stand at the unit. The
    <a href="bacnet-device-emulator-check-writes.html">Device Emulator</a> stands in for the
    controller, so you can see exactly what the BMS sends: which points, what values, at what
    priority. Between them you can tell a programming problem from a network problem from a
    mechanical one.</p>""",
    body_html="""
  <h2>Which tool for which problem</h2>
  <table>
    <tr><th>The symptom</th><th>Use</th><th>What you'll see</th></tr>
    <tr><td>The BMS says it commanded the unit, the unit does nothing</td><td>Device Emulator</td><td>Whether the write arrives at all, and at what priority. No write = a head-end or mapping problem.</td></tr>
    <tr><td>Command reaches the controller, equipment doesn't run</td><td>Custom remote</td><td>Command on, status off: the problem is past BACnet (hand/off/auto switch, overload, fault).</td></tr>
    <tr><td>You change a setpoint and it snaps back</td><td>Custom remote</td><td>&ldquo;Sent 72 &hellip; but it still reads 70&rdquo;: something higher is holding it.</td></tr>
    <tr><td>Points drop offline now and then</td><td>Custom remote</td><td>The status line goes to <em>No response from device</em> and values grey out while you watch.</td></tr>
    <tr><td>New unit not installed yet, integrator wants to test</td><td>Device Emulator</td><td>The head-end's writes land on the phone with the new unit's Device ID.</td></tr>
    <tr><td>Two supervisors fight over one point</td><td>Device Emulator</td><td>Writes from two sender IP addresses, at different priorities.</td></tr>
  </table>

  <h2>Build a checkout remote</h2>
  <p>For a rooftop unit, air handler or fan coil, one remote with eight or so controls covers
  most calls. Put each command next to its proof, so a mismatch is obvious:</p>
  <ul>
    <li><strong>Fan command</strong> (Toggle, coloured red) beside <strong>Fan status</strong>
    (Indicator).</li>
    <li><strong>Occupied cooling setpoint</strong> (Setpoint) beside <strong>Zone
    temperature</strong> and <strong>Supply air temperature</strong> (Readouts).</li>
    <li><strong>Occupancy</strong> or <strong>Mode</strong> (Multi-state).</li>
    <li>A <strong>Release</strong> control next to every control that writes.</li>
  </ul>
  <p>Build it once per unit; it stays on the phone for the next visit and can be shared as an
  <code>.ebremote</code> file with the next tech. The free version keeps one remote; Easy
  BACnet Pro keeps as many as you like.</p>

  <h2>Reading the remote when something is wrong</h2>
  <h3>Command on, status off</h3>
  <p>The controller took the command, so BACnet is fine. Look at the equipment: a
  hand/off/auto switch, a tripped overload, a VFD fault, a failed current switch. Check the
  point's <em>Overridden</em> and <em>Out Of Service</em> flags too; see
  <a href="bacnet-value-does-not-change-when-written.html">why a value doesn't change when
  written</a>.</p>
  <h3>&ldquo;Sent &hellip; but it still reads &hellip;&rdquo;</h3>
  <p>After each write the remote reads the point back. When the device accepted the write but
  the value didn't move, it tells you, which means a higher priority (another operator, a
  schedule, the BMS) or the controller's own program is holding the point. Find out which
  before you write at a higher priority: <a href="bacnet-priority-and-stuck-overrides.html">BACnet
  priority and stuck overrides</a>.</p>
  <h3>Values grey out</h3>
  <p>The device stopped answering. If it comes back by itself, suspect the network (a
  duplicate IP or Device ID, a flapping switch port, a busy MS/TP trunk behind a router)
  before the controller: see <a href="bacnet-device-shows-offline.html">why a device shows
  offline</a>.</p>

  <h2>When you need to see what the BMS sends</h2>
  <p>If the remote proves the controller and equipment work when you command them, but the
  BMS still can't run the unit, the question moves to the head-end. Take the real controller
  off the network, start the <strong>Device Emulator</strong> with its Device ID, and let the
  BMS send its commands. Each write is listed with the point, value, data type, priority and
  sender. Common findings:</p>
  <ul>
    <li><strong>No writes at all.</strong> The point isn't mapped, the schedule isn't
    active, or the head-end is bound to an old IP address.</li>
    <li><strong>Writes to the wrong point.</strong> For example AV 12 instead of AV 21: a
    mapping error.</li>
    <li><strong>Writes at priority 16.</strong> The head-end sends no priority, so almost
    anything at the controller outranks it.</li>
    <li><strong>Refused writes.</strong> A setpoint sent as the wrong data type, or a write to
    an input. The emulator shows the reason a real controller would give.</li>
  </ul>

  <div class="shotrow big"><figure><img src="../img/emu-writes.png" alt="Writes received, with two refused writes and a priority 16 write marked" width="480" height="1069" loading="lazy"><figcaption>The write log after a supervisor's commands</figcaption></figure></div>
  <ol class="shotkey">
    <li><strong>1:</strong> a write to a read-only input, refused: &ldquo;read-only input&rdquo;.</li>
    <li><strong>2:</strong> a setpoint sent as the wrong data type, refused with the reason.</li>
    <li><strong>3:</strong> a write with no priority lands at 16. It was accepted, but the
    point still reads 70 because a higher slot already holds it. This is the classic &ldquo;the BMS
    sent it and nothing happened&rdquo;.</li>
  </ol>
  <p>The free version emulates one Device ID with up to three points; Easy BACnet Pro removes
  the limits. Step by step: <a href="bacnet-device-emulator-check-writes.html">how to check
  what a BMS writes</a>.</p>

  <div class="callout">
  <p><strong>Leave it as you found it.</strong> Release every point you commanded from the
  remote, stop the emulator, and put the real controller back on the network before you
  leave site.</p>
  </div>
""",
    related=[
        ("guides/how-to-build-a-custom-remote", "How do I build a custom remote in Easy BACnet?"),
        ("guides/bacnet-device-emulator-check-writes", "How do I check whether a BMS is really writing to a BACnet device?"),
        ("guides/bacnet-value-does-not-change-when-written", "Why doesn't my BACnet value change when I write to it?"),
        ("guides/bacnet-priority-and-stuck-overrides", "BACnet priority and stuck overrides"),
        ("guides/bacnet-device-shows-offline", "Why does my BACnet IP device show offline?"),
    ],
))

GUIDES.append(dict(
    slug="guides/bacnet-device-emulator-check-writes",
    title="BACnet Device Emulator: See What Your BMS Writes",
    published="2026-11-19",
    updated="2026-11-19",
    question="How do I check whether a BMS or controller is really writing to a BACnet device?",
    description="Turn an Android phone into a BACnet IP device with any Device ID, point the supervisor at it, and see every write: point, value, priority and sender.",
    answer_html="""<p>Make something answer as that device and watch what arrives. Easy BACnet's
    <strong>Device Emulator</strong> mode turns your phone into a BACnet IP device with the
    Device ID you choose. Start it on the controls network, let the supervisor or controller
    send its commands, and each <strong>WriteProperty</strong> shows up on the phone: which
    point, what value, at what priority, from which IP address, and whether it was accepted
    or refused and why. If nothing shows up, the commands are not leaving the supervisor,
    or not reaching that Device ID.</p>""",
    body_html="""
  <h2>When this helps</h2>
  <ul>
    <li><strong>&ldquo;Is the BMS actually sending the command?&rdquo;</strong> The
    equipment isn't responding and everyone blames someone else. If the writes land on the
    emulator, the supervisor side is doing its job and the problem is at the equipment or
    its controller.</li>
    <li><strong>Before the equipment arrives.</strong> The integrator can map and test the
    head-end against the Device ID the new unit will have, and see the exact points and
    priorities it writes.</li>
    <li><strong>Checking a mapping.</strong> A write to the wrong instance number, or a
    setpoint sent as the wrong data type, is obvious in the write log.</li>
  </ul>

  <h2>Step 1 &mdash; Set up the device</h2>
  <p>Get the phone onto the controls network the same way you would for a scan (see
  <a href="how-to-use-easy-bacnet.html">how to use Easy BACnet</a>), open the app and tap
  the <strong>Device Emulator</strong> card. Fill in:</p>
  <ul>
    <li><strong>Device ID</strong> (0 to 4194302): the ID the supervisor expects.</li>
    <li><strong>Device name</strong>: anything that makes it obvious, for example
    <code>TEST RTU-3</code>.</li>
    <li><strong>UDP port</strong>: leave it at 47808 unless the site uses another
    (<a href="what-port-does-bacnet-use.html">which port?</a>).</li>
    <li><strong>Points</strong>: the simplest choice is <em>Create any point a client reads
    or writes</em>, so whatever the supervisor touches (AI, AO, AV, BI, BO, BV, MSI, MSO,
    MSV) appears on its own. You can also set up your own under <strong>My points</strong>
    (type, number, name, starting value, writable or not), so the device already has the
    points the supervisor expects when it connects.</li>
  </ul>
  <p>The free version emulates one Device ID with up to three points, which covers the
  usual &ldquo;is the start/stop and the setpoint arriving?&rdquo; check. Easy BACnet Pro
  emulates any Device ID with as many points as you need.</p>
  <p>Tap <strong>Start emulator</strong>. The screen shows the Device ID, the phone's IP
  address and port, and live counts of Who-Is requests, reads and writes.</p>

  <div class="shotrow big"><figure><img src="../img/emu-setup.png" alt="Device Emulator setup screen with the Device ID, auto-create option and free-version limit marked" width="480" height="1069" loading="lazy"><figcaption>Setting up the device</figcaption></figure><figure><img src="../img/emu-points.png" alt="Device Emulator points list, Run in background switch and Start button marked" width="480" height="1069" loading="lazy"><figcaption>Points, background, start</figcaption></figure></div>
  <ol class="shotkey">
    <li><strong>Left, 1:</strong> the Device ID the supervisor expects.
    <strong>2:</strong> create any point a client touches.
    <strong>3:</strong> the free version: one Device ID, up to three points.</li>
    <li><strong>Right, 1:</strong> your own points (here a setpoint, a fan command and a
    read-only fan status). <strong>2:</strong> Run in background.
    <strong>3:</strong> Start emulator.</li>
  </ol>

  <div class="callout">
  <p><strong>Don't run two devices with the same ID.</strong> If the real controller is
  still on the network, mimicking its Device ID creates a
  <a href="duplicate-bacnet-device-id.html">duplicate Device ID</a> and the supervisor may
  write to either one. Disconnect or power down the real device first, or test with a spare
  ID the supervisor is mapped to. Stop the emulator when you are done.</p>
  </div>

  <h2>Step 2 &mdash; Let the supervisor find it</h2>
  <p>Most head-ends find a device with a <a href="who-is-i-am-explained.html">Who-Is</a>
  and bind to whoever answers with an I-Am for that ID; the emulator answers like a real
  device, and the Who-Is count goes up when it is asked. If the head-end has the real
  device's IP address stored instead, it keeps sending to that address: re-discover the
  device or point it at the phone's IP. The phone has to be on the same subnet as the
  supervisor, or reachable by IP through the router.</p>

  <h2>Step 3 &mdash; Read the write log</h2>
  <p>Every write appears under <strong>Writes received</strong> as soon as it arrives:</p>
  <ul>
    <li><strong>The point and value</strong>, with the data type it was sent as.</li>
    <li><strong>The priority</strong> it was written at. A write that carries no priority
    lands at 16, the lowest, which is a common reason a command &ldquo;does nothing&rdquo;
    on the real equipment (see <a href="bacnet-priority-and-stuck-overrides.html">priority
    and stuck overrides</a>).</li>
    <li><strong>Who sent it</strong>: the sender's IP address and port, and the time.</li>
    <li><strong>Accepted or refused</strong>. A refused write is shown in red with the
    reason, for example the wrong data type for that object. A real controller would refuse
    it the same way.</li>
  </ul>

  <div class="shotrow big"><figure><img src="../img/emu-writes.png" alt="Writes received, with two refused writes and a priority 16 write marked" width="480" height="1069" loading="lazy"><figcaption>The write log after a supervisor's commands</figcaption></figure></div>
  <ol class="shotkey">
    <li><strong>1:</strong> a write to a read-only input, refused: &ldquo;read-only input&rdquo;.</li>
    <li><strong>2:</strong> a setpoint sent as the wrong data type, refused with the reason.</li>
    <li><strong>3:</strong> a write with no priority lands at 16. It was accepted, but the
    point still reads 70 because a higher slot already holds it. This is the classic &ldquo;the BMS
    sent it and nothing happened&rdquo;.</li>
  </ol>
  <p><strong>Points on this device</strong> shows each point's current value and which
  priority is commanding it, and the activity log can be copied to paste into a report or
  an email.</p>

  <h2>Leaving it running</h2>
  <p>By default the emulator stops when you leave the screen, so nothing keeps answering as
  that device by accident. For a longer capture, turn on <strong>Run in background</strong>:
  the phone keeps answering with the screen off and shows a notification with the live
  counts and a Stop button.</p>

  <h2>What it doesn't do</h2>
  <ul>
    <li>It doesn't run the equipment's program. Values change only when something writes
    them, so it shows what the supervisor sends, not how the real unit would react.</li>
    <li>WritePropertyMultiple requests are logged and then refused; supervisors that use it
    normally fall back to single writes.</li>
    <li>It is a BACnet IP device. It can stand in for an MS/TP controller only from the IP
    side, not on an RS-485 trunk.</li>
  </ul>
""",
    related=[
        ("guides/test-bacnet-device-without-bms", "How do I test a BACnet IP device without a BMS?"),
        ("guides/bacnet-value-does-not-change-when-written", "Why doesn't my BACnet value change when I write to it?"),
        ("guides/duplicate-bacnet-device-id", "Two devices have the same BACnet Device ID: what do I do?"),
        ("guides/who-is-i-am-explained", "How do Who-Is and I-Am work?"),
        ("guides/bacnet-priority-and-stuck-overrides", "BACnet priority and stuck overrides"),
    ],
))

GUIDES.append(dict(
    slug="guides/bacnet-trend-logs-and-schedules",
    title="View BACnet Trend Logs and Edit Schedules on Your Phone",
    published="2026-12-02",
    updated="2026-12-02",
    question="How do I read a BACnet trend log or change a schedule from my phone?",
    description="Open a controller's Trend Log as a chart or list, read its weekly Schedule, holidays and Calendar, and change them on site over BACnet IP from a phone.",
    answer_html="""<p>In <a href="../index.html">Easy BACnet</a>, open <strong>Browser Mode</strong>,
    scan, and tap the device. Choose <strong>Trend logs</strong> to see what a controller has
    logged as a chart and a list of records, or <strong>Schedules and calendars</strong> to see
    its weekly times, holidays and special days. Reading changes nothing. To change a schedule
    or a calendar, turn on write mode, tap <strong>Edit</strong>, and confirm: the app sends it
    to the controller and reads it back, so what you see afterwards is what the controller
    holds.</p>""",
    body_html="""
  <h2>Before you start</h2>
  <ul>
    <li>The phone must reach the controller, over BACnet IP or on an MS/TP trunk (through a
    router or a <a href="usb-rs485-adapter-for-bacnet-mstp.html">USB RS-485 adapter</a>). If the scan finds nothing, see
    <a href="why-cant-i-find-my-bacnet-devices.html">why can't I find my BACnet devices?</a>
    Being plugged in is not the same as being on the right network:
    <a href="subnets.html">what is a subnet?</a></li>
    <li>Not every controller keeps trend logs or schedules. Many keep them in the head-end
    (the BMS server), not in the controllers. If the lists below come up empty, the history
    and schedules live somewhere else.</li>
    <li>Changing a schedule changes when equipment runs. Do it only on a site you are
    authorised to work on, and write down the old times first.</li>
  </ul>

  <h2>Step 1 &mdash; Open the device in Browser Mode</h2>
  <p>From the start screen tap <strong>Browser Mode</strong>, then <strong>Scan the
  network</strong>. A controller that doesn't answer a scan can be added with
  <strong>Connection check</strong> and its IP address. Tap the device.</p>
  <div class="shotrow big"><figure><img src="../img/bro-tools.png" alt="Device menu in Browser Mode with Trend logs and Schedules and calendars marked" width="480" height="1069" loading="lazy"><figcaption>What to open on a device</figcaption></figure></div>
  <ol class="shotkey">
    <li><strong>1:</strong> <strong>Trend logs</strong>: the logged history of points.</li>
    <li><strong>2:</strong> <strong>Schedules and calendars</strong>: weekly times, holidays
    and special days.</li>
  </ol>
  <p>The app reads the device's object list and shows only the Trend Log, or the Schedule and
  Calendar, objects. Tap one to open it.</p>

  <h2>Step 2 &mdash; Read a trend log</h2>
  <p>A <strong>Trend Log</strong> is a buffer inside the controller that samples another point
  (a zone temperature, a fan status) on a timer or when it changes. The app reads the newest
  500 records with the BACnet <strong>ReadRange</strong> service; the menu lets you load 100,
  2,000 or 10,000 instead.</p>
  <div class="shotrow big"><figure><img src="../img/bro-trend.png" alt="Trend log screen with the record readout, chart and record list marked" width="480" height="1069" loading="lazy"><figcaption>A zone temperature, logged every second</figcaption></figure></div>
  <ol class="shotkey">
    <li><strong>1:</strong> the record under your finger. Drag along the chart to read any
    point in time.</li>
    <li><strong>2:</strong> the chart. Analog values draw as a line, on/off and multi-state
    values as steps. A vertical mark means logging was stopped, cleared or interrupted
    there.</li>
    <li><strong>3:</strong> every record, newest first, with its status flags when the
    point was in alarm, faulted or overridden.</li>
  </ol>
  <p>The top of the screen says how many records the log holds, how often it logs and which
  point it logs. To send the records on, use the menu &rarr; <strong>Share as CSV</strong>;
  the file opens in Excel with a timestamp and value on every row.</p>
  <ul>
    <li><strong>&ldquo;The log is empty&rdquo;</strong> usually means logging is off, or the
    log was set up but never started. That's a setting in the controller's programming
    tool.</li>
    <li><strong>Gaps in the time.</strong> The log only records while logging is on and the
    controller is running. A long gap after a power cut is normal.</li>
  </ul>

  <h2>Step 3 &mdash; Read a schedule</h2>
  <p>A <strong>Schedule</strong> object holds a weekly program of times and values and writes
  the current value to the points it controls. The screen shows the whole week as bars
  (today is marked with a dot) and the change times under each day.</p>
  <div class="shotrow big"><figure><img src="../img/bro-schedule.png" alt="Schedule screen with the points it writes to, today's row and the Edit button marked" width="480" height="1069" loading="lazy"><figcaption>An occupancy schedule for one air handler</figcaption></figure></div>
  <ol class="shotkey">
    <li><strong>1:</strong> which point the schedule writes to, and at which
    <a href="bacnet-priority-and-stuck-overrides.html">priority</a>. If a higher priority
    is holding that point, the schedule can be right and the equipment still won't follow
    it.</li>
    <li><strong>2:</strong> today. The bar is shaded where the schedule sends a higher
    value; <em>Outside times</em> is the value it falls back to before the first change of
    the day.</li>
    <li><strong>3:</strong> <strong>Edit</strong>, shown once write mode is on.</li>
  </ol>
  <p>Below the week is the <strong>exception schedule</strong>: holidays and special days
  that replace the weekly times on the dates they cover.</p>
  <div class="shotrow big"><figure><img src="../img/bro-exceptions.png" alt="Exceptions list with a calendar-based holiday, a one-day exception and the Add an exception button marked" width="480" height="1069" loading="lazy"><figcaption>Holidays and special days</figcaption></figure></div>
  <ol class="shotkey">
    <li><strong>1:</strong> an exception that follows a <strong>Calendar</strong> object, so
    every date in that calendar gets these times.</li>
    <li><strong>2:</strong> a one-day exception. When two exceptions cover the same day,
    the one with the lower priority number wins (1 beats 16).</li>
    <li><strong>3:</strong> add another (write mode on).</li>
  </ol>

  <h2>Step 4 &mdash; Change a day</h2>
  <p>Turn on write mode (the app asks you to confirm), then tap <strong>Edit</strong> next to a
  day. Each line is a time and the value the schedule switches to at that time.</p>
  <div class="shotrow big"><figure><img src="../img/bro-day-edit.png" alt="Day editor with a time and value line, the Release option and the Apply to days marked" width="480" height="1069" loading="lazy"><figcaption>Editing Wednesday</figcaption></figure></div>
  <ol class="shotkey">
    <li><strong>1:</strong> tap the time to change it; type the value. For an on/off
    schedule 1 is Active and 0 is Inactive; for a setpoint, type the number.</li>
    <li><strong>2:</strong> <strong>Release (Null)</strong> hands control back from that time
    on, instead of sending a value.</li>
    <li><strong>3:</strong> <strong>Apply to</strong>: tick other days to give them the same
    times in one go.</li>
  </ol>
  <p>Tap <strong>Save</strong>. The app shows exactly what it will send before anything goes
  out.</p>
  <div class="shotrow big"><figure><img src="../img/bro-confirm.png" alt="Confirmation before writing, listing the new times for each day" width="480" height="1069" loading="lazy"><figcaption>Nothing is sent until you confirm</figcaption></figure></div>
  <ol class="shotkey">
    <li><strong>1:</strong> the new times for every day being changed.</li>
    <li><strong>2:</strong> the controller uses them straight away.</li>
  </ol>
  <p>After <strong>Write it</strong>, the app reads the schedule back. If the controller kept
  something different from what was sent (some have a fixed number of exception slots and
  drop the extra ones), it says so and shows what the controller really holds. If the
  controller refuses, its own reason is shown, for example <em>Write access denied</em> when
  the schedule is locked by its programming.</p>
  <p>Holidays work the same way: <strong>Add an exception</strong>, pick one day or a date
  range, add its times and a priority, then <strong>Send exceptions to the
  device</strong>.</p>

  <h2>Step 5 &mdash; Calendars</h2>
  <p>A <strong>Calendar</strong> object is a list of dates (single days, ranges, or rules like
  &ldquo;last Monday in May&rdquo;) that schedules use for holidays. Its screen shows each
  entry and whether today is in it.</p>
  <div class="shotrow big"><figure><img src="../img/bro-calendar.png" alt="Calendar screen with its date list and the Add a date buttons marked" width="480" height="1069" loading="lazy"><figcaption>A holiday calendar</figcaption></figure></div>
  <ol class="shotkey">
    <li><strong>1:</strong> the dates. Repeating rules are shown in words and kept as they
    are when you add or remove other dates.</li>
    <li><strong>2:</strong> add a date or a range (write mode on), then send the list to the
    controller.</li>
  </ol>

  <h2>Things to know</h2>
  <ul>
    <li>These tools are in <strong>Browser Mode</strong> only. Easy BACnet Mode stays the
    simple scan, read and export flow.</li>
    <li>A schedule that is <strong>Out Of Service</strong> doesn't write anything; the app
    says so on its screen.</li>
    <li>Trend Log Multiple objects (one log for several points) aren't shown yet.</li>
    <li>The head-end may overwrite a controller's schedule from its own copy. If your change
    keeps reverting, change it at the head-end too, or ask whoever runs it.</li>
  </ul>
""",
    related=[
        ("guides/bacnet-object-types-explained", "What do the BACnet object types mean?"),
        ("guides/bacnet-priority-and-stuck-overrides", "BACnet priority and stuck overrides"),
        ("guides/bacnet-value-does-not-change-when-written", "Why doesn't my BACnet value change when I write to it?"),
        ("guides/is-it-safe-to-write-to-bacnet", "Is it safe to write to a BACnet point?"),
        ("guides/how-to-use-easy-bacnet", "How do I scan for my BACnet points list?"),
    ],
))

GUIDES.append(dict(
    slug="guides/test-bacnet-device-without-bms",
    title="Test a BACnet IP device without a BMS | Easy BACnet",
    updated="2026-12-02",
    question="How do I test a BACnet IP device without a BMS?",
    description="You don't need the BMS to prove a BACnet IP device works. How to discover it, read its points and check that it responds to commands, with a phone.",
    answer_html="""<p>You do not need the head-end to prove a BACnet IP controller is up and
    working. Any BACnet client on the same subnet can do it, including
    <a href="../index.html">Easy BACnet</a> on a phone. Plug into the network, run a scan,
    and if the controller shows up with its Device ID it is powered, addressed and speaking
    BACnet. Read its inputs to check the sensors make sense, then, where it is safe,
    command an output, watch the equipment respond, and release it. That is a useful
    point-to-point check before the BMS is connected.</p>""",
    body_html="""
  <h2>Why you can do this without the BMS</h2>
  <p>BACnet IP has no login and no single master. A head-end is a BACnet client with
  graphics, trends and schedules on top; a handheld client can do the same discovery, reads
  and writes. That makes a phone handy at start-up, for checking a replacement controller,
  or for &ldquo;is this new RTU controller talking yet?&rdquo; before the integrator has it
  in the Supervisor.</p>

  <h2>Before you start</h2>
  <p>A new controller is often still on its factory IP address and Device ID. Find out what
  they are (label, manual, or the commissioning tool) and give your phone's Ethernet adapter
  a static IP on that subnet. If two new controllers share the same default Device ID, sort
  that out before anything else; see
  <a href="duplicate-bacnet-device-id.html">duplicate Device IDs</a>.</p>

  <h2>The test, step by step</h2>

  <h3>1. Prove it is on the network (discovery)</h3>
  <p>Run a scan. If the controller shows up with its Device ID and IP, it is
  powered, on the network and speaking BACnet/IP. If it does not answer, that is a network
  or addressing problem first, not necessarily a dead controller: see
  <a href="bacnet-device-shows-offline.html">why does my BACnet IP device show offline?</a></p>

  <h3>2. Check the inputs</h3>
  <p>Open the device and read its input points. Do the values make sense? A zone
  temperature around 70&nbsp;°F, an outdoor air temperature that matches the weather, a
  damper feedback between 0 and 100%. A point flagged <em>Fault</em>, or reading -40 or
  250, usually means an open or shorted sensor, a wiring error, or the wrong sensor type
  configured.</p>

  <h3>3. Check the outputs respond</h3>
  <p>On a commandable output, write a value at the slot the site has agreed for testing
  (the controls contractor will say which) and watch the equipment: the
  valve strokes, the fan starts, the feedback point follows. Then <strong>release
  it</strong> so you do not leave an override behind, and re-read to confirm it went back
  to auto. Only do this where moving the equipment is safe and the people on site know. See
  <a href="how-to-write-to-a-bacnet-point.html">how to write to a BACnet point</a> and
  <a href="bacnet-priority-and-stuck-overrides.html">priority and stuck overrides</a>.</p>
{{fig:writeflow}}

  <h2>The other way round: test the BMS without the device</h2>
  <p>If the controller isn't there yet, or you need to know whether the supervisor is
  really sending its commands, the phone can stand in for the device. Easy BACnet's
  <strong>Device Emulator</strong> answers as a BACnet IP device with the Device ID you give
  it and logs every write that arrives, with the value, priority and sender. See
  <a href="bacnet-device-emulator-check-writes.html">how to check what a BMS writes</a>.</p>

  <h2>What a phone test can and cannot tell you</h2>
  <ul>
    <li><strong>Can</strong>: confirm the controller is online, that inputs read sensible
    values, that outputs respond to commands, and capture the lot as a
    <a href="export-bacnet-points-to-csv.html">spreadsheet</a> for the record.</li>
    <li><strong>Cannot</strong>: discover a whole other subnet without a
    BBMD (one known device can be
    added by IP). MS/TP controllers need a BACnet router, or a
    <a href="usb-rs485-adapter-for-bacnet-mstp.html">USB RS-485 adapter</a> wired to the trunk. And it does not judge schedules, trends,
    alarms or the full sequence of operation. It proves the controller and its I/O work, not
    that the programming is right (you can still <a href="bacnet-trend-logs-and-schedules.html">read the schedules and trend
    logs</a> in Browser Mode and check them yourself).</li>
  </ul>
""",
    related=[
        ("guides/read-bacnet-values-from-phone", "How do I read BACnet values from a phone?"),
        ("guides/bacnet-device-shows-offline", "Why does my BACnet IP device show offline?"),
        ("guides/how-to-write-to-a-bacnet-point", "How do I write to a BACnet point?"),
        ("guides/export-bacnet-points-to-csv", "How do I export a BACnet IP points list to Excel or CSV?"),
        ("guides/bacnet-device-emulator-check-writes", "How do I check whether a BMS is really writing to a BACnet device?"),
    ],
))

GUIDES.append(dict(
    slug="guides/does-easy-bacnet-support-mstp-rs485",
    title="Does Easy BACnet support MS/TP or RS-485? | Easy BACnet",
    updated="2026-12-03",
    question="Does Easy BACnet support MS/TP or RS-485?",
    description="Yes, two ways: through a BACnet router onto BACnet IP, or directly on the trunk with a USB RS-485 adapter plugged into the phone. What each needs.",
    answer_html="""<p><strong>Yes, two ways.</strong> Easy BACnet reads and commands
    <a href="bacnet-mstp-vs-bacnet-ip.html">MS/TP</a> controllers that sit behind a
    <strong>BACnet router</strong>: the router puts them on the IP side, and the app talks to
    them over BACnet IP. It can also join an MS/TP trunk <strong>directly</strong> through a
    <a href="usb-rs485-adapter-for-bacnet-mstp.html">USB RS-485 adapter</a> plugged into the
    phone. Direct RS-485 is new and we have not tested any adapters on a real trunk yet.</p>""",
    body_html="""
  <h2>What works</h2>
  <ul>
    <li><strong>MS/TP behind a BACnet router: yes.</strong> If a router (standalone, or a
    supervisory controller with routing turned on) connects the trunk to BACnet IP, those
    controllers answer a scan through the router. You can browse their points, read, write
    and release just like an IP device. <strong>Browser Mode</strong> shows each routed
    device's network number and MAC address so you can tell which trunk it lives on.</li>
    <li><strong>Wired straight to the trunk: yes, with a USB RS-485 adapter.</strong> Menu
    &rarr; <strong>RS-485 adapter (MS/TP)&hellip;</strong> joins the wire as an MS/TP master and
    scans it like a network. Devices show <em>RS-485 MAC</em> and their address. Slave-only
    devices never answer a scan; add them with <strong>Add device by MS/TP
    address&hellip;</strong>. Unplug the adapter and the app goes back to BACnet IP. See
    <a href="usb-rs485-adapter-for-bacnet-mstp.html">USB RS-485 adapter for BACnet MS/TP</a>.</li>
  </ul>
{{fig:network}}

  <h2>Which one to use</h2>
  <p>If the site has a router onto IP, that is usually the easier way in: one cable to the
  controls switch reaches every routed trunk, and you don't add a node to a live trunk. A USB
  RS-485 adapter is for when there is no router, the router isn't passing a trunk through,
  or you want to see the trunk itself.</p>
  <div class="callout">
  <p>Being wired to the trunk is not the same as being on it. The phone has to use the
  trunk's <strong>baud rate</strong> and an <strong>MS/TP address</strong> (MAC) nobody else
  uses, no higher than the other controllers' Max_Master. Get either wrong and the scan finds
  nothing, or worse, you knock a controller off the trunk.</p>
  </div>

  <h2>How MS/TP differs from BACnet IP</h2>
  <p><a href="bacnet-mstp-vs-bacnet-ip.html">MS/TP</a> is BACnet on a twisted pair
  (plus a reference/shield) running RS-485, usually at 38,400 or 76,800 baud, with a token
  passed from MAC address to MAC address. BACnet IP is the same protocol carried in UDP on
  port 47808 over Ethernet. Through a router the app stays on the IP side; with an RS-485
  adapter it takes its turn in the token ring like any other master.</p>

  <h2>Reaching MS/TP controllers through a router</h2>
  <ul>
    <li><strong>Find the router.</strong> On most jobs the MS/TP trunks land on a supervisory
    controller (a JACE, an NAE/SNE, a Desigo PXC, an AS-P and so on) or on a standalone
    BACnet router in the same panel. Plug into the controls switch in that panel and scan.</li>
    <li><strong>Polled is not the same as routed.</strong> A supervisory controller can poll
    its MS/TP trunk for the head-end without routing it onto IP. In that case the field
    controllers show up in the BAS front end but not in an IP scan. Whether routing is enabled
    is a <a href="who-to-call-it-hvac-or-controls.html">question for the controls contractor</a>,
    not IT. A USB RS-485 adapter on the trunk sees those controllers either way.</li>
    <li><strong>Missing a whole trunk?</strong> If the IP controllers show up but the VAVs on
    one trunk don't, suspect the router or that trunk (wiring, termination, a dead
    controller pulling the bus down) before the app. See the
    <a href="bacnet-mstp-troubleshooting.html">MS/TP troubleshooting checklist</a>.</li>
  </ul>
""",
    related=[
        ("guides/usb-rs485-adapter-for-bacnet-mstp", "Which USB RS-485 adapter works for BACnet MS/TP?"),
        ("guides/bacnet-mstp-vs-bacnet-ip", "BACnet MS/TP vs BACnet/IP"),
        ("guides/why-cant-i-find-my-bacnet-devices", "Why can't I find my BACnet IP devices?"),
        ("guides/who-to-call-it-hvac-or-controls", "Who do I call &mdash; IT, HVAC, or controls/BMS?"),
    ],
))

GUIDES.append(dict(
    slug="guides/who-to-call-it-hvac-or-controls",
    title="Who to call: IT, HVAC, or controls/BMS? | Easy BACnet",
    question="Who do I call when something's wrong &mdash; IT, HVAC, or the controls contractor?",
    description="Most BACnet IP problems belong to IT/network, the HVAC contractor, or the controls/BMS integrator. Who owns what, and who to call for each symptom.",
    answer_html="""<p>It depends which layer is broken. If you <strong>can't reach the
    controllers on the network</strong> (nothing scans, wrong VLAN, a firewall), start with
    whoever owns the <strong>network</strong>. If the controllers answer but <strong>the
    equipment itself won't run</strong> (a fan that won't start, a tripped compressor, a
    leak), call the <strong>HVAC / mechanical</strong> contractor. If the equipment runs but
    <strong>the points, schedules, setpoints or overrides are wrong</strong>, call the
    <strong>controls / BMS contractor</strong> who programmed it. Easy BACnet helps you work
    out which one you're looking at before you pick up the phone.</p>""",
    body_html="""
  <h2>Who owns what</h2>
  <p>On most buildings the network, the equipment and the control programming belong to
  different people. Calling the right one first saves a wasted site visit.</p>
{{fig:whotocall}}

  <h3>IT / network</h3>
  <p>Owns switches, VLANs, IP ranges, Wi-Fi and firewalls. Call them about
  <strong>reachability</strong>: you can't get a port on the controls VLAN, you're on the
  wrong <a href="subnets.html">subnet</a>, or something is blocking UDP 47808 between you
  and the controllers. One catch: on a lot of older sites the controls contractor installed
  and still owns the BAS switches, and IT has never touched them. Ask before you assume.</p>

  <h3>HVAC / mechanical contractor</h3>
  <p>Owns the physical equipment: RTUs, AHUs, chillers, boilers, pumps, fans, VFDs,
  dampers, valves. Call them when the <strong>machine</strong> is the problem. A typical
  example: the BO for <code>AHU-1 SF-C</code> reads On, the VFD shows no fault on the network,
  but there's no airflow because a belt is gone.</p>

  <h3>Controls / BMS contractor</h3>
  <p>Also called the ATC or temperature controls contractor. They programmed and
  commissioned the controllers and the head-end (Niagara, Metasys, Desigo CC, EBO, WebCTRL
  and so on). Call them when the equipment is healthy and reachable but the
  <strong>logic</strong> is wrong: a point
  <a href="bacnet-priority-and-stuck-overrides.html">stuck in override</a>, a schedule not
  running, a setpoint that won't hold, a
  <a href="duplicate-bacnet-device-id.html">duplicate Device ID</a>, or MS/TP controllers
  that aren't routed onto IP. On some jobs the controls contractor works under the
  mechanical contractor, so your first call may still go to mechanical.</p>

  <h2>Symptom &rarr; who to call first</h2>
  <table>
    <tr><th>What you're seeing</th><th>Call first</th></tr>
    <tr><td>Scan finds nothing; you're on office or guest Wi-Fi, or the wrong VLAN</td><td>Network owner</td></tr>
    <tr><td>Some controllers answer but a firewall or VLAN blocks others</td><td>Network owner</td></tr>
    <tr><td>You need a static IP, a port on the controls VLAN, or a route to another subnet</td><td>Network owner</td></tr>
    <tr><td>The controller answers and commands the output, but the fan/pump/compressor won't run</td><td>HVAC / mechanical</td></tr>
    <tr><td>No heat or cooling with no control fault, a leak, a unit locked out on a safety</td><td>HVAC / mechanical</td></tr>
    <tr><td>A point is commanded and nobody knows who left it there</td><td>Controls / BMS</td></tr>
    <tr><td>Schedule, setpoint or sequence not behaving</td><td>Controls / BMS</td></tr>
    <tr><td>Duplicate Device IDs, unconfigured controllers, missing points</td><td>Controls / BMS</td></tr>
    <tr><td>MS/TP controllers visible in the head-end but not in a scan</td><td>Controls / BMS</td></tr>
    <tr><td>Remote subnets need a BBMD or foreign-device registration</td><td>Controls / BMS, with the network owner</td></tr>
  </table>

  <h2>What to have ready</h2>
  <ul>
    <li><strong>Your phone's IP address.</strong> The app shows it on the scan screen, with a
    Copy button. That's the first thing a network person will ask for.</li>
    <li><strong>The Device ID, name and IP</strong> of the controller in question.</li>
    <li><strong>The point and what it's doing:</strong> Present Value, units, status, and the
    <em>Commanded At</em> priority from the point screen.</li>
    <li><strong>What you expected versus what you saw.</strong> &ldquo;RTU-3 SF-C reads On,
    Commanded At shows an override holding it, fan not turning&rdquo; tells everyone whose
    problem it is.</li>
    <li><strong>Where you're plugged in:</strong> which panel, switch and port.</li>
  </ul>
  <p>For a controls call, an exported spreadsheet of the device's points is often the
  quickest thing to send. See
  <a href="vendor-asking-for-bacnet-information.html">what to send when a vendor asks for
  your BACnet information</a>.</p>

  <h2>The grey areas</h2>
  <ul>
    <li><strong>&ldquo;I can't find any devices.&rdquo;</strong> Usually a network or
    which-port-am-I-in problem first. If you're definitely on the controls VLAN and the
    missing controllers are MS/TP, it becomes a controls question: are those trunks
    <a href="does-easy-bacnet-support-mstp-rs485.html">routed onto IP</a>? A
    <a href="usb-rs485-adapter-for-bacnet-mstp.html">USB RS-485 adapter</a> on the trunk shows whether the controllers
    themselves are talking.</li>
    <li><strong>&ldquo;The value looks wrong.&rdquo;</strong> Check the
    status flags. A FAULT on a sensor is
    usually wiring or a failed sensor (controls, sometimes mechanical). A sane value that
    nothing acts on is usually an override or sequence problem (controls).</li>
    <li><strong>&ldquo;It worked yesterday.&rdquo;</strong> Ask what changed: a network change,
    a failed part, or someone editing the program.</li>
  </ul>

  <h2>Where Easy BACnet fits</h2>
  <p>The app shows what's on the BACnet IP network, what each point reads, and which
  priority is commanding it. That's enough to call the right people with evidence. It won't
  fix a VLAN, a motor or a sequence. It reaches MS/TP controllers through a router or
  <a href="does-easy-bacnet-support-mstp-rs485.html">directly with a USB RS-485 adapter</a>.</p>
""",
    related=[
        ("guides/subnets", "Why am I on the wrong network even though I'm plugged into the switch?"),
        ("guides/cant-find-what-im-looking-for", "What do I do if I can&rsquo;t find my BACnet devices?"),
        ("guides/does-easy-bacnet-support-mstp-rs485", "Does Easy BACnet support MS/TP or RS-485?"),
        ("guides/vendor-asking-for-bacnet-information", "A vendor asked for my BACnet information &mdash; what do I send?"),
    ],
))

GUIDES.append(dict(
    slug="guides/what-is-bacnet",
    title="What is BACnet? A plain-English guide | Easy BACnet",
    question="What is BACnet?",
    description="BACnet is the standard protocol building controls use to talk over a network: HVAC, lighting, metering. What it is, how BACnet IP works, how to see it.",
    answer_html="""<p><strong>BACnet is the open protocol most building controls use to
    talk to each other and to the BAS front end.</strong> It's defined by ASHRAE Standard 135
    (also ISO 16484-5), so a VAV controller from one manufacturer can be read by a head-end
    from another. On most sites it runs as <strong>BACnet IP</strong> (UDP port 47808) on a
    controls network or VLAN kept apart from the office network, with smaller field
    controllers on <strong>MS/TP</strong> serial trunks behind routers. Each controller is a
    <em>device</em>; each value inside it, such as a temperature, a fan command or a setpoint,
    is an <em>object</em>, usually called a <em>point</em>. Easy BACnet shows all of that on a
    phone connected to the BACnet IP network.</p>""",
    body_html="""
  <h2>Why it exists</h2>
  <p>Before BACnet, each controls manufacturer had its own proprietary protocol, and mixing
  brands meant gateways or a rip-and-replace. ASHRAE published BACnet in 1995 as a
  vendor-neutral standard for how controllers describe themselves and exchange values. Today a
  Trane RTU controller, a JCI VAV controller and a Schneider power meter can sit on the same
  network and be read by the same tool.</p>

  <h2>Devices, objects and properties</h2>
{{fig:objects}}
  <ul>
    <li><strong>Device</strong>: one controller, gateway or smart piece of equipment. It has a
    <a href="bacnet-device-id-explained.html">Device ID</a> (instance number) that must be
    unique on the whole BACnet network, and on BACnet IP an IP address.</li>
    <li><strong>Object</strong>: one thing inside the device, such as an Analog Input for a
    space temp, a Binary Output for a fan start/stop, or an Analog Value for a setpoint. Each
    has an <a href="bacnet-object-types-explained.html">object type</a> and an instance
    number.</li>
    <li><strong>Property</strong>: a field on an object. <code>Present_Value</code> is the one
    you usually want; others include <code>Object_Name</code>, <code>Units</code>,
    <code>Status_Flags</code> and <code>Description</code>.</li>
  </ul>
  <p>Every device keeps an <code>Object_List</code> property naming all its objects. Read out
  with names and values, that's its <a href="what-is-a-bacnet-points-list.html">points
  list</a>.</p>

  <h2>Finding devices</h2>
  <p>A tool doesn't need to know addresses up front. It asks the whole network &ldquo;who's
  out there?&rdquo; and every BACnet device answers with its Device ID. That's what happens
  when you tap <strong>Scan for Devices</strong> in Easy BACnet. The question only reaches
  your own subnet (unless the site has a BBMD to pass it on), so a device on another subnet
  won't show up in a plain scan. The technical names for the question and answer are
  <a href="who-is-i-am-explained.html">Who-Is and I-Am</a>.</p>

  <h2>BACnet IP and MS/TP</h2>
  <ul>
    <li><strong>BACnet IP</strong> runs over Ethernet on
    <a href="what-port-does-bacnet-use.html">UDP 47808</a>. Supervisory controllers, plant
    controllers and many newer field controllers use it. This is what a phone or laptop
    reaches, usually by plugging into a controls switch or joining the BAS VLAN.</li>
    <li><strong><a href="bacnet-mstp-vs-bacnet-ip.html">BACnet MS/TP</a></strong> runs on an
    RS-485 twisted pair and is common for VAVs, fan coils and unit controllers. Devices behind
    a BACnet router are reachable over IP; a phone can also join the trunk directly with a
    <a href="usb-rs485-adapter-for-bacnet-mstp.html">USB RS-485 adapter</a>.</li>
  </ul>

  <div class="callout">
  <p><strong>Where Easy BACnet fits.</strong> It's a BACnet IP browser. Get the phone onto the
  controls network, scan, and it lists the devices, their points, live values, and which
  priority is commanding each point. With write mode on it can also command and release
  points. With a USB RS-485 adapter it can also scan an MS/TP trunk directly.</p>
  </div>

  <h2>What it's used for</h2>
  <p>Mostly HVAC: AHUs, RTUs, VAVs, chillers, boilers, pumps, fan coils. Also lighting
  panels, power and utility meters, and some integrations with access control and fire
  systems. If a building has a BAS or BMS, BACnet is very often what's underneath it.</p>

  <h2>See it for yourself</h2>
  <p>The quickest way to understand it is to look at a live system:
  <a href="how-to-use-easy-bacnet.html">run a scan</a>, open a device and browse its points.
  Keep the <a href="bacnet-glossary.html">BACnet glossary</a> handy for the terms.</p>
""",
    related=[
        ("guides/bacnet-glossary", "BACnet glossary: the terms explained"),
        ("guides/what-is-a-bacnet-points-list", "What is a BACnet IP points list?"),
        ("guides/who-is-i-am-explained", "BACnet Who-Is and I-Am explained"),
        ("guides/bacnet-vs-modbus", "BACnet vs Modbus: the difference"),
    ],
))

GUIDES.append(dict(
    slug="guides/bacnet-glossary",
    title="BACnet glossary: the terms explained | Easy BACnet",
    question="BACnet glossary: what do all the terms mean?",
    description="Plain-English definitions of BACnet terms you meet in the field: device, object, point, Present_Value, priority array, Who-Is, BBMD, MS/TP and more.",
    answer_html="""<p><strong>Plain-English definitions of the BACnet terms you'll run into on
    the job.</strong> A <em>device</em> is one controller; an <em>object</em> (usually called a
    <em>point</em>) is one value inside it; <em>Present_Value</em> is its current reading or
    command. Device ID, object types, the priority array, Who-Is/I-Am, BBMDs and MS/TP are
    below, each linked to a longer guide.</p>""",
    body_html="""
  <h2>The basics</h2>
  <table>
    <tr><th>Term</th><th>What it means</th></tr>
    <tr><td><strong>BACnet</strong></td><td>The open building-automation protocol defined by ASHRAE 135 / ISO 16484-5. See <a href="what-is-bacnet.html">What is BACnet?</a></td></tr>
    <tr><td><strong>Device</strong></td><td>One controller, gateway or piece of equipment on the network. Has a Device ID and, on BACnet IP, an IP address.</td></tr>
    <tr><td><strong>Object</strong></td><td>One thing inside a device: an input, an output, a setpoint, a schedule. Has a type and an instance number.</td></tr>
    <tr><td><strong>Point</strong></td><td>The everyday word for an object you read or command. A device's full set is its <a href="what-is-a-bacnet-points-list.html">points list</a>.</td></tr>
    <tr><td><strong>Property</strong></td><td>A field on an object, e.g. <code>Object_Name</code>, <code>Present_Value</code>, <code>Units</code>, <code>Status_Flags</code>.</td></tr>
    <tr><td><strong>Present_Value</strong></td><td>The current reading (inputs) or current command/value (outputs and values).</td></tr>
    <tr><td><strong>Object_List</strong></td><td>A property of the Device object listing every object in it. Reading it is how a tool builds the points list.</td></tr>
  </table>

  <h2>Identifying and finding things</h2>
  <table>
    <tr><th>Term</th><th>What it means</th></tr>
    <tr><td><strong><a href="bacnet-device-id-explained.html">Device ID</a></strong></td><td>The device's instance number, 0&ndash;4194302, unique across the whole BACnet network (including routed MS/TP). Not the IP address. 4194303 is reserved as a wildcard.</td></tr>
    <tr><td><strong><a href="bacnet-object-types-explained.html">Object type</a></strong></td><td>What kind of object it is: Analog Input (AI), Binary Output (BO), Multi-state Value (MSV) and so on.</td></tr>
    <tr><td><strong>Instance number</strong></td><td>Which one of that type in the device: AI 1, AI 2, AV 3001.</td></tr>
    <tr><td><strong>Object Identifier</strong></td><td>Type and instance packed into one 32-bit number (10 bits type, 22 bits instance). Our <a href="../bacnet-object-id-decoder.html">decoder tool</a> splits it apart.</td></tr>
    <tr><td><strong><a href="who-is-i-am-explained.html">Who-Is / I-Am</a></strong></td><td>The broadcast request and the replies that let a tool discover devices without knowing their addresses.</td></tr>
    <tr><td><strong>Segmentation</strong></td><td>Splitting a large reply across several packets. Small controllers often don't support it, which is why tools read a big Object_List one entry at a time.</td></tr>
  </table>

  <h2>Commanding and overrides</h2>
  <table>
    <tr><th>Term</th><th>What it means</th></tr>
    <tr><td><strong><a href="bacnet-priority-and-stuck-overrides.html">Priority array</a></strong></td><td>16 slots on a commandable object. The lowest-numbered slot holding a value wins (1 is highest).</td></tr>
    <tr><td><strong>Command priority</strong></td><td>The slot (1&ndash;16) a write goes into. The standard names 1&ndash;2 life safety, 5 critical equipment control, 6 minimum on/off and 8 manual operator, and leaves the rest open; which slot a tool or program uses is set by each site.</td></tr>
    <tr><td><strong>Relinquish_Default</strong></td><td>The value the object uses when every priority slot is empty.</td></tr>
    <tr><td><strong>Release (relinquish)</strong></td><td>Writing NULL to a slot to clear it. See <a href="bacnet-priority-and-stuck-overrides.html">how to release an override</a>.</td></tr>
    <tr><td><strong>Commandable</strong></td><td>Has a priority array. Analog/Binary/Multi-state Outputs always do; Values (AV, BV, MSV) only if the vendor built them that way. Inputs never do.</td></tr>
    <tr><td><strong>Out_Of_Service</strong></td><td>A property that disconnects <code>Present_Value</code> from the physical I/O so it can be written for testing.</td></tr>
    <tr><td><strong>Status_Flags</strong></td><td>Four flags on a point: IN_ALARM, FAULT, OVERRIDDEN, OUT_OF_SERVICE.</td></tr>
  </table>

  <h2>Networking and wiring</h2>
  <table>
    <tr><th>Term</th><th>What it means</th></tr>
    <tr><td><strong>BACnet IP</strong></td><td>BACnet in UDP over Ethernet, normally on <a href="what-port-does-bacnet-use.html">port 47808</a> (0xBAC0). What a phone can reach.</td></tr>
    <tr><td><strong><a href="bacnet-mstp-vs-bacnet-ip.html">MS/TP</a></strong></td><td>BACnet over an RS-485 twisted pair, common for VAVs and unit controllers. Devices are addressed by a MAC (0&ndash;127 for masters). A phone reaches it through a BACnet router, or directly with a <a href="usb-rs485-adapter-for-bacnet-mstp.html">USB RS-485 adapter</a>.</td></tr>
    <tr><td><strong>BACnet router</strong></td><td>Connects BACnet networks, typically MS/TP trunks to BACnet IP, so routed devices can be reached from IP.</td></tr>
    <tr><td><strong><a href="bacnet-network-numbers-and-routers.html">Network number</a></strong></td><td>The BACnet number of a network segment (e.g. each MS/TP trunk). Routed devices are addressed by network number plus MAC. Must be unique on the site.</td></tr>
    <tr><td><strong>Max_Master</strong></td><td>An MS/TP setting: the highest MAC a device will pass the token to. Set too low, higher-addressed controllers never talk. See <a href="bacnet-mstp-troubleshooting.html">MS/TP troubleshooting</a>.</td></tr>
    <tr><td><strong>BBMD</strong></td><td>BACnet/IP Broadcast Management Device. Forwards BACnet broadcasts such as Who-Is between IP subnets, and accepts foreign-device registrations.</td></tr>
    <tr><td><strong>Foreign device</strong></td><td>A tool on another subnet that registers with a BBMD so it can send and receive broadcasts through it.</td></tr>
    <tr><td><strong><a href="subnets.html">Subnet</a></strong></td><td>The IP range your phone is on. A broadcast scan only reaches devices on the same subnet unless a BBMD is used.</td></tr>
    <tr><td><strong><a href="what-is-bacnet-sc.html">BACnet/SC</a></strong></td><td>Secure Connect, a newer TLS-based BACnet transport that runs through hubs with per-device certificates. Easy BACnet doesn't speak it; it uses BACnet IP and MS/TP.</td></tr>
  </table>

  <h2>Documents and data exchange</h2>
  <table>
    <tr><th>Term</th><th>What it means</th></tr>
    <tr><td><strong><a href="bacnet-cov-vs-polling.html">COV</a></strong></td><td>Change of Value. A client subscribes and the device reports a point when it changes, instead of being polled on a timer.</td></tr>
    <tr><td><strong><a href="bacnet-pics-explained.html">PICS</a></strong></td><td>Protocol Implementation Conformance Statement: the maker's list of which BACnet services, objects and network options a device supports. Not a points list.</td></tr>
    <tr><td><strong>BIBB</strong></td><td>BACnet Interoperability Building Block, a named capability such as DS-RP-B (answers reads). A PICS lists them.</td></tr>
    <tr><td><strong>BTL</strong></td><td>BACnet Testing Laboratories. A BTL listing means the device's claims were tested.</td></tr>
    <tr><td><strong>EDE file</strong></td><td>Engineering Data Exchange: a fixed-column CSV for moving a point list between tools. See <a href="export-bacnet-points-to-csv.html">exporting points</a>.</td></tr>
  </table>

  <div class="callout">
  <p>New to this? Start with <a href="what-is-bacnet.html">What is BACnet?</a>, then come back
  here when a term trips you up.</p>
  </div>
""",
    related=[
        ("guides/what-is-bacnet", "What is BACnet?"),
        ("guides/what-is-a-bacnet-points-list", "What is a BACnet IP points list?"),
        ("guides/bacnet-object-types-explained", "BACnet object types explained"),
        ("guides/bacnet-priority-and-stuck-overrides", "BACnet priority and stuck overrides"),
        ("guides/bacnet-engineering-units-explained", "What do the units on a BACnet point mean?"),
    ],
))

GUIDES.append(dict(
    slug="guides/bacnet-engineering-units-explained",
    title="BACnet Engineering Units List and Unit Codes | Easy BACnet",
    updated="2026-11-17",
    question="What do the units on a BACnet point mean?",
    description="BACnet unit codes for the Units property: 64 = degrees F, 62 = degrees C, 29 = %RH, 58 = inches of water, 84 = CFM, 98 = percent, and how to read them.",
    answer_html="""<p><strong>Analog BACnet points carry a <code>Units</code> property, a
    standard code that says what the number means.</strong> A Present_Value of
    <code>55.0</code> on <code>AHU-1 SA-T</code> is just a number; with
    <code>Units = degrees-Fahrenheit</code> it's 55&nbsp;&deg;F supply air. The standard fixes
    the list of codes, so the same code means the same thing on every brand. Easy BACnet reads
    the code and shows a short name next to the value (&deg;F, % RH, CFM).</p>""",
    body_html="""
  <h2>What the Units property is</h2>
  <p>Every code is listed in our <a href="../bacnet-reference/engineering-units.html">BACnet engineering units list</a>.</p>
  <p>Analog Inputs, Outputs and Values all have a <code>Units</code> property alongside
  <code>Present_Value</code>. It holds an enumerated code from the BACnet standard, for
  example 64 for degrees-Fahrenheit, 62 for degrees-Celsius, 58 for inches-of-water, 84 for
  cubic-feet-per-minute and 98 for percent. Binary and multi-state objects have no
  <code>Units</code> property at all; their meaning comes from their states.</p>
  <p>Easy BACnet reads the code and shows a readable label in the Units row of the point
  screen, so <code>RM-214 ZN-T</code> reads as 72.4 with units &deg;F. If a
  device returns a code the app doesn't have a name for, you'll see it as &ldquo;units&nbsp;N&rdquo;
  with the raw number, which you can look up in the standard.</p>

  <h2>Units you'll see most</h2>
  <table>
    <tr><th>Category</th><th>Typical units</th><th>Seen on</th></tr>
    <tr><td>Temperature</td><td>&deg;F, &deg;C</td><td>Zone, supply, return, mixed, outdoor air; water temps; setpoints</td></tr>
    <tr><td>Humidity</td><td>% RH</td><td>Zone and duct humidity, outdoor air</td></tr>
    <tr><td>Air pressure</td><td>in of water, Pa</td><td>Duct static, filter DP, building static</td></tr>
    <tr><td>Water pressure</td><td>psi, kPa</td><td>Loop DP, pump discharge</td></tr>
    <tr><td>Air flow</td><td>CFM, L/s</td><td>VAV boxes, outdoor air stations</td></tr>
    <tr><td>Water flow</td><td>GPM, L/s</td><td>Chilled and hot water loops</td></tr>
    <tr><td>Percent</td><td>%</td><td>Damper and valve commands, VFD speed</td></tr>
    <tr><td>Power and energy</td><td>kW, kWh, A, V</td><td>Meters, VFDs</td></tr>
    <tr><td>Air quality</td><td>ppm</td><td>CO2 sensors</td></tr>
    <tr><td>Time</td><td>hours, minutes, seconds</td><td>Runtimes, delays, timers</td></tr>
  </table>

  <h2>Common BACnet unit codes</h2>
  <p>The number a device returns in the <code>Units</code> property, and what it means.
  The <a href="../bacnet-reference/engineering-units.html">full engineering units list</a>
  has every code.</p>
  <table>
    <tr><th>Code</th><th>Unit</th><th>Shown as</th></tr>
    <tr><td>64</td><td>degrees-fahrenheit</td><td>&deg;F</td></tr>
    <tr><td>62</td><td>degrees-celsius</td><td>&deg;C</td></tr>
    <tr><td>29</td><td>percent-relative-humidity</td><td>% RH</td></tr>
    <tr><td>98</td><td>percent</td><td>%</td></tr>
    <tr><td>58</td><td>inches-of-water</td><td>in of water</td></tr>
    <tr><td>53</td><td>pascals</td><td>Pa</td></tr>
    <tr><td>56</td><td>pounds-force-per-square-inch</td><td>psi</td></tr>
    <tr><td>54</td><td>kilopascals</td><td>kPa</td></tr>
    <tr><td>84</td><td>cubic-feet-per-minute</td><td>CFM</td></tr>
    <tr><td>87</td><td>liters-per-second</td><td>L/s</td></tr>
    <tr><td>89</td><td>us-gallons-per-minute</td><td>GPM</td></tr>
    <tr><td>96</td><td>parts-per-million</td><td>ppm</td></tr>
    <tr><td>48</td><td>kilowatts</td><td>kW</td></tr>
    <tr><td>19</td><td>kilowatt-hours</td><td>kWh</td></tr>
    <tr><td>3</td><td>amperes</td><td>A</td></tr>
    <tr><td>5</td><td>volts</td><td>V</td></tr>
    <tr><td>27</td><td>hertz</td><td>Hz</td></tr>
    <tr><td>71 / 72 / 73</td><td>hours / minutes / seconds</td><td>h / min / s</td></tr>
    <tr><td>95</td><td>no-units</td><td>(blank)</td></tr>
  </table>

  <div class="callout">
  <p><strong>No units is normal for some points.</strong> Counters, ratios, mode indexes and
  some setpoint AVs carry <code>no-units</code>. The app shows those with a blank unit. It
  doesn't mean anything is broken.</p>
  </div>

  <h2>When the units look wrong</h2>
  <ul>
    <li><strong>A zone temp around 22 where you expected 72.</strong> The controller is
    working in &deg;C. Check the Units label; the value is probably fine.</li>
    <li><strong>The head-end shows &deg;F but the controller says &deg;C.</strong> Many
    front ends convert units on display, so the graphic and the raw BACnet value can differ.
    The app shows what the controller actually holds.</li>
    <li><strong>The label doesn't match the point.</strong> AVs created during programming
    are sometimes left at a default unit, so a static pressure setpoint might say
    <code>no-units</code> or even &deg;F. Go by the point name and the value, and tell
    whoever <a href="who-to-call-it-hvac-or-controls.html">programmed the system</a>.</li>
  </ul>

  <h2>Units in an export</h2>
  <p>When you <a href="export-bacnet-points-to-csv.html">export a points list</a>, the
  spreadsheet has a Units column next to Present Value, so whoever receives it can read
  &ldquo;55.0&nbsp;&deg;F&rdquo; instead of guessing what 55 means.</p>
""",
    related=[
        ("guides/bacnet-object-types-explained", "BACnet object types explained"),
        ("guides/what-is-a-bacnet-points-list", "What is a BACnet IP points list?"),
        ("guides/export-bacnet-points-to-csv", "Export BACnet points to Excel"),
    ],
))

GUIDES.append(dict(
    slug="guides/duplicate-bacnet-device-id",
    title="Duplicate BACnet Device ID: how to fix it | Easy BACnet",
    updated="2026-11-19",
    question="Two devices have the same BACnet Device ID &mdash; what do I do?",
    description="A BACnet Device ID must be unique network-wide. When two devices share one, the head-end loses track of them. How to spot a duplicate and get it fixed.",
    answer_html="""<p><strong>A Device ID has to be unique across the whole BACnet network,
    including every routed MS/TP trunk.</strong> When two controllers share one, the head-end
    binds that ID to whichever device answered last, so points drop offline, flip between two
    units, or read values from the wrong equipment. Easy BACnet flags it after a scan
    (&ldquo;device ID(s) are duplicated on the network&rdquo;) and marks both devices
    <em>duplicate ID</em>. The fix is to renumber one of them, which is a job for
    <a href="who-to-call-it-hvac-or-controls.html">the controls contractor</a>.</p>""",
    body_html="""
  <h2>Why duplicates cause trouble</h2>
  <p>BACnet clients find a device by its <a href="bacnet-device-id-explained.html">Device
  ID</a> and then remember its address. A head-end looking for device 20114 asks the network
  &ldquo;who is 20114?&rdquo;, takes whichever answer comes back, and uses that address from
  then on. With two controllers on 20114:</p>
  <ul>
    <li>Both answer, and the head-end's binding can <strong>flip between them</strong> after
    a restart or rediscovery.</li>
    <li>Points can <strong>go offline and come back</strong>, or show values that clearly
    belong to a different unit.</li>
    <li><strong>Commands can land on the wrong controller</strong>, because the head-end is
    sending to whatever address it last bound.</li>
  </ul>

  <h2>How Easy BACnet shows it</h2>
  <p>The app keeps every reply it gets, keyed by Device ID <em>and</em> address, so two
  controllers on one ID both appear in the list. After the scan you'll see a warning such as
  <em>&#9888; 1 device ID(s) are duplicated on the network</em>, and in the Easy BACnet Mode
  results each affected device is marked <em>&#9888; duplicate ID</em> next to its own IP.
  Browser Mode lists both too, with network number and MAC for routed devices. Because the app reads each device at the address it answered from,
  you can open both and compare names and points to see which is which.</p>
  <p>The scan also warns separately when two MS/TP controllers share one MAC address behind
  a router. That's a different fault on the trunk, but it causes similar
  flaky comms.</p>

  <div class="callout">
  <p><strong>Hold off on writes until it's sorted.</strong> Even if the app reaches the right
  box, the head-end may not, and changes you make can get confused with the other unit.</p>
  </div>

  <h2>Where duplicates come from</h2>
  <ul>
    <li><strong>A replacement controller</strong> loaded from another unit's backup, or a
    panel copied from a template, without renumbering.</li>
    <li><strong>MS/TP controllers whose Device ID is derived from their MAC</strong> (some
    vendors default to a base number plus the MAC). Two trunks each with a MAC 5 controller
    end up with the same ID unless each trunk gets its own base.</li>
    <li><strong>Two buildings or two contractors' networks joined</strong> later, each with
    its own numbering scheme.</li>
    <li><strong>New controllers left at the vendor default ID</strong> and installed side by
    side.</li>
    <li><strong>A test device or emulator left running</strong> with a live ID. If you use
    Easy BACnet's <a href="bacnet-device-emulator-check-writes.html">Device Emulator</a> to
    stand in for a controller, take the real one off the network first and stop the emulator
    when you finish.</li>
  </ul>

  <h2>How it gets fixed</h2>
  <p>One of the two controllers gets a new, unused Device ID in its own configuration tool,
  then the head-end rediscovers it and remaps its points. That's controls contractor work,
  not something to do from a browsing tool. Most sites have a numbering scheme (for example
  building + floor + trunk + MAC, giving IDs like 20114) and the new number should follow it.</p>

  <h2>What to send them</h2>
  <p>The shared Device ID, both IP addresses (or network numbers and MACs), and both device
  names. An <a href="export-bacnet-points-to-csv.html">export of the scan</a> covers all of
  that. See <a href="vendor-asking-for-bacnet-information.html">what to send when a vendor
  asks for your BACnet information</a>.</p>
""",
    related=[
        ("guides/bacnet-device-id-explained", "What is a BACnet Device ID?"),
        ("guides/who-is-i-am-explained", "BACnet Who-Is and I-Am explained"),
        ("guides/who-to-call-it-hvac-or-controls", "Who do I call &mdash; IT, HVAC, or controls/BMS?"),
        ("guides/why-cant-i-find-my-bacnet-devices", "Why can't I find my BACnet IP devices?"),
    ],
))

GUIDES.append(dict(
    slug="guides/is-it-safe-to-write-to-bacnet",
    title="Is it safe to write to a BACnet point? | Easy BACnet",
    question="Is it safe to write to a BACnet point?",
    description="Reading BACnet doesn't change anything. Writing commands live equipment: fine when you understand priority and release, risky if you command blindly.",
    answer_html="""<p><strong>Reading doesn't change anything. Writing commands live
    equipment.</strong> A write to a commandable point sits in its
    <a href="bacnet-priority-and-stuck-overrides.html">priority array</a> and holds until
    someone releases it. If you know the
    point, write at the priority the site uses and release when you're done, it's routine
    work. Commanding points you don't understand on an occupied building can upset comfort,
    waste energy or trip equipment. Easy BACnet keeps write mode off until you turn it on, and
    turns it off again every time the app starts.</p>""",
    body_html="""
  <h2>Reading</h2>
  <p>Scanning, browsing points, reading values and
  <a href="export-bacnet-points-to-csv.html">exporting</a> only request information; nothing
  in the controllers changes. Two cautions still apply. Reading every point on a big site adds
  traffic, and an MS/TP trunk behind a router is slow, so don't keep re-reading thousands of
  points through a busy router. And on someone else's network, get permission before you plug
  in and scan.</p>

  <h2>What a write does</h2>
  <p>If you command <code>AHU-1 SF-C</code> On, the fan starts. If you command an OA damper
  to 100%, it opens. On a commandable point the value stays in its priority slot until
  someone clears it, through schedule changes, power cycles of the head-end, and you leaving
  site. That's how BACnet commanding is meant to work, and it's also why forgotten overrides
  are the most common mess techs leave behind.</p>
  <p>Not every point is commandable. Many AVs used as setpoints have no priority array: a
  write just replaces the value, the priority is ignored, and there's nothing to release. The
  only way back is to write the old value again, so note it before you change it.</p>
{{fig:writeflow}}

  <h2>How to write responsibly</h2>
  <ul>
    <li><strong>Read and note first.</strong> Confirm the device, the point name and the
    current value, and whether it's commandable (the point screen shows <em>Commanded At</em>
    for commandable points).</li>
    <li><strong>Write at the slot the site uses.</strong> Which priority a manual command
    belongs in is the site's decision, set by the controls contractor or the building's
    controls standard, so ask before you write. For reference, the BACnet standard reserves
    1 and 2 for life safety, 5 for critical equipment control and 6 for minimum on/off.</li>
    <li><strong>Change one thing at a time</strong> and watch the equipment respond.</li>
    <li><strong>Release when finished</strong> and check Commanded At shows the program back
    in control. The <strong>Session write log</strong> in the main menu lists everything you
    wrote.</li>
    <li><strong>Clear it with whoever runs the building.</strong> On an occupied or critical
    site, commanding a point is an operational change. Check with the
    <a href="who-to-call-it-hvac-or-controls.html">controls contractor or facility staff</a>
    first.</li>
  </ul>

  <h2>Where it goes wrong</h2>
  <ul>
    <li><strong>Occupants and process.</strong> Overriding a setpoint or fan in an occupied
    space, a lab, a grow room or a data hall has immediate effects.</li>
    <li><strong>Equipment.</strong> Forcing a valve or damper against the sequence can waste
    energy, freeze a coil on a cold day, or short-cycle a compressor.</li>
    <li><strong>Inputs.</strong> A write to an AI or BI is refused unless Out_Of_Service is
    true. Putting an input out of service to force it means the sequence runs on your fake
    value until someone sets it back.</li>
    <li><strong>The forgotten override.</strong> The command was fine; leaving it in place is
    what caused weeks of a unit &ldquo;not working right.&rdquo;</li>
  </ul>

  <h2>What Easy BACnet does to help</h2>
  <p>Write mode is <strong>off by default and turns off every time the app starts</strong>.
  On the point screen every write shows a confirmation with the old value, the new value and
  the priority before anything is sent (on a custom remote, minus/plus, a toggle and a
  multi-state pick act at once; a button and a release ask first), and the app re-reads the point afterwards so you see what actually
  happened. On an input it warns you that the write will be ignored unless the point is out of
  service. <a href="bacnet-priority-and-stuck-overrides.html">Release to Auto</a> is on the same
  screen.</p>
""",
    related=[
        ("guides/how-to-write-to-a-bacnet-point", "How to write to a BACnet point"),
        ("guides/bacnet-priority-and-stuck-overrides", "BACnet priority and stuck overrides"),
        ("guides/who-to-call-it-hvac-or-controls", "Who do I call &mdash; IT, HVAC, or controls/BMS?"),
        ("guides/bacnet-write-access-denied", "What does BACnet 'Write Access Denied' mean, and how do I fix it?"),
        ("guides/bacnet-value-does-not-change-when-written", "Why doesn't my BACnet value change when I write to it?"),
    ],
))

GUIDES.append(dict(
    slug="guides/bacnet-mstp-troubleshooting",
    title="BACnet MS/TP troubleshooting checklist | Easy BACnet",
    question="How do I troubleshoot a BACnet MS/TP trunk?",
    description="Devices dropping off an MS/TP trunk? Check wiring, termination, bias, baud rate, MAC addresses and Max_Master in that order. What each fault looks like.",
    answer_html="""<p>Work from the wire up. Check polarity and the signal common, then
    termination (120&nbsp;&Omega; at the two ends of the trunk and nowhere else) and bias
    (one set, at most two). Then make sure every device runs the same baud rate, no two
    devices share a MAC address, and <code>Max_Master</code> is at least the highest master
    MAC on the trunk. Most dead or flaky trunks are one of those. The pattern of which devices
    are missing usually tells you which.</p>""",
    body_html="""
  <h2>Read the symptom first</h2>
  <p>Before you open a panel, look at <em>which</em> devices are missing and
  <em>when</em>. A scan from the IP side through the trunk's BACnet router gives you the
  list: every MS/TP device that answers shows up at the router's IP address with a network
  number and MAC.</p>
  <table>
    <tr><th>What you see</th><th>Look at first</th></tr>
    <tr><td>Whole trunk gone</td><td>The router's MS/TP port, a short or open at the start of the run, a device holding the bus</td></tr>
    <tr><td>Every device past one point is missing</td><td>A break or bad splice at that point; termination in the wrong place</td></tr>
    <tr><td>Devices with high MACs never appear, low ones are fine</td><td><code>Max_Master</code> set too low on one or more devices</td></tr>
    <tr><td>Two devices trade places, or one appears and vanishes</td><td>Duplicate MAC address</td></tr>
    <tr><td>Everything is there but slow, and drops out now and then</td><td>Baud mismatch on one device, reversed polarity, noise, or a trunk that is simply too long or too full</td></tr>
    <tr><td>One device missing, the rest fine</td><td>That device: power, its MAC, its baud rate, its wiring at the terminal</td></tr>
  </table>
{{fig:network}}

  <h2>1. Wiring</h2>
  <ul>
    <li><strong>Daisy chain, no stars.</strong> MS/TP is RS-485: one cable in, one cable
    out at each controller. A tee or a star off a terminal block causes reflections that
    show up as random errors.</li>
    <li><strong>Polarity.</strong> One device with + and &minus; swapped won't just drop
    off; it can disturb the whole trunk every time it tries to talk. Vendors label the
    terminals differently (+/&minus;, A/B, Net+/Net&minus;), and A/B is not consistent
    between brands, so go by the manual, not the letter.</li>
    <li><strong>Signal common and shield.</strong> Run the reference conductor to every
    device that has a terminal for it. Ground the shield at one point only, usually at the
    router end, and keep it continuous through each device.</li>
    <li><strong>Cable.</strong> Use the low-capacitance shielded twisted pair the vendor
    specifies. Leftover thermostat cable or Cat5 pulled in a hurry is a common source of
    trouble on longer runs.</li>
  </ul>

  <h2>2. Termination and bias</h2>
  <p>Termination is a 120&nbsp;&Omega; resistor (or a jumper or switch on the controller)
  at the two physical ends of the trunk. Not on every device, and not on stubs. Bias holds
  the idle line in a known state; the trunk needs one set, often provided by the router,
  and no more than two. Too many terminators or bias sets load the line down; none at all
  lets it float. If two short segments each work alone but fail when joined, count the
  terminators and bias jumpers first.</p>

  <h2>3. Baud rate</h2>
  <p>Every device on a trunk must run the same rate: usually 38,400 or 76,800 on newer
  jobs, 9,600 or 19,200 on older ones, and some newer devices offer 115,200. A device on the
  wrong rate doesn't just go missing; it sees garbage, may answer with garbage, and causes
  errors for everyone. Some controllers auto-detect the baud rate at power-up and lock onto
  whatever they hear first, so a trunk that was briefly wrong can stay wrong until those
  devices are power-cycled.</p>

  <h2>4. MAC addresses</h2>
  <p>Masters use MAC 0&ndash;127; slaves, which never get the token, use 128&ndash;254.
  Every MAC on one trunk must be unique. Two controllers on the same MAC answer for each
  other, corrupt each other's replies and slow the trunk; the symptom is a device whose name
  or Device ID changes between scans. MACs are usually set on DIP switches or rotary
  switches, and a replaced controller is the usual culprit. Easy BACnet warns after a scan
  when it sees two devices at the same network number and MAC.</p>
  <p>The MAC is only local to the trunk. The <a href="bacnet-device-id-explained.html">Device
  ID</a> is separate and has to be unique across the whole site; many integrators build it
  from the network number and MAC so the two stay in step.</p>

  <h2>5. Max_Master and Max_Info_Frames</h2>
  <p>Each master passes the token to the next MAC it knows about, and now and then polls the
  addresses above its own to see if anyone new has joined, but only up to its
  <code>Max_Master</code> setting. If a device's Max_Master is 31 and there is a controller
  at MAC 40, that controller may never be offered the token and never talks. Set Max_Master
  at or above the highest master MAC on the trunk, on every device. The default of 127 always
  works but wastes time polling empty addresses, so a tuned value speeds a small trunk
  up.</p>
  <p><code>Max_Info_Frames</code> is how many messages a device may send each time it holds
  the token. Field controllers are fine at 1; the router or supervisory controller handles
  traffic for the whole trunk and usually needs a higher value, or reads from the IP side
  queue up behind it.</p>

  <h2>6. Size and load</h2>
  <p>RS-485 is good for about 4,000&nbsp;ft (1,200&nbsp;m) per segment and a limited number
  of unit loads before you need a repeater. In practice, vendors recommend somewhere around
  30 to 60 controllers per trunk depending on baud rate and how much each one is polled. A
  trunk that has grown past that works, slowly, and falls over when something else goes
  wrong. Splitting it onto a second router port is often the real fix.</p>

  <h2>Tools that help</h2>
  <ul>
    <li><strong>A scan from the IP side</strong> through the router shows which MACs are
    answering. <a href="../index.html">Easy BACnet</a>'s Browser Mode lists each routed
    device with its network number and MAC, which makes the missing-above-MAC-40 pattern easy
    to spot.</li>
    <li><strong>A scan from the trunk itself.</strong> With a
    <a href="usb-rs485-adapter-for-bacnet-mstp.html">USB RS-485 adapter</a> on the phone, Easy BACnet joins the trunk
    as a master and its RS-485 card lists the masters it hears. A trunk that answers here but
    not through the router points at the router, not the wiring.</li>
    <li><strong>The router's diagnostics.</strong> Most routers and supervisory controllers
    keep per-port counters: token losses, CRC and framing errors. Climbing CRC errors point to
    wiring, noise or a baud mismatch.</li>
    <li><strong>A USB-to-RS-485 adapter and an MS/TP capture tool</strong> on a laptop, to
    watch the token go round and see which MAC is causing errors. Wireshark can decode MS/TP
    captures.</li>
    <li><strong>A meter.</strong> With power off, resistance between + and &minus; at the end
    of a correctly terminated trunk reads around 60&nbsp;&Omega; (two 120s in parallel);
    120 means one terminator is missing, 40 means there's a third.</li>
  </ul>
""",
    related=[
        ("guides/bacnet-mstp-vs-bacnet-ip", "BACnet MS/TP vs BACnet/IP"),
        ("guides/bacnet-network-numbers-and-routers", "BACnet network numbers and routers"),
        ("guides/does-easy-bacnet-support-mstp-rs485", "Does Easy BACnet support MS/TP or RS-485?"),
        ("guides/bacnet-device-shows-offline", "Why does my BACnet IP device show offline?"),
    ],
))

GUIDES.append(dict(
    slug="guides/bacnet-network-numbers-and-routers",
    title="BACnet network numbers and routers | Easy BACnet",
    question="What is a BACnet network number, and what does a BACnet router do?",
    description="Every BACnet network, each MS/TP trunk and each BACnet IP network, needs its own number. How routers use them and what a duplicate network number breaks.",
    answer_html="""<p>A <strong>network number</strong> (1&ndash;65534) names one BACnet
    network: one MS/TP trunk, or one BACnet IP network (a subnet and UDP port, plus any
    subnets joined to it by BBMDs). A <strong>BACnet router</strong> joins networks and
    forwards messages between them by number. Each number must be unique on the site, and
    every router on the same network must use the same number for it. A duplicate makes
    routed devices drop out or answer from the wrong place, and head-ends report it as a
    router loop or duplicate network.</p>""",
    body_html="""
  <h2>Why BACnet has its own network numbers</h2>
  <p>An IP router moves IP packets between subnets. It knows nothing about MS/TP trunks.
  BACnet needs its own routing so a head-end on Ethernet can reach a VAV controller on an
  RS-485 pair, and for that every BACnet network gets a number. A message to a routed device
  carries the destination network number and the device's MAC on that network; routers pass
  it along until it reaches the router attached to that network, which delivers it
  locally.</p>
{{fig:network}}

  <h2>What counts as one network</h2>
  <ul>
    <li><strong>An MS/TP trunk</strong> is one network. Each router port with a trunk on it
    needs its own number.</li>
    <li><strong>A BACnet IP network</strong> is all the devices on one IP subnet and UDP
    port, plus any other subnets tied in by BBMDs. Every router with a port on that BACnet
    IP network must be configured with the same number for it.</li>
    <li><strong>Field devices don't know their network number.</strong> It lives in the
    routers. A VAV controller only knows its MAC and its Device ID.</li>
  </ul>

  <h2>What a router does</h2>
  <p>Typically it's built into the supervisory controller (JACE, NAE/SNE, PXC, AS-P and so
  on) or is a small standalone box in the panel. It has a BACnet IP side and one or more
  MS/TP ports, each with its own network number. It announces the networks it can reach
  with <em>I-Am-Router-To-Network</em>, passes a Who-Is down each trunk and the I-Ams back
  up, and forwards reads and writes. To a tool on the IP side, every device behind it seems
  to come from the router's IP address, with the trunk's network number and the device's MAC
  in the BACnet header.</p>
  <p>Not every supervisory controller routes. Many poll their trunks for their own use and
  only republish selected points; those field controllers never appear in an IP scan
  (a <a href="usb-rs485-adapter-for-bacnet-mstp.html">USB RS-485 adapter</a> on the trunk still sees them). See
  <a href="does-easy-bacnet-support-mstp-rs485.html">does Easy BACnet support MS/TP?</a></p>

  <h2>When numbers clash</h2>
  <p>The two common faults:</p>
  <ul>
    <li><strong>Two networks, one number.</strong> Two trunks on different routers were both
    given network 2, often because each contractor started at 1 or a replacement router went
    in with the old settings. Routers now have two paths to "network 2"; devices on one trunk
    or the other disappear, or a read reaches the wrong controller.</li>
    <li><strong>One network, two numbers.</strong> Two routers on the same BACnet IP subnet
    call it by different numbers. Each one's idea of where things are disagrees with the
    other's, and discovery through them gets erratic.</li>
  </ul>
  <p>Niagara and other head-ends flag these as router loops or duplicate network alarms. A
  related fault, two routers both offering a path to the same trunk, isn't allowed by the
  standard either: one network, one route.</p>

  <h2>Numbering that holds up</h2>
  <p>Write a plan down before the job and keep it with the as-builts. A common pattern is a
  low number for the BACnet IP network and blocks per building or per supervisory controller
  for trunks, such as 1001&ndash;1009 for the trunks on controller 1 in building 1. Many
  integrators then build Device IDs from the network number and MAC, so device 14 on network
  1003 becomes 100314, which keeps Device IDs unique too. See
  <a href="bacnet-device-id-explained.html">BACnet Device IDs explained</a>.</p>

  <h2>Checking from the IP side</h2>
  <p>A scan on the BACnet IP network shows every routed device with its router's IP,
  network number and MAC. In <a href="../index.html">Easy BACnet</a>, Browser Mode lists that
  for each device, so you can see at a glance which trunks are behind which router, and
  whether two routers are claiming the same network number. Changing network numbers is done
  in the routers' own configuration tools, usually by the
  <a href="who-to-call-it-hvac-or-controls.html">controls contractor</a>.</p>
""",
    related=[
        ("guides/bacnet-mstp-vs-bacnet-ip", "BACnet MS/TP vs BACnet/IP"),
        ("guides/bacnet-mstp-troubleshooting", "How do I troubleshoot a BACnet MS/TP trunk?"),
        ("guides/bacnet-device-id-explained", "What is a BACnet Device ID?"),
        ("guides/who-is-i-am-explained", "BACnet Who-Is and I-Am explained"),
    ],
))

GUIDES.append(dict(
    slug="guides/bacnet-cov-vs-polling",
    title="BACnet COV vs polling explained | Easy BACnet",
    question="What is BACnet COV, and when is it better than polling?",
    description="COV lets a BACnet device report a value when it changes instead of being polled. How subscriptions, COV_Increment and lifetimes work, and what goes wrong.",
    answer_html="""<p><strong>Polling</strong> means the client reads a point on a timer,
    whether it changed or not. <strong>COV</strong> (Change of Value) means the client
    subscribes once and the device sends a notification when the value moves by more than its
    <code>COV_Increment</code>, or when a binary or multi-state point changes state. COV cuts
    traffic, which matters most on slow MS/TP trunks, but it's optional in BACnet, devices
    can hold only so many subscriptions, and subscriptions expire. When a head-end shows a
    value that never moves, a lapsed COV subscription is a common reason.</p>""",
    body_html="""
  <h2>Polling</h2>
  <p>The client sends ReadProperty (or ReadPropertyMultiple, several properties in one
  request) for each point every so many seconds. Every BACnet device supports reads, so
  polling always works. The cost is traffic: 400 points every 10 seconds is 40 reads a second
  whether anything changed or not. On BACnet IP that rarely matters; on a 38,400-baud MS/TP
  trunk shared by 40 controllers, it does.</p>

  <h2>COV</h2>
  <p>The client sends <em>SubscribeCOV</em> for an object, naming itself as the recipient, a
  lifetime, and whether it wants confirmed or unconfirmed notifications. From then on the
  device sends a notification carrying <code>Present_Value</code> and
  <code>Status_Flags</code>:</p>
  <ul>
    <li>for <strong>analog</strong> objects, when the value moves by more than
    <code>COV_Increment</code> since the last notification;</li>
    <li>for <strong>binary and multi-state</strong> objects, on any change of state;</li>
    <li>for any of them, when a status flag changes (into alarm, fault, overridden, out of
    service).</li>
  </ul>
  <p><em>SubscribeCOVProperty</em> does the same for one named property, on devices that
  support it.</p>

  <h2>Lifetime and renewal</h2>
  <p>A subscription runs for its lifetime in seconds, then the device drops it without
  telling anyone. The client is expected to resubscribe before it runs out. A lifetime of 0
  means "indefinite", but subscriptions are usually held in RAM and lost when the device
  restarts, so a client that never renews stops getting updates after the first power
  blip. That's the classic "the graphic says 72 and has said 72 since Tuesday" fault. A
  good head-end renews on a schedule and falls back to polling when a subscription is
  refused.</p>

  <h2>COV_Increment</h2>
  <p>On analog objects <code>COV_Increment</code> sets how far the value has to move before
  a notification goes out. Too small, say 0.01 on a noisy duct static, and the device floods
  the network. Too large, say 5 on a zone temperature, and the trend looks flat and the
  graphic looks stuck. It's a property on the object, and on many devices it is writable.</p>

  <h2>Why COV sometimes doesn't work</h2>
  <ul>
    <li><strong>The device doesn't support it.</strong> COV is optional. Check the device's
    <a href="bacnet-pics-explained.html">PICS</a> for the <code>DS-COV-B</code> building
    block.</li>
    <li><strong>The device is out of subscription slots.</strong> Small controllers may hold
    only a handful. When the head-end, an analytics platform and a second front end all
    subscribe, the last one is refused.</li>
    <li><strong>Notifications can't get back.</strong> They are sent to the address in the
    subscription. Through NAT, a VPN or a firewall that allows your requests out but not
    unsolicited packets back in, the subscription succeeds and nothing ever arrives.</li>
    <li><strong>The subscription lapsed</strong> after a device restart, and the client never
    renewed it.</li>
  </ul>

  <h2>Which one to use</h2>
  <p>Integrators commonly use COV for points behind MS/TP routers and for status points that
  rarely change, and poll fast-moving analogs on BACnet IP or anything on a device with weak
  COV support. Many head-ends let you choose per device or per point. When a value looks
  frozen, read it directly with a tool that polls. If the direct read shows a different
  value, the device is fine and the head-end's subscription is the problem.</p>
  <p><a href="../index.html">Easy BACnet</a> doesn't subscribe to anything. It reads a point
  when you open it or tap <strong>Refresh</strong>, so it leaves nothing behind in the
  device, and it's a quick way to make that direct-read check.</p>
""",
    related=[
        ("guides/bacnet-pics-explained", "How do I read a BACnet PICS?"),
        ("guides/bacnet-mstp-troubleshooting", "How do I troubleshoot a BACnet MS/TP trunk?"),
        ("guides/read-bacnet-values-from-phone", "How do I read BACnet values from a phone?"),
        ("guides/bacnet-object-types-explained", "BACnet object types explained"),
    ],
))

GUIDES.append(dict(
    slug="guides/what-is-bacnet-sc",
    title="What is BACnet/SC (Secure Connect)? | Easy BACnet",
    question="What is BACnet/SC, and is BACnet IP secure?",
    description="Plain BACnet IP has no login and no encryption. What BACnet/SC adds (TLS, certificates, hubs), what it changes on site, and how to protect BACnet IP now.",
    answer_html="""<p><strong>Plain BACnet IP has no security of its own.</strong> Anything on
    the same network that speaks BACnet can read every point and command any writable one,
    with no password and nothing encrypted. <strong>BACnet Secure Connect
    (BACnet/SC)</strong> fixes that by carrying BACnet over TLS-encrypted WebSocket
    connections, with every device holding a certificate issued for that site and talking
    through a hub instead of by broadcast. Most installed systems are still BACnet IP and
    MS/TP, so for now the protection is a separate controls network and tight firewall
    rules.</p>""",
    body_html="""
  <h2>What plain BACnet IP leaves open</h2>
  <p>BACnet IP is UDP on <a href="what-port-does-bacnet-use.html">port 47808</a>. A device
  answers any request that reaches it. There is no user, no password and no encryption, so
  the security is entirely in who can reach the network. An optional security layer was
  added to the standard years ago but was rarely implemented. That's why a phone plugged
  into the controls switch can scan and read a whole building, and why the same is true for
  anyone else who gets onto that network.</p>

  <h2>How BACnet/SC works</h2>
  <ul>
    <li><strong>TLS over WebSockets.</strong> Each device opens an encrypted connection,
    over TCP, to a <strong>hub</strong>. The hub passes messages between devices. A site can
    have a primary and a failover hub, and devices that support it can also connect to each
    other directly.</li>
    <li><strong>Certificates.</strong> Every device has its own operational certificate,
    signed by a certificate authority set up for that site, and only accepts connections from
    devices with certificates from the same issuer. These are private site certificates, not
    the public ones a website uses, and they have expiry dates that have to be managed.</li>
    <li><strong>No broadcasts.</strong> A Who-Is goes to the hub, which hands it to every
    connected node. Nothing depends on IP broadcasts, so SC crosses routers, VPNs and NAT
    without BBMDs.</li>
    <li><strong>Same BACnet above.</strong> Objects, properties, priorities and services are
    unchanged. SC is a new data link, like BACnet IP or MS/TP, and BACnet routers join SC
    networks to IP and MS/TP ones.</li>
  </ul>

  <h2>What changes on site</h2>
  <ul>
    <li><strong>Firewalls get simpler.</strong> Nodes make outbound TCP connections to the
    hub's address and port (often 443, set by the site). No inbound UDP, no broadcast
    forwarding.</li>
    <li><strong>Commissioning gets an extra job.</strong> Someone has to run the certificate
    authority, issue a certificate to every device, and renew them before they expire.
    Agree who owns that, IT or the controls contractor, before the job starts.</li>
    <li><strong>Your tools need a certificate.</strong> A BACnet IP scanner can't see an SC
    network; a tool has to be given its own certificate to join. Mixed sites, with an SC
    backbone between supervisory controllers and BACnet IP or MS/TP underneath, are common,
    and the IP and MS/TP parts below the router stay as open as before.</li>
  </ul>
  <p><a href="../index.html">Easy BACnet</a> speaks BACnet IP and MS/TP and doesn't connect
  to BACnet/SC networks.</p>

  <h2>Protecting BACnet IP today</h2>
  <ul>
    <li><strong>Keep controls on their own VLAN or network</strong>, not the office or guest
    network. See <a href="subnets.html">what is a subnet?</a></li>
    <li><strong>Firewall between VLANs.</strong> Allow UDP 47808 only between the hosts
    that need it: head-end, supervisory controllers, BBMDs.</li>
    <li><strong>Never put BACnet IP on the internet.</strong> Search engines that index
    exposed devices find thousands of BACnet controllers answering from public addresses.
    Remote access goes through a VPN you can turn off per user.</li>
    <li><strong>Watch foreign-device registration.</strong> A BBMD that accepts foreign
    devices from anywhere lets a remote host join the network. Restrict it to known
    addresses where the BBMD allows it.</li>
    <li><strong>Lock down the head-end and supervisory controllers.</strong> Their web and
    workstation logins are the real front door: change default passwords and keep them
    patched.</li>
  </ul>
""",
    related=[
        ("guides/what-port-does-bacnet-use", "What port does BACnet IP use?"),
        ("guides/is-it-safe-to-write-to-bacnet", "Is it safe to write to a BACnet point?"),
        ("guides/subnets", "Why am I on the wrong network even though I'm plugged into the switch?"),
        ("guides/what-is-bacnet", "What is BACnet?"),
    ],
))

GUIDES.append(dict(
    slug="guides/bacnet-pics-explained",
    title="How to read a BACnet PICS | Easy BACnet",
    question="What is a BACnet PICS, and how do I read one?",
    description="A PICS says which BACnet services, objects and network options a device supports. How to read profiles and BIBBs, and what to check before you buy or integrate.",
    answer_html="""<p>A <strong>PICS</strong> (Protocol Implementation Conformance
    Statement) is the manufacturer's declaration of what BACnet a device supports: its device
    profile (B-BC, B-AAC, B-ASC and so on), the BIBBs or building blocks it implements, the
    object types it has and which properties are writable, its data links and baud rates,
    whether it supports segmentation, and whether it can act as a router or BBMD. It tells you
    whether a device <em>can</em> integrate the way you want. It is not a
    <a href="find-bacnet-points-list-for-your-equipment.html">points list</a>: it rarely
    names a single point.</p>""",
    body_html="""
  <h2>Where to find one</h2>
  <p>Search the manufacturer's site for the product name plus "PICS". For products that have
  been tested by the BACnet Testing Laboratories (BTL), the BACnet International product
  catalog lists the PICS alongside the listing, and a BTL listing means the claims were
  tested rather than just written down. The format comes from Annex A of the BACnet standard,
  so most PICS read the same whoever wrote them.</p>

  <h2>The sections, and what to look for</h2>
  <table>
    <tr><th>Section</th><th>What it tells you</th></tr>
    <tr><td>Product and revision</td><td>Model, firmware, and the BACnet protocol revision it claims. Match it to the firmware actually installed.</td></tr>
    <tr><td>Standardized device profile</td><td>The class of device: B-BC, B-AAC, B-ASC, B-SA, B-SS, B-OWS and others.</td></tr>
    <tr><td>BIBBs supported</td><td>The real detail: which services it handles, as client (A) or server (B).</td></tr>
    <tr><td>Object types</td><td>Which object types it has, whether it can create or delete them, and which properties are writable or optional.</td></tr>
    <tr><td>Data link layers</td><td>BACnet IP, MS/TP (with the baud rates it supports), BACnet/SC, Ethernet and so on.</td></tr>
    <tr><td>Segmentation</td><td>Whether it can send or receive segmented messages, and the window size.</td></tr>
    <tr><td>Networking options</td><td>Router, BBMD, foreign device registration.</td></tr>
    <tr><td>Character sets</td><td>Usually UTF-8 or ANSI X3.4. Matters for point names in other languages.</td></tr>
  </table>

  <h2>Device profiles in one line each</h2>
  <ul>
    <li><strong>B-BC</strong> (Building Controller): supervisory or plant controller;
    scheduling, alarming, trending, usually routing.</li>
    <li><strong>B-AAC</strong> (Advanced Application Controller): a programmable field
    controller that can also handle alarms and schedules.</li>
    <li><strong>B-ASC</strong> (Application Specific Controller): built for one job, such as
    a VAV box or a unit controller; mostly shares data.</li>
    <li><strong>B-SA / B-SS</strong> (Smart Actuator / Smart Sensor): the smallest devices,
    a few points each.</li>
    <li><strong>B-OWS</strong> (Operator Workstation): the front end.</li>
  </ul>
  <p>A profile sets the minimum. A B-ASC can support far more than B-ASC requires, so read the
  BIBB list rather than stopping at the profile box.</p>

  <h2>Reading BIBBs</h2>
  <p>A BIBB name has three parts: the area, the service, and A or B. <code>DS-RP-B</code> is
  Data Sharing, ReadProperty, server side: the device answers reads. <code>DS-RP-A</code>
  would mean it can read other devices. The ones that come up most:</p>
  <table>
    <tr><th>BIBB</th><th>Means the device can&hellip;</th></tr>
    <tr><td>DS-RP-B / DS-WP-B</td><td>answer reads / accept writes</td></tr>
    <tr><td>DS-RPM-B / DS-WPM-B</td><td>answer ReadPropertyMultiple / WritePropertyMultiple, which head-ends use to poll efficiently</td></tr>
    <tr><td>DS-COV-B</td><td>accept <a href="bacnet-cov-vs-polling.html">COV subscriptions</a></td></tr>
    <tr><td>DM-DDB-B</td><td>answer Who-Is with I-Am (<a href="who-is-i-am-explained.html">discovery</a>)</td></tr>
    <tr><td>DM-DOB-B</td><td>answer Who-Has (find an object by name or ID)</td></tr>
    <tr><td>DM-DCC-B / DM-RD-B</td><td>accept DeviceCommunicationControl / ReinitializeDevice</td></tr>
    <tr><td>DM-TS-B / DM-UTC-B</td><td>accept time synchronization (local / UTC)</td></tr>
    <tr><td>AE-N-I-B</td><td>generate alarm and event notifications</td></tr>
    <tr><td>SCHED-I-B / T-VMT-I-B</td><td>hold its own schedules / trend logs</td></tr>
  </table>

  <h2>Questions a PICS answers before you commit</h2>
  <ul>
    <li><strong>Will the head-end be able to use COV?</strong> Look for DS-COV-B.</li>
    <li><strong>Can it be commanded the way the sequence needs?</strong> Check DS-WP-B and
    whether Present_Value on its Value objects is writable, and whether they have a priority
    array.</li>
    <li><strong>Will it work on this trunk?</strong> Check the MS/TP baud rates against the
    trunk you're putting it on.</li>
    <li><strong>Will big reads work?</strong> No segmentation means a head-end has to read
    long lists a piece at a time.</li>
    <li><strong>Does it route?</strong> If you need its MS/TP devices visible on BACnet IP,
    the networking section has to say router.</li>
  </ul>
  <p>For the points themselves, use the manufacturer's integration guide, the free
  <a href="../bacnet-points-lists/index.html">points list library</a>, or scan the device: a
  scan reads its actual object list. See
  <a href="how-to-find-your-bacnet-points-list.html">how to find your BACnet IP points
  list</a>.</p>
""",
    related=[
        ("guides/find-bacnet-points-list-for-your-equipment", "How do I find the BACnet points list for my equipment?"),
        ("guides/bacnet-cov-vs-polling", "What is BACnet COV, and when is it better than polling?"),
        ("guides/bacnet-object-types-explained", "BACnet object types explained"),
        ("bacnet-points-lists/index", "Free BACnet points lists by manufacturer"),
    ],
))

# Homepage grouping. Slugs are relative to guides/. Order within a group is the
# order a reader would want them; a guide missing from every group lands in "More".
GUIDE_GROUPS = [
    ("Start here", [
        "what-is-bacnet",
        "bacnet-glossary",
        "what-is-a-bacnet-points-list",
        "bacnet-scanner-app-android",
        "bacnet-vs-modbus",
    ]),
    ("Reading and exporting", [
        "how-to-use-easy-bacnet",
        "export-bacnet-points-to-csv",
        "read-bacnet-values-from-phone",
        "how-to-find-your-bacnet-points-list",
        "find-bacnet-points-list-for-your-equipment",
        "bacnet-trend-logs-and-schedules",
        "vendor-asking-for-bacnet-information",
        "test-bacnet-device-without-bms",
    ]),
    ("When a scan finds nothing", [
        "cant-find-what-im-looking-for",
        "why-cant-i-find-my-bacnet-devices",
        "subnets",
        "is-my-bacnet-device-online-ping-test",
        "bacnet-device-shows-offline",
        "duplicate-bacnet-device-id",
        "does-easy-bacnet-support-mstp-rs485",
        "usb-rs485-adapter-for-bacnet-mstp",
        "bacnet-mstp-troubleshooting",
        "who-to-call-it-hvac-or-controls",
    ]),
    ("Writing and overrides", [
        "is-it-safe-to-write-to-bacnet",
        "how-to-write-to-a-bacnet-point",
        "bacnet-priority-and-stuck-overrides",
        "bacnet-value-does-not-change-when-written",
        "bacnet-write-access-denied",
    ]),
    ("Custom remotes, control panels and the emulator", [
        "how-to-build-a-custom-remote",
        "how-to-build-a-control-panel",
        "bacnet-device-emulator-check-writes",
        "troubleshoot-bacnet-with-remotes-and-emulator",
    ]),
    ("BACnet reference", [
        "bacnet-object-types-explained",
        "bacnet-device-id-explained",
        "bacnet-engineering-units-explained",
        "who-is-i-am-explained",
        "what-port-does-bacnet-use",
        "bacnet-mstp-vs-bacnet-ip",
        "bacnet-network-numbers-and-routers",
        "bacnet-cov-vs-polling",
        "bacnet-pics-explained",
        "what-is-bacnet-sc",
    ]),
]

# ---------------------------------------------------------------------------
# Free interactive tools (link magnets; generated, schema-marked)
# ---------------------------------------------------------------------------

TOOLS = []

TOOL_CSS_EXTRA = """
  .tool { background:var(--box); border:1px solid var(--line); border-radius:14px;
          padding:1.3rem 1.4rem; margin:1.75rem 0; }
  .tool label { display:block; font-family:"IBM Plex Mono",ui-monospace,monospace;
                font-size:.72rem; text-transform:uppercase; letter-spacing:.12em;
                color:var(--accent); margin:.9rem 0 .3rem; }
  .tool input, .tool select { width:100%; padding:.6rem .7rem; font-size:1rem;
                font-family:"IBM Plex Mono",ui-monospace,monospace; color:var(--fg);
                background:var(--code); border:1px solid var(--line); border-radius:8px; }
  .tool .row { display:flex; gap:1rem; flex-wrap:wrap; }
  .tool .row > div { flex:1 1 160px; }
  .tool button { margin-top:1.1rem; padding:.6rem 1.2rem; font-family:"Archivo",sans-serif;
                font-weight:700; text-transform:uppercase; letter-spacing:.03em; font-size:.85rem;
                color:var(--ink); background:var(--accent); border:none; border-radius:8px;
                cursor:pointer; }
  .tool table { margin:1.3rem 0 0; }
  .tool .out-note { color:var(--muted); font-size:.85rem; margin-top:.8rem; }
  .tool hr { border:none; border-top:1px solid var(--line); margin:1.8rem 0; }
"""


def tool_page(slug, title, question, description, intro_html, tool_html, related, updated=None):
    """A standalone interactive tool page, rendered with .replace() so JavaScript in
    tool_html is safe. Carries SoftwareApplication + BreadcrumbList JSON-LD."""
    rel = ""
    if related:
        items = "\n".join(
            '      <li><a href="%s.html">%s</a></li>' % (r[0], r[1]) for r in related
        )
        rel = ('\n  <nav class="more">\n    <h2>Related</h2>\n    <ul>\n' + items +
               '\n    </ul>\n  </nav>')
    jsonld = ('{"@context":"https://schema.org","@graph":['
              '{"@type":"Organization","@id":"' + BASE_URL + '/#org","name":"Easy BACnet",'
              '"url":"' + BASE_URL + '/","logo":"' + BASE_URL + '/logo-512.png"},'
              '{"@type":"SoftwareApplication","name":' + jstr(question) +
              ',"publisher":{"@id":"' + BASE_URL + '/#org"}' +
              ',"applicationCategory":"UtilitiesApplication","operatingSystem":"Any (web browser)"'
              ',"offers":{"@type":"Offer","price":"0","priceCurrency":"USD"}'
              ',"description":' + jstr(description) + '},'
              '{"@type":"BreadcrumbList","itemListElement":['
              '{"@type":"ListItem","position":1,"name":"Home","item":"' + BASE_URL + '/index.html"},'
              '{"@type":"ListItem","position":2,"name":' + jstr(question) +
              ',"item":"' + BASE_URL + '/' + slug + '.html"}]}]}')
    return (TOOL_TEMPLATE
            .replace("{{TITLE}}", title)
            .replace("{{DESC}}", description)
            .replace("{{BASE}}", BASE_URL)
            .replace("{{SLUG}}", slug)
            .replace("{{CSS}}", CSS + TOOL_CSS_EXTRA)
            .replace("{{JSONLD}}", jsonld)
            .replace("{{H1}}", question)
            .replace("{{UPDATED}}", human_date(updated) if updated else UPDATED_HUMAN)
            .replace("{{INTRO}}", intro_html)
            .replace("{{TOOL}}", tool_html)
            .replace("{{PLAY_NAV}}", play_url("nav", slug))
            .replace("{{PLAY_FOOTER}}", play_url("footer", slug))
            .replace("{{REL}}", rel))


TOOL_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" type="image/svg+xml" href="icon.svg">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<title>{{TITLE}}</title>
<meta name="description" content="{{DESC}}">
<link rel="canonical" href="{{BASE}}/{{SLUG}}.html">
<meta name="robots" content="index, follow">
<meta name="theme-color" content="#14171a">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Easy BACnet">
<meta property="og:title" content="{{TITLE}}">
<meta property="og:description" content="{{DESC}}">
<meta property="og:url" content="{{BASE}}/{{SLUG}}.html">
<meta property="og:image" content="{{BASE}}/img/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{{TITLE}}">
<meta name="twitter:description" content="{{DESC}}">
<meta name="twitter:image" content="{{BASE}}/img/og-image.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@600;800;900&family=Manrope:wght@400;500;600;700&family=IBM+Plex+Mono:wght@500;600&display=swap" rel="stylesheet">
<style>{{CSS}}</style>
<script type="application/ld+json">
{{JSONLD}}
</script>
</head>
<body>

<header class="site">
  <a href="index.html" style="display:inline-flex;align-items:center;gap:.5rem;text-decoration:none"><img src="icon.svg" alt="" width="26" height="26" style="border-radius:6px"><span>Easy BACnet</span></a>
  <span class="muted">&middot; free BACnet tools</span>
  <a class="navl" href="view.html" style="margin-left:1rem;font-family:'IBM Plex Mono',monospace;font-size:.72rem;letter-spacing:.12em;text-transform:uppercase">Enter a code</a>
  <a class="getapp" href="{{PLAY_NAV}}" rel="noopener">Get the app</a>
</header>

<article>
  <h1>{{H1}}</h1>
  <p class="updated">Free browser tool &middot; nothing is uploaded &middot; updated {{UPDATED}}</p>
  {{INTRO}}
  {{TOOL}}
</article>{{REL}}

<footer>
  <p>Published alongside <a href="index.html">Easy BACnet</a>, a
  <a href="{{PLAY_FOOTER}}" rel="noopener">free Android app</a> that
  scans a building network for BACnet IP devices, reads and commands their points, and
  exports an Excel (.xlsx) report. This tool runs entirely in your browser.</p>
  <p><a href="about.html">About</a> &middot; <a href="terms.html">Terms of use</a> &middot; <a href="privacy.html">Privacy policy</a></p>
</footer>

</body>
</html>
"""

TOOLS.append(dict(
    slug="bacnet-object-id-decoder",
    title="BACnet Object Identifier decoder | Easy BACnet",
    question="BACnet Object Identifier decoder",
    description="Encode or decode a BACnet Object Identifier: object type and instance to the 32-bit number and back. Free browser tool.",
    intro_html="""<p>A BACnet Object Identifier packs an <strong>object type</strong> and
    an <strong>instance number</strong> into a single 32-bit value &mdash; the top 10
    bits are the type, the bottom 22 bits are the instance. This tool goes both ways:
    pick a type and instance to get the encoded number, or paste a raw Object Identifier
    to see what it means. Background: <a href="guides/what-is-a-bacnet-points-list.html">what
    is a BACnet IP points list?</a> and <a href="guides/bacnet-object-types-explained.html">BACnet
    object types explained</a>.</p>""",
    tool_html="""
  <div class="tool">
    <strong style="font-family:'Archivo',sans-serif">Encode &mdash; type + instance to number</strong>
    <div class="row">
      <div><label for="otype">Object type</label><select id="otype"></select></div>
      <div><label for="oinst">Instance (0&ndash;4194303)</label><input id="oinst" value="7" inputmode="numeric"></div>
    </div>
    <button onclick="encId()">Encode</button>
    <table id="eout" style="display:none"><tbody id="ebody"></tbody></table>
    <p class="out-note" id="enote"></p>
    <hr>
    <strong style="font-family:'Archivo',sans-serif">Decode &mdash; number to type + instance</strong>
    <label for="oraw">Object Identifier (decimal or 0x hex)</label>
    <input id="oraw" value="8388615" inputmode="text">
    <button onclick="decId()">Decode</button>
    <table id="dout" style="display:none"><tbody id="dbody"></tbody></table>
    <p class="out-note" id="dnote"></p>
  </div>
<script>
var OT={0:'Analog Input',1:'Analog Output',2:'Analog Value',3:'Binary Input',
4:'Binary Output',5:'Binary Value',6:'Calendar',7:'Command',8:'Device',
9:'Event Enrollment',10:'File',11:'Group',12:'Loop',13:'Multi-state Input',
14:'Multi-state Output',15:'Notification Class',16:'Program',17:'Schedule',
18:'Averaging',19:'Multi-state Value',20:'Trend Log',21:'Life Safety Point',
22:'Life Safety Zone',23:'Accumulator',24:'Pulse Converter',25:'Event Log',
27:'Trend Log Multiple',28:'Load Control',29:'Structured View',30:'Access Door',
36:'Access User',39:'BitString Value',40:'CharacterString Value',
45:'Integer Value',46:'Large Analog Value',49:'Positive Integer Value',
56:'Network Port'};
var MAXI=4194303;
function tname(t){return OT[t]?OT[t]:'Type '+t+' (proprietary or less common)';}
function row(k,v){return '<tr><th>'+k+'</th><td>'+v+'</td></tr>';}
(function(){var s=document.getElementById('otype');var keys=Object.keys(OT).map(Number).sort(function(a,b){return a-b;});
for(var i=0;i<keys.length;i++){var o=document.createElement('option');o.value=keys[i];o.textContent=keys[i]+' — '+OT[keys[i]];if(keys[i]===0){o.selected=true;}s.appendChild(o);}})();
function encId(){
  var t=parseInt(document.getElementById('otype').value,10);
  var inst=parseInt((document.getElementById('oinst').value||'').trim(),10);
  var note=document.getElementById('enote');var out=document.getElementById('eout');
  if(isNaN(inst)||inst<0||inst>MAXI){note.textContent='Instance must be between 0 and 4194303.';out.style.display='none';return;}
  var id=t*4194304+inst;
  document.getElementById('ebody').innerHTML=
    row('Object',tname(t)+', instance '+inst)
    +row('Object Identifier (decimal)',id)
    +row('Object Identifier (hex)','0x'+id.toString(16).toUpperCase())
    +row('How it splits','type '+t+' &laquo; 22  |  instance '+inst);
  out.style.display='';note.textContent='';
}
function decId(){
  var s=(document.getElementById('oraw').value||'').trim().toLowerCase();
  var note=document.getElementById('dnote');var out=document.getElementById('dout');
  var n;
  if(s.indexOf('0x')===0){n=parseInt(s.slice(2),16);}else{n=parseInt(s,10);}
  if(isNaN(n)||n<0||n>4294967295){note.textContent='Enter a number between 0 and 4294967295 (0xFFFFFFFF).';out.style.display='none';return;}
  var t=Math.floor(n/4194304);var inst=n-t*4194304;
  var extra=(t===1023&&inst===MAXI)?' &mdash; this is the &ldquo;uninitialized&rdquo; value':'';
  document.getElementById('dbody').innerHTML=
    row('Object type',t+' &mdash; '+tname(t))
    +row('Instance number',inst+extra)
    +row('Reads as',tname(t)+', instance '+inst);
  out.style.display='';note.textContent='';
}
window.addEventListener('DOMContentLoaded',function(){encId();decId();});
</script>

  <h2>How the number is built</h2>
  <p>An Object Identifier is 4 bytes, 32 bits. The first 10 bits hold the object type
  (0&ndash;1023) and the last 22 bits hold the instance (0&ndash;4,194,303). Shifting the
  type left by 22 bits is the same as multiplying it by 4,194,304, so the whole thing is
  one line of math:</p>
  <p><code>Object Identifier = object type &times; 4,194,304 + instance</code></p>
  <p>To go the other way, divide by 4,194,304. The whole-number part is the type and the
  remainder is the instance.</p>
  <table>
    <thead><tr><th>Object</th><th>Math</th><th>Decimal</th><th>Hex</th></tr></thead>
    <tbody>
      <tr><td>Analog Input 1</td><td>0 &times; 4,194,304 + 1</td><td>1</td><td>0x00000001</td></tr>
      <tr><td>Analog Value 7</td><td>2 &times; 4,194,304 + 7</td><td>8,388,615</td><td>0x00800007</td></tr>
      <tr><td>Binary Output 3</td><td>4 &times; 4,194,304 + 3</td><td>16,777,219</td><td>0x01000003</td></tr>
      <tr><td>Device 1234</td><td>8 &times; 4,194,304 + 1,234</td><td>33,555,666</td><td>0x020004D2</td></tr>
    </tbody>
  </table>
  <p>In hex the split is easy to read by eye: the type sits in the top bits, so every
  Analog Value starts 0x008&hellip;, every Binary Output 0x010&hellip; and every Device
  0x020&hellip;.</p>

  <h2>Where you run into the raw number</h2>
  <ul>
    <li><strong>Wireshark and packet captures.</strong> ReadProperty requests carry the
    Object Identifier as those 4 bytes, so the hex in the packet bytes pane decodes here.</li>
    <li><strong>Gateway and driver configs.</strong> Some gateways, OPC servers and
    integration tools store a point as one 32-bit number instead of a type and an
    instance.</li>
    <li><strong>Logs and error messages.</strong> A controller or BMS log that says
    &ldquo;object 33555666 unknown&rdquo; is talking about Device 1234.</li>
  </ul>

  <h2>Limits worth knowing</h2>
  <ul>
    <li>Types 0&ndash;127 are reserved for the standard. Types 128&ndash;1023 are left
    for vendors, which is why a decoded type can come back as a number this tool has no
    name for.</li>
    <li>The highest instance, 4,194,303, is the &ldquo;wildcard&rdquo; or uninitialized
    value. That is why a real Device ID tops out at 4,194,302. See
    <a href="guides/bacnet-device-id-explained.html">what a BACnet Device ID is</a>.</li>
    <li>Instance numbers only have to be unique per object type inside one device. AI 1
    and AV 1 on the same controller are different objects with different Object
    Identifiers.</li>
  </ul>
  <p>For the instance numbers a specific unit uses, look it up in the
  <a href="bacnet-points-lists/index.html">BACnet points list library</a> or run a
  <a href="bacnet-instance-calculators/index.html">brand instance calculator</a>. To look up
  any other BACnet enum value, such as a property ID or engineering unit, use the
  <a href="bacnet-reference/index.html">BACnet number lookup</a>.</p>
""",
    updated="2026-11-10",
    related=[
        ("guides/bacnet-object-types-explained", "BACnet object types explained"),
        ("guides/what-is-a-bacnet-points-list", "What is a BACnet IP points list?"),
        ("guides/bacnet-device-id-explained", "What is a BACnet Device ID?"),
        ("guides/bacnet-scanner-app-android", "Is there a BACnet IP scanner app for Android?"),
    ],
))


# ---------------------------------------------------------------------------
# BACnet Vendor ID lookup (data: vendor_ids.json, refreshed by update_vendor_ids.py)
# ---------------------------------------------------------------------------

def _vendor_tool():
    data = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor_ids.json"), encoding="utf-8"))
    vs = data["vendors"]
    retrieved = human_date(data["retrieved"])
    rows = "\n".join(
        '<tr><td>%d</td><td>%s</td><td>%s</td></tr>'
        % (v["id"], html_module.escape(v["name"]), html_module.escape(v["country"]))
        for v in vs)
    top = max(v["id"] for v in vs)
    n = "{:,}".format(len(vs))
    intro = """<p>Every BACnet device reports a <strong>Vendor ID</strong>: a number
    assigned by ASHRAE that says who made it. It travels in the device's <em>I-Am</em>
    reply and sits in the Device object's <code>Vendor_Identifier</code> property
    (property 120), next to the text <code>Vendor_Name</code> (property 121). Type a
    number or a company name below to look it up. This list has <strong>%(n)s assigned
    IDs</strong> (0 to %(top)d), copied from the official
    <a href="https://bacnet.org/assigned-vendor-ids/" rel="noopener">BACnet International
    register</a> on %(date)s.</p>""" % {"n": n, "top": top, "date": retrieved}
    tool = """
  <style>
    .vwrap { max-height:70vh; overflow:auto; margin-top:1.1rem; border:1px solid var(--line); border-radius:10px; }
    .vwrap table { display:table; margin:0; }
    .vwrap thead th { position:sticky; top:0; background:var(--box); z-index:1; }
    .vwrap td:first-child, .vwrap th:first-child { font-family:"IBM Plex Mono",ui-monospace,monospace; width:5.5rem; }
    .vhit { margin-top:1rem; font-size:1.05rem; }
    .vhit strong { color:var(--accent); }
  </style>
  <div class="tool">
    <label for="vq">Vendor ID or company name</label>
    <input id="vq" type="search" placeholder="e.g. 5, 260, Trane, Delta&hellip;" autocomplete="off" inputmode="search">
    <p class="vhit" id="vhit" aria-live="polite"></p>
    <p class="out-note" id="vcount">%(n)s vendors</p>
    <div class="vwrap"><table id="vtab"><thead><tr><th scope="col">ID</th><th scope="col">Organization</th><th scope="col">Country</th></tr></thead>
<tbody>
%(rows)s
</tbody></table></div>
    <p class="out-note">Organization names are as registered with ASHRAE. Many companies have since been bought or
    renamed, so the name here can be older than the badge on the controller. Source:
    <a href="https://bacnet.org/assigned-vendor-ids/" rel="noopener">bacnet.org/assigned-vendor-ids</a>, retrieved %(date)s.</p>
  </div>
<script>
(function(){
  var q=document.getElementById('vq'),hit=document.getElementById('vhit'),cnt=document.getElementById('vcount');
  var trs=[].slice.call(document.querySelectorAll('#vtab tbody tr'));
  var data=trs.map(function(tr){var c=tr.children;return {tr:tr,id:c[0].textContent,txt:(c[0].textContent+' '+c[1].textContent+' '+c[2].textContent).toLowerCase(),name:c[1].textContent,country:c[2].textContent};});
  var total=data.length,maxId=%(top)d;
  function esc(s){return s.replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
  function run(){
    var s=(q.value||'').trim().toLowerCase(),shown=0,exact=null,isNum=/^[0-9]+$/.test(s);
    for(var i=0;i<data.length;i++){var d=data[i],ok;
      if(!s){ok=true;}else if(isNum){ok=d.id===String(parseInt(s,10));}else{ok=d.txt.indexOf(s)>=0;}
      d.tr.style.display=ok?'':'none';if(ok){shown++;if(isNum)exact=d;}}
    document.getElementById('vtab').classList.toggle('mt-filtering',!!s);
    cnt.textContent=s?(shown+' of '+total+' shown'):(total+' vendors');
    if(isNum){var v=parseInt(s,10);
      if(exact){hit.innerHTML='Vendor ID <strong>'+v+'</strong> = <strong>'+esc(exact.name)+'</strong>'+(exact.country?' ('+esc(exact.country)+')':'');}
      else if(v>65535){hit.textContent='Vendor IDs are 16-bit numbers (0 to 65535), so '+v+' is not a valid Vendor ID.';}
      else if(v>maxId){hit.textContent='Vendor ID '+v+' is higher than any ID on this copy of the list. It may have been assigned since; check bacnet.org.';}
      else{hit.textContent='Vendor ID '+v+' is not on the published list (it may be withdrawn or unassigned).';}
    }else{hit.textContent='';}
    try{history.replaceState(null,'',s?('#'+encodeURIComponent(q.value.trim())):location.pathname);}catch(e){}
  }
  q.addEventListener('input',run);
  if(location.hash.length>1){try{q.value=decodeURIComponent(location.hash.slice(1));}catch(e){}run();}
})();
</script>

  <h2>Where you will see a Vendor ID</h2>
  <ul>
    <li><strong>In discovery.</strong> Every <a href="guides/who-is-i-am-explained.html">I-Am</a>
    reply carries the Vendor ID, so a scan can tell you who made each device before reading anything else.</li>
    <li><strong>In the Device object.</strong> <code>Vendor_Identifier</code> (property 120) holds the number and
    <code>Vendor_Name</code> (property 121) holds the text the manufacturer chose. Easy BACnet's Browser Mode shows the
    Vendor_Name each device reports, and its raw read tool can read property 120 directly.</li>
    <li><strong>In EDE files and points lists.</strong> Engineering Data Exchange (EDE) exports include the vendor
    name and number so a head-end knows whose device the list describes.</li>
  </ul>

  <h2>Why the Vendor ID matters</h2>
  <p>BACnet lets each manufacturer add its own <strong>proprietary</strong> object types (numbers 128 to 1023),
  properties (512 and up) and enumeration values. Those numbers mean nothing on their own: proprietary
  property 5000 on a Trane controller and property 5000 on a Siemens controller are unrelated. The Vendor ID is
  the key that tells a tool whose definitions to use, which is why a head-end driver for one brand cannot make
  sense of another brand's proprietary objects. If a scan shows an object type such as &ldquo;Type 130&rdquo;, the
  Vendor ID tells you whose documentation to look in. See <a href="guides/bacnet-object-types-explained.html">BACnet
  object types explained</a>.</p>

  <h2>Field notes</h2>
  <ul>
    <li><strong>A gateway reports its own Vendor ID.</strong> A rooftop unit behind a protocol gateway shows the
    gateway maker's number, not the rooftop unit maker's. The same goes for a router or a supervisory controller
    re-serving points from other devices.</li>
    <li><strong>Some companies hold several IDs.</strong> Siemens Schweiz, for example, holds 7, 9 and 22, often from
    separate product lines or companies they bought.</li>
    <li><strong>The name can be out of date.</strong> The register keeps the name used when the ID was assigned.
    TAC (11) is now part of Schneider Electric, and many smaller names on the list have been bought since.</li>
    <li><strong>Open-source and test stacks have IDs too.</strong> Software built on an open-source stack often keeps
    that stack's Vendor ID, so a device reporting a software vendor is not necessarily a fake.</li>
    <li><strong>A Vendor ID is not a Device ID.</strong> The Vendor ID is the same for every device a company makes;
    the <a href="guides/bacnet-device-id-explained.html">Device ID (instance)</a> must be unique on your network.</li>
  </ul>

  <h2>How a manufacturer gets a Vendor ID</h2>
  <p>Vendor IDs are assigned by ASHRAE and published by BACnet International. A company building a BACnet product
  requests one through <a href="https://bacnet.org/assigned-vendor-ids/" rel="noopener">bacnet.org</a>;
  each number is given out once and the list only grows.</p>
""" % {"n": n, "rows": rows, "date": retrieved, "top": top}
    return dict(
        slug="bacnet-vendor-id-lookup",
        updated=data["retrieved"],
        title="BACnet Vendor ID lookup: all %s IDs | Easy BACnet" % n,
        question="BACnet Vendor ID lookup",
        description=("Look up any BACnet Vendor ID: the full ASHRAE list of %s manufacturer IDs with "
                     "organization and country. Search by number or name." % n),
        intro_html=intro,
        tool_html=tool,
        related=[
            ("guides/who-is-i-am-explained", "What are BACnet Who-Is and I-Am?"),
            ("guides/bacnet-device-id-explained", "What is a BACnet Device ID?"),
            ("guides/bacnet-object-types-explained", "BACnet object types explained"),
            ("bacnet-object-id-decoder", "BACnet Object Identifier decoder"),
        ],
    )


TOOLS.append(_vendor_tool())


HOME = dict(
    title='Easy BACnet: Free BACnet Points Lists and BACnet IP Scanner',
    description='Free BACnet IP scanner for Android: find devices, read and write points, build remotes and panels, and emulate a BACnet device.',
    og_description='Free Android app to scan for BACnet IP devices, read and command points, build custom remotes, emulate a device to see what the BMS writes, and export to Excel.',
    body_html="""
<div class="top">
  <div class="wrap">
    <a class="brand" href="index.html"><img src="icon.svg" alt=""><b>Easy BACnet</b></a>
    <span class="tag">BACnet IP Controls made Easy</span>
    <a class="navl" href="bacnet-points-lists/index.html" style="margin-left:1.2rem;font-family:'IBM Plex Mono',monospace;font-size:.72rem;letter-spacing:.14em;text-transform:uppercase">Points lists</a>
    <a class="navl" href="view.html" style="margin-left:1.2rem;font-family:'IBM Plex Mono',monospace;font-size:.72rem;letter-spacing:.14em;text-transform:uppercase">Enter a code</a>
    {{SWITCHER}}<a class="getapp" href="{{PLAY_NAV}}" rel="noopener">Get the app</a>
  </div>
</div>

<section class="hero">
  <div class="wrap">
    <div class="copy">
      <p class="eyebrow">BACnet IP scanner &middot; Explorer &middot; Android</p>
      <h1>Scan, explore and <span>control</span> BACnet IP from your phone</h1>
      <p class="lede">Easy BACnet finds the BACnet IP devices on a network, opens every
      point on them, and writes and releases values at the priority you pick. It also
      builds remotes and control panels for the equipment you look after, and can stand in
      as a BACnet device so you can see exactly what the BMS is sending.</p>
      <p class="sub"><a href="bacnet-points-lists/index.html"><b>Browse the free BACnet points lists</b></a>
      for 1,600+ HVAC controllers and gateways, with object IDs and a CSV or EDE download for each.</p>
      <p class="sub">No account needed. Scan data stays on your phone unless you choose to
      share it with a code. Shared scans are encrypted, deleted after 7 days, and we can't read them. <b>Easy.</b></p>
      <p class="cta"><a class="btn" href="{{PLAY_HERO}}" rel="noopener">Download the app</a>
      <a class="btn alt" href="view.html">View a shared scan</a>
      <span>Free &middot; Android</span></p>
      <form class="heroCode" action="view.html" onsubmit="event.preventDefault();var v=this.c.value.trim();location.href='view.html'+(v?'#'+encodeURIComponent(v):'')">
        <label for="heroc">Got a code from someone? See their scan results:</label>
        <div><input id="heroc" name="c" maxlength="11" placeholder="K7QM-4XPR" autocomplete="off" spellcheck="false" autocapitalize="characters"><button type="submit">View</button></div>
      </form>
    </div>
    <div class="art">
      <div class="phone"><img src="img/scan.png" alt="A finished scan in Easy BACnet" width="480" height="1068" fetchpriority="high"></div>
    </div>
  </div>
</section>

<section class="features">
  <div class="wrap">
    <h2>What&rsquo;s in the app</h2>
    <div class="grid">
      <div class="cell"><div class="n">01 / SCANNER &amp; EXPLORER</div>
        <h3>See what is on the network</h3>
        <p>A Who-Is scan lists every device that answers, including MS/TP devices behind
        a BACnet router. Open any device to browse its objects with live values, units,
        status flags and the priority array. Add devices by IP or through a BBMD when they
        sit on another subnet.</p></div>
      <div class="cell"><div class="n">02 / WRITE &amp; RELEASE</div>
        <h3>Command a point, then hand it back</h3>
        <p>Check the priority array to see who is in control, write at the priority you
        choose, and release it to automatic when you are done. Write mode is off by default
        and turns itself off every time the app starts.
        <a href="guides/how-to-write-to-a-bacnet-point.html">Writing safely</a></p></div>
      <div class="cell"><div class="n">03 / CUSTOM REMOTES</div>
        <h3>A remote for one unit</h3>
        <p>Lay out the setpoints, switches, readouts and status lights you actually use on
        a rooftop unit, AHU or chiller, and run it from one screen instead of digging
        through the point list every visit.
        <a href="guides/how-to-build-a-custom-remote.html">Build a remote</a></p></div>
      <div class="cell"><div class="n">04 / CONTROL PANELS</div>
        <h3>One screen for up to 32 devices</h3>
        <p>Put points from several controllers on the same panel: every VAV on a floor,
        a row of heat pumps, or a central plant. Panels can be exported and shared with
        the rest of the crew.
        <a href="guides/how-to-build-a-control-panel.html">Build a panel</a></p></div>
      <div class="cell"><div class="n">05 / DEVICE EMULATOR</div>
        <h3>Turn the phone into a BACnet device</h3>
        <p>Answer on the network with any Device ID and log every write the BMS sends:
        point, value, priority and sender. Use it to prove whether a supervisor is really
        commanding a unit, or to check graphics before the equipment is on site.
        <a href="guides/bacnet-device-emulator-check-writes.html">How it works</a></p></div>
      <div class="cell"><div class="n">06 / EXPORT</div>
        <h3>Take the points list with you</h3>
        <p>Export every device and point to an Excel (.xlsx) spreadsheet: Device ID,
        IP, object type and instance, name, value, units and status. Handy on a site
        with no documentation, or for the next integrator.
        <a href="guides/export-bacnet-points-to-csv.html">Exporting</a></p></div>
    </div>
    <p class="note">BACnet IP, plus MS/TP: through a BACnet router, or directly with a
    USB RS-485 adapter plugged into the phone.
    <a href="guides/usb-rs485-adapter-for-bacnet-mstp.html">More on MS/TP</a></p>
  </div>
</section>

<section class="shots">
  <div class="wrap">
    <div class="shotrow">
      <figure><img src="img/points.png" alt="A device's points" width="480" height="1068" loading="lazy"><figcaption>Browse each device and its points</figcaption></figure>
      <figure><img src="img/write.png" alt="Writing a value at a chosen priority" width="480" height="1068" loading="lazy"><figcaption>Command a point at the priority you choose</figcaption></figure>
      <figure><img src="img/remote-use.png" alt="A custom remote for one unit" width="480" height="1068" loading="lazy"><figcaption>Run a unit from your own remote</figcaption></figure>
      <figure><img src="img/emu-writes.png" alt="The Device Emulator's log of writes received from a supervisor" width="480" height="1069" loading="lazy"><figcaption>See every write the BMS sends</figcaption></figure>
    </div>
  </div>
</section>

<section class="band">
  <div class="wrap">
    <h2>Using the app</h2>
    <ul class="linklist">
      <li><a href="guides/how-to-use-easy-bacnet.html">How do I get a BACnet IP points list off a building?</a></li>
      <li><a href="guides/how-to-write-to-a-bacnet-point.html">How do I write to a BACnet point, and release it afterwards?</a></li>
      <li><a href="guides/how-to-build-a-custom-remote.html">How do I build a custom remote for a device?</a></li>
      <li><a href="guides/how-to-build-a-control-panel.html">How do I build a control panel for several devices?</a></li>
      <li><a href="guides/bacnet-device-emulator-check-writes.html">How do I check whether the BMS is really writing to a device?</a></li>
      <li><a href="guides/troubleshoot-bacnet-with-remotes-and-emulator.html">How do remotes and the emulator help me troubleshoot?</a></li>
      <li><a href="guides/export-bacnet-points-to-csv.html">How do I export a BACnet IP points list to Excel?</a></li>
      <li><a href="guides/cant-find-what-im-looking-for.html">The app can&rsquo;t find what I&rsquo;m looking for &mdash; what do I do?</a></li>
    </ul>
  </div>
</section>

<section class="band">
  <div class="wrap">
    <h2>BACnet points lists by manufacturer</h2>
    <p>A free library of manufacturer BACnet points lists &mdash; object types, instance numbers, names, units and
    read/write access for chillers, rooftops, VRF gateways, drives, valves and more, with CSV and EDE downloads.</p>
    <ul class="linklist">
      <li><a href="bacnet-points-lists/index.html">Browse BACnet points lists by manufacturer</a><span class="muted">Pick a manufacturer, then a model, and get its full BACnet object table.</span></li>
    </ul>
    <h3 class="grp">Popular lists</h3>
    <ul class="linklist">
      <li><a href="bacnet-points-lists/trane/symbio-700-precedent-axiom.html">Trane Symbio 700 (Precedent / Axiom) BACnet points list</a></li>
      <li><a href="bacnet-points-lists/daikin-applied/microtech-iii-rooftop-self-contained.html">Daikin Applied MicroTech III rooftop BACnet points list</a></li>
      <li><a href="bacnet-points-lists/carrier/rtu-open-v5.html">Carrier RTU Open v5 BACnet points list</a></li>
      <li><a href="bacnet-points-lists/belimo/energy-valve-v4.html">Belimo Energy Valve V4 BACnet points list</a></li>
      <li><a href="bacnet-points-lists/danfoss/vlt-hvac-drive-fc-102-mca-125.html">Danfoss VLT HVAC Drive FC 102 BACnet points list</a></li>
      <li><a href="bacnet-points-lists/abb/ach580.html">ABB ACH580 BACnet points list</a></li>
      <li><a href="bacnet-points-lists/mitsubishi-electric/bac-hd150.html">Mitsubishi Electric BAC-HD150 BACnet points list</a></li>
      <li><a href="bacnet-points-lists/lochinvar/crest.html">Lochinvar Crest boiler BACnet points list</a></li>
    </ul>
    <h3 class="grp">By equipment type</h3>
    <p><a href="bacnet-points-lists/equipment/chillers/index.html">Chillers</a> &middot;
    <a href="bacnet-points-lists/equipment/rooftop-ahu-doas/index.html">Rooftop units, AHUs &amp; DOAS</a> &middot;
    <a href="bacnet-points-lists/equipment/vrf-split-ac/index.html">VRF &amp; split AC</a> &middot;
    <a href="bacnet-points-lists/equipment/heat-pumps/index.html">Heat pumps</a> &middot;
    <a href="bacnet-points-lists/equipment/boilers/index.html">Boilers</a> &middot;
    <a href="bacnet-points-lists/equipment/humidifiers/index.html">Humidifiers</a> &middot;
    <a href="bacnet-points-lists/equipment/dehumidifiers/index.html">Dehumidifiers</a> &middot;
    <a href="bacnet-points-lists/equipment/cooling-towers/index.html">Cooling towers</a> &middot;
    <a href="bacnet-points-lists/equipment/drives-pumps/index.html">VFDs &amp; pumps</a> &middot;
    <a href="bacnet-points-lists/equipment/valves-actuators/index.html">Valves &amp; actuators</a> &middot;
    <a href="bacnet-points-lists/equipment/terminal-units/index.html">VAV &amp; fan coils</a> &middot;
    <a href="bacnet-points-lists/equipment/sensors-thermostats/index.html">Sensors &amp; meters</a></p>
  </div>
</section>

<section class="band">
  <div class="wrap">
    <h2>Free tools</h2>
    <p>Quick browser calculators &mdash; nothing is uploaded.</p>
    <ul class="linklist">
{{TOOLS}}
    </ul>
  </div>
</section>

<section class="band" id="guides">
  <div class="wrap">
    <h2>Guides</h2>
{{GUIDES}}
  </div>
</section>

<footer>
  <div class="wrap">
    <p><a href="{{PLAY_FOOTER}}" rel="noopener">Easy BACnet on Google Play</a> &middot;
    <a href="about.html">About</a> &middot; <a href="support.html">Support</a> &middot;
    <a href="terms.html">Terms of use</a> &middot; <a href="privacy.html">Privacy policy</a> &middot;
    Contact: <a href="mailto:support@easybacnet.com">support@easybacnet.com</a></p>
  </div>
</footer>

""",
)

INDEX = """<!doctype html>
<html lang="{{LANG}}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" type="image/svg+xml" href="icon.svg">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<title>{{TITLE}}</title>
<meta name="description" content="{{DESC}}">
<link rel="canonical" href="{{BASE}}/index.html">
<meta name="robots" content="index, follow">
<meta name="google-site-verification" content="5mp_Qm6jQXeHC7IbyiRUwPt3te2kFjKv67pCaqqLAhQ">
<meta name="google-site-verification" content="rbS8niGRuwenITXwh4zN0Ak8BX8jyhI73wGn0c0yW-k">
<meta name="theme-color" content="#14171a">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Easy BACnet">
<meta property="og:title" content="{{TITLE}}">
<meta property="og:description" content="{{OGDESC}}">
<meta property="og:url" content="{{BASE}}/index.html">
<meta property="og:image" content="{{BASE}}/img/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{{TITLE}}">
<meta name="twitter:description" content="{{OGDESC}}">
<meta name="twitter:image" content="{{BASE}}/img/og-image.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@600;800;900&family=Manrope:wght@400;500;600;700&family=IBM+Plex+Mono:wght@500;600&display=swap" rel="stylesheet">
<style>
:root{
  --bg:#14171a; --panel:#1d2227; --panel2:#191e22; --line:#2f363d;
  --fg:#f3f5f6; --mut:#9aa4ad; --accent:#ff9a1f; --ink:#0d0f11;
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{overflow-wrap:break-word;
  margin:0; background:var(--bg); color:var(--fg);
  font-family:"Manrope",system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
  font-size:17px; line-height:1.65; -webkit-font-smoothing:antialiased;
}
.wrap{max-width:1080px; margin:0 auto; padding:0 16px}
a{color:var(--accent); text-decoration:none}
a:hover{text-decoration:underline}
.eyebrow{
  font-family:"IBM Plex Mono",ui-monospace,monospace; font-weight:600;
  font-size:.74rem; letter-spacing:.22em; text-transform:uppercase;
  color:var(--accent); margin:0 0 1rem;
}
h1,h2,h3{font-family:"Archivo",sans-serif; letter-spacing:-.01em; line-height:1.05}
h1{font-weight:900; text-transform:uppercase; font-size:clamp(2.1rem,6vw,4rem); margin:0 0 1.25rem}
h1 span{color:var(--accent)}
h2{font-weight:800; text-transform:uppercase; font-size:clamp(1.4rem,3.2vw,2rem); margin:0 0 1.25rem}
h3{font-weight:800; font-size:1.05rem; margin:0 0 .4rem}
p{margin:0 0 1rem}
strong{color:#fff}

/* top bar */
.top{border-bottom:1px solid var(--line); background:rgba(20,23,26,.85); backdrop-filter:blur(8px); position:sticky; top:0; z-index:10}
.top .wrap{display:flex; align-items:center; gap:.65rem; height:60px}
.brand{display:inline-flex; align-items:center; gap:.6rem; color:var(--fg)!important}
.brand img{width:30px; height:30px; border-radius:8px; display:block}
.brand b{font-family:"Archivo",sans-serif; font-weight:900; text-transform:uppercase; letter-spacing:.02em; font-size:1.05rem}
.top .tag{margin-left:auto; color:var(--mut); font-family:"IBM Plex Mono",monospace; font-size:.72rem; letter-spacing:.14em; text-transform:uppercase}
.top .getapp{margin-left:.9rem; padding:.35rem .75rem; border-radius:8px; background:var(--accent); color:#0d0f11; font-weight:700; font-family:"IBM Plex Mono",monospace; font-size:.72rem; letter-spacing:.1em; text-transform:uppercase; text-decoration:none; white-space:nowrap}
.hero .cta{display:flex; align-items:center; gap:1rem; flex-wrap:wrap; margin-top:1.5rem}
.hero .cta .btn{background:var(--accent); color:#0d0f11; font-weight:800; padding:.8rem 1.3rem; border-radius:12px; text-decoration:none; font-size:1.05rem}
.hero .cta .btn.alt{background:transparent; color:var(--fg); border:1px solid var(--line)}
.hero .cta .btn.alt:hover{border-color:var(--accent)}
.heroCode{margin-top:1.3rem; max-width:26rem}
.heroCode label{display:block; color:var(--mut); font-size:.9rem; margin-bottom:.4rem}
.heroCode div{display:flex; gap:.5rem}
.heroCode input{flex:1; min-width:0; padding:.55rem .7rem; font-family:"IBM Plex Mono",monospace; font-size:1.05rem; letter-spacing:.14em; text-transform:uppercase; color:var(--fg); background:#101418; border:1px solid var(--line); border-radius:10px}
.heroCode button{padding:.55rem 1rem; font-weight:800; color:#0d0f11; background:var(--accent); border:none; border-radius:10px; cursor:pointer}
.hero .cta span{color:var(--mut); font-family:"IBM Plex Mono",monospace; font-size:.75rem; letter-spacing:.12em; text-transform:uppercase}

/* hero */
.hero{padding:clamp(2.5rem,6vw,5rem) 0 clamp(2rem,4vw,3.5rem)}
.hero .wrap{display:grid; grid-template-columns:1.15fr .85fr; gap:clamp(2rem,5vw,4rem); align-items:center}
.hero .lede{font-size:1.12rem; color:#e7ebee; max-width:44ch}
.hero .sub{color:var(--mut); font-size:1rem}
.hero .sub b{color:var(--accent)}
.phone{
  border:2px solid var(--accent); border-radius:34px; padding:10px;
  background:var(--ink); box-shadow:0 30px 70px rgba(0,0,0,.5); max-width:290px; margin:0 auto;
}
.phone img{width:100%; height:auto; display:block; border-radius:24px}

/* feature grid */
.features{padding:clamp(2rem,4vw,3.5rem) 0; border-top:1px solid var(--line)}
.grid{display:grid; grid-template-columns:repeat(3,1fr); gap:1px; background:var(--line); border:1px solid var(--line)}
.cell{background:var(--panel); padding:1.6rem 1.4rem; border-top:3px solid var(--accent)}
.cell .n{font-family:"IBM Plex Mono",monospace; font-weight:600; color:var(--accent); font-size:.78rem; letter-spacing:.12em; margin-bottom:.8rem}
.cell p{color:var(--mut); font-size:.95rem; margin:0}
.features .note{color:var(--mut); font-size:.9rem; margin:1.5rem 0 0}

/* screenshot strip */
.shots{padding:clamp(2rem,4vw,3.5rem) 0; border-top:1px solid var(--line)}
.shotrow{display:grid; grid-template-columns:repeat(4,1fr); gap:1.25rem}
.shotrow figure{margin:0}
.shotrow img{width:100%; height:auto; display:block; border:1px solid var(--line); border-radius:18px; background:var(--ink)}
.shotrow figcaption{color:var(--mut); font-size:.85rem; margin-top:.6rem; text-align:center}

/* link + notes sections */
.band{padding:clamp(2rem,4vw,3.5rem) 0; border-top:1px solid var(--line)}
.linklist{list-style:none; margin:0; padding:0}
.linklist li{border-bottom:1px solid var(--line); padding:.9rem 0}
.linklist li:last-child{border-bottom:none}
.linklist a{font-family:"Archivo",sans-serif; font-weight:600; font-size:1.05rem}
.linklist .muted{display:block; color:var(--mut); font-size:.9rem; margin-top:.15rem}
.band h3.grp{font-family:"IBM Plex Mono",ui-monospace,monospace; font-weight:600; font-size:.78rem;
  letter-spacing:.14em; text-transform:uppercase; color:var(--accent); margin:1.75rem 0 .25rem}
.band h3.grp:first-of-type{margin-top:0}
.notes{list-style:none; margin:0; padding:0; display:grid; gap:1rem}
.notes li{background:var(--panel); border:1px solid var(--line); border-left:3px solid var(--accent); border-radius:10px; padding:1.1rem 1.2rem; color:var(--mut); font-size:.98rem}
.notes strong{color:#fff}

footer{border-top:1px solid var(--line); padding:2rem 0 3rem; color:var(--mut); font-size:.9rem}
footer a{color:var(--mut); text-decoration:underline}

@media (max-width:760px){
  body{font-size:16px}
  .hero .wrap{grid-template-columns:1fr}
  .phone{max-width:230px}
  .grid{grid-template-columns:1fr}
  .shotrow{grid-template-columns:repeat(2,1fr)}
  .top .tag{display:none}
}
@media (max-width:520px){
  .top .navl{display:none}
  .top .getapp{margin-left:auto}
}
.brand b{white-space:nowrap}
</style>
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "Organization",
      "@id": "{{BASE}}/#org",
      "name": "Easy BACnet",
      "url": "{{BASE}}/",
      "logo": "{{BASE}}/logo-512.png",
      "email": "webmaster@easybacnet.com",
      "sameAs": [
        "https://play.google.com/store/apps/details?id=com.easybacnet.app",
        "https://easymodbus.com/"
      ]
    },
    {
      "@type": "WebSite",
      "@id": "{{BASE}}/#site",
      "name": "Easy BACnet",
      "url": "{{BASE}}/",
      "publisher": { "@id": "{{BASE}}/#org" }
    },
    {
      "@type": "SoftwareApplication",
      "name": "Easy BACnet",
      "applicationCategory": "UtilitiesApplication",
      "operatingSystem": "Android 8.0 or later",
      "installUrl": "https://play.google.com/store/apps/details?id=com.easybacnet.app",
      "downloadUrl": "https://play.google.com/store/apps/details?id=com.easybacnet.app",
      "offers": { "@type": "Offer", "price": "0", "priceCurrency": "USD" },
      "publisher": { "@id": "{{BASE}}/#org" },
      "description": "BACnet IP scanner and explorer for Android. Discovers BACnet IP devices, browses and reads their points, writes and releases values by priority, exports a points list to Excel (.xlsx), builds custom remotes for one device and control panels for up to 32 devices, and can act as a BACnet IP device itself (Device Emulator) to log the writes a supervisor sends."
    }
  ]
}
</script>
</head>
<body>
{{BODY}}</body>
</html>
"""


def ping_indexnow(urls):
    """Tell IndexNow-consuming engines (Bing/Yandex/Seznam/Naver) to recrawl.
    Safe to call repeatedly; run it after a deploy is live."""
    payload = json.dumps({
        "host": "easybacnet.com",
        "key": INDEXNOW_KEY,
        "keyLocation": "%s/%s.txt" % (BASE_URL, INDEXNOW_KEY),
        "urlList": urls,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.indexnow.org/indexnow",
        data=payload,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            print("IndexNow: submitted %d URLs -> HTTP %d (200/202 = accepted)" % (len(urls), resp.status))
    except urllib.error.HTTPError as e:
        print("IndexNow: HTTP %d %s (422 = key/URL mismatch; ensure %s.txt is deployed)" % (e.code, e.reason, INDEXNOW_KEY))
    except Exception as e:  # network-dead plant rooms etc. — never fail the build
        print("IndexNow: ping skipped/failed — %s" % e)


# Per-guide dates (JSON-LD, visible "Updated" line and sitemap lastmod).
# Guides not listed here keep UPDATED. Add a published=/updated= key to a
# GUIDES entry instead when touching a guide in future.
GUIDES_NEW_20261104 = ['bacnet-cov-vs-polling', 'bacnet-mstp-troubleshooting', 'bacnet-network-numbers-and-routers', 'bacnet-pics-explained', 'find-bacnet-points-list-for-your-equipment', 'what-is-bacnet-sc']
GUIDES_EDITED_20261104 = ['bacnet-device-shows-offline', 'bacnet-glossary', 'bacnet-mstp-vs-bacnet-ip', 'does-easy-bacnet-support-mstp-rs485', 'export-bacnet-points-to-csv', 'how-to-find-your-bacnet-points-list', 'is-it-safe-to-write-to-bacnet', 'what-is-a-bacnet-points-list', 'what-port-does-bacnet-use', 'who-is-i-am-explained']


ABOUT_UPDATED = "2026-11-22"


ABOUT = dict(
    title="About Easy BACnet | Easy BACnet",
    question="About Easy BACnet",
    description=("Who runs easybacnet.com, where its BACnet points lists come from, how the site "
                 "is paid for, and how to send a correction."),
    answer_html="""<p>Easy BACnet is an independent site for people who work on building controls.
    It has a free BACnet points list library, browser tools for BACnet numbers and
    instances, plain-English guides, and the Easy BACnet app for Android. It is not
    run by a manufacturer, a BMS vendor or a standards body.</p>""",
    body_html="""
  <h2>What is on the site</h2>
  <ul>
    <li><a href="bacnet-points-lists/index.html">BACnet points list library</a>:
    {{N_MODELS}} equipment models, each with its object types, instance numbers, names,
    units and access, plus CSV, EDE and JSON downloads.</li>
    <li><a href="bacnet-instance-calculators/index.html">Instance calculators</a> for
    {{N_CALCS}} brands and gateways, where the instance number is worked out from a unit
    address.</li>
    <li>Reference tools: the <a href="bacnet-reference/index.html">BACnet number
    lookup</a>, the <a href="bacnet-object-id-decoder.html">Object Identifier
    decoder</a>, the <a href="bacnet-vendor-id-lookup.html">Vendor ID lookup</a> and
    a <a href="bacnet-points-list-compare.html">scan-to-points-list compare</a>. They
    run in your browser and nothing you type is uploaded.</li>
    <li><a href="index.html#guides">Guides</a> on the problems that come up in the
    field: devices that don't show up, writes that are denied, overrides that won't
    release, MS/TP wiring, network numbers and more.</li>
  </ul>

  <h2>Where the points lists come from</h2>
  <p>Each list is typed up from the manufacturer's own public documentation, such as
  an integration manual, a PICS or a protocol guide, and every model page links to the
  document it came from. Where a list came from somewhere other than the manufacturer,
  such as a gateway vendor's profile, the page says so with a badge.</p>
  <p>Before a list is published, its object types, instances and access are checked
  against that source. The BACnet number lookup is cross-checked against three
  independent BACnet stacks. Mistakes still get through, so treat every list as a
  starting point and confirm it against the live device. The
  <a href="terms.html">terms of use</a> cover this in full.</p>

  <h2>The app</h2>
  <p><a href="index.html">Easy BACnet</a> is a BACnet IP scanner and explorer for
  Android. It finds the devices on a network, reads their points, writes and releases
  values by priority, and exports a points list to Excel. It also builds custom remotes
  for a single unit and control panels that cover up to 32 devices, and its Device
  Emulator lets the phone answer as a BACnet device and log every write it receives.
  Before each release it is tested against 19 independent BACnet stacks.</p>
  <p>Scanning, reading, writing and exporting are free, and the free version includes one
  remote, one control panel and a small emulated device. An optional Pro subscription
  removes the ads and those limits. The app, its subscription and ads on this site pay
  for the site.</p>

  <h2>Independence</h2>
  <p>Easy BACnet is not affiliated with, endorsed by or paid by any manufacturer named
  on this site, or by ASHRAE or BACnet International. Manufacturer and product names
  are used only to say which equipment a list is for. BACnet is a registered trademark
  of ASHRAE.</p>

  <h2>Corrections and contact</h2>
  <p>If a list is wrong, a document has moved, or there is a model you want added,
  email <a href="mailto:webmaster@easybacnet.com">webmaster@easybacnet.com</a>. Point
  to the page and, if you can, the manufacturer document that shows the right
  value. Corrections are made in the library and the page's updated date
  changes.</p>
""")


def about_page(n_models, n_calcs, lang="en"):
    """/about: who runs the site, where the data comes from, how it is paid for.
    Built with the guide template, then given AboutPage JSON-LD instead of FAQPage."""
    a = site_i18n.text(lang, "pages", "about") or ABOUT
    fill = lambda h: h.replace("{{N_MODELS}}", site_i18n.num(lang, n_models)).replace("{{N_CALCS}}", str(n_calcs))
    html = page("about", a["title"], a["question"], fill(a["answer_html"]), fill(a["body_html"]),
                [("guides/bacnet-glossary", "BACnet glossary"),
                 ("guides/what-is-bacnet", "What is BACnet?"),
                 ("guides/how-to-use-easy-bacnet", "How to use Easy BACnet")],
                a["description"],
                published=ABOUT_UPDATED, updated=ABOUT_UPDATED, lang=lang)
    ld = ('{"@context":"https://schema.org","@graph":['
          '{"@type":"AboutPage","name":' + jstr(a["question"]) + ',"url":"' + site_i18n.url(lang, "about.html") + '","inLanguage":"' + lang + '",'
          '"dateModified":"' + ABOUT_UPDATED + '","about":{"@id":"' + BASE_URL + '/#org"},'
          '"isPartOf":{"@id":"' + BASE_URL + '/#site"}},'
          '{"@type":"Organization","@id":"' + BASE_URL + '/#org","name":"Easy BACnet",'
          '"url":"' + BASE_URL + '/","logo":"' + BASE_URL + '/logo-512.png",'
          '"email":"webmaster@easybacnet.com",'
          '"sameAs":["https://play.google.com/store/apps/details?id=com.easybacnet.app","https://easymodbus.com/"]},'
          '{"@type":"BreadcrumbList","itemListElement":['
          '{"@type":"ListItem","position":1,"name":"' + site_i18n.ui(lang, "home") + '","item":"' + site_i18n.url(lang, "index.html") + '"},'
          '{"@type":"ListItem","position":2,"name":' + jstr(a["question"]) + ',"item":"' + site_i18n.url(lang, "about.html") + '"}]}]}')
    html = re.sub(r'(<script type="application/ld\+json">\n).*?(\n</script>)',
                  lambda m: m.group(1) + ld + m.group(2), html, count=1, flags=re.S)
    html = html.replace("<strong>%s</strong>" % site_i18n.ui(lang, "short_answer"),
                        "<strong>%s</strong>" % site_i18n.ui(lang, "in_short"), 1)
    html = html.replace('<meta property="og:type" content="article">',
                        '<meta property="og:type" content="website">', 1)
    return html


def check_lengths():
    """Warn (don't fail) when a title or meta description drifts out of range."""
    rows = [(g["slug"], g["title"], g["description"]) for g in GUIDES]
    rows += [(t["slug"], t["title"], t["description"]) for t in TOOLS]
    for slug, title, desc in rows:
        tl, dl = len(html_module.unescape(title)), len(html_module.unescape(desc))
        if tl > 60:
            print("WARNING: %s title is %d chars (keep <= 60)" % (slug, tl))
        if not 110 <= dl <= 160:
            print("WARNING: %s description is %d chars (aim for 120-155)" % (slug, dl))


def home_tools_html():
    """English "Free tools" list on the homepage ({{N_CALCS}} = calculator count)."""
    tool_links = "\n".join(
        '  <li><a href="%s.html">%s</a><br><span class="muted">%s</span></li>'
        % (t["slug"], t["question"], t["description"].split(".")[0] + ".")
        for t in TOOLS
    )
    tool_links = ('  <li><a href="%s">BACnet number lookup</a><br><span class="muted">Type any BACnet number and see what it means: engineering units, property IDs, object types, error codes, reliability.</span></li>\n'
                  '  <li><a href="%s">Compare a scan with a points list</a><br><span class="muted">Drop in an Easy BACnet export or EDE file and see what matches the manufacturer list, what is missing and what is extra.</span></li>\n' % (reftools.hub_path(), reftools.COMPARE)) + tool_links
    tool_links = ('  <li><a href="view.html">View a shared scan</a><br><span class="muted">Got an 8-character code from someone? Type it in to see their scan results. '
                  '<a href="guides/share-bacnet-scan-results-with-a-code.html">How sharing works</a>.</span></li>\n') + tool_links
    tool_links = ('  <li><a href="%s.html">Printable PDF guides</a><br><span class="muted">Short illustrated guides: export a points list, build remotes and control panels, use the device emulator.</span></li>\n' % printable_guides.HUB) + tool_links
    tool_links = ('  <li><a href="%s">BACnet instance calculators (%s brands and gateways)</a><br>'
                  '<span class="muted">Enter a unit address, get every object instance: Fujitsu, Mitsubishi '
                  'Electric, Daikin, Samsung, Toshiba, Gree, Intesis and more.</span></li>\n'
                  % (calculators.hub_path(), "{{N_CALCS}}")) + tool_links
    return tool_links


def main(ping=False):
    check_lengths()
    for g in GUIDES:
        name = g["slug"].split("/")[-1]
        if name in GUIDES_NEW_20261104:
            g.setdefault("published", "2026-11-04")
        elif name in GUIDES_EDITED_20261104:
            g.setdefault("updated", "2026-11-04")
    for g in GUIDES:
        write(
            g["slug"] + ".html",
            page(
                g["slug"], g["title"], g["question"], g["answer_html"],
                g["body_html"], g["related"], g["description"],
                g.get("published"), g.get("updated"),
            ),
        )
    # German / Spanish copies of every guide that has a translation file.
    i18n_urls = []
    for lang in site_i18n.LANGS:
        for g in GUIDES:
            tr = site_i18n.text(lang, "guides", g["slug"].split("/")[-1])
            if not tr:
                continue
            rel = site_i18n.path(lang, g["slug"] + ".html")
            write(rel, page(
                g["slug"], tr["title"], tr["question"], tr["answer_html"],
                tr["body_html"], g["related"], tr["description"],
                g.get("published"), g.get("updated"), lang=lang))
            i18n_urls.append((rel, guide_lastmod(g)))

    for t in TOOLS:
        write(
            t["slug"] + ".html",
            tool_page(
                t["slug"], t["title"], t["question"], t["description"],
                t["intro_html"], t["tool_html"], t["related"], t.get("updated"),
            ),
        )

    # BACnet points-list library (points_library.py, data in points_data/).
    # Each list links to its instance calculator (calculators.py, /bacnet-instance-calculators/).
    points_library.CALC_LINKS = calculators.links()
    lib_paths, lib_llms = points_library.build(write)
    calc_paths, calc_llms = calculators.build(write)
    ref_paths, ref_llms = reftools.build(write)
    pg_paths, pg_llms = printable_guides.build(write, page)
    sv_paths, sv_llms = share_view.build(write, page, CSS, TOOL_CSS_EXTRA)
    # Remote Designer (beta, noindex): not in the sitemap or llms.txt yet.
    remote_designer.build(write)

    import support_page
    write("support.html", support_page.support_page())
    write("about.html", about_page(
        n_models=points_library.MODEL_COUNT,
        n_calcs=len(calculators.CALCS)))
    for lang in site_i18n.LANGS:
        if site_i18n.has(lang, "about.html"):
            write(site_i18n.path(lang, "about.html"), about_page(
                n_models=points_library.MODEL_COUNT,
                n_calcs=len(calculators.CALCS), lang=lang))
            i18n_urls.append((site_i18n.path(lang, "about.html"), ABOUT_UPDATED))

    # The homepage lists guides by topic, not in the order they were written.
    by_slug = {g["slug"]: g for g in GUIDES}

    def home_page(lang):
        dt = site_i18n.diagram_text(lang)
        placed = set()
        groups = []
        for heading, slugs in GUIDE_GROUPS:
            items = []
            for s in slugs:
                g = by_slug.get("guides/" + s)
                if g is None:
                    print("WARNING: GUIDE_GROUPS names unknown guide", s)
                    continue
                placed.add(g["slug"])
                items.append(g)
            groups.append(((dt["guide_groups"].get(heading) or heading) if dt else heading, items))
        leftover = [g for g in GUIDES if g["slug"] not in placed]
        if leftover:
            groups.append(("More", leftover))

        def item(g):
            tr = site_i18n.text(lang, "guides", g["slug"].split("/")[-1]) if lang != "en" else g
            if tr is None:
                return None
            return ('  <li><a href="%s.html">%s</a><br><span class="muted">%s</span></li>'
                    % (g["slug"], tr["question"], tr["description"].split(".")[0] + "."))
        blocks = []
        for heading, items in groups:
            rows = [x for x in map(item, items) if x]
            if rows:
                blocks.append('    <h3 class="grp">%s</h3>\n    <ul class="linklist">\n%s\n    </ul>'
                              % (heading, "\n".join(rows)))
        links = "\n".join(blocks)
        h = site_i18n.text(lang, "pages", "index") or HOME
        tools = h.get("tools_html") or home_tools_html()
        sfx = "" if lang == "en" else "_" + lang
        out = (INDEX.replace("{{BODY}}", h["body_html"])
               .replace("{{TOOLS}}", tools).replace("{{GUIDES}}", links)
               .replace("{{N_CALCS}}", str(len(calculators.CALCS)))
               .replace("{{SWITCHER}}", site_i18n.switcher("index.html", lang))
               .replace("{{TITLE}}", h["title"]).replace("{{DESC}}", h["description"])
               .replace("{{OGDESC}}", h["og_description"]).replace("{{LANG}}", lang)
               .replace('<link rel="canonical" href="{{BASE}}/index.html">',
                        '<link rel="canonical" href="%s">\n%s<meta property="og:locale" content="%s">'
                        % (site_i18n.url(lang, "index.html"), site_i18n.head_links("index.html"),
                           site_i18n.OG_LOCALE[lang]))
               .replace('<meta property="og:url" content="{{BASE}}/index.html">',
                        '<meta property="og:url" content="%s">' % site_i18n.url(lang, "index.html"))
               .replace("</style>", site_i18n.SWITCH_CSS + "</style>", 1)
               .replace("{{BASE}}", BASE_URL)
               .replace("{{PLAY_NAV}}", play_url("nav" + sfx, "home"))
               .replace("{{PLAY_HERO}}", play_url("hero" + sfx, "home"))
               .replace("{{PLAY_FOOTER}}", play_url("footer" + sfx, "home")))
        if lang != "en":
            # Search Console verification tags belong on the English homepage only.
            out = re.sub(r'<meta name="google-site-verification"[^>]*>\n', "", out)
        return site_i18n.localize(out, lang, "index.html")

    # English homepage: hand-built design in home_en.html (its own phone layout).
    # de/es keep the generated page above until they are translated.
    home_en = io.open(os.path.join(HERE, "home_en.html"), encoding="utf-8").read()
    write("index.html", home_en.replace("{{HEADLINKS}}", site_i18n.head_links("index.html")))
    for lang in site_i18n.LANGS:
        if site_i18n.has(lang, "index.html"):
            write(site_i18n.path(lang, "index.html"), home_page(lang))
            i18n_urls.append((site_i18n.path(lang, "index.html"), None))

    # sitemap + robots so crawlers and agents can enumerate the whole set
    # <loc> values are normalised to extensionless clean URLs in write().
    # privacy-desktop.html is live (the PC app links to it) but kept out of the
    # sitemap and noindexed until the PC version is announced on the site.
    urls = (["index.html", "about.html", "support.html", "privacy.html", "terms.html"]
            + [t["slug"] + ".html" for t in TOOLS]
            + [g["slug"] + ".html" for g in GUIDES]
            + lib_paths + calc_paths + ref_paths + pg_paths + sv_paths)
    sm = ['<?xml version="1.0" encoding="UTF-8"?>',
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    lastmod = {g["slug"] + ".html": guide_lastmod(g) for g in GUIDES}
    lastmod.update(points_library.LASTMOD)
    lastmod.update({t["slug"] + ".html": t["updated"] for t in TOOLS if t.get("updated")})
    hidden = set(points_library.NOINDEX_PATHS)
    lastmod["index.html"] = max(v for u, v in lastmod.items() if u not in hidden)
    lastmod["about.html"] = ABOUT_UPDATED
    lastmod["support.html"] = "2026-12-11"
    # sitemap.xml is an index over two child sitemaps so Search Console reports
    # indexing separately for the guides/tools and for the points library.
    lib_set = set(lib_paths)
    for u, lm in i18n_urls:
        lastmod[u] = lm or lastmod["index.html"]
    parts = [("sitemap-main.xml", [u for u in urls if u not in lib_set] + [u for u, _ in i18n_urls]),
             ("sitemap-library.xml", [u for u in urls if u in lib_set])]
    for name, part in parts:
        ps = ['<?xml version="1.0" encoding="UTF-8"?>',
              '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        for u in part:
            ps.append("  <url><loc>%s/%s</loc><lastmod>%s</lastmod></url>"
                      % (BASE_URL, u, lastmod.get(u, UPDATED)))
        ps.append("</urlset>")
        write(name, "\n".join(ps) + "\n")
    sm = ['<?xml version="1.0" encoding="UTF-8"?>',
          '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for name, part in parts:
        sm.append("  <sitemap><loc>%s/%s</loc><lastmod>%s</lastmod></sitemap>"
                  % (BASE_URL, name, max(lastmod.get(u, UPDATED) for u in part)))
    # TEMPORARY (2026-12-08): noindexed points-list pages, so Google recrawls them and
    # sees the noindex. Drop this block once GSC shows them as "Excluded by 'noindex' tag".
    if points_library.NOINDEX_PATHS:
        ps = ['<?xml version="1.0" encoding="UTF-8"?>',
              '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        for u in points_library.NOINDEX_PATHS:
            ps.append("  <url><loc>%s/%s</loc><lastmod>%s</lastmod></url>"
                      % (BASE_URL, u, max(lastmod.get(u, UPDATED), points_library.NOINDEX_SINCE)))
        ps.append("</urlset>")
        write("sitemap-noindex.xml", "\n".join(ps) + "\n")
        sm.append("  <sitemap><loc>%s/sitemap-noindex.xml</loc><lastmod>%s</lastmod></sitemap>"
                  % (BASE_URL, points_library.HUB_NOINDEX_SINCE))
    sm.append("</sitemapindex>")
    write("sitemap.xml", "\n".join(sm) + "\n")

    # Search bots skip the points-list data files (CSV/EDE/JSON); the HTML page is the
    # one to index. A bot with its own group ignores "*", so each repeats Allow: /.
    # AI crawlers stay on "*" and can still read the JSON.
    data_rules = ("Allow: /\n"
                  "Disallow: /bacnet-points-lists/*.csv$\n"
                  "Disallow: /bacnet-points-lists/*.json$\n"
                  "Disallow: /device-remotes/\n")
    write("robots.txt", "User-agent: Googlebot\n" + data_rules + "\n"
          "User-agent: Bingbot\n" + data_rules + "\n"
          "User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n" % BASE_URL)

    # AdMob app-ads.txt (app publisher pub-6721099502169382). Must sit at the
    # root of the developer-website domain entered on the Play store listing.
    write("app-ads.txt", "google.com, pub-6721099502169382, DIRECT, f08c47fec0942fa0\n")

    # AdSense ads.txt (web publisher pub-8667608030467156).
    write("ads.txt", "google.com, %s, DIRECT, f08c47fec0942fa0\n" % ADSENSE_CLIENT.replace("ca-", ""))

    # IndexNow key file (its contents ARE the ownership proof) + optional ping.
    write(INDEXNOW_KEY + ".txt", INDEXNOW_KEY + "\n")
    if ping:
        clean = [BASE_URL + "/" if _to_clean_url(u) == "/" else BASE_URL + "/" + _to_clean_url(u)
                 for u in urls]
        ping_indexnow(clean)

    # Custom domain + host hints
    write("CNAME", "easybacnet.com")
    write(".nojekyll", "")

    # Guides removed 2026-10-12: send their old URLs to the closest live guide.
    write("_redirects", "/guides /#guides 301\n/guides/ /#guides 301\n/guides/best-free-bacnet-explorer /guides/bacnet-scanner-app-android 301\n/guides/bacnet-add-object-by-number /guides/read-bacnet-values-from-phone 301\n/guides/bacnet-add-device-by-ip /guides/why-cant-i-find-my-bacnet-devices 301\n/guides/what-is-a-bbmd /guides/subnets 301\n/guides/how-to-release-a-bacnet-override /guides/bacnet-priority-and-stuck-overrides 301\n/guides/bacnet-status-flags-explained /guides/bacnet-glossary 301\n/guides/bacnet-multistate-values-explained /guides/bacnet-object-types-explained 301\n/guides/best-free-bacnet-explorer.html /guides/bacnet-scanner-app-android 301\n/guides/bacnet-add-object-by-number.html /guides/read-bacnet-values-from-phone 301\n/guides/bacnet-add-device-by-ip.html /guides/why-cant-i-find-my-bacnet-devices 301\n/guides/what-is-a-bbmd.html /guides/subnets 301\n/guides/how-to-release-a-bacnet-override.html /guides/bacnet-priority-and-stuck-overrides 301\n/guides/bacnet-status-flags-explained.html /guides/bacnet-glossary 301\n/guides/bacnet-multistate-values-explained.html /guides/bacnet-object-types-explained 301\n")

    # Standalone 404 page (not built via page())
    write("404.html", """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" type="image/svg+xml" href="icon.svg">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<title>Page not found &mdash; Easy BACnet</title>
<meta name="robots" content="noindex">
<meta name="theme-color" content="#14171a">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@800;900&family=Manrope:wght@400;600&display=swap" rel="stylesheet">
<style>
  :root { color-scheme: dark; }
  body{overflow-wrap:break-word; max-width: 40rem; margin: 0 auto; padding: 6rem 1.25rem; text-align: center;
         font-family:"Manrope",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
         font-size:17px; line-height:1.7; color:#f3f5f6; background:#14171a; }
  h1 { font-family:"Archivo",sans-serif; font-weight:900; text-transform:uppercase;
       font-size:2rem; margin:0 0 .75rem; }
  a { color:#ff9a1f; font-weight:600; }
</style>
</head>
<body>
  <h1>Page not found</h1>
  <p>The page you were looking for does not exist or has moved.</p>
  <p><a href="/">Go to Easy BACnet</a></p>
</body>
</html>
""")

    # llms.txt for AI agents: site name, purpose, and key URLs
    llms = ["# Easy BACnet",
            "Free BACnet IP scanner and explorer app for Android: discover devices, read and write points by priority, export to Excel, build custom remotes for one device and control panels for up to 32, and emulate a BACnet device to log what the BMS writes. Plus a free BACnet points list library, browser tools and plain-English BACnet guides.",
            "",
            "## Free tools"]
    for t in TOOLS:
        llms.append("- %s: %s/%s" % (html_module.unescape(t["question"]), BASE_URL, t["slug"]))
    llms.append("")
    llms.append("## Guides")
    for g in GUIDES:
        llms.append("- %s: %s/%s" % (html_module.unescape(g["question"]), BASE_URL, g["slug"]))
    llms.extend(lib_llms)
    llms.extend(calc_llms)
    llms.extend(pg_llms)
    llms.extend(sv_llms)
    llms.extend(ref_llms)
    llms.append("")
    llms.append("- Easy BACnet home: %s/" % BASE_URL)
    llms.append("- About: %s/about" % BASE_URL)
    llms.append("- Privacy policy: %s/privacy" % BASE_URL)
    write("llms.txt", "\n".join(llms) + "\n")


if __name__ == "__main__":
    main(ping="--ping" in sys.argv)
