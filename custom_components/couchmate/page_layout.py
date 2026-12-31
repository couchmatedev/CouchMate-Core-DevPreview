"""Shared visual shell for the local Core administration pages."""
from __future__ import annotations

from base64 import b64encode
from html import escape
from pathlib import Path


def _brand_markup() -> str:
    """Embed the local dark logo once, without an extra HA route or auth token."""
    try:
        logo = Path(__file__).with_name("brand").joinpath("dark_logo.png").read_bytes()
    except OSError:
        # An incomplete manual install must not prevent Core from starting.
        return '<div class="eyebrow">CouchMate Core Dev Preview</div>'
    return (
        '<img class="core-logo" alt="CouchMate" width="108" height="108" '
        f'src="data:image/png;base64,{b64encode(logo).decode("ascii")}">'
        '<div class="eyebrow">Core Dev Preview</div>'
    )


# HA loads the integration module in its import executor. All pages are
# assembled here at import time, so async view handlers never read a file.
_BRAND = _brand_markup()


PAGE_STYLES = """
:root {
  color-scheme: dark;
  --bg: #0f1416;
  --surface: #171d20;
  --surface2: #20282c;
  --card: var(--surface);
  --card2: var(--surface2);
  --muted: #a7b1b6;
  --accent: #35c5b6;
  --accent-rgb: 53,197,182;
  --line: #39464c;
  --danger: #ff9b9b;
  --ok: #79d8a8;
  --warning: #ffd88a;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  background: var(--bg);
  color: #f5f7f7;
  font-family: -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
}
.wrap { max-width: 1480px; margin: auto; padding: 38px 50px 86px; }
.top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 28px;
  position: sticky;
  top: 0;
  z-index: 5;
  padding: 0 0 24px;
  background: linear-gradient(var(--bg) 88%,transparent);
}
.page-heading {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  min-width: 0;
  align-items: center;
}
.page-heading > :not(.core-logo) { grid-column: 2; }
.core-logo { grid-column: 1; grid-row: 1 / 4; margin-right: 18px; }
.eyebrow {
  color: var(--accent);
  font-weight: 750;
  letter-spacing: .04em;
  text-transform: uppercase;
  font-size: 13px;
}
h1 { font-size: 40px; line-height: 1.08; margin: 8px 0 10px; }
h2 { font-size: 28px; margin: 0 0 20px; }
h3 { font-size: 19px; margin: 0; }
.sub { color: var(--muted); font-size: 17px; line-height: 1.45; }
.section { margin-top: 46px; }
.top-actions { display: flex; flex-direction: column; align-items: flex-end; gap: 14px; }
.nav {
  display: flex;
  gap: 8px;
  background: #101719;
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 6px;
}
.nav a {
  color: var(--muted);
  text-decoration: none;
  padding: 11px 15px;
  border-radius: 11px;
  font-weight: 700;
  text-align: center;
  white-space: nowrap;
}
.nav a:hover { background: var(--surface); color: #fff; }
.nav a[aria-current="page"] { background: var(--surface2); color: #fff; }
.button, button.primary {
  border: 0;
  border-radius: 14px;
  padding: 13px 17px;
  font: inherit;
  font-weight: 750;
  cursor: pointer;
  background: var(--accent);
  color: #071411;
}
.button:disabled, button.primary:disabled { opacity: .48; cursor: not-allowed; }
.button:focus-visible, button.primary:focus-visible, .nav a:focus-visible {
  outline: 3px solid var(--accent);
  outline-offset: 3px;
}
.core-load:not([hidden]) ~ * { display: none !important; }
.core-load {
  max-width: 720px;
  margin: 12px auto;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 20px;
  padding: clamp(18px, 4vw, 32px);
}
.core-load h2 { font-size: clamp(21px, 4vw, 26px); margin: 0; }
.core-load p { margin: 10px 0 0; }
.core-load p:empty { display: none; }
.core-load-actions:not([hidden]) { display: flex; flex-wrap: wrap; gap: 12px; margin-top: 22px; }
.core-load .button { text-decoration: none; text-align: center; min-height: 44px; }
.core-load a:not([hidden]) + button { background: var(--surface2); color: inherit; border: 1px solid var(--line); }
@media (max-width: 540px) {
  .core-load-actions .button { width: 100%; }
}
@media (max-width: 1200px) {
  .top { flex-direction: column; gap: 22px; }
  .top-actions { width: 100%; flex-direction: row; flex-wrap: wrap; align-items: center; justify-content: space-between; }
}
@media (max-width: 840px) {
  .wrap { padding: 26px 18px 70px; }
  .core-logo { grid-row: 1 / 3; width: 76px; height: 76px; margin-right: 12px; }
  .page-heading > .sub { grid-column: 1 / -1; margin-top: 10px; }
  h1 { font-size: clamp(26px, 8vw, 32px); margin-bottom: 0; text-wrap: balance; }
}
@media (max-width: 760px) {
  .top { position: static; }
  .top-actions { flex-direction: column; align-items: stretch; gap: 12px; }
  .nav:has([data-core-section="studio"]) { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .nav a { flex: 1; min-width: 0; padding: 11px 6px; white-space: normal; overflow-wrap: anywhere; }
}
@media (max-width: 390px) {
  .nav { gap: 4px; padding: 4px; }
  .nav a { font-size: 14px; padding-inline: 3px; }
}
"""

_LOAD_NOTICE = """
<section class="core-load" id="coreLoad" aria-labelledby="coreLoadTitle">
  <div role="status" aria-live="polite" aria-atomic="true">
    <h2 id="coreLoadTitle">Einstellungen werden geladen …</h2>
    <p class="sub" id="coreLoadHelp"></p>
  </div>
  <div class="core-load-actions" hidden>
    <a class="button" href="/" target="_blank" rel="noopener noreferrer">Home Assistant öffnen</a>
    <button class="button" type="button">Erneut versuchen</button>
  </div>
</section>
"""

_LOAD_SCRIPT = r"""
// Only retry the initial read. Never refresh an editor or replay a write.
function loadCorePage(url, apply) {
    const notice = document.getElementById('coreLoad');
    const actions = notice.querySelector('.core-load-actions');
    const retry = actions.querySelector('button');
    const listeners = new AbortController();
    const options = {signal: listeners.signal};
    let loading = false;
    let deniedSession = null;
    function show(title, help, login = false) {
        notice.querySelector('h2').textContent = title;
        notice.querySelector('p').textContent = help;
        actions.querySelector('a').hidden = !login;
        actions.hidden = false;
    }
    async function attempt() {
        if (loading || notice.hidden) return;
        loading = true;
        deniedSession = null;
        retry.disabled = true;
        retry.textContent = 'Wird geladen …';
        const headers = auth();
        let response;
        try {
            response = await fetch(url, {headers, cache:'no-store'});
            if (response.status === 401 || response.status === 403) {
                deniedSession = headers.Authorization || '';
                if (response.status === 401) {
                    show('In Home Assistant anmelden',
                         'Die Kopplung der Companion App meldet dich in Safari nicht an. Öffne Home Assistant in diesem Browser, melde dich als Administrator an und kehre zu diesem Tab zurück.', true);
                } else {
                    show('Administratorrechte erforderlich',
                         'Für diese Einstellungen brauchst du ein Home-Assistant-Konto mit Administratorrechten. Wechsle in Home Assistant das Konto und kehre zu diesem Tab zurück.', true);
                }
                return;
            }
            if (!response.ok) {
                show('Einstellungen nicht verfügbar', `Home Assistant antwortet mit HTTP ${response.status}. Prüfe, ob CouchMate Core geladen ist.`);
                return;
            }
            apply(await response.json());
            notice.hidden = true;
            listeners.abort();
        } catch {
            if (!response) show('Home Assistant nicht erreichbar', 'Prüfe deine Netzwerkverbindung und ob Home Assistant erreichbar ist.');
            else show('Einstellungen konnten nicht geladen werden', 'Prüfe, ob CouchMate Core in Home Assistant geladen ist.');
        } finally {
            retry.disabled = false;
            retry.textContent = 'Erneut versuchen';
            loading = false;
            // Login in the other tab can finish while this request is pending.
            if (deniedSession !== null) resume();
        }
    }
    function resume() {
        if (document.hidden || deniedSession === null) return;
        const current = auth().Authorization;
        if (current && current !== deniedSession) attempt();
    }
    retry.addEventListener('click', attempt, options);
    window.addEventListener('focus', resume, options);
    window.addEventListener('storage', event => { if (event.key === 'hassTokens') resume(); }, options);
    document.addEventListener('visibilitychange', resume, options);
    attempt();
}
"""

_BROWSER_CONFIG = r"""
const auth=()=>{try{const t=JSON.parse(localStorage.getItem('hassTokens')||'{}');return t.access_token?{'Authorization':'Bearer '+t.access_token}:{} }catch(e){return {}}};
async function api(url,options={}){options.headers={...(options.headers||{}),...auth()};const r=await fetch(url,options);if(r.status===401||r.status===403)throw new Error('AUTH');if(!r.ok)throw new Error('HTTP '+r.status);return r}
const configRoute=()=>new URL(location.href);
const pushConfigRoute=url=>history.pushState({},'',url);
const reloadConfig=()=>location.reload();
"""

_COMPANION_STYLES = """
/* WebKit sits below the native title bar. Keep the editor in reach on a phone. */
.wrap { max-width: 1080px; padding: 12px 16px 98px; }
.top { position: static; flex-direction: row; align-items: center; gap: 12px; padding: 0; }
.core-logo { width: 52px; height: 52px; margin: 0; }
.page-heading > :not(.core-logo) { display: none; }
.top-actions { flex: 1; min-width: 0; display: block; }
.nav { padding: 4px; gap: 4px; }
.nav a { flex: 1 1 auto; padding: 12px 5px; font-size: 15px; }
#save { position: fixed; z-index: 6; left: 16px; right: 16px; bottom: 12px;
  margin: auto; width: calc(100% - 32px); max-width: 1048px; min-height: 48px;
  box-shadow: 0 0 0 12px var(--bg), 0 0 24px 12px var(--bg); }
body:has(.core-load:not([hidden])) #save { visibility: hidden; }
.toast { z-index: 7; bottom: 88px; }
.config-tabs { top: 0; gap: 4px; padding: 5px; border-radius: 16px; margin: 14px 0 0; }
.config-tabs button { font-size: 14px; padding: 6px 4px; min-height: 44px; }
.section { margin-top: 20px; }
.config-panel { padding: 16px; margin-bottom: 16px; }
.crumb { margin: 6px 0 16px; }
@media(max-width:760px) {
  .config-tabs { grid-template-columns: repeat(4,minmax(0,1fr)); }
  .config-tabs button:nth-child(-n+3) { grid-column: span 2; }
  .config-tabs [data-config-tab="energy"] { grid-column: span 1; }
  .list-toolbar { gap: 10px; }
}
@media(max-height:500px) { .config-tabs { position: static; } }
"""

_COMPANION_CONFIG = r"""
// WebKit receives a document and the results of these two specific operations.
// Only the app can construct a URL, authorize the request or choose the method.
const sendToCompanion=message=>window.webkit.messageHandlers.couchmate.postMessage(message);
let routeInApp=new URL(document.baseURI);
const configRoute=()=>new URL(routeInApp);
const pushConfigRoute=url=>{routeInApp=url};
const reloadConfig=()=>sendToCompanion({action:'reload'});
window.couchMateHasChanges=()=>!!data && savedSelection!==undefined && JSON.stringify(buildSelectionModel())!==savedSelection;
async function api(url,options) {
    if(url!=='/api/couchmate/configurator/save'||options.method!=='POST')throw new Error('Ungültige Aktion');
    let response;
    try { response=await sendToCompanion({action:'save',body:options.body}); }
    catch(error) {
        if(error.message.includes('409'))throw new Error('HTTP 409');
        throw new Error('Prüfe die Verbindung zum Core und versuche es erneut.');
    }
    return {json:async()=>JSON.parse(response)};
}
function loadCorePage(_,apply) {
    const notice=document.getElementById('coreLoad');
    const actions=notice.querySelector('.core-load-actions');
    const retry=actions.querySelector('button');
    async function read() {
        if(retry.disabled)return;
        retry.disabled=true;
        try {
            const result=await sendToCompanion({action:'load'});
            apply(JSON.parse(result));
            notice.hidden=true;
        } catch {
            notice.querySelector('h2').textContent='Einstellungen nicht verfügbar';
            notice.querySelector('p').textContent='Prüfe die Verbindung zum Core und versuche es erneut.';
            actions.hidden=false;
        } finally { retry.disabled=false; }
    }
    retry.onclick=read;
    read();
}
"""

_PAGES = {
    "configurator": ("Geräte & Funktionen", "Räume, Quellen und Funktionen"),
    "studio": ("TV-Studio", "Das Layout für jeden Raum auf dem Apple TV gestalten."),
    "flow": ("Flow-Leiste", "Vorschläge und eigene Inhalte unter der Hero Card"),
    "management": (
        "Apple TVs & Design",
        "Gemeinsame Einstellungen bleiben lokal in deinem Home Assistant.",
    ),
}


def render_page(document: str, section: str, *, companion: bool = False) -> str:
    """Apply the same header and styles without changing each page's controls."""
    title, description = _PAGES[section]
    links = "".join(
        f'<a href="{href}" data-core-section="{key}"'
        + (' aria-current="page"' if key == section else "")
        + f'>{escape(label)}</a>'
        for key, (label, _) in _PAGES.items()
        if not companion or key in ("configurator", "flow")
        for href in [f"/couchmate/configurator?section={key}" if key in ("flow", "studio") else f"/couchmate/{key}"]
    )
    action = (
        '<button id="save" class="primary" type="button" disabled>Auswahl speichern</button>'
        if section in ("configurator", "flow")
        else ""
    )
    header = (
        '<header class="top"><div class="page-heading">'
        f'{_BRAND}'
        f'<h1 id="pageTitle">{escape(title)}</h1><div id="pageDescription" class="sub">{escape(description)}</div>'
        '</div><div class="top-actions"><nav class="nav" aria-label="Core-Bereiche">'
        f'{links}</nav>{action}</div></header>'
    )
    notice = _LOAD_NOTICE
    if companion:
        # A local, self-contained WebKit document. No HA login or external sites.
        notice = "\n".join(line for line in notice.splitlines() if 'href="/"' not in line)
        document = document.replace(
            "<head>", """<head><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; form-action 'none'; frame-src 'none'; base-uri 'none'">""", 1
        )
    styles = PAGE_STYLES + (_COMPANION_STYLES if companion else "")
    return document.replace(
        "<!--CORE_PAGE_STYLES-->", f"<style>{styles}</style>"
    ).replace("<!--CORE_PAGE_HEADER-->", header + notice).replace(
        "/*CORE_PAGE_LOAD*/", "" if companion else _LOAD_SCRIPT
    ).replace(
        "/*CORE_CONFIG_TRANSPORT*/", _COMPANION_CONFIG if companion else _BROWSER_CONFIG
    )
