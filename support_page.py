"""Builds support.html (technical support / contact page).

Run on its own:  python support_page.py
It uses build_site's page() shell so it matches the guides, and writes only
support.html, so it can be rebuilt without regenerating the whole site.
"""
import re

import build_site as bs  # noqa: E402  (build_site imports this module lazily in main())

SUPPORT_EMAIL = "support@easybacnet.com"
UPDATED = "2026-12-11"


def support_page():
    mail = '<a href="mailto:%s">%s</a>' % (SUPPORT_EMAIL, SUPPORT_EMAIL)
    answer = (
        "<p>Email %s. Every message is read by a person, and the reply comes back "
        "from that same address. In the phone app, tap <strong>Having trouble? Send "
        "a debug report</strong> and the app details are attached for you.</p>" % mail
    )
    body = """
  <h2>Send a support ticket from the app</h2>
  <p>On the phone app's first screen, tap <strong>Having trouble? Send a debug
  report</strong> (it is also in the menu as <strong>Send debug report</strong>).
  Type what happened, tap <strong>Create report</strong>, then pick your email
  app. The message is addressed to %(mail)s and has a text file attached with
  the app version, phone model, network and what the last scan heard. No
  passwords or account details go in it, and you can read the file before you
  send it. On the PC app it is <strong>Help &gt; Create debug report</strong>.</p>

  <h2>Email us directly</h2>
  <p>You can write to %(mail)s from any email account. It helps to include:</p>
  <ul>
    <li>Phone app or PC app, and the version if you know it.</li>
    <li>Your phone or PC model and Android or Windows version.</li>
    <li>How you are connected: Wi-Fi, a USB-Ethernet adapter, or RS-485 for
    MS/TP.</li>
    <li>The equipment you are talking to: maker, model, and the device
    instance if you know it.</li>
    <li>What you expected to happen and what happened instead. A screenshot
    helps a lot.</li>
  </ul>
  <p>A quick check before you write: a scan that finds nothing is most often a
  network issue, not an app issue. Being plugged in is not the same as being on
  the right subnet. See
  <a href="guides/why-cant-i-find-my-bacnet-devices.html">why can't I find my BACnet devices</a>
  for the usual causes.</p>

  <h2>Purchases and Pro</h2>
  <p>Easy BACnet Pro on the phone is billed by Google Play. Refunds and
  cancellations go through Google Play's subscription page. If Pro is not
  unlocking after you paid, email %(mail)s with the Google Play order number
  (it starts with GPA.) and it will be sorted out.</p>

  <h2>Points list corrections</h2>
  <p>If a points list in the library is wrong or a model is missing, email the
  same address with a link to the page and, if you can, the manufacturer
  document that shows the right value.</p>
""" % {"mail": mail}

    html = bs.page(
        "support", "Easy BACnet Support | Contact | Easy BACnet",
        "How do I get help with Easy BACnet?", answer, body,
        [("guides/how-to-use-easy-bacnet", "How to use Easy BACnet"),
         ("guides/why-cant-i-find-my-bacnet-devices", "Why can't I find my BACnet devices?"),
         ("about", "About Easy BACnet")],
        "Get technical support for the Easy BACnet phone and PC apps. Email "
        "support@easybacnet.com or send a ticket from inside the app.",
        published=UPDATED, updated=UPDATED)

    ld = ('{"@context":"https://schema.org","@graph":['
          '{"@type":"ContactPage","name":"Easy BACnet Support","url":"' + bs.BASE_URL + '/support.html",'
          '"dateModified":"' + UPDATED + '","about":{"@id":"' + bs.BASE_URL + '/#org"},'
          '"isPartOf":{"@id":"' + bs.BASE_URL + '/#site"}},'
          '{"@type":"Organization","@id":"' + bs.BASE_URL + '/#org","name":"Easy BACnet",'
          '"url":"' + bs.BASE_URL + '/","logo":"' + bs.BASE_URL + '/logo-512.png",'
          '"contactPoint":{"@type":"ContactPoint","contactType":"technical support",'
          '"email":"' + SUPPORT_EMAIL + '","availableLanguage":["English"]}},'
          '{"@type":"BreadcrumbList","itemListElement":['
          '{"@type":"ListItem","position":1,"name":"Home","item":"' + bs.BASE_URL + '/index.html"},'
          '{"@type":"ListItem","position":2,"name":"Support","item":"' + bs.BASE_URL + '/support.html"}]}]}')
    html = re.sub(r'(<script type="application/ld\+json">\n).*?(\n</script>)',
                  lambda m: m.group(1) + ld + m.group(2), html, count=1, flags=re.S)
    html = html.replace("<strong>Short answer</strong>", "<strong>In short</strong>", 1)
    html = html.replace('<meta property="og:type" content="article">',
                        '<meta property="og:type" content="website">', 1)
    return html


if __name__ == "__main__":
    bs.write("support.html", support_page())
