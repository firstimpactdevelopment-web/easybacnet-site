"""German and Spanish versions of easybacnet.com.

Translated text lives in i18n/<lang>/ (guides/<name>.json, pages/<name>.json,
diagrams.json). English stays the source of truth in build_site.py; a page is
only published in another language when its translation file exists.

URL layout: /de/guides/<slug>, /es/guides/<slug>, /de/, /es/, /de/about ...
Slugs stay English so every version maps 1:1 (hreflang). Anything without a
translation (points library, calculators, tools, legal pages) is linked in
English from the translated pages.
"""

import datetime
import io
import json
import os
import posixpath
import re

HERE = os.path.dirname(os.path.abspath(__file__))
I18N = os.path.join(HERE, "i18n")
BASE_URL = "https://easybacnet.com"

LANGS = ("de", "es")            # published translations, in switcher order after "en"
ALL = ("en",) + LANGS
LABEL = {"en": "EN", "de": "DE", "es": "ES"}
NAME = {"en": "English", "de": "Deutsch", "es": "Español"}
OG_LOCALE = {"en": "en_US", "de": "de_DE", "es": "es_ES"}

_cache = {}


def _load(path):
    if path not in _cache:
        _cache[path] = (json.load(io.open(path, encoding="utf-8"))
                        if os.path.exists(path) else None)
    return _cache[path]


def text(lang, kind, name):
    """Translated dict for i18n/<lang>/<kind>/<name>.json, or None (English / missing)."""
    if lang == "en":
        return None
    return _load(os.path.join(I18N, lang, kind, name + ".json"))


def diagram_text(lang):
    if lang == "en":
        return None
    return _load(os.path.join(I18N, lang, "diagrams.json"))


def available(lang):
    """Site paths (e.g. 'guides/subnets.html', 'index.html') published in `lang`."""
    if lang == "en":
        return None
    key = ("avail", lang)
    if key not in _cache:
        s = set()
        gdir = os.path.join(I18N, lang, "guides")
        if os.path.isdir(gdir):
            s |= {"guides/" + f[:-5] + ".html" for f in os.listdir(gdir) if f.endswith(".json")}
        pdir = os.path.join(I18N, lang, "pages")
        if os.path.isdir(pdir):
            s |= {f[:-5] + ".html" for f in os.listdir(pdir) if f.endswith(".json")}
        _cache[key] = s
    return _cache[key]


def has(lang, rel):
    return lang == "en" or rel in available(lang)


def path(lang, rel):
    """'guides/x.html' -> 'de/guides/x.html' (English unchanged)."""
    return rel if lang == "en" else lang + "/" + rel


def url(lang, rel):
    return BASE_URL + "/" + path(lang, rel)


def versions(rel):
    """Languages this page exists in (always includes 'en')."""
    return [l for l in ALL if has(l, rel)]


def head_links(rel):
    """hreflang alternates for <head>; empty when the page is English-only."""
    vs = versions(rel)
    if len(vs) < 2:
        return ""
    out = ['<link rel="alternate" hreflang="%s" href="%s">' % (l, url(l, rel)) for l in vs]
    out.append('<link rel="alternate" hreflang="x-default" href="%s">' % url("en", rel))
    return "\n".join(out) + "\n"


SWITCH_CSS = """
  .langs { display:inline-flex; gap:.15rem; margin-left:.8rem; font-family:"IBM Plex Mono",ui-monospace,monospace;
           font-size:.68rem; letter-spacing:.08em; }
  .langs a, .langs b { padding:.15rem .35rem; border-radius:5px; text-decoration:none; color:var(--muted,#9aa4ad); }
  .langs b { color:var(--fg,#f3f5f6); border:1px solid var(--line,#2f363d); font-weight:600; }
  .langs a:hover { color:var(--accent,#ff9a1f); }
  @media (max-width: 520px) {
    .top .wrap { flex-wrap:wrap; row-gap:.55rem; }
    .langs { margin-left:auto; }
    .langs b { display:none; }
    header.site .getapp, .top .getapp { margin-left:.45rem; }
    html[lang=de] figure.diagram figcaption::after { content:" (wischen, um alles zu sehen)"; }
    html[lang=es] figure.diagram figcaption::after { content:" (desliza para verlo todo)"; }
  }
"""


def switcher(rel, lang):
    """EN / DE / ES links for the header (root-relative, so they work from any depth)."""
    vs = versions(rel)
    if len(vs) < 2:
        return ""
    parts = []
    for l in vs:
        if l == lang:
            parts.append('<b lang="%s">%s</b>' % (l, LABEL[l]))
        else:
            parts.append('<a href="/%s" hreflang="%s" lang="%s" title="%s">%s</a>'
                         % (path(l, rel), l, l, NAME[l], LABEL[l]))
    return '<span class="langs">%s</span>' % "".join(parts)


_SKIP = ("http://", "https://", "/", "#", "mailto:", "tel:", "javascript:", "data:", "{{")


def localize(html, lang, rel):
    """Rewrite the relative links of a page rendered for English location `rel`
    so it works when served from /<lang>/<rel>: links to pages that exist in
    `lang` go to the translated copy, everything else (images, scripts, the
    points library, tools) goes to the English original, root-relative."""
    if lang == "en":
        return html
    base = posixpath.dirname(rel)
    avail = available(lang)

    def fix(m):
        attr, u = m.group(1), m.group(2)
        if not u or u.startswith(_SKIP):
            return m.group(0)
        frag = ""
        if "#" in u:
            u, frag = u.split("#", 1)
            frag = "#" + frag
        target = posixpath.normpath(posixpath.join(base, u)) if u else rel
        if target.endswith("/"):
            target += "index.html"
        target = localized_image(lang, target)
        new = "/" + (path(lang, target) if target in avail else target)
        return '%s="%s%s"' % (attr, new, frag)

    html = re.sub(r'\b(href|src|action)="([^"]*)"', fix, html)
    # social preview image (absolute URL in og:image / twitter:image / JSON-LD)
    og = localized_image(lang, "img/og-image.png")
    if og != "img/og-image.png":
        html = html.replace(BASE_URL + "/img/og-image.png", BASE_URL + "/" + og)
    # inline JS on the homepage code form: location.href='view.html'
    html = html.replace("location.href='view.html'", "location.href='/view.html'")
    return html


def localized_image(lang, target):
    """img/scan.png -> img/de/scan.png when a German copy exists."""
    if lang != "en" and target.startswith("img/") and target.count("/") == 1:
        alt = "img/%s/%s" % (lang, target[4:])
        if os.path.isfile(os.path.join(HERE, alt)):
            return alt
    return target


# --- dates and numbers --------------------------------------------------------

MONTHS = {
    "de": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
           "September", "Oktober", "November", "Dezember"],
    "es": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
           "septiembre", "octubre", "noviembre", "diciembre"],
}


def human_date(lang, iso):
    d = datetime.date.fromisoformat(iso)
    if lang == "de":
        return "%d. %s %d" % (d.day, MONTHS["de"][d.month - 1], d.year)
    if lang == "es":
        return "%d de %s de %d" % (d.day, MONTHS["es"][d.month - 1], d.year)
    return "%d %s %d" % (d.day, d.strftime("%B"), d.year)


def num(lang, n):
    s = "{:,}".format(n)
    return s.replace(",", ".") if lang in ("de", "es") else s


# --- interface strings ----------------------------------------------------------

UI = {
    "en": {
        "short_answer": "Short answer",
        "in_short": "In short",
        "updated": "Updated %s",
        "tagline": "BACnet IP Controls made Easy",
        "nav_points": "Points lists",
        "nav_code": "Enter a code",
        "get_app": "Get the app",
        "cta": ("<p><strong>Check it on your own network.</strong> Easy BACnet is a free BACnet IP\n"
                "    scanner and explorer for Android. Find devices, read and write points, build remotes\n"
                "    and control panels, or let the phone stand in as a device to see what the BMS sends.</p>"),
        "cta_btn": "Get it on Google Play",
        "related": "Related",
        "footer_lead": ('Published alongside <a href="%(home)s">Easy BACnet</a>, a\n'
                        '  <a href="%(play)s" rel="noopener">free Android app</a> for BACnet IP: a scanner and\n'
                        '  explorer, custom remotes, multi-device control panels, a device emulator and Excel export.'),
        "all_guides": "All guides",
        "glossary": "BACnet glossary",
        "lists_by_maker": "BACnet points lists by manufacturer",
        "about": "About",
        "terms": "Terms of use",
        "privacy": "Privacy policy",
        "home": "Home",
        "adapter": ('We test with the <a href="%(url)s" rel="nofollow noopener" target="_blank">%(name)s</a>. '
                    'A link light only means you are plugged in: check that the phone&rsquo;s IP address is in '
                    'the same range as the controllers (<a href="subnets.html">why the switch can give you the wrong network</a>).'),
        "consent": "We use Google Analytics and Google AdSense. Please consider allowing tracking to let Google know we helped you. Thank you!",
        "decline": "Decline",
        "accept": "Accept",
        "english": "",
    },
    "de": {
        "short_answer": "Kurze Antwort",
        "in_short": "Kurz gesagt",
        "updated": "Aktualisiert am %s",
        "tagline": "BACnet IP leicht gemacht",
        "nav_points": "Punktlisten",
        "nav_code": "Code eingeben",
        "get_app": "App holen",
        "cta": ("<p><strong>Prüf es in deinem eigenen Netzwerk.</strong> Easy BACnet ist ein kostenloser\n"
                "    BACnet IP Scanner und Explorer für Android. Geräte finden, Datenpunkte lesen und schreiben,\n"
                "    Fernbedienungen und Bedienfelder bauen oder das Handy als Gerät antworten lassen, um zu sehen,\n"
                "    was die GLT sendet.</p>"),
        "cta_btn": "Bei Google Play laden",
        "related": "Passend dazu",
        "footer_lead": ('Veröffentlicht von <a href="%(home)s">Easy BACnet</a>, einer\n'
                        '  <a href="%(play)s" rel="noopener">kostenlosen Android-App</a> für BACnet IP: Scanner und\n'
                        '  Explorer, eigene Fernbedienungen, Bedienfelder für mehrere Geräte, ein Geräte-Emulator und Excel-Export.'),
        "all_guides": "Alle Anleitungen",
        "glossary": "BACnet-Glossar",
        "lists_by_maker": "BACnet-Punktlisten nach Hersteller (Englisch)",
        "about": "Über uns",
        "terms": "Nutzungsbedingungen (Englisch)",
        "privacy": "Datenschutz (Englisch)",
        "home": "Start",
        "adapter": ('Wir testen mit dem <a href="%(url)s" rel="nofollow noopener" target="_blank">%(name)s</a>. '
                    'Eine Link-LED heißt nur, dass das Kabel steckt: Prüf, ob die IP-Adresse des Handys im selben '
                    'Bereich liegt wie die der Regler (<a href="subnets.html">warum dir der Switch das falsche Netz geben kann</a>).'),
        "consent": "Wir nutzen Google Analytics und Google AdSense. Bitte erlauben Sie das Tracking, damit Google erfährt, dass wir Ihnen geholfen haben. Danke!",
        "decline": "Ablehnen",
        "accept": "Akzeptieren",
        "english": " (Englisch)",
    },
    "es": {
        "short_answer": "Respuesta corta",
        "in_short": "En resumen",
        "updated": "Actualizado el %s",
        "tagline": "BACnet IP de forma fácil",
        "nav_points": "Listas de puntos",
        "nav_code": "Introducir código",
        "get_app": "Descargar la app",
        "cta": ("<p><strong>Compruébalo en tu propia red.</strong> Easy BACnet es un escáner y explorador\n"
                "    BACnet IP gratuito para Android. Encuentra dispositivos, lee y escribe puntos, crea mandos\n"
                "    y paneles de control, o deja que el teléfono actúe como un dispositivo para ver lo que\n"
                "    envía el BMS.</p>"),
        "cta_btn": "Descárgala en Google Play",
        "related": "Relacionado",
        "footer_lead": ('Publicado junto a <a href="%(home)s">Easy BACnet</a>, una\n'
                        '  <a href="%(play)s" rel="noopener">app gratuita para Android</a> para BACnet IP: escáner y\n'
                        '  explorador, mandos personalizados, paneles de control para varios dispositivos, un emulador de dispositivos y exportación a Excel.'),
        "all_guides": "Todas las guías",
        "glossary": "Glosario BACnet",
        "lists_by_maker": "Listas de puntos BACnet por fabricante (en inglés)",
        "about": "Acerca de",
        "terms": "Términos de uso (en inglés)",
        "privacy": "Política de privacidad (en inglés)",
        "home": "Inicio",
        "adapter": ('Probamos con el <a href="%(url)s" rel="nofollow noopener" target="_blank">%(name)s</a>. '
                    'La luz de enlace solo significa que el cable está conectado: comprueba que la dirección IP del teléfono '
                    'esté en el mismo rango que los controladores (<a href="subnets.html">por qué el switch puede darte la red equivocada</a>).'),
        "consent": "Usamos Google Analytics y Google AdSense. Considere permitir el seguimiento para que Google sepa que le ayudamos. ¡Gracias!",
        "decline": "Rechazar",
        "accept": "Aceptar",
        "english": " (en inglés)",
    },
}


def ui(lang, key):
    return UI.get(lang, UI["en"]).get(key, UI["en"][key])


def consent_banner(analytics_html, lang):
    """Translate the cookie banner inside the shared ANALYTICS snippet."""
    if lang == "en":
        return analytics_html
    e, t = UI["en"], UI[lang]
    out = analytics_html.replace(e["consent"], t["consent"].replace("'", "\\'"))
    out = out.replace(">Privacy policy</a>", ">%s</a>" % t["privacy"])
    out = out.replace('id="cc-no">Decline<', 'id="cc-no">%s<' % t["decline"])
    out = out.replace('id="cc-yes">Accept<', 'id="cc-yes">%s<' % t["accept"])
    return out
