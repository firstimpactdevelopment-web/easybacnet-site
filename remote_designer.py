"""/beta/remote-designer (BETA, hidden): design a Custom Remote in the browser, get a
12-character remote code (XXXX-XXXX-XXXX), type it into the Easy BACnet app.

The designer looks like the app's own remote editor on purpose: a phone frame,
the same 4-column grid, the same "Add Control" flow, control types, colours and
card styles. Someone who knows the app should feel at home here.

The remote is encrypted in the browser with the code (js/remote-code.js, same
scheme as shared scans) before it goes to api.easybacnet.com, which keeps it
30 days. Logic lives in js/remote-designer.js. No analytics or ads run here.
"""

import re

BASE_URL = "https://easybacnet.com"
API_PROD = "https://api.easybacnet.com"
SLUG = "beta/remote-designer"
PLAY = ("https://play.google.com/store/apps/details?id=com.easybacnet.app"
        "&amp;utm_source=easybacnet.com&amp;utm_medium=nav&amp;utm_campaign=remote-designer")

PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<!--no-analytics-->
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" type="image/svg+xml" href="../icon.svg">
<title>Remote Designer (beta) | Easy BACnet</title>
<meta name="description" content="Design an Easy BACnet Custom Remote in your browser, then type its 12-character code into the app to download it.">
<meta name="robots" content="noindex, nofollow">
<meta name="referrer" content="no-referrer">
<meta name="theme-color" content="#14171a">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@600;800;900&family=Manrope:wght@400;500;600;700&family=IBM+Plex+Mono:wght@500;600&family=Roboto:wght@400;500;700&display=swap" rel="stylesheet">
<style>
:root { color-scheme: dark; --fg:#f3f5f6; --bg:#14171a; --muted:#9aa4ad; --accent:#ff9a1f;
        --box:#1d2227; --line:#2f363d; --code:#101418; --err:#ff8a7a; --ok:#7bd88f; }
* { box-sizing:border-box; }
body { margin:0; font-family:"Manrope",system-ui,sans-serif; font-size:16px; line-height:1.55;
       color:var(--fg); background:var(--bg); }
a { color:var(--accent); }
header.site { display:flex; align-items:center; gap:.8rem; flex-wrap:wrap; padding:1rem 1.5rem;
              border-bottom:1px solid var(--line); font-family:"Archivo",sans-serif; font-weight:800; }
header.site a.home { color:var(--fg); text-decoration:none; display:inline-flex; align-items:center; gap:.5rem; }
header.site .muted { color:var(--muted); font-weight:600; }
.beta { font-family:"IBM Plex Mono",monospace; font-size:.68rem; letter-spacing:.14em; color:#14171a;
        background:var(--accent); border-radius:4px; padding:.1rem .4rem; font-weight:600; }
header.site .getapp { margin-left:auto; color:#14171a; background:var(--accent); padding:.4rem .9rem;
                      border-radius:8px; text-decoration:none; font-size:.9rem; }
.intro { max-width:76rem; margin:0 auto; padding:1.2rem 1.5rem 0; }
.intro h1 { font-family:"Archivo",sans-serif; font-weight:900; font-size:1.9rem; line-height:1.15; margin:.2rem 0 .4rem; }
.intro p { margin:.2rem 0; color:var(--muted); max-width:52rem; }
.steps { display:flex; gap:.5rem; flex-wrap:wrap; margin:.9rem 0 0; padding:0; list-style:none; }
.steps li { background:var(--box); border:1px solid var(--line); border-radius:999px; padding:.25rem .8rem;
            font-size:.85rem; color:var(--muted); }
.steps li b { color:var(--accent); margin-right:.3rem; font-family:"IBM Plex Mono",monospace; }

.work { max-width:76rem; margin:0 auto; padding:1.2rem 1.5rem 3rem; display:grid;
        grid-template-columns: 400px minmax(0,1fr); gap:1.6rem; align-items:start; }
@media (max-width: 900px) { .work { grid-template-columns: minmax(0,1fr); } .phonecol { justify-self:center; position:static; width:100%; max-width:400px; } }
@media (max-width: 480px) {
  .work, .intro { padding-left:.75rem; padding-right:.75rem; }
  header.site { padding:.8rem .75rem; }
  .phonecol .phone { width:100%; padding:6px; border-radius:26px; }
  .phone .app { border-radius:20px; }
  .app .grid { margin:0 6px; grid-auto-rows:92px; }
  .codeout .code { font-size:1.6rem; letter-spacing:.06em; }
  .app .sp { gap:3px; } .app .sp .pm { width:30px; height:34px; } .app .sp .v { font-size:20px; }
  .app .tile { padding:8px 6px; }
}

/* ------- Settings panel (site look) ------- */
.panel { background:var(--box); border:1px solid var(--line); border-radius:14px; padding:1rem 1.1rem; margin-bottom:1rem; }
.panel h2 { font-family:"Archivo",sans-serif; font-size:1.05rem; margin:0 0 .7rem; display:flex; align-items:center; gap:.5rem; }
.panel h2 .n { font-family:"IBM Plex Mono",monospace; color:var(--accent); font-size:.85rem; }
.panel .help { color:var(--muted); font-size:.85rem; margin:.15rem 0 .6rem; }
.row { display:grid; grid-template-columns: repeat(auto-fit, minmax(10rem, 1fr)); gap:.7rem; margin-bottom:.7rem; }
label.f { display:flex; flex-direction:column; gap:.25rem; font-size:.82rem; color:var(--muted); font-weight:600; }
label.f small { font-weight:400; }
input[type=text], input[type=number], select, textarea {
  font:inherit; font-size:.95rem; color:var(--fg); background:var(--code); border:1px solid var(--line);
  border-radius:8px; padding:.5rem .6rem; width:100%; }
input:focus, select:focus, textarea:focus { outline:2px solid var(--accent); outline-offset:-1px; }
input.bad { border-color:var(--err); }
textarea { min-height:6.5rem; resize:vertical; }
.chk { display:flex; align-items:center; gap:.5rem; font-size:.9rem; }
.btn { font:inherit; font-weight:700; font-size:.92rem; border-radius:9px; padding:.55rem 1rem; cursor:pointer;
       border:1px solid var(--line); background:var(--code); color:var(--fg); }
.btn:hover { border-color:var(--accent); }
.btn.primary { background:var(--accent); color:#14171a; border-color:var(--accent); }
.btn.danger { color:var(--err); }
.btn:disabled { opacity:.5; cursor:default; }
.btns { display:flex; gap:.5rem; flex-wrap:wrap; }
.swatches { display:flex; gap:.4rem; flex-wrap:wrap; }
.sw { width:2rem; height:2rem; border-radius:50%; border:2px solid transparent; cursor:pointer; padding:0; }
.sw.on { border-color:var(--fg); box-shadow:0 0 0 2px var(--bg) inset; }
.seg { display:inline-flex; border:1px solid var(--line); border-radius:9px; overflow:hidden; flex-wrap:wrap; }
.seg button { font:inherit; font-size:.85rem; background:var(--code); color:var(--muted); border:0; padding:.45rem .75rem; cursor:pointer; }
.seg button.on { background:var(--accent); color:#14171a; font-weight:700; }
.msg { font-size:.9rem; margin:.5rem 0 0; color:var(--muted); }
details.adv { border:1px solid var(--line); border-radius:10px; padding:.55rem .8rem; margin:.1rem 0 .8rem; }
details.adv > summary { cursor:pointer; font-weight:700; font-size:.92rem; }
details.adv > summary small { font-weight:400; color:var(--muted); margin-left:.35rem; }
details.adv[open] > summary { margin-bottom:.5rem; }
/* State list (Multi-state controls) */
.states .lbl { font-size:.82rem; color:var(--muted); font-weight:600; }
.sthead, .st { display:grid; grid-template-columns:4.2rem 1fr auto; gap:.5rem; align-items:center; }
.sthead { font-size:.75rem; color:var(--muted); text-transform:uppercase; letter-spacing:.05em; margin:.3rem 0 .25rem; }
.st { margin-bottom:.4rem; }
.st .stn { font-family:"IBM Plex Mono",monospace; font-weight:600; text-align:center; background:var(--code);
  border:1px solid var(--line); border-radius:8px; padding:.45rem 0; color:var(--accent); }
.st .stb { display:flex; gap:.25rem; }
.st .stb button { font:inherit; width:2.1rem; height:2.1rem; border-radius:8px; border:1px solid var(--line);
  background:var(--code); color:var(--fg); cursor:pointer; padding:0; }
.st .stb button:hover:not(:disabled) { border-color:var(--accent); }
.st .stb button:disabled { opacity:.35; cursor:default; }
.st .stb button.x { color:var(--err); }
.presets { display:flex; flex-wrap:wrap; gap:.35rem; margin-top:.45rem; }
.presets .help { margin:0 .2rem 0 0; align-self:center; }
.presets button { font:inherit; font-size:.8rem; border-radius:999px; border:1px solid var(--line); background:var(--code);
  color:var(--fg); padding:.3rem .65rem; cursor:pointer; }
.presets button:hover { border-color:var(--accent); }
@media (max-width: 480px) { .sthead, .st { grid-template-columns:4rem 1fr auto; gap:.35rem; } .sthead { letter-spacing:0; } .st .stb { gap:.15rem; } .st .stb button { width:1.8rem; } }
.msg.err { color:var(--err); } .msg.ok { color:var(--ok); }
.empty-sel { color:var(--muted); font-size:.92rem; }
.codeout { text-align:center; padding:.6rem 0 .2rem; }
.codeout .code { font-family:"IBM Plex Mono",monospace; font-weight:600; font-size:2.1rem; letter-spacing:.12em;
                 color:var(--fg); background:var(--code); border:1px dashed var(--accent); border-radius:12px;
                 padding:.5rem .9rem; display:inline-block; user-select:all; }
.codeout .exp { color:var(--muted); font-size:.88rem; margin:.5rem 0; }
.howto { margin:.8rem 0 0; padding-left:1.2rem; font-size:.92rem; }
.howto li { margin:.2rem 0; }
.recent { list-style:none; padding:0; margin:.4rem 0 0; font-size:.88rem; }
.recent li { display:flex; justify-content:space-between; gap:.6rem; padding:.35rem 0; border-top:1px solid var(--line); flex-wrap:wrap; }
.recent code { font-family:"IBM Plex Mono",monospace; color:var(--fg); }
.recent .muted { color:var(--muted); }
.kbd { font-family:"IBM Plex Mono",monospace; font-size:.75rem; border:1px solid var(--line); border-radius:4px; padding:0 .3rem; }

/* ------- Phone (app look: Instrument palette, matches app/res/values*/colors.xml) ------- */
.phonecol { position:sticky; top:1rem; }
.toolbar { display:flex; justify-content:space-between; align-items:center; gap:.5rem; margin-bottom:.6rem; flex-wrap:wrap; }
.phone { width:380px; max-width:100%; border-radius:34px; padding:10px; background:#05070a;
         box-shadow:0 0 0 1px #2a2f35, 0 20px 50px rgba(0,0,0,.45); }
.app { --primary:#5AA9F0; --onprimary:#04263F; --bg:#0E1216; --surface:#161C22; --tile:#1E262E;
       --onsurface:#E6ECF2; --variant:#93A1AE; --outline:#2A343E; --online:#66BB6A;
       --a-BLUE:#5AA9F0; --a-GREEN:#66BB6A; --a-AMBER:#FFB74D; --a-RED:#EF5350; --a-PURPLE:#AB47BC;
       --a-TEAL:#26A69A; --a-ORANGE:#FF7043; --a-PINK:#EC407A; --a-SLATE:#90A4AE;
       font-family:Roboto,system-ui,sans-serif; background:var(--bg); color:var(--onsurface);
       border-radius:26px; overflow:hidden; min-height:640px; display:flex; flex-direction:column; }
.app.light { --primary:#0B5CAD; --onprimary:#FFFFFF; --bg:#FFFFFF; --surface:#F7F9FB; --tile:#EEF2F6;
       --onsurface:#10151C; --variant:#5A6672; --outline:#D3DAE1; --online:#2E7D32;
       --a-BLUE:#0B5CAD; --a-GREEN:#2E7D32; --a-AMBER:#B35A00; --a-RED:#C62828; --a-PURPLE:#7B1FA2;
       --a-TEAL:#00796B; --a-ORANGE:#D84315; --a-PINK:#C2185B; --a-SLATE:#546E7A; }
.app .bar { display:flex; align-items:center; gap:14px; padding:16px 16px; background:var(--surface); }
.app .bar .t { font-size:19px; font-weight:500; flex:1; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.app .bar .act { font-size:14px; font-weight:700; letter-spacing:.04em; color:var(--onsurface); cursor:pointer;
                 background:none; border:0; padding:4px; font-family:inherit; }
.app .status { display:flex; justify-content:space-between; align-items:center; padding:12px 16px 0; font-size:13px; }
.app .status .dot { color:var(--online); font-weight:700; font-size:15px; }
.app .status .dot::before { content:"\25CF"; margin-right:6px; }
.app .status .last { color:var(--variant); }
.app .hint { margin:8px 12px 10px; padding:7px 12px; font-size:13.5px; color:var(--variant); border:1px solid var(--outline); border-radius:10px; }
.grid { position:relative; margin:0 12px; display:grid; grid-template-columns:repeat(var(--cols, 4), 1fr);
        grid-auto-rows:98px; gap:0; }
.app.editing .grid { border-left:1px solid var(--outline); border-top:1px solid var(--outline); }
.app.editing .grid .cell { border-right:1px solid var(--outline); border-bottom:1px solid var(--outline); }
.grid .cell.drop { background:color-mix(in srgb, var(--primary) 18%, transparent); outline:2px solid var(--primary); }
.grid .cell.nodrop { background:color-mix(in srgb, var(--a-RED) 18%, transparent); }
.tile { --acc:var(--primary); position:relative; z-index:1; border-radius:10px; background:var(--tile); margin:4px;
        padding:9px 10px; display:flex; flex-direction:column; align-items:center; text-align:center; min-width:0; overflow:hidden;
        user-select:none; touch-action:manipulation; border:1.5px solid transparent; }
.app.editing .tile { touch-action:none; }
.tile.OUTLINED { background:var(--bg); border-color:color-mix(in srgb, var(--acc) 60%, transparent); }
.tile.BOLD { background:color-mix(in srgb, var(--acc) 16%, var(--bg)); border-color:color-mix(in srgb, var(--acc) 55%, transparent); }
.tile.PLAIN { background:transparent; border-color:transparent; }
.app.editing .tile.PLAIN { border-color:color-mix(in srgb, var(--outline) 70%, transparent); border-style:dashed; }
.app.hasbg { background-size:cover; background-position:center; }
.bgrow [hidden], #bgDimBox[hidden] { display:none !important; }
.bgrow { display:flex; gap:.5rem; align-items:center; flex-wrap:wrap; }
.bgrow .bgthumb { width:44px; height:64px; border-radius:6px; background:#222 center/cover; border:1px solid var(--line, #2a3340); }
.bgrow input[type=range] { width:120px; }
.app.editing .tile { cursor:grab; }
.tile.sel { box-shadow:0 0 0 2px var(--onsurface); }
.tile.dragging { opacity:.35; }
.tile .lbl { max-width:100%; font-size:11.5px; font-weight:700; letter-spacing:.08em; text-transform:uppercase; color:var(--acc);
             white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.tile .val { max-width:100%; font-size:22px; font-weight:700; margin-top:auto; margin-bottom:auto; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.tile.big .val { font-size:30px; }
.tile .val.small { font-size:18px; }
.tile.center { align-items:center; text-align:center; }
.sp { width:100%; display:flex; align-items:center; justify-content:space-between; gap:6px; margin:auto 0; }
.sp .pm { width:46px; height:40px; border-radius:7px; border:1px solid color-mix(in srgb, var(--acc) 50%, transparent);
          color:var(--acc); display:flex; align-items:center; justify-content:center; font-size:20px; background:transparent; flex:none; }
.sp .v { font-size:24px; font-weight:700; flex:1; text-align:center; white-space:nowrap; overflow:hidden; }
.tile.big .sp .v { font-size:30px; }
.tile[data-w="1"] .sp .pm { width:26px; }
/* 5 or 6 across: narrower cells, so tighter tiles (the app's control panels do the same) */
.grid[data-cols="5"] .tile, .grid[data-cols="6"] .tile { padding:7px 5px; margin:3px; }
.grid[data-cols="5"] .tile .lbl, .grid[data-cols="6"] .tile .lbl { font-size:9.5px; letter-spacing:.03em; }
.grid[data-cols="5"] .tile .val, .grid[data-cols="6"] .tile .val { font-size:18px; }
.grid[data-cols="5"] .tile .val.small, .grid[data-cols="6"] .tile .val.small { font-size:13px; }
.grid[data-cols="5"] .sp, .grid[data-cols="6"] .sp { gap:2px; }
.grid[data-cols="5"] .sp .pm, .grid[data-cols="6"] .sp .pm { width:22px; height:30px; font-size:16px; }
.grid[data-cols="5"] .sp .v, .grid[data-cols="6"] .sp .v { font-size:17px; }
.grid[data-cols="6"] .tile[data-w="1"] .sp .pm { width:15px; }
.ind { display:flex; flex-direction:column; align-items:center; gap:2px; margin:auto 0 0; font-size:12px; }
.lamp { width:30px; height:30px; border-radius:50%; display:flex; align-items:center; justify-content:center; }
.lamp i { width:20px; height:20px; border-radius:50%; display:block; }
.lamp.led i { width:14px; height:14px; box-shadow:0 0 10px 2px var(--c); }
.pill { padding:3px 14px; border-radius:999px; font-weight:700; color:#111; }
.indbar { width:80%; height:10px; border-radius:5px; }
.ring { width:30px; height:30px; border-radius:50%; border:6px solid; }
.app .grow { flex:1; min-height:24px; }
.app .empty { margin:24px 16px; color:var(--variant); font-size:14px; text-align:center; }
.app .addbtn { margin:14px 16px 18px; padding:14px; border-radius:12px; text-align:center; font-weight:700; font-size:16px;
               background:var(--primary); color:var(--onprimary); border:0; cursor:pointer; font-family:inherit; }
.app .refresh { margin:14px 16px 18px; padding:13px; border-radius:12px; text-align:center; font-weight:700; font-size:16px;
                background:transparent; color:var(--primary); border:1px solid var(--outline); font-family:inherit; }
.preview-note { color:var(--muted); font-size:.8rem; text-align:center; margin:.6rem 0 0; }

/* ------- Dialogs (app look) ------- */
dialog.appdlg { border:0; padding:0; border-radius:22px; background:#1E262E; color:#E6ECF2; width:min(420px, 94vw);
                font-family:Roboto,system-ui,sans-serif; box-shadow:0 20px 60px rgba(0,0,0,.6); }
dialog.appdlg::backdrop { background:rgba(0,0,0,.6); }
.dlg-in { padding:22px 22px 14px; }
.dlg-in h3 { margin:0 0 14px; font-size:20px; font-weight:500; }
.dlg-in label.f { color:#93A1AE; }
.dlg-in input, .dlg-in select { background:#161C22; border-color:#2A343E; color:#E6ECF2; }
.kinds { list-style:none; margin:0; padding:0; max-height:60vh; overflow:auto; }
.kinds li button { display:flex; align-items:center; gap:14px; width:100%; text-align:left; background:none; border:0;
                   color:#E6ECF2; font:inherit; font-size:15px; padding:10px 4px; cursor:pointer; border-radius:10px; }
.kinds li button:hover { background:#28323C; }
.kinds svg { flex:none; width:40px; height:40px; }
.kinds .sug { font-size:11px; color:#5AA9F0; font-weight:700; margin-left:auto; letter-spacing:.06em; text-transform:uppercase; }
.dlg-btns { display:flex; justify-content:flex-end; gap:6px; padding:6px 14px 14px; }
.dlg-btns button { background:none; border:0; color:#5AA9F0; font:inherit; font-weight:700; font-size:14px; letter-spacing:.04em;
                   padding:10px 12px; cursor:pointer; border-radius:8px; text-transform:uppercase; }
.dlg-btns button:hover { background:#28323C; }
.templates { display:grid; grid-template-columns:repeat(auto-fit,minmax(9rem,1fr)); gap:.5rem; }
.templates button { text-align:left; background:var(--code); border:1px solid var(--line); border-radius:10px; color:var(--fg);
                    font:inherit; font-size:.85rem; padding:.55rem .7rem; cursor:pointer; }
.templates button:hover { border-color:var(--accent); }
.templates button b { display:block; font-size:.92rem; }
.templates button span { color:var(--muted); }
footer.site { max-width:76rem; margin:0 auto; padding:1.5rem; color:var(--muted); font-size:.85rem; border-top:1px solid var(--line); }
</style>
</head>
<body>

<header class="site">
  <a class="home" href="../index.html"><img src="../icon.svg" alt="" width="26" height="26" style="border-radius:6px"><span>Easy BACnet</span></a>
  <span class="muted">&middot; Remote Designer</span> <span class="beta">BETA</span>
  <a class="getapp" href="%(play)s" rel="noopener">Get the app</a>
</header>

<section class="intro">
  <h1>Design a Custom Remote, then send it to the app with a code</h1>
  <p>Build the remote here the same way you would in the app. When it looks right, get a 12-character remote code and type it into Easy BACnet on the phone. The remote stays on our server for 7, 14 or 30 days (you pick), so you can send the code to a technician and they can download it any time in that window.</p>
  <ol class="steps">
    <li><b>1</b>Pick the device</li>
    <li><b>2</b>Add controls and arrange them</li>
    <li><b>3</b>Get your remote code</li>
    <li><b>4</b>In the app: My Remotes &rarr; &#8942; &rarr; Get remote by code</li>
  </ol>
</section>

<main class="work">
  <div class="phonecol">
    <div class="toolbar">
      <div class="seg" role="group" aria-label="Mode">
        <button id="modeEdit" class="on">Edit</button><button id="modeTry">Try it</button>
      </div>
      <div class="seg" role="group" aria-label="Theme">
        <button id="thDark" class="on">Dark</button><button id="thLight">Light</button>
      </div>
      <div class="btns">
        <button class="btn" id="undo" title="Undo (Ctrl+Z)">&#8630;</button>
        <button class="btn" id="redo" title="Redo (Ctrl+Y)">&#8631;</button>
      </div>
    </div>
    <div class="phone">
      <div class="app editing" id="app">
        <div class="bar"><span aria-hidden="true">&larr;</span><span class="t" id="appTitle">Custom Remote</span>
          <button class="act" id="appAct">DONE</button><span aria-hidden="true">&#8942;</span></div>
        <div class="status"><span class="dot" id="appDot">Online</span><span class="last" id="appLast">Device 1001</span></div>
        <div class="hint" id="appHint">Drag controls to rearrange them. Tap one to change it.</div>
        <div class="grid" id="grid"></div>
        <div class="empty" id="appEmpty" hidden>Tap Add Control to place your first control.</div>
        <div class="grow"></div>
        <button class="addbtn" id="addBtn">Add Control</button>
        <div class="refresh" id="refreshBtn" hidden>Refresh</div>
      </div>
    </div>
    <p class="preview-note" id="previewNote">Values here are examples. Nothing is sent to any device from this page.</p>
  </div>

  <div class="side">
    <section class="panel">
      <h2><span class="n">1</span>Device</h2>
      <p class="help">The remote is for one BACnet device. The app finds it by its Device ID, so the ID must match the device on site.</p>
      <div class="row">
        <label class="f">Remote Name<input type="text" id="rName" maxlength="60" required aria-required="true"></label>
        <label class="f">Device ID (instance)<input type="number" id="rDev" min="0" max="4194302" placeholder="e.g. 1001"></label>
      </div>
      <div class="row">
        <label class="f">Device name <small>(optional)</small><input type="text" id="rDevName" maxlength="80" placeholder="e.g. AHU-1"></label>
      </div>
      <details id="advBox" class="adv">
        <summary>Advanced options <small>IP address and port</small></summary>
        <div class="row">
          <label class="f">IP address <small>(optional)</small><input type="text" id="rIp" maxlength="15" placeholder="e.g. 192.168.1.20"></label>
          <label class="f">UDP port <small>(usually 47808)</small><input type="number" id="rPort" min="1" max="65535" value="47808"></label>
        </div>
        <p class="help">A device behind a BACnet router (MS/TP) always needs a scan in the app first.</p>
      </details>
      <details id="tplBox">
        <summary class="help" style="cursor:pointer">Start from a template</summary>
        <p class="help">Each template is a starting point. Check every point number against your device's points list before you use it.</p>
        <div class="templates" id="templates"></div>
      </details>
    </section>

    <section class="panel" id="ctlPanel">
      <h2><span class="n">2</span><span id="ctlTitle">Controls</span></h2>
      <div id="ctlBody"><p class="empty-sel">Tap <b>Add Control</b> on the phone to place a control, or tap a control to change it. Drag controls to move them. Keys: arrows move the selected control, <span class="kbd">Del</span> removes it.</p></div>
    </section>

    <section class="panel">
      <h2><span class="n">3</span>Get your remote code</h2>
      <div id="codeArea">
        <p class="help">Your remote is locked with the code before it leaves this page, so our server can't read it. Keep the code: anyone with it can download this remote until it expires.</p>
        <div class="btns"><button class="btn primary" id="getCode">Get remote code</button></div>
      </div>
      <p class="msg" id="codeMsg" role="status"></p>
    </section>

    <section class="panel">
      <h2>Files and saved codes</h2>
      <p class="help">A remote file (.ebremote) also works with <b>Import remote</b> in the app. You can open a file you exported from the app, change it here and send it back with a code.</p>
      <div class="btns">
        <button class="btn" id="dlFile">Download .ebremote file</button>
        <button class="btn" id="openFile">Open .ebremote file</button>
        <button class="btn danger" id="newRemote">Start over</button>
        <input type="file" id="fileIn" accept=".ebremote,.json,application/json" hidden>
      </div>
      <p class="msg" id="fileMsg" role="status"></p>
      <div id="recentWrap" hidden>
        <p class="help" style="margin-top:1rem">Codes made in this browser (only this browser can change or delete them):</p>
        <ul class="recent" id="recent"></ul>
      </div>
    </section>
  </div>
</main>

<dialog class="appdlg" id="dlgPoint">
  <form method="dialog">
    <div class="dlg-in">
      <h3>Add a control</h3>
      <div class="row" style="grid-template-columns:1fr">
        <label class="f">Object type<select id="dpType"></select></label>
        <label class="f">Object instance<input type="number" id="dpInst" min="0" max="4194302" placeholder="e.g. 1"></label>
        <label class="f">Name on the remote <small>(optional)</small><input type="text" id="dpName" maxlength="40" placeholder="e.g. Cooling setpoint"></label>
      </div>
      <p class="msg err" id="dpErr"></p>
    </div>
    <div class="dlg-btns"><button type="button" onclick="this.closest('dialog').close()">Cancel</button><button value="ok" id="dpNext">Next</button></div>
  </form>
</dialog>

<dialog class="appdlg" id="dlgKind">
  <form method="dialog">
    <div class="dlg-in"><h3>Choose a control type</h3><ul class="kinds" id="kindList"></ul></div>
    <div class="dlg-btns"><button type="button" onclick="this.closest('dialog').close()">Cancel</button></div>
  </form>
</dialog>

<footer class="site">
  Easy BACnet Remote Designer is a beta. Remote codes and the remotes behind them are deleted 7, 14 or 30 days (the maker's pick) after they were last saved.
  See the <a href="../privacy.html">privacy policy</a> and <a href="../terms.html">terms</a>. Questions: <a href="../support.html">support</a>.
</footer>

<script>window.EB_REMOTE_API = "%(api)s";</script>
<script type="module" src="../js/remote-designer.js"></script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Layout trials (Tim, 2026-12-16): the same designer engine in two other layouts.
#   B  /beta/remote-designer-b  phone first: drag parts on, settings pop up beside the tile
#   F  /beta/remote-designer-f  toolbox + layers | phone | inspector (Point / Look / Size)
# js/remote-designer.js reads <body data-layout> and adapts; the element ids are shared.

LAYOUT_CSS = r"""
.steps2 { list-style:none; margin:.4rem 0 0; padding:0; display:flex; flex-direction:column; gap:.45rem; counter-reset:s2; }
.steps2 li { display:flex; align-items:center; gap:.6rem; counter-increment:s2; font-size:.78rem; color:var(--muted); }
.steps2 li::before { content:counter(s2); flex:none; width:1.3rem; height:1.3rem; border-radius:50%; display:grid; place-items:center;
  font-size:.72rem; font-weight:700; color:var(--accent); border:1px solid var(--accent); }
.steps2 .btn { flex:none; min-width:9.5rem; justify-content:center; }
.steps2 .btn:disabled { opacity:.45; cursor:not-allowed; }
.warnbox { margin:.6rem 0; padding:.55rem .7rem; border:1px solid color-mix(in srgb, var(--accent) 45%, var(--line)); border-left:4px solid var(--accent);
  border-radius:8px; background:color-mix(in srgb, var(--accent) 7%, transparent); font-size:.8rem; line-height:1.45; }
.warnbox.strong { border-color:var(--accent); background:color-mix(in srgb, var(--accent) 16%, transparent); }
/* Size and position: buttons + a map of the remote */
.szrow { display:flex; align-items:center; gap:.6rem; margin-bottom:.55rem; }
.szrow.top { align-items:flex-start; }
.szl { flex:none; width:4.2rem; font-size:.74rem; font-weight:600; color:var(--muted); }
.szseg { flex-wrap:nowrap; }
.szseg button { min-width:2.1rem; padding:.3rem .5rem; font-variant-numeric:tabular-nums; }
.szseg button:disabled { opacity:.3; cursor:not-allowed; }
.szu { font-size:.72rem; color:var(--muted); white-space:nowrap; }
.mmwrap .szu { white-space:normal; }
.mmwrap { display:flex; flex-direction:column; gap:.3rem; flex:1; min-width:0; }
.minimap { display:grid; grid-template-columns:repeat(var(--mc), 1fr); gap:3px; max-width:11.5rem; max-height:14rem; overflow:auto;
  padding:5px; background:var(--code); border:1px solid var(--line); border-radius:9px; }
.minimap .mc { aspect-ratio:1.55; padding:0; border:1px dashed var(--line); border-radius:3px; background:none; cursor:default; }
.minimap .mc.free { cursor:pointer; }
.minimap .mc.free:hover, .minimap .mc.free:focus-visible { background:color-mix(in srgb, var(--accent) 28%, transparent); border:1px solid var(--accent); outline:none; }
.minimap .mc.oc { background:var(--line); border-color:transparent; }
.minimap .mc.me { background:var(--accent); border-color:var(--accent); }
.dpad { flex:none; display:grid; grid-template-columns:repeat(3, 1.9rem); grid-auto-rows:1.9rem; gap:3px; }
.dpad button { border:1px solid var(--line); background:var(--box); color:inherit; border-radius:7px; cursor:pointer; font-size:.9rem; }
.dpad button:hover { border-color:var(--accent); color:var(--accent); }
#tplBox { display:none !important; }   /* templates off for now (Tim 2026-12-16) */
#rName:invalid { border-color:var(--accent); }
.layouts { display:inline-flex; gap:.3rem; margin-left:.6rem; font-family:"Manrope",sans-serif; font-weight:600; font-size:.8rem; }
.layouts a { color:var(--muted); text-decoration:none; border:1px solid var(--line); border-radius:999px; padding:.12rem .6rem; }
.layouts a:hover { border-color:var(--accent); color:var(--fg); }
.layouts a.on { color:#14171a; background:var(--fg); border-color:var(--fg); }
.intro.slim { max-width:88rem; }
.intro.slim h1 { font-size:1.5rem; }
.kindtag { font-family:"Manrope",sans-serif; font-weight:600; font-size:.72rem; color:var(--muted); border:1px solid var(--line);
  border-radius:999px; padding:.05rem .5rem; margin-left:.2rem; vertical-align:middle; }
.parts { display:flex; flex-direction:column; gap:.35rem; }
.part { display:flex; align-items:center; gap:.55rem; font:inherit; font-size:.9rem; font-weight:600; color:var(--fg); background:var(--code);
  border:1px solid var(--line); border-radius:10px; padding:.35rem .55rem; cursor:grab; touch-action:none; text-align:left; user-select:none; }
.part:hover { border-color:var(--accent); }
.part:active { cursor:grabbing; }
.part svg { width:30px; height:30px; flex:none; color:#E6ECF2; pointer-events:none; }
.part span { pointer-events:none; }
.ghost { position:fixed; z-index:50; pointer-events:none; background:#1E262E; color:#E6ECF2; border:2px solid #5AA9F0; border-radius:10px;
  padding:.5rem .9rem; font:700 12.5px Roboto,sans-serif; letter-spacing:.07em; text-transform:uppercase; box-shadow:0 8px 24px rgba(0,0,0,.5); }
.panel h2.cap, summary.cap { font-family:"IBM Plex Mono",monospace; font-size:.75rem; font-weight:600; text-transform:uppercase;
  letter-spacing:.12em; color:var(--muted); margin:0 0 .6rem; }
summary.cap { cursor:pointer; margin:0; }
dialog.sitedlg { border:1px solid var(--line); border-radius:16px; background:var(--box); color:var(--fg); width:min(580px, 94vw);
  padding:1.1rem 1.3rem 1.2rem; font-family:"Manrope",system-ui,sans-serif; }
dialog.sitedlg::backdrop { background:rgba(0,0,0,.6); }
dialog.sitedlg h2 { font-family:"Archivo",sans-serif; font-size:1.1rem; margin:0 0 .6rem; }
dialog.sitedlg hr { border:0; border-top:1px solid var(--line); margin:1rem 0; }
#ctlBody .sec + .sec { margin-top:.2rem; }

/* ---- B: phone first ---- */
.strip { max-width:88rem; margin:1rem auto 0; padding:0 1.5rem; }
.strip .panel { margin:0; }
.strip-in { display:grid; grid-template-columns:1.2fr .8fr 1.2fr auto; gap:.7rem; align-items:end; }
.strip-more { display:flex; gap:.6rem; flex-wrap:wrap; align-items:flex-start; margin-top:.7rem; }
.strip-more details.adv { margin:0; flex:1 1 20rem; }
.strip-more .btn { flex:none; }
.btn.big { padding:.68rem 1.2rem; font-size:1rem; white-space:nowrap; }
.work-b { max-width:88rem; margin:0 auto; padding:1rem 1.5rem 3rem; display:grid;
  grid-template-columns:180px 400px minmax(0,1fr); gap:1.4rem; align-items:start; }
.work-b .palette { position:sticky; top:1rem; padding:.85rem; }
.work-b .phonecol { position:static; }
#ctlPanel.pop { position:relative; transition:margin-top .15s ease; max-width:34rem; }
#ctlPanel.pop.pointing { border-color:var(--accent); box-shadow:0 12px 40px rgba(0,0,0,.35); }
#ctlPanel.pop.pointing::before { content:""; position:absolute; left:-9px; top:34px; width:16px; height:16px; background:var(--box);
  border-left:1px solid var(--accent); border-bottom:1px solid var(--accent); transform:rotate(45deg); }
details.more { margin-top:.2rem; }
@media (max-width:1099px) {
  .work-b { grid-template-columns:400px minmax(0,1fr); }
  .work-b .palette { grid-column:1 / -1; position:static; }
  .work-b .parts { flex-direction:row; flex-wrap:wrap; }
}
@media (max-width:860px) {
  .work-b { grid-template-columns:minmax(0,1fr); }
  .strip-in { grid-template-columns:1fr 1fr; }
  .strip-in .btn.big { grid-column:1 / -1; }
}

/* ---- F: toolbox and inspector ---- */
.work-f { max-width:88rem; margin:0 auto; padding:1rem 1.5rem 3rem; display:grid;
  grid-template-columns:200px 400px minmax(0,1fr); gap:1.2rem; align-items:start; }
.work-f .leftcol .panel { padding:.8rem; }
.layers { list-style:none; margin:0; padding:0; max-height:24rem; overflow:auto; }
.layers button { display:grid; grid-template-columns:24px minmax(0,1fr); column-gap:.45rem; width:100%; text-align:left; background:none;
  border:0; color:var(--fg); font:inherit; font-size:.85rem; line-height:1.25; padding:.3rem .35rem; border-radius:7px; cursor:pointer; }
.layers button svg { width:24px; height:24px; grid-row:span 2; align-self:center; color:#E6ECF2; }
.layers .ln { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; font-weight:600; }
.layers .lp { font-family:"IBM Plex Mono",monospace; font-size:.7rem; color:var(--muted); }
.layers button:hover { background:var(--code); }
.layers button.on { background:color-mix(in srgb, var(--accent) 16%, transparent); box-shadow:inset 0 0 0 1px var(--accent); }
.layers .none { color:var(--muted); font-size:.85rem; }
.seg.tabs { display:flex; margin-bottom:.9rem; }
.seg.tabs button { flex:1; }
#ctlBody[data-tab="point"] .sec:not([data-sec="point"]),
#ctlBody[data-tab="look"] .sec:not([data-sec="look"]),
#ctlBody[data-tab="size"] .sec:not([data-sec="size"]) { display:none; }
body.has-sel .remote-only { display:none; }
@media (max-width:1000px) {
  .work-f { grid-template-columns:400px minmax(0,1fr); }
  .work-f .leftcol { grid-column:1 / -1; display:grid; grid-template-columns:1fr 1fr; gap:1rem; }
  .work-f .leftcol .panel { margin:0; }
  .work-f .parts { flex-direction:row; flex-wrap:wrap; }
}
@media (max-width:860px) {
  .work-f { grid-template-columns:minmax(0,1fr); }
  .work-f .leftcol { grid-template-columns:1fr; }
}
"""

_HEAD = PAGE[:PAGE.index("<body>")]
_PHONE = PAGE[PAGE.index('  <div class="phonecol">'):PAGE.index('  <div class="side">')]
_DIALOGS_FOOT = PAGE[PAGE.index('<dialog class="appdlg" id="dlgPoint">'):]
_ADV = PAGE[PAGE.index('      <details id="advBox" class="adv">'):PAGE.index('      <details id="tplBox">')]
_GRID = """      <div class="row gridsz">
        <label class="f">Grid width<select id="gridCols"><option value="4">4 across</option><option value="5">5 across</option><option value="6">6 across</option></select></label>
        <label class="f">Grid height<select id="gridRows"></select></label>
      </div>
      <p class="help" id="gridNote" hidden>5 or 6 across needs Easy BACnet 1.6.0 or newer on the phone. Older versions squeeze the remote to 4 across.</p>
"""
_BG = """      <div class="f"><span class="help" style="margin:0">Background picture <span class="muted">(optional)</span></span>
        <div class="bgrow"><span class="bgthumb" id="bgThumb" hidden></span>
          <label class="btn" style="cursor:pointer">Choose picture<input type="file" id="bgFile" accept="image/*" hidden></label>
          <button type="button" class="btn" id="bgRemove" hidden>Remove</button>
          <label class="f" id="bgDimBox" hidden style="flex-direction:row;align-items:center;gap:.4rem">Darken <input type="range" id="bgDim" min="0" max="80" step="5"></label></div>
        <p class="help" id="bgNote" hidden>Pictures need Easy BACnet 1.6.0 or newer on the phone.</p>
      </div>
"""
_ADV = _GRID + _BG + _ADV
_FILES = PAGE[PAGE.index('      <div class="btns">\n        <button class="btn" id="dlFile">'):PAGE.index('    </section>\n  </div>\n</main>')]


# Tim picked F (2026-12-16): it is the designer. Set TRIALS = True to build the
# other layouts again (with a switcher in the header) for side-by-side tests.
TRIALS = False


def _header(on):
    links = [("Classic", "remote-designer.html", "classic"), ("B: phone first", "remote-designer-b.html", "b"),
             ("B3: quick toolbar", "remote-designer-b3.html", "b3"),
             ("F: toolbox", "remote-designer-f.html", "f")]
    sw = "".join('<a href="%s"%s>%s</a>' % (h, ' class="on"' if k == on else "", n) for n, h, k in links) if TRIALS else ""
    links = [(n, h.replace("remote-designer.html", "remote-designer-classic.html"), k) for n, h, k in links]
    return ('<header class="site">\n'
            '  <a class="home" href="../index.html"><img src="../icon.svg" alt="" width="26" height="26" style="border-radius:6px"><span>Easy BACnet</span></a>\n'
            '  <span class="muted">&middot; Remote Designer</span> <span class="beta">BETA</span>\n'
            + ('  <nav class="layouts" aria-label="Designer layouts">%s</nav>\n' if TRIALS else '%s')
            + '  <a class="getapp" href="%%(play)s" rel="noopener">Get the app</a>\n'
            '</header>\n') % sw


_DEVICE_FIELDS = """        <label class="f">Remote Name<input type="text" id="rName" maxlength="60" required aria-required="true"></label>
        <label class="f">Device ID (instance)<input type="number" id="rDev" min="0" max="4194302" placeholder="e.g. 1001"></label>
        <label class="f">Device name <small>(optional)</small><input type="text" id="rDevName" maxlength="80" placeholder="e.g. AHU-1"></label>
"""
_TEMPLATES = """<p class="help">Each template is a starting point. Check every point number against your device's points list before you use it.</p>
        <div class="templates" id="templates"></div>"""

PAGE_B = (_HEAD.replace("<title>Remote Designer (beta)", "<title>Remote Designer B (beta)").replace("</style>", LAYOUT_CSS + "</style>")
          + '<body data-layout="b">\n\n' + _header("b") + """
<section class="intro slim">
  <h1>Design a remote on the phone itself</h1>
  <p>Drag parts onto the phone. Tap any control and its settings open right beside it. When it looks right, get a code and type it into Easy BACnet: My Remotes &rarr; &#8942; &rarr; Get remote by code.</p>
</section>

<section class="strip">
  <div class="panel">
    <div class="strip-in">
""" + _DEVICE_FIELDS + """        <button class="btn primary big" id="stripGet">Get remote code</button>
    </div>
    <div class="strip-more">
""" + _ADV.replace('      <details id="advBox" class="adv">', '      <details id="advBox" class="adv">', 1) + """      <details id="tplBox" class="adv"><summary>Start from a template <small>rooftop unit, VAV, fan coil...</small></summary>
        """ + _TEMPLATES + """
      </details>
      <button class="btn" id="openCodes">Files and saved codes</button>
    </div>
  </div>
</section>

<main class="work-b">
  <aside class="panel palette">
    <h2 class="cap">Drag onto the phone</h2>
    <div class="parts" id="parts"></div>
    <p class="help" style="margin:.6rem 0 0">Or click one to add it in the next free spot.</p>
  </aside>
""" + _PHONE + """  <div class="popcol">
    <section class="panel pop" id="ctlPanel">
      <h2><span id="ctlTitle">Controls</span></h2>
      <div id="ctlBody"></div>
    </section>
  </div>
</main>

<dialog class="sitedlg" id="dlgCode">
  <h2>Your remote code</h2>
  <div id="codeArea"></div>
  <p class="msg" id="codeMsg" role="status"></p>
  <hr>
  <h2>Files and saved codes</h2>
  <p class="help">A remote file (.ebremote) also works with <b>Import remote</b> in the app.</p>
""" + _FILES + """  <div class="btns" style="justify-content:flex-end;margin-top:1rem"><button class="btn" id="dlgCodeClose">Close</button></div>
</dialog>

""" + _DIALOGS_FOOT.replace('<body>', ''))

F_CSS = r"""
/* ---- F (compact): one top bar, dense side columns, everything on one screen ---- */
body[data-layout="f"] header.site { padding:.55rem 1.2rem; }
.fbar { position:sticky; top:0; z-index:30; display:flex; align-items:center; gap:.55rem; flex-wrap:wrap; max-width:84rem;
  width:calc(100% - 2rem); margin:.6rem auto 0; padding:.45rem .6rem; background:var(--box); border:1px solid var(--line); border-radius:12px; }
.fbar .sep { width:1px; height:1.6rem; background:var(--line); }
.fbar .btn { padding:.38rem .7rem; font-size:.85rem; }
.fbar .seg button { padding:.36rem .65rem; font-size:.82rem; }
.fbar label.fl { display:flex; align-items:center; gap:.4rem; font-size:.78rem; color:var(--muted); font-weight:600; white-space:nowrap; }
.fbar label.fl input { padding:.36rem .55rem; font-size:.88rem; }
.fbar #rName { width:11rem; } .fbar #rDev { width:7.5rem; font-family:"IBM Plex Mono",monospace; }
.fbar .grow { flex:1; }
.fbar details.tpl { position:relative; }
.fbar details.tpl > summary { list-style:none; cursor:pointer; }
.fbar details.tpl > summary::-webkit-details-marker { display:none; }
.fbar details.tpl .pop { position:absolute; top:calc(100% + .4rem); right:0; width:30rem; max-width:90vw; background:var(--box);
  border:1px solid var(--accent); border-radius:12px; padding:.8rem; box-shadow:0 18px 50px rgba(0,0,0,.55); z-index:40; }
.work-f { max-width:84rem; width:calc(100% - 2rem); margin:0 auto; padding:.8rem 0 .8rem; display:grid;
  grid-template-columns:200px 384px minmax(0,1fr); gap:1rem; align-items:start; }
.work-f .leftcol { position:sticky; top:4rem; height:calc(100vh - 4.8rem); min-height:30rem; display:flex; flex-direction:column; }
.work-f .leftcol > .panel:nth-child(2) { flex:1; min-height:0; display:flex; flex-direction:column; }
.work-f .leftcol .lcode { margin-top:auto; padding:.6rem; background:var(--box); border:1px solid var(--accent); border-radius:12px; }
.work-f .leftcol .lcode .btn { width:100%; justify-content:center; padding:.55rem .4rem; font-size:.88rem; }
.work-f .leftcol .lcode p { margin:.4rem 0 0; font-size:.72rem; color:var(--muted); line-height:1.35; text-align:center; }
.work-f .leftcol .panel { padding:.6rem; margin-bottom:.7rem; }
.work-f .panel h2.cap { margin:0 0 .45rem; }
.work-f .parts { display:grid; grid-template-columns:1fr 1fr; gap:.3rem; }
.work-f .part { flex-direction:column; gap:.1rem; padding:.3rem .2rem .25rem; font-size:.72rem; text-align:center; align-items:center; }
.work-f .part svg { width:24px; height:24px; }
.work-f .layers { flex:1; min-height:4rem; max-height:none; overflow:auto; }
.work-f .layers button { grid-template-columns:18px minmax(0,1fr) auto; padding:.22rem .3rem; font-size:.8rem; align-items:center; }
.work-f .layers button svg { width:18px; height:18px; grid-row:auto; }
.work-f .layers .lp { font-size:.68rem; }
.work-f .phonecol { position:sticky; top:4rem; }
.work-f .preview-note { margin-top:.4rem; }
body[data-layout="f"] .app { min-height:560px; }
body[data-layout="f"] .app .hint, body[data-layout="f"] #addBtn { display:none; }
body[data-layout="f"] .app .grid { margin-top:10px; }
body[data-layout="f"]:not(.has-sel) #ctlPanel { display:none; }
.work-f .insp .panel { padding:.75rem .85rem; margin-bottom:.7rem; }
.work-f .insp .panel h2 { font-size:.98rem; margin-bottom:.55rem; }
.work-f .insp .row { grid-template-columns:repeat(auto-fit, minmax(8.5rem, 1fr)); gap:.45rem .55rem; margin-bottom:.5rem; }
.work-f .insp label.f { font-size:.74rem; gap:.15rem; }
.work-f .insp input[type=text], .work-f .insp input[type=number], .work-f .insp select { padding:.36rem .5rem; font-size:.88rem; }
.work-f .insp .help { font-size:.78rem; margin:.05rem 0 .45rem; }
.work-f .insp .btn { padding:.4rem .75rem; font-size:.84rem; }
.work-f .insp .seg.tabs { margin-bottom:.6rem; }
.work-f .insp .seg.tabs button { padding:.35rem; }
.work-f .insp .st { margin-bottom:.3rem; } .work-f .insp .st .stn { padding:.32rem 0; } .work-f .insp .st .stb button { width:1.8rem; height:1.8rem; }
.work-f .insp .presets button { font-size:.74rem; padding:.2rem .55rem; }
.work-f .insp .codeout .code { font-size:1.6rem; }
.work-f .insp details.adv { margin:.2rem 0 .3rem; }
/* inspector: wide -> Point | Look + Size side by side, no tabs */
.work-f .insp { container-type:inline-size; }
.sech { display:none; font-family:"IBM Plex Mono",monospace; font-size:.7rem; font-weight:600; letter-spacing:.12em; text-transform:uppercase;
  color:var(--muted); margin:0 0 .5rem; padding-bottom:.3rem; border-bottom:1px solid var(--line); }
#ctlTitle { display:flex; align-items:center; gap:.45rem; flex-wrap:wrap; min-width:0; }
#ctlTitle .tic { width:26px; height:26px; flex:none; color:#E6ECF2; background:#0E1216; border-radius:7px; padding:2px; }
#ctlTitle .tname { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; max-width:18rem; }
.kindtag.mono { font-family:"IBM Plex Mono",monospace; color:var(--accent); border-color:color-mix(in srgb, var(--accent) 45%, var(--line)); }
@container (min-width: 520px) {
  #ctlBody { display:grid; grid-template-columns:minmax(0,1.35fr) minmax(0,1fr); column-gap:1.4rem;
    grid-template-areas:"point look" "size look" "act act" "msg msg"; align-items:start; }
  #ctlBody .seg.tabs { display:none; }
  #ctlBody .sec { display:block !important; }
  #ctlBody .sec[data-sec="point"] { grid-area:point; }
  #ctlBody .sec[data-sec="look"] { grid-area:look; }
  #ctlBody .sec[data-sec="size"] { grid-area:size; margin-top:.8rem; }
  #ctlBody > .btns { grid-area:act; border-top:1px solid var(--line); padding-top:.6rem; margin-top:.3rem !important; }
  #ctlBody > #ctlMsg { grid-area:msg; }
  .sech { display:block; }
  .work-f .insp .sec[data-sec="point"] .row { grid-template-columns:repeat(auto-fit, minmax(6.6rem, 1fr)); }
  .work-f .insp .sec[data-sec="point"] .row:nth-of-type(2) { grid-template-columns:minmax(0,1.8fr) minmax(0,1fr) minmax(0,.9fr); }
  .rgrid { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1.15fr); gap:1.4rem; }
}
.work-f .insp .sec[data-sec="look"] .row { grid-template-columns:1fr; }
.work-f .insp div.f { display:flex; flex-direction:column; gap:.25rem; }
.work-f .insp div.f > .help { font-size:.74rem; font-weight:600; }
.work-f .insp .seg { flex-wrap:nowrap; }
.work-f .insp .swatches { gap:.3rem; }
.work-f .insp .sw { width:1.45rem; height:1.45rem; }
.work-f .insp .stfoot { display:flex; gap:.5rem; align-items:center; }
.work-f .insp .stfoot .presel { flex:1; min-width:0; }
.work-f .insp .tip { color:var(--muted); font-size:.82rem; margin:0 0 .7rem; padding:.45rem .65rem; border:1px dashed var(--line); border-radius:9px; }
.work-f .insp .codeout { padding-top:0; }
/* Remote Name and Device ID still empty: make them the obvious next step */
.fbar #rName:invalid { border-color:var(--accent); box-shadow:0 0 0 1px var(--accent); }
.fbar #rDev:placeholder-shown { border-color:var(--accent); box-shadow:0 0 0 1px var(--accent); }
.fbar .btn.primary { box-shadow:0 4px 14px color-mix(in srgb, var(--accent) 30%, transparent); }
/* toolbox parts: a little lift on hover */
.work-f .part { transition:transform .08s ease, border-color .08s; }
.work-f .part:hover { transform:translateY(-1px); }
@media (max-width:1080px) {
  .work-f { grid-template-columns:384px minmax(0,1fr); }
  .work-f .leftcol { grid-column:1 / -1; position:static; height:auto; min-height:0; display:grid; grid-template-columns:auto 1fr; gap:.7rem; }
  .work-f .leftcol .lcode { position:fixed; left:12px; bottom:12px; z-index:50; padding:.35rem; box-shadow:0 10px 30px rgba(0,0,0,.5); }
  .work-f .leftcol .lcode p { display:none; }
  .work-f .parts { grid-template-columns:repeat(7, 4.2rem); }
  .work-f .layers { max-height:9rem; }
  .fbar { gap:.4rem; } .fbar #rName { width:8.5rem; } .fbar #rDev { width:6.5rem; } .fbar .sep { display:none; }
}
@media (max-width:820px) {
  .work-f { grid-template-columns:minmax(0,1fr); }
  .work-f .leftcol { grid-template-columns:1fr; }
  .work-f .parts { grid-template-columns:repeat(4, 1fr); }
  .work-f .phonecol { position:static; }
  .fbar { position:static; }
}
"""

_PHONE_F = re.sub(r'    <div class="toolbar">.*?\n    </div>\n', '', _PHONE, count=1, flags=re.S)

PAGE_F = (_HEAD.replace("<title>Remote Designer (beta)", "<title>Remote Designer F (beta)").replace("</style>", LAYOUT_CSS + F_CSS + "</style>")
          + '<body data-layout="f">\n\n' + _header("f") + """
<div class="fbar" role="toolbar" aria-label="Remote">
  <button class="btn" id="undo" title="Undo (Ctrl+Z)">&#8630;</button><button class="btn" id="redo" title="Redo (Ctrl+Y)">&#8631;</button>
  <span class="sep"></span>
  <div class="seg" role="group" aria-label="Mode"><button id="modeEdit" class="on">Edit</button><button id="modeTry">Try it</button></div>
  <div class="seg" role="group" aria-label="Theme"><button id="thDark" class="on">Dark</button><button id="thLight">Light</button></div>
  <span class="sep"></span>
  <label class="fl">Remote Name<input type="text" id="rName" maxlength="60" required aria-required="true"></label>
  <label class="fl">Device ID<input type="number" id="rDev" min="0" max="4194302" placeholder="e.g. 1001"></label>
  <span class="grow"></span>
  <details class="tpl" id="tplBox"><summary class="btn">Templates &#9662;</summary><div class="pop">
    """ + _TEMPLATES + """
  </div></details>
  <button class="btn primary" id="stripGet">Get remote code</button>
</div>

<main class="work-f">
  <aside class="leftcol">
    <section class="panel">
      <h2 class="cap">Toolbox</h2>
      <div class="parts" id="parts" title="Drag onto the phone, or click to add"></div>
    </section>
    <section class="panel">
      <h2 class="cap">Controls</h2>
      <ul class="layers" id="layers"></ul>
    </section>
    <div class="lcode">
      <button class="btn primary" id="leftGet" type="button">Get remote code</button>
      <p>Type the code into the app to download this remote.</p>
    </div>
  </aside>
""" + _PHONE_F + """  <div class="insp">
    <section class="panel" id="ctlPanel">
      <h2><span id="ctlTitle">Inspector</span></h2>
      <div id="ctlBody"></div>
    </section>
    <section class="panel remote-only" id="remotePanel">
      <div class="rgrid">
        <div>
          <h2>Remote</h2>
          <div class="row">
            <label class="f">Device name <small>(optional)</small><input type="text" id="rDevName" maxlength="80" placeholder="e.g. AHU-1"></label>
          </div>
""" + _ADV + """        </div>
        <div>
          <h2>Remote code</h2>
          <div id="codeArea"></div>
          <p class="msg" id="codeMsg" role="status"></p>
        </div>
      </div>
    </section>
    <section class="panel remote-only">
      <details><summary class="cap">Files and saved codes</summary>
      <p class="help" style="margin-top:.5rem">A remote file (.ebremote) also works with <b>Import remote</b> in the app.</p>
""" + _FILES + """      </details>
    </section>
  </div>
</main>

""" + _DIALOGS_FOOT)

B3_CSS = r"""
/* ---- B3: quick toolbar + dock + drawer ---- */
.work-b3 { max-width:88rem; margin:0 auto; padding:1rem 1.5rem 3rem; display:grid;
  grid-template-columns:minmax(0,1fr) 400px minmax(0,1fr); gap:1.6rem; align-items:start; }
.work-b3 .phonecol { position:relative; top:auto; grid-column:2; }
.work-b3 .sidecol { grid-column:3; }
body[data-layout="b3"] #addBtn { display:none; }
.dock { display:flex; justify-content:space-between; gap:2px; margin:12px 12px 14px; padding:6px 4px; border-radius:14px;
  background:var(--surface); border:1px solid var(--outline); }
.app:not(.editing) .dock { display:none; }
.dock .part { flex:1; flex-direction:column; gap:2px; padding:5px 0 4px; border:0; background:none; border-radius:10px;
  color:var(--variant); font-family:Roboto,sans-serif; font-size:10.5px; font-weight:500; text-align:center; align-items:center; min-width:0; }
.dock .part:hover { background:var(--tile); color:var(--onsurface); }
.dock .part svg { width:26px; height:26px; color:var(--onsurface); }
.dock .part span { white-space:nowrap; }
.qbar { position:absolute; z-index:20; background:#0b0d10; border:1px solid var(--accent); border-radius:12px; padding:5px;
  box-shadow:0 12px 34px rgba(0,0,0,.6); width:max-content; max-width:calc(100vw - 16px); }
.qbar .qrow { flex-wrap:wrap; row-gap:4px; }
.qbar .qrow { display:flex; align-items:center; gap:4px; }
.qbar .qrow.qsws { padding:6px 2px 2px; flex-wrap:wrap; }
.qbar input, .qbar select { font:inherit; font-size:.82rem; color:var(--fg); background:var(--code); border:1px solid var(--line);
  border-radius:8px; padding:.32rem .45rem; width:auto; }
.qbar input[data-q="label"] { width:7.6rem; }
.qbar input[data-q="objectInstance"] { width:4.6rem; font-family:"IBM Plex Mono",monospace; }
.qbar select[data-q="objectType"] { font-family:"IBM Plex Mono",monospace; }
.qbar input.bad { border-color:var(--err); }
.qbar button { font:inherit; font-size:.85rem; color:var(--fg); background:var(--code); border:1px solid var(--line); border-radius:8px;
  height:2rem; min-width:2rem; padding:0 .45rem; cursor:pointer; }
.qbar button:hover { border-color:var(--accent); }
.qbar button.x { color:var(--err); }
.qbar button.more { color:var(--accent); font-weight:700; white-space:nowrap; }
.qbar button.more.on { background:var(--accent); color:#14171a; }
.qbar .qdot { width:1.55rem; min-width:1.55rem; height:1.55rem; border-radius:50%; padding:0; border:2px solid #0b0d10; box-shadow:0 0 0 1px var(--line); }
.qbar .qdot.on { box-shadow:0 0 0 2px var(--accent); }
.qbar .qsw { width:1.6rem; min-width:1.6rem; height:1.6rem; border-radius:50%; padding:0; border:2px solid transparent; }
.qbar .qsw.on { border-color:var(--fg); }
.qbar .vs { width:1px; height:22px; background:var(--line); margin:0 2px; }
.qbar .qmsg { font-size:.78rem; color:var(--err); padding:0 .3rem; }
.qbar .qmsg:empty { display:none; }
.helpcol .panel ul { margin:.3rem 0 0; padding-left:1.1rem; color:var(--muted); font-size:.9rem; }
.helpcol .panel li { margin:.25rem 0; }
.sidecol #ctlPanel { display:none; border-color:var(--accent); }
body.drawer-open .sidecol #ctlPanel { display:block; animation:slidein .18s ease; }
body.drawer-open .sidecol .helpcard { display:none; }
@keyframes slidein { from { opacity:0; transform:translateX(16px); } to { opacity:1; transform:none; } }
@media (max-width:1250px) { .work-b3 { grid-template-columns:400px minmax(0,1fr); } .work-b3 .phonecol { grid-column:1; } .work-b3 .sidecol { grid-column:2; } .work-b3 .helpcol { display:none; } }
@media (max-width:860px) { .work-b3 { grid-template-columns:minmax(0,1fr); } .work-b3 .phonecol, .work-b3 .sidecol { grid-column:1; } }
"""

_PHONE_B3 = _PHONE.replace('<button class="addbtn" id="addBtn">Add Control</button>',
                           '<div class="dock" id="parts"></div>\n        <button class="addbtn" id="addBtn">Add Control</button>')
_PHONE_B3 = _PHONE_B3.replace('<p class="preview-note" id="previewNote">',
                              '<div class="qbar" id="qbar" hidden></div>\n    <p class="preview-note" id="previewNote">')

PAGE_B3 = (_HEAD.replace("<title>Remote Designer (beta)", "<title>Remote Designer B3 (beta)").replace("</style>", LAYOUT_CSS + B3_CSS + "</style>")
           + '<body data-layout="b3">\n\n' + _header("b3") + """
<section class="intro slim">
  <h1>Tap a control, change it right there</h1>
  <p>Drag a part up from the dock at the bottom of the phone (or tap it). Tap any control and a small toolbar pops up right above it: name, point, colour, width. <b>More</b> opens every other setting. When it looks right, get a code and type it into Easy BACnet: My Remotes &rarr; &#8942; &rarr; Get remote by code.</p>
</section>

<section class="strip">
  <div class="panel">
    <div class="strip-in">
""" + _DEVICE_FIELDS + """        <button class="btn primary big" id="stripGet">Get remote code</button>
    </div>
    <div class="strip-more">
""" + _ADV + """      <details id="tplBox" class="adv"><summary>Start from a template <small>rooftop unit, VAV, fan coil...</small></summary>
        """ + _TEMPLATES + """
      </details>
      <button class="btn" id="openCodes">Files and saved codes</button>
    </div>
  </div>
</section>

<main class="work-b3">
  <div class="helpcol"></div>
""" + _PHONE_B3 + """  <div class="sidecol">
    <section class="panel helpcard">
      <h2>How it works</h2>
      <ul>
        <li><b>Add:</b> drag a part from the dock onto an empty spot, or tap it to drop it in the next free spot.</li>
        <li><b>Change:</b> tap a control. The toolbar above it sets the name, point (type and instance), colour and width.</li>
        <li><b>Everything else:</b> press <b>More</b> on the toolbar (states, priority, step, style, size).</li>
        <li><b>Move:</b> drag a control on the phone, or use the arrow keys. <span class="kbd">Del</span> removes it, <span class="kbd">Ctrl+Z</span> undoes.</li>
        <li><b>Try it</b> above the phone shows how the remote behaves. Nothing is sent to any device.</li>
      </ul>
    </section>
    <section class="panel" id="ctlPanel">
      <h2><span id="ctlTitle">Controls</span></h2>
      <div id="ctlBody"></div>
    </section>
  </div>
</main>

<dialog class="sitedlg" id="dlgCode">
  <h2>Your remote code</h2>
  <div id="codeArea"></div>
  <p class="msg" id="codeMsg" role="status"></p>
  <hr>
  <h2>Files and saved codes</h2>
  <p class="help">A remote file (.ebremote) also works with <b>Import remote</b> in the app.</p>
""" + _FILES + """  <div class="btns" style="justify-content:flex-end;margin-top:1rem"><button class="btn" id="dlgCodeClose">Close</button></div>
</dialog>

""" + _DIALOGS_FOOT)

PAGE_CLASSIC = PAGE.replace('      <details id="advBox" class="adv">', _GRID + '      <details id="advBox" class="adv">', 1).replace("</style>", LAYOUT_CSS + "</style>").replace(
    PAGE[PAGE.index('<header class="site">'):PAGE.index('</header>') + len('</header>\n')], _header("classic"))


def build(write):
    """Writes the pages; returns (sitemap paths, llms.txt lines). Beta: not in the sitemap."""
    # Version the script by its content, so a new page never runs an old cached script.
    import hashlib, os
    js = os.path.join(os.path.dirname(os.path.abspath(__file__)), "js", "remote-designer.js")
    ver = hashlib.sha256(open(js, "rb").read()).hexdigest()[:10] if os.path.exists(js) else "1"
    pages = ((SLUG + "-classic", PAGE_CLASSIC), (SLUG + "-b", PAGE_B), (SLUG + "-b3", PAGE_B3), (SLUG + "-f", PAGE_F)) if TRIALS else ()
    for slug, page in ((SLUG, PAGE_F.replace("Remote Designer F (beta)", "Remote Designer (beta)")),) + pages:
        write(slug + ".html", page.replace("%(play)s", PLAY).replace("%(api)s", API_PROD)
              .replace('src="../js/remote-designer.js"', 'src="../js/remote-designer.js?v=%s"' % ver))
    return [], []


if __name__ == "__main__":
    # Stand-alone build of just this page: python remote_designer.py
    import os
    here = os.path.dirname(os.path.abspath(__file__))

    def _write(rel, text):
        os.makedirs(os.path.dirname(os.path.join(here, rel)), exist_ok=True)
        with open(os.path.join(here, rel), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    build(_write)
    print("wrote", SLUG + ".html")
