"""CouchMate pairing, profile, and room-design management page."""
from __future__ import annotations

from aiohttp import web
from homeassistant.components.http import HomeAssistantView

from .page_layout import render_page


class CouchMateManagementView(HomeAssistantView):
    """Serve a small authenticated-by-API management application."""

    url = "/couchmate/management"
    name = "couchmate:management"
    requires_auth = False

    async def get(self, request: web.Request) -> web.Response:
        return web.Response(
            text=HTML,
            content_type="text/html",
            headers={"Cache-Control": "no-store"},
        )


async def async_setup_management(hass) -> None:
    hass.http.register_view(CouchMateManagementView())


HTML = r'''<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CouchMate Core Dev Preview – Apple TVs & Design</title><style>
.section-head{display:flex;align-items:end;justify-content:space-between;gap:20px;margin-bottom:18px}.panel,.card{background:var(--surface);border:1px solid var(--line);border-radius:24px}.panel{padding:24px}.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(285px,1fr));gap:18px}.card{overflow:hidden}.card-body{padding:21px}.card-top{display:flex;justify-content:space-between;gap:15px;align-items:flex-start}.badge{display:inline-flex;align-items:center;gap:7px;margin-top:12px;padding:6px 10px;border-radius:999px;background:#101719;color:var(--accent);font-size:13px}.badge.area{background:#17312d}.badge.home{color:#d5e4e1}.badge.generated{color:var(--muted)}.row{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.form{display:grid;grid-template-columns:minmax(220px,1fr) minmax(220px,1fr) auto;gap:12px}.field,select{width:100%;background:#101719;color:#fff;border:1px solid var(--line);border-radius:14px;padding:13px 14px;font:inherit}.button.secondary{background:var(--surface2);color:#fff;border:1px solid var(--line)}.button.danger{background:transparent;color:var(--danger);border:1px solid #6b4448}.button:focus-visible,.nav a:focus-visible,.field:focus-visible,select:focus-visible,.file:focus-visible+.button{outline:3px solid var(--accent);outline-offset:3px}.client{display:grid;grid-template-columns:minmax(240px,1fr) minmax(240px,360px) auto;gap:18px;align-items:center;padding:18px 0;border-top:1px solid var(--line)}.client:first-child{border-top:0;padding-top:0}.client:last-child{padding-bottom:0}.pairing-heading{display:flex;align-items:center;gap:11px;flex-wrap:wrap}.count-badge{display:inline-grid;place-items:center;min-width:30px;height:30px;padding:0 9px;border-radius:999px;background:#173b35;color:var(--accent);font-size:14px;font-weight:800}.pairing-meta{min-height:22px;text-align:right;color:var(--muted);font-size:14px}.pairing-list{display:grid;gap:14px}.pairing-card{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:24px;align-items:center;border:1px solid var(--line);border-radius:19px;background:#13191c;padding:21px}.pairing-card[aria-busy="true"]{opacity:.7}.pairing-top{display:flex;align-items:flex-start;gap:14px}.pairing-icon{display:grid;place-items:center;flex:0 0 auto;width:46px;height:46px;border-radius:14px;background:#17312d;color:var(--accent);font-size:22px}.pairing-code-row{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-top:10px}.pairing-code{display:inline-block;color:#fff;background:#0b1012;border:1px solid #445259;border-radius:10px;padding:7px 10px;font:750 16px ui-monospace,SFMono-Regular,Menlo,monospace;letter-spacing:.035em;white-space:nowrap}.pairing-time{color:var(--muted);font-size:14px;font-variant-numeric:tabular-nums}.permissions{display:flex;align-items:center;gap:7px;flex-wrap:wrap;margin-top:13px}.permission{display:inline-flex;align-items:center;border-radius:999px;background:#20292c;color:#dbe3e4;padding:6px 10px;font-size:13px}.permission.write{background:#3a3020;color:var(--warning)}.pairing-warning{margin-top:11px;color:#e8c77f;font-size:14px;line-height:1.4}.pairing-actions{display:flex;gap:9px;justify-content:flex-end;flex-wrap:wrap}.pairing-empty{display:grid;place-items:center;min-height:155px;text-align:center;color:var(--muted);padding:24px}.pairing-empty-icon{display:grid;place-items:center;width:46px;height:46px;margin-bottom:12px;border-radius:50%;background:#17312d;color:var(--ok);font-size:22px}.pairing-empty strong{display:block;color:#fff;font-size:18px;margin-bottom:5px}.preview{aspect-ratio:16/9;background:linear-gradient(135deg,#172d2a,#101719 60%,#253036);display:grid;place-items:center;overflow:hidden}.preview img{width:100%;height:100%;object-fit:cover}.preview span{color:var(--muted);font-size:14px;padding:18px;text-align:center}.preview.generated{background:radial-gradient(circle at 24% 18%,rgba(var(--accent-rgb),.23),transparent 31%),linear-gradient(145deg,#18312d,#101719 57%,#263239)}.actions{display:flex;gap:9px;margin-top:17px;flex-wrap:wrap}.file{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}.privacy{display:flex;gap:14px;align-items:flex-start;background:#10201e;border:1px solid #31534d;border-radius:18px;padding:18px 20px;color:#cce9e4}.privacy strong{display:block;color:#fff;margin-bottom:4px}.home-background{padding:0;display:grid;grid-template-columns:minmax(0,1.5fr) minmax(320px,.65fr);overflow:hidden}.home-preview{aspect-ratio:auto;min-height:360px;border-radius:23px 0 0 23px}.home-content{padding:30px;display:flex;flex-direction:column;justify-content:center}.home-content h3{font-size:25px;margin:8px 0 10px}.home-note{margin-top:14px;padding-top:14px;border-top:1px solid var(--line);color:var(--muted);font-size:14px;line-height:1.45}.room-head{display:flex;align-items:end;justify-content:space-between;gap:20px;margin:38px 0 18px}.room-head h3{font-size:23px;margin-bottom:5px}.toast{position:fixed;right:26px;bottom:26px;max-width:520px;border:1px solid var(--line);border-radius:18px;background:var(--surface2);padding:17px 20px;box-shadow:0 18px 54px rgba(0,0,0,.42);z-index:10}.toast.ok{border-color:var(--ok)}.toast.error{border-color:var(--danger)}.hidden{display:none!important}@media(max-width:900px){.home-background{grid-template-columns:1fr}.home-preview{min-height:260px;border-radius:23px 23px 0 0}.pairing-card{grid-template-columns:1fr}.pairing-actions{justify-content:flex-start}}@media(max-width:760px){.section-head,.room-head{display:block}.form,.grid{grid-template-columns:minmax(0,1fr)}.client{grid-template-columns:1fr}.client>.button{width:100%}.panel{padding:18px}.home-background{padding:0}.home-content{padding:22px}.home-preview{min-height:220px}.pairing-meta{text-align:left;margin-top:9px}.pairing-card{padding:17px}.pairing-actions{display:grid;grid-template-columns:1fr 1fr}.pairing-actions .button{width:100%}.toast{left:18px;right:18px;bottom:18px}}
.pairing-list{grid-template-columns:minmax(0,1fr)}.pairing-card,.pairing-top,.pairing-top>div:last-child{min-width:0}.pairing-top h3{overflow-wrap:anywhere}.pairing-empty-icon{margin-inline:auto}.client-actions{display:flex;gap:9px;flex-wrap:wrap;justify-content:flex-end}
.client{grid-template-columns:minmax(0,1fr) minmax(190px,255px) minmax(230px,1fr)}
.client h3,.client .sub,.card h3,.card .sub{overflow-wrap:anywhere}
.client-actions .grant{flex-basis:100%;display:flex;align-items:center;justify-content:space-between;gap:12px;padding:10px 14px;text-align:left}
.grant[aria-checked=true]{color:var(--accent);border-color:var(--accent)}
.grant[role=switch]::after{content:"";flex:0 0 36px;height:21px;border-radius:20px;background:radial-gradient(circle at 10.5px 50%,#fff 7px,transparent 8px),#58656b}
.grant[aria-checked=true]::after{background:radial-gradient(circle at 25.5px 50%,#0f1416 7px,transparent 8px),var(--accent)}
.client-actions .paused{color:var(--warning);border-color:var(--warning)}
.pairing-actions,.pairing-actions label{min-width:0}
.pairing-actions label{grid-column:1/-1;flex-basis:100%;font-size:14px;color:var(--muted)}
.pairing-actions select{margin-top:5px;font-size:16px}
.pair-configurator{display:flex;align-items:flex-start;gap:12px;padding:12px;border:1px solid var(--line);border-radius:14px;cursor:pointer;line-height:1.4;overflow-wrap:anywhere}
.pair-configurator input{flex:0 0 22px;width:22px;height:22px;margin:0;accent-color:var(--accent)}
.pair-configurator input:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.pair-configurator strong{display:block;color:#fff;font-size:16px;margin-bottom:4px}
.pair-configurator:has(input:checked){border-color:var(--accent);background:#17312d}
.pair-configurator:has(input:disabled){cursor:default}
.pair-configurator input:disabled+span strong{color:var(--muted)}
.pair-configurator input:enabled+span [data-pair-configurator-help]{color:var(--warning)}
@media(min-width:901px){.pairing-card{grid-template-columns:minmax(0,1fr) minmax(280px,40%)}}
@media(max-width:620px){
 #pairingPanel{padding:10px}
 .pairing-card{padding:14px;gap:18px;grid-template-columns:minmax(0,1fr)}
 .pairing-actions{grid-template-columns:repeat(2,minmax(0,1fr))}
 .pairing-actions .button{padding-inline:7px;min-height:44px}
}
.user-row{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.35fr) 248px;gap:18px;align-items:center;padding:17px 0;overflow-wrap:anywhere}
.user-row+.user-row{border-top:1px solid var(--line)}
.user-row:first-child{padding-top:0}.user-row:last-child{padding-bottom:0}
.pairing-empty{min-height:0;padding:0;text-align:left;justify-items:start}
.pairing-empty>div{display:grid;grid-template-columns:auto minmax(0,1fr);column-gap:16px;align-items:center}
.pairing-empty .pairing-empty-icon{grid-row:1/3;margin:0}
.user-info{display:flex;align-items:center;gap:14px}
.user-avatar{display:grid;place-items:center;flex:0 0 42px;height:42px;border-radius:50%;background:#173b35;color:var(--accent);font-weight:750}
.user-row .sub,.access-body .sub,#accessTargets{font-size:15px;overflow-wrap:anywhere}
.user-state{color:var(--muted);font-size:14px}.user-state.active{color:var(--ok)}.user-state.locked,#userError{color:var(--warning)}
.user-access{display:grid;gap:4px}.user-access .summary{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.user-actions{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:8px}
.user-actions .button{font-size:15px;padding:12px 14px}
#roomAccessEditor{width:min(640px,94vw);padding:0;background:var(--surface);color:inherit;border:1px solid var(--line);border-radius:24px;max-height:90dvh}
#roomAccessEditor::backdrop{background:#000b;backdrop-filter:blur(5px)}
#roomAccessEditor form{display:flex;flex-direction:column;max-height:89dvh}
#roomAccessEditor header,#roomAccessEditor footer{padding:18px 22px}
#roomAccessEditor header{border-bottom:1px solid var(--line);max-height:22dvh;overflow-y:auto;flex-shrink:0}
#roomAccessEditor h2{margin:5px 0;overflow-wrap:anywhere;font-size:24px}
#roomAccessEditor footer{border-top:1px solid var(--line);display:flex;gap:12px;flex-wrap:wrap;justify-content:flex-end}
.access-body{overflow-y:auto;overscroll-behavior:contain;padding:0 22px 18px}
.access-body section{padding:16px 0}
.access-body section+section{border-top:1px solid var(--line)}
.access-body label{display:flex;align-items:center;gap:12px;min-height:44px;padding:10px 0;cursor:pointer;overflow-wrap:anywhere}
.access-body input{width:20px;height:20px;margin:0;accent-color:var(--accent);flex-shrink:0}
.access-body label:has(input:disabled){cursor:default;color:var(--muted)}
.access-body input:focus-visible,.access-head button:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.access-head{display:flex;justify-content:space-between;align-items:center;gap:10px}
.access-head button{background:none;color:var(--accent);border:0;font:inherit;font-size:15px;cursor:pointer;padding:7px 0;text-align:right}
.access-options{margin-top:10px;background:#101719;padding:0 12px;border-radius:14px}
.access-options label+label{border-top:1px solid var(--line)}
.access-options small{display:block;color:var(--muted);margin-top:3px}
.access-options p{padding:14px 0;margin:0}
#accessWarning{color:var(--warning);margin-top:8px;white-space:pre-line;overflow-wrap:anywhere}
#accessError{color:var(--danger);flex-basis:100%;overflow-wrap:anywhere}#accessError:empty{display:none}
@media(max-width:900px){.client{grid-template-columns:minmax(0,1fr)}.client-actions{justify-content:flex-start}}
@media(max-width:1000px){.user-row{grid-template-columns:minmax(0,1fr) auto;gap:10px}.user-access{grid-column:1/-1}.user-actions{grid-area:1/2}}
@media(max-width:620px){.user-row{grid-template-columns:minmax(0,1fr)}.user-actions{grid-area:auto;justify-content:flex-start}.user-actions .button{flex:auto}#roomAccessEditor header,#roomAccessEditor footer{padding:12px 14px}.access-body{padding:0 14px 12px}#roomAccessEditor footer{gap:8px}#roomAccessEditor footer .button{padding:12px}}
#presetDialog{width:min(660px,94vw);max-height:92dvh;background:var(--surface);color:inherit;
 border:1px solid var(--line);border-radius:24px;padding:clamp(14px,4vw,25px);overflow:auto}
#presetDialog::backdrop{background:#000a;backdrop-filter:blur(5px)}
#presetDialog h2{margin:6px 0;font-size:23px;overflow-wrap:anywhere}
#presetDialog .sub{font-size:15px}
#presetGrid{margin:18px 0;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
#presetGrid button{min-width:0;padding:0 0 9px;border-radius:14px;background:#101719;color:inherit;
 border:2px solid transparent;overflow:hidden;font:inherit;font-weight:650;font-size:15px;cursor:pointer}
#presetGrid img{width:100%;aspect-ratio:16/9;object-fit:cover;display:block;margin-bottom:8px;background:var(--surface2)}
#presetGrid button[aria-pressed=true]{border-color:var(--accent);color:var(--accent);background:#17312d}
#presetGrid button:focus-visible{outline:2px solid white;outline-offset:2px}
#presetGrid button:disabled{opacity:.5;cursor:default}
#presetDialog footer{display:flex;justify-content:flex-end;gap:10px;flex-wrap:wrap}
#presetWarning{font-size:15px;color:var(--warning);margin-bottom:16px}
#presetWarning:empty{display:none}
@media(max-width:540px){#presetGrid{grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}
 #presetDialog footer .button{flex:auto;font-size:15px;padding:13px 10px}}
</style><!--CORE_PAGE_STYLES--></head><body><main class="wrap"><!--CORE_PAGE_HEADER-->
<section class="section"><div class="privacy"><div>⌂</div><div><strong>Lokal gespeichert</strong>Profile und bearbeitete Raumbilder werden ausschließlich im CouchMate Core Dev Preview gespeichert. Originalbilder werden nicht aufbewahrt oder an einen Cloud-Dienst übertragen.</div></div></section>
<section class="section" aria-labelledby="pairingTitle"><div class="section-head"><div><div class="pairing-heading"><h2 id="pairingTitle">Offene Kopplungsanfragen</h2><span id="pairingCount" class="count-badge hidden" aria-live="polite">0</span></div><div class="sub">Neue Apple TVs und Companion Apps kannst du hier direkt zulassen oder ablehnen.</div></div><div><button id="refreshPairings" class="button secondary" type="button">Aktualisieren</button><div id="pairingMeta" class="pairing-meta" aria-live="polite"></div></div></div><div id="pairingPanel" class="panel"><div class="pairing-empty"><div><div class="pairing-empty-icon" aria-hidden="true">⌛</div><strong>Kopplungsanfragen werden geladen</strong><span>Einen Moment bitte.</span></div></div></div></section>
<section class="section" aria-labelledby="userTitle">
<div class="section-head"><div><h2 id="userTitle">Nutzer &amp; Freigaben</h2>
<div class="sub">Lege fest, welche Räume und Kameras auf den Geräten eines Nutzers verfügbar sind. Der Apple TV wechselt das Profil nicht automatisch. Die Rechte in Home Assistant bleiben unverändert.</div></div></div>
<div class="panel"><div id="userError" role="status"></div><div id="userList"><div class="sub">Nutzer werden geladen …</div></div></div>
</section>
<section class="section"><div class="section-head"><div><h2>Profile</h2><div class="sub">Apple TVs und Companion Apps können Profile gemeinsam verwenden oder getrennt konfiguriert werden.</div></div></div><div class="panel"><form id="profileForm" class="form"><input id="profileName" class="field" maxlength="60" placeholder="Profilname, z. B. Wohnzimmer" required><select id="copyProfile"><option value="">Leeres Profil</option></select><button class="button" type="submit">Profil erstellen</button></form><div id="profileGrid" class="grid" style="margin-top:22px"></div></div></section>
<section class="section"><div class="section-head"><div><h2>Verbundene Apple TVs &amp; Companion Apps</h2>
<div class="sub">Mit „Raumrechte verwalten“ darf ein vertrauenswürdiges iPhone Räume und Geräte zuordnen. Nutzerprofile und Profile mit Kamerabeschränkungen verwaltest du nur hier im Core.</div>
<p class="sub" id="configuratorNotice"><strong>Konfigurator</strong> erlaubt einem Companion, alle Geräte und Funktionen einschließlich neuer Kameras für CouchMate freizugeben. Änderungen betreffen alle Profile. Individuelle Einschränkungen gelten weiter. Ein Profilwechsel oder eine Einschränkung entzieht dieses Recht.</p>
</div></div><div id="clientPanel" class="panel"></div></section>
<section class="section"><div class="section-head"><div><h2>Hintergründe</h2><div class="sub">Wähle ein Motiv oder lade ein eigenes Foto hoch. JPEG und PNG ab 1280 × 720 Pixeln werden ohne Metadaten im Format 16:9 gespeichert.</div></div></div><article class="panel home-background" aria-labelledby="homeBackgroundTitle"><div id="homeBackgroundPreview" class="preview home-preview generated" role="img" aria-label="Vorschau des gemeinsamen Zuhause-Hintergrunds"><span>Generierter CouchMate-Hintergrund</span></div><div class="home-content"><div class="eyebrow">Ganzes Zuhause</div><h3 id="homeBackgroundTitle">Gemeinsamer Hintergrund</h3><div id="homeBackgroundStatus" class="sub">Wird geladen …</div><div class="actions"><button class="button" type="button" id="homePreset" disabled>Motiv wählen</button><input class="file" id="homeBackgroundFile" type="file" accept="image/jpeg,image/png" aria-label="Gemeinsamen Zuhause-Hintergrund auswählen"><label id="homeBackgroundLabel" class="button secondary" for="homeBackgroundFile">Bild auswählen</label><button id="removeHomeBackground" class="button danger" type="button" disabled>Hintergrund entfernen</button></div><div class="home-note">Dieser Hintergrund wird automatisch in allen Räumen ohne eigenes Raumbild verwendet. Eigene Raumbilder bleiben beim Ersetzen oder Entfernen unverändert.</div></div></article><div class="room-head"><div><h3>Raumhintergründe</h3><div class="sub">Ein eigenes Raumbild überschreibt den gemeinsamen Hintergrund nur in diesem Raum.</div></div></div><div id="backgroundGrid" class="grid"></div></section></main><div id="toast" class="toast hidden" role="status" aria-live="polite"></div><dialog id="roomAccessEditor" aria-labelledby="accessTitle">
<form id="accessForm">
<header><div class="eyebrow">Freigaben</div><h2 id="accessTitle" tabindex="-1" autofocus></h2><div class="sub" id="accessTargets"></div></header>
<div class="access-body">
<section aria-labelledby="areaTitle">
<div class="access-head"><h3 id="areaTitle">Räume</h3><button type="button" id="accessClear" aria-label="Raumauswahl aufheben">Auswahl aufheben</button></div>
<label><input type="checkbox" id="accessAll">Alle Räume, auch zukünftige</label>
<div id="accessLimited">
<div class="sub">Ohne Auswahl sind alle Räume gesperrt. Neue Räume bleiben gesperrt.</div>
<div id="accessChoices" class="access-options"></div>
</div>
</section>
<section aria-labelledby="cameraTitle">
<div class="access-head"><h3 id="cameraTitle">Kameras</h3><button type="button" id="cameraClear" aria-label="Kameraauswahl aufheben">Auswahl aufheben</button></div>
<label><input type="checkbox" id="cameraAll">Alle Kameras, auch zukünftige</label>
<div class="sub">Wähle zuerst die Räume aus. Hier erscheinen Kameras, die unter „Geräte &amp; Funktionen“ für einen Raum freigegeben sind.</div>
<div id="cameraChoices" class="access-options"></div>
</section>
<section id="accessDeviceSection" aria-labelledby="deviceTitle">
<h3 id="deviceTitle">Geräte zuweisen</h3>
<div class="sub">Ausgewählte Geräte wechseln zum Nutzerprofil. Bereits zugewiesene Geräte bleiben verbunden. Zum Wechseln wähle unter „Verbundene Apple TVs &amp; Companion Apps“ ein anderes Profil.</div>
<div id="accessDevices" class="access-options"></div>
</section>
<div id="accessLimits" class="sub">Bei eingeschränkter Raum- oder Kameraauswahl entfallen hausweite Dashboards, Szenen, Skripte und Screenshots. Kameras liefern Einzelbilder. Apple Home hat eigene Rechte.</div>
<div id="accessFull" class="sub" hidden>Alle Räume und Kameras sind freigegeben. Damit stehen auch hausweite Dashboards und weitere im Core freigegebene Funktionen zur Verfügung.</div>
<div id="accessWarning" role="status"></div>
</div>
<footer><div id="accessError" role="alert"></div><button class="button secondary" type="button" id="accessCancel">Abbrechen</button><button class="button" type="submit" id="accessSave">Speichern</button></footer>
</form>
</dialog>
<dialog id="presetDialog" aria-labelledby="presetTitle" aria-describedby="presetScope presetWarning">
 <div class="eyebrow">Hintergrund wählen</div>
 <h2 id="presetTitle"></h2>
 <div id="presetScope" class="sub"></div>
 <div id="presetGrid"></div>
 <div id="presetWarning" role="status"></div>
 <footer>
  <button type="button" class="button secondary" id="presetCancel">Abbrechen</button>
  <button type="button" class="button" id="presetApply" disabled>Übernehmen</button>
 </footer>
</dialog><script>
let state=null,renderGeneration=0,pairingRequests=[],pairingLastUpdated=null,pairingTimer=null,pairingCountdownTimer=null,pairingLoading=false,pairingAuthDenied=false,pairingRendered=false;const objectURLs=new Map(),previewBlobs=new Map();
const auth=()=>{try{const t=JSON.parse(localStorage.getItem('hassTokens')||'{}');return t.access_token?{'Authorization':'Bearer '+t.access_token}:{} }catch(_){return {}}};
const esc=v=>String(v??'').replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));
function notify(kind,title,text){toast.className='toast '+kind;toast.innerHTML=`<strong>${esc(title)}</strong><div>${esc(text)}</div>`;clearTimeout(notify.timer);notify.timer=setTimeout(()=>toast.classList.add('hidden'),5500)}
async function api(url,options={}){options.headers={...(options.headers||{}),...auth()};const response=await fetch(url,options);let body={};if(response.status!==204){try{body=await response.json()}catch(_){body={}}}if(!response.ok){const message=response.status===401||response.status===403?'Nur Home-Assistant-Administratoren dürfen diese Seite verwenden.':body.message||body.error||`HTTP ${response.status}`;const error=new Error(message);error.status=response.status;error.code=body.error;throw error}return body}
function clearObjectURLs(){for(const url of objectURLs.values())URL.revokeObjectURL(url);objectURLs.clear()}
const configurationURL='/api/couchmate/v2/admin/configuration';
function applyConfiguration(snapshot){
 if(!Array.isArray(snapshot?.profiles)||!Array.isArray(snapshot.areas)||!Array.isArray(snapshot.clients))throw new Error('Ungültige Konfiguration');
 state=snapshot;renderGeneration+=1;previewBlobs.clear();clearObjectURLs();render();
}
async function reload(){applyConfiguration(await api(configurationURL))}
const pairingBase='/api/couchmate/v2/admin/pairing-requests';
const capabilityNames={'configuration:write':'Layout im Profil ändern','backgrounds:write':'Raumbilder verwalten','dashboard:write':'Dashboard-Kacheln anordnen'};
function normalizedCapabilities(item){return Array.isArray(item?.capabilities)?[...new Set(item.capabilities.filter(value=>typeof value==='string'))]:[]}
function clientKind(item){return normalizedCapabilities(item).some(value=>value==='configuration:write'||value==='backgrounds:write')?'Companion App':'Apple TV'}
function pairingSignature(items){return JSON.stringify(items.map(item=>[item.session_id,item.code,item.device_name,item.status,item.created_at,item.expires_at,normalizedCapabilities(item)]))}
function pairingExpiry(item){const remaining=Number(item.expires_in);if(Number.isFinite(remaining))return Date.now()+Math.max(0,remaining)*1000;const parsed=Date.parse(item.expires_at);return Number.isFinite(parsed)?parsed:Date.now()}
function requestedAt(value){const date=new Date(value);return Number.isFinite(date.getTime())?'Angefragt um '+new Intl.DateTimeFormat('de-DE',{hour:'2-digit',minute:'2-digit'}).format(date):'Neue Anfrage'}
function remainingText(seconds){seconds=Math.max(0,Math.ceil(seconds));if(seconds<=0)return'Abgelaufen';const minutes=Math.floor(seconds/60),rest=seconds%60;return`${minutes}:${String(rest).padStart(2,'0')} verbleibend`}
function pairingPermissionBadges(item){const capabilities=normalizedCapabilities(item),base='<span class="permission">Ausgewählte Geräte ansehen & steuern</span>';return base+capabilities.map(value=>`<span class="permission write">${esc(capabilityNames[value]||'Zusätzliches Recht')}</span>`).join('')}
function pairingHasWriteAccess(item){return normalizedCapabilities(item).length>0}
function pairingUpdatedLabel(){if(!navigator.onLine)return'Offline · Aktualisierung pausiert';if(!pairingLastUpdated)return'';return'Zuletzt geprüft: '+new Intl.DateTimeFormat('de-DE',{hour:'2-digit',minute:'2-digit'}).format(pairingLastUpdated)}
function updatePairingMeta(){pairingMeta.textContent=pairingUpdatedLabel()}
const pairingGrantNotice='Dieses Gerät darf die Geräteauswahl für alle Profile ändern und neue Kameras freigeben. Persönliche Einschränkungen bleiben bestehen.';
function updatePairingCard(card,reset=false){
 const select=card.querySelector('[data-pair-profile]');
 const profile=state?.profiles.find(p=>p.id===select.value);
 const valid=profile&&!lockedProfile(profile);
 const countdown=card.querySelector('[data-pairing-countdown]');
 const seconds=(Number(countdown.dataset.expiresAt)-Date.now())/1000;
 countdown.textContent=remainingText(seconds);
 const busy=card.hasAttribute('aria-busy')||!(seconds>0);
 select.disabled=busy;
 card.querySelector('[data-pairing-approve]').disabled=busy||!valid;
 card.querySelector('[data-pairing-reject]').disabled=busy;
 const box=card.querySelector('[data-pair-configurator]');
 if(!box)return;
 box.disabled=busy||!valid||restricted(profile);
 // A browser-restored checkmark is not consent for a new request or profile.
 if(reset||box.disabled||box.dataset.forProfile!==select.value){
  box.checked=false;
  delete box.dataset.forProfile;
 }
 const help=card.querySelector('[data-pair-configurator-help]');
 const text=!valid?'Wähle ein aktives Profil aus.':restricted(profile)
  ?'Nur mit einem Profil ohne Raum- oder Kamerabeschränkungen verfügbar.':pairingGrantNotice;
 if(help.textContent!==text)help.textContent=text;
}
function updatePairingCountdowns(){
 if(!document.hidden)pairingPanel.querySelectorAll('[data-pairing-card]').forEach(card=>updatePairingCard(card));
}
function synchronizePairingCountdowns(){
 const expiries=new Map(pairingRequests.map(item=>[item.session_id,pairingExpiry(item)]));
 pairingPanel.querySelectorAll('[data-pairing-card]').forEach(card=>{
  card.querySelector('[data-pairing-countdown]').dataset.expiresAt=String(expiries.get(card.dataset.pairingCard));
  updatePairingCard(card);
 });
}
function pairingEmptyMarkup(icon,title,text){return`<div class="pairing-empty"><div><div class="pairing-empty-icon" aria-hidden="true">${icon}</div><strong>${esc(title)}</strong><span>${esc(text)}</span></div></div>`}
function createPairingCard(item){
 const id=esc(item.session_id);
 const card=document.createElement('article');
 card.className='pairing-card';
 card.dataset.pairingCard=item.session_id;
 card.innerHTML=`<div class="pairing-top"><div class="pairing-icon" aria-hidden="true">▣</div><div>
  <h3>${esc(item.device_name||'Apple TV')}</h3>
  <div class="pairing-code-row"><code class="pairing-code">${esc(item.code)}</code>
  <span class="pairing-time">${esc(requestedAt(item.created_at))}</span>
  <span class="pairing-time" data-pairing-countdown aria-live="off"></span></div>
  <div class="permissions">${pairingPermissionBadges(item)}</div>
  ${pairingHasWriteAccess(item)?'<div class="pairing-warning">Dieses Gerät fordert zusätzliche Änderungsrechte an.</div>':''}
 </div></div>
 <div class="pairing-actions">
  <label>Profil ab der ersten Verbindung<select data-pair-profile="${id}">${profileOptions('default')}</select></label>
  ${normalizedCapabilities(item).includes('configuration:write')?`
   <label class="pair-configurator">
    <input type="checkbox" autocomplete="off" disabled data-pair-configurator="${id}" aria-label="Konfigurator freigeben" aria-describedby="pair-configurator-help-${id}">
    <span><strong>Konfigurator freigeben</strong><span id="pair-configurator-help-${id}" data-pair-configurator-help role="status"></span></span>
   </label>`:''}
  <button class="button" type="button" data-pairing-approve="${id}">Zulassen</button>
  <button class="button danger" type="button" data-pairing-reject="${id}">Ablehnen</button>
 </div>`;
 const select=card.querySelector('[data-pair-profile]');
 select.value='default';
 if(select.selectedOptions[0]?.disabled)select.selectedIndex=-1;
 select.onchange=()=>updatePairingCard(card,true);
 const box=card.querySelector('[data-pair-configurator]');
 if(box)box.onchange=()=>{
  if(box.checked&&!box.disabled)box.dataset.forProfile=select.value;
  else delete box.dataset.forProfile;
  updatePairingCard(card);
 };
 card.querySelector('[data-pairing-approve]').onclick=()=>actOnPairing(card,'approve');
 card.querySelector('[data-pairing-reject]').onclick=()=>actOnPairing(card,'reject');
 return card;
}
function renderPairings(error=null){
 const count=pairingRequests.length;
 if(pairingCount.textContent!==String(count))pairingCount.textContent=String(count);
 pairingCount.classList.toggle('hidden',count===0);
 pairingRendered=true;
 if(error){
  const denied=error.status===401||error.status===403;
  pairingPanel.innerHTML=pairingEmptyMarkup(denied?'⌾':'! ',denied?'Administratorzugriff erforderlich':'Kopplungsanfragen nicht erreichbar',error.message);
  return;
 }
 if(!count){
  pairingPanel.innerHTML=pairingEmptyMarkup('✓','Keine offenen Kopplungsanfragen','Starte die Verbindung in der Companion-App oder auf dem Apple TV. Neue Anfragen erscheinen hier automatisch.');
  return;
 }
 // Only unchanged, continuously pending requests keep their own controls.
 let list=pairingPanel.querySelector('.pairing-list');
 if(!list){
  list=document.createElement('div');
  list.className='pairing-list';
  pairingPanel.replaceChildren(list);
 }
 const previous=new Map([...list.children].map(card=>[card.requestSignature,card]));
 pairingRequests.forEach((item,index)=>{
  const key=pairingSignature([item]);
  const card=previous.get(key)||createPairingCard(item);
  previous.delete(key);
  card.requestSignature=key;
  if(list.children[index]!==card)list.insertBefore(card,list.children[index]||null);
 });
 previous.forEach(card=>card.remove());
 synchronizePairingCountdowns();
}
function schedulePairingRefresh(delay=null){clearTimeout(pairingTimer);pairingTimer=null;if(document.hidden||!navigator.onLine||pairingAuthDenied)return;pairingTimer=setTimeout(()=>loadPairingRequests(),delay??(pairingRequests.length?10000:30000))}
async function loadPairingRequests({manual=false}={}){if(!state||pairingLoading)return;pairingLoading=true;clearTimeout(pairingTimer);pairingTimer=null;if(manual){refreshPairings.disabled=true;refreshPairings.textContent='Aktualisieren …'}try{const previous=pairingSignature(pairingRequests),payload=await api(pairingBase,{cache:'no-store'}),next=Array.isArray(payload.pairing_requests)?payload.pairing_requests.filter(item=>item&&item.status==='waiting'):[];pairingRequests=next;pairingLastUpdated=new Date();pairingAuthDenied=false;if(!pairingRendered||previous!==pairingSignature(next))renderPairings();else synchronizePairingCountdowns();updatePairingMeta()}catch(error){if(error.status===401||error.status===403){pairingRequests=[];pairingAuthDenied=true}if(!pairingRendered||pairingAuthDenied)renderPairings(error);updatePairingMeta();if(manual&&!pairingAuthDenied)notify('error','Aktualisierung fehlgeschlagen',error.message)}finally{pairingLoading=false;if(manual){refreshPairings.disabled=false;refreshPairings.textContent='Aktualisieren'}schedulePairingRefresh()}}
async function actOnPairing(card,action){
 const sessionID=card.dataset.pairingCard;
 const item=pairingRequests.find(request=>request.session_id===sessionID);
 if(!item||!pairingPanel.contains(card)||card.requestSignature!==pairingSignature([item]))return;
 updatePairingCard(card);
 if(card.querySelector(`[data-pairing-${action}]`).disabled)return;
 const chosen=card.querySelector('[data-pair-profile]').value;
 const box=card.querySelector('[data-pair-configurator]');
 const approve=action==='approve';
 const grant=approve&&box?.checked&&!box.disabled&&box.dataset.forProfile===chosen&&normalizedCapabilities(item).includes('configuration:write');
 if(approve&&pairingHasWriteAccess(item)){
  const rights=normalizedCapabilities(item).map(value=>capabilityNames[value]||'Zusätzliches Recht').join(', ');
  const warning=grant?`\n\nKonfigurator freigeben? ${pairingGrantNotice}`:'';
  if(!confirm(`„${item.device_name||'Apple TV'}“ zulassen? Zusätzlich angeforderte Rechte: ${rights}.${warning}`)){
   updatePairingCard(card,true);
   return;
  }
 }
 clearTimeout(pairingTimer);
 pairingTimer=null;
 card.setAttribute('aria-busy','true');
 updatePairingCard(card);
 const query=approve?'?profile_id='+encodeURIComponent(chosen)+(grant?'&can_manage_configurator=1':''):'';
 try{
  await api(`${pairingBase}/${encodeURIComponent(sessionID)}/${action}${query}`,{method:'POST'});
  pairingRequests=pairingRequests.filter(request=>request.session_id!==sessionID);
  renderPairings();
  pairingLastUpdated=new Date();
  updatePairingMeta();
  schedulePairingRefresh();
  if(approve){
   try{await reload()}
   catch(error){notify('error','Gerät zugelassen','Die Geräteliste konnte nicht aktualisiert werden. Lade die Seite erneut.');return}
  }
  notify('ok',approve?'Gerät zugelassen':'Kopplung abgelehnt',item.device_name||'Apple TV');
 }catch(error){
  card.removeAttribute('aria-busy');
  updatePairingCard(card,true);
  if(error.status===404||error.status===409){
   await loadPairingRequests();
   notify('','Anfrage nicht mehr verfügbar','Die Liste wurde aktualisiert.');
  }else{
   schedulePairingRefresh();
   const detail=error.code==='unrestricted_profile_required'
    ?'Das Profil ist eingeschränkt. Lade die Seite neu und wähle ein Profil mit allen Räumen und Kameras.':error.message;
   notify('error',approve?'Zulassen fehlgeschlagen':'Ablehnen fehlgeschlagen',detail);
  }
 }
}
function linkedUser(profile){
 return (state.users||[]).find(u=>u.id===profile.ha_user_id&&u.profile_id===profile.id);
}
function userLabel(user){
 const name=user.name||'Ohne Namen';
 const duplicates=(state.users||[]).filter(u=>(u.name||'Ohne Namen')===name);
 return duplicates.length>1?name+' · '+user.id.slice(-8):name;
}
function profileLabel(p){
 if(!p)return 'Unbekanntes Profil';
 if(!p.ha_user_id)return p.name;
 const user=linkedUser(p);
 return (user?userLabel(user):'Nutzer nicht verfügbar')+' · '+p.name;
}
function lockedProfile(p){
 return p.ha_user_id&&(state.users_available===false||!linkedUser(p)?.active);
}
function restricted(p){
 return p.allowed_area_ids!=null||p.allowed_camera_ids!=null;
}
function canDelegate(p){
 return p&&!p.ha_user_id&&!restricted(p);
}
function profileOptions(selected){
 return state.profiles.map(p=>{
  const locked=lockedProfile(p);
  return `<option value="${esc(p.id)}" ${p.id===selected?'selected':''} ${locked?'disabled':''}>${esc(profileLabel(p))}${locked?' · Gesperrt':''}</option>`;
 }).join('');
}
const presetBase='/api/couchmate/v2/admin/background-presets/';
async function presetPreview(button,key){
 const image=button.querySelector('img');
 try{
  const blob=await previewBlob(presetBase+key);
  if(!button.isConnected)return;
  if(blob.type!=='image/jpeg')throw Error();
  image.src=URL.createObjectURL(blob);
  await image.decode();
  button.disabled=false;
 }catch(_){
  previewBlobs.delete(presetBase+key);
  image.alt='Nicht verfügbar';
 }
}
presetDialog.onclose=()=>{
 for(const img of presetGrid.querySelectorAll('img[src]'))URL.revokeObjectURL(img.src);
 presetGrid.replaceChildren();
};
presetDialog.oncancel=e=>{if(presetDialog.ariaBusy==='true')e.preventDefault()};
presetCancel.onclick=()=>presetDialog.close();
homePreset.onclick=()=>openPresets(null);
function openPresets(areaID){
 const area=state.areas.find(a=>a.id===areaID&&!a.deleted);
 if(areaID!==null&&!area)return;
 const revision=state.revision,replace=area?backgroundSource(area)==='area':!!state.home_background;
 presetTitle.textContent=area?area.name:'Ganzes Zuhause';
 presetScope.textContent=area?'Das Motiv gilt nur für diesen Raum.':'Alle Räume ohne eigenes Bild übernehmen das Motiv. Eigene Raumbilder bleiben erhalten.';
 presetWarning.textContent=replace?'Das bisherige Bild wird beim Ersetzen gelöscht.':'';
 presetApply.textContent=replace?'Bild ersetzen':'Übernehmen';
 presetApply.disabled=true;
 let selected;
 for(const [key,name] of Object.entries(state.background_presets)){
  if(!/^[a-z]+$/.test(key))continue;
  const button=document.createElement('button'),img=new Image();
  button.type='button';button.disabled=true;img.alt='';
  button.setAttribute('aria-pressed','false');
  button.append(img,name);
  button.onclick=()=>{
   if(presetDialog.ariaBusy==='true')return;
   presetGrid.querySelector('[aria-pressed=true]')?.setAttribute('aria-pressed','false');
   button.setAttribute('aria-pressed','true');selected=key;presetApply.disabled=false;
  };
  presetGrid.append(button);presetPreview(button,key);
 }
 presetApply.onclick=async()=>{
  if(!selected||presetApply.disabled)return;
  presetApply.disabled=presetCancel.disabled=true;presetDialog.ariaBusy='true';
  const name=state.background_presets[selected];
  presetWarning.textContent='„'+name+'“ wird gespeichert …';
  try{
   const reply=await api(presetBase+selected,{method:'PUT',mode:'same-origin',redirect:'error',
    headers:{'Content-Type':'application/json'},body:JSON.stringify({area_id:areaID,expected_revision:revision})});
   if(reply.success!==true)throw Error('Keine Bestätigung vom Core.');
   presetDialog.close();
   try{await reload();notify('ok','Hintergrund gespeichert',presetTitle.textContent+' · '+name)}
   catch(_){notify('','Motiv gespeichert','Lade die Seite für die neue Vorschau erneut.')}
  }catch(error){
   if(error.status===409){
    presetDialog.close();notify('error','Auswahl hat sich geändert','Bitte prüfe den aktuellen Hintergrund und wähle das Motiv erneut.');
    await reload().catch(()=>notify('error','Stand nicht verfügbar','Lade die Seite neu.'));
   }else{
    presetWarning.textContent='Motiv konnte nicht gespeichert werden. '+error.message;
    presetApply.disabled=false;
   }
  }finally{presetCancel.disabled=false;presetDialog.ariaBusy='false'}
 };
 presetDialog.showModal();
}
function backgroundSource(area){return ['area','home','generated'].includes(area.background_source)?area.background_source:'generated'}
function sourceLabel(source){return source==='area'?'Eigenes Raumbild':source==='home'?'Zuhause-Hintergrund':'Generierter Hintergrund'}
function roomSummary(p){
 const ids=p.allowed_area_ids;
 if(ids==null)return 'Alle Räume, auch zukünftige';
 if(!ids.length)return 'Keine Räume';
 const byID=new Map(state.areas.filter(a=>!a.deleted).map(a=>[a.id,a.name]));
 return ids.map(id=>byID.get(id)||id+' (nicht verfügbar)').join(' · ');
}
function deviceLabel(c){
 const name=c.device_name||clientKind(c);
 return state.clients.some(other=>other.client_id!==c.client_id&&(other.device_name||clientKind(other))===name)?name+' · '+c.client_id.slice(-8):name;
}
function cameraSummary(p){
 const ids=p.allowed_camera_ids;
 if(ids==null)return p.allowed_area_ids==null?'Alle Kameras, auch zukünftige':'Alle Kameras der freigegebenen Räume';
 if(!ids.length)return 'Keine Kameras';
 const byID=new Map((state.cameras||[]).map(c=>[c.id,c.name]));
 return ids.map(id=>byID.get(id)||id+' (nicht verfügbar)').join(' · ');
}
function renderUsers(){
 const available=state.users_available!==false&&Array.isArray(state.users);
 userError.textContent=available?'':'Home-Assistant-Nutzer sind derzeit nicht verfügbar. Lade die Seite erneut, um die Freigaben zu bearbeiten.';
 const rows=(state.users||[]).map(user=>({user,p:state.profiles.find(p=>p.ha_user_id===user.id)}));
 for(const p of state.profiles){
  if(p.ha_user_id&&!rows.some(row=>row.p===p))rows.push({p});
 }
 userList.innerHTML=rows.map(({user,p})=>{
  const locked=!available||!user?.active||(p?lockedProfile(p):user.profile_id!=null);
  const name=user?userLabel(user):'Nutzer nicht verfügbar';
  const devices=p?state.clients.filter(c=>c.profile_id===p.id):[];
  const status=locked?'Gesperrt':!p?'Noch kein Profil':devices.length?'Aktiv':'Nicht zugewiesen';
  return `<article class="user-row">
   <div class="user-info"><span class="user-avatar" aria-hidden="true">${esc([...name][0].toUpperCase())}</span>
   <div><h3>${esc(name)}</h3><span class="user-state ${locked?'locked':devices.length?'active':''}">${status}</span>${p?`<span class="sub"> · ${esc(p.name)}</span>`:''}</div></div>
   <div class="user-access">
   ${locked?'Nutzer in Home Assistant nicht verfügbar oder inaktiv.':p?`<div class="summary"><span class="sub">Räume · </span>${esc(roomSummary(p))}</div><div class="summary"><span class="sub">Kameras · </span>${esc(cameraSummary(p))}</div>`:'Noch keine Freigaben'}
   <div class="sub">${devices.length?esc(devices.map(deviceLabel).join(' · ')):'Keine Geräte zugewiesen'}</div></div>
   <div class="user-actions">
    ${locked?'':`<button class="button" type="button" data-user-access="${esc(user.id)}" aria-label="Freigaben für ${esc(name)} ${p?'bearbeiten':'einrichten'}">${p?'Bearbeiten':'Einrichten'}</button>`}
    ${available&&p&&!devices.length?`<button class="button danger" type="button" data-delete="${esc(p.id)}" aria-label="Profil ${esc(p.name)} löschen">Profil löschen</button>`:''}
   </div></article>`;
 }).join('')||(available?'<div class="sub">Keine Home-Assistant-Nutzer gefunden.</div>':'');
 userList.querySelectorAll('[data-user-access]').forEach(b=>b.onclick=()=>editUser(b.dataset.userAccess));
 userList.querySelectorAll('[data-delete]').forEach(b=>b.onclick=()=>deleteProfile(b.dataset.delete));
}
function hasConfiguratorGrant(c){
 return c.can_manage_configurator===true||c.configurator_suspended===true;
}
function grantButton(c){
 if(!normalizedCapabilities(c).includes('configuration:write'))return '';
 const p=state.profiles.find(p=>p.id===c.profile_id);
 if(!p||restricted(p))return '<div class="sub">Verwaltungsrechte erfordern ein Profil ohne Raum- oder Kamerabeschränkungen.</div>';
 const id=esc(c.client_id),name=esc(deviceLabel(c));
 if(c.configurator_suspended)return `<button type="button" class="button secondary grant paused" data-configurator-grant="${id}">Konfigurator pausiert · Recht entziehen</button>`;
 if(lockedProfile(p))return '<div class="sub">Der Konfigurator erfordert ein aktives Nutzerkonto.</div>';
 const rooms=canDelegate(p)?`<button type="button" class="button secondary grant" role="switch" aria-checked="${!!c.can_manage_room_access}" aria-label="Raumrechte verwalten mit ${name}" data-grant="${id}">Raumrechte verwalten</button>`:'';
 return rooms+`<button type="button" class="button secondary grant" role="switch" aria-checked="${hasConfiguratorGrant(c)}" aria-label="Konfigurator für ${name}" aria-describedby="configuratorNotice" data-configurator-grant="${id}">Konfigurator</button>`;
}
async function toggleGrant(button, configurator){
 const id=configurator?button.dataset.configuratorGrant:button.dataset.grant;
 const c=state.clients.find(c=>c.client_id===id);
 if(!c||button.disabled)return;
 const grant=configurator?!hasConfiguratorGrant(c):!c.can_manage_room_access;
 const field=configurator?'can_manage_configurator':'can_manage_room_access';
 const label=configurator?'Konfigurator':'Raumverwaltung';
 const permission=configurator
  ?'darf alle Geräte und Funktionen einschließlich neuer Kameras für CouchMate freigeben. Änderungen betreffen alle Profile. Individuelle Einschränkungen gelten weiter.'
  :'darf Raumrechte ändern, Profile erstellen und Geräte zuweisen. Nutzerprofile und Profile mit Kamerabeschränkungen bleiben dem Core vorbehalten.';
 if(!confirm(grant?`„${deviceLabel(c)}“ ${permission}\n\n${label} für dieses vertrauenswürdige Gerät aktivieren?`:`„${deviceLabel(c)}“ das Recht „${label}“ entziehen?`))return;
 button.disabled=true;
 try{
  await api('/api/couchmate/v2/admin/clients/'+encodeURIComponent(id),{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({expected_revision:state.revision,[field]:grant})});
 }catch(error){
  button.disabled=false;
  try{await reload()}catch{notify('error','Aktualisierung fehlgeschlagen','Lade die Seite erneut und prüfe die Rechte.');return}
  notify('error','Änderung fehlgeschlagen',error.status===409?'Die Konfiguration wurde geändert. Prüfe die aktuellen Rechte.':error.message);
  return;
 }
 try{await reload()}
 catch{notify('error','Recht geändert','Lade die Seite erneut, um die aktuellen Rechte zu sehen.');return}
 notify('ok',label+(grant?' aktiviert':' entzogen'),deviceLabel(c));
}
function editRooms(id){
 const p=state.profiles.find(p=>p.id===id);
 if(p&&!p.ha_user_id)editAccess(p);
}
function editUser(id){
 const user=state.users.find(u=>u.id===id);
 if(!user?.active||state.users_available===false)return;
 const p=state.profiles.find(p=>p.id===user.profile_id&&p.ha_user_id===id);
 if(user.profile_id!=null&&!p)return;
 editAccess(p||{allowed_area_ids:[],allowed_camera_ids:[]},user);
}
function editAccess(p,user=null){
 const {revision,clients,profiles}=state;
 const targets=p.id?clients.filter(c=>c.profile_id===p.id):[];
 const previous=c=>profileLabel(profiles.find(profile=>profile.id===c.profile_id));
 const rooms=state.areas.filter(a=>!a.deleted),roomNames=new Map(rooms.map(a=>[a.id,a.name]));
 const cameras=state.cameras||[],cameraAreas=new Map(cameras.map(c=>[c.id,c.area_id]));
 const selectedCameras=new Set(p.allowed_camera_ids??cameraAreas.keys());
 const missingRooms=(p.allowed_area_ids||[]).filter(id=>!roomNames.has(id));
 const title=user?userLabel(user):p.name;
 accessTitle.textContent=title;
 accessTargets.textContent=user?(p.id?p.name:'Beim Speichern wird ein eigenes Nutzerprofil erstellt.')
   :targets.length?targets.map(deviceLabel).join(' · '):'Keine Geräte zugewiesen';
 accessError.textContent='';
 accessAll.checked=p.allowed_area_ids==null;
 cameraAll.checked=p.allowed_camera_ids==null;
 accessChoices.innerHTML=rooms.map(a=>`<label><input type="checkbox" value="${esc(a.id)}" ${accessAll.checked||p.allowed_area_ids.includes(a.id)?'checked':''}>${esc(a.name)}</label>`).join('')||'<p class="sub">Keine Räume verfügbar.</p>';
 cameraChoices.innerHTML=cameras.map(c=>`<label><input type="checkbox" value="${esc(c.id)}"><span>${esc(c.name||c.id)}<small>${esc(roomNames.get(c.area_id)||'Raum nicht verfügbar')} · ${esc(c.id)}</small></span></label>`).join('')||'<p class="sub">Keine Kameras verfügbar. Prüfe die Auswahl unter „Geräte &amp; Funktionen“.</p>';
 accessDeviceSection.hidden=!user;
 accessDevices.innerHTML=user?clients.map(c=>{
  const assigned=targets.includes(c);
  return `<label><input type="checkbox" value="${esc(c.client_id)}" ${assigned?'checked disabled':''}><span>${esc(deviceLabel(c))}<small>${esc(clientKind(c))} · ${assigned?'Bereits zugewiesen':esc(previous(c))}</small></span></label>`;
 }).join('')||'<p class="sub">Noch keine Geräte gekoppelt. Du kannst das Profil später bei der Kopplung auswählen.</p>':'';
 const roomBoxes=[...accessChoices.querySelectorAll('input')],cameraBoxes=[...cameraChoices.querySelectorAll('input')];
 const deviceBoxes=[...accessDevices.querySelectorAll('input')];
 const selected=boxes=>boxes.filter(el=>el.checked&&!el.disabled).map(el=>el.value);
 function sync(){
  accessLimited.hidden=accessAll.checked;
  cameraChoices.hidden=cameraAll.checked;
  const rooms=accessAll.checked?null:selected(roomBoxes);
  for(const el of cameraBoxes){
   const area=cameraAreas.get(el.value);
   el.disabled=!roomNames.has(area)||(rooms!=null&&!rooms.includes(area));
   el.checked=!el.disabled&&selectedCameras.has(el.value);
  }
  const ids=cameraAll.checked?null:selected(cameraBoxes);
  const added=selected(deviceBoxes);
  const transfers=clients.filter(c=>added.includes(c.client_id));
  const limited=rooms!=null||ids!=null;
  accessLimits.hidden=!limited;
  accessFull.hidden=limited;
  const warnings=[];
  const omitted=(p.allowed_camera_ids||[]).filter(id=>!cameraAreas.has(id)||!roomNames.has(cameraAreas.get(id))||(rooms&&!rooms.includes(cameraAreas.get(id))));
  if(missingRooms.length)warnings.push('Nicht verfügbare Räume werden entfernt: '+missingRooms.join(', ')+'.');
  if(omitted.length)warnings.push('Nicht verfügbare oder gesperrte Kameras werden entfernt: '+omitted.join(', ')+'.');
  if(transfers.length)warnings.push('Diese Geräte wechseln zum Profil von „'+title+'“: '+transfers.map(c=>deviceLabel(c)+' (bisher „'+previous(c)+'“)').join(', ')+'.');
  const managers=[...targets,...transfers].filter(c=>c.can_manage_room_access);
  if((limited||user)&&managers.length)warnings.push('Diese Geräte verlieren das Recht zur Verwaltung der Raumrechte: '+managers.map(deviceLabel).join(', ')+'.');
  const configurators=[...transfers,...(limited?targets:[])].filter(hasConfiguratorGrant);
  if(configurators.length)warnings.push('Diese Geräte verlieren den Zugriff auf den Konfigurator: '+configurators.map(deviceLabel).join(', ')+'.');
  accessWarning.textContent=warnings.join('\n');
  const body={expected_revision:revision,allowed_area_ids:rooms,allowed_camera_ids:ids};
  if(user)body.assign_client_ids=added;
  return body;
 }
 accessForm.onchange=event=>{
  const el=event.target;
  if(cameraBoxes.includes(el)){
   if(el.checked)selectedCameras.add(el.value);else selectedCameras.delete(el.value);
  }
  sync();
 };
 accessClear.onclick=()=>{accessAll.checked=false;roomBoxes.forEach(el=>el.checked=false);sync()};
 cameraClear.onclick=()=>{cameraAll.checked=false;selectedCameras.clear();sync()};
 accessCancel.onclick=()=>roomAccessEditor.close();
 roomAccessEditor.oncancel=event=>{if(accessSave.disabled)event.preventDefault()};
 accessForm.onsubmit=async event=>{
  event.preventDefault();
  if(accessSave.disabled)return;
  const body=sync();
  if(accessWarning.textContent&&!confirm(accessWarning.textContent+'\n\nFreigaben speichern?'))return;
  accessSave.disabled=accessCancel.disabled=true;
  accessError.textContent='';
  const path=user?'user-access/'+encodeURIComponent(user.id):'profiles/'+encodeURIComponent(p.id);
  let conflict=false;
  try{
   await api('/api/couchmate/v2/admin/'+path,{method:user?'PUT':'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  }catch(error){
   if(error.status===409||error.status===404)conflict=true;
   else{
    accessError.textContent=error.status===400?'Prüfe die ausgewählten Räume, Kameras und Geräte. Lade die Seite bei Änderungen erneut.':error.message;
    return;
   }
  }finally{accessSave.disabled=accessCancel.disabled=false}
  roomAccessEditor.close();
  try{await reload()}
  catch(error){notify('error',conflict?'Änderung fehlgeschlagen':'Freigaben gespeichert','Aktualisierung fehlgeschlagen. Lade die Seite erneut.');return}
  if(conflict)notify('error','Freigaben wurden nicht gespeichert','Die Daten haben sich geändert. Prüfe den aktuellen Stand und versuche es erneut.');
  else notify('ok','Freigaben gespeichert',title);
 };
 sync();
 roomAccessEditor.showModal();
 roomAccessEditor.querySelector('.access-body').scrollTop=0;
}
function render(){
renderUsers();
pairingPanel.querySelectorAll('[data-pair-profile]').forEach(select=>{
 const before=select.value;
 select.innerHTML=profileOptions(before);
 select.value=before;
 if(select.selectedOptions[0]?.disabled)select.selectedIndex=-1;
 updatePairingCard(select.closest('[data-pairing-card]'));
});
const regular=state.profiles.filter(p=>!p.ha_user_id);
copyProfile.innerHTML='<option value="">Leeres Profil</option>'+regular.map(p=>`<option value="${esc(p.id)}">Kopie von ${esc(p.name)}</option>`).join('');
profileGrid.innerHTML=regular.map(p=>`<article class="card"><div class="card-body">
 <div class="card-top"><h3>${esc(p.name)}</h3>${p.id==='default'?'<span class="badge">Standard</span>':''}</div>
 <div class="sub">${esc(roomSummary(p))}</div><div class="sub">${esc(cameraSummary(p))}</div>
 <div class="actions"><button class="button" type="button" data-rooms="${esc(p.id)}">Räume &amp; Kameras</button>
 <button class="button secondary" type="button" data-rename="${esc(p.id)}">Umbenennen</button>
 <button class="button danger" type="button" data-delete="${esc(p.id)}" ${p.id==='default'?'disabled':''}>Löschen</button></div>
 </div></article>`).join('');
profileGrid.querySelectorAll('[data-rooms]').forEach(b=>b.onclick=()=>editRooms(b.dataset.rooms));profileGrid.querySelectorAll('[data-rename]').forEach(b=>b.onclick=()=>renameProfile(b.dataset.rename));profileGrid.querySelectorAll('[data-delete]').forEach(b=>b.onclick=()=>deleteProfile(b.dataset.delete));
clientPanel.innerHTML=state.clients.length?state.clients.map(c=>{const kind=clientKind(c),name=deviceLabel(c);return`<div class="client"><div><h3>${esc(name)}</h3><div class="sub">${esc(kind)} · Zuletzt verbunden: ${esc(c.last_seen||'Noch nicht')}</div></div><select aria-label="Profil für ${esc(name)}" data-client-profile="${esc(c.client_id)}">${profileOptions(c.profile_id)}</select><div class="client-actions">${grantButton(c)}<button class="button secondary" type="button" data-client-rename="${esc(c.client_id)}">Umbenennen</button><button class="button danger" type="button" data-client-delete="${esc(c.client_id)}" aria-label="${esc(kind)} ${esc(name)} löschen">Löschen</button></div></div>`}).join(''):'<div class="sub">Noch kein Apple TV und keine Companion App gekoppelt.</div>';
clientPanel.querySelectorAll('[data-grant]').forEach(b=>b.onclick=()=>toggleGrant(b, false));
clientPanel.querySelectorAll('[data-configurator-grant]').forEach(b=>b.onclick=()=>toggleGrant(b, true));
clientPanel.querySelectorAll('[data-client-profile]').forEach(s=>s.onchange=()=>assignProfile(s.dataset.clientProfile,s.value));clientPanel.querySelectorAll('[data-client-rename]').forEach(b=>b.onclick=()=>renameClient(b.dataset.clientRename));clientPanel.querySelectorAll('[data-client-delete]').forEach(b=>b.onclick=()=>deleteClient(b.dataset.clientDelete));
const home=state.home_background||null;
homePreset.disabled=!state.background_presets;
homeBackgroundStatus.textContent=home?'Aktiv für alle Räume ohne eigenes Bild.':'Kein eigenes Bild gespeichert.';
homeBackgroundLabel.textContent=home?'Foto ersetzen':'Foto hochladen';
removeHomeBackground.disabled=!home;
homeBackgroundPreview.classList.toggle('generated',!home);
homeBackgroundPreview.innerHTML=`<span>${home?'Vorschau wird geladen …':'Generierter CouchMate-Hintergrund'}</span>`;
if(home)loadPreview(home,'homeBackgroundPreview','global','Zuhause-Hintergrund');
backgroundGrid.innerHTML=state.areas.map(a=>{const source=backgroundSource(a),hasOverride=source==='area';const detail=source==='area'?`Nur für diesen Raum`:source==='home'?`Vom Zuhause-Hintergrund übernommen`:'Kein eigenes Bild gespeichert';return `<article class="card"><div class="preview ${source==='generated'?'generated':''}" id="preview-${esc(a.id)}" role="img" aria-label="Hintergrundvorschau für ${esc(a.name)}"><span>${a.background?'Vorschau wird geladen …':'Generierter CouchMate-Hintergrund'}</span></div><div class="card-body"><div class="card-top"><div><h3>${esc(a.name)}</h3><span class="badge ${source}">${sourceLabel(source)}</span></div></div><div class="sub" style="margin-top:11px">${detail}</div><div class="actions">${a.deleted||!state.background_presets?'':`<button class="button" type="button" data-preset-room="${esc(a.id)}">Motiv wählen</button>`}<input class="file" id="file-${esc(a.id)}" data-file="${esc(a.id)}" type="file" accept="image/jpeg,image/png" aria-label="Eigenes Hintergrundbild für ${esc(a.name)} auswählen"><label class="button secondary" for="file-${esc(a.id)}">${hasOverride?'Foto ersetzen':'Foto hochladen'}</label><button class="button danger" type="button" data-remove-bg="${esc(a.id)}" ${hasOverride?'':'disabled'} title="${hasOverride?'Eigenes Raumbild entfernen und den verfügbaren Hintergrund übernehmen':'Für diesen Raum ist kein eigenes Bild gespeichert'}">Raumbild entfernen</button></div></div></article>`}).join('');
backgroundGrid.querySelectorAll('[data-preset-room]').forEach(button=>button.onclick=()=>openPresets(button.dataset.presetRoom));
backgroundGrid.querySelectorAll('[data-file]').forEach(input=>input.onchange=()=>uploadBackground(input.dataset.file,input.files?.[0]));backgroundGrid.querySelectorAll('[data-remove-bg]').forEach(button=>button.onclick=()=>removeBackground(button.dataset.removeBg));for(const area of state.areas){if(area.background){const descriptor=backgroundSource(area)==='home'&&state.home_background?state.home_background:area.background;loadPreview(descriptor,'preview-'+area.id,'area:'+area.id,area.name)}}
}
profileForm.onsubmit=async event=>{event.preventDefault();const name=profileName.value.trim();if(!name)return;try{await api('/api/couchmate/v2/admin/profiles',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name,copy_from_profile_id:copyProfile.value||null,expected_revision:state.revision})});profileName.value='';await reload();notify('ok','Profil erstellt',name)}catch(error){notify('error','Profil konnte nicht erstellt werden',error.message)}};
async function renameProfile(id){const profile=state.profiles.find(item=>item.id===id);const name=prompt('Neuer Profilname',profile?.name||'');if(!name?.trim())return;try{await api('/api/couchmate/v2/admin/profiles/'+encodeURIComponent(id),{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:name.trim(),expected_revision:state.revision})});await reload();notify('ok','Profil umbenannt',name.trim())}catch(error){notify('error','Änderung fehlgeschlagen',error.message)}}
async function deleteProfile(id){
 const profile=state.profiles.find(item=>item.id===id);
 if(!profile||profile.id==='default')return;
 const assigned=state.clients.some(c=>c.profile_id===id);
 if(!canDelegate(profile)&&assigned){
  notify('error','Profil ist noch zugewiesen','Weise den Geräten zuerst ein anderes Profil zu.');
  return;
 }
 const configurators=state.clients.filter(c=>c.profile_id===id&&hasConfiguratorGrant(c));
 const effect=profile.ha_user_id?'Das Konto in Home Assistant bleibt bestehen.':assigned?'Zugewiesene Geräte wechseln zum Standardprofil.'+
  (configurators.length?'\nDiese Geräte verlieren den Zugriff auf den Konfigurator: '+configurators.map(deviceLabel).join(', ')+'.':''):'';
 if(!confirm(`Profil „${profileLabel(profile)}“ löschen? ${effect}`))return;
 try{
  await api('/api/couchmate/v2/admin/profiles/'+encodeURIComponent(id),{method:'DELETE',headers:{'Content-Type':'application/json'},body:JSON.stringify({expected_revision:state.revision})});
  await reload();notify('ok','Profil gelöscht',profile.name);
 }catch(error){notify('error','Profil konnte nicht gelöscht werden',error.message)}
}
async function assignProfile(clientID,profileID){
 const c=state.clients.find(c=>c.client_id===clientID),p=state.profiles.find(p=>p.id===profileID);
 if(!c||!p||lockedProfile(p)){render();return}
 const previous=state.profiles.find(p=>p.id===c.profile_id);
 const losesGrant=c.can_manage_room_access&&!canDelegate(p);
 const losesConfigurator=hasConfiguratorGrant(c)&&profileID!==c.profile_id;
 const message=`„${deviceLabel(c)}“ von „${profileLabel(previous)}“ zu „${profileLabel(p)}“ wechseln?`+
  (losesGrant?'\nDieses Gerät verliert mit dem Profilwechsel das Recht zur Verwaltung der Raumrechte.':'')+
  (losesConfigurator?'\nDieses Gerät verliert den Zugriff auf den Konfigurator.':'');
 if((p.ha_user_id||previous?.ha_user_id||losesGrant||losesConfigurator)&&!confirm(message)){render();return}
 try{
  await api('/api/couchmate/v2/admin/clients/'+encodeURIComponent(clientID)+'/profile',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({profile_id:profileID,expected_revision:state.revision})});
  await reload();notify('ok','Profil zugewiesen','Die Änderung wird beim nächsten Abgleich übernommen.');
 }catch(error){await reload();notify('error','Zuweisung fehlgeschlagen',error.message)}
}
async function renameClient(clientID){const client=state.clients.find(item=>item.client_id===clientID);if(!client)return;const name=prompt('Neuer Gerätename',client.device_name||clientKind(client));if(!name?.trim())return;try{await api('/api/couchmate/v2/admin/clients/'+encodeURIComponent(clientID),{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({device_name:name.trim()})});await reload();notify('ok','Gerät umbenannt',name.trim())}catch(error){notify('error','Gerät konnte nicht umbenannt werden',error.message)}}
async function deleteClient(clientID){const client=state.clients.find(item=>item.client_id===clientID);if(!client)return;const kind=clientKind(client),name=client.device_name||kind;if(!confirm(`${kind} „${name}“ löschen? Die Kopplung und der gespeicherte Zugangsschlüssel werden entfernt. Danach muss das Gerät erneut gekoppelt werden.`))return;const button=[...clientPanel.querySelectorAll('[data-client-delete]')].find(item=>item.dataset.clientDelete===clientID),row=button?.closest('.client');row?.querySelectorAll('button,select').forEach(control=>control.disabled=true);try{await api('/api/couchmate/v2/admin/clients/'+encodeURIComponent(clientID),{method:'DELETE'});await reload();notify('ok',`${kind} gelöscht`,`${name} ist nicht mehr gekoppelt.`)}catch(error){await reload();notify('error',`${kind} konnte nicht gelöscht werden`,error.message)}}
async function decodedImage(file){if(typeof createImageBitmap==='function'){try{const bitmap=await createImageBitmap(file,{imageOrientation:'from-image'});return{source:bitmap,width:bitmap.width,height:bitmap.height,close:()=>bitmap.close()}}catch(_){}}const url=URL.createObjectURL(file);return await new Promise((resolve,reject)=>{const image=new Image();image.onload=()=>resolve({source:image,width:image.naturalWidth,height:image.naturalHeight,close:()=>URL.revokeObjectURL(url)});image.onerror=()=>{URL.revokeObjectURL(url);reject(new Error('Das Bild konnte nicht gelesen werden.'))};image.src=url})}
async function processedJPEG(file){if(!file||(file.type&&!['image/jpeg','image/png'].includes(file.type)))throw new Error('Bitte ein JPEG- oder PNG-Bild auswählen.');if(file.size>10*1024*1024)throw new Error('Das Bild darf höchstens 10 MiB groß sein.');const decoded=await decodedImage(file);try{if(decoded.width>8192||decoded.height>8192||decoded.width*decoded.height>32000000)throw new Error('Das Bild ist zu groß. Maximal erlaubt sind 32 Megapixel und 8192 Pixel pro Kante.');const sourceRatio=decoded.width/decoded.height;const targetRatio=16/9;let sx=0,sy=0,sw=decoded.width,sh=decoded.height;if(sourceRatio>targetRatio){sw=Math.floor(decoded.height*targetRatio);sx=Math.floor((decoded.width-sw)/2)}else{sh=Math.floor(decoded.width/targetRatio);sy=Math.floor((decoded.height-sh)/2)}if(sw<1280||sh<720)throw new Error('Das Bild ist für einen TV-Hintergrund zu klein.');const width=Math.min(3840,sw);const height=Math.round(width/targetRatio);const canvas=document.createElement('canvas');canvas.width=width;canvas.height=height;const context=canvas.getContext('2d',{alpha:false});if(!context)throw new Error('Das Bild kann in diesem Browser nicht verarbeitet werden.');context.drawImage(decoded.source,sx,sy,sw,sh,0,0,width,height);const blob=await new Promise((resolve,reject)=>canvas.toBlob(value=>value?resolve(value):reject(new Error('Das Bild konnte nicht verarbeitet werden.')),'image/jpeg',.86));if(blob.size>10*1024*1024)throw new Error('Das verarbeitete Bild ist noch zu groß. Bitte wähle ein weniger detailreiches Bild.');return blob}finally{decoded.close()}}
async function uploadHomeBackground(file){if(!file)return;try{notify('','Zuhause-Hintergrund wird vorbereitet','Das Original bleibt unverändert.');const blob=await processedJPEG(file);await api('/api/couchmate/v2/admin/home-background',{method:'PUT',headers:{'Content-Type':'image/jpeg'},body:blob});await reload();notify('ok','Zuhause-Hintergrund gespeichert','Alle Räume ohne eigenes Bild übernehmen ihn automatisch.')}catch(error){notify('error','Zuhause-Hintergrund konnte nicht gespeichert werden',error.message)}finally{homeBackgroundFile.value=''}}
async function removeGlobalBackground(){if(!state.home_background||!confirm('Gemeinsamen Zuhause-Hintergrund entfernen? Eigene Raumbilder bleiben erhalten; alle anderen Räume wechseln zum generierten CouchMate-Hintergrund.'))return;try{await api('/api/couchmate/v2/admin/home-background',{method:'DELETE'});await reload();notify('ok','Zuhause-Hintergrund entfernt','Räume ohne eigenes Bild verwenden jetzt den generierten CouchMate-Hintergrund.')}catch(error){notify('error','Zuhause-Hintergrund konnte nicht entfernt werden',error.message)}}
async function uploadBackground(areaID,file){if(!file)return;try{notify('','Bild wird vorbereitet','Das Original bleibt unverändert.');const blob=await processedJPEG(file);await api('/api/couchmate/v2/admin/backgrounds/'+encodeURIComponent(areaID),{method:'PUT',headers:{'Content-Type':'image/jpeg'},body:blob});await reload();notify('ok','Raumbild gespeichert','Der Core hat ausschließlich bereinigte 16:9-Versionen gespeichert.')}catch(error){notify('error','Raumbild konnte nicht gespeichert werden',error.message)}finally{const input=document.getElementById('file-'+areaID);if(input)input.value=''}}
async function removeBackground(areaID){const area=state.areas.find(item=>item.id===areaID);if(!area||backgroundSource(area)!=='area')return;const fallback=state.home_background?'den gemeinsamen Zuhause-Hintergrund':'den generierten CouchMate-Hintergrund';if(!confirm(`Eigenes Raumbild für „${area.name}“ entfernen? Danach verwendet der Raum ${fallback}.`))return;try{await api('/api/couchmate/v2/admin/backgrounds/'+encodeURIComponent(areaID),{method:'DELETE'});await reload();notify('ok','Eigenes Raumbild entfernt',`${area.name} verwendet jetzt ${fallback}.`)}catch(error){notify('error','Raumbild konnte nicht entfernt werden',error.message)}}
async function previewBlob(url){if(!previewBlobs.has(url))previewBlobs.set(url,(async()=>{const response=await fetch(url,{headers:auth(),mode:'same-origin',redirect:'error'});if(response.status===401||response.status===403)throw new Error('AUTH');if(!response.ok)throw new Error(`HTTP ${response.status}`);return response.blob()})());return previewBlobs.get(url)}
async function loadPreview(background,previewID,cacheKey,label){const generation=renderGeneration,preview=document.getElementById(previewID),url=background?.admin_preview_url;if(!preview||!url)return;try{const blob=await previewBlob(url);if(generation!==renderGeneration)return;const previous=objectURLs.get(cacheKey);if(previous)URL.revokeObjectURL(previous);const objectURL=URL.createObjectURL(blob);objectURLs.set(cacheKey,objectURL);preview.classList.remove('generated');preview.innerHTML=`<img alt="" aria-hidden="true" src="${objectURL}">`}catch(_){if(generation!==renderGeneration)return;preview.innerHTML=`<span>Vorschau für ${esc(label)} nicht verfügbar</span>`}}
homeBackgroundFile.onchange=()=>uploadHomeBackground(homeBackgroundFile.files?.[0]);removeHomeBackground.onclick=removeGlobalBackground;refreshPairings.onclick=()=>loadPairingRequests({manual:true});document.addEventListener('visibilitychange',()=>{if(document.hidden){clearTimeout(pairingTimer);pairingTimer=null}else loadPairingRequests()});window.addEventListener('online',()=>{updatePairingMeta();loadPairingRequests()});window.addEventListener('offline',()=>{clearTimeout(pairingTimer);pairingTimer=null;updatePairingMeta()});window.addEventListener('beforeunload',()=>{clearTimeout(pairingTimer);clearInterval(pairingCountdownTimer);clearObjectURLs()});pairingCountdownTimer=setInterval(updatePairingCountdowns,1000);
/*CORE_PAGE_LOAD*/
loadCorePage(configurationURL,snapshot=>{
 applyConfiguration(snapshot);
 loadPairingRequests();
});
</script></body></html>'''


HTML = render_page(HTML, "management")
