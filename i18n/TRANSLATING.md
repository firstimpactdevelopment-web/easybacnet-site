# Translating easybacnet.com guides (German `de`, Spanish `es`)

Source: `i18n/src/guides/<name>.json` (English). Write: `i18n/<lang>/guides/<name>.json`
with the same five keys: `title`, `question`, `description`, `answer_html`, `body_html`.
Check: `python i18n/check.py <lang> <name>` must print `ok`.

## Reader
HVAC and controls technicians, BMS integrators and facility staff in the field.
Plain, direct, practical. Write the way a good technician from that country would
explain it to a colleague, not like a manual or a machine translation. Short sentences.
Re-word freely so it reads naturally; keep every fact, number, warning and step.
Do not add, drop or soften content.

## Address
- German: informal **du** (the app uses du: "Tippe", "Schalte"). Nouns capitalised, proper
  German compounds, no Denglisch where a normal German word exists.
- Spanish: neutral international Spanish, informal **tú** (the app uses tú: "Toca", "Activa").
  Avoid Spain-only or Mexico-only slang. Use "app", "celular/móvil" -> say "teléfono".

## Keep exactly as-is (do not translate)
- All HTML tags, attributes, `href`, `src`, `class`, `id` values, entities' meaning,
  `{{fig:...}}` and `{{ADAPTER}}` placeholders, everything inside `<code>...</code>`.
- Product name **Easy BACnet**. "BACnet IP", "BACnet/IP", "BACnet MS/TP", "BACnet/SC", "BBMD",
  "Who-Is", "I-Am", "COV", "UDP", "47808", "0xBAC0", "PICS", "EDE", "BMS" may stay
  (German may also say "GLT" once in brackets: "BMS (GLT)"; Spanish may say "BMS").
- BACnet object type names and property names stay in English (they are what tools show):
  Analog Input, Binary Output, Multi-state Value, Present_Value, Priority_Array,
  Relinquish_Default, Out_Of_Service, Status_Flags, Device ID, Object Identifier.
  On first use you may add the local word in brackets, e.g. "Analog Input (Analogeingang)".
- Manufacturer and product names, numbers, units, IP addresses.

## App wording: match the localized app
The phone app is already translated. When the text names an app button, menu, screen or
mode, use the app's own words from:
- German: `C:\Users\Pilot\Desktop\EasyBACnet\app\src\main\res\values-de\strings.xml`
- Spanish: `C:\Users\Pilot\Desktop\EasyBACnet\app\src\main\res\values-es\strings.xml`
(English is `values\strings.xml`; grep the English label, then use the same `name=` in the
other file.) Key terms:

| English | Deutsch | Español |
|---|---|---|
| points list | Punktliste (BACnet-Punktliste) | lista de puntos |
| point(s) | Datenpunkt(e) | punto(s) |
| Custom Remote | Fernbedienung (eigene Fernbedienung) | mando (mando personalizado) |
| control panel | per app strings | per app strings |
| Device Emulator | per app strings | per app strings |
| Write mode | Schreibmodus | modo de escritura |
| Release to auto | Auf Automatik freigeben | Liberar a automático |
| priority | Priorität | prioridad |
| Browser Mode | Browser-Modus / per app strings | Modo navegador |
| scan (verb) | scannen | escanear |
| setpoint | Sollwert | consigna |
| damper | Klappe | compuerta |
| BMS / head end | GLT / Leitstelle | BMS / sistema central |
| controls contractor | MSR-/GA-Firma (Regelungstechnik) | empresa de controles / integrador |
| subnet | Subnetz | subred |
| Google Play | Google Play | Google Play |

## Content rules that must survive translation
- Never recommend a specific BACnet priority to write at. Explain the array; the site decides.
- Keep "plugged in is not the same as on the right network / subnet" reminders.
- Keep every safety warning about writing to live equipment and releasing overrides.

## SEO fields
- `title`: <= 60 characters, ends with " | Easy BACnet". Use the term people search in that
  language (German e.g. "BACnet Punktliste", Spanish "lista de puntos BACnet").
- `description`: <= 155 characters, one or two plain sentences.
- `question`: the H1, natural question in that language.

## Output
Valid UTF-8 JSON (use real characters like ä, ñ, not \u escapes), indent 1, same 5 keys.
Run the checker; fix until `ok`.
