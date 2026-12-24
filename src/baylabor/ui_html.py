"""BayLabor Agent (工合通) v3.7 — Worker-First Unified Personal AI Labor Rights Advisor Frontend.

Upgrades in v3.3 (English and Hong Kong Traditional UI):
- Complete full-flow localization across Simplified CN (`zh-CN`), natural Hong Kong Traditional (`zh-HK`),
  and plain, honest English (`en`) via dedicated `ui_i18n.py` frontend resource module.
- Data-driven state re-rendering: switching UI language live re-renders chat replies, follow-up chips,
  departure/conflict/contract/paycheck/entity/mismatch cards, coach turns, Offer comparison, Public Guides,
  and Privacy/Reminders WITHOUT re-sending the case, changing dossier region/city, or losing drafts,
  pending file attachments, conflict selections, or half-filled forms!
- Passes `ui_lang` (`en` / `zh-HK` / `zh-CN`) on `/api/v3/worker/consult`, `/api/v3/worker/consult-with-file`
  (FormData), and `/api/v3/worker/report.docx` (both `personal_report` and `missing_checklist`), with
  language-specific download filenames and localized error handling.
- Strictly preserves user original messages, filenames, contract clause excerpts, figures, currencies,
  and policy/dossier versions verbatim; collapsible original statutory notes ensure zero risks are hidden.
- Responsive 390px mobile + long English text wrapping with zero horizontal page overflow.
"""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from .model_catalog import CATALOG, DEEPSEEK_VERSIONS
from .directory_policy import with_directories
from .ui_i18n import UI_I18N_JS

_CONSOLE_HTML_TEMPLATE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="base-uri 'none'; object-src 'none'; connect-src 'self'; form-action 'self'; frame-src 'none'; worker-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; script-src 'unsafe-inline' 'self'; script-src-elem 'self' 'sha256-__APP_HASH__'">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#f6f8fc">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="工合通">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<meta name="referrer" content="no-referrer">
<meta name="description" content="跟小湾一起核对工资、合同和离职方案，练习与 HR 沟通。支持香港和内地五城。">
<meta property="og:type" content="website">
<meta property="og:site_name" content="工合通 BayLabor Agent">
<meta property="og:title" content="工合通 · 你的职场权益助手">
<meta property="og:description" content="工资对不对，合同怎么看，离职怎么谈？小湾帮你理清下一步。">
<meta property="og:image" content="__PUBLIC_ORIGIN__/app/share.png?v=ght-1">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="工合通 · 和小湾一起核对工资、合同和离职方案">
<meta name="twitter:card" content="summary_large_image">
<link rel="manifest" href="/app/manifest.webmanifest">
<link rel="icon" type="image/svg+xml" href="/app/brand.svg">
<link rel="apple-touch-icon" sizes="180x180" href="/app/icon-180.png?v=jade-a2">
<title>工合通 · 小湾</title>
<style>
__PALETTE_CSS__
  :root{
    --teal:var(--success); --teal-mid:#0d9488; --teal-soft:var(--success-soft); --teal-bd:#99f6e4;
    --blue:#2563eb; --blue-dark:#1d4ed8; --blue-soft:#eff6ff; --blue-bd:#bfdbfe;
    --amber:#b45309; --amber-soft:#fffbeb; --amber-bd:#fcd34d;
    --rose:#be123c; --rose-soft:#fff1f2; --rose-bd:#fda4af;
    --purple:#6d28d9; --purple-soft:#f5f3ff; --purple-bd:#ddd6fe;
  }
  *{box-sizing:border-box}
  html,body{max-width:100%;overflow-x:hidden}
  body{margin:0;font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;background:var(--bg);color:var(--ink)}
  body.large-font{font-size:16.5px;line-height:1.72}
  body.large-font .msg,body.large-font .card,body.large-font .rcard,body.large-font td,body.large-font th,body.large-font input,body.large-font select,body.large-font textarea{font-size:16px !important;line-height:1.68}

  .topbar{position:sticky;top:0;z-index:60;background:var(--navy);color:#fff;padding:7px 14px;display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;box-shadow:0 2px 12px rgba(15,23,42,.22)}
  .brand{display:flex;align-items:center;gap:7px;font-weight:800;font-size:14.5px;white-space:nowrap}
  .ver-pill{font-size:10.5px;background:linear-gradient(90deg,#0d9488,#2563eb);color:#fff;padding:2px 8px;border-radius:99px;font-weight:700}
  .nav-tabs{display:flex;gap:4px;flex-wrap:wrap}
  .ntab{background:transparent;color:#cbd5e1;border:0;padding:6px 10px;border-radius:8px;cursor:pointer;font-weight:700;font-size:12px;transition:.15s;white-space:nowrap}
  .ntab:hover{background:#1e293b;color:#fff}
  .ntab.active{background:var(--teal-mid);color:#fff}

  .ctrl-bar{display:flex;align-items:center;gap:5px;flex-wrap:wrap}
  .ctrl-grp{display:inline-flex;align-items:center;gap:4px;background:#1e293b;border:1px solid #334155;border-radius:8px;padding:3px 7px}
  .ctrl-lbl{font-size:11px;color:#94a3b8;font-weight:700}
  .top-sel{background:transparent;color:#f8fafc;border:0;font-size:12px;font-weight:700;cursor:pointer;outline:none}
  .top-sel option{background:#0f172a;color:#f8fafc}
  .font-btn{background:#1e293b;color:#e2e8f0;border:1px solid #475569;border-radius:8px;padding:4px 8px;font-size:11.5px;font-weight:700;cursor:pointer}
  .font-btn.on{background:#0d9488;border-color:#5eead4;color:#fff}

  .view{display:none}
  .view.show{display:block}
  .wrap{max-width:1380px;margin:0 auto;padding:12px 14px 28px}

  .hero{background:linear-gradient(135deg,#0f766e 0%,#0f172a 100%);color:#fff;border-radius:15px;padding:14px 18px;margin-bottom:10px;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
  .hero h1{margin:0 0 3px;font-size:19px;letter-spacing:.2px}
  .hero p{margin:0;font-size:12.5px;color:#cbd5e1;max-width:680px}
  .hero-actions{display:flex;gap:7px;flex-wrap:wrap}
  .hbtn{background:rgba(255,255,255,.14);color:#fff;border:1px solid rgba(255,255,255,.32);border-radius:10px;padding:8px 13px;font-weight:800;font-size:12.5px;cursor:pointer;transition:.15s;display:inline-flex;align-items:center;gap:5px}
  .hbtn:hover{background:#fff;color:#0f172a}

  .status-strip{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;background:#fff;border:1px solid var(--border);border-radius:10px;padding:7px 12px;margin-bottom:10px;font-size:12px}
  .pill{display:inline-flex;align-items:center;gap:4px;padding:2px 8px;border-radius:99px;font-size:11.5px;font-weight:700;white-space:nowrap;max-width:100%}
  .pill-wrap{white-space:normal;border-radius:10px;line-height:1.35}
  .p-teal{background:var(--teal-soft);color:var(--teal);border:1px solid var(--teal-bd)}
  .p-blue{background:var(--blue-soft);color:var(--blue);border:1px solid var(--blue-bd)}
  .p-amber{background:var(--amber-soft);color:var(--amber);border:1px solid var(--amber-bd)}
  .p-rose{background:var(--rose-soft);color:var(--rose);border:1px solid var(--rose-bd)}
  .p-purple{background:var(--purple-soft);color:var(--purple);border:1px solid var(--purple-bd)}
  .p-gray{background:#f1f5f9;color:#475569;border:1px solid #cbd5e1}

  .advisor-grid{display:grid;grid-template-columns:220px minmax(340px,43%) minmax(0,1fr);gap:12px;align-items:start}
  .panel{background:#fff;border:1px solid var(--border);border-radius:13px;overflow:hidden;box-shadow:0 1px 3px rgba(15,23,42,.04);min-width:0}
  .panel-hd{padding:9px 13px;background:#f8fafc;border-bottom:1px solid var(--border);display:flex;align-items:center;justify-content:space-between;gap:8px;font-weight:800;font-size:12.5px;flex-wrap:wrap}
  .panel-bd{padding:11px 13px}

  .dos-list{max-height:460px;overflow-y:auto;display:flex;flex-direction:column;gap:6px}
  .dos-item{padding:7px 9px;border:1px solid var(--border);border-radius:9px;cursor:pointer;position:relative;transition:.14s;background:#fff}
  .dos-item:hover{background:#f8fafc;border-color:#94a3b8}
  .dos-item.active{background:var(--teal-soft);border-color:var(--teal-mid)}
  .dos-title{font-weight:700;font-size:12px;padding-right:22px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .dos-meta{font-size:11px;color:var(--soft);margin-top:2px;display:flex;justify-content:space-between;gap:6px}
  .dos-del{position:absolute;top:6px;right:6px;background:#fff;border:1px solid #cbd5e1;border-radius:5px;padding:0 5px;font-size:11px;cursor:pointer;color:#64748b}
  .dos-del:hover{color:var(--rose);border-color:var(--rose)}

  .chat-feed{height:400px;overflow-y:auto;padding:11px 13px;display:flex;flex-direction:column;gap:9px;background:#fbfdff}
  .msg{max-width:96%;border-radius:12px;padding:9px 12px;font-size:13px;line-height:1.58;overflow-wrap:anywhere;word-break:break-word}
  .msg-u{align-self:flex-end;background:var(--teal);color:#fff;border-bottom-right-radius:4px}
  .msg-a{align-self:flex-start;background:#fff;border:1px solid var(--border);color:var(--ink);border-bottom-left-radius:4px;width:98%}
  .demo-row{display:flex;flex-wrap:wrap;gap:5px;margin-top:7px}
  .demo-btn{background:#fff;border:1px dashed #94a3b8;color:#1e293b;border-radius:8px;padding:5px 8px;font-size:11.5px;cursor:pointer;text-align:left;transition:.15s;max-width:100%;white-space:normal}
  .demo-btn:hover{border-color:var(--teal);background:var(--teal-soft);color:var(--teal)}
  .qchip{background:var(--blue-soft);border:1px solid var(--blue-bd);color:var(--blue-dark);border-radius:14px;padding:4px 10px;font-size:11.5px;font-weight:600;cursor:pointer;text-align:left;max-width:100%;white-space:normal;line-height:1.4}
  .qchip:hover{background:var(--blue);color:#fff}

  .composer{border-top:1px solid var(--border);padding:9px 11px;background:#fff}
  .file-bar{display:none;align-items:center;justify-content:space-between;background:var(--teal-soft);border:1px solid var(--teal-bd);color:var(--teal);padding:5px 9px;border-radius:8px;font-size:12px;margin-bottom:6px;gap:6px;overflow-wrap:anywhere}
  .comp-row{display:flex;gap:6px;align-items:flex-end}
  .comp-row textarea{flex:1;resize:none;border:1px solid #cbd5e1;border-radius:10px;padding:8px 10px;font:inherit;font-size:13px;min-height:42px;max-height:110px;min-width:0}
  .comp-row textarea:focus{outline:none;border-color:var(--focus);box-shadow:0 0 0 3px #245bdc1a}

  .cards-col{max-height:620px;overflow-y:auto;padding:11px 13px;display:flex;flex-direction:column;gap:11px}
  .rcard{background:#fff;border:1px solid var(--border);border-radius:12px;padding:12px 13px;overflow-wrap:anywhere;word-break:break-word;min-width:0}
  .rcard-warn{background:var(--amber-soft);border-color:var(--amber-bd)}
  .rcard-danger{background:var(--rose-soft);border-color:var(--rose-bd)}
  .rcard-ok{background:var(--teal-soft);border-color:var(--teal-bd)}
  .rcard h3{margin:0 0 7px;font-size:13.8px;display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
  .item-box{border:1px solid var(--border);border-radius:9px;padding:8px 10px;margin-top:7px;background:#fafcff;overflow-wrap:anywhere}
  .hr-q{background:#eff6ff;border-left:3px solid var(--blue);padding:7px 9px;border-radius:6px;margin-top:6px;font-size:12.5px}
  details.formula-det{margin-top:5px;font-size:11.5px;color:var(--muted)}
  details.formula-det summary{cursor:pointer;color:var(--blue-dark);font-weight:700;user-select:none}
  .orig-tag{display:inline-block;font-size:10.5px;font-weight:700;background:#e2e8f0;color:#334155;padding:1px 6px;border-radius:4px;margin-right:4px}
  .quick-choice-row{display:flex;gap:6px;flex-wrap:wrap;margin-top:7px}

  .btn{padding:7px 12px;border:0;border-radius:8px;font-weight:700;cursor:pointer;font-size:12.5px;display:inline-flex;align-items:center;gap:5px;transition:.15s;max-width:100%;white-space:normal;text-align:left}
  .btn-teal{background:var(--action);color:#fff} .btn-teal:hover{background:var(--action-hover)}
  .btn-blue{background:var(--blue);color:#fff} .btn-blue:hover{background:var(--blue-dark)}
  .btn-rose{background:var(--rose);color:#fff} .btn-rose:hover{background:#9f1239}
  .btn-ghost{background:#f1f5f9;color:#1e293b;border:1px solid #cbd5e1} .btn-ghost:hover{background:#e2e8f0}
  .btn-sm{padding:5px 9px;font-size:11.5px}
  .btn:disabled{opacity:.5;cursor:not-allowed}

  .grid2{display:grid;grid-template-columns:1fr 1fr;gap:14px}
  .grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
  .card{background:#fff;border:1px solid var(--border);border-radius:14px;padding:15px;margin-bottom:14px;box-shadow:0 1px 3px rgba(15,23,42,.04);min-width:0;overflow-wrap:anywhere}
  .fld{margin-bottom:8px;min-width:0}
  .fld label{display:block;font-size:12px;font-weight:700;color:var(--muted);margin-bottom:3px}
  .inp{width:100%;padding:7px 9px;border:1px solid #cbd5e1;border-radius:8px;font:inherit;font-size:12.8px;background:#fff}
  .inp:focus{outline:none;border-color:var(--focus)}
  .tbl-wrap{width:100%;overflow-x:auto;-webkit-overflow-scrolling:touch;margin-top:7px}
  table{width:100%;border-collapse:collapse;font-size:12px}
  th,td{padding:6px 8px;border-bottom:1px solid var(--border);text-align:left;vertical-align:top}
  th{background:#f8fafc;color:var(--muted);font-weight:700}

  .export-bar{padding:9px 13px;border-top:1px solid var(--border);background:#f8fafc;display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:space-between}
  .audit-foot{font-size:11px;color:var(--soft);margin-top:4px;display:flex;gap:9px;flex-wrap:wrap}

  .sponsor-mock{border:2px dashed #94a3b8;background:#f8fafc;border-radius:12px;padding:12px 14px;margin-top:12px}
  .toast{position:fixed;bottom:18px;right:18px;max-width:calc(100vw - 36px);z-index:200;background:#0f172a;color:#fff;padding:9px 14px;border-radius:10px;font-size:12.5px;font-weight:700;box-shadow:0 8px 24px rgba(15,23,42,.25);display:none}

  /* Mobile First-Screen Ergonomics (390x844): Input & Upload appear ABOVE dossier rail (<480px) with 0px overflow! */
  @media(max-width:1024px){
    .topbar{padding:5px 9px;gap:5px}
    .ntab{padding:4px 7px;font-size:11px}
    .wrap{padding:6px 9px 22px}
    .hero{padding:9px 11px;margin-bottom:6px;gap:7px}
    .hero h1{font-size:15.5px;margin:0}
    .hero p{display:none}
    .hbtn{padding:6px 9px;font-size:11.5px}
    .status-strip{padding:5px 8px;margin-bottom:6px;font-size:11px}
    #stripPolicy,#stripPrivacy{display:none}
    .advisor-grid{display:flex;flex-direction:column;gap:9px}
    #panelChat{order:1;width:100%}
    #panelCards{order:2;width:100%}
    #panelDossiers{order:3;width:100%}
    .chat-feed{height:105px;min-height:90px;padding:8px 10px}
    .cards-col{max-height:none}
    .grid2,.grid3{grid-template-columns:1fr}
  }
  #panelChat.dragging{outline:3px solid var(--teal)}
  #caseHint,#caseLocalNote,#caseBanner{font-size:11.5px;color:var(--muted);line-height:1.55;overflow-wrap:anywhere}
  #caseHint{margin-top:6px}
  #caseLocalNote{margin:4px 0}
  #caseBanner{padding:8px 14px;background:#fff8e5}
  .dos-item{flex-shrink:0}
  #caseActions{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-top:9px}
  #caseHistoryJump{display:none}
  #auditFoot{display:none}
  #panelChat,#panelDossiers{scroll-margin-top:136px}
  body.case-chat .advisor-grid{max-width:1010px;margin:auto;grid-template-columns:230px minmax(0,1fr)}
  body.case-chat #panelCards{grid-column:2;min-width:0}
  body.case-chat #panelDossiers{grid-row:1/3}
  body.case-chat .chat-feed{height:clamp(245px,44vh,580px)}
  body.case-chat #demoChips,body.case-chat .audit-foot,body.case-chat #stripPolicy,body.case-chat #stripDossier,body.case-chat #stripPrivacy,body.case-chat .hero{display:none}
  #fileBarText{min-width:0;overflow-wrap:anywhere}
  @media(max-width:1024px){
    #caseHistoryJump{display:inline-flex}
    #caseHint{font-size:11px}
    body.case-chat .chat-feed{height:clamp(180px,36dvh,480px)}
    .status-strip{gap:5px}
  }
__WORKER_CSS__
__SIDEBAR_CSS__
__PRACTICE_CSS__
__SIGNING_CSS__
__CROSS_CSS__
__AGENT_CSS__
__DESK_CSS__
__PERSONAL_CSS__
__WORKBENCH_CSS__
__REVIEW_CSS__
__VAULT_CSS__
</style>
</head>
<body>
<svg width="0" height="0" aria-hidden="true" style="position:absolute"><defs>__BAY_SVG__</defs></svg>
__SIDEBAR_HTML__
<div id="sessionWait" role="status" hidden>
  <p id="sessionWaitText"></p>
  <button id="sessionRetry" class="sheetPrimary" onclick="location.reload()" hidden></button>
</div>
<div id="mainSurface">
<header class="topbar">
  <div class="leftKit">
    <div class="jumpKit">
      <button type="button" id="caseHistoryJump" aria-controls="panelDossiers" aria-expanded="false" data-mark="sidebar" onclick="toggleHistory()"></button>
      <button type="button" id="newQuick" data-mark="compose" onclick="startChat()"></button>
    </div>
  <div class="brand">
    __BRAND_SVG__
    <span id="uiBrand">工合通</span><span id="compactBrand"></span>
    <span class="ver-pill" id="uiVerPill">v3.7 个人权益顾问</span>
  </div>
  </div>
  <div class="ctrl-bar">
    <div class="ctrl-grp locationChoice">
      <label class="pick areaPick"><span aria-hidden="true" id="areaText"></span><select id="compactArea" class="top-sel" onchange="pickArea(this.value)"></select></label>
      <span class="ctrl-lbl" id="lblRegion">地区</span>
      <label class="pick regionPick"><span aria-hidden="true" id="regionText"></span><select class="top-sel" id="regionSel" onchange="onRegionChange()">
        <option value="UNSET" id="optRegUnset">未选择</option>
        <option value="HK" id="optRegHk">🇭🇰 香港</option>
        <option value="PRC" id="optRegPrc">🇨🇳 内地</option>
      </select></label>
      <label class="pick cityPick" hidden><span aria-hidden="true" id="cityText"></span><select class="top-sel" id="citySel" style="display:none" onchange="onCityChange()">
        <option value="深圳">深圳</option>
        <option value="北京">北京</option>
        <option value="上海">上海</option>
        <option value="广州">广州</option>
        <option value="杭州">杭州</option>
      </select></label>
    </div>
    <div class="ctrl-grp langChoice"><label class="pick langPick"><span aria-hidden="true" id="langText"></span><span id="langShort" aria-hidden="true"></span>
      <span class="ctrl-lbl" id="lblLang">语言</span>
      <select class="top-sel" id="langSel" onchange="applyUiLang(this.value)">
        <option value="zh-CN">简体</option>
        <option value="zh-HK">香港繁體</option>
        <option value="en">English</option>
      </select></label>
    </div>

    <button id="toolbox" type="button" aria-controls="taskDesk" onclick="taskDesk.open('tools')"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/></svg><span></span></button>
    <button class="font-btn" id="btnLargeFont" type="button" onclick="toggleLargeFont()">A+ 大字</button>
  </div>
</header>
<dialog id="publicDialog" aria-labelledby="shareTitle">
  <div class="shareInner">
    <div class="shareHead"><h2 id="shareTitle"></h2><button type="button" class="quiet" id="closeShare" onclick="closeShare()"></button></div>
    <div class="shareCover">
      <div><span>BayLabor Agent</span><b id="coverLead"></b><b id="coverCall"></b></div>
      <svg viewBox="0 0 400 400" aria-hidden="true"><use href="#bayMark"/></svg>
    </div>
    <strong id="publicTitle"></strong>
    <p id="shareSafety"></p>
    <input aria-label="URL" id="publicURL" type="text" readonly onclick="this.select()">
    <div class="shareHead">
      <button type="button" id="copyPublic" class="btn btn-teal" onclick="sharePublic(false)"></button>
      <button type="button" id="nativeShare" class="soft" onclick="sharePublic(true)"></button>
    </div>
    <p id="wechatNote" hidden></p>
    <strong id="installIntro"></strong><p id="installNote"></p>
    <button type="button" id="installNow" class="btn btn-teal" hidden></button>
  </div>
</dialog>
<div id="networkNote" class="connect" role="status" hidden></div>
<div id="connectNotice" class="connect" role="status" hidden><span id="coldNote"></span>
<a id="openOriginal" href="/" target="_blank" rel="noopener noreferrer" hidden></a></div>

<!-- ==================== VIEW 1: UNIFIED PERSONAL ADVISOR HOMEPAGE ==================== -->
<dialog id="taskDesk" aria-labelledby="deskTitle"></dialog>
<main class="view show" id="view-advisor">
  <div class="wrap">
    <section class="hero">
      <div id="buddyHome"></div>
      <div>
        <h1 id="heroTitle">公司有 HR，你也应该有。</h1>
        <p id="heroSub">你只问一个问题，我帮你主动查清「你没想到、但可能改变结果」的关键权益项。支持香港与内地五城，姓名与身份证号先本地脱敏，缺证不猜、矛盾先停。</p>
      </div>
      <div class="hero-actions">
        <button class="hbtn" id="heroBtnDep" onclick="quickStartFocus('departure')">⚖️ 查离职权益</button>
        <button class="hbtn" id="heroBtnCon" onclick="switchTab('paycheck')">签约查合同</button>
        <button class="hbtn" id="heroBtnPay" onclick="switchTab('tools');selectStudio(false)">谈判演练</button>
      </div>
    </section>

    <div class="status-strip">
      <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
        <button class="btn btn-ghost btn-sm" id="caseView" onclick="toggleCaseView()">轻对话</button>
        <span class="pill p-teal" id="stripDossier">当前案卷：wrk_main_1</span>
        <span class="pill p-blue" id="stripRegion">地区：未选择</span>
        <span class="pill p-gray" id="stripPolicy">规则版本：待选定地区</span>
        <span class="pill p-gray" id="stripModePill">临时模式（未写档案）</span>
        <span class="pill p-amber" id="stripSampleBadge" style="display:none">🧪 示例案卷</span>
      </div>
      <div style="font-size:11.5px;color:var(--muted)" id="stripPrivacy">🔒 默认临时模式 · 姓名/身份证/手机号本地脱敏 · 案件与报告页无广告</div>
    </div>

    <div class="advisor-grid">
      <!-- Chat + Upload Column (order:1 on mobile) -->
      <section class="panel" id="panelChat">
        <div class="panel-hd">
          <span id="hdChat">💬 说出你的情况或上传材料</span>
          <select id="taskFocusSel" class="inp" style="width:auto;padding:3px 7px;font-size:11.5px">
            <option value="auto" id="optFocusAuto">智能识别阶段</option>
            <option value="departure" id="optFocusDep">查离职权益</option>
            <option value="contract" id="optFocusCon">查签约合同</option>
            <option value="paycheck" id="optFocusPay">查本月工资</option>
          </select>
        </div>

        <dialog id="bayEditor"></dialog>
        <div id="caseBanner" hidden></div>
        <div class="chat-feed" id="chatFeed" aria-live="polite"></div>
        <div id="working" role="status" hidden></div>

        <div class="composer">
          <div id="bayContinue" hidden></div>
          <div class="file-bar" id="fileBar">
            <span id="fileBarText"></span>
            <button id="removePending" class="btn btn-ghost btn-sm" onclick="clearPendingFile()">✕</button>
          </div>
          <div id="imageCheck" hidden>
            <label for="imageDraft" id="imageStatus" role="status"></label>
            <textarea id="imageDraft" rows="4" maxlength="12000" hidden></textarea>
          </div>
          <div class="comp-row">
            <input type="file" multiple id="workerFileInput" style="display:none" accept=".txt,.docx,.pdf,.png,.jpg,.jpeg" onchange="onWorkerFileSelect(event)">
            <button class="btn btn-ghost" id="btnAttach" title="Upload contract or payslip (.txt/.docx/.pdf)" onclick="document.getElementById('workerFileInput').click()">📎</button>
            <button type="button" class="quiet" id="voice" onclick="dictate()" aria-describedby="draftStatus"></button>
            <button type="button" class="quiet" id="moreOptions" onclick="togglePrefs()" aria-expanded="false"></button>
            <textarea id="chatInput" placeholder="直接用大白话说，例如：我在深圳工作三年，月薪一万，公司提出给三万让我离职，应该接受吗？" onkeydown="if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing&&event.keyCode!==229){event.preventDefault();sendWorkerConsult();}"></textarea>
            <button class="btn btn-teal" id="btnSend" onclick="sendWorkerConsult()">发送 ↵</button>
          </div>
          <div id="draftVoice" hidden>
            <div><span id="draftStatus" role="status"></span><small id="draftPrivacy"></small></div>
            <div id="draftPreview" hidden></div>
            <button type="button" id="discardVoice" onclick="stopDictation()"></button>
          </div>
          <div id="preferences" hidden>
            <select id="objective" class="inp"><option value="next"></option><option value="evidence"></option><option value="negotiation"></option></select>
            <label><input type="checkbox" id="bayMemory" autocomplete="off"> <span id="bayMemoryLabel"></span></label>
            <label><input type="checkbox" id="useAI" autocomplete="off"> <span id="aiText"></span></label>
          </div>
          <div id="bayActions">
            <button id="bayMode" onclick="bayAgent.model()"></button>
            <button id="baySources" onclick="bayAgent.edit()"></button>
            <button id="bayDesk" onclick="taskDesk.open('project')"></button>
            <button id="bayExample" onclick="bayAgent.prompt()"></button>
          </div>
          <div id="caseHint"></div>
          <div class="demo-row" id="demoChips">
            <button class="demo-btn" id="demoBtnSz" onclick="runDemoCase('sz_dep')">🧪 示例 · 深圳3年/月薪1万/报价3万</button>
            <button class="demo-btn" id="demoBtnHk" onclick="runDemoCase('hk_468')">🧪 示例 · 香港首四周 468 对比</button>
            <button class="demo-btn" id="demoBtnCon" onclick="runDemoCase('contract_prc')">🧪 示例 · 个人合同体检</button>
            <button class="demo-btn" id="demoBtnCf" onclick="runDemoCase('conflict_demo')">🧪 示例 · 凭证冲突拦截</button>
          </div>
        </div>
      </section>

      <!-- Structured Verification Cards & Export Column -->
      <section class="panel" id="panelCards">
        <div class="panel-hd">
          <span id="chatDiscuss"></span><span id="hdCards">📋 主动权益排查与核验卡片</span>
          <span class="pill p-gray" id="overallStatusPill">等待提问</span>
        </div>
        <div class="cards-col" id="cardsMount"></div>
        <div class="export-bar">
          <div style="display:flex;gap:7px;flex-wrap:wrap">
            <button class="btn btn-teal btn-sm" id="btnExportFormal" onclick="exportPersonalDocx('personal_report')" disabled>📄 导出个人权益报告 (.docx)</button>
            <button class="btn btn-ghost btn-sm" id="btnExportMissing" onclick="exportPersonalDocx('missing_checklist')">📋 导出待补证清单 (.docx)</button>
          </div>
          <button class="kit soft" onclick="downloadKit()"></button>
          <div class="audit-foot" id="auditFoot"></div>
        </div>
      </section>
    </div>
  </div>
</main>

<!-- ==================== VIEW 2: MONTHLY PAYCHECK TRACKER ==================== -->
<main class="view" id="view-paycheck">
  <div class="wrap">
__SIGNING_HTML__
    <details id="payRecords" hidden><summary id="payEntry"></summary>
    <div class="grid2">
      <section class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px">
          <h2 style="margin:0;font-size:16px" id="payTitle">💰 每月工资体检（同人按月连续核对）</h2>
          <button class="btn btn-ghost btn-sm" id="btnPayDemo" onclick="loadPaycheckDemo1011()">🧪 示例 · 深圳 10月(8000) → 11月(7500)</button>
        </div>
        <p style="margin:0 0 11px;font-size:12.5px;color:var(--muted)" id="paySub">
          同月支持分次补录并按来源合并（先填合同再传工资单，或先传工资单再补合同）；差额先标「待核实」不直接判欠薪；仅相邻月份称「对比上月」。
        </p>

        <div class="grid2">
          <div class="fld"><label id="lblPkPeriod">工资期 (YYYY-MM，未填先追问) *</label><input class="inp" id="pkPeriod" placeholder="如 2026-11"></div>
          <div class="fld"><label id="lblPkDos">绑定案卷（与首页同步）</label><input class="inp" id="pkDossierRo" disabled></div>
        </div>
        <div class="grid3">
          <div class="fld"><label id="lblPkCb">合同约定基本工资</label><input class="inp" id="pkContractBase" type="number" placeholder="如 8000"></div>
          <div class="fld"><label id="lblPkSb">工资单基本工资</label><input class="inp" id="pkSlipBase" type="number" placeholder="如 7500"></div>
          <div class="fld"><label id="lblPkGross">应发合计 (Gross)</label><input class="inp" id="pkGross" type="number" placeholder="选填"></div>
        </div>
        <div class="grid3">
          <div class="fld"><label id="lblPkNet">实发到手 (Net)</label><input class="inp" id="pkNet" type="number" placeholder="选填"></div>
          <div class="fld"><label id="lblPkAllow">津贴 / 补贴</label><input class="inp" id="pkAllow" type="number" placeholder="选填"></div>
          <div class="fld"><label id="lblPkReimb">报销款（不计工资基数）</label><input class="inp" id="pkReimb" type="number" placeholder="如 400"></div>
        </div>
        <div class="grid3">
          <div class="fld"><label id="lblPkDed">扣款（社保/个税/缺勤）</label><input class="inp" id="pkDed" type="number" placeholder="选填"></div>
          <div class="fld"><label id="lblPkHrs">本工资期总工时 (h)</label><input class="inp" id="pkHours" type="number" placeholder="选填"></div>
          <div class="fld"><label id="lblPkAbsDays">缺勤天数（如有）</label><input class="inp" id="pkAbsenceDays" type="number" step="0.5" placeholder="如 1.5"></div>
        </div>
        <div class="grid2">
          <div class="fld">
            <label id="lblPkAttSt">本工资期出勤状态</label>
            <select class="inp" id="pkAttendanceStatus">
              <option value="unknown" id="optAttUnk">不清楚 / 暂未核对</option>
              <option value="full_attendance" id="optAttFull">全勤（0 天无薪缺勤）</option>
              <option value="has_absence" id="optAttAbs">有缺勤（按左侧天数核对）</option>
            </select>
          </div>
          <div class="fld">
            <label id="lblPkAdjSt">书面调薪/扣款凭证状态</label>
            <select class="inp" id="pkWrittenAdjStatus">
              <option value="unknown" id="optAdjUnk">不清楚 / 暂未核对</option>
              <option value="none" id="optAdjNone">确认没有书面调薪/降薪凭证</option>
              <option value="has_proof" id="optAdjProof">已有双方签署的书面凭证</option>
            </select>
          </div>
        </div>
        <div class="grid2">
          <div class="fld"><label id="lblPkWhrs">香港逐周工时（逗号分隔，用于 468）</label><input class="inp" id="pkWeeklyHrs" placeholder="如 14,18,20,18"></div>
          <div class="fld">
            <label id="lblPkNew468">是否新入职首 4 完整周（仅香港 468）</label>
            <select class="inp" id="pkIsNew468">
              <option value="unknown" id="optNewUnk">未知 / 待补前 3 周历史</option>
              <option value="yes" id="optNewYes">是（新入职首 4 周）</option>
              <option value="no" id="optNewNo">否（已过首 4 周）</option>
            </select>
          </div>
        </div>
        <div class="grid2">
          <div class="fld"><label id="lblPkStart">内地用工日期（1 个自然月合同核对）</label><input class="inp" id="pkStartDate" type="date"></div>
          <div class="fld">
            <label id="lblPkConSt">书面劳动合同状态（内地）</label>
            <select class="inp" id="pkContractStatus">
              <option value="missing_record" id="optConUnk">未核实 / 未留档</option>
              <option value="signed" id="optConSigned">已签书面合同</option>
              <option value="confirmed_unsigned" id="optConUnsigned">确认未签书面合同</option>
            </select>
          </div>
        </div>
        <div class="fld">
          <label id="lblPkNote">缺勤或调薪说明（核清差额用）</label>
          <input class="inp" id="pkAbsNote" placeholder="例如：11月请事假1.5天已留书面请假审批单">
        </div>

        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:9px">
          <button class="btn btn-teal" id="btnPkSubmit" onclick="submitPaycheckCheck(false)">🔍 核对本月工资并归档</button>
          <input type="file" id="pkFileInput" style="display:none" accept=".txt,.docx,.pdf,.png,.jpg,.jpeg" onchange="uploadPaycheckFile(event)">
          <button class="btn btn-ghost" id="btnPkUpload" onclick="document.getElementById('pkFileInput').click()">📎 上传工资单/补件 (.txt/.docx/.pdf)</button>
          <button class="btn btn-ghost btn-sm" id="btnPkExport" onclick="exportPersonalDocx('personal_report')">📄 导出个人报告</button>
        </div>
      </section>

      <section class="card">
        <h2 style="margin:0 0 9px;font-size:16px" id="payResTitle">📊 本月核查结果与跨月走势</h2>
        <button type="button" class="btn btn-ghost" id="payReviewFromWages" onclick="openPayReview()">跨月工资复核</button>
        <div id="paycheckResultMount"></div>
        <hr style="border:0;border-top:1px solid var(--border);margin:13px 0">
        <h3 style="margin:0 0 7px;font-size:14px" id="payHistTitle">🗓️ 本案卷已归档月份（支持逐月删除）</h3>
        <div id="paycheckHistoryMount"></div><button class="kit soft" onclick="downloadKit()"></button>
      </section>
    </div>
    </details>
  </div>
</main>

<!-- ==================== VIEW 3: NEGOTIATION COACH & OFFER COMPARATOR ==================== -->
<main class="view" id="view-tools">
  <div class="wrap">
    <div class="switchStudio"><button id="coachSwitch" class="selected" aria-controls="practice" aria-pressed="true" onclick="selectStudio(false)"></button><button id="offerSwitch" aria-controls="jobs" aria-pressed="false" onclick="selectStudio(true)"></button></div>
    <div class="grid2">
__PRACTICE_HTML__

      <section class="card" id="jobs" hidden>
        <div class="jobIntro">
          <h2 id="offerTitle"></h2><p id="offerSub"></p>
          <div class="minorActions"><button class="jade" id="jobUpload" onclick="byId('jobFiles').click()"></button>
          <input type="file" id="jobFiles" hidden multiple accept=".png,.jpg,.jpeg,.pdf,.txt,.docx">
          <button id="jobType" onclick="switchJobs()"></button></div>
          <select id="jobFocus" aria-label="Priority" onchange="activePractice().jobFocus=this.value" hidden></select>
          <div class="pasteLine"><textarea id="jobText" maxlength="12000" rows="3"></textarea>
          <button class="jade" id="jobRun" onclick="analyzeJob()"></button></div>
          <div class="minorActions"><button id="jobSample" onclick="jobExample()"></button>
          <button id="jobAI" hidden onclick="helpWithAI()"></button></div>
          <p id="jobSub"></p>
        </div>
        <div id="jobResult" aria-live="polite"></div>
        <details id="offerDetails"><summary id="offerOptional"></summary>
        <div class="fld" style="max-width:240px">
          <label id="lblOfFx">换算汇率假设（1 HKD = ? CNY）</label>
          <input class="inp" id="ofFx" type="number" step="0.01" value="0.92">
        </div>
        <div class="grid2">
          <div class="item-box">
            <strong>Offer A</strong>
            <div class="fld"><label class="of-lbl-name">名称</label><input class="inp" id="ofALbl" value="香港 Offer A" data-default-zh="香港 Offer A"></div>
            <div class="grid2">
              <div class="fld"><label class="of-lbl-juris">地区</label><select class="inp" id="ofAJuris"><option value="HK" class="of-opt-hk">香港</option><option value="PRC" class="of-opt-prc">内地</option></select></div>
              <div class="fld"><label class="of-lbl-cur">原币</label><select class="inp" id="ofACur"><option value="HKD">HKD</option><option value="CNY">CNY</option></select></div>
            </div>
            <div class="grid2">
              <div class="fld"><label class="of-lbl-base">月薪（税前）</label><input class="inp of-ph-base" id="ofABase" type="number" placeholder="留空不猜"></div>
              <div class="fld"><label class="of-lbl-months">发薪月数</label><input class="inp" id="ofAMonths" type="number" placeholder="13"></div>
            </div>
            <div class="grid2">
              <div class="fld"><label class="of-lbl-hrs">周工时</label><input class="inp" id="ofAHrs" type="number" placeholder="42"></div>
              <div class="fld"><label class="of-lbl-leave">年假天数</label><input class="inp" id="ofALeave" type="number" placeholder="14"></div>
            </div>
            <div class="grid2">
              <div class="fld"><label class="of-lbl-house">月房租（原币）</label><input class="inp of-ph-opt" id="ofAHouse" type="number" placeholder="选填"></div>
              <div class="fld"><label class="of-lbl-comm">月通勤（原币）</label><input class="inp of-ph-opt" id="ofAComm" type="number" placeholder="选填"></div>
            </div>
          </div>

          <div class="item-box">
            <strong>Offer B</strong>
            <div class="fld"><label class="of-lbl-name">名称</label><input class="inp" id="ofBLbl" value="深圳 Offer B" data-default-zh="深圳 Offer B"></div>
            <div class="grid2">
              <div class="fld"><label class="of-lbl-juris">地区</label><select class="inp" id="ofBJuris"><option value="PRC" class="of-opt-prc">内地</option><option value="HK" class="of-opt-hk">香港</option></select></div>
              <div class="fld"><label class="of-lbl-cur">原币</label><select class="inp" id="ofBCur"><option value="CNY">CNY</option><option value="HKD">HKD</option></select></div>
            </div>
            <div class="grid2">
              <div class="fld"><label class="of-lbl-base">月薪（税前）</label><input class="inp of-ph-base" id="ofBBase" type="number" placeholder="留空不猜"></div>
              <div class="fld"><label class="of-lbl-months">发薪月数</label><input class="inp" id="ofBMonths" type="number" placeholder="14"></div>
            </div>
            <div class="grid2">
              <div class="fld"><label class="of-lbl-hrs">周工时</label><input class="inp" id="ofBHrs" type="number" placeholder="48"></div>
              <div class="fld"><label class="of-lbl-leave">年假天数</label><input class="inp" id="ofBLeave" type="number" placeholder="10"></div>
            </div>
            <div class="grid2">
              <div class="fld"><label class="of-lbl-house">月房租（原币）</label><input class="inp of-ph-opt" id="ofBHouse" type="number" placeholder="选填"></div>
              <div class="fld"><label class="of-lbl-comm">月通勤（原币）</label><input class="inp of-ph-opt" id="ofBComm" type="number" placeholder="选填"></div>
            </div>
          </div>
        </div>
        <button class="btn btn-blue" id="btnOfferRun" style="margin-top:9px" onclick="runOfferCompare()">测算生活结余</button>
        <div id="offerOut" style="margin-top:9px"></div></details>
      </section>
    </div>
  </div>
</main>

<!-- ==================== VIEW 4: PURE PUBLIC CAREER KNOWLEDGE PAGE ==================== -->
<main class="view" id="view-knowledge">
  <div class="wrap">
    <section class="card">
      <button class="soft" style="float:right;margin-top:0" id="shareGuide" onclick="shareGuide()"></button><h2 style="margin:0 0 16px;font-size:21px" id="knwTitle">📚 港深公共职业权益知识页（免费公开 · 与个人案卷完全隔离）</h2>
      <section id="guideStream"></section><div id="storyDraft" hidden></div><div id="communityBody"></div><details id="guideArchive"><summary id="archiveLabel"></summary><div id="knwBodyMount"><div class="grid2">
    <div class="item-box">
      <strong>🇭🇰 香港关键法定节点（Cap.57 &amp; Cap.608）</strong>
      <ul style="margin:6px 0 0;padding-left:18px;font-size:12.5px">
        <li><strong>2025-05-01 取消雇主强制性 MPF（ERMC）对冲：</strong>雇主不可再用强制性 MPF 供款抵销转制后服务年资产生的遣散费/长服金（雇主自愿供款 ERVC 或约满酬金须另核）。</li>
        <li><strong>2026-01-18「468」连续性合约：</strong>同一雇主新入职首 3 周仍须每周 ≥17 小时；第 4 周起若单周 &lt;17 小时可回看紧接前三周合计 ≥68 小时。</li>
        <li><strong>法定最低工资（Cap.608）：</strong>须按工资期总工作时数与可计工资核对（2025-05-01 起 HKD 42.1/时；2026-05-01 起 HKD 43.1/时）。</li>
        <li><strong>法定付款时限区分：</strong>一般终止合约付款（尾薪/代通知金/年假）须于 7 天内支付（s.25）；遣散费须由雇员 3 个月内书面申索、雇主接获后 2 个月内支付（s.31N–31O）。免费求助：香港劳工处 2717 1771。</li>
      </ul>
    </div>
    <div class="item-box">
      <strong>🇨🇳 内地关键法定节点（北上广深杭）</strong>
      <ul style="margin:6px 0 0;padding-left:18px;font-size:12.5px">
        <li><strong>N 与 2N 互斥不累加：</strong>协商一致/法定补偿看 N（《劳动合同法》第 47 条）；单方违法解除看 2N（第 87 条），择一适用。</li>
        <li><strong>工资基数区分：</strong>经济补偿按离职前 12 个月平均应发工资（含奖金津贴不含报销）；未休法定年休假月工资基数依《实施办法》第十一条须另行剔除加班工资。</li>
        <li><strong>未签书面合同 1 个自然月规则：</strong>自用工之日起满一个自然月未签存在二倍工资敞口（须同步核查法定例外）。</li>
        <li><strong>离职协议红线：</strong>切勿轻签「本人因个人原因自愿离职」或未写清结算项目的兜底放弃条款。免费热线：12348。</li>
      </ul>
    </div>
  </div>
  </div>
  </details>
  <div id="publicOptions"></div>
    </section>
  </div>
</main>

<!-- Settings subpages. Reminders live in the bell sheet. -->
<main class="view" id="view-privacy">
  <div class="wrap">
    <button class="btn btn-ghost" id="settingsBack" onclick="backFromSettings()"></button>
    __PERSONAL_HTML__
    <div class="settingsPages">
      <section class="card" id="privacyControls">
        <h2 id="privTitle">隐私与资料管理</h2>
        <label class="privacyRow">
          <span><b id="lblConsentTitle"></b><small id="lblConsentSub"></small></span>
          <input class="prefSwitch" type="checkbox" id="chkSaveConsent" autocomplete="off" onchange="toggleSaveConsent()">
        </label>
        <label class="privacyRow">
          <span><b id="privacyTextLabel"></b><small id="casePrivacyNote"></small></span>
          <input class="prefSwitch" type="checkbox" id="privacyText" autocomplete="off" onchange="byId('caseKeep').click()">
        </label>
        <label class="privacyRow">
          <span><b id="privacyMemoryLabel"></b><small id="privacyMemoryNote"></small></span>
          <input class="prefSwitch" type="checkbox" id="privacyMemory" autocomplete="off" onchange="byId('bayMemory').click();this.checked=byId('bayMemory').checked">
        </label>
        <p class="sheetNote" id="privLifecycleBox"></p>
        <button class="btn btn-rose btn-sm" id="btnClearAll" onclick="clearAllPersonalData()">清除对话、材料和偏好</button>
      </section>
    </div>
  </div>
</main>

<button id="buddy" aria-label="小湾" aria-expanded="false" onclick="toggleGuide()">
<svg viewBox="0 0 400 400" aria-hidden="true"><use href="#bayMark"/></svg></button>
<aside id="guidePanel" hidden>
<div class="guideHead"><strong id="buddyName"></strong><button class="quiet" id="muteBuddy" onclick="hideBuddy()"></button><button class="quiet" onclick="toggleGuide()">✕</button></div>
<div id="guideBody"></div>
<button id="guideAction" class="btn btn-teal" onclick="guideAction()"></button>
<button id="guideAI" class="quiet" onclick="helpWithAI()"></button>
</aside>
<button id="showBuddy" class="quiet" onclick="returnBuddy()" hidden></button>
</div>
<div class="toast" id="toast" role="status"></div>

<script>
let currentLang = "zh-CN";
let spaceTag = document.body.dataset.space || "guest";
__UI_I18N_JS__


function L(str){ return currentLang === "zh-HK" ? toHKTrad(str) : String(str == null ? "" : str); }
function esc(s){ return String(s==null?"":s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;"); }
function showToast(msg){
  const el = document.getElementById("toast");
  el.textContent = currentLang === "en" ? String(msg) : L(msg);
  el.style.display = "block";
  clearTimeout(window._tT); window._tT = setTimeout(()=>{ el.style.display="none"; }, 2800);
}
function showToastKey(key, arg){ showToast(localizedToastText(key, arg)); }

/* ==================== MULTI-DOSSIER DATA-DRIVEN STATE (ZERO STALE HTML CACHES!) ==================== */
// Each new browser context starts with its own temporary case. Language changes reuse it.
function freshCaseId(){
  const bytes=crypto.getRandomValues(new Uint8Array(8));
  return "wrk_"+Array.from(bytes,x=>x.toString(16).padStart(2,"0")).join("");
}
let activeDossierId = freshCaseId();
const localDossiers = {};
let pendingFile = null;
let conflictChoices = {};
let conflictCustomDrafts = {};
// A case owns its draft and unsent file in memory. Only explicitly selected text
// transcripts can be saved. Never replay a transcript into a new server case.
const byId = id => document.getElementById(id);
const caseText = (cn,hk,en) => currentLang==="en" ? en : currentLang==="zh-HK" ? hk : cn;
const formFields = Array.from(document.querySelectorAll(
  "#chatInput,#taskFocusSel,#coachInput,#view-tools input[id],#view-tools select[id]:not(#voiceList):not(#voiceRate),"+
  "#view-paycheck input[id],#view-paycheck select[id],#view-paycheck textarea[id],"+
  "#remCat,#remTitle,#remDate,#remNotes"
)).filter(el=>el.type!=="file" && !el.readOnly);
const initialFieldValues = Object.fromEntries(formFields.map(el=>[el.id,el.value]));
function caseIsActive(d){return d && d===localDossiers[activeDossierId];}
function parkCase(){
  const d=localDossiers[activeDossierId];
  if(!d) return;
  const fields=Object.fromEntries(formFields.map(el=>[el.id,el.value]));
  d.draft={fields,pendingFile,conflictChoices,conflictCustomDrafts};
}
function activateCase(d, keepDrawer=false){
  if(!caseIsActive(d)){ window.closeAnnual?.(); window.closeReviewFiles?.(); window.clearPayReview?.(); byId("taskDesk").close(); stopVoice(); parkCase(); byId("payRecords").open=false;byId("offerDetails").open=false;notePractice(); }
  activeDossierId=d.dossier_id;
  d.lastVisit=Date.now();
  if(!keepDrawer)setDrawer(false);
  const tmp=d.draft || {};
  const fields=tmp.fields || initialFieldValues;
  for(const el of formFields) el.value=fields[el.id] ?? initialFieldValues[el.id];
  translateDefaultOfferNames();
  conflictChoices=tmp.conflictChoices || {};
  conflictCustomDrafts=tmp.conflictCustomDrafts || {};
  clearPendingFile();
  pendingFile=tmp.pendingFile || null;
  d.draft=null;
  if(!keepDrawer)byId("caseFind").value="";
  syncAllViewsForDossier(d);
}
const transcriptPrefix=()=>spaceTag==="guest"?"baylabor.text.v1.":"baylabor.account."+spaceTag+".";
function storageNotice(){
  showToast(caseText("浏览器无法更新记录，请检查存储设置。","瀏覽器無法更新記錄，請檢查儲存設定。","Could not update this browser's storage. Check site settings."));
}
function storeText(d){
  if(!d.keepText || localDossiers[d.dossier_id]!==d) return;
  try {
    const messages=d.messages.filter(m=>!m.isSystemMsg && m.rawText).map(m=>({
      role:m.role, text:m.savedText || (m.role==="user" ? m.rawText :
        currentLang==="en" && m.responseData ? enBuildAssistantReply(m.responseData) :
        currentLang==="zh-HK" ? hkReply(m.responseData,m.rawText) : m.rawText)
    }));
    localStorage.setItem(transcriptPrefix()+d.localKey,JSON.stringify({
      // A generated number is a list label, not a saved conversation title.
      title:hasDefaultTitle(d) ? "" : dossierDisplayTitle(d),messages,lastVisit:d.lastVisit||Date.now()
    }));
  } catch(e){ d.keepText=false; storageNotice(); }
}
function forgetText(d){
  if(!d.localKey) return true;
  try {localStorage.removeItem(transcriptPrefix()+d.localKey); d.keepText=false; return true;}
  catch(e){storageNotice();return false;}
}
window.addEventListener("storage",ev=>{
  if(ev.newValue!==null || (ev.key && !ev.key.startsWith(transcriptPrefix()))) return;
  for(const d of Object.values(localDossiers)){
    if(d.keepText && (!ev.key || ev.key===transcriptPrefix()+d.localKey)) d.keepText=false;
  }
  renderDossierList();
  refreshExperience(localDossiers[activeDossierId]);
  syncHeaderWithDossier();
});
function loadLocalTexts(){
  try {
    for(const k of Object.keys(localStorage)){
      if(!k.startsWith(transcriptPrefix())) continue;
      try{
        const x=JSON.parse(localStorage.getItem(k));
        if(!x || !Array.isArray(x.messages) || typeof x.title!=="string") continue;
        const d=ensureLocalDossier(freshCaseId());
        d.localKey=k.slice(transcriptPrefix().length);
        d.lastVisit=Number.isFinite(x.lastVisit)?x.lastVisit:0;
        d.keepText=true;d.readback=true;d.title=x.title.slice(0,80);
        d.messages=x.messages.filter(m=>m && typeof m.text==="string" && ["user","assistant"].includes(m.role))
          .map(m=>({role:m.role,rawText:m.text,savedText:m.text}));
      }catch(e){continue;}
    }
  }catch(e){/* Private browsing without storage still supports temporary cases. */}
}
function setTextPreference(){
  const d=localDossiers[activeDossierId];
  if(byId("caseKeep").checked){
    const ok=confirm(caseText(
      "这会把本案已发送的对话文字和标题明文保存在此浏览器，直到手动删除。可能含敏感信息，共用设备请勿开启。不会保存附件或未发草稿。继续吗？",
      "這會將本案已傳送的對話文字和標題以明文儲存在此瀏覽器，直至手動刪除。可能包含敏感資料，共用裝置請勿開啟。不會儲存附件或未發草稿。繼續嗎？",
      "Save the title and sent messages in plain text in this browser until deleted? They may contain sensitive details. Avoid shared devices. Files and unsent drafts are excluded."));
    if(ok){ d.localKey=d.localKey || freshCaseId();d.keepText=true;storeText(d); }
  }else forgetText(d);
  renderDossierList();
  refreshExperience(d);
  syncHeaderWithDossier();
}
function renameActiveCase(){
  const d=localDossiers[activeDossierId];
  const value=prompt(caseText("给本案命名","為個案命名","Name this conversation"),dossierDisplayTitle(d));
  if(value && value.trim()){ d.title=value.trim().slice(0,80); storeText(d);renderDossierList(); }
}
function updateCaseLabels(){
  const d=localDossiers[activeDossierId];
  if(!d) return;
  byId("caseFind").placeholder=caseText("搜索对话与案名","搜尋對話及個案名稱","Search conversations");
  byId("caseFind").setAttribute("aria-label",byId("caseFind").placeholder);
  byId("caseKeep").checked=!!d.keepText;
  byId('privacyText').checked=!!d.keepText;
  text('privacyTextLabel',caseText('在本机保留当前对话','在本機保留目前對話','Keep this chat on this device'));
  text('casePrivacyNote',caseText('标题和已发送的文字会以明文保留，退出账号后仍可在本机找到。共用设备请勿开启。','標題及已傳送的文字會以明文保留，登出後仍可在本機找到。共用裝置請勿開啟。','Titles and sent messages remain on this device in plain text after sign-out. Avoid shared devices.'));
  text('privacyMemoryLabel',caseText('跨对话记住偏好','跨對話記住偏好','Remember preferences across chats'));
  text('privacyMemoryNote',caseText('在本机记住关注点、回答长短偏好和最近 32 次工具执行结果。关闭即删除。','在本機記住關注點、回答長短偏好和最近 32 次工具執行結果。關閉即刪除。','Keep priorities, reply length and 32 recent tool outcomes here. Turn off to erase.'));
  byId("caseKeepLabel").textContent=caseText("本机保留本案对话文字","在此裝置保留本案對話文字","Keep this chat on this device");
  byId("caseLocalNote").textContent=caseText("对话文字单独保存。关页后仅可回看，核算需重新提交资料。","對話文字另行儲存。關頁後只供重溫，核算須重新提交資料。","Saved text is for review only after reloading. Resubmit facts for a new calculation.");
  byId("caseRename").textContent=caseText("重命名","重新命名","Rename");
  refreshSidebar();
  byId("caseLocalNote").hidden=!d.keepText;
  byId("caseBanner").hidden=!d.readback;
  byId("caseBanner").textContent=caseText("下方旧对话仅供回看。新问题使用独立案卷，核算前请重新提供事实。","以下舊對話只供重溫。新問題使用獨立個案，核算前請重新提供資料。","Saved messages are for review. New messages use a fresh case. Please provide the facts again.");
  const chat=document.body.classList.contains("case-chat");
  byId("caseView").textContent=chat ? caseText("完整视图","完整檢視","Full view") : caseText("轻对话","輕對話","Chat view");
  byId("caseView").setAttribute("aria-pressed",String(chat));
  paintAttachment();
}
function toggleCaseView(){
  document.body.classList.toggle("case-chat");
  updateCaseLabels();
  if(!matchMedia("(max-width:1024px)").matches) byId("chatInput").focus({preventScroll:true});
}
function attachCaseFile(files){
  if(!files || !files.length) return;
  if(files.length>1){bayAgent.edit([...files]);return}
  const f=files[0];
  if(files.length!==1 || !/\.(docx|pdf|txt|png|jpe?g)$/i.test(f.name) || f.size>5*1024*1024){
    showToast(caseText("一次请选择一份支持的材料，最大 5 MB。","請每次選擇一份支援的文件，最大 5 MB。","Choose one supported file up to 5 MB."));return;
  }
  clearPendingFile();pendingFile=f;
  syncHeaderWithDossier();
}
byId("panelChat").addEventListener("dragover",ev=>{
  if(ev.dataTransfer.types.includes("Files")){ ev.preventDefault();byId("panelChat").classList.add("dragging"); }
});
byId("panelChat").addEventListener("dragleave",ev=>{
  if(!byId("panelChat").contains(ev.relatedTarget)) byId("panelChat").classList.remove("dragging");
});
byId("panelChat").addEventListener("drop",ev=>{
  byId("panelChat").classList.remove("dragging");
  if(ev.dataTransfer.files.length){ ev.preventDefault();attachCaseFile(ev.dataTransfer.files); }
});


function translateDefaultOfferNames(){
  // Translate untouched default Offer A/B labels only
  const defOfferNames = {
    ofALbl: {"zh-CN":"香港 Offer A", "zh-HK":"香港 Offer A", "en":"Hong Kong Offer A"},
    ofBLbl: {"zh-CN":"深圳 Offer B", "zh-HK":"深圳 Offer B", "en":"Shenzhen Offer B"}
  };
  Object.keys(defOfferNames).forEach(id => {
    const el = document.getElementById(id);
    if(el && Object.values(defOfferNames[id]).includes(el.value.trim())){
      el.value = defOfferNames[id][currentLang];
    }
  });

}


function defaultEmptyCardsHtml(){
  return `<div class="rcard">
    <h3>${esc(currentLang==="en" ? "👋 Ask One Question — Uncover Outcome-Changing Checks" : L("👋 你只问一个问题，我帮你查清隐藏风险"))}</h3>
    <p style="margin:0 0 8px;color:var(--muted);font-size:12.5px">${esc(currentLang==="en"
      ? "Whether checking a contract before signing, auditing a monthly payslip, or reviewing an exit offer, this panel separates Verified / Conditional Est. / Pending Info / Needs Pro Review with clear sources, mutual exclusions, and next steps."
      : L("无论是签约前查条款、发薪后对工资单还是谈离职报价，右侧都会按「已核实 / 条件性估算 / 待补资料 / 待专业复核」清晰列出依据、互斥项、遗漏核查与下一步。"))}</p>
    <div style="display:flex;gap:6px;flex-wrap:wrap">
      <span class="pill p-teal">✓ ${esc(currentLang==="en" ? "Strict Mutual Exclusion (N vs 2N / SP vs LSP)" : L("互斥项绝不累加（N vs 2N / SP vs LSP）"))}</span>
      <span class="pill p-blue">✓ ${esc(currentLang==="en" ? "Pause on Conflict · Zero Guessing" : L("缺证不猜、矛盾先停"))}</span>
      <span class="pill p-amber">✓ ${esc(currentLang==="en" ? "Honest Refusal on Images/Scans" : L("纯图扫描件绝不假装读图"))}</span>
    </div>
  </div>`;
}

function defaultPaycheckPromptHtml(){
  return `<p style="color:var(--soft);font-size:13px">${esc(currentLang==="en"
    ? "Enter a wage period (YYYY-MM) and payslip figures, upload a text/DOCX/PDF payslip, or click the Shenzhen Oct -> Nov demo button above."
    : L("填写工资期（YYYY-MM）与分项金额、上传文字版工资单，或点击上方「🧪 示例 · 深圳 10月(8000) → 11月(7500)」体验连续核对。"))}</p>`;
}

function ensureLocalDossier(id){
  if(!localDossiers[id]){
    localDossiers[id] = {
      dossier_id: id,
      title: "",          // empty means default localized title; custom/user titles preserved verbatim!
      titleKey: "default",
      jurisdiction: "UNSET",
      city: null,
      business_date: null,
      policy_version: "UNSET",
      dossierVersion: 1,
      isSampleDemo: false,
      messages: [],
      cards: [],
      lastMeta: null,
      canExportFormal: false,
      saveConsent: false,
      paychecks: {},
      lastPaycheckObj: null,   // structured raw JSON (re-rendered on language switch!)
      coachTurns: [],          // structured raw JSON turns (re-rendered on language switch!)
      reminders: []
    };
  }
  return localDossiers[id];
}

function hasDefaultTitle(d){return !d.title && d.titleKey==="default";}
function renumberChats(){
  // Use creation order before search and recent-first sorting. IDs and drafts never change.
  const chats=Object.values(localDossiers);
  const named=new Set(chats.map(d=>d.title));
  const prefix=caseText("新对话","新對話","New chat")+" ";
  let number=0;
  for(const d of chats){
    if(!hasDefaultTitle(d))continue;
    do{number++}while(named.has(prefix+number));
    d.defaultTitle=prefix+number;
  }
}
function dossierDisplayTitle(d){
  if(d.title) return d.title; // preserve user's own title verbatim!
  if(d.titleKey === "demo_sz_dep") return currentLang==="en" ? "Demo: Shenzhen 3y Exit Offer" : L("深圳3年离职报价示例");
  if(d.titleKey === "demo_hk_468") return currentLang==="en" ? "Demo: HK 468 First-4w Compare" : L("香港首四周468对比示例");
  if(d.titleKey === "demo_con_prc") return currentLang==="en" ? "Demo: Pre-Sign Contract Check" : L("个人合同体检示例");
  if(d.titleKey === "demo_conflict") return currentLang==="en" ? "Demo: Evidence Conflict Pause" : L("凭证冲突拦截示例");
  if(d.titleKey === "demo_pay_sz") return currentLang==="en" ? "Demo: Shenzhen Oct-Nov Paycheck" : L("深圳10-11月工资体检示例");
  return d.defaultTitle;
}

function renderDossierList(){
  renumberChats();
  const mount = document.getElementById("dossierList");
  updateCaseLabels();
  const needle=byId("caseFind").value.trim().toLowerCase();
  const empty=localDossiers[activeDossierId]?.vacant===true;
  byId("caseActions").hidden=empty;
  if(empty){mount.textContent=caseText("还没有对话","暫時沒有對話","No chats yet");return;}
  const ids=Object.keys(localDossiers).filter(id=>{
    const d=localDossiers[id];
    return !needle || dossierDisplayTitle(d).toLowerCase().includes(needle) ||
        d.messages.some(m=>String(m.rawText||"").toLowerCase().includes(needle));
  });
  if(!ids.length){mount.textContent=caseText("没有匹配的对话","沒有符合的對話","No matching conversations");return;}
  drawRecent(mount,ids);
}

function syncHeaderWithDossier(){
  const d = ensureLocalDossier(activeDossierId);
  document.getElementById("regionSel").value = d.jurisdiction || "UNSET";
  const cSel = document.getElementById("citySel");
  // Localize visible city option labels while keeping canonical PRC values intact!
  Array.from(cSel.options).forEach(opt => { opt.textContent = cityLabel(opt.value); });
  if(d.jurisdiction === "PRC"){
    cSel.style.display = "inline-block";
    cSel.value = d.city || "深圳";
  } else {
    cSel.style.display = "none";
  }
  syncArea();
  const rLabel = regionDisplay(d.jurisdiction, d.city);
  document.getElementById("stripDossier").textContent = (currentLang==="en" ? "Dossier: " : L("案卷：")) + d.dossier_id + " (v" + (d.dossierVersion||1) + ")";
  document.getElementById("stripRegion").textContent = (currentLang==="en" ? "Region: " : L("地区：")) + rLabel;
  document.getElementById("stripPolicy").textContent = (currentLang==="en" ? "Policy: " : L("规则版本：")) + (d.policy_version || "UNSET");
  const modePill = document.getElementById("stripModePill");
  if(modePill){
    modePill.textContent = d.keepText
      ? caseText("对话文字保存在此浏览器","對話文字儲存在此瀏覽器","Chat text saved in this browser")
      : d.saveConsent
      ? (currentLang==="en" ? "Archive Saved" : L("已开启服务端摘要"))
      : (currentLang==="en" ? "Temporary Mode (Unsaved)" : L("临时模式（未写档案）"));
    modePill.className = "pill " + (d.saveConsent || d.keepText ? "p-teal" : "p-gray");
  }
  const sb = document.getElementById("stripSampleBadge");
  if(sb){
    sb.textContent = currentLang==="en" ? "🧪 Demo Dossier" : L("🧪 示例案卷");
    sb.style.display = d.isSampleDemo ? "inline-flex" : "none";
  }
  document.getElementById("pkDossierRo").value = d.dossier_id + " (" + rLabel + ")";
  byId("chkSaveConsent").checked = d.pendingConsent ?? Boolean(d.saveConsent);
  byId("chkSaveConsent").disabled = d.pendingConsent!==undefined;
  document.getElementById("btnExportFormal").disabled = !d.canExportFormal;
  const pkExp = document.getElementById("btnPkExport");
  if(pkExp) pkExp.disabled = !d.canExportFormal;
  paintAttachment();
}

function syncAllViewsForDossier(d){
  if(!caseIsActive(d)){
    if(localDossiers[d.dossier_id]===d) renderDossierList();
    return;
  }
  renderDossierList();
  refreshExperience(d);
  syncHeaderWithDossier();
  renderChatFeed(d);
  renderCards(d);
  renderPaycheckResult(d);
  renderPaycheckHistory(d);
  renderCoachFeed(d);
  renderOfferResult();
  renderReminders(d);
}

function createNewDossier(customId, titleKeyOrText, isCustomTitle){
  const nid = customId || freshCaseId();
  const d = ensureLocalDossier(nid);
  if(titleKeyOrText){
    if(isCustomTitle) d.title = titleKeyOrText;
    else d.titleKey = titleKeyOrText;
  }
  activateCase(d);
  if(!customId){
    if(matchMedia("(max-width:1024px)").matches) byId("panelChat").scrollIntoView({block:"start"});
    showToastKey("new_dossier");
  }
  return d;
}

async function selectDossier(id){
  const d=localDossiers[id];
  if(!d) return;
  if(caseIsActive(d)){
    setDrawer(false);
    if(matchMedia("(max-width:1024px)").matches) byId("panelChat").scrollIntoView({block:"start"});
    return;
  }
  activateCase(d);
  if(matchMedia("(max-width:1024px)").matches) byId("panelChat").scrollIntoView({block:"start"});
  if(!d.lastMeta && !Object.keys(d.paychecks).length && !d.reminders.length) return;
  const before=d.dossierVersion;
  try {
    const r = await workerFetch("/api/v3/worker/dossiers/" + encodeURIComponent(id));
    if(r.ok){
      const j = await r.json();
      if(j.dossier && d.dossierVersion===before && j.dossier.version>=before){
        d.jurisdiction = j.dossier.jurisdiction || d.jurisdiction;
        d.city = j.dossier.city || d.city;
        d.business_date = j.dossier.business_date || d.business_date;
        d.policy_version = j.dossier.policy_version || d.policy_version;
        d.dossierVersion = j.dossier.version || d.dossierVersion;
        d.saveConsent = j.dossier.save_consent === true && d.saveConsent !== false;
        d.isSampleDemo = Boolean(j.dossier.is_sample_demo || d.isSampleDemo);
        if(d.saveConsent) d.paychecks = j.dossier.monthly_paychecks || {};
        d.reminders = j.dossier.reminders || [];
      }
    }
  } catch(e){}
  syncAllViewsForDossier(d);
}

function deleteOneDossier(id){
  const d=localDossiers[id], modal=byId("deleteChatDialog");
  if(!d || modal.open)return;
  text("deleteChatTitle",tr("删除这段对话？","刪除此對話？","Delete this chat?"));
  text("deleteChatName",dossierDisplayTitle(d));
  text("deleteChatNote",tr("对话、本机保存的文字和关联提醒都将删除，无法恢复。","對話、裝置儲存的文字及相關提醒將一併刪除，無法復原。","This removes the chat, saved text on this device and related reminders. This cannot be undone."));
  text("cancelDeleteChat",tr("取消","取消","Cancel"));
  text("confirmDeleteChat",tr("删除","刪除","Delete"));
  byId("confirmDeleteChat").onclick=()=>{
    if(!modal.open || localDossiers[id]!==d)return;
    modal.close();
    removeChat(d);
  };
  modal.showModal();
}
async function removeChat(d){
  if(!bayAgent.forget(d)||!forgetText(d))return;
  const id=d.dossier_id,wasActive=caseIsActive(d);
  resetPractice(d);
  taskDesk.clear(d);
  delete localDossiers[id];
  if(wasActive){
    let next=Object.values(localDossiers).sort((a,b)=>(b.lastVisit||0)-(a.lastVisit||0))[0];
    if(!next){
      next=ensureLocalDossier(freshCaseId());
      next.vacant=true;
      byId("caseFind").value="";
      document.body.classList.remove("case-chat");
    }
    activateCase(next,true);
  }else renderDossierList();
  if(drawerShown())(byId("dossierList").querySelector(".dos-item")||document.querySelector(".drawerNew")).focus({preventScroll:true});
  showToast(tr("已删除对话","已刪除對話","Chat deleted"));
  const r=await workerFetch("/api/v3/worker/dossiers/"+encodeURIComponent(id),{method:"DELETE"}).catch(()=>null);
  const data=r?.ok ? await r.json().catch(()=>null) : null;
  if(!data?.ok||data.dossier_id!==id)showToast(tr("已清除本机对话，服务端删除待确认。","已清除本機對話，伺服器刪除待確認。","Local chat removed. Server deletion could not be confirmed."));
}

/* ==================== DECOUPLED REGION vs LANGUAGE CONTROLS ==================== */
async function onRegionChange(){
  const j = document.getElementById("regionSel").value;
  const cSel = document.getElementById("citySel");
  let city = null;
  if(j === "PRC"){
    cSel.style.display = "inline-block";
    city = cSel.value || "深圳";
  } else {
    cSel.style.display = "none";
  }
  await syncDossierRegionToServer(j, city);
}

async function onCityChange(){
  if(document.getElementById("regionSel").value !== "PRC") return;
  await syncDossierRegionToServer("PRC", document.getElementById("citySel").value);
}

async function syncDossierRegionToServer(juris, city, silentMsg){
  const d = ensureLocalDossier(activeDossierId);
  const changed = (d.jurisdiction !== "UNSET" && d.jurisdiction !== juris) || (juris === "PRC" && d.city && city && d.city !== city);
  const hadResults = d.lastMeta || d.cards.length || d.lastPaycheckObj ||
    Object.keys(d.paychecks).length || d.messages.some(m => m.agent && !m.stale);
  if(d.jurisdiction!==juris || changed){
    if(changed){taskDesk.clear(d);d.studioFrom=d.messages.length}
    if(d.mission)d.mission.region="UNSET";
    d.agentEpoch=(d.agentEpoch||0)+1;
    bayAgent.expireDrill(d);
    for(const m of d.messages)if(m.agent || (changed && m.responseData))m.stale=true;
    if(d.signing||d.signBusy){d.signing=null;d.signJob=(d.signJob||0)+1;d.signBusy=false}
  }
  d.jurisdiction = juris;
  d.city = juris === "PRC" ? city : null;
  if(changed){
    d.cards = [];
    d.canExportFormal = false;
    d.lastMeta=null; resetPractice(d);
    d.paychecks = {};
    d.lastPaycheckObj = null;
    conflictChoices = {};
    conflictCustomDrafts = {};
  }
  // Region selection is UI state. A synthetic chat turn would displace the welcome screen.
  const epoch = d.agentEpoch;
  syncAllViewsForDossier(d);
  if(changed && hadResults && !silentMsg) showToastKey("region_switched");
  try {
    const r = await workerFetch("/api/v3/worker/dossiers/region", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({dossier_id: activeDossierId, jurisdiction: juris, city: d.city})
    });
    if(r.ok){
      const res = await r.json();
      if(res.dossier && d.agentEpoch === epoch && localDossiers[d.dossier_id] === d){
        d.policy_version = res.dossier.policy_version;
        d.dossierVersion = res.dossier.version;
        d.business_date = res.dossier.business_date;
        if(caseIsActive(d)) syncHeaderWithDossier();
      }
    }
  } catch(e){}
}

function applyUiLang(lang, silent){
  const boxButton=byId("toolbox");
  boxButton.title=boxButton.ariaLabel=boxButton.lastElementChild.textContent=lang==='en'?'Tools':'工具箱';
  if(!silent)byId('taskDesk').close();
  // Strictly UI language switch: NEVER modifies dossier region/city/version, NEVER re-sends API requests,
  // and NEVER clears user drafts, pending attachments, conflict choices, or half-filled form inputs!
  stopVoice();stopSpeaking();
  currentLang = I18N[lang] ? lang : "zh-CN";
  document.documentElement.lang = currentLang;
  text('payReviewFromWages',tr('跨月工资复核','跨月薪金核對','Multi-month pay review'));
  text('reviewNavLabel',tr('工资与证据复核','薪金與證據核對','Pay & evidence'));
  document.getElementById("langSel").value = currentLang;
  const dict = I18N[currentLang];
  document.title = dict.docTitle;

  // Apply textContent by ID for all static controls
  Object.keys(dict).forEach(k => {
    if(k.startsWith("ph") || (k.startsWith("lblOf") && k!=="lblOfFx") || k.startsWith("optOf") || k === "docTitle" || k === "chatPh" || k === "coachPh" || k === "privLifecycleHtml" || k.startsWith("btnLargeFont")) return;
    const el = document.getElementById(k);
    if(el) el.textContent = dict[k];
  });

  // Apply placeholders (WITHOUT touching .value!)
  const phMap = [
    ["chatInput", "chatPh"], ["coachInput", "coachPh"], ["pkPeriod", "phPkPeriod"],
    ["pkContractBase", "phPkCb"], ["pkSlipBase", "phPkSb"], ["pkGross", "phPkGross"],
    ["pkNet", "phPkNet"], ["pkAllow", "phPkAllow"], ["pkReimb", "phPkReimb"],
    ["pkDed", "phPkDed"], ["pkHours", "phPkHrs"], ["pkAbsenceDays", "phPkAbsDays"],
    ["pkWeeklyHrs", "phPkWhrs"], ["pkAbsNote", "phPkNote"],
    ["remTitle", "phRemTitle"], ["remNotes", "phRemNotes"]
  ];
  phMap.forEach(([id, key]) => { const el = document.getElementById(id); if(el && dict[key]) el.placeholder = dict[key]; });

  // Apply Offer form class labels & placeholders (never overwrite user-modified Offer A/B names!)
  const clsMap = [
    [".of-lbl-name","lblOfName"], [".of-lbl-juris","lblOfJuris"], [".of-lbl-cur","lblOfCur"],
    [".of-lbl-base","lblOfBase"], [".of-lbl-months","lblOfMonths"], [".of-lbl-hrs","lblOfHrs"],
    [".of-lbl-leave","lblOfLeave"], [".of-lbl-house","lblOfHouse"], [".of-lbl-comm","lblOfComm"],
    [".of-opt-hk","optOfHk"], [".of-opt-prc","optOfPrc"]
  ];
  clsMap.forEach(([sel, key]) => { document.querySelectorAll(sel).forEach(el => { if(dict[key]) el.textContent = dict[key]; }); });
  document.querySelectorAll(".of-ph-base").forEach(el => { el.placeholder = dict.phOfBase; });
  document.querySelectorAll(".of-ph-opt").forEach(el => { el.placeholder = dict.phOfOpt; });

  translateDefaultOfferNames();
  // Large font button label
  const lfOn = document.body.classList.contains("large-font");
  document.getElementById("btnLargeFont").textContent = lfOn ? dict.btnLargeFontOn : dict.btnLargeFontOff;

  // Privacy lifecycle HTML & Public Knowledge full body
  const plBox = document.getElementById("privLifecycleBox");
  if(plBox && dict.privLifecycleHtml) plBox.textContent = dict.privLifecycleHtml;
  renderPublicKnowledgeBody();
  drawGuidePage();

  // Re-render ALL dynamic data-driven views cleanly from raw stored objects!
  syncAllViewsForDossier(ensureLocalDossier(activeDossierId));
  if(!silent) showToastKey("lang_switched");
}

function toggleLargeFont(){
  document.body.classList.toggle("large-font");
  const on = document.body.classList.contains("large-font");
  const btn = document.getElementById("btnLargeFont");
  btn.classList.toggle("on", on);
  btn.setAttribute("aria-pressed",String(on));
  btn.textContent = on ? I18N[currentLang].btnLargeFontOn : I18N[currentLang].btnLargeFontOff;
  refreshSidebar();
}

function switchTab(name){
  if(name!==document.querySelector(".view.show")?.id.slice(5))byId("taskDesk").close();
  if(name!=="privacy")personalAI.leave();
  stopVoice();
  const prior=document.querySelector('.view.show')?.id.slice(5);
  const fromDrawer=drawerShown();setDrawer(false);
  if(name==='knowledge'){loadGuidePage();loadNews();loadCommunity()}
  if(name==='paycheck'){byId('payRecords').open=false;paintSigning(activePractice())}
  ["advisor","paycheck","tools","knowledge","privacy"].forEach(t => {
    document.getElementById("view-"+t).classList.toggle("show", t===name);
    if(t==="privacy")return;
    document.getElementById("tab-"+t).classList.toggle("active", t===name);
    byId("tab-"+t).setAttribute("aria-current",String(t===name));
  });
  syncHeaderWithDossier();
  if(!byId("guidePanel").hidden) guideContext();
  window.scrollTo(0,0);
  if(!fromDrawer)animateTab(prior,name);
  stageOpen(name==='tools'&&byId('coachSwitch').classList.contains('selected'));
  dock();
}

function quickStartFocus(focus){
  switchTab("advisor");
  document.getElementById("taskFocusSel").value = focus;
  const inp = document.getElementById("chatInput");
  if(focus === "contract"){
    inp.placeholder = currentLang==="en"
      ? "Paste contract clauses (short excerpts supported) or click 📎 to upload .txt/.docx/.pdf..."
      : L("直接粘贴合同条款（支持短句节选），或点击 📎 上传 .txt/.docx/.pdf 文件...");
  } else if(focus === "departure"){
    inp.placeholder = I18N[currentLang].chatPh;
  }
  inp.focus();
}

/* ==================== CHAT & UNIFIED FILE UPLOAD (PASSES ui_lang ON ALL CALLS!) ==================== */
function onWorkerFileSelect(ev){
  attachCaseFile(ev.target.files);
  ev.target.value = "";
}
function clearPendingFile(){
  pendingFile = null;
  if(imageRead){imageRead.controller.abort();imageRead=null}
  paintAttachment();
}

function renderSystemMsgText(m){
  if(m.sysType === "network_error"){
    return currentLang==="en" ? "⚠️ Network or local service request failed. Please try again." : L("⚠️ 网络或服务调用失败，请稍后重试。");
  }
  return m.rawText || "";
}

function formatRichText(raw){
  return esc(raw).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/\n/g, "<br>");
}

function renderChatFeed(d){
  const feed = document.getElementById("chatFeed");
  if(!d.messages.length){
    feed.replaceChildren();
    return;
  }
  feed.innerHTML = d.messages.map((m,i) => {
    if(m.savedText) return '<div class="msg '+(m.role==="user"?"msg-u":"msg-a")+'">'+formatRichText(m.savedText)+'</div>';
    if(m.role === "user"){
      // STRICT RULE: NEVER translate user's own original words or original filenames!
      const prefix = m.fileName ? `[📎 ${m.fileName}] ` : "";
      return `<div class="msg msg-u">${formatRichText(prefix + translatedInput(m))}</div>`;
    }
    if(m.stale)return "";
    const latest=m===d.messages.at(-1);
    const rights=m.agent?bayAgent.rights(m.agent,d.messages[i-1],d.messages[i-2],latest):"";
    const agent=m.agent?bayAgent.render(m.agent,latest):"";
    if(m.agent&&!m.responseData)return '<div class="msg msg-a bayMessage">'+rights+agent+'</div>';
    let bodyText = "";
    let origDetails = "";
    if(m.isSystemMsg){
      bodyText = renderSystemMsgText(m);
    } else if(currentLang === "en"){
      bodyText = m.responseData ? enBuildAssistantReply(m.responseData) : (m.rawText || "");
      // Never hide original Chinese backend text if we synthesized an English summary!
      if(m.rawText && !isMostlyEnglish(m.rawText) && bodyText !== m.rawText){
        origDetails = `<details class="formula-det"><summary>View the original reply in Chinese</summary><div style="margin-top:4px">${formatRichText(m.rawText)}</div></details>`;
      }
    } else {
      bodyText = currentLang==="zh-HK" ? hkReply(m.responseData,m.rawText) : (m.rawText||"");
    }

    if(!rights&&m.agent?.opening?.language===currentLang&&m.agent.opening.text){
      const detail=currentLang==="en"?"Review details and calculations":L("查看事实、测算与待核实项");
      return '<div class="msg msg-a">'+formatRichText(m.agent.opening.text)+'<details class="formula-det"><summary>'+detail+'</summary>'+formatRichText(bodyText.split(/\n+/).filter(line=>!/^🎯/.test(line)).join('\n\n'))+origDetails+'</details>'+planHtml(m.responseData)+agent+'</div>';
    }
    const seenQs = new Set();
    const qs = (m.rawQuestions || []).filter(q=>!m.responseData?.caseNotes||!bodyText.includes(currentLang==="en"?enTranslateQuestion(q,null):L(q)));
    let qHtml = "";
    if(qs.length){
      qHtml = `<div class="demo-row">` + qs.map(q => {
        const dispQ = currentLang === "en" ? enTranslateQuestion(q, null) : L(q);
        if(seenQs.has(dispQ)) return "";
        seenQs.add(dispQ);
        return `<button class="qchip" onclick="prefillQuestion(this.textContent.slice(2).trim())">💬 ${esc(dispQ)}</button>`;
      }).join("") + `</div>`;
    }
    if(rights){
      const lead=m.agent.opening?.language===currentLang?m.agent.opening.text:"";
      const details=lead&&lead!==bodyText&&lead!==m.agent.rights_check.summary?formatRichText(lead)+'<br>':'';
      const label=tr('完整答复、测算与跟进建议','完整答覆、估算及跟進建議','Full reply, calculations and follow-up');
      const original=details+formatRichText(bodyText)+origDetails+planHtml(m.responseData);
      return '<div class="msg msg-a bayMessage">'+rights+(original?'<details class="rcOriginal"><summary>'+label+'</summary>'+original+'</details>':'')+qHtml+agent+'</div>';
    }
    return `<div class="msg msg-a">${formatRichText(bodyText)}${origDetails}${planHtml(m.responseData)}${qHtml}${agent}</div>`;
  }).join("");
  const last=feed.lastElementChild;
  feed.scrollTop=last?Math.max(0,last.offsetTop-4):0;
}

function prefillQuestion(q){
  const inp = document.getElementById("chatInput");
  inp.focus();
  inp.placeholder = (currentLang==="en" ? "Reply directly: " : L("直接回答：")) + q;
}

async function sendWorkerConsult(opts){
  const o = opts || {};
  const d = ensureLocalDossier(activeDossierId);
  const inp = document.getElementById("chatInput");
  if(d.busy||imageRead) return;
  if(listening&&!o.message&&!o.use_sample){
    if(listening.phase==='listening')listening.mic.stop();
    return;
  }
  stopVoice();
  const msg = (o.message != null ? o.message : inp.value).trim();
  if(/sk-[a-z0-9_-]{12,}/i.test(msg)){
    showToast(tr("请从消息中移除密钥，使用「连接模型」填写。","請從訊息移除密鑰，使用「連接模型」填寫。","Remove the key from your message and use Connect model."));return;
  }
  if(!opts&&!pendingFile&&taskDesk.route(msg))return;
  const focus = o.task_focus || document.getElementById("taskFocusSel").value;
  if(!navigator.onLine){
    showToast(tr("暂时离线，草稿还在。","暫時離線，草稿仍然保留。","Offline. Your draft is still here."));return;
  }
  const route=!o.message&&!o.use_sample?consultRoute(msg,focus):'consult';
  if(route==='image'){await readConsultImage();return}
  const reviewed=imageDrafts.get(pendingFile);
  if(reviewed&&!reviewed.text.trim()){byId('imageDraft').focus();return}
  if(!msg && !pendingFile){
    showToastKey("need_input");
    return;
  }
  const defaultUploadMsg = currentLang==="en" ? "Please review this uploaded document." : L("请帮我核查这份上传的材料");
  const epoch=d.agentEpoch;
  const agent=o.use_sample||d.isSampleDemo?null:bayAgent.context(d,o.agent);
  const fileAtSend=pendingFile&&!o.confirmed_overrides&&!o.agent?pendingFile:null;
  if(!o.silentUserMsg){
    d.messages.push({role:"user", autoAction:o.autoAction||(!msg&&pendingFile?"attach":null), rawText: msg || defaultUploadMsg, fileName: pendingFile ? pendingFile.name : null});
  }
  if(o.message == null) inp.value = "";
  renderChatFeed(d);

  const accept=agent?{Accept:"application/x-ndjson"}:{};
  const ctrl=new AbortController();
  const deadline=setTimeout(()=>ctrl.abort(),115000);
  d.busy=true;refreshExperience(d);
  let data = null;
  try {
    if(fileAtSend){
      const fd = new FormData();
      fd.append("dossier_id", activeDossierId);
      fd.append("message", msg || defaultUploadMsg);
      fd.append("jurisdiction", d.jurisdiction || "UNSET");
      if(d.jurisdiction === "PRC" && d.city) fd.append("city", d.city);
      fd.append("task_focus", focus);
      fd.append("save_to_archive", d.saveConsent ? "true" : "false");
      fd.append("ui_lang", currentLang);
      addChoices(fd,d);
      if(agent){fd.append("agent_context",JSON.stringify(agent));fd.append("source_mode",connections.mode())}
      if(reviewed)fd.append("file",new Blob([reviewed.text],{type:"text/plain"}),"screenshot.txt");
      else fd.append("file", pendingFile);
      clearPendingFile();
      const r = await workerFetch("/api/v3/worker/consult-with-file", {method:"POST", headers:accept,signal:ctrl.signal,body: fd});
      if(!r.ok)throw Error("request");
      data = await bayAgent.consume(r,d,epoch);
    } else {
      const payload = {
        dossier_id: activeDossierId,
        message: msg || (currentLang==="en" ? "Continue check" : "继续核查"),
        jurisdiction: o.jurisdiction || d.jurisdiction || "UNSET",
        city: (o.jurisdiction || d.jurisdiction) === "PRC" ? (o.city || d.city || "深圳") : null,
        task_focus: focus,
        confirmed_overrides: o.confirmed_overrides || {},
        withdraw_confirmations: o.withdraw_confirmations || [],
        use_sample: Boolean(o.use_sample),
        resume_pending: Boolean(o.resume_pending),
        save_to_archive: Boolean(d.saveConsent),
        ...choices(d),agent,source_mode:connections.mode(),
        ui_lang: currentLang
      };
      if(o.file_name && o.file_text){
        payload.file_name = o.file_name;
        payload.file_text = o.file_text;
      }
      const r = await workerFetch("/api/v3/worker/consult", {
        method:"POST", headers:{"Content-Type":"application/json",...accept},signal:ctrl.signal,
        body: JSON.stringify(payload)
      });
      if(!r.ok)throw Error("request");
      data = await bayAgent.consume(r,d,epoch);
    }
  } catch(err){
    ctrl.abort();
    d.busy=false;
    if(epoch!==d.agentEpoch||localDossiers[d.dossier_id]!==d){syncAllViewsForDossier(d);return}
    if(caseIsActive(d)){
      if(!inp.value&&o.message==null)inp.value=msg;
      if(!pendingFile&&fileAtSend)pendingFile=fileAtSend;
    }else if(d.draft){
      if(!d.draft.fields.chatInput&&o.message==null)d.draft.fields.chatInput=msg;
      if(!d.draft.pendingFile&&fileAtSend)d.draft.pendingFile=fileAtSend;
    }
    if(o.agent&&o.agent!==d.mission){
      // A failed request must not persist the one-use previous contract.
      const {prior_contract,...retriable}=o.agent;
      d.mission=retriable;
      bayAgent.expireDrill(d);
      for(const m of d.messages)if(m.agent?.kind==="sign")m.stale=true;
    }
    d.messages.push({role:"assistant", isSystemMsg:true, sysType:"network_error"});
    storeText(d);
    syncAllViewsForDossier(d);
    return;
  }finally{
    clearTimeout(deadline);
    delete d.progress;
  }

  d.busy=false;
  if(localDossiers[d.dossier_id]!==d || (data.dossier_id && data.dossier_id!==d.dossier_id)) return;
  if(epoch!==d.agentEpoch){syncAllViewsForDossier(d);return}
  const report=data.agent_report;
  if(report){
    bayAgent.compareTurns(d,report);
    d.mission=report.state;
    if(report.kind==="sign")for(const m of d.messages)if(m.agent?.kind==="sign")m.stale=true;
    d.lastToolCount=report.events.filter(e=>e.by!=="guard"&&!["ask","finish"].includes(e.tool)).length;
    if(d.lastToolCount)bayAgent.remember(d);
    if(report.career){
      d[report.kind==="resume"?"jobResume":"jobOffer"]={...report.career,lang:currentLang};
    }
    delete d.vacant;
    if(!data.assistant_reply){
      if(!d.title&&d.titleKey==="default")d.title=msg.slice(0,24)||fileAtSend?.name;
      d.messages.push({role:"assistant",agent:report,rawText:report.conversation?.text||report.draft||report.practice?.speech||""});
      d.cards=[];d.lastMeta=null;d.canExportFormal=false;
      storeText(d);syncAllViewsForDossier(d);return;
    }
    if(report.case_summary){
      data.caseNotes=report.case_summary;
      if(data.assistant_reply===report.case_summary)data.caseRecap=report.case_summary;
    }
    delete data.agent_report;
  }
  if(data.jurisdiction && data.jurisdiction !== "UNSET"){
    d.jurisdiction = data.jurisdiction;
    d.city = data.city || (data.jurisdiction==="PRC" ? (d.city || "深圳") : null);
  }
  if(data.policy_version) d.policy_version = data.policy_version;
  if(data.dossier_version) d.dossierVersion = data.dossier_version;
  d.isSampleDemo = Boolean(data.is_sample_demo || d.isSampleDemo);
  if(!d.title && d.titleKey === "default" && msg) d.title = msg.slice(0, 22) + (msg.length>22 ? "…" : "");
  d.cards = data.cards || [];
  d.lastMeta = data;
  d.canExportFormal = Boolean(data.can_export_formal_report);
  d.messages.push({
    role: "assistant",
    rawText: data.assistant_reply || "已完成核查。",
    agent:report,
    rawQuestions: data.prioritized_questions || [],
    responseData: data
  });
  getFollowUp(d,data,false);
  storeText(d);
  syncAllViewsForDossier(d);
}

/* Isolated demo dossiers (never pollutes user's real dossier) */
async function runDemoCase(kind){
  const demoId = "demo_" + kind + "_" + freshCaseId();
  if(kind === "sz_dep"){
    const d = createNewDossier(demoId, "demo_sz_dep");
    d.isSampleDemo = true;
    await syncDossierRegionToServer("PRC", "深圳", true);
    if(!caseIsActive(d)) return;
    const msg = currentLang==="en"
      ? "I've worked in Shenzhen for three years. My monthly salary is CNY 10000. My employer offered me CNY 30000 to leave. Should I accept?"
      : (currentLang==="zh-HK"
        ? "我在深圳工作三年，月薪一萬，公司提出給三萬讓我離職，應該接受嗎？"
        : "我在深圳工作三年，月薪一万，公司提出给三万让我离职，应该接受吗？");
    await sendWorkerConsult({message: msg, jurisdiction: "PRC", city: "深圳", task_focus: "departure", use_sample: true});
  } else if(kind === "hk_468"){
    const d = createNewDossier(demoId, "demo_hk_468");
    d.isSampleDemo = true;
    await syncDossierRegionToServer("HK", null, true);
    if(!caseIsActive(d)) return;
    const msg = currentLang==="en" ? "I started on 1 March 2026 in Hong Kong. My first four complete weeks with the same employer, including qualifying absences, were 14/18/20/18 or 18/18/20/14 hours. Do both meet the 468 test?" : currentLang==="zh-HK"
      ? "香港同一僱主新入職首四個完整週，已計應計缺勤，2026-03-01起算，紀錄A工時 14/18/20/18，紀錄B工時 18/18/20/14，都滿足468連續性合約嗎？"
      : "香港同一雇主新入职首四个完整周，已计应计缺勤，2026-03-01起算，记录A工时 14/18/20/18，记录B工时 18/18/20/14，都满足468连续性合约吗？";
    await sendWorkerConsult({message: msg, jurisdiction: "HK", task_focus: "departure", use_sample: true});
  } else if(kind === "contract_prc"){
    const d = createNewDossier(demoId, "demo_con_prc");
    d.isSampleDemo = true;
    await syncDossierRegionToServer("PRC", "深圳", true);
    if(!caseIsActive(d)) return;
    const msg = currentLang==="en"
      ? "Please run a pre-sign contract check on this demo employment contract and tell me what to ask HR."
      : L("请帮我体检这份签约前示例雇佣合同的隐患条款，并告诉我该怎么问 HR。");
    await sendWorkerConsult({message: msg, jurisdiction: "PRC", city: "深圳", task_focus: "contract", use_sample: true});
  } else if(kind === "conflict_demo"){
    const d = createNewDossier(demoId, "demo_conflict");
    d.isSampleDemo = true;
    await syncDossierRegionToServer("HK", null, true);
    if(!caseIsActive(d)) return;
    await sendWorkerConsult({
      message: currentLang==="en" ? "I started in Hong Kong on 1 May 2022. I was made redundant on 1 August 2026. My monthly salary was HKD 22,000. Please check my final pay." : currentLang==="zh-HK"
        ? "我在香港於2022-05-01入職，2026-08-01因裁員離職，我記得月薪是 HKD 22,000，幫我核查離職權益。"
        : "我在香港于2022-05-01入职，2026-08-01因裁员离职，我记得月薪是 HKD 22,000，帮我核查离职权益。",
      jurisdiction: "HK", task_focus: "departure", use_sample: true,
      file_name: "demo_payslip_conflict.txt",
      file_text: "【示例工资单】受雇员工月薪实发/应发记录：月薪 HKD 26,000（含固定津贴），入职日期 2022-05-01。"
    });
  }
}

/* ==================== STRUCTURED CARD RENDERERS (FULL EN / ZH-HK / ZH-CN) ==================== */
function badgeForStatus(st){
  const lbl = statusLabelI18n(st);
  if(st === "已核实") return `<span class="pill p-teal">✓ ${esc(lbl)}</span>`;
  if(st === "条件性估算") return `<span class="pill p-blue">≈ ${esc(lbl)}</span>`;
  if(st === "待专业复核") return `<span class="pill p-purple">⚖️ ${esc(lbl)}</span>`;
  return `<span class="pill p-amber">? ${esc(lbl)}</span>`;
}

function renderCards(d){
  const mount = document.getElementById("cardsMount");
  const stPill = document.getElementById("overallStatusPill");
  const foot = document.getElementById("auditFoot");
  if(!d.cards || !d.cards.length){
    stPill.textContent = currentLang==="en" ? "Ready" : L("等待提问");
    foot.innerHTML = "";
    mount.innerHTML = defaultEmptyCardsHtml();
    return;
  }
  const meta = d.lastMeta || {};
  stPill.textContent = statusLabelI18n(meta.verification_status || "待补资料");
  if(currentLang === "en"){
    foot.innerHTML = `<span>Mode: ${esc(meta.reasoning_mode && meta.reasoning_mode!=="deterministic_rule_mode" ? meta.reasoning_mode : (currentLang==="en"?"Rules-based check":currentLang==="zh-HK"?"按規則核對":"deterministic_rule_mode"))}</span>`
      + `<span>Ver: v${d.dossierVersion || 1}</span>`
      + `<span>PII Masked: ${meta.pii_redacted_count || 0}</span>`
      + `<span>Latency: ${meta.latency_ms || 0} ms</span>`;
  } else {
    foot.innerHTML = `<span>${esc(L("模式"))}: ${esc(meta.reasoning_mode && meta.reasoning_mode!=="deterministic_rule_mode" ? meta.reasoning_mode : (currentLang==="en"?"Rules-based check":currentLang==="zh-HK"?"按規則核對":"deterministic_rule_mode"))}</span>`
      + `<span>${esc(L("版本"))}: v${d.dossierVersion || 1}</span>`
      + `<span>${esc(L("脱敏"))}: ${meta.pii_redacted_count || 0}</span>`
      + `<span>${esc(L("耗时"))}: ${meta.latency_ms || 0} ms</span>`;
  }

  mount.innerHTML = d.cards.map(c => {
    if(c.card_type === "departure_rights") return renderDepartureCard(c.title, c.data);
    if(c.card_type === "fact_change_diff") return renderFactDiffCard(c.title, c.data);
    if(c.card_type === "contract_check") return renderContractCard(c.title, c.data);
    if(c.card_type === "paycheck_check") return renderPaycheckCard(c.title, c.data);
    if(c.card_type === "pending_conflicts") return renderConflictCard(c.title, c.data);
    if(c.card_type === "entity_conflict") return renderEntityConflictCard(c.title, c.data);
    if(c.card_type === "region_mismatch") return renderRegionMismatchCard(c.title, c.data);
    if(c.card_type === "extraction_warning") return renderExtractionWarnCard(c.title, c.data);
    return `<div class="rcard"><h3>${esc(L(c.title))}</h3><pre style="font-size:12px;white-space:pre-wrap">${esc(JSON.stringify(c.data,null,2))}</pre></div>`;
  }).join("");
}

function renderDepartureCard(title, dep){
  const isEn = currentLang === "en";
  const cardTitle = isEn ? "🛡️ Your case" : (currentLang==="zh-HK"?"🛡️ 個案資料":L(title));
  let html = `<div class="rcard"><h3><span>${esc(cardTitle)}</span> ${badgeForStatus(dep.overall_status)}</h3>`;
  if(dep.is_sample_demo){
    html += `<div style="margin-bottom:7px"><span class="pill p-amber pill-wrap">🧪 ${esc(isEn ? "Built-in demo data (for preview only — not a real personal determination)" : L("包含内置示例演示数据（非本人真实正式测算）"))}</span></div>`;
  }

  // Provenance summary bar in EN/HK/CN so user clearly sees what came from statement vs file vs confirmation!
  const facts = dep.facts_with_provenance || {};
  const showKeys = ["monthly_wage","avg_wage_12m","company_offer_amount","tenure_years","hire_date","termination_date","dismissal_nature"];
  const provChips = showKeys.filter(k => facts[k] && facts[k].value != null).map(k => {
    const val = renderValue(k,facts[k].value,dep.currency);
    const src = sourceLabelI18n(facts[k].source);
    return `<span class="pill p-gray pill-wrap"><strong>${esc(humanField(k))}:</strong> ${esc(isEn ? val : L(val))} <em>(${esc(src)})</em></span>`;
  });
  if(provChips.length){
    html += `<div style="display:flex;gap:5px;flex-wrap:wrap;margin-bottom:7px">${provChips.join("")}</div>`;
  }

  const whatNow = isEn ? enWhatWeCanJudge(dep) : (currentLang==="zh-HK" && dep.offer_assessment && dep.total_estimated_or_verified!=null ? "按目前資料估算為 "+enFmtMoney(dep.currency,dep.total_estimated_or_verified)+"，最終金額尚待核實。" : L(dep.what_we_can_judge_now || ""));
  const highMiss = isEn ? enHighestMissing(dep) : (currentLang==="zh-HK" && dep.offer_assessment ? "請先核對書面通知、離職原因及過去 12 個月的平均工資。" : L(dep.highest_value_missing_item || ""));
  if(whatNow){
    html += `<div class="item-box" style="background:#f8fafc;margin-top:0;margin-bottom:8px;font-size:12px"><div><strong>📌 ${esc(isEn ? "Current position" : (currentLang==="zh-HK"?"初步結果":L("当前能判断什么")))}：</strong>${esc(whatNow)}</div>`
      + (highMiss ? `<div style="margin-top:3px;color:var(--teal)"><strong>🎯 ${esc(isEn ? "Check first" : (currentLang==="zh-HK"?"先核實":L("最值得先补的一项")))}：</strong>${esc(highMiss)}</div>` : "")
      + `</div>`;
  }

  const offerText = isEn ? enSummarizeOfferAssessment(dep) : (currentLang==="zh-HK" ? workerOffer(dep,true) : L(dep.offer_assessment || ""));
  if(offerText){
    html += `<div class="rcard rcard-warn" style="margin-bottom:9px;font-size:12.5px"><strong>🎯 ${esc(isEn ? "Conditional comparison" : (currentLang==="zh-HK"?"比較離職方案":L("离职报价对照说明")))}：</strong>${esc(offerText)}</div>`;
  }

  if(dep.line_items && dep.line_items.length){
    html += `<div class="tbl-wrap"><table><thead><tr><th>${esc(isEn ? "Statutory Item" : L("核查分项"))}</th><th>${esc(isEn ? "Amount" : L("金额"))} (${esc(dep.currency)})</th><th>${esc(isEn ? "Status" : L("状态"))}</th><th>${esc(isEn ? "Formula, Basis & Conditions" : L("公式、前提与依据"))}</th></tr></thead><tbody>`;
    dep.line_items.forEach(it => {
      const itName = isEn ? enLineItemTitle(it) : L(it.name);
      const itNote = isEn ? enLineItemNote(it) : L(it.notes || "");
      const origStat = (isEn && it.statute_basis && !isMostlyEnglish(it.statute_basis))
        ? `<div style="font-size:11px;color:var(--soft);margin-top:3px"><span class="orig-tag">Original statute</span>${esc(it.statute_basis)}</div>`
        : `<div style="font-size:11px;color:var(--soft)">${esc(L(it.statute_basis || ""))}</div>`;
      html += `<tr><td><strong>${esc(itName)}</strong></td><td style="white-space:nowrap;font-weight:800">${esc(it.currency)} ${Number(it.amount).toLocaleString()}</td><td>${badgeForStatus(it.verification_status)}</td><td><details class="formula-det"><summary>${esc(isEn ? "Formula, legal basis & conditions" : L("展开公式、法条与前提"))}</summary><div style="margin-top:4px">${esc(isEn ? enFormula(it.formula) : L(it.formula))}</div>${origStat}<div style="font-size:11px;color:var(--muted);margin-top:2px">${esc(itNote)}</div></details></td></tr>`;
    });
    html += `</tbody></table></div>`;
  }

  if(dep.continuous_contract_comparisons && dep.continuous_contract_comparisons.length >= 2){
    const totals = dep.continuous_contract_comparisons.map(c => Number(c.total_hours || 0));
    const sameTot = totals.every(x => x === totals[0]);
    const dynHead = isEn
      ? (sameTot ? `Hong Kong '468' Week-by-Week Comparison (All total ${totals[0]}h)` : `Hong Kong '468' Week-by-Week Comparison (Totals: ${totals.join(" / ")}h)`)
      : L(sameTot ? `香港「468」逐周对比明细（各组合计均为 ${totals[0]} 小时）` : `香港「468」逐周对比明细（合计分别为 ${totals.join(" / ")} 小时）`);
    html += `<div class="item-box"><strong>⏱️ ${esc(dynHead)}</strong><div class="tbl-wrap"><table><thead><tr><th>${esc(isEn ? "Record" : L("记录"))}</th><th>${esc(isEn ? "Wk 1" : L("第 1 周"))}</th><th>${esc(isEn ? "Wk 2" : L("第 2 周"))}</th><th>${esc(isEn ? "Wk 3" : L("第 3 周"))}</th><th>${esc(isEn ? "Wk 4" : L("第 4 周"))}</th><th>${esc(isEn ? "Verdict" : L("整体判定"))}</th></tr></thead><tbody>`;
    dep.continuous_contract_comparisons.forEach((comp, idx) => {
      const r = comp.result || {};
      const ws = r.week_by_week || [];
      const cell = (i) => {
        const w = ws[i];
        if(!w) return "—";
        const rstr = String(w.result || "");
        const tag = isEn
          ? (rstr === "PASS_17H" ? "✅ ≥17h" : (rstr === "PASS_ROLLING_68H" ? "✅ 4w≥68h" : (rstr.startsWith("FAIL") ? "❌ Fail" : "❓ Need 3w")))
          : (rstr === "PASS_17H" ? "✅≥17h" : (rstr === "PASS_ROLLING_68H" ? (currentLang==="zh-HK"?"✅四星期達標":"✅借68h") : (rstr.startsWith("FAIL") ? L("❌未达") : L("❓待补"))));
        return `${w.hours}h ${tag}`;
      };
      const rLbl = isEn ? `Record ${String.fromCharCode(65+idx)} (${(comp.weekly_hours||[]).join("/")}, ${comp.total_hours}h)` : L(comp.label);
      const verd = isEn
        ? (r.is_continuous===true ? "✅ Continuous (468)" : (r.is_continuous===false ? "❌ Not Continuous" : "❓ Need prior 3w"))
        : (r.is_continuous===true ? L("✅ 连续性合约") : (r.is_continuous===false ? L("❌ 未达连续性") : L("❓ 待补前3周")));
      html += `<tr><td><strong>${esc(rLbl)}</strong></td><td>${cell(0)}</td><td>${cell(1)}</td><td>${cell(2)}</td><td>${cell(3)}</td><td>${verd}</td></tr>`;
    });
    html += `</tbody></table></div></div>`;
  } else if(dep.continuous_contract_check){
    const cc = dep.continuous_contract_check;
    const det = isEn ? enDescribe468Result(cc) : L(cc.detail + " " + (cc.benefit_eligibility_note || ""));
    html += `<div class="item-box"><strong>⏱️ ${esc(isEn ? "Hong Kong '468' Continuous Contract Check" : L("香港「468」逐周连续性核对"))} (${esc(cc.rule_applied)})</strong><div style="font-size:12.5px;margin-top:4px">${esc(det)}</div></div>`;
  }

  if(dep.excluded_items && dep.excluded_items.length){
    html += `<div class="item-box" style="background:#fffbeb;border-color:#fcd34d"><strong>🚫 ${esc(isEn ? "Mutually Exclusive & Excluded Items (Never Double-Counted)" : L("互斥与不适用项（绝不重复累加）"))}</strong>`;
    dep.excluded_items.forEach(ex => {
      if(isEn){
        const rawIt = String(ex.item || "");
        let enIt = rawIt, enReas = ex.reason || "";
        if(rawIt.includes("2N") && rawIt.includes("N")) {
          enIt = "Statutory Severance (N) vs. Unlawful Termination (2N) — Mutually Exclusive";
          enReas = "Under PRC Labor Contract Law Art. 87, N and 2N are mutually exclusive and NEVER added together.";
        } else if(rawIt.includes("遣散费") && rawIt.includes("长期服务金")) {
          enIt = "Hong Kong Severance Payment (SP) vs. Long Service Payment (LSP) — Mutually Exclusive";
          enReas = "Under HK Cap. 57, SP and LSP cannot both be claimed for the same service period.";
        } else if(rawIt.includes("主动辞职")) {
          enIt = "Severance / SP / LSP / Employer Notice Pay — Not Applicable to Voluntary Resignation";
          enReas = "Voluntary resignation does not normally entitle an employee to statutory severance/SP/LSP or employer payment in lieu of notice.";
        } else if(rawIt.includes("假设")) {
          enIt = "Hypothetical Scenario — Excluded from Payable Totals";
          enReas = "No actual separation has occurred yet; statutory dimensions are listed for preparation only.";
        } else if(rawIt.includes("撤销原辞退")) {
          enIt = "Prior Dismissal Retracted — Separation Totals Cleared";
          enReas = "You corrected that the company did not dismiss you; earlier 2N estimates have been invalidated.";
        } else if(rawIt.includes("倒置")) {
          enIt = "Inverted Dates — Calculation Paused";
          enReas = "Hire date is later than last working day; verify exact dates before calculating tenure.";
        }
        html += `<div style="font-size:12px;margin-top:4px">• <strong>${esc(enIt)}</strong>: ${esc(enReas)}</div>`;
      } else {
        html += `<div style="font-size:12px;margin-top:4px">• <strong>${esc(L(ex.item))}</strong>：${esc(L(ex.reason))}</div>`;
      }
    });
    html += `</div>`;
  }

  if(dep.proactive_discoveries && dep.proactive_discoveries.length){
    html += `<div style="margin-top:9px"><strong>🔎 ${esc(isEn ? "Other points to check" : (currentLang==="zh-HK"?"其他須核實的事項":L("主动发现「你可能没想到、但会改变结果」的核查项")))}</strong>`;
    dep.proactive_discoveries.forEach(p => {
      const pd = isEn ? enDiscoveryBlock(p, dep) : {title: L(p.title), detail: L(p.detail), next: L(p.next_step)};
      const shortHours = currentLang==="zh-HK" && p.key==="hk_468_compare";
      if(shortHours){
        pd.title="工時分佈如何影響結果";
        pd.detail=dep.facts_with_provenance?.is_new_employment_468?.value
          ? "入職首三星期須逐星期核對。第四星期如工時不足，可再核對連續四星期的總時數。各項福利另有受僱期要求。"
          : "請按每星期的工時及所需的較早紀錄逐項核對。各項福利另有受僱期要求。";
      }
      const origNote = shortHours ? '<details class="formula-det"><summary>查看各星期的詳細說明</summary>'+esc(L(p.detail))+'</details>' : (isEn && p.detail && !isMostlyEnglish(p.detail))
        ? `<details class="formula-det"><summary>View the original explanation in Chinese</summary><div style="margin-top:3px">${esc(p.detail)}</div></details>` : "";
      html += `<div class="item-box"><div style="display:flex;justify-content:space-between;gap:6px;flex-wrap:wrap"><strong>${esc(pd.title)}</strong>${badgeForStatus(p.status)}</div><div style="font-size:12px;margin-top:4px;color:var(--muted)">${esc(pd.detail)}</div><div style="font-size:11.8px;margin-top:4px;color:var(--teal)">👉 ${esc(isEn ? "Next step" : L("下一步"))}：${esc(pd.next)}</div>${origNote}</div>`;
    });
    html += `</div>`;
  }

  const dNat = facts.dismissal_nature && facts.dismissal_nature.value;
  const hoursOnly=dep.continuous_contract_check && !dep.line_items?.length && !dep.excluded_items?.length;
  if(!hoursOnly && (!dNat || dNat === "mutual_agreement_proposed" || dNat === "unverified_hypothetical")){
    const qBtns = isEn ? [
      ["🤝 Still negotiating", "We are negotiating a mutual separation. I have not signed an agreement."],
      ["📄 Received a redundancy notice", "I received a redundancy notice."],
      ["📄 Other dismissal notice", "I received a dismissal notice. The reason still needs to be checked."],
      ["🙅 Still employed", "I have not been dismissed. I still work there."],
      ["❓ Not sure yet", "I am unsure of the reason for leaving. What records should I gather?"]
    ] : (currentLang === "zh-HK" ? [
      ["🤝 協商中（未簽協議）", "目前只是公司跟我商量離職，還沒簽協議。"],
      ["📄 收到裁員通知", "僱主已向我發出裁員通知。"],
      ["📄 其他解僱通知", "我已收到解僱通知，原因尚待核實。"],
      ["🙅 沒有辭退（仍在職）", "我更正一下，公司沒有辭退我，目前仍在職。"],
      ["❓ 暫不確定", "解除性質和是否合法我目前還不確定，請先幫我列出核查證據清單。"]
    ] : [
      ["🤝 协商中（未签协议）", "目前只是公司跟我商量离职，还没签协议。"],
      ["📄 已收到裁员通知", "公司已向我发出裁员通知。"],
      ["📄 其他解除通知", "我已收到解除通知，具体原因待核实。"],
      ["🙅 没有辞退（仍在职）", "我更正一下，公司没有辞退我，目前仍在职。"],
      ["❓ 暂不确定", "解除性质和是否合法我目前还不确定，请先帮我列出核查证据清单。"]
    ]);
    html += `<div class="item-box" style="background:#f8fafc"><strong>⚡ ${esc(isEn ? "Clarify current separation status (1 click — no guessing)" : L("一键明确当前离职状态（避免猜算）"))}</strong>
      <div class="quick-choice-row">`
      + qBtns.map(([lbl, payloadMsg]) => `<button class="qchip" onclick="sendWorkerConsult({message:'${esc(payloadMsg).replace(/'/g,"\\'")}'})">${esc(lbl)}</button>`).join("")
      + `</div></div>`;
  }

  const confirmedKeys = Object.keys(facts).filter(k => facts[k] && facts[k].source === "confirmed_by_user");
  if(confirmedKeys.length){
    html += `<div class="item-box"><strong>✅ ${esc(isEn ? "Your Confirmed Figures (Withdrawing invalidates prior totals & reopens checks)" : L("已人工确认事实（撤回将使旧金额失效并重核冲突）"))}</strong><div style="margin-top:6px;display:flex;gap:6px;flex-wrap:wrap">`
      + confirmedKeys.map(k => {
        const wLbl = isEn ? `↩️ Withdraw ${humanField(k)} (${facts[k].value})` : `${L("↩️ 撤回")}${humanField(k)}${L("确认")} (${facts[k].value})`;
        return `<button class="btn btn-ghost btn-sm" onclick="withdrawOneConfirmation('${esc(k)}')">${esc(wLbl)}</button>`;
      }).join("")
      + `</div></div>`;
  }

  if(dep.official_aid_channels && dep.official_aid_channels.length){
    const aids = isEn
      ? (dep.jurisdiction === "HK"
        ? ["Hong Kong Labour Department — Labour Relations Division (Free mediation & enquiry hotline: 2717 1771)", "Hong Kong Labour Tribunal (Statutory adjudication if mediation fails)", "Legal Aid Department / Duty Lawyer Service Free Legal Advice Scheme"]
        : [`Local Labor Dispute Arbitration Committee (${cityLabel(dep.city || "深圳")} HRSS / online pre-filing)`, "China National Public Legal Aid Hotline: 12348 (Free labor-rights advice)", "Local Trade Union Workers' Legal Aid Center"])
      : dep.official_aid_channels.map(ch => L(ch));
    html += `<div class="item-box" style="background:var(--teal-soft);border-color:var(--teal-bd)"><strong>🏛️ ${esc(isEn ? "Free Official Legal & Mediation Aid Channels" : L("对应地区免费官方求助途径"))}</strong><ul style="margin:5px 0 0;padding-left:18px;font-size:12px">`
      + aids.map(ch => `<li>${esc(ch)}</li>`).join("") + `</ul></div>`;
  }
  html += `</div>`;
  return html;
}

function renderFactDiffCard(title, diff){
  const isEn = currentLang === "en";
  const chg = (diff.changed_judgments || []).filter(Boolean);
  const unchg = (diff.unchanged_judgments || []).filter(Boolean);
  if(isEn){
    const origLines = [
      diff.previous_judgment ? ("Original previous judgment: " + diff.previous_judgment) : "",
      ...(chg.length ? ["Changed: " + chg.join("; ")] : []),
      ...(unchg.length ? ["Unchanged: " + unchg.join("; ")] : [])
    ].filter(Boolean);
    return `<div class="rcard rcard-ok"><h3>🔄 Updated Comparison After New Evidence / Correction</h3>
      <div style="font-size:12px;margin-bottom:5px"><strong>📌 What changed:</strong> ${chg.length} item(s) updated; ${unchg.length} baseline fact(s)/pending condition(s) kept unchanged.</div>
      ${diff.newly_added_evidence && diff.newly_added_evidence.length ? `<div style="font-size:12px;margin-bottom:5px"><strong>📥 Newly added in this turn:</strong> ${esc(diff.newly_added_evidence.map(enChangeEntry).join(" | "))}</div>` : ""}
      ${diff.next_step ? `<div style="font-size:12px;color:var(--teal)"><strong>👉 Next step:</strong> ${esc(enTranslateQuestion(diff.next_step, null))}</div>` : ""}
      <details class="formula-det"><summary>View the original changes in Chinese</summary><div style="margin-top:4px">${origLines.map(x => `<div>• ${esc(x)}</div>`).join("")}</div></details>
    </div>`;
  }
  return `<div class="rcard rcard-ok"><h3>${esc(L(title))}</h3>
    ${diff.previous_judgment ? `<div style="font-size:12px;margin-bottom:5px"><strong>📌 ${esc(L("原判断"))}：</strong>${esc(L(diff.previous_judgment))}</div>` : ""}
    ${diff.newly_added_evidence && diff.newly_added_evidence.length ? `<div style="font-size:12px;margin-bottom:5px"><strong>📥 ${esc(L("本轮补入证据/事实"))}：</strong>${esc(L(diff.newly_added_evidence.join("；")))}</div>` : ""}
    ${chg.length ? `<div style="font-size:12.5px"><strong>🔄 ${esc(L("发生变化的判断"))}：</strong><ul style="margin:3px 0 7px;padding-left:18px">${chg.map(x=>`<li>${esc(L(x))}</li>`).join("")}</ul></div>` : ""}
    ${unchg.length ? `<div style="font-size:12.5px"><strong>✓ ${esc(L("未改变项与仍待核实前提"))}：</strong><ul style="margin:3px 0 6px;padding-left:18px">${unchg.map(x=>`<li>${esc(L(x))}</li>`).join("")}</ul></div>` : ""}
    ${diff.next_step ? `<div style="font-size:12px;color:var(--teal)"><strong>👉 ${esc(L("下一步"))}：</strong>${esc(L(diff.next_step))}</div>` : ""}
  </div>`;
}

function renderContractCard(title, cc){
  const isEn = currentLang === "en";
  const cTitle = isEn ? "📄 Contract review · "+displayContractName(cc) : (currentLang==="zh-HK"?"📄 僱傭合約核對 · "+displayContractName(cc):L(title));
  let html = `<div class="rcard"><h3><span>${esc(cTitle)}</span> ${badgeForStatus(cc.overall_status)}</h3>`;
  if(cc.is_sample_demo) html += `<div style="margin-bottom:5px"><span class="pill p-amber">🧪 ${esc(isEn ? "Built-in demo contract" : L("内置示例合同"))}</span></div>`;
  if(cc.excerpt_note) html += `<div style="margin-bottom:6px;font-size:12px;color:var(--amber)">ℹ️ ${esc(isEn ? "Only this extract was checked. Read the whole contract before signing." : L(cc.excerpt_note))}</div>`;
  html += `<div style="font-size:12.5px;margin-bottom:8px"><strong>${esc(isEn ? (`Flagged clauses · ${(cc.findings||[]).length}    /    Professional review · ${cc.manual_review_count||0}`) : L(cc.overall_label))}</strong></div>`;
  (cc.findings || []).forEach(original => {
    const f=isEn ? contractCopy(original) : original;
    const cls = f.verification_status === "待专业复核" ? "p-purple" : (f.severity === "P0_CRITICAL" ? "p-rose" : "p-amber");
    const exTag = isEn ? "Original Clause Excerpt" : L("合同原文摘录");
    html += `<div class="item-box">
      <div style="display:flex;justify-content:space-between;gap:6px;flex-wrap:wrap">
        <strong>${esc(isEn ? (f.title + (f.severity==="P0_CRITICAL" ? " [High Risk]" : "")) : L(f.title))}</strong>
        <span class="pill ${cls}">${esc(statusLabelI18n(f.verification_status))}</span>
      </div>
      <div style="font-size:11.5px;color:var(--soft);margin-top:3px">📍 ${esc(isEn ? f.source_location : L(f.source_location))}</div>
      <details class="formula-det"><summary>${esc(isEn?"Original legal reference and explanation":L("查看条款依据"))}</summary><div>${esc(original.statute_basis)}</div>${isEn?"<div>"+esc(original.plain_explanation)+"</div>":""}</details>
      <div style="font-size:12px;background:#f8fafc;padding:6px 8px;border-radius:6px;margin-top:5px;border:1px solid #e2e8f0"><span class="orig-tag">${esc(exTag)}</span>「${esc(f.masked_excerpt)}」</div>
      <div style="font-size:12px;margin-top:5px"><strong>${esc(isEn ? "What this means" : (currentLang==="zh-HK"?"條款說明":L("大白话解释")))}：</strong>${esc(isEn ? f.plain_explanation : L(f.plain_explanation))}</div>
      <div style="font-size:11.8px;color:var(--soft);margin-top:4px"><strong>${esc(isEn ? "Check" : (currentLang==="zh-HK"?"須核對的資料":L("缺少的事实")))}：</strong>${esc(isEn ? (f.missing_facts||[]).join("; ") : L((f.missing_facts||[]).join("；")))}</div>
      <div class="hr-q"><strong>💬 ${esc(isEn ? "Ask HR" : (currentLang==="zh-HK"?"可向人事部查詢":L("可这样问 HR")))}：</strong>${esc(isEn ? f.hr_question : L(f.hr_question))}
        <button class="btn btn-ghost btn-sm" style="margin-left:6px" onclick="copyPlainText('${esc(isEn ? f.hr_question : L(f.hr_question)).replace(/'/g,"\\'")}')">📋 ${esc(isEn ? "Copy" : L("复制"))}</button>
      </div>
    </div>`;
  });
  if(cc.proactive_missing_clauses && cc.proactive_missing_clauses.length){
    html += `<div class="item-box" style="background:#fffbeb;border-color:#fcd34d"><strong>🔎 ${esc(isEn ? "Key Clauses Missing from Text (Check Before Signing)" : L("合同中未见但签约前必查的缺省项"))}</strong>`;
    cc.proactive_missing_clauses.forEach(original => {
      const mc=isEn ? missingClauseCopy(original) : original;
      html += `<div style="font-size:12px;margin-top:5px">• <strong>${esc(isEn ? mc.item : L(mc.item))}</strong>：${esc(isEn ? mc.why_it_matters : L(mc.why_it_matters))}<br><span style="color:var(--blue)">${esc(isEn ? "Ask HR" : L("问 HR"))}：${esc(isEn ? mc.hr_question : L(mc.hr_question))}</span></div>`;
    });
    html += `</div>`;
  }
  const disc = isEn ? "Personal pre-sign information check only — not formal legal representation. For non-competes, liquidated damages, or complex disputes, consult a licensed lawyer." : L(cc.disclaimer || "");
  html += `<div style="font-size:11.5px;color:var(--soft);margin-top:7px">${esc(disc)}</div></div>`;
  return html;
}

function renderPaycheckCard(title, pc){
  const isEn = currentLang === "en";
  const pTitle = isEn
    ? (`💰 Paycheck Verification · ${pc.wage_period || "Wage Period Pending"}`)
    : L(title);
  let html = `<div class="rcard"><h3><span>${esc(pTitle)}</span> ${badgeForStatus(pc.overall_status)}</h3>`;
  if(pc.is_sample_demo) html += `<div style="margin-bottom:6px"><span class="pill p-amber">🧪 ${esc(isEn ? "Built-in paycheck demo" : L("内置工资示例"))}</span></div>`;
  const comp = pc.components || {};
  const keys = Object.keys(comp).filter(k => comp[k] && comp[k].value != null);
  if(keys.length){
    html += `<div class="tbl-wrap"><table><thead><tr><th>${esc(isEn ? "Component" : L("工资项目"))}</th><th>${esc(isEn ? "Amount / Value" : L("金额 / 数值"))}</th><th>${esc(isEn ? "Source" : L("来源"))}</th></tr></thead><tbody>`;
    keys.forEach(k => {
      const it = comp[k];
      const conflictMark = it.conflict_unresolved ? (isEn ? " ⚠️ Disputed" : L(" ⚠️ 冲突待确认")) : "";
      html += `<tr><td>${esc(humanField(k))}</td><td><strong>${Number(it.value).toLocaleString()}</strong>${esc(conflictMark)}</td><td><span class="pill p-gray pill-wrap">${esc(sourceLabelI18n(it.source))}</span></td></tr>`;
    });
    html += `</tbody></table></div>`;
  }
  (pc.checks || []).forEach(c => {
    const chk = isEn ? enPaycheckCheckText(c, pc) : {title: L(c.title), detail: L(c.detail)};
    html += `<div class="item-box"><div style="display:flex;justify-content:space-between;gap:6px;flex-wrap:wrap"><strong>${esc(chk.title)}</strong>${badgeForStatus(c.status)}</div><div style="font-size:12px;margin-top:4px;color:var(--muted)">${esc(chk.detail)}</div></div>`;
  });
  if(pc.field_conflicts && pc.field_conflicts.length){
    html += `<div class="item-box" style="background:var(--rose-soft);border-color:var(--rose-bd)"><strong>⚠️ ${esc(isEn ? "Choose Which Figure to Adopt for Contested Field(s) (Formal Report Paused Until Confirmed)" : L("请明确选择同月冲突字段的最终采信值（确认前暂停正式报告）"))}</strong>`;
    pc.field_conflicts.forEach(fc => {
      const fk = fc.field_key;
      const wp = pc.wage_period || pc.selected_wage_period || "";
      const hintTxt = isEn
        ? `${humanField(fk)} has competing readings: ${sourceLabelI18n(fc.existing_source)} (${fc.existing_value}) vs. ${sourceLabelI18n(fc.uploaded_source)} (${fc.uploaded_value}). Select one explicitly below:`
        : L(fc.hint || "");
      html += `<div style="margin-top:6px;font-size:12px"><div>${esc(hintTxt)}</div><div class="quick-choice-row">`
        + `<button class="btn btn-ghost btn-sm" onclick="resolvePaycheckConflict('${esc(wp)}','${esc(fk)}',${JSON.stringify(fc.existing_value)})">✅ ${esc(isEn ? "Keep Original" : L("采信原值"))}：${esc(fc.existing_value)}</button>`
        + `<button class="btn btn-teal btn-sm" onclick="resolvePaycheckConflict('${esc(wp)}','${esc(fk)}',${JSON.stringify(fc.uploaded_value)})">📄 ${esc(isEn ? "Use New File" : L("采信新单"))}：${esc(fc.uploaded_value)}</button>`
        + `<input class="inp" id="pkCustom_${esc(fk)}" style="width:125px;padding:4px 6px;font-size:12px" placeholder="${esc(isEn ? "Other figure" : L("输入其他数"))}">`
        + `<button class="btn btn-blue btn-sm" onclick="resolvePaycheckCustom('${esc(wp)}','${esc(fk)}')">${esc(isEn ? "Confirm Other" : L("确认其他数"))}</button>`
        + `<button class="btn btn-ghost btn-sm" onclick="showToastKey('paycheck_paused')">⏸️ ${esc(isEn ? "Not Sure Yet" : L("暂不确定"))}</button>`
        + `</div></div>`;
    });
    html += `</div>`;
  }
  if(pc.month_over_month_diff){
    const m = pc.month_over_month_diff;
    const mHead = isEn
      ? (m.is_adjacent_month ? `vs. Previous Month (${m.compared_with_period} → ${m.current_period})` : `vs. Prior Recorded Month (Non-Adjacent: ${m.compared_with_period} → ${m.current_period})`)
      : L(m.comparison_label || ("对比 " + m.compared_with_period + " → " + m.current_period));
    const mSum = isEn
      ? `${mHead}: ${m.changed_items.length} changed, ${m.added_items.length} newly added, ${m.pending_verify_items.length} pending verification.`
      : L(m.summary);
    html += `<div class="item-box" style="background:var(--blue-soft);border-color:var(--blue-bd)"><strong>📈 ${esc(mHead)}</strong><div style="font-size:12px;margin-top:4px">${esc(mSum)}</div>`
      + (m.changed_items.length ? `<div style="font-size:12px;margin-top:3px">${esc(isEn ? "Changed" : L("变化"))}：${esc(isEn ? m.changed_items.join("; ") : L(m.changed_items.join("；")))}</div>` : "")
      + (m.added_items.length ? `<div style="font-size:12px;margin-top:2px">${esc(isEn ? "Added" : L("新增"))}：${esc(isEn ? m.added_items.join("; ") : L(m.added_items.join("；")))}</div>` : "")
      + (m.pending_verify_items.length ? `<div style="font-size:12px;margin-top:2px;color:var(--amber)">${esc(isEn ? "Pending verify" : L("待核实"))}：${esc(isEn ? m.pending_verify_items.join("; ") : L(m.pending_verify_items.join("；")))}</div>` : "")
      + `</div>`;
  }
  if(pc.next_questions && pc.next_questions.length){
    html += `<div class="item-box" style="background:var(--amber-soft);border-color:var(--amber-bd)"><strong>💬 ${esc(isEn ? "Suggested Next Verification Steps" : L("建议优先补件与核对"))}</strong><ul style="margin:4px 0 0;padding-left:18px;font-size:12px">`
      + pc.next_questions.map(q => `<li>${esc(isEn ? enTranslateQuestion(q, null) : L(q))}</li>`).join("") + `</ul></div>`;
  }
  html += `</div>`;
  return html;
}

/* Multi-candidate conflict card preserving selections & custom draft across language switches! */
function renderConflictCard(title, data){
  const isEn = currentLang === "en";
  const list = (data && data.conflicts) || [];
  const head = isEn ? "⚠️ Paused · Conflicting figures" : (currentLang==="zh-HK"?"⚠️ 資料不一致，已暫停估算":L(title));
  const intro = isEn
    ? "Estimates, coaching and the report are paused. Compare the sources below and choose the figure your records support."
    : currentLang==="zh-HK" ? "估算、談判練習及匯出正式報告已暫停。請比較以下資料，選擇有憑證支持的數值。" : L("为防止算错钱，金额测算、谈判教练与正式个人报告已同步暂停（追问不会解除暂停）。请逐项核对并选择真实口径：");
  let html = `<div class="rcard rcard-danger"><h3>${esc(head)}</h3><p style="margin:0 0 8px;font-size:12.5px">${esc(intro)}</p>`;
  list.forEach(c => {
    const fk = c.field_key;
    const chosen = conflictChoices[fk];
    const draftVal = conflictCustomDrafts[fk] != null ? conflictCustomDrafts[fk] : "";
    const cands = Array.isArray(c.candidates) && c.candidates.length ? c.candidates : [];
    const hasDoc = c.document_value !== null && c.document_value !== undefined && String(c.document_value) !== "";
    const hasNarr = c.narrative_value !== null && c.narrative_value !== undefined && String(c.narrative_value) !== "";
    let btnsHtml = "";
    if(cands.length >= 2){
      btnsHtml = cands.map((cd, idx) => {
        const active = String(chosen) === String(cd.value);
        const cls = active ? "btn-teal" : "btn-ghost";
        // Preserve original filename verbatim; translate only generic "narrative" label!
        let dispLbl = "";
        if(cd.source === "narrative"){
          dispLbl = isEn ? "Your original statement" : L("本人原陈述");
        } else {
          dispLbl = String(cd.label || cd.source || "File").replace(/^(?:payslip|contract|attendance|termination_notice|chat_screenshot|other):/i, "");
        }
        return `<button class="btn ${cls} btn-sm" onclick="pickConflictVal('${esc(fk)}', ${JSON.stringify(cd.value)})">${idx===0?"💬":"📄"} ${esc(dispLbl)}：${esc(cd.value)}</button>`;
      }).join("");
    } else {
      btnsHtml = (hasDoc ? `<button class="btn ${chosen===c.document_value?'btn-teal':'btn-ghost'} btn-sm" onclick="pickConflictVal('${esc(fk)}', ${JSON.stringify(c.document_value)})">📄 ${esc(isEn ? "Use File Reading" : L("采信凭证值"))}：${esc(c.document_value)}</button>` : "")
        + (hasNarr ? `<button class="btn ${chosen===c.narrative_value?'btn-blue':'btn-ghost'} btn-sm" onclick="pickConflictVal('${esc(fk)}', ${JSON.stringify(c.narrative_value)})">💬 ${esc(isEn ? "Keep Statement" : L("保留陈述值"))}：${esc(c.narrative_value)}</button>` : "");
    }
    const hintHtml = isEn
      ? `<div>Competing sources detected for <strong>${esc(humanField(fk))}</strong>. Check whether the newer payslip replaces the earlier slip (exclude non-wage reimbursements) and confirm which figure to apply.</div>`
        + (c.resolution_hint ? `<details class="formula-det"><summary>View the original note in Chinese</summary><div style="margin-top:3px">${esc(c.resolution_hint)}</div></details>` : "")
      : currentLang==="zh-HK" && fk==="monthly_wage"
        ? '<div>請核對修訂糧單是否取代原有糧單，並分開計算實報實銷款項。</div><details class="formula-det"><summary>查看差異詳情</summary>'+esc(L(c.resolution_hint||""))+'</details>'
      : `<div>${esc(L(c.resolution_hint || ""))}</div>`;

    html += `<div class="item-box" style="background:#fff">
      <strong>${esc(humanField(fk))}</strong>
      <div style="font-size:12px;color:var(--muted);margin:4px 0">${hintHtml}</div>
      <div style="display:flex;gap:7px;flex-wrap:wrap;align-items:center;margin-top:6px">
        ${btnsHtml}
        <input class="inp" style="width:165px;padding:4px 7px;font-size:12px" value="${esc(draftVal)}" placeholder="${esc(isEn ? "Enter other figure" : L("输入其他确认值"))}" oninput="onConflictCustomInput('${esc(fk)}', this.value)" onchange="pickConflictVal('${esc(fk)}', isNaN(Number(this.value))?this.value:Number(this.value))">
      </div>
    </div>`;
  });
  html += `<div style="margin-top:10px;display:flex;gap:8px;flex-wrap:wrap">
    <button class="btn btn-teal btn-sm" onclick="submitConflictResolutions()">✅ ${esc(isEn ? "Confirm Selected & Resume" : currentLang==="zh-HK" ? "確認並重新核對" : L("确认全部所选并恢复原任务"))}</button>
    <button class="btn btn-ghost btn-sm" onclick="exportPersonalDocx('missing_checklist')">📋 ${esc(isEn ? "Download checklist" : currentLang==="zh-HK" ? "下載補交資料清單" : L("先导出待补证清单"))}</button>
  </div></div>`;
  return html;
}

function onConflictCustomInput(key, val){
  conflictCustomDrafts[key] = val;
}
function pickConflictVal(key, val){
  if(val === "" || val === null || val === undefined) return;
  conflictChoices[key] = val;
  renderCards(ensureLocalDossier(activeDossierId));
}

async function submitConflictResolutions(){
  if(!Object.keys(conflictChoices).length){
    showToastKey("need_conflict_pick");
    return;
  }
  const overrides = Object.assign({}, conflictChoices);
  conflictChoices = {};
  conflictCustomDrafts = {};
  await sendWorkerConsult({
    message: currentLang==="en"
      ? "I have confirmed the selected figure(s). Please resume the original check and recalculate."
      : L("我已逐项确认冲突口径，请恢复原任务并重算。"),
    confirmed_overrides: overrides,
    autoAction:"confirm",
    resume_pending: true
  });
}

async function withdrawOneConfirmation(fieldKey){
  conflictChoices = {};
  conflictCustomDrafts = {};
  const msg = currentLang==="en"
    ? `I withdraw my earlier confirmation for ${humanField(fieldKey)}. Please re-check.`
    : L(`我撤回之前对「${humanField(fieldKey)}」的确认，请重新核对。`);
  await sendWorkerConsult({
    message: msg,
    autoAction:"withdraw",
    withdraw_confirmations: [fieldKey]
  });
}

function renderEntityConflictCard(title, ec){
  const isEn = currentLang === "en";
  if(isEn){
    return `<div class="rcard rcard-danger"><h3>⚠️ Cross-Border / Multi-Entity Conflict Hold (Needs Professional Review)</h3>
      <p style="margin:0 0 8px;font-size:12.5px">Your dossier involves conflicting signing entity, work location, or payroll entity cues across jurisdictions. Governing law cannot be auto-selected; totals, Negotiation Coach, and Formal Report export remain paused until verified by a licensed lawyer or official body.</p>
      <div style="font-size:12px;margin-bottom:6px"><strong>📎 Documents to Gather for Legal Review:</strong>
        <ul style="margin:3px 0 0;padding-left:18px">
          <li>All signed employment contracts, addenda &amp; secondment letters (from your copies or HR — check signing entity &amp; governing-law clause)</li>
          <li>12-month bank payroll statements &amp; payslips (from bank + HR — check actual paying entity &amp; currency)</li>
          <li>HK MPF trustee statements / IR56B and/or Mainland social insurance &amp; Tax App records</li>
          <li>Proof of actual work location (attendance logs, badge, emails, entry/exit records)</li>
        </ul>
      </div>
      <div style="margin-top:8px"><button class="btn btn-ghost btn-sm" onclick="exportPersonalDocx('missing_checklist')">📋 Export Verification Checklist (.docx)</button></div>
    </div>`;
  }
  return `<div class="rcard rcard-danger"><h3>${esc(L(title))}</h3>
    <p style="margin:0 0 8px;font-size:12.5px">${esc(L(ec.detail || ""))}</p>
    ${ec.specific_differences && ec.specific_differences.length ? `<div style="font-size:12px;margin-bottom:6px"><strong>⚠️ ${esc(L("识别到的跨主体差异"))}：</strong><ul style="margin:3px 0 0;padding-left:18px">${ec.specific_differences.map(x=>`<li>${esc(L(x))}</li>`).join("")}</ul></div>` : ""}
    ${ec.required_evidence_for_human_review && ec.required_evidence_for_human_review.length ? `<div style="font-size:12px;margin-bottom:6px"><strong>📎 ${esc(L("转人工复核建议携带凭证"))}：</strong><ul style="margin:3px 0 0;padding-left:18px">${ec.required_evidence_for_human_review.map(x=>`<li>${esc(L(x))}</li>`).join("")}</ul></div>` : ""}
    <div style="margin-top:8px"><button class="btn btn-ghost btn-sm" onclick="exportPersonalDocx('missing_checklist')">📋 ${esc(L("导出待补证清单 (.docx)"))}</button></div>
  </div>`;
}

function renderRegionMismatchCard(title, rm){
  const isEn = currentLang === "en";
  const sug = rm && rm.suggested_jurisdiction;
  const head = isEn ? "⚠️ Selected Region vs. Stated Workplace / Currency Mismatch (Paused)" : L(title);
  const det = isEn
    ? `Your selected region (${rm.selected_jurisdiction}) differs from the workplace/currency stated in your message (${rm.detected_jurisdiction} / ${rm.detected_currency}). Totals are paused to avoid mixing HKD and CNY statutory rules.`
    : L(rm && rm.detail || "");
  const btnLbl = isEn
    ? (sug === "HK" ? "🔄 Switch Region to Hong Kong & Re-check" : "🔄 Switch Region to Mainland (Shenzhen) & Re-check")
    : L(sug === "HK" ? "🔄 切换地区至香港并重新核查" : "🔄 切换地区至中国内地（深圳）并重新核查");
  return `<div class="rcard rcard-warn"><h3>${esc(head)}</h3>
    <p style="margin:0 0 8px;font-size:12.5px">${esc(det)}</p>
    <div style="display:flex;gap:8px;flex-wrap:wrap">
      ${sug ? `<button class="btn btn-teal btn-sm" onclick="switchRegionForMismatch('${esc(sug)}')">${esc(btnLbl)}</button>` : ""}
      <button class="btn btn-ghost btn-sm" onclick="exportPersonalDocx('missing_checklist')">📋 ${esc(isEn ? "Export Verification Checklist" : L("导出待补证清单"))}</button>
    </div>
  </div>`;
}

async function switchRegionForMismatch(targetJuris){
  showToastKey(targetJuris === "HK" ? "mismatch_switched_hk" : "mismatch_switched_prc");
  await syncDossierRegionToServer(targetJuris, targetJuris === "PRC" ? "深圳" : null, true);
}

function renderExtractionWarnCard(title, ext){
  const isEn = currentLang === "en";
  const head = isEn ? `⚠️ Cannot Read Image or Textless Scan (${ext && ext.filename ? ext.filename : "file"})` : L(title);
  const body = isEn
    ? `This local build does not run real image OCR and will NEVER pretend to read "${ext && ext.filename ? ext.filename : "this file"}". Please upload a text-layer .txt / .docx / .pdf or enter the key figures manually.`
    : L(ext && ext.message || "该文件不含可提取文字层，请改用文字版或手动补录。");
  return `<div class="rcard rcard-warn"><h3>${esc(head)}</h3><p style="margin:0;font-size:12.5px">${esc(body)}</p></div>`;
}

/* ==================== VERSION-SYNCED DOCX EXPORTS (PASSES ui_lang FOR BOTH DOC TYPES!) ==================== */
function localizedDocxFilename(kind){
  if(currentLang === "en"){
    return kind === "missing_checklist"
      ? "BayLabor_Missing_Evidence_Checklist_EN.docx"
      : "BayLabor_Personal_Labor_Rights_Report_EN.docx";
  }
  if(currentLang === "zh-HK"){
    return kind === "missing_checklist"
      ? "BayLabor_尚待補交憑證與核實清單_繁體.docx"
      : "BayLabor_個人勞動權益核查報告_繁體.docx";
  }
  return kind === "missing_checklist"
    ? "BayLabor_Personal_Missing_Evidence_Checklist.docx"
    : "BayLabor_Personal_Labor_Rights_Report.docx";
}

async function exportPersonalDocx(kind){
  const d = ensureLocalDossier(activeDossierId);
  const filenameAtRequest = localizedDocxFilename(kind);
  const body = {dossier_id: activeDossierId, export_kind: kind, ui_lang: currentLang};
  if(kind === "personal_report"){
    if(d.dossierVersion) body.expected_version = d.dossierVersion;
    if(d.jurisdiction && d.jurisdiction !== "UNSET") body.expected_jurisdiction = d.jurisdiction;
    if(d.business_date) body.expected_business_date = d.business_date;
  }
  const r = await workerFetch("/api/v3/worker/report.docx", {
    method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify(body)
  });
  if(!r.ok){
    const err = await r.json().catch(()=>({detail:""}));
    showToast("⚠️ " + enLocalizeError(err.detail));
    return;
  }
  const blob = await r.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filenameAtRequest;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),60000);
  if(isWeChat)showToast(tr("如未开始下载，请在系统浏览器打开并重新核对。","如無法下載，請用系統瀏覽器開啟並重新核對。","If blocked, open in your browser and run the check there."));
  else showToastKey("docx_downloaded");
}

/* ==================== MONTHLY PAYCHECK VIEW (DATA-DRIVEN RE-RENDERING!) ==================== */
function numOrNull(id){
  const v = document.getElementById(id).value.trim();
  return v === "" ? null : Number(v);
}

function renderPaycheckResult(d){
  const mount = document.getElementById("paycheckResultMount");
  if(!d.lastPaycheckObj){
    mount.innerHTML = defaultPaycheckPromptHtml();
    return;
  }
  const obj = d.lastPaycheckObj;
  if(obj.kind === "extraction_warning"){
    mount.innerHTML = renderExtractionWarnCard("⚠️ 无法提取工资单文字层", obj.data);
  } else {
    mount.innerHTML = planHtml(obj.data)+renderPaycheckCard("💰 " + (obj.data.wage_period || "待确认工资期") + " 工资核查结论", obj.data);
  }
}

async function loadPaycheckDemo1011(){
  const demoId = "demo_pay_sz_" + freshCaseId();
  const d = createNewDossier(demoId, "demo_pay_sz");
  d.isSampleDemo = true;
  await syncDossierRegionToServer("PRC", "深圳", true);
  if(!caseIsActive(d)) return;

  await workerFetch("/api/v3/worker/paycheck-check", {
    method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({
      dossier_id: activeDossierId, wage_period: "2026-10", jurisdiction: "PRC", city: "深圳",
      contract_basic_salary: 8000, payslip_basic_salary: 8000, gross_pay: 8700, net_pay: 7450,
      allowances: 700, reimbursements: 400, deductions: 1250, hours_worked: 174, use_sample: true
    })
  });

  if(!caseIsActive(d)) return;
  document.getElementById("pkPeriod").value = "2026-11";
  document.getElementById("pkContractBase").value = "8000";
  document.getElementById("pkSlipBase").value = "7500";
  document.getElementById("pkGross").value = "8200";
  document.getElementById("pkNet").value = "6950";
  document.getElementById("pkAllow").value = "700";
  document.getElementById("pkReimb").value = "400";
  document.getElementById("pkDed").value = "1250";
  document.getElementById("pkHours").value = "174";
  document.getElementById("pkAbsenceDays").value = "";
  document.getElementById("pkAttendanceStatus").value = "unknown";
  document.getElementById("pkWrittenAdjStatus").value = "unknown";
  document.getElementById("pkAbsNote").value = "";
  openPayRecords();
  await submitPaycheckCheck(true);
}

async function submitPaycheckCheck(isSample, confirmedOverrides){
  const d = ensureLocalDossier(activeDossierId);
  const periodRaw = document.getElementById("pkPeriod").value.trim();
  if(periodRaw && !/^\d{4}-(0[1-9]|1[0-2])$/.test(periodRaw)){
    showToastKey("invalid_period");
    return;
  }
  const whRaw = document.getElementById("pkWeeklyHrs").value.trim();
  const weekly = whRaw ? whRaw.split(/[,，\s]+/).map(Number).filter(n => !isNaN(n)) : null;
  const isNewVal = document.getElementById("pkIsNew468").value;
  const payload = {
    dossier_id: activeDossierId,
    wage_period: periodRaw || null,
    jurisdiction: d.jurisdiction || "UNSET",
    city: d.jurisdiction === "PRC" ? (d.city || "深圳") : null,
    contract_basic_salary: numOrNull("pkContractBase"),
    payslip_basic_salary: numOrNull("pkSlipBase"),
    gross_pay: numOrNull("pkGross"),
    net_pay: numOrNull("pkNet"),
    allowances: numOrNull("pkAllow"),
    reimbursements: numOrNull("pkReimb"),
    deductions: numOrNull("pkDed"),
    hours_worked: numOrNull("pkHours"),
    weekly_hours: weekly && weekly.length ? weekly : null,
    is_new_employment_468: isNewVal === "yes" ? true : (isNewVal === "no" ? false : null),
    employment_start_date: document.getElementById("pkStartDate").value || null,
    contract_status: document.getElementById("pkContractStatus").value,
    absence_days: numOrNull("pkAbsenceDays"),
    attendance_status: document.getElementById("pkAttendanceStatus").value,
    written_adjustment_status: document.getElementById("pkWrittenAdjStatus").value,
    absence_or_adjustment_note: document.getElementById("pkAbsNote").value.trim() || null,
    confirmed_overrides: confirmedOverrides || {},
    ...choices(d),
    use_sample: Boolean(isSample)
  };
  const r = await workerFetch("/api/v3/worker/paycheck-check", {
    method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify(payload)
  });
  if(!r.ok){
    const err = await r.json().catch(()=>({detail:""}));
    showToast("⚠️ " + enLocalizeError(typeof err.detail === "string" ? err.detail : "无效工资期"));
    return;
  }
  const pc = await r.json();
  d.lastPaycheckObj = {kind: "paycheck", data: pc};
  getFollowUp(d,pc,true);
  if(pc.dossier_version) d.dossierVersion = pc.dossier_version;
  d.canExportFormal = Boolean(pc.can_export_formal_report);
  if(pc.wage_period) d.paychecks[pc.wage_period] = pc;
  syncAllViewsForDossier(d);
  if(pc.wage_period) showToastKey("paycheck_done", pc.wage_period);
  else showToastKey("paycheck_need_wp");
}

async function resolvePaycheckConflict(period, fieldKey, val){
  const d = ensureLocalDossier(activeDossierId);
  const ov = {};
  ov[fieldKey] = val;
  if(fieldKey === "wage_period") document.getElementById("pkPeriod").value = String(val);
  const r = await workerFetch("/api/v3/worker/paycheck-check", {
    method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({
      dossier_id: activeDossierId,
      wage_period: fieldKey === "wage_period" ? String(val) : (period || document.getElementById("pkPeriod").value.trim() || null),
      jurisdiction: d.jurisdiction || "UNSET",
      city: d.jurisdiction === "PRC" ? (d.city || "深圳") : null,
      confirmed_overrides: ov
    })
  });
  if(r.ok){
    const pc = await r.json();
    d.lastPaycheckObj = {kind: "paycheck", data: pc};
  getFollowUp(d,pc,true);
    if(pc.dossier_version) d.dossierVersion = pc.dossier_version;
    d.canExportFormal = Boolean(pc.can_export_formal_report);
    if(pc.wage_period) d.paychecks[pc.wage_period] = pc;
    syncAllViewsForDossier(d);
    showToastKey("paycheck_resolved");
  }
}

async function resolvePaycheckCustom(period, fieldKey){
  const el = document.getElementById("pkCustom_" + fieldKey);
  if(!el || !el.value.trim()){ showToastKey("paycheck_need_cust"); return; }
  const v = isNaN(Number(el.value.trim())) ? el.value.trim() : Number(el.value.trim());
  await resolvePaycheckConflict(period, fieldKey, v);
}

async function uploadPaycheckFile(ev){
  const f = ev.target.files && ev.target.files[0];
  if(!f) return;
  const d = ensureLocalDossier(activeDossierId);
  const wp = document.getElementById("pkPeriod").value.trim();
  if(wp && !/^\d{4}-(0[1-9]|1[0-2])$/.test(wp)){
    ev.target.value = "";
    showToastKey("invalid_period");
    return;
  }
  const fd = new FormData();
  fd.append("dossier_id", activeDossierId);
  if(wp) fd.append("wage_period", wp);
  fd.append("jurisdiction", d.jurisdiction || "UNSET");
  if(d.jurisdiction === "PRC" && d.city) fd.append("city", d.city);
  const formMap = [
    ["contract_basic_salary", "pkContractBase"], ["payslip_basic_salary", "pkSlipBase"],
    ["gross_pay", "pkGross"], ["net_pay", "pkNet"], ["allowances", "pkAllow"],
    ["reimbursements", "pkReimb"], ["deductions", "pkDed"], ["hours_worked", "pkHours"],
    ["absence_days", "pkAbsenceDays"]
  ];
  formMap.forEach(([k, id]) => {
    const v = document.getElementById(id).value.trim();
    if(v !== "") fd.append(k, v);
  });
  const attSt = document.getElementById("pkAttendanceStatus").value;
  if(attSt && attSt !== "unknown") fd.append("attendance_status", attSt);
  const adjSt = document.getElementById("pkWrittenAdjStatus").value;
  if(adjSt && adjSt !== "unknown") fd.append("written_adjustment_status", adjSt);
  const note = document.getElementById("pkAbsNote").value.trim();
  if(note) fd.append("absence_or_adjustment_note", note);
  addChoices(fd,d);
  fd.append("file", f);
  ev.target.value = "";
  const r = await workerFetch("/api/v3/worker/paycheck-check/upload", {method:"POST", body: fd});
  if(!r.ok){
    showToastKey("invalid_period");
    return;
  }
  const res = await r.json();
  if(res.status === "unreadable_file"){
    d.lastPaycheckObj = {kind: "extraction_warning", data: res.extraction};
    syncAllViewsForDossier(d);
    return;
  }
  d.lastPaycheckObj = {kind: "paycheck", data: res};
  getFollowUp(d,res,true);
  if(res.dossier_version) d.dossierVersion = res.dossier_version;
  d.canExportFormal = Boolean(res.can_export_formal_report);
  if(res.wage_period) d.paychecks[res.wage_period] = res;
  syncAllViewsForDossier(d);
}

function renderPaycheckHistory(d){
  const isEn = currentLang === "en";
  const mount = document.getElementById("paycheckHistoryMount");
  const periods = Object.keys(d.paychecks || {}).sort().reverse();
  if(!periods.length){
    mount.innerHTML = `<p style="color:var(--soft);font-size:12.5px">${esc(isEn ? "No saved months yet." : L("暂无已保存月份。"))}</p>`;
    return;
  }
  mount.innerHTML = `<div class="tbl-wrap"><table><thead><tr><th>${esc(isEn ? "Period" : L("工资期"))}</th><th>${esc(isEn ? "Status" : L("状态"))}</th><th>${esc(isEn ? "Contract / Payslip Base" : L("合同/工资单基本"))}</th><th>${esc(isEn ? "Action" : L("操作"))}</th></tr></thead><tbody>`
    + periods.map(p => {
      const rec = d.paychecks[p];
      const cb = rec.components && rec.components.contract_basic_salary && rec.components.contract_basic_salary.value != null ? rec.components.contract_basic_salary.value : "—";
      const sb = rec.components && rec.components.payslip_basic_salary && rec.components.payslip_basic_salary.value != null ? rec.components.payslip_basic_salary.value : "—";
      const pair = isEn ? `Contract ${cb} / Payslip ${sb}` : `${L("合同")} ${cb} / ${L("实列")} ${sb}`;
      return `<tr><td><strong>${esc(p)}</strong></td><td>${badgeForStatus(rec.overall_status)}</td><td>${esc(pair)}</td><td><button class="btn btn-ghost btn-sm" onclick="deletePaycheckMonth('${esc(p)}')">${esc(isEn ? "Delete" : L("删除"))}</button></td></tr>`;
    }).join("") + `</tbody></table></div>`;
}

async function deletePaycheckMonth(period){
  const d = ensureLocalDossier(activeDossierId);
  await workerFetch("/api/v3/worker/dossiers/" + encodeURIComponent(activeDossierId) + "/paychecks/" + encodeURIComponent(period), {method:"DELETE"});

  delete d.paychecks[period];
  d.lastPaycheckObj = null;
  syncAllViewsForDossier(d);
  showToastKey("paycheck_del", period);
}

/* ==================== NEGOTIATION COACH & OFFER COMPARATOR (DATA-DRIVEN!) ==================== */
function renderOfferResult(){
  const lastOfferData=localDossiers[activeDossierId].offerResult;
  const out = document.getElementById("offerOut");
  if(!lastOfferData){ out.innerHTML = ""; return; }
  const isEn = currentLang === "en";
  const res = lastOfferData;
  const a = res.offer_a, b = res.offer_b;
  const blankTxt = isEn ? "(Blank — not guessed)" : L("（未填 · 留空）");
  const f = (v, cur) => v == null ? blankTxt : `${cur} ${Number(v).toLocaleString()}`;
  const partialTxt = isEn ? "1 item missing — not treated as 0" : L("缺一项，不按0计");
  const fxNote = isEn ? `FX assumption used for cross-currency comparison: 1 HKD = ${res.fx_hkd_to_cny || 0.92} CNY (original currencies preserved below).` : L(res.fx_assumption);
  const perspNote = isEn ? "Worker take-home perspective only (employer statutory costs/TCO are never counted as worker income)." : L(res.worker_perspective_note);
  out.innerHTML = `<div class="item-box">
    <div style="font-size:12px;color:var(--soft)">${esc(fxNote)}</div>
    <div style="font-size:12px;color:var(--teal);margin-top:3px">${esc(perspNote)}</div>
    <div class="tbl-wrap"><table><thead><tr><th>${esc(isEn ? "Metric" : L("对比维度"))}</th><th>${esc(a.label)} (${esc(a.currency)})</th><th>${esc(b.label)} (${esc(b.currency)})</th></tr></thead><tbody>
      <tr><td>${esc(isEn ? "Monthly Gross (Orig.)" : L("税前月薪（原币）"))}</td><td>${esc(f(a.monthly_base_salary, a.currency))}</td><td>${esc(f(b.monthly_base_salary, b.currency))}</td></tr>
      <tr><td>${esc(isEn ? "Annual Gross Cash (Orig.)" : L("税前年现金总包（原币）"))}</td><td>${esc(f(a.annual_gross_original, a.currency))}</td><td>${esc(f(b.annual_gross_original, b.currency))}</td></tr>
      <tr><td>${esc(isEn ? "Effective Hourly Gross (Orig.)" : L("折算税前时薪（原币）"))}</td><td>${esc(f(a.effective_hourly_pretax_original, a.currency + "/h"))}</td><td>${esc(f(b.effective_hourly_pretax_original, b.currency + "/h"))}</td></tr>
      <tr><td>${esc(isEn ? "Annual Leave Days" : L("年假天数"))}</td><td>${a.annual_leave_days==null?(isEn?"(Blank)":L("（未填）")):a.annual_leave_days+(isEn?" days":L(" 天"))}</td><td>${b.annual_leave_days==null?(isEn?"(Blank)":L("（未填）")):b.annual_leave_days+(isEn?" days":L(" 天"))}</td></tr>
      <tr><td>${esc(isEn ? "Rent + Commute (Both Required)" : L("房租+通勤（两项均填才合计）"))}</td><td>${a.partial_living_cost_note ? esc(partialTxt) : esc(f(a.monthly_living_cost, a.currency))}</td><td>${b.partial_living_cost_note ? esc(partialTxt) : esc(f(b.monthly_living_cost, b.currency))}</td></tr>
      <tr><td>${esc(isEn ? "Monthly Pre-Tax After Living Costs" : L("扣完整生活支出后月税前结余"))}</td><td>${esc(f(a.monthly_pretax_after_living_original, a.currency))}</td><td>${esc(f(b.monthly_pretax_after_living_original, b.currency))}</td></tr>
    </tbody></table></div>
    ${!isEn ? `<ul style="margin:7px 0 0;padding-left:18px;font-size:12px">${(res.comparison_highlights||[]).map(h=>`<li>${esc(L(h))}</li>`).join("")}</ul>` : `<details class="formula-det"><summary>Additional comparison notes (Original CN)</summary><ul style="margin:4px 0 0;padding-left:18px">${(res.comparison_highlights||[]).map(h=>`<li>${esc(h)}</li>`).join("")}</ul></details>`}
  </div>`;
}

async function runOfferCompare(){
  const d=localDossiers[activeDossierId];
  const payload = {
    fx_hkd_to_cny: Number(document.getElementById("ofFx").value || 0.92),
    offer_a: {
      label: document.getElementById("ofALbl").value || "Offer A",
      jurisdiction: document.getElementById("ofAJuris").value,
      currency: document.getElementById("ofACur").value,
      monthly_base_salary: numOrNull("ofABase"),
      months_per_year: numOrNull("ofAMonths"),
      weekly_hours: numOrNull("ofAHrs"),
      annual_leave_days: numOrNull("ofALeave"),
      monthly_housing_cost: numOrNull("ofAHouse"),
      monthly_commute_cost: numOrNull("ofAComm")
    },
    offer_b: {
      label: document.getElementById("ofBLbl").value || "Offer B",
      jurisdiction: document.getElementById("ofBJuris").value,
      currency: document.getElementById("ofBCur").value,
      monthly_base_salary: numOrNull("ofBBase"),
      months_per_year: numOrNull("ofBMonths"),
      weekly_hours: numOrNull("ofBHrs"),
      annual_leave_days: numOrNull("ofBLeave"),
      monthly_housing_cost: numOrNull("ofBHouse"),
      monthly_commute_cost: numOrNull("ofBComm")
    }
  };
  const r = await workerFetch("/api/v3/worker/offer-compare", {
    method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify(payload)
  });
  if(!r.ok) return;
  d.offerResult = await r.json();
  if(caseIsActive(d)) renderOfferResult();
}

/* ==================== PRIVACY CONSENT, CLEAR ALL & REMINDERS ==================== */
async function toggleSaveConsent(){
  const d = activePractice(), val=byId('chkSaveConsent').checked;
  if(d.pendingConsent!==undefined)return;
  d.pendingConsent=val;
  syncHeaderWithDossier();
  try{
    const r = await workerFetch("/api/v3/worker/dossiers/"+encodeURIComponent(d.dossier_id)+"/consent?save_consent="+val,{method:"POST"});
    const j = r.ok ? await r.json() : null;
    if(j?.dossier?.save_consent!==val)throw Error();
    d.saveConsent=val;
    d.dossierVersion=Math.max(d.dossierVersion,j.dossier.version||0);
    if(caseIsActive(d))showToastKey(val ? "consent_on" : "consent_off");
  }catch{
    if(caseIsActive(d))showToast(tr('未确认保存设置，请重试。','未能確認儲存設定，請重試。','Save preference not confirmed. Try again.'));
  }finally{
    delete d.pendingConsent;
    if(caseIsActive(d))syncHeaderWithDossier();
  }
}

async function clearAllPersonalData(){
  const button=byId('btnClearAll'),items=Object.values(localDossiers);
  if(button.disabled)return;
  if(items.some(d=>d.busy||d.coachBusy||d.reviewBusy||d.pendingConsent!==undefined)){
    showToast(tr('请先等待当前操作完成。','請先等候目前操作完成。','Wait for current operations to finish.'));return;
  }
  if(!confirm(tr('清除当前身份在此浏览器保存的对话、签约材料、工具偏好和服务端临时案卷？会断开个人模型，论坛内容保留。此操作无法撤销。','清除目前身份在此瀏覽器儲存的對話、簽約文件、工具偏好和伺服器臨時個案？個人模型會中斷，論壇內容保留。操作無法復原。','Erase this profile’s chats, signing materials and tool preferences in this browser and its temporary server cases? Your model will disconnect. Forum content stays. This cannot be undone.')))return;
  button.disabled=true;
  let localOk=true;
  try{
    personalAI.reset();
    try{
      bayAgent.clearSaved();
      if(!await continuity.clear())localOk=false;
      for(const key of Object.keys(localStorage)){
        if(key.startsWith(transcriptPrefix())||key===crossPrefKey())localStorage.removeItem(key);
      }
    }catch{localOk=false}
    items.forEach(d=>{taskDesk.clear(d);resetPractice(d);delete localDossiers[d.dossier_id]});
    createNewDossier(freshCaseId());
    const r=await workerFetch("/api/v3/worker/dossiers",{method:"DELETE"});
    const result=r.ok?await r.json().catch(()=>null):null;
    if(!localOk || result?.ok!==true){
      showToast(tr("部分记录未能确认清除，请重试。","未能確認部分紀錄已清除，請重試。","Some deletions could not be confirmed. Try again."));return;
    }
    showToastKey("cleared_all");
  }finally{button.disabled=false}
}

async function addPersonalReminder(){
  const d=activePractice(), title=byId('remTitle').value.trim(), due=byId('remDate').value, button=byId('btnAddRem');
  if(!title||!due){text('remStatus',tr('请填写事项和日期。','請填寫事項及日期。','Enter a title and date.'));return}
  if(button.disabled)return;
  const payload={dossier_id:d.dossier_id,category:byId('remCat').value,title,due_date:due,notes:byId('remNotes').value.trim()};
  button.disabled=true;
  try{
    const r=await workerFetch("/api/v3/worker/reminders",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
    const j=r.ok?await r.json().catch(()=>null):null;
    if(!j?.reminder){
      if(caseIsActive(d))text('remStatus',tr("未能添加提醒，请重试。","未能新增提醒，請重試。","Could not add reminder. Try again."));
      return;
    }
    d.reminders.push(j.reminder);
    if(caseIsActive(d)){
      byId('reminderControls').reset();
      showReminderForm(false);
    }
    refreshAlerts();
  }finally{button.disabled=false}
}

function reminderCategoryLabel(cat){
  const map = {
    contract_expiry:   {"zh-CN":"合同到期/续签", "zh-HK":"合約到期/續簽", "en":"Contract Expiry / Renewal"},
    missing_evidence:  {"zh-CN":"待补凭证",      "zh-HK":"尚待補交憑證",   "en":"Missing Evidence"},
    review_date:       {"zh-CN":"复核/时效日",   "zh-HK":"覆核/時效日",    "en":"Review / Statutory Deadline"},
    paycheck_followup: {"zh-CN":"下月工资单核对", "zh-HK":"下月糧單核對",   "en":"Next Month Payslip Check"}
  };
  return (map[cat] && map[cat][currentLang]) || cat;
}

function renderReminders(){refreshAlerts()}

async function removeReminder(rid,d){
  const r=await workerFetch("/api/v3/worker/dossiers/"+encodeURIComponent(d.dossier_id)+"/reminders/"+encodeURIComponent(rid),{method:"DELETE"});
  const result=r.ok?await r.json().catch(()=>null):null;
  if(result?.ok!==true){text('remStatus',tr("未能删除提醒，请重试。","未能刪除提醒，請重試。","Could not delete reminder. Try again."));return}
  d.reminders=(d.reminders||[]).filter(r=>r.reminder_id!==rid);
  text('remStatus','');
  refreshAlerts();
}

function copyPlainText(txt){
  if(navigator.clipboard && navigator.clipboard.writeText){
    navigator.clipboard.writeText(txt).then(()=>showToastKey("copied")).catch(()=>showToastKey("copy_fail"));
  } else {
    showToastKey("copy_fail");
  }
}

/* ==================== BOOTSTRAP ==================== */
__STAGE_JS__
__WORKER_JS__
__MOBILE_JS__
__PUBLIC_CODES_JS__
__SIDEBAR_JS__
__PRACTICE_JS__
__COACH_MIC_JS__
__SIGNING_JS__
__CROSS_JS__
__CASES_JS__
__LIBRARY_JS__
__GUIDE_JS__
__DECISIONS_JS__
__CAREERS_JS__
__PERSONAL_JS__
__AGENT_JS__
__CONTINUITY_JS__
__STUDIO_JS__
__SERVICE_JS__
__WORKBENCH_JS__
__DESK_JS__
__MAIL_JS__
__CONNECTION_JS__
__ACCOUNT_JS__
__REVIEW_JS__
__VAULT_JS__
__ANNUAL_CALC__
__ANNUAL_VIEW__
function startWorkspace(){
renderPublicKnowledgeBody();
loadLocalTexts();bayAgent.load();
createNewDossier(activeDossierId);
applyUiLang(currentLang,true);
initExperience();initStudio();initSidebar();refreshExperience(localDossiers[activeDossierId]);startMobile();
continuity.boot();
if(location.pathname.replace(/\/$/,"")==="/guides")switchTab("knowledge");
}
accountUI.start(startWorkspace);
</script>
</body>
</html>
"""

CONSOLE_HTML = _CONSOLE_HTML_TEMPLATE.replace("__UI_I18N_JS__", UI_I18N_JS)

# Inline the same vectors used by icons, the forum and the offline surface.
for slot, asset, svg_id in (("__BRAND_SVG__", "brand.svg", "homeShield"),
                            ("__BAY_SVG__", "xiaowan.svg", "bayMark")):
    svg = (Path(__file__).with_name("web") / asset).read_text(encoding="utf-8")
    CONSOLE_HTML = CONSOLE_HTML.replace(slot, svg.replace("<svg ", f'<svg id="{svg_id}" ', 1))

for slot, filename in (("__REVIEW_CSS__", "review_panel.css"), ("__VAULT_CSS__", "review_vault.css"),
                       ("__REVIEW_JS__", "review_panel.js"), ("__VAULT_JS__", "review_vault.js"),
                       ("__ANNUAL_CALC__", "annual_calc.js"), ("__ANNUAL_VIEW__", "annual_view.js"),
                       ("__PALETTE_CSS__", "palette.css"),
                       ("__PERSONAL_HTML__", "personal_ai.html"), ("__PERSONAL_CSS__", "personal_ai.css"),
                       ("__CROSS_JS__", "promises.js"), ("__CASES_JS__", "case_notes.js"),
                       ("__CROSS_CSS__", "promises.css"), ("__AGENT_CSS__", "agent.css"), ("__AGENT_JS__", "agent.js"),
                       ("__WORKBENCH_CSS__", "workbench.css"), ("__WORKBENCH_JS__", "workbench.js"),
                       ("__CONTINUITY_JS__", "continuity.js"),
                       ("__DESK_CSS__", "action_desk.css"), ("__STUDIO_JS__", "studio.js"), ("__SERVICE_JS__", "service_ui.js"), ("__DESK_JS__", "action_desk.js"), ("__MAIL_JS__", "desk_mail.js"), ("__CONNECTION_JS__", "connections.js"),
                       ("__PERSONAL_JS__", "personal_ai.js"), ("__SIGNING_HTML__", "signing.html"), ("__SIGNING_CSS__", "signing.css"),
                       ("__SIGNING_JS__", "signing.js"), ("__LIBRARY_JS__", "library.js"), ("__GUIDE_JS__", "guide.js"), ("__DECISIONS_JS__", "decisions.js"), ("__CAREERS_JS__", "careers.js"),
                       ("__PRACTICE_HTML__", "practice.html"), ("__PRACTICE_CSS__", "practice.css"),
                       ("__PRACTICE_JS__", "practice.js"), ("__COACH_MIC_JS__", "coach_mic.js"),
                       ("__ACCOUNT_JS__", "account.js"), ("__SIDEBAR_HTML__", "sidebar.html"), ("__SIDEBAR_CSS__", "sidebar.css"),
                       ("__PUBLIC_CODES_JS__", "public_codes.js"), ("__SIDEBAR_JS__", "sidebar.js"),
                       ("__MOBILE_JS__", "mobile.js"), ("__STAGE_JS__", "coach_stage.js"), ("__WORKER_CSS__", "experience.css"), ("__WORKER_JS__", "experience.js")):
    CONSOLE_HTML = CONSOLE_HTML.replace(slot, Path(__file__).with_name(filename).read_text(encoding="utf-8"))

CONSOLE_HTML = CONSOLE_HTML.replace("__PERSONAL_MODELS__", json.dumps({
    "models": {provider: models for provider, (_, models) in CATALOG.items()},
    "versions": DEEPSEEK_VERSIONS,
}, separators=(",", ":")))

# Pin the generated script while retaining the existing inline button handlers.
_main_script = CONSOLE_HTML.split("<script>", 1)[1].split("</script>", 1)[0]
_digest = base64.b64encode(hashlib.sha256(_main_script.encode()).digest()).decode()
CONSOLE_HTML = with_directories(CONSOLE_HTML.replace("__APP_HASH__", _digest))
