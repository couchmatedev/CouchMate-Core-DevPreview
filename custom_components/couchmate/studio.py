"""Self-contained Home Assistant administrator layout editor.

No bridge to the paired WebKit page. All reads and writes use a projected
profile and the existing dashboard tile wire format.
"""
DOCUMENT = r'''<!doctype html>
<html lang="de"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src data: blob:; base-uri 'none'; form-action 'none'">
<title>CouchMate Core Dev Preview – TV-Studio</title>
<!--CORE_PAGE_STYLES-->
<style>
[hidden]{display:none!important}
.wrap{padding-top:24px;padding-bottom:38px}
.top{position:static;align-items:center}
#studio{--ring:#43ead5;--soft:#183c3a;font-size:16px}
#studio button,#studio select{color:inherit;font:inherit;min-width:0;background:var(--surface2);border:1px solid var(--line);border-radius:13px;min-height:44px;padding:9px 13px;cursor:pointer}
#studio button{display:inline-flex;align-items:center;justify-content:center;gap:7px;font-size:15px;font-weight:650}
#studio button:not(:disabled):hover,#studio select:not(:disabled):hover{border-color:var(--accent)}
#studio :focus-visible{outline:2px solid var(--ring);outline-offset:3px}
#studio button:disabled,#studio select:disabled{opacity:.42;cursor:default}
#studio button[aria-pressed=true],#studio #preview{background:var(--soft);color:#72ecda;border-color:transparent}
#studio .primary{background:var(--accent);border:0;color:#061a18;min-height:48px;font-size:16px}
#studio .icon{width:1.28em;height:1.28em;flex:none;stroke:currentColor;fill:none;stroke-linecap:round;stroke-linejoin:round;stroke-width:1.8}
#studio .row{display:flex;align-items:center;gap:10px;min-width:0}
#studio label{display:grid;gap:7px;color:var(--muted);font-size:14px;font-weight:550;min-width:0}
#studio label select{width:100%;font-size:16px;color:#f5f7f7;font-weight:550}
#studio .head{display:flex;align-items:end;gap:14px;flex-wrap:wrap;margin-bottom:20px}
#studio .head label{flex:1 1 175px;max-width:330px}
#studio .tools{margin-left:auto}
#studio .tool{width:44px;flex:none;padding:0}
#studio .workspace{display:grid;grid-template-columns:minmax(0,1fr) clamp(312px,26vw,360px);gap:22px;align-items:start}
#studio .notice{font-size:15px;line-height:1.4;margin:0;color:var(--muted);overflow-wrap:anywhere}
#studio .notice.error{color:var(--danger)}
#studio .notice.ok{color:var(--ok)}
#studio .notice.warn{color:var(--warning)}
#studio .notice:empty{display:none}
#studio .inspector{display:grid;gap:15px;padding:19px;border-radius:22px;border:1px solid #ffffff16;background:var(--surface)}
#studio .inspector h2{margin:0;font-size:18px}
#studio .fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
#studio .fields select{font-variant-numeric:tabular-nums}
#studio .current{display:grid;gap:14px}
#studio .grow{flex:1;min-width:0}
#studio .presets{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));background:#0d1216;border-radius:14px;padding:4px;gap:2px}
#studio .presets button{border:0;background:none;min-height:38px;padding:6px 1px;font-size:14px}
#studio .presets button[aria-pressed=true]{background:#263239;color:white;border:0;border-radius:10px}
#studio .danger{color:var(--danger)}
#studio .save-actions{display:grid;gap:12px}
#studio .quiet{color:#70e1d3;background:none;border-color:transparent}
#studio #add{color:#6fe5d4;width:100%}
#studio .below{align-items:flex-start;justify-content:space-between;margin-top:16px}
#studio .below .notice{padding-top:8px;max-width:62ch}
#studio .below button{flex:none;padding-inline:5px}
#studio #board{container-type:inline-size;isolation:isolate;position:relative;overflow:hidden;width:100%;aspect-ratio:16/9;
 background:#122036;border-radius:clamp(10px,2vw,26px);box-shadow:0 12px 30px #03080c42,inset 0 0 0 1px #ffffff18;
 font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums;user-select:none;-webkit-user-select:none}
#studio .cm-horizon,#studio #roomBackground,#studio .plane{position:absolute;inset:0;width:100%;height:100%;z-index:-1}
#studio #roomBackground{object-fit:cover;filter:brightness(.5);pointer-events:none}
#studio .plane{z-index:1}
#studio .tv-header{height:14.5%;display:flex;align-items:center;gap:2cqw;padding:0 4cqw;font-size:max(9px,2.1cqw)}
#studio .tv-header b{display:flex;align-items:center;flex:1;min-width:0;gap:1cqw;font-weight:600;font-size:max(11px,2.66cqw)}
#studio .tv-header b span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#studio #tvRoomIcon{display:flex;flex:none}
#studio .tv-header .icon{color:#77e6d5}
#studio .tv-time{display:flex;align-items:center;justify-content:flex-end;gap:2cqw;min-width:max-content}
#studio #tvWeather{display:flex;align-items:center;flex:none;gap:.8cqw;white-space:nowrap;font-weight:600}
#studio #tvWeather .icon{color:#ffdc89}
#studio #tvWeather small{color:#e0e7f2;font-weight:450;font-size:.92em}
@container(min-width:270px){#studio #tvWeather:not([hidden])+.tv-time{flex:1}}
@container(max-width:539px){#studio #tvWeather small{display:none}}
@container(max-width:269px){#studio #tvWeather{display:none}}
#studio .tv-header time{white-space:nowrap;color:#e0e7f2;font-size:.92em}
#studio .tv-header strong{font-weight:600;white-space:nowrap}
#studio .unit,#studio #board button,#studio .drop{position:absolute;min-height:0;padding:0;border:0}
#studio .unit{background:#ffffff13;border-radius:.65cqw}
#studio #board .slot{display:block;color:white;text-align:left;background:#192939cf;box-shadow:0 .4cqw 1.4cqw #06112428;
 container-type:size;isolation:isolate;touch-action:none;cursor:grab;font-weight:500;line-height:1.15;-webkit-tap-highlight-color:transparent}
#studio #board .slot[aria-pressed=true]{outline:clamp(1.6px,.4cqw,4px) solid var(--ring);z-index:3;box-shadow:0 0 1.7cqw #2ce3c73d}
#studio #board .slot:focus-visible{outline:3px solid white}
#studio #board .slot:disabled{opacity:1;cursor:default;touch-action:auto}
#studio #board .slot.moving{opacity:.42}
#studio #board .plus{background:#07152624;color:#eef8ffbd;min-height:0;border-radius:1.5cqw;font-size:max(14px,2.2cqw)}
#studio #board .plus:hover{color:white;background:#35c5b63b}
#studio .resize{position:absolute;display:grid;place-items:center;right:-3px;bottom:-3px;width:clamp(17px,16cqw,29px);aspect-ratio:1;
 border-radius:50%;background:var(--ring);color:#061b1a;cursor:nwse-resize;box-shadow:0 2px 6px #041e2e45}
#studio .resize .icon{width:62%;height:62%;stroke-width:2.6}
#studio .resize:before{content:'';position:absolute;inset:-16%;border-radius:inherit}
#studio .drop,#studio .swapping .slot[aria-pressed=false]:not(:disabled):after{z-index:5;pointer-events:none;display:grid;place-items:center;
 color:#abfff2;background:#1060579e;outline:2px dashed var(--ring);font-size:clamp(16px,2.8cqw,32px)}
#studio .swapping .slot[aria-pressed=false]:not(:disabled):after{content:"⇄";position:absolute;inset:0;border-radius:inherit;font-size:min(25cqw,34cqh)}
#studio .drop.invalid{background:#881d2588;outline-color:var(--danger);color:#ffd9d9}
#studio .face{position:absolute;inset:0;overflow:hidden;display:flex;flex-direction:column;justify-content:center;align-items:flex-start;
 padding-inline:min(8cqw,15cqh);gap:min(3.8cqw,4.6cqh);border-radius:inherit;background:linear-gradient(128deg,#162638cb,#101e30c7);
 backdrop-filter:blur(16px);-webkit-backdrop-filter:blur(16px);box-shadow:inset 0 1px #ffffff35,inset 0 0 0 1px #ffffff15;pointer-events:none}
#studio .face .label{display:flex;align-items:center;gap:3cqw;font-size:min(8.7cqw,15cqh);font-weight:550;letter-spacing:-.014em;color:#ebf1fa;max-width:100%}
#studio .face .label .icon{color:var(--ico,#83d6ed);width:1.1em;height:1.1em}
#studio .face .value{font-size:min(19.8cqw,33cqh);line-height:1.06;font-weight:510;letter-spacing:-.04em;max-width:100%}
#studio .face .subvalue{font-size:min(7.5cqw,13cqh);color:#d5dde8;font-weight:470;max-width:100%}
#studio .text{min-width:0;display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#studio .face .art{position:absolute;width:min(34cqw,44cqh);height:auto;right:6%;top:50%;transform:translateY(-50%)}
#studio .face .art .icon{width:100%;height:auto;color:#fbe5b3}
#studio .face .has-art{max-width:56%}
#studio .camera{--ico:white;justify-content:flex-start;background:#1a2938;padding-top:min(7cqw,13cqh)}
#studio .camera img{position:absolute;inset:0;height:100%;width:100%;object-fit:cover}
#studio .camera:after{content:"";position:absolute;inset:0;background:linear-gradient(#071326b0,transparent 58%)}
#studio .camera .label{z-index:1}
#studio .camera .placeholder{display:grid;place-items:center;position:absolute;inset:0;color:#7992a8;font-size:min(16cqw,22cqh)}
#studio .light.on{--ico:#ffcf74;background:radial-gradient(ellipse at 86% 60%,#a56b30a8,transparent 71%),linear-gradient(120deg,#302937e3,#392c28e6)}
#studio .light.off,#studio .switch.off{--ico:#becddb}
#studio .light.off .art{filter:grayscale(1) brightness(.77)}
#studio .light.on .art{filter:drop-shadow(0 3px 16px #ffc27c7a)}
#studio .switch.on{--ico:#80f8d8;background:radial-gradient(ellipse at 17% 25%,#21ad9570,transparent 80%),#132839dc}
#studio .climate{--ico:#ffa374}
#studio .climate .value{font-size:min(18cqw,30cqh);line-height:1.16}
#studio .climate .has-art{max-width:70%}
#studio .climate .subvalue{font-size:min(8.7cqw,13cqh);letter-spacing:-.02em}
#studio .climate .art{width:min(28cqw,33cqh);top:50%}
#studio .climate.off .art{filter:grayscale(1)}
#studio .weather .art{width:min(41cqw,56cqh)}
#studio .media_player{--ico:#fcacbd;background:linear-gradient(122deg,#4b344ae6,#282235f2)}
#studio .song{display:flex;align-items:center;gap:4cqw;width:100%;min-width:0}
#studio .song svg{width:min(25cqw,40cqh);height:auto;flex:none;border-radius:3.3cqw}
#studio .song b{font-size:min(9.2cqw,17cqh);font-weight:550}
#studio .song span{font-size:min(7.2cqw,13cqh);color:#eddde7}
#studio .wave{margin-left:auto;display:flex;align-items:center;gap:1cqw}
#studio .wave i{display:block;width:1.2cqw;background:#ffb6c8;border-radius:2cqw}
#studio .energy{--ico:#82edd1;background:linear-gradient(135deg,#183946dc,#102835e8);padding-bottom:13cqh}
#studio .energy .ribbon{position:absolute;width:84%;height:17%;left:8%;bottom:10%}
#studio .energy:not(:has(.ribbon)){padding-bottom:0}
#studio .energy:has(.ribbon){padding-bottom:21cqh}
#studio .energy .value{font-size:min(15cqw,28cqh)}
#studio .security .value,#studio .generic .value{font-size:min(12cqw,25cqh)}
#studio .security.alert{--ico:#ffb184}
#studio .unavailable{--ico:#bdcad6}
#studio .mini .label{font-size:min(11.5cqw,20cqh)}
#studio .mini .value{font-size:min(15cqw,25cqh);font-weight:600}
#studio .mini .compact-row{width:100%;display:flex;align-items:center;justify-content:space-between;gap:3cqw}
#studio .face .badge{display:grid;place-items:center;flex:none;width:min(27cqw,36cqh);aspect-ratio:1;border-radius:50%;background:#ffffff14;color:var(--ico,#83d6ed)}
#studio .badge .icon{width:60%;height:60%}
#studio .on .badge{background:#ffde9e2b;box-shadow:0 0 10cqw #ffb85c50}
#studio .mini.climate .label{font-size:min(10cqw,18cqh)}
#studio .mini.climate .value{font-size:min(23cqw,38cqh)}
#studio .mini.climate .badge{width:min(20cqw,33cqh);background:none;box-shadow:none}
#studio .mini.climate .badge .icon{width:100%;height:100%}
#studio .wide{flex-direction:row;align-items:center;justify-content:space-between;gap:4cqh;padding-inline:13cqh}
#studio .wide .label{font-size:20cqh;gap:5cqh;max-width:41%}
#studio .wide .value{font-size:32cqh;flex:none;max-width:42%}
#studio .wide .subvalue{font-size:18cqh;max-width:29%}
#studio .wide .art{position:static;transform:none;width:62cqh;flex:none}
#studio .wide.climate{display:grid;grid-template-columns:minmax(0,1fr) auto auto;align-content:center;padding-inline:10cqh}
#studio .wide.climate .label{grid-column:1;max-width:100%;font-size:min(5cqw,17cqh);gap:3cqh}
#studio .wide.climate .value{grid-column:1;max-width:100%;font-size:34cqh}
#studio .wide.climate .subvalue{grid-area:1/2/3/3;max-width:min(32cqw,94cqh);font-size:18cqh;white-space:normal}
#studio .wide.climate .art{grid-area:1/3/3/4;width:min(17cqw,54cqh)}
#studio .tall{align-items:center;text-align:center;gap:5cqh}
#studio .tall .label{font-size:12cqw}
#studio .tall .value{font-size:20cqw}
#studio .tall .art{order:-1;position:static;transform:none;width:min(62cqw,32cqh)}
#studio .tall .subvalue{font-size:12cqw;white-space:normal}
#studio .tall .song{flex-direction:column}
#studio .tall .song svg{width:65cqw}
#studio .tall .song b{font-size:12cqw}
#studio .tall .song span{font-size:10cqw}
#studio .tall .wave{display:none}
#studio .tall .song>div{max-width:100%}
#studio .wide .song svg{width:60cqh}
#studio .wide .song{gap:10cqh}
#studio .wide .wave{display:none}
#studio .wide .song b{font-size:23cqh}
#studio .wide .song span{font-size:18cqh}
#studio .wide .label{flex:none}
#studio .face.forecast{flex-direction:column;align-items:stretch;gap:min(3cqw,4cqh);padding:0 6cqw}
#studio .conditions{display:flex;align-items:center;gap:3cqw;font-size:min(15cqw,24cqh);font-weight:550;letter-spacing:-.03em}
#studio .conditions .icon{width:1em;height:1em;color:#ffdc89}
#studio .conditions small{font-size:min(5.5cqw,8.5cqh);margin-left:auto;font-weight:450;letter-spacing:0;color:#e3eaf3;white-space:normal;text-align:right}
#studio .periods{display:flex;align-items:start;border-top:1px solid #fff3;padding-top:min(4cqw,5cqh);font-size:min(5.5cqw,8.8cqh)}
#studio .periods span{display:grid;justify-items:center;flex:1;gap:min(1.7cqw,2.4cqh);color:#e1e9f4}
#studio .periods b{color:white;font-size:1.04em}
#studio .periods small{color:#aac9f0;font-size:.95em}
#studio .periods .sun{color:#ffdc72}
#studio .periods .rain{color:#84d5ff}
#studio .periods.week{font-size:min(4.5cqw,7.8cqh)}
#studio .face.expanded{gap:min(4cqw,4.7cqh);padding-inline:7cqw}
#studio .expanded .subvalue{font-size:min(7.5cqw,11cqh)}
#studio .expanded .art{width:min(27cqw,34cqh);top:40%}
#studio .control-strip{border-radius:8cqw;display:flex;align-items:center;justify-content:space-between;gap:3cqw;
 background:#ffffff14;color:var(--ico);font-size:min(8cqw,10cqh);padding:1.6cqw 4cqw;width:100%}
#studio .meter{height:3.2cqw;border-radius:4cqw;width:100%;background:#ffffff33;display:block;overflow:hidden}
#studio .meter i{height:100%;display:block;background:var(--ico);border-radius:inherit}
#studio .swatches{display:flex;justify-content:space-between;width:100%}
#studio .swatches i{width:10%;aspect-ratio:1;border-radius:100%}
#studio .media_player.mini .song svg{width:min(27cqw,38cqh)}
#studio .media_player.mini .song b{font-size:min(12cqw,19cqh)}
#studio .media_player.mini .song span{font-size:min(10cqw,15cqh)}
#studio .wide.energy{padding-bottom:6cqh}
#studio .wide.energy .ribbon,#studio .tall.energy .ribbon{display:none}
#studio .wide .art~.value,#studio .tall .art~.value{max-width:100%}
#studio.preview-mode .workspace{display:block}
#studio.preview-mode .inspector,#studio.preview-mode .fields,#studio.preview-mode .edit-only,#studio.preview-mode .below{display:none}
#studio dialog{padding:18px;color:inherit;background:#141c20;border:1px solid var(--line);border-radius:20px;width:min(490px,95vw);max-height:90dvh}
#studio dialog::backdrop{background:#030b11b3;backdrop-filter:blur(5px)}
#studio #picker[open]{display:flex;flex-direction:column;gap:14px;overflow:auto;overflow-wrap:anywhere}
#studio #picker h3{margin:0;font-size:20px}
#studio #pickerRoom{color:var(--accent);font-size:14px;font-weight:600;margin-top:3px}
#studio #pickerSections{overflow:auto;overscroll-behavior:contain;min-height:110px}
#studio #picker h4{margin:0 0 8px;font-size:15px}
#studio #placedGroup{margin-top:18px}
#studio .card-choices{display:grid;gap:7px}
#studio .card-choices button{justify-content:flex-start;text-align:left;gap:12px}
#studio .card-choices .icon{color:var(--accent)}
#studio .card-choices small{font-weight:400;display:block;color:var(--muted);margin-top:3px}
#studio #pickerHelp{border-top:1px solid var(--line);padding-top:12px;display:grid;gap:7px}
#studio #pickerHelp p{font-size:14px}
#studio #pickerHelp a{display:flex;align-items:center;justify-content:center;min-height:44px;padding:8px;
 border-radius:13px;font-weight:650;font-size:15px;background:var(--soft);color:#72ecda;text-decoration:none}
@media(max-width:1020px){
 #studio .workspace{grid-template-columns:1fr}
 #studio .inspector{padding:16px}
 #studio .fields{grid-template-columns:repeat(4,minmax(0,1fr))}
 #studio .fields select{padding-inline:6px}
 #studio .below .notice{max-width:none}
}
@media(max-width:590px){
 .wrap{padding:16px 12px 30px}
 .top{gap:13px;padding:0 0 16px}
 .top-actions{gap:0}
 .page-heading>.sub{display:none}
 #studio .head{gap:9px;margin-bottom:12px}
 #studio .head label{flex-basis:40%}
 #studio .tools{width:100%;justify-content:flex-end;gap:6px}
 #studio #preview{margin-left:auto}
 #studio .below{display:block;margin-top:8px}
 #studio .below .notice{font-size:14px}
 #studio .below button{min-height:36px;font-size:14px}
 #studio .inspector{padding:13px;gap:11px}
 #studio .workspace{gap:12px}
 #studio .fields{gap:6px}
 #studio .fields label{font-size:13px}
 #studio .presets button{font-size:13px}
 #studio .current{gap:10px}
}
</style></head>
<body><main class="wrap">
<!--CORE_PAGE_HEADER-->
<section id="studio" aria-label="TV-Layout bearbeiten">
 <header class="head">
  <label>Profil<select id="profile"></select></label>
  <label>Raum<select id="room"></select></label>
  <div class="row tools">
   <button id="undo" class="tool edit-only" aria-label="Rückgängig" title="Rückgängig" data-icon="undo"></button>
   <button id="redo" class="tool edit-only" aria-label="Wiederholen" title="Wiederholen" data-icon="redo"></button>
   <button id="reload" class="tool" aria-label="Neu laden" title="Neu laden" data-icon="reload"></button>
   <button id="preview" aria-pressed="false"></button>
  </div>
 </header>
 <div id="empty" class="notice" role="status" hidden></div>
 <div class="workspace" id="workspace">
  <div>
   <div id="board" role="group" aria-label="Apple TV, 16 zu 9">
    <svg class="cm-horizon" viewBox="0 0 960 540" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      <defs>
        <linearGradient id="cm-evening" x2="0" y2="1">
          <stop stop-color="#122038"/><stop offset=".39" stop-color="#485782"/><stop offset=".61" stop-color="#ba7d8c"/><stop offset=".73" stop-color="#eeb585"/><stop offset="1" stop-color="#325b75"/>
        </linearGradient>
        <radialGradient id="cm-amber"><stop stop-color="#ffce96"/><stop offset="1" stop-color="#f8a78d" stop-opacity="0"/></radialGradient>
        <radialGradient id="cm-night"><stop stop-color="#287d8e" stop-opacity=".85"/><stop offset="1" stop-color="#184d70" stop-opacity="0"/></radialGradient>
      </defs>
      <path fill="url(#cm-evening)" d="M0 0h960v540H0z"/>
      <ellipse cx="0" cy="230" rx="600" ry="540" fill="url(#cm-night)"/>
      <ellipse cx="776" cy="322" rx="438" ry="342" fill="url(#cm-amber)"/>
      <path fill="#545574" d="M0 259l99-38 25 3 97-48 18 2 53-32 19 6 80 61 47 12 35 33 12-4 55 18 72-25 16 1 124-54 15 7 11-2 147 91 35-33v283H0z"/>
      <path fill="#323f5e" d="M0 175l78 42 23-5 55 38 29 2 26 18 24-1 75 28 178 29 55-4 71-23 74 5 41-15 58-38 24 11 44-14 40-40 29 5 36-26v353H0z"/>
      <path fill="#1e344b" d="M0 234l92 54 87 30 55-3 52 21 165 17 89 6 69-17 58-8 43-12 104-17 47-28 99-21v284H0z"/>
      <path fill="#142b3c" d="M0 291l96 31 64 6 52 16 112 21 125 21 195-17 89-10 110-26 117-37v244H0z"/>
      <path fill="#0d1e30" d="M0 325l74 30 95 14 46 18 134 16 127 23 126-9 204-36 154-61v220H0z"/>
    </svg>
    <img id="roomBackground" alt="" draggable="false" hidden>
    <div class="tv-header">
     <b><i id="tvRoomIcon" hidden></i><span id="tvRoom"></span></b>
     <span id="tvWeather" role="img" hidden></span>
     <span class="tv-time"><time id="today"></time><strong id="clock"></strong></span>
    </div>
    <div id="plane" class="plane"></div>
   </div>
   <div class="row below"><p class="notice" id="hint">Ziehe eine Karte an ihren Platz. An der türkisen Ecke änderst du die Größe.</p>
    <button class="quiet" id="automatic" hidden>Automatisches Layout</button>
   </div>
  </div>
  <aside class="inspector">
    <div class="row"><h2 class="grow">Layout</h2><span class="notice" id="dirty"></span></div>
    <div class="current" id="current">
      <div class="row">
        <label class="grow">Karte<select id="source"></select></label>
        <button id="swap" class="tool" aria-label="Tauschen" title="Tauschen" data-icon="swap"></button>
        <button id="remove" class="tool danger" aria-label="Karte entfernen" title="Karte entfernen" data-icon="trash"></button>
      </div>
      <div class="presets">
        <button data-size="2,2">Mini</button><button data-size="4,2">Breit</button>
        <button data-size="4,4">Mittel</button><button data-size="6,4">Groß</button>
      </div>
      <div class="fields">
        <label>Breite<select id="w"></select></label><label>Höhe<select id="h"></select></label>
        <label>Spalte<select id="x"></select></label><label>Zeile<select id="y"></select></label>
      </div>
    </div>
    <button id="add" data-icon="plus">Karte hinzufügen</button>
    <div class="save-actions">
      <button class="primary" id="saveStudio">TV-Layout speichern</button>
      <p class="notice" role="status" aria-live="polite" id="message"></p>
    </div>
  </aside>
 </div>
 <dialog id="picker" aria-labelledby="pickerHeading">
   <div class="row"><div class="grow"><h3 id="pickerHeading">Karte hinzufügen</h3><div id="pickerRoom"></div></div>
   <button id="cancel" class="tool" aria-label="Schließen" data-icon="cancel"></button></div>
   <div id="pickerSections">
     <h4>Verfügbare Karten</h4>
     <p class="notice" id="emptyChoices"></p>
     <div id="choices" class="card-choices"></div>
     <div id="placedGroup">
       <h4>Bereits platziert</h4>
       <div id="placedChoices" class="card-choices"></div>
     </div>
   </div>
   <div id="pickerHelp">
     <a id="openDevices" target="_blank" rel="noopener noreferrer">Geräte &amp; Funktionen ↗</a>
     <p class="notice">Weitere Geräte für diesen Raum im neuen Tab freigeben und die Auswahl speichern. Danach das TV-Studio neu laden. Die Profilrechte gelten weiterhin.</p>
     <p class="notice warn" id="draftWarning" hidden>Speichere zuerst deine Entwürfe. Beim Neuladen gehen ungespeicherte Änderungen verloren.</p>
   </div>
 </dialog>
</section>
</main><script>
/*CORE_CONFIG_TRANSPORT*/
/*CORE_PAGE_LOAD*/
(()=>{
'use strict';
const byID=id=>document.getElementById(id);
const root=byID('studio'), board=byID('board'), plane=byID('plane'), picker=byID('picker');
const profile=byID('profile'), room=byID('room'), source=byID('source'), save=byID('saveStudio');
const endpoint='/api/couchmate/v2/admin/studio';
const esc=value=>String(value??'').replace(/[<>"'&]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
const paths={
  entry:'<path d="M3 21h18M5 21V4a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v17M6 3l8 3v15M11 13v1"/>',
  hall:'<path d="M3 3h18v18H3zM3 3l5 5h8l5-5M8 8v8h8V8M3 21l5-5m8 0 5 5M12 5h.01"/>',
  dining:'<path d="M4 3v6a4 4 0 0 0 8 0V3M8 3v18M20 3q-5 3-5 11h5m0-11v18"/>',
  kitchen:'<rect x="5" y="2" width="14" height="19" rx="2"/><path d="M5 10h14M9 6v1m0 6v3m-2 5v1m10-1v1"/>',
  terrace:'<path d="M2 11Q12-4 22 11H2Zm6 0q4-14 8 0m-4 0v10m-5 0h10M3 14v4h5m-5 0v3m18-7v4h-5m5 0v3"/>',
  bath:'<path d="M2 12h20m-19 0 1 4a4 4 0 0 0 4 3h8a4 4 0 0 0 4-3l1-4M7 19l-1 2m11-2 1 2M5 12V6a3 3 0 0 1 6 0M9 7h4"/>',
  toilet:'<path d="M4 3h6v9H4zM4 12h17a7 7 0 0 1-7 6H8a6 6 0 0 1-4-6Zm5 6-1 3h8l-1-3M7 6h.01"/>',
  garden:'<path d="M4 17C0 6 13 7 21 3c0 12-4 19-15 16M3 21l12-11"/>',
  office:'<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M12 17v4M8 21h8M3 14h18"/>',
  bedroom:'<path d="M2 20V5m0 11h20v4m0-4v-5a3 3 0 0 0-3-3h-8v8"/><circle cx="6.5" cy="10" r="2"/>',
  garage:'<path d="M2 21V8l10-5 10 5v13M6 21V10h12v11M6 14h12M6 18h12"/>',
  laundry:'<rect x="4" y="2" width="16" height="20" rx="2"/><circle cx="12" cy="14" r="5"/><path d="M7 6h2m7 0h.1M7 14q2-2 5 0t5 0"/>',
  children:'<path d="m3 8 9-5 9 5v9l-9 5-9-5Zm0 0 9 5 9-5m-9 5v9M7 5l9 5"/>',
  basement:'<path d="M2 11 12 3l10 8M5 10v11h14V10M12 9v8m-3-3 3 3 3-3"/>',
  stairs:'<path d="M2 20h5v-5h5v-5h5V5h5M3 11l7-7H4m6 0v6"/>',
  living:'<path d="M5 12V8a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v4M4 12a2 2 0 0 0-2 2v4h20v-4a2 2 0 0 0-2-2 2 2 0 0 0-2 2H6a2 2 0 0 0-2-2ZM5 18v2m14-2v2"/>',
  light:'<path d="M9 18h6M10 22h4M8.5 14.5A6 6 0 1 1 15.5 14.5c-1 .8-1.5 1.8-1.5 3h-4c0-1.2-.5-2.2-1.5-3Z"/>',
  plug:'<path d="M8 3v5m8-5v5M5 8h14v5a7 7 0 0 1-14 0V8ZM12 20v2"/>',
  climate:'<path d="M14 14.8V5a2 2 0 0 0-4 0v9.8a4 4 0 1 0 4 0ZM12 11v6"/>',
  cover:'<rect x="4" y="3" width="16" height="18" rx="1"/><path d="M4 8h16M4 13h16M4 18h16"/>',
  camera:'<rect x="3" y="6" width="15" height="13" rx="2"/><circle cx="10.5" cy="12.5" r="3"/><path d="m18 10 3-2v9l-3-2M7 6l1-2h5l1 2"/>',
  alarm:'<path d="M12 2 4 5v6c0 5 3.5 8.5 8 11 4.5-2.5 8-6 8-11V5zM12 7v6m0 3h.01"/>',
  contact:'<rect x="4" y="3" width="10" height="18" rx="1"/><path d="M14 4h6v16h-6M11 12h.01"/>',
  sensor:'<path d="M4 19V5M4 19h16m-13-4 3-4 3 2 5-7"/>',
  scene:'<path d="m12 2 1.9 6.1L20 10l-6.1 1.9L12 18l-1.9-6.1L4 10l6.1-1.9L12 2ZM19 18l.6 1.4L21 20l-1.4.6L19 22l-.6-1.4L17 20l1.4-.6L19 18Z"/>',
  script:'<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8m-8 4h4"/>',
  timer:'<circle cx="12" cy="13" r="8"/><path d="M12 13V8m0 5 3 2M9 2h6"/>',

  energy:'<path d="M14 2 4 14h7l-1 8 10-12h-7z"/>',
  media_player:'<path d="M10 18V5l10-2v13M10 9l10-2"/><ellipse cx="7" cy="18" rx="3" ry="2.5"/><ellipse cx="17" cy="16" rx="3" ry="2.5"/>',
  cloud:'<path d="M5 18a4 4 0 0 1-1-8 7 7 0 0 1 13-1 4.5 4.5 0 1 1 1 9Z"/>',
  partlySun:'<path d="M8 11a5 5 0 1 1 9-2M12 1v2m6 2 2-2M6 5 4 3M5 10H2M7 21a4 4 0 0 1 0-8 6 6 0 0 1 11-1 4.5 4.5 0 1 1 0 9Z"/>',
  partlyMoon:'<path d="M10 10a7 7 0 0 1 6-8 7 7 0 0 0 6 8 7 7 0 0 1-4 5M5 21a3 3 0 1 1 0-6 5 5 0 0 1 10-1 3.5 3.5 0 1 1 0 7Z"/>',
  fog:'<path d="M4 10a3 3 0 0 1 2-4 6 6 0 0 1 11 0 4 4 0 0 1 4 4M3 13h18M5 17h15M3 21h14"/>',
  hail:'<path d="M6 14a3 3 0 0 1-1-6 6 6 0 0 1 12-1 3.5 3.5 0 1 1 1 7ZM6 18h.1m5 3h.1m2-4h.1m5 2h.1"/>',
  rain:'<path d="M6 14a3 3 0 0 1-1-6 6 6 0 0 1 12-1 3.5 3.5 0 1 1 1 7ZM8 17l-2 4m7-4-2 4m7-4-2 4"/>',
  snow:'<path d="M12 2v20M3 7l18 10M3 17 21 7M9 4l3 3 3-3M9 20l3-3 3 3M5 11l2-2-1-3m12 12-1-3 2-2m-14 0 2 2-1 3M18 6l-1 3 2 2"/>',
  wind:'<path d="M3 9h11a3 3 0 1 0-3-3M3 13h16a2 2 0 1 0-2-2M3 17h10a2 2 0 1 1-2 2"/>',
  sun:'<circle cx="12" cy="12" r="5"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1"/>',
  moon:'<path d="M10 3a9 9 0 1 0 11 11A8 8 0 0 1 10 3Z"/>',
  undo:'<path d="M8 5 3 10l5 5M3 10h12a5 5 0 1 1 0 10h-2"/>',
  redo:'<path d="m16 5 5 5-5 5m5-5H9a5 5 0 1 0 0 10h2"/>',
  reload:'<path d="M20 6v5h-5M20 11a8 8 0 1 0-1 5"/>',
  preview:'<rect x="2" y="4" width="20" height="14" rx="3"/><path d="M8 21h8"/>',
  edit:'<path d="M4 16 17 3l4 4L8 20l-5 1Zm10-10 4 4"/>',
  swap:'<path d="M3 8h18l-5-5m5 13H3l5 5"/>',
  plus:'<path d="M12 4v16M4 12h16"/>',cancel:'<path d="m6 6 12 12m0-12L6 18"/>',
  trash:'<path d="M3 6h18M6 6l1 15h10l1-15M9 6V3h6v3m-5 4v7m4-7v7"/>',
  resize:'<path d="M3 10V3h7M3 3l7 7m11 4v7h-7m7 0-7-7"/>',
  lock:'<rect x="4" y="10" width="16" height="11" rx="3"/><path d="M8 10V7a4 4 0 1 1 8 0v3"/>',
  unknown:'<circle cx="12" cy="12" r="9"/><path d="M9 9a3 3 0 1 1 4 3l-1 2m0 3h.01"/>'
};
function icon(kind){
  return `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${paths[kind]||paths.unknown}</svg>`;
}
root.querySelectorAll('[data-icon]').forEach(el=>el.insertAdjacentHTML('afterbegin',icon(el.dataset.icon)));
// Only a local symbol key reaches the SVG renderer. HA values are plain text.
const roomSymbols=[
 ['entry','door door-open door-closed door-closed-lock door-sliding door-sliding-open doorbell doorbell-video home-import',/\b(eingang(sbereich)?|hauseingang|wohnungseingang|windfang|entree|haustue?r|diele|entry(way)?|entrance|foyer|front door)\b/],
 ['hall','coat-rack hanger walk',/\b(flur|korridor|gang|hall(way)?|corridor)\b/],
 ['stairs','stairs stairs-up stairs-down',/\b(treppe(nhaus)?|stairs|staircase|stairwell)\b/],
 ['terrace','balcony table-picnic umbrella-beach patio-heater',/\b((dach)?terrasse|balkon|loggia|terrace|balcony|patio|roof deck)\b/],
 ['dining','silverware silverware-fork-knife silverware-variant table-chair',/\b(ess(zimmer|bereich|platz|ecke)|dining( room| area)?)\b/],
 ['kitchen','fridge fridge-top fridge-bottom stove chef-hat countertop',/\b((wohn)?kue?che|kitchen)\b/],
 ['toilet','toilet human-male-female',/\b((gae?ste)?wc|toilet(te)?|restroom|powder room)\b/],
 ['bath','shower shower-head bathtub',/\b((gae?ste)?bad(ezimmer)?|duschbad|dusche|bath(room)?|shower)\b/],
 ['office','desk desk-lamp laptop desktop-mac monitor office-building',/\b(bue?ro|arbeitszimmer|office|homeoffice|study)\b/],
 ['laundry','washing-machine tumble-dryer laundry',/\b(waschkue?che|waschraum|hauswirtschaft(sraum)?|hwr|laundry|utility)\b/],
 ['children','baby baby-carriage teddy-bear cradle toy-brick',/\b(kinderzimmer|kinderstube|kinder|spielzimmer|kids|children|nursery|playroom)\b/],
 ['bedroom','bed bed-double bed-single king-bed bunk-bed',/\b((eltern)?schlafzimmer|schlafen|gae?stezimmer|bedroom|guest room)\b/],
 ['garage','garage garage-open garage-variant garage-open-variant car carport',/\b((doppel)?garage|carport)\b/],
 ['garden','flower tree sprout leaf shovel grass flower-tulip',/\b((vor)?garten|garden|yard|backyard)\b/],
 ['basement','home-floor-b1 home-floor-b2 home-floor-negative-1',/\b(keller(raum)?|abstellraum|storage|basement|cellar)\b/],
 ['living','sofa sofa-single armchair',/\b(wohnzimmer|wohnbereich|wohnstube|stube|livingroom|living room|living area|lounge)\b/],
 ['preview','television television-classic']
];
const roomByMDI=new Map(roomSymbols.flatMap(([kind,aliases])=>aliases.split(' ').map(key=>['mdi:'+key,kind])));
function showRoomHeader(room){
 const name=String(room?.name??'');
 const words=name.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-z]+/g,' ');
 const explicit=typeof room?.icon==='string'&&roomByMDI.get(room.icon.replace(/-outline$/,''));
 const kind=explicit||roomSymbols.find(([, ,pattern])=>pattern?.test(words))?.[0];
 const badge=byID('tvRoomIcon');
 badge.hidden=!kind;
 badge.dataset.icon=kind||'';
 badge.innerHTML=kind?icon(kind):'';
 byID('tvRoom').textContent=name;
}
const cover=`<svg viewBox="0 0 76 76" aria-hidden="true">
          <defs><linearGradient id="cm-cover" x2=".36" y2="1"><stop stop-color="#453764"/><stop offset=".55" stop-color="#e3787a"/><stop offset="1" stop-color="#ffa371"/></linearGradient></defs>
          <path fill="url(#cm-cover)" d="M0 0h76v76H0z"/>
          <circle cx="47" cy="32" r="14" fill="#ffe1a3"/>
          <path fill="#a4576d" d="M0 42l22-8 16 7 38-15v50H0z"/>
          <path fill="#61395c" d="M0 33l20 5 16 9 23 1 17-11v39H0z"/>
          <path fill="#2b264e" d="M0 55l31-5 15 5 30-10v31H0z"/>
          <path fill="#191a34" d="M0 60l17-4 43 11 16-3v12H0z"/>
        </svg>`;
const lamp=`<svg class="cm-lamp" viewBox="0 0 90 114" aria-hidden="true">
        <defs>
          <linearGradient id="cm-shade" x2="1" y2="0"><stop stop-color="#edaa56"/><stop offset=".48" stop-color="#fff3c9"/><stop offset="1" stop-color="#dc8b45"/></linearGradient>
          <linearGradient id="cm-beam" x2="0" y2="1"><stop stop-color="#ffd581" stop-opacity=".82"/><stop offset="1" stop-color="#eeb26c" stop-opacity="0"/></linearGradient>
        </defs>
        <path d="M14 48h62l16 53H-2Z" fill="url(#cm-beam)"/>
        <rect x="43" y="46" width="4" height="51" rx="2" fill="#d2a16a"/>
        <ellipse cx="45" cy="97" rx="20" ry="4" fill="#cd9760"/>
        <path d="M14 48l10-37q20-5 42 0l10 37Z" fill="url(#cm-shade)"/>
        <ellipse cx="45" cy="48" rx="31" ry="4" fill="#fff3c4"/>
      </svg>`;
const moon=`<svg viewBox="0 0 100 90" aria-hidden="true" class="cm-weathericon">
       <defs>
        <linearGradient id="cm-moon" x2=".6" y2="1"><stop stop-color="#fff5c4"/><stop offset="1" stop-color="#f3b86a"/></linearGradient>
        <linearGradient id="cm-cloud" x2=".3" y2="1"><stop stop-color="#ffffff"/><stop offset="1" stop-color="#a1bcda"/></linearGradient>
       </defs>
       <path d="M49 10A27 27 0 1 0 85 43 29 29 0 0 1 49 10Z" fill="url(#cm-moon)"/>
       <path d="M69 5l2 8 7 2-7 2-2 8-2-8-7-2 7-2ZM87 22l1 4 4 1-4 1-1 4-1-4-4-1 4-1ZM14 28l1 4 4 1-4 1-1 4-1-4-4-1 4-1Z" fill="#ffefc0"/>
       <path d="M20 78a13 13 0 0 1-1-26 21 21 0 0 1 40-1 14 14 0 1 1 3 27Z" fill="url(#cm-cloud)"/>
      </svg>`;
function gauge(fraction,active){
 const value=Number.isFinite(fraction)?Math.max(0,Math.min(1,fraction)):0;
 return `<svg class="cm-gauge" viewBox="0 0 100 100" aria-hidden="true">
   <path d="M20 81a42 42 0 1 1 60 0" fill="none" stroke="#f8f6ea" stroke-opacity=".16" stroke-width="8" stroke-linecap="round"/>
   <path d="M20 81a42 42 0 1 1 60 0" fill="none" stroke="#ffac7a" pathLength="100" stroke-dasharray="${value*100} 100" stroke-width="8" stroke-linecap="round"/>
   ${active?'<path fill="#ffbe92" d="M46 30c2 15-12 15-12 30a16 16 0 0 0 32-1q0-9-5-14-1 9-5 9c2-13-5-19-10-24Z"/>':'<path d="M44 60V35a6 6 0 0 1 12 0v25a10 10 0 1 1-12 0Z" fill="none" stroke="#bce3ff" stroke-width="5"/>'}
 </svg>`;
}
function clock(){
 const now=new Date();
 byID('today').textContent=now.toLocaleDateString('de-DE',{weekday:'short',day:'numeric',month:'short'});
 byID('clock').textContent=now.toLocaleTimeString('de-DE',{hour:'2-digit',minute:'2-digit'});
}
clock();setInterval(clock,15000);
const numeric=v=>v==null||v===''||typeof v==='boolean'||!Number.isFinite(+v)?null:+v;
const fmt=(n,d=1)=>n.toLocaleString('de-DE',{maximumFractionDigits:d});
const usable=e=>e&&!!e.state&&!['unknown','unavailable'].includes(e.state);
function device(e){
 const [domain]=e.entity_id.split('.'), a=e.attributes||{}, s=e.state;
 const title=domain==='climate'?(String(e.name??'').trim()||'Klima'):(e.name||e.entity_id);
 const result={id:e.entity_id,title,name:title,kind:domain,symbol:domain,value:'',detail:'',active:s==='on'};
 if(!usable(e))return {...result,kind:'unavailable',symbol:'unknown',value:'Nicht verfügbar'};
 const state=({on:'An',off:'Aus',closed:'Zu',open:'Offen',opening:'Öffnet',closing:'Schließt',
  heat:'Heizen',cool:'Kühlen',playing:'Wiedergabe',idle:'Bereit',paused:'Pausiert',active:'Läuft'})[s]||s;
 if(domain==='light'){
   const level=numeric(a.brightness);
   result.value=s==='on'&&level!=null?fmt(Math.max(0,Math.min(100,level/2.55)),0)+' %':state;
   result.level=level===null?null:Math.max(0,Math.min(1,level/255));
   result.colour=a.supported_color_modes?.some(mode=>['hs','xy','rgb','rgbw','rgbww'].includes(mode));
   if(Array.isArray(a.hs_color))result.hue=numeric(a.hs_color[0]);
 }else if(domain==='switch'){
   result.symbol='plug';result.value=state;
 }else if(domain==='climate'){
   const current=numeric(a.current_temperature), target=numeric(a.temperature), humidity=numeric(a.current_humidity??a.humidity);
   result.value=current===null?state:fmt(current)+'°';
   result.detail=[target!==null?'Ziel '+fmt(target)+'°':'',humidity!==null&&humidity>=0&&humidity<=100?fmt(humidity,0)+' %':''].filter(Boolean).join(' · ');
   result.active=s!=='off';result.fraction=(target??current)!==null?((target??current)-5)/25:null;
   result.mode=({auto:'Automatisch',heat_cool:'Heizen/Kühlen',dry:'Trocknen',fan_only:'Lüften'})[s]||state;
   result.setpoint=target!==null;
 }else if(domain==='camera'||domain==='image'){
   result.kind='camera';result.symbol='camera';
 }else if(domain==='media_player'){
   result.title='Musik';result.value=a.media_title||title;result.active=s==='playing';
   result.level=numeric(a.volume_level);
   result.detail=(result.active&&a.media_artist)||state;
 }else{
   result.kind='generic';result.symbol=({cover:'cover',timer:'timer',scene:'scene',script:'script',binary_sensor:'contact'})[domain]||'sensor';
   result.value=['scene','script'].includes(domain)?(s==='on'?'Aktiv':'Bereit'):state;
   if(domain==='cover'){
     const pos=numeric(a.current_position);
     result.active=s==='open'||s==='opening';
     if(s==='closed') result.value='Geschlossen';
     if(s==='open'||s==='stopped') result.value=pos>0&&pos<100?fmt(pos,0)+' %':(s==='stopped'?'Gestoppt':state);
   }
   if(domain==='sensor'&&numeric(s)!==null) result.value=fmt(+s,2)+(a.unit_of_measurement?' '+a.unit_of_measurement:'');
 }
 return result;
}
const weatherLabels={'clear-night':'Klare Nacht',sunny:'Sonnig',cloudy:'Bewölkt',partlycloudy:'Leicht bewölkt',fog:'Nebel',rainy:'Regen',
 pouring:'Starkregen',snowy:'Schnee','snowy-rainy':'Schneeregen',lightning:'Gewitter','lightning-rainy':'Gewitter mit Regen',
 windy:'Windig','windy-variant':'Windig und wolkig',hail:'Hagel',exceptional:'Unwetter'};
function showHeaderWeather(card){
 const badge=byID('tvWeather'),state=data?.weather?.state,temp=data?.weather?.attributes?.temperature;
 badge.hidden=true;badge.replaceChildren();badge.removeAttribute('aria-label');
 if(!card?.detail||!Object.hasOwn(weatherLabels,state)||
    !(typeof temp==='number'||(typeof temp==='string'&&temp.trim())))return;
 const symbol=state==='partlycloudy'?(card.moon?'partlyMoon':'partlySun'):
   state==='fog'||state==='hail'?state:card.symbol;
 badge.innerHTML=icon(symbol)+esc(card.value)+'<small>'+esc(card.detail)+'</small>';
 badge.setAttribute('aria-label','Wetter, '+card.value+', '+card.detail);
 badge.hidden=false;
}
function sources(data,currentRoom){
 const items=new Map();
 function add(item){items.set(item.id,{name:item.title,...item});}
 const weather=data.weather, energy=data.energy_dashboard, security=data.security_dashboard;
 if(usable(weather)){
   const t=numeric(weather.attributes?.temperature);
   const detail=weatherLabels[weather.state]||weather.state;
   const symbol=({'clear-night':'moon',sunny:'sun',rainy:'rain',pouring:'rain',snowy:'snow','snowy-rainy':'snow',
     lightning:'energy','lightning-rainy':'energy',windy:'wind','windy-variant':'wind'})[weather.state]||'cloud';
   add({id:'@weather',kind:'weather',title:'Wetter',value:t===null?detail:fmt(t,0)+'°',detail:t===null?'':detail,
        symbol,hours:weather.hourly||[],days:weather.forecast||[],
        moon:weather.state==='partlycloudy'&&(new Date().getHours()<6||new Date().getHours()>=18)});
 }
 const total=numeric(energy?.totals?.home_consumption), watts=numeric(energy?.current_power_w);
 if(energy?.enabled){
   const today=total===null?'':fmt(total)+' '+(energy.unit||'kWh');
   add({id:'@energy',kind:'energy',title:'Energie',symbol:'energy',value:watts===null?today||'Keine Daten':fmt(watts,0)+' W',
        detail:watts===null?(today?'Heute':''):today?'Heute  '+today:'Jetzt',hourly:energy.hourly});
 }
 if(security?.enabled){
   const contacts=security.contacts||[], open=contacts.filter(e=>e.state==='on'||e.state==='open').length;
   const alarm=security.alarms?.some(e=>e.state==='triggered');
   const value=alarm?'Alarm ausgelöst':open?open+' offen':!contacts.length?'Keine Kontakte':contacts.some(e=>!usable(e))?'Status unbekannt':'Alle geschlossen';
   add({id:'@security',kind:'security',title:'Sicherheit',symbol:'alarm',value,active:alarm||open>0});
 }
 const supported=['climate','light','switch','media_player','camera','image','cover','scene','script','timer','sensor','binary_sensor'];
 for(const e of currentRoom.entities){
   if(supported.includes(e.entity_id.split('.')[0]))add(device(e));
 }
 return items;
}
function energyChart(rows){
 const values=(rows||[]).map(r=>numeric(r.home_consumption));
 const peak=Math.max(0,...values.filter(x=>x!=null));
 if(!peak)return '';
 const bars=values.map((v,i)=>v===null||v<=0?'':`<rect x="${i*10}" y="${100-v/peak*99}" width="8" height="${v/peak*99}" rx="1"/>`).join('');
 return `<svg class="ribbon" viewBox="0 0 ${10*values.length} 100" preserveAspectRatio="none" fill="#58e2ca" fill-opacity="0.45" aria-hidden="true">${bars}</svg>`;
}
function weatherForecast(c,t,large){
 const daily=c.days.length&&(large||!c.hours.length);
 const samples=(daily?c.days:c.hours).slice(0,large?7:Math.min(t.w,6));
 const degrees=v=>numeric(v)===null?'–':fmt(+v,0)+'°';
 const low=daily&&large&&samples.some(r=>numeric(r.templow)!==null);
 const series=samples.map(r=>{
   const date=new Date(r.datetime);
   const label=!Number.isFinite(date.getTime())?'–':daily?date.toLocaleDateString('de-DE',{weekday:'short',...(r.datetime.length===10?{timeZone:'UTC'}:{})}):
     date.toLocaleTimeString('de-DE',{hour:'2-digit',minute:'2-digit'});
   const symbol=({sunny:'sun','clear-night':'moon',rainy:'rain',pouring:'rain',snowy:'snow',windy:'wind',lightning:'energy'})[r.condition]||'cloud';
   return '<span>'+esc(label)+'<span class="'+symbol+'">'+icon(symbol)+'</span><b>'+degrees(r.temperature)+'</b>'+
     (low?'<small>'+degrees(r.templow)+'</small>':'')+'</span>';
 }).join('');
 return '<div class="conditions">'+icon(c.symbol)+esc(c.value)+'<small class="text">'+esc(c.detail)+'</small></div>'+
   '<div class="periods'+(daily?' week':'')+'">'+series+'</div>';
}
function meter(value){
 return '<span class="meter"><i style="width:'+clamp(value*100,0,100)+'%"></i></span>';
}
function face(c,t,i){
 const ratio=(t.w*STEP_X-GAP)/(t.h*STEP_Y-GAP);
 const large=t.w>=4&&t.h>=4&&(t.w>=5||t.h>=5), mini=t.w+t.h<=5;
 const forecast=c.kind==='weather'&&t.w>=4&&t.h>=3&&(c.hours.length||c.days.length);
 const wide=!mini&&!large&&!forecast&&ratio>2.35,tall=!mini&&!large&&!forecast&&ratio<1/1.32;
 const camera=c.kind==='camera', art=!mini&&!camera;
 const style=c.kind+' '+(c.active?'on':'off')+(c.kind==='security'&&c.active?' alert':'')+
   (camera?'':forecast?' forecast':large?' expanded':mini?' mini':wide?' wide':tall?' tall':'');
 const label=`<span class="label">${icon(c.symbol)}<span class="text">${esc(c.title)}</span></span>`;
 const number=`<span class="value text">${esc(c.value)}</span>`;
 const detail=c.detail?`<span class="subvalue text">${esc(c.detail)}</span>`:'';
 let inside='';
 if(camera){
   inside=`<span class="placeholder">${icon('camera')}</span><img data-camera="${i}" alt="" hidden>${label}`;
 }else if(forecast){
   inside=weatherForecast(c,t,large);
 }else if(mini&&c.kind!=='media_player'){
   inside=`<span class="compact-row"><span class="badge">${icon(c.symbol)}</span>${number}</span>`+
       `<span class="label text">${esc(c.title)}</span>`;
 }else if(c.kind==='media_player'){
   const waves=c.active&&!mini&&!large?'<div class="wave">'+[5,10,7,9,5].map(h=>`<i style="height:${h}cqw"></i>`).join('')+'</div>':'';
   inside=(mini?'':label)+'<div class="song">'+cover.replaceAll('cm-cover','cm-cover-'+i)+'<div class="text"><b class="text">'+esc(c.value)+'</b><span class="text">'+esc(c.detail)+'</span></div>'+waves+'</div>';
   if(large)inside+='<div class="control-strip">'+(c.active?'Ⅱ':'▶')+
     (c.level===null?'':meter(c.level)+fmt(c.level*100,0)+'%')+'</div>';
 }else{
   let picture='';
   if(art&&c.kind==='climate')picture=gauge(c.fraction,c.active);
   if(art&&c.kind==='weather')picture=c.moon?moon:icon(c.symbol);
   if(art&&c.kind==='light')picture=lamp.replaceAll('cm-shade','cm-shade-'+i).replaceAll('cm-beam','cm-beam-'+i);
   const artElement=picture?`<span class="art">${picture}</span>`:'';
   const headline=picture&&!wide&&!tall?`<span class="value text has-art">${esc(c.value)}</span>`:number;
   inside=label+headline+detail+artElement;
   if(c.kind==='energy'&&t.w>=3&&t.h>=3)inside+=energyChart(c.hourly);
   if(c.kind==='climate'&&large)inside+='<div class="control-strip">'+(c.setpoint?'−':'')+'<span class="text">'+esc(c.mode)+'</span>'+(c.setpoint?'+':'')+'</div>';
   if(c.kind==='light'&&c.active&&c.level!==null&&!wide&&!tall)inside+=meter(c.level);
   if(c.kind==='light'&&c.colour&&large)inside+='<div class="swatches">'+['#ff4646','#ff993e','#ffef41','#3dfc5c','#4376ff','#b34aff','#fff'].map(x=>'<i style="background:'+x+'"></i>').join('')+'</div>';
 }
 const tint=c.kind==='light'&&c.active&&Number.isFinite(c.hue)?' style="--ico:hsl('+c.hue+' 92% 70%);background:radial-gradient(ellipse at 86% 60%,hsl('+c.hue+' 60% 48% / .65),transparent 80%),#292338"':'';
 return `<div class="face ${style}"${tint}>${inside}</div>`;
}
// Same 12 × 8 grid and 16:9 board in both native apps.
const COLS=12, ROWS=8, GAP=.012, STEP_X=(.92+GAP)/COLS, STEP_Y=(.78*9/16+GAP)/ROWS;
const clone=x=>JSON.parse(JSON.stringify(x));
const clamp=(n,lo,hi)=>Math.min(hi,Math.max(lo,n));
const overlaps=(a,b)=>a.x<b.x+b.w&&b.x<a.x+a.w&&a.y<b.y+b.h&&b.y<a.y+a.h;
function fits(tiles,t,except=-1){
 return [t.x,t.y,t.w,t.h].every(Number.isInteger)&&t.x>=0&&t.y>=0&&t.w>=2&&t.h>=2&&
        t.x+t.w<=COLS&&t.y+t.h<=ROWS&&!tiles.some((other,i)=>i!==except&&overlaps(t,other));
}
function valid(tiles){
 const seen=new Set();
 return Array.isArray(tiles)&&tiles.length<=24&&tiles.every((t,i)=>{
   if(!t||typeof t.id!=='string'||(t.id&&seen.has(t.id)))return false;
   seen.add(t.id);return fits(tiles,t,i);
 });
}
function frame(t){
 const w=t.w*STEP_X-GAP,h=t.h*STEP_Y-GAP;
 const radius=Math.min(.021,w*.11,h*.20);
 return `left:${(.04+t.x*STEP_X)*100}%;top:${15+t.y*STEP_Y*1600/9}%;width:${w*100}%;height:${h*1600/9}%;border-radius:${radius*100}cqw`;
}
function resized(tiles,i,w,h){
 const t=tiles[i];
 for(let dx=0;dx<=Math.max(0,w-t.w);dx++)for(let dy=0;dy<=Math.max(0,h-t.h);dy++){
   const next={...t,x:t.x-dx,y:t.y-dy,w,h};
   if(fits(tiles,next,i))return next;
 }
 return null;
}
function spaces(tiles){
 const result=[];
 for(let y=0;y<ROWS-1;y++)for(let x=0;x<COLS-1;x++){
   const t={x,y,w:2,h:2};
   if(fits(tiles,t)&&fits(result,t))result.push(t);
 }
 return result;
}
function starter(items){
 const tiles=[],all=Array.from(items.values()).filter(c=>c.kind!=='unavailable');
 const first=kind=>all.find(c=>c.kind===kind)?.id;
 function add(id,x,y,w,h){if(items.has(id))tiles.push({id,x,y,w,h});}
 const climate=first('climate'),camera=first('camera');
 const player=all.find(c=>c.kind==='media_player'&&c.active)?.id||first('media_player');
 const weather=items.has('@weather'),wide=!camera&&!player,span=wide?8:4;
 add('@weather',0,0,span,4);
 add(climate,0,weather?4:0,span,4);
 add(camera,4,0,4,5);
 add(player,4,5,4,3);
 const controls=all.filter(c=>c.kind==='switch'||c.kind==='light');
 const small=controls.concat(all.filter(c=>['cover','sensor','binary_sensor','timer'].includes(c.id.split('.')[0])));
 small.slice(0,4).forEach((c,i)=>add(c.id,8+2*(i%2),2*Math.floor(i/2),2,2));
 const wideSummary=wide&&(weather!==Boolean(climate));
 add(items.has('@energy')?'@energy':'@security',wideSummary?0:8,4,wideSummary?8:4,4);
 if(!tiles.some(t=>!t.id.startsWith('@')))add(all.find(c=>!c.id.startsWith('@'))?.id,8,0,2,2);
 return tiles;
}

let data,area,items,draft,swapping=false,preview=false,busy=false,conflict=false,drag=null;
const drafts=new Map();
const dirty=d=>JSON.stringify(d.tiles)!==d.initial;
const hasEdits=()=>Array.from(drafts.values()).some(dirty);
const focused=()=>draft?.tiles[draft.index];
function message(text='',type=''){
 const note=byID('message');note.textContent=text;note.className='notice '+type;
}
function unavailable(id){
 const title=id?'Nicht verfügbar':'Reserviert';
 return {id,title,name:title,kind:'unavailable',symbol:id?'unknown':'lock',value:'',detail:''};
}
function item(id){return items.get(id)||unavailable(id);}
function cardChoices(){
 const free=[],placed=[];
 for(const card of items.values()){
   const index=draft.tiles.findIndex(t=>t.id===card.id);
   if(index===-1)free.push(card);
   else placed.push({card,index});
 }
 return {free,placed};
}
function options(select,pairs,value){
 select.replaceChildren(...pairs.map(([key,label])=>new Option(label,key)));
 select.value=String(value);
}
function pickRoom(id){
 clearBackground();clearCameras();drag=null;swapping=false;picker.close();
 area=data.rooms.find(r=>r.id===id)||data.rooms[0];
 showRoomHeader(area);
 byID('workspace').hidden=!area;
 byID('empty').hidden=!!area;
 room.disabled=!area;byID('preview').disabled=!area;
 if(!area){
   showHeaderWeather(null);
   draft=null;items=new Map();plane.replaceChildren();
   byID('empty').textContent='Für dieses Profil sind keine Räume freigegeben. Prüfe die Auswahl unter Geräte & Funktionen und die Freigaben unter Apple TVs & Design.';
   byID('undo').disabled=byID('redo').disabled=true;
   return;
 }
 room.value=area.id;
 items=sources(data,area);
 showHeaderWeather(items.get('@weather'));
 if(!drafts.has(area.id)){
   const saved=Object.hasOwn(data.layouts,area.id)?data.layouts[area.id]:null;
   const tiles=saved?clone(saved.tiles):starter(items);
   const camera=tiles.findIndex(t=>item(t.id).kind==='camera');
   drafts.set(area.id,{tiles,index:camera>=0?camera:tiles.findIndex(t=>t.id),
     saved:!!saved,initial:JSON.stringify(tiles),past:[],future:[]});
 }
 draft=drafts.get(area.id);
 loadBackground();
 render();
 const url=configRoute();url.searchParams.set('room',area.id);url.searchParams.set('profile_id',data.profile_id);
 history.replaceState({},'',url);
}
function apply(payload,roomID){
 if(!payload||!Number.isInteger(payload.revision)||!Array.isArray(payload.rooms)||
    !payload.profiles?.some(p=>p.id===payload.profile_id)||!payload.layouts||
    !Object.values(payload.layouts).every(layout=>valid(layout.tiles)))throw Error('Ungültige Studio-Daten');
 data=payload;drafts.clear();conflict=false;
 options(profile,data.profiles.map(p=>[p.id,p.name]),data.profile_id);
 options(room,data.rooms.map(r=>[r.id,r.name]),roomID);
 pickRoom(roomID);
}
function render(){
 root.classList.toggle('preview-mode',preview);
 byID('preview').setAttribute('aria-pressed',String(preview));
 byID('preview').innerHTML=preview?icon('edit')+'Bearbeiten':icon('preview')+'TV-Ansicht';
 const other=Array.from(drafts.values()).filter(d=>d!==draft&&dirty(d)).length;
 for(const o of room.options)o.textContent=data.rooms.find(r=>r.id===o.value).name+(drafts.has(o.value)&&dirty(drafts.get(o.value))?' •':'');
 byID('dirty').textContent=dirty(draft)?'Entwurf':draft.saved?'Gespeichert':'Automatisch';
 byID('undo').disabled=!draft.past.length;
 byID('redo').disabled=!draft.future.length;
 byID('automatic').hidden=!draft.saved;
 byID('automatic').disabled=conflict||draft.tiles.some(t=>!t.id);
 save.disabled=conflict||(draft.saved&&!dirty(draft))||!draft.tiles.some(t=>t.id);
 save.textContent='TV-Layout speichern';
 const t=focused(),i=draft.index;
 byID('current').hidden=!t?.id;
 if(t?.id){
   const {free,placed}=cardChoices();
   options(source,[
     [t.id,item(t.id).name],...free.map(c=>[c.id,c.name]),
     ...placed.filter(entry=>entry.index!==i).map(({card})=>[card.id,'Tauschen mit '+card.name])
   ],t.id);
   byID('swap').disabled=draft.tiles.filter(t=>t.id).length<2;
   byID('swap').setAttribute('aria-pressed',String(swapping));
   root.querySelectorAll('[data-size]').forEach(button=>{
     const [w,h]=button.dataset.size.split(',').map(Number);
     button.setAttribute('aria-pressed',String(w===t.w&&h===t.h));
     button.disabled=!resized(draft.tiles,i,w,h);
   });
   for(const field of ['x','y','w','h']){
     const axis=field==='x'||field==='y',limit=field==='w'||field==='x'?COLS:ROWS;
     const choices=[];
     for(let v=axis?0:2;v<=limit;v++){
       const ok=axis?fits(draft.tiles,{...t,[field]:v},i):resized(draft.tiles,i,field==='w'?v:t.w,field==='h'?v:t.h);
       if(ok)choices.push([v,String(v+(axis?1:0))]);
     }
     options(byID(field),choices,t[field]);
   }
 }
 byID('hint').textContent=swapping?'Wähle die zweite Karte zum Tauschen.':
   'Ziehe eine Karte an ihren Platz. An der türkisen Ecke änderst du die Größe.';
 if(conflict)message('Das Profil wurde geändert. Dein Entwurf bleibt sichtbar. Lade die Daten neu, bevor du speicherst.','warn');
 else if(!draft.tiles.some(t=>t.id))message('Wähle eine freie Fläche, um die erste Karte hinzuzufügen.');
 else message('Gilt für Apple TVs mit diesem Profil.'+(other?' Weitere Räume mit Entwürfen: '+other+'.':''));
 paint();
}
function paint(){
 const tiles=draft.tiles;
 let html='';
 if(!preview){
   for(let y=0;y<ROWS;y++)for(let x=0;x<COLS;x++)
     html+=`<span class="unit" style="${frame({x,y,w:1,h:1})}"></span>`;
   for(const t of spaces(tiles))
     html+=`<button class="plus" data-x="${t.x}" data-y="${t.y}" style="${frame(t)}" aria-label="Karte hinzufügen, Spalte ${t.x+1}, Zeile ${t.y+1}">+</button>`;
 }
 tiles.forEach((t,i)=>{
   const c=item(t.id),active=!preview&&!!t.id&&draft.index===i;
   const label=[c.name,c.value,c.detail,t.w+' × '+t.h].filter(Boolean).join(' · ');
   const grip=active&&!swapping?`<span class="resize" aria-hidden="true">${icon('resize')}</span>`:'';
   html+=`<button class="slot" data-index="${i}" style="${frame(t)}" aria-pressed="${active}" aria-label="${esc(label)}" ${preview||!t.id?'disabled':''}>${face(c,t,i)}${grip}</button>`;
 });
 plane.classList.toggle('swapping',swapping);plane.innerHTML=html;
 snapshots();
}
function snapshot(){return {tiles:clone(draft.tiles),index:draft.index};}
function commit(tiles,index){
 if(busy||preview||!valid(tiles))return;
 if(JSON.stringify(tiles)!==JSON.stringify(draft.tiles)){
   draft.past.push(snapshot());if(draft.past.length>40)draft.past.shift();draft.future=[];
   draft.tiles=tiles;
 }
 draft.index=index;swapping=false;render();
}
function travel(redo){
 if(busy||preview||!draft)return;
 const stack=redo?draft.future:draft.past;
 if(!stack.length)return;
 (redo?draft.past:draft.future).push(snapshot());Object.assign(draft,stack.pop());
 swapping=false;render();
}
function replace(tile,i=draft.index){
 if(!tile||!draft.tiles[i]?.id)return;
 const next=clone(draft.tiles);next[i]=tile;commit(next,i);
}
function exchange(a,b,selected=b){
 if(!draft.tiles[a]?.id||!draft.tiles[b]?.id)return;
 const next=clone(draft.tiles);[next[a].id,next[b].id]=[next[b].id,next[a].id];commit(next,selected);
}
function choose(i){
 if(swapping&&i!==draft.index)exchange(draft.index,i);
 else{draft.index=i;swapping=false;render();}
 plane.querySelector('[data-index="'+i+'"]')?.focus({preventScroll:true});
}
function insert(t){
 const {free,placed}=cardChoices();
 const list=byID('choices'),existing=byID('placedChoices');
 list.replaceChildren();existing.replaceChildren();
 byID('pickerRoom').textContent=area.name;
 byID('emptyChoices').textContent=free.length?'':placed.length
   ?'Alle verfügbaren Karten sind bereits platziert. Du kannst sie unten zum Bearbeiten auswählen.'
   :'Für diesen Raum stehen in diesem Profil noch keine Karten zur Verfügung.';
 byID('placedGroup').hidden=!placed.length;
 byID('draftWarning').hidden=!hasEdits();
 const url=new URL('/couchmate/configurator',location.href);
 url.searchParams.set('tab','devices');url.searchParams.set('room',area.id);
 byID('openDevices').href=url.href;
 function entry(c,subtitle,select){
   const button=document.createElement('button');
   button.innerHTML=icon(c.symbol)+`<span>${esc(c.name)}<small>${esc(subtitle)}</small></span>`;
   button.onclick=()=>{picker.close();select();};
   return button;
 }
 for(const c of free){
   list.append(entry(c,c.id.startsWith('@')?'Dashboard':c.id,
     ()=>commit([...draft.tiles,{...t,id:c.id}],draft.tiles.length)));
 }
 for(const {card,index} of placed){
   const tile=draft.tiles[index];
   existing.append(entry(card,`Bearbeiten · Spalte ${tile.x+1}, Zeile ${tile.y+1}`,()=>{
     swapping=false;choose(index);
   }));
 }
 picker.showModal();
 byID('pickerSections').scrollTop=0;
}
byID('add').onclick=()=>{
 const space=spaces(draft.tiles)[0];
 if(space)insert(space);else message('Verkleinere oder entferne zuerst eine Karte, um Platz zu schaffen.','warn');
};
byID('cancel').onclick=()=>picker.close();
byID('preview').onclick=()=>{if(draft){preview=!preview;swapping=false;render();}};
byID('undo').onclick=()=>travel(false);
byID('redo').onclick=()=>travel(true);
byID('swap').onclick=()=>{swapping=!swapping;render();};
byID('remove').onclick=()=>{
 const next=clone(draft.tiles);next.splice(draft.index,1);commit(next,next.findIndex(t=>t.id));
};
source.onchange=()=>{
 const id=source.value;
 if(!items.has(id)||!focused()?.id||focused().id===id)return;
 const other=draft.tiles.findIndex(tile=>tile.id===id);
 if(other>=0)exchange(draft.index,other,draft.index);
 else replace({...focused(),id});
};
root.querySelectorAll('[data-size]').forEach(button=>button.onclick=()=>{
 const [w,h]=button.dataset.size.split(',').map(Number);
 replace(resized(draft.tiles,draft.index,w,h));
});
for(const key of ['w','h','x','y'])byID(key).onchange=()=>{
 const t=focused(),value=+byID(key).value;
 replace(key==='w'||key==='h'?resized(draft.tiles,draft.index,key==='w'?value:t.w,key==='h'?value:t.h):{...t,[key]:value});
};
room.onchange=()=>pickRoom(room.value);
let preventTap=false;
function resetDrag(){
 if(!drag)return;
 plane.querySelector('.moving')?.classList.remove('moving');
 plane.querySelector('.drop')?.remove();
 if(board.hasPointerCapture(drag.pointer))board.releasePointerCapture(drag.pointer);
 drag=null;
}
plane.addEventListener('click',event=>{
 if(busy||preview||!draft||preventTap)return;
 const node=event.target.closest('button');
 if(!node||node.disabled)return;
 if(node.classList.contains('plus'))insert({x:+node.dataset.x,y:+node.dataset.y,w:2,h:2});
 else choose(+node.dataset.index);
});
plane.addEventListener('pointerdown',event=>{
 const slot=event.target.closest('.slot');
 if(!slot||slot.disabled||swapping||busy||drag||preview||event.button!==0||!event.isPrimary)return;
 const index=+slot.dataset.index;
 drag={index,x:event.clientX,y:event.clientY,pointer:event.pointerId,resize:!!event.target.closest('.resize'),moved:false};
});
board.addEventListener('pointermove',event=>{
 if(!drag||event.pointerId!==drag.pointer)return;
 const {x,y,index,resize}=drag;
 if(!drag.moved&&Math.hypot(event.clientX-x,event.clientY-y)<5)return;
 if(!drag.moved){
   board.setPointerCapture(event.pointerId);drag.moved=true;
   plane.querySelector('[data-index="'+index+'"]').classList.add('moving');
   const ghost=document.createElement('span');ghost.className='drop';plane.append(ghost);
 }
 const box=board.getBoundingClientRect();
 const dx=Math.round((event.clientX-x)/(box.width*STEP_X)),dy=Math.round((event.clientY-y)/(box.width*STEP_Y));
 const src=draft.tiles[index];
 let t={...src},other=null;
 if(resize){
   const w=clamp(src.w+dx,2,COLS),h=clamp(src.h+dy,2,ROWS);
   t=resized(draft.tiles,index,w,h)||{...src,w,h,x:Math.min(src.x,COLS-w),y:Math.min(src.y,ROWS-h)};
 }else{
   t.x=clamp(src.x+dx,0,COLS-t.w);t.y=clamp(src.y+dy,0,ROWS-t.h);
   if(!fits(draft.tiles,t,index)){
     const target=document.elementFromPoint(event.clientX,event.clientY)?.closest('.slot');
     if(target&&!target.disabled&&+target.dataset.index!==index){
       other=+target.dataset.index;t=draft.tiles[other];
     }
   }
 }
 const valid=other!==null||fits(draft.tiles,t,index);
 const ghost=plane.querySelector('.drop');ghost.style.cssText=frame(t);
 ghost.classList.toggle('invalid',!valid);ghost.innerHTML=icon(!valid?'cancel':other!==null?'swap':resize?'resize':'edit');
 drag.target=valid?{t,other}:null;
});
window.addEventListener('pointerup',event=>{
 if(!drag||event.pointerId!==drag.pointer)return;
 const {target,moved,index}=drag;
 resetDrag();
 if(!moved)return;
 preventTap=true;setTimeout(()=>{preventTap=false;},0);
 if(!target){message('Hier ist kein Platz. Andere Karten und reservierte Flächen bleiben unverändert.','warn');return;}
 if(target.other!==null)exchange(index,target.other);else replace(target.t,index);
});
window.addEventListener('pointercancel',resetDrag);
window.addEventListener('blur',resetDrag);
window.addEventListener('keydown',event=>{
 if(picker.open||busy||preview||!draft)return;
 if(event.key==='Escape'){resetDrag();swapping=false;render();return;}
 if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='z'){
   event.preventDefault();resetDrag();travel(event.shiftKey);return;
 }
 const slot=event.target.closest?.('.slot'), delta=({ArrowUp:[0,-1],ArrowDown:[0,1],ArrowLeft:[-1,0],ArrowRight:[1,0]})[event.key];
 if(!slot||!delta||!Array.isArray(delta))return;
 event.preventDefault();
 const i=+slot.dataset.index,t=draft.tiles[i],[dx,dy]=delta;
 if(!t?.id)return;
 const next=event.shiftKey?resized(draft.tiles,i,t.w+dx,t.h+dy):{...t,x:t.x+dx,y:t.y+dy};
 if(next&&fits(draft.tiles,next,i))replace(next,i);
 else message('Hier ist kein Platz.','warn');
 plane.querySelector('[data-index="'+i+'"]')?.focus({preventScroll:true});
});

// The Core serves either the room override or its inherited home image.
// The mountain illustration remains visible until this room's image decodes.
const background=byID('roomBackground');
let backgroundRequest;
function clearBackground(){
 backgroundRequest?.abort();backgroundRequest=null;
 background.hidden=true;
 if(background.hasAttribute('src')){
   URL.revokeObjectURL(background.src);background.removeAttribute('src');
 }
}
async function loadBackground(){
 if(document.hidden||backgroundRequest||!draft||area?.has_background!==true||profile.value!==data.profile_id)return;
 if(!area.id||area.id==='.'||area.id==='..')return;
 const request=backgroundRequest=new AbortController();
 try{
   const params=new URLSearchParams({profile_id:data.profile_id,variant:'1080p'});
   const path='/api/couchmate/v2/admin/backgrounds/'+encodeURIComponent(area.id)+'?'+params;
   const response=await api(path,{signal:request.signal,mode:'same-origin',redirect:'error',cache:'no-store'});
   const blob=await response.blob();
   if(request.signal.aborted||!['image/jpeg','image/webp','image/png'].includes(blob.type))return;
   background.src=URL.createObjectURL(blob);
   await background.decode();
   if(!request.signal.aborted)background.hidden=false;
 }catch(e){
   if(!request.signal.aborted)clearBackground();
 }
}

// No camera URLs, credentials or previous frames are carried between areas.
const cameras=new Map();
function dropCamera(id){
 const frame=cameras.get(id);if(!frame)return;
 frame.request?.abort();if(frame.url)URL.revokeObjectURL(frame.url);
 cameras.delete(id);
}
function clearCameras(){for(const id of cameras.keys())dropCamera(id);}
function displayFrame(id,url){
 if(!draft)return;
 for(const image of plane.querySelectorAll('img[data-camera]')){
   if(draft.tiles[+image.dataset.camera]?.id!==id)continue;
   if(url){image.src=url;image.hidden=false;}
   else{image.removeAttribute('src');image.hidden=true;}
 }
}
async function refreshCamera(id,frame){
 if(frame.request)return;
 frame.request=new AbortController();
 const params=new URLSearchParams({profile_id:data.profile_id,area_id:area.id,entity_id:id});
 try{
   const r=await api(endpoint+'/camera?'+params,{signal:frame.request.signal,cache:'no-store'});
   const blob=await r.blob();
   if(cameras.get(id)!==frame)return;
   if(!['image/jpeg','image/webp','image/png'].includes(blob.type))throw Error('Invalid image');
   if(frame.url)URL.revokeObjectURL(frame.url);
   frame.url=URL.createObjectURL(blob);displayFrame(id,frame.url);
 }catch(e){
   if(cameras.get(id)===frame){displayFrame(id,null);dropCamera(id);}
 }finally{frame.request=null;}
}
function snapshots(force=false){
 if(document.hidden||!draft||!area){clearCameras();return;}
 const visible=new Set(draft.tiles.filter(t=>items.get(t.id)?.kind==='camera').map(t=>t.id));
 for(const id of cameras.keys())if(!visible.has(id))dropCamera(id);
 for(const id of visible){
   if(!cameras.has(id))cameras.set(id,{});
   const frame=cameras.get(id);
   if(frame.url)displayFrame(id,frame.url);
   if(force||!frame.url)refreshCamera(id,frame);
 }
}
setInterval(()=>snapshots(true),12000);
document.addEventListener('visibilitychange',()=>{
 if(document.hidden)clearBackground();else loadBackground();
 snapshots(true);
});
window.addEventListener('pagehide',()=>{clearBackground();clearCameras();});
window.addEventListener('pageshow',event=>{if(event.persisted)loadBackground();});
window.addEventListener('beforeunload',event=>{
 if(hasEdits()||busy){event.preventDefault();event.returnValue='';}
});
function lock(value){
 busy=value;root.inert=value;root.setAttribute('aria-busy',String(value));
}
function accessError(error){
 if(error.message!=='AUTH')return false;
 clearBackground();clearCameras();plane.replaceChildren();drafts.clear();draft=null;items=null;data=null;
 showHeaderWeather(null);
 root.hidden=true;
 const notice=byID('coreLoad');notice.hidden=false;
 notice.querySelector('h2').textContent='Administratorzugriff erforderlich';
 notice.querySelector('p').textContent='Bitte melde dich erneut in Home Assistant an und lade diese Seite neu.';
 const actions=notice.querySelector('.core-load-actions');actions.hidden=false;
 actions.querySelector('button').onclick=reloadConfig;
 return true;
}
async function reload(pid){
 if(busy)return;
 if(hasEdits()&&!confirm('Alle ungespeicherten Entwürfe dieses Profils verwerfen und neu laden?')){
   profile.value=data.profile_id;return;
 }
 const previous=data.profile_id;lock(true);clearBackground();
 showHeaderWeather(null);
 try{
   const response=await api(endpoint+'?'+new URLSearchParams({profile_id:pid}),{cache:'no-store'});
   const next=await response.json();
   if(next.profile_id!==pid)throw Error('Profilabweichung');
   apply(next,room.value);
 }catch(e){
   if(accessError(e))return;
   profile.value=previous;loadBackground();showHeaderWeather(items.get('@weather'));
   const text='Profil konnte nicht geladen werden. Die bisherige Auswahl bleibt erhalten.';
   if(area)message(text,'error');else byID('empty').textContent=text;
 }finally{lock(false);}
}
profile.onchange=()=>reload(profile.value);
byID('reload').onclick=()=>reload(data.profile_id);
async function persist(reset){
 if(busy||!draft||conflict||preview)return;
 if(reset){
   if(!draft.saved||draft.tiles.some(t=>!t.id))return;
   const prompt='TV-Layout für „'+area.name+'“ im Profil „'+profile.selectedOptions[0].textContent+'“ zurücksetzen? '+
     'Die Karten in diesem Raum werden wieder automatisch angeordnet.'+
     (dirty(draft)?' Ungespeicherte Änderungen in diesem Raum gehen verloren.':'');
   if(!confirm(prompt))return;
 }else if(save.disabled||!valid(draft.tiles))return;
 const layout=reset?null:{tiles:clone(draft.tiles)};
 const payload={expected_revision:data.revision,profile_id:data.profile_id,area_id:area.id,layout};
 lock(true);message(reset?'Layout wird zurückgesetzt …':'Layout wird gespeichert …');
 try{
   const r=await api(endpoint,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
   const reply=await r.json();
   if(reply.success!==true||!Number.isInteger(reply.revision))throw Error('Keine Bestätigung');
   data.revision=reply.revision;
   if(reset){
     delete data.layouts[area.id];drafts.delete(area.id);pickRoom(area.id);
   }else{
     Object.defineProperty(data.layouts,area.id,{value:layout,enumerable:true,writable:true,configurable:true});
     draft.saved=true;draft.initial=JSON.stringify(layout.tiles);render();
   }
   message(reset?'„'+area.name+'“ verwendet wieder das automatische Kartenlayout.':
     'TV-Layout im Profil „'+profile.selectedOptions[0].textContent+'“ gespeichert.','ok');
 }catch(e){
   if(accessError(e))return;
   if(e.message==='HTTP 409'){conflict=true;render();}
   else message('Speichern fehlgeschlagen. Dein Entwurf ist erhalten. Prüfe Verbindung und Freigaben.','error');
 }finally{lock(false);}
}
save.onclick=()=>persist(false);
byID('automatic').onclick=()=>persist(true);
const route=configRoute(),initialProfile=route.searchParams.get('profile_id');
loadCorePage(endpoint+(initialProfile?'?'+new URLSearchParams({profile_id:initialProfile}):''),payload=>apply(payload,route.searchParams.get('room')));
})();
</script></body></html>'''
