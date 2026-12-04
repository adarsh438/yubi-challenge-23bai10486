"""Self-contained Liquid Glass (black + purple) HTML/CSS/JS frontend served at GET /."""

from __future__ import annotations

UI_HTML: str = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Yubi Bond Engine — Yubi High-Precision Bond Pricing</title>
  <style>
    :root {
      --bg: #05030A;
      --purple-500: #8B5CF6;
      --purple-400: #A78BFA;
      --purple-600: #7C3AED;
      --violet-glow: rgba(139, 92, 246, .35);
      --magenta: #D946EF;
      --text: #EDE9FE;
      --text-dim: #A5A0BD;
      --glass-border: rgba(255, 255, 255, .14);
      --positive: #34D399;
      --negative: #FB7185;
      --warning: #FBBF24;
      --radius-lg: 24px;
      --radius-md: 16px;
      --radius-sm: 11px;
      --font-sans: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Oxygen, Ubuntu, sans-serif;
      --font-mono: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    }

    *, *::before, *::after { box-sizing: border-box; }

    html, body {
      margin: 0;
      padding: 0;
      min-height: 100%;
      background: var(--bg);
      color: var(--text);
      font-family: var(--font-sans);
      -webkit-font-smoothing: antialiased;
      overflow-x: hidden;
      line-height: 1.45;
    }

    /* Ambient deep-violet light orbs behind glass */
    .ambient-stage {
      position: fixed;
      inset: 0;
      z-index: 0;
      pointer-events: none;
      overflow: hidden;
      background:
        radial-gradient(1200px 700px at 15% -10%, rgba(124, 58, 237, .22), transparent 60%),
        radial-gradient(900px 600px at 90% 10%, rgba(217, 70, 239, .14), transparent 55%),
        var(--bg);
    }

    .orb {
      position: absolute;
      border-radius: 50%;
      filter: blur(78px);
      will-change: transform;
      opacity: .55;
    }
    .orb-1 {
      width: 520px; height: 520px;
      top: -120px; left: -90px;
      background: radial-gradient(circle, rgba(139, 92, 246, .58) 0%, rgba(124, 58, 237, .12) 60%, transparent 75%);
      animation: floatOrb1 38s ease-in-out infinite alternate;
    }
    .orb-2 {
      width: 460px; height: 460px;
      top: 22%; right: -110px;
      background: radial-gradient(circle, rgba(217, 70, 239, .45) 0%, rgba(139, 92, 246, .10) 60%, transparent 75%);
      animation: floatOrb2 46s ease-in-out infinite alternate;
    }
    .orb-3 {
      width: 540px; height: 540px;
      bottom: -180px; left: 28%;
      background: radial-gradient(circle, rgba(99, 102, 241, .42) 0%, rgba(124, 58, 237, .10) 60%, transparent 75%);
      animation: floatOrb3 54s ease-in-out infinite alternate;
    }

    @keyframes floatOrb1 {
      0%   { transform: translate3d(0, 0, 0) scale(1); }
      100% { transform: translate3d(140px, 90px, 0) scale(1.12); }
    }
    @keyframes floatOrb2 {
      0%   { transform: translate3d(0, 0, 0) scale(1); }
      100% { transform: translate3d(-120px, 110px, 0) scale(1.08); }
    }
    @keyframes floatOrb3 {
      0%   { transform: translate3d(0, 0, 0) scale(1); }
      100% { transform: translate3d(100px, -95px, 0) scale(1.14); }
    }

    /* Core layout shell */
    .shell {
      position: relative;
      z-index: 1;
      max-width: 1520px;
      margin: 0 auto;
      padding: 20px clamp(12px, 2.4vw, 32px) 40px;
    }

    /* Liquid glass panels */
    .glass-panel {
      position: relative;
      border-radius: var(--radius-lg);
      background: linear-gradient(145deg, rgba(255, 255, 255, .065), rgba(255, 255, 255, .02));
      backdrop-filter: blur(22px) saturate(160%);
      -webkit-backdrop-filter: blur(22px) saturate(160%);
      box-shadow:
        inset 0 1px 0 rgba(255, 255, 255, .18),
        0 18px 46px -20px var(--violet-glow),
        0 2px 10px rgba(0, 0, 0, .55);
      transition: transform .22s cubic-bezier(.22, 1, .36, 1), box-shadow .22s ease;
      min-width: 0;
    }
    .glass-panel::before {
      content: "";
      position: absolute;
      inset: 0;
      border-radius: inherit;
      padding: 1px;
      background: linear-gradient(135deg, rgba(255, 255, 255, .30) 0%, rgba(167, 139, 250, .20) 35%, rgba(255, 255, 255, .04) 75%, transparent 100%);
      -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
      -webkit-mask-composite: xor;
      mask-composite: exclude;
      pointer-events: none;
    }
    .glass-panel::after {
      content: "";
      position: absolute;
      inset: 0;
      border-radius: inherit;
      background: radial-gradient(380px circle at var(--mx, 50%) var(--my, -20%), rgba(167, 139, 250, .14), transparent 62%);
      opacity: 0;
      transition: opacity .25s ease;
      pointer-events: none;
    }
    .glass-panel:hover::after { opacity: 1; }
    .glass-panel.lift:hover { transform: translateY(-2px); }

    @supports not ((backdrop-filter: blur(1px)) or (-webkit-backdrop-filter: blur(1px))) {
      .glass-panel { background: rgba(20, 12, 40, .92); }
    }
    @media (prefers-reduced-transparency: reduce) {
      .glass-panel {
        background: rgba(18, 11, 36, .96);
        backdrop-filter: none;
        -webkit-backdrop-filter: none;
      }
      .orb { opacity: .2; }
    }

    /* Header */
    .header {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 14px;
      padding: 14px 20px;
      margin-bottom: 18px;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 12px;
      min-width: 0;
    }
    .brand-icon {
      position: relative;
      width: 40px; height: 40px;
      border-radius: 12px;
      display: grid;
      place-items: center;
      background: linear-gradient(135deg, rgba(139, 92, 246, .42), rgba(217, 70, 239, .24));
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, .28), 0 0 22px rgba(139, 92, 246, .35);
      flex-shrink: 0;
      overflow: hidden;
    }
    @supports (filter: url(#liquid-refract)) {
      .brand-icon::before {
        content: "";
        position: absolute;
        inset: -4px;
        background: radial-gradient(circle at 30% 25%, rgba(255, 255, 255, .36), transparent 65%);
        filter: url(#liquid-refract);
        pointer-events: none;
      }
    }
    .brand-text h1 {
      margin: 0;
      font-size: clamp(16px, 1.5vw, 20px);
      font-weight: 700;
      letter-spacing: -.02em;
      color: var(--text);
    }
    .brand-text p {
      margin: 1px 0 0;
      font-size: 12px;
      color: var(--text-dim);
    }

    .header-actions {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 10px;
    }
    .pill {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 7px 13px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 500;
      color: var(--text);
      background: rgba(255, 255, 255, .05);
      border: 1px solid var(--glass-border);
      text-decoration: none;
      cursor: pointer;
      transition: transform .16s ease, border-color .16s ease, background .16s ease;
    }
    .pill:hover {
      background: rgba(139, 92, 246, .16);
      border-color: rgba(167, 139, 250, .45);
      transform: translateY(-1px);
    }
    .status-dot {
      width: 8px; height: 8px;
      border-radius: 50%;
      background: var(--warning);
      box-shadow: 0 0 10px var(--warning);
      flex-shrink: 0;
    }
    .status-dot.ok { background: var(--positive); box-shadow: 0 0 10px var(--positive); }
    .status-dot.err { background: var(--negative); box-shadow: 0 0 10px var(--negative); }

    /* Segmented Tabs */
    .tabs-bar {
      display: inline-flex;
      flex-wrap: wrap;
      gap: 6px;
      padding: 6px;
      border-radius: 18px;
      background: linear-gradient(145deg, rgba(255, 255, 255, .05), rgba(255, 255, 255, .02));
      border: 1px solid var(--glass-border);
      backdrop-filter: blur(18px);
      -webkit-backdrop-filter: blur(18px);
      margin-bottom: 18px;
      max-width: 100%;
    }
    .tab-btn {
      position: relative;
      border: 0;
      background: transparent;
      color: var(--text-dim);
      font-family: var(--font-sans);
      font-size: 13px;
      font-weight: 600;
      padding: 9px 18px;
      border-radius: 12px;
      cursor: pointer;
      transition: color .18s ease, background .18s ease, transform .18s ease, box-shadow .18s ease;
    }
    .tab-btn:hover { color: var(--text); }
    .tab-btn[aria-selected="true"] {
      color: var(--text);
      background: linear-gradient(135deg, rgba(139, 92, 246, .42), rgba(124, 58, 237, .28));
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, .25), 0 6px 20px -6px var(--violet-glow);
    }

    /* Accessible Focus Rings */
    :focus-visible {
      outline: 2px solid var(--purple-400);
      outline-offset: 2px;
      box-shadow: 0 0 0 4px rgba(139, 92, 246, .35);
    }

    .tab-panel[hidden] { display: none; }

    /* Responsive Grids (prevents horizontal cut-off at all widths) */
    .pricer-grid {
      display: grid;
      grid-template-columns: minmax(0, 410px) minmax(0, 1fr);
      gap: 20px;
      align-items: start;
    }
    .elasticity-grid {
      display: grid;
      grid-template-columns: minmax(0, 430px) minmax(0, 1fr);
      gap: 20px;
      align-items: start;
    }
    .stack { display: flex; flex-direction: column; gap: 18px; min-width: 0; }
    .panel-pad { padding: 20px; }

    @media (max-width: 1060px) {
      .pricer-grid, .elasticity-grid { grid-template-columns: minmax(0, 1fr); }
    }

    .section-title {
      margin: 0 0 14px;
      font-size: 15px;
      font-weight: 600;
      color: var(--text);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
    }
    .group-label {
      margin: 14px 0 8px;
      padding-bottom: 5px;
      font-size: 11px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: .08em;
      color: var(--purple-400);
      border-bottom: 1px solid rgba(255, 255, 255, .08);
    }
    .group-label:first-of-type { margin-top: 2px; }

    .form-2col {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
    }
    @media (max-width: 480px) {
      .form-2col { grid-template-columns: minmax(0, 1fr); }
    }

    .field { display: flex; flex-direction: column; gap: 5px; min-width: 0; }
    .field label {
      font-size: 12px;
      font-weight: 500;
      color: var(--text-dim);
    }
    input, select, textarea {
      width: 100%;
      min-width: 0;
      padding: 9px 11px;
      border-radius: var(--radius-sm);
      border: 1px solid var(--glass-border);
      background: rgba(8, 5, 16, .65);
      color: var(--text);
      font-family: var(--font-mono);
      font-size: 12.5px;
      transition: border-color .16s ease, box-shadow .16s ease, background .16s ease;
    }
    select { font-family: var(--font-sans); }
    input:hover, select:hover, textarea:hover {
      border-color: rgba(167, 139, 250, .4);
    }
    input.invalid, select.invalid, textarea.invalid {
      border-color: var(--negative);
      box-shadow: 0 0 0 2px rgba(251, 113, 133, .22);
    }
    .field-err {
      font-size: 11px;
      color: var(--negative);
      min-height: 0;
    }

    /* Buttons */
    .btn-row {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 16px;
    }
    .btn {
      position: relative;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 7px;
      padding: 10px 16px;
      border-radius: 12px;
      font-family: var(--font-sans);
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      border: 1px solid var(--glass-border);
      color: var(--text);
      background: rgba(255, 255, 255, .05);
      transition: transform .18s cubic-bezier(.22, 1, .36, 1), box-shadow .18s ease, background .18s ease;
      overflow: hidden;
    }
    .btn:hover:not(:disabled) {
      transform: translateY(-2px);
      background: rgba(255, 255, 255, .10);
      border-color: rgba(167, 139, 250, .45);
    }
    .btn:disabled { opacity: .55; cursor: not-allowed; }
    .btn-primary {
      border-color: rgba(167, 139, 250, .55);
      background: linear-gradient(135deg, var(--purple-500), var(--purple-600) 60%, rgba(217, 70, 239, .8));
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, .30), 0 8px 26px -6px rgba(139, 92, 246, .55);
      color: #FFFFFF;
    }
    .btn-primary::before {
      content: "";
      position: absolute;
      inset: 0;
      background: radial-gradient(140px circle at var(--mx, 50%) var(--my, 50%), rgba(255, 255, 255, .28), transparent 65%);
      opacity: 0;
      transition: opacity .2s ease;
      pointer-events: none;
    }
    .btn-primary:hover::before { opacity: 1; }
    .btn-sm { padding: 6px 11px; font-size: 12px; border-radius: 9px; }

    /* Error & Empty & Skeleton States */
    .error-banner {
      display: none;
      align-items: flex-start;
      gap: 10px;
      padding: 13px 16px;
      border-radius: var(--radius-md);
      background: linear-gradient(145deg, rgba(251, 113, 133, .16), rgba(251, 113, 133, .05));
      border: 1px solid rgba(251, 113, 133, .45);
      color: #FFE4E6;
      font-size: 13px;
      backdrop-filter: blur(16px);
      -webkit-backdrop-filter: blur(16px);
    }
    .error-banner.visible { display: flex; }
    .error-banner strong { color: var(--negative); font-family: var(--font-mono); font-size: 12px; }

    .empty-state {
      padding: 28px 18px;
      text-align: center;
      color: var(--text-dim);
      font-size: 13px;
      border: 1px dashed rgba(255, 255, 255, .14);
      border-radius: var(--radius-md);
      background: rgba(255, 255, 255, .015);
    }

    .skeleton-grid {
      display: none;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 12px;
    }
    .skeleton-grid.active { display: grid; }
    .skel {
      height: 76px;
      border-radius: var(--radius-md);
      background: linear-gradient(120deg, rgba(255, 255, 255, .04) 25%, rgba(167, 139, 250, .14) 50%, rgba(255, 255, 255, .04) 75%);
      background-size: 200% 100%;
      animation: skelPulse 1.4s ease-in-out infinite;
      border: 1px solid rgba(255, 255, 255, .08);
    }
    @keyframes skelPulse {
      0%   { opacity: .45; }
      50%  { opacity: .95; }
      100% { opacity: .45; }
    }

    /* KPI Cards */
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 12px;
      min-width: 0;
    }
    .kpi-grid-5 {
      grid-template-columns: repeat(5, minmax(0, 1fr));
    }
    @media (max-width: 1220px) {
      .kpi-grid-5 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    }
    @media (max-width: 720px) {
      .kpi-grid, .kpi-grid-5 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }
    @media (max-width: 390px) {
      .kpi-grid, .kpi-grid-5 { grid-template-columns: minmax(0, 1fr); }
    }
    .kpi-card {
      position: relative;
      padding: 13px 14px;
      border-radius: var(--radius-md);
      background: linear-gradient(145deg, rgba(255, 255, 255, .055), rgba(255, 255, 255, .018));
      border: 1px solid var(--glass-border);
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, .14);
      min-width: 0;
      transition: transform .18s ease, border-color .18s ease;
    }
    .kpi-card:hover {
      transform: translateY(-2px);
      border-color: rgba(167, 139, 250, .42);
    }
    .kpi-label {
      display: flex;
      align-items: center;
      justify-content: space-between;
      font-size: 11px;
      font-weight: 500;
      color: var(--text-dim);
      margin-bottom: 6px;
    }
    .kpi-val {
      font-family: var(--font-mono);
      font-variant-numeric: tabular-nums;
      font-size: clamp(15px, 1.4vw, 19px);
      font-weight: 700;
      color: var(--text);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      cursor: help;
    }
    .kpi-val.pos { color: var(--positive); }
    .kpi-val.purple { color: var(--purple-400); }
    .kpi-sub {
      margin-top: 3px;
      font-family: var(--font-mono);
      font-size: 11px;
      color: var(--text-dim);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    /* Tables */
    .table-wrap {
      width: 100%;
      max-height: 360px;
      overflow: auto;
      border-radius: var(--radius-md);
      border: 1px solid var(--glass-border);
      background: rgba(6, 4, 12, .65);
    }
    table {
      width: 100%;
      border-collapse: collapse;
      font-family: var(--font-mono);
      font-variant-numeric: tabular-nums;
      font-size: 12px;
      text-align: right;
    }
    th, td {
      padding: 9px 11px;
      border-bottom: 1px solid rgba(255, 255, 255, .06);
      white-space: nowrap;
    }
    th:first-child, td:first-child { text-align: left; }
    thead th {
      position: sticky;
      top: 0;
      z-index: 2;
      background: rgba(16, 10, 32, .94);
      color: var(--purple-400);
      font-family: var(--font-sans);
      font-size: 11px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: .04em;
      backdrop-filter: blur(12px);
      -webkit-backdrop-filter: blur(12px);
    }
    tbody tr:hover { background: rgba(139, 92, 246, .10); }
    th.sortable { cursor: pointer; user-select: none; }
    th.sortable:hover { color: var(--text); }

    .badge {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-family: var(--font-sans);
      font-size: 10.5px;
      font-weight: 600;
    }
    .badge-reg { background: rgba(255, 255, 255, .07); color: var(--text-dim); }
    .badge-stub { background: rgba(251, 191, 36, .18); color: var(--warning); border: 1px solid rgba(251, 191, 36, .35); }
    .badge-opt { background: rgba(52, 211, 153, .18); color: var(--positive); border: 1px solid rgba(52, 211, 153, .40); }

    /* Charts */
    .chart-box {
      position: relative;
      width: 100%;
      border-radius: var(--radius-md);
      border: 1px solid rgba(255, 255, 255, .09);
      background: rgba(6, 4, 13, .62);
      padding: 12px 12px 8px;
      min-width: 0;
    }
    .chart-header {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      margin-bottom: 6px;
      font-size: 12px;
      color: var(--text-dim);
    }
    .legend {
      display: inline-flex;
      flex-wrap: wrap;
      gap: 12px;
      font-size: 11px;
    }
    .legend span { display: inline-flex; align-items: center; gap: 5px; }
    .legend i { width: 10px; height: 3px; border-radius: 2px; display: inline-block; }
    svg.chart { width: 100%; height: auto; display: block; overflow: visible; }

    /* Collapsible JSON with syntax highlighting */
    details.json-drawer {
      border-radius: var(--radius-md);
      border: 1px solid var(--glass-border);
      background: rgba(6, 4, 12, .65);
      overflow: hidden;
    }
    details.json-drawer summary {
      padding: 10px 14px;
      cursor: pointer;
      font-size: 12.5px;
      font-weight: 600;
      color: var(--text-dim);
      list-style: none;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }
    details.json-drawer summary:hover { color: var(--text); }
    pre.json-code {
      margin: 0;
      padding: 12px 14px;
      max-height: 320px;
      overflow: auto;
      font-family: var(--font-mono);
      font-size: 12px;
      line-height: 1.5;
      border-top: 1px solid rgba(255, 255, 255, .07);
    }
    .jk { color: var(--purple-400); }
    .js { color: var(--positive); }
    .jn { color: var(--warning); }
    .jb { color: var(--magenta); }

    /* Progress Bar */
    .progress-track {
      display: none;
      height: 6px;
      width: 100%;
      border-radius: 999px;
      background: rgba(255, 255, 255, .07);
      overflow: hidden;
      margin-top: 12px;
    }
    .progress-track.active { display: block; }
    .progress-fill {
      height: 100%;
      width: 45%;
      border-radius: 999px;
      background: linear-gradient(90deg, var(--purple-500), var(--magenta));
      animation: indet 1.1s ease-in-out infinite alternate;
      will-change: transform;
    }
    @keyframes indet {
      0%   { transform: translateX(-20%); }
      100% { transform: translateX(140%); }
    }

    /* Order-book editor inputs */
    .ob-input { padding: 6px 8px; font-size: 12px; min-width: 82px; }

    @media (prefers-reduced-motion: reduce) {
      .orb, .skel, .progress-fill { animation: none !important; }
      .glass-panel, .btn, .pill, .kpi-card, .tab-btn { transition: none !important; }
    }
  </style>
</head>
<body>
  <!-- Hidden SVG defs for optional non-text liquid gloss filter -->
  <svg width="0" height="0" style="position:absolute" aria-hidden="true">
    <defs>
      <filter id="liquid-refract" x="-10%" y="-10%" width="120%" height="120%">
        <feTurbulence type="fractalNoise" baseFrequency="0.025" numOctaves="2" seed="7" result="noise" />
        <feDisplacementMap in="SourceGraphic" in2="noise" scale="6" xChannelSelector="R" yChannelSelector="G" />
      </filter>
    </defs>
  </svg>

  <div class="ambient-stage" aria-hidden="true">
    <div class="orb orb-1"></div>
    <div class="orb orb-2"></div>
    <div class="orb orb-3"></div>
  </div>

  <main class="shell">
    <!-- Header -->
    <header class="glass-panel header">
      <div class="brand">
        <div class="brand-icon" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
            <path d="M12 2L20 7V17L12 22L4 17V7L12 2Z" stroke="#EDE9FE" stroke-width="1.7"/>
            <path d="M12 2V22M4 7L20 17M20 7L4 17" stroke="#A78BFA" stroke-width="1.2" opacity=".8"/>
          </svg>
        </div>
        <div class="brand-text">
          <h1>Yubi Bond Engine</h1>
          <p>Yubi High-Precision Bond Pricing &bull; Decimal(50) + Vectorized Fast Path</p>
        </div>
      </div>
      <div class="header-actions">
        <button id="health-pill" type="button" class="pill" aria-label="Check API health status" title="Click to re-check /health">
          <span id="health-dot" class="status-dot"></span>
          <span id="health-label">Checking /health...</span>
        </button>
        <a id="docs-link" class="pill" href="/docs" target="_blank" rel="noopener" aria-label="Open FastAPI Swagger documentation">
          <span>API Docs</span>
          <span style="color:var(--purple-400)">&#8599;</span>
        </a>
      </div>
    </header>

    <!-- Segmented Tabs -->
    <nav class="tabs-bar" role="tablist" aria-label="Engine Modules">
      <button id="tab-pricer" class="tab-btn" role="tab" aria-selected="true" aria-controls="panel-pricer" tabindex="0">Pricer</button>
      <button id="tab-batch" class="tab-btn" role="tab" aria-selected="false" aria-controls="panel-batch" tabindex="-1">Batch</button>
      <button id="tab-elasticity" class="tab-btn" role="tab" aria-selected="false" aria-controls="panel-elasticity" tabindex="-1">Elasticity</button>
    </nav>

    <!-- TAB 1: PRICER -->
    <section id="panel-pricer" class="tab-panel" role="tabpanel" aria-labelledby="tab-pricer">
      <div class="pricer-grid">
        <form id="pricer-form" class="glass-panel panel-pad" novalidate>
          <div class="section-title">
            <span>Bond Term Sheet</span>
            <button id="load-sample-bond" type="button" class="btn btn-sm">Load sample bond</button>
          </div>

          <div class="group-label">Instrument</div>
          <div class="form-2col">
            <div class="field">
              <label for="b_id">ISIN / ID</label>
              <input id="b_id" type="text" value="IN0020240019" required />
              <span id="err-b_id" class="field-err"></span>
            </div>
            <div class="field">
              <label for="b_face">Face Value</label>
              <input id="b_face" type="text" inputmode="decimal" value="1000" required />
              <span id="err-b_face" class="field-err"></span>
            </div>
            <div class="field">
              <label for="b_cpn">Coupon Rate (dec)</label>
              <input id="b_cpn" type="text" inputmode="decimal" value="0.0718" required />
              <span id="err-b_cpn" class="field-err"></span>
            </div>
            <div class="field">
              <label for="b_freq">Frequency</label>
              <select id="b_freq">
                <option value="2" selected>Semi-Annual (2)</option>
                <option value="1">Annual (1)</option>
                <option value="4">Quarterly (4)</option>
                <option value="12">Monthly (12)</option>
                <option value="0">Zero-Coupon (0)</option>
              </select>
            </div>
            <div class="field">
              <label for="b_input_mode">Solve From</label>
              <select id="b_input_mode">
                <option value="ytm" selected>Yield to Maturity (YTM)</option>
                <option value="clean">Clean Market Price</option>
                <option value="dirty">Dirty Market Price</option>
              </select>
            </div>
            <div class="field">
              <label for="b_quote" id="b_quote_label">YTM (dec)</label>
              <input id="b_quote" type="text" inputmode="decimal" value="0.0695" required />
              <span id="err-b_quote" class="field-err"></span>
            </div>
          </div>

          <div class="group-label">Dates</div>
          <div class="form-2col">
            <div class="field">
              <label for="b_issue">Issue Date</label>
              <input id="b_issue" type="date" value="2023-08-14" required />
              <span id="err-b_issue" class="field-err"></span>
            </div>
            <div class="field">
              <label for="b_mat">Maturity Date</label>
              <input id="b_mat" type="date" value="2033-08-14" required />
              <span id="err-b_mat" class="field-err"></span>
            </div>
            <div class="field">
              <label for="b_settle">Settlement Date</label>
              <input id="b_settle" type="date" value="2025-04-15" required />
              <span id="err-b_settle" class="field-err"></span>
            </div>
            <div class="field">
              <label for="b_exdays">Ex-Coupon Days</label>
              <input id="b_exdays" type="number" min="0" step="1" value="7" />
            </div>
          </div>

          <div class="group-label">Conventions &amp; Optional Call</div>
          <div class="form-2col">
            <div class="field">
              <label for="b_dcc">Day Count</label>
              <select id="b_dcc">
                <option value="ACT/365F" selected>ACT/365F</option>
                <option value="ACT/ACT_ICMA">ACT/ACT ICMA</option>
                <option value="ACT/ACT_ISDA">ACT/ACT ISDA</option>
                <option value="30/360_US">30/360 US</option>
                <option value="30E/360">30E/360</option>
                <option value="ACT/360">ACT/360</option>
              </select>
            </div>
            <div class="field">
              <label for="b_bdc">Business Day Roll</label>
              <select id="b_bdc">
                <option value="MODIFIED_FOLLOWING" selected>Modified Following</option>
                <option value="FOLLOWING">Following</option>
                <option value="PRECEDING">Preceding</option>
                <option value="UNADJUSTED">Unadjusted</option>
              </select>
            </div>
            <div class="field">
              <label for="b_cal">Holiday Calendar</label>
              <select id="b_cal">
                <option value="INDIA_NSE" selected>INDIA_NSE</option>
                <option value="WEEKEND">WEEKEND</option>
              </select>
            </div>
            <div class="field">
              <label for="b_stub">Stub Rule</label>
              <select id="b_stub">
                <option value="AUTO" selected>AUTO</option>
                <option value="SHORT_FIRST">SHORT_FIRST</option>
                <option value="LONG_FIRST">LONG_FIRST</option>
                <option value="SHORT_LAST">SHORT_LAST</option>
                <option value="LONG_LAST">LONG_LAST</option>
              </select>
            </div>
            <div class="field">
              <label for="b_call_date">Call Date (optional)</label>
              <input id="b_call_date" type="date" value="" />
            </div>
            <div class="field">
              <label for="b_call_px">Call Price (% par)</label>
              <input id="b_call_px" type="text" inputmode="decimal" value="102" />
            </div>
          </div>

          <div class="btn-row">
            <button id="btn-price-run" type="submit" class="btn btn-primary">Price Bond</button>
          </div>
        </form>

        <div class="stack" aria-live="polite">
          <div id="price-error" class="error-banner" role="alert"></div>

          <div id="price-skeleton" class="skeleton-grid" aria-hidden="true">
            <div class="skel"></div><div class="skel"></div><div class="skel"></div><div class="skel"></div>
            <div class="skel"></div><div class="skel"></div><div class="skel"></div><div class="skel"></div>
          </div>

          <div id="price-results" class="stack">
            <div id="kpi-grid" class="kpi-grid">
              <div class="kpi-card"><div class="kpi-label">Clean Price</div><div class="kpi-val pos" id="k_clean">—</div><div class="kpi-sub" id="k_clean_pct">% of par: —</div></div>
              <div class="kpi-card"><div class="kpi-label">Dirty Price</div><div class="kpi-val" id="k_dirty">—</div><div class="kpi-sub" id="k_pv_chk">Exact PV sum</div></div>
              <div class="kpi-card"><div class="kpi-label">Accrued Interest</div><div class="kpi-val" id="k_accrued">—</div><div class="kpi-sub" id="k_ex_flag">Cum-coupon</div></div>
              <div class="kpi-card"><div class="kpi-label">YTM</div><div class="kpi-val purple" id="k_ytm">—</div><div class="kpi-sub" id="k_ytw">YTW: n/a</div></div>
              <div class="kpi-card"><div class="kpi-label">Mod. Duration</div><div class="kpi-val" id="k_mod">—</div><div class="kpi-sub" id="k_mod_fd">FD diff: —</div></div>
              <div class="kpi-card"><div class="kpi-label">Macaulay</div><div class="kpi-val" id="k_mac">—</div><div class="kpi-sub">Years</div></div>
              <div class="kpi-card"><div class="kpi-label">Convexity</div><div class="kpi-val" id="k_conv">—</div><div class="kpi-sub" id="k_conv_fd">FD diff: —</div></div>
              <div class="kpi-card"><div class="kpi-label">DV01</div><div class="kpi-val" id="k_dv01">—</div><div class="kpi-sub">Per 1bp move</div></div>
            </div>

            <div class="glass-panel panel-pad lift">
              <div class="chart-header">
                <strong style="color:var(--text)">Price vs. Yield Curve</strong>
                <div class="legend">
                  <span><i style="background:var(--purple-400)"></i>Dirty Price(y)</span>
                  <span><i style="background:var(--positive)"></i>Current Point</span>
                </div>
              </div>
              <div class="chart-box">
                <svg id="py-chart" class="chart" viewBox="0 0 680 210" aria-label="Price versus Yield Curve"></svg>
              </div>
            </div>

            <div class="glass-panel panel-pad">
              <div class="section-title">
                <span>Cash-Flow Schedule</span>
                <div style="display:flex;gap:8px;flex-wrap:wrap">
                  <button id="btn-copy-json" type="button" class="btn btn-sm">Copy JSON</button>
                  <button id="btn-dl-csv" type="button" class="btn btn-sm">Download CSV</button>
                </div>
              </div>
              <div class="table-wrap">
                <table id="cf-table" aria-label="Cash-flow schedule">
                  <thead>
                    <tr>
                      <th>Period</th>
                      <th>Accrual Start</th>
                      <th>Accrual End</th>
                      <th>Payment Date</th>
                      <th>Coupon</th>
                      <th>Principal</th>
                      <th>Total</th>
                      <th>Type</th>
                    </tr>
                  </thead>
                  <tbody id="cf-tbody">
                    <tr><td colspan="8" style="text-align:center;color:var(--text-dim)">Run Price Bond to view schedule.</td></tr>
                  </tbody>
                </table>
              </div>
            </div>

            <details class="json-drawer">
              <summary><span>Raw JSON Response (Syntax Highlighted)</span><span style="color:var(--purple-400)">Toggle</span></summary>
              <pre id="price-json-pre" class="json-code">{}</pre>
            </details>
          </div>
        </div>
      </div>
    </section>

    <!-- TAB 2: BATCH -->
    <section id="panel-batch" class="tab-panel" role="tabpanel" aria-labelledby="tab-batch" hidden>
      <div class="stack">
        <div class="glass-panel panel-pad">
          <div class="section-title">
            <span>High-Throughput Batch Pricer (/batch)</span>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button id="btn-load-batch-sample" type="button" class="btn btn-sm">Load sample portfolio</button>
              <label class="btn btn-sm" for="batch-file-input" style="margin:0">Upload JSON/CSV
                <input id="batch-file-input" type="file" accept=".json,.csv,.txt" style="display:none" />
              </label>
            </div>
          </div>

          <div class="form-2col" style="margin-bottom:12px">
            <div class="field">
              <label for="batch-mode">Execution Mode</label>
              <select id="batch-mode">
                <option value="fast" selected>Fast Path (Vectorized NumPy)</option>
                <option value="reference">Reference Path (Pure Decimal)</option>
              </select>
            </div>
            <div class="field">
              <label for="batch-settle">Default Settlement Date</label>
              <input id="batch-settle" type="date" value="2025-04-15" />
            </div>
          </div>

          <div class="field">
            <label for="batch-input">Portfolio Payload (JSON or CSV: bond_id,face_value,coupon_rate,frequency,issue_date,maturity_date,day_count,calendar_id,ytm)</label>
            <textarea id="batch-input" rows="7" spellcheck="false"></textarea>
          </div>

          <div class="btn-row">
            <button id="btn-batch-run" type="button" class="btn btn-primary">Run Batch</button>
            <button id="btn-batch-csv" type="button" class="btn">Download Results CSV</button>
          </div>
          <div id="batch-progress" class="progress-track" aria-hidden="true"><div class="progress-fill"></div></div>
        </div>

        <div id="batch-error" class="error-banner" role="alert"></div>

        <div class="kpi-grid" aria-live="polite">
          <div class="kpi-card"><div class="kpi-label">Bonds Priced</div><div class="kpi-val" id="bt-count">0</div><div class="kpi-sub" id="bt-mode">Mode: —</div></div>
          <div class="kpi-card"><div class="kpi-label">Round-Trip Time</div><div class="kpi-val purple" id="bt-time">—</div><div class="kpi-sub">Milliseconds</div></div>
          <div class="kpi-card"><div class="kpi-label">Throughput</div><div class="kpi-val pos" id="bt-tput">—</div><div class="kpi-sub">Bonds / sec</div></div>
          <div class="kpi-card"><div class="kpi-label">SHA-256 Checksum</div><div class="kpi-val" id="bt-sha">—</div><div class="kpi-sub">Deterministic digest</div></div>
        </div>

        <div class="glass-panel panel-pad">
          <div class="section-title">
            <span>Batch Results (Click headers to sort)</span>
          </div>
          <div class="table-wrap">
            <table id="batch-table" aria-label="Batch pricing results">
              <thead>
                <tr>
                  <th class="sortable" data-col="bond_id">Bond ID</th>
                  <th class="sortable" data-col="ytm">YTM</th>
                  <th class="sortable" data-col="clean_price">Clean Price</th>
                  <th class="sortable" data-col="dirty_price">Dirty Price</th>
                  <th class="sortable" data-col="accrued_interest">Accrued</th>
                  <th class="sortable" data-col="clean_price_pct">Clean %</th>
                  <th class="sortable" data-col="modified_duration">Mod Dur</th>
                  <th class="sortable" data-col="macaulay_duration">Mac Dur</th>
                  <th class="sortable" data-col="convexity">Convexity</th>
                  <th class="sortable" data-col="dv01">DV01</th>
                </tr>
              </thead>
              <tbody id="batch-tbody">
                <tr><td colspan="10" style="text-align:center;color:var(--text-dim)">Load sample portfolio or paste JSON/CSV and click Run Batch.</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>

    <!-- TAB 3: ELASTICITY -->
    <section id="panel-elasticity" class="tab-panel" role="tabpanel" aria-labelledby="tab-elasticity" hidden>
      <div class="elasticity-grid">
        <div class="glass-panel panel-pad">
          <div class="section-title">
            <span>Order-Book Demand Optimizer</span>
            <button id="btn-load-ob-sample" type="button" class="btn btn-sm">Load sample</button>
          </div>

          <div class="form-2col">
            <div class="field">
              <label for="e_model">Demand Model</label>
              <select id="e_model">
                <option value="LOGIT" selected>LOGIT (interior |e|=1)</option>
                <option value="SEMI_LOG">SEMI_LOG (exponential)</option>
                <option value="LINEAR">LINEAR</option>
                <option value="CONSTANT_ELASTICITY">CONSTANT_ELASTICITY</option>
              </select>
            </div>
            <div class="field">
              <label for="e_tgt">Target Price</label>
              <input id="e_tgt" type="text" inputmode="decimal" value="100.0" />
            </div>
          </div>

          <div class="section-title" style="margin-top:16px">
            <span style="font-size:13px">Order Book</span>
            <div style="display:flex;gap:6px">
              <button id="btn-ob-mode-table" type="button" class="btn btn-sm" style="border-color:var(--purple-400)">Table Mode</button>
              <button id="btn-ob-mode-json" type="button" class="btn btn-sm">JSON Mode</button>
            </div>
          </div>

          <div id="ob-table-wrap">
            <div class="table-wrap" style="max-height:260px">
              <table id="ob-table" aria-label="Editable order book">
                <thead>
                  <tr><th>Price</th><th>Quantity</th><th style="text-align:right">Action</th></tr>
                </thead>
                <tbody id="ob-tbody"></tbody>
              </table>
            </div>
            <button id="btn-ob-add" type="button" class="btn btn-sm" style="margin-top:10px">+ Add Row</button>
          </div>

          <div id="ob-json-wrap" style="display:none">
            <textarea id="ob-json-text" rows="8" spellcheck="false"></textarea>
          </div>

          <div class="btn-row">
            <button id="btn-el-run" type="button" class="btn btn-primary">Optimize Proceeds</button>
          </div>
        </div>

        <div class="stack" aria-live="polite">
          <div id="el-error" class="error-banner" role="alert"></div>

          <div class="kpi-grid kpi-grid-5">
            <div class="kpi-card"><div class="kpi-label">e(P)</div><div class="kpi-val" id="ek-ep">—</div><div class="kpi-sub">At target price</div></div>
            <div class="kpi-card"><div class="kpi-label">Optimal P*</div><div class="kpi-val pos" id="ek-pstar">—</div><div class="kpi-sub" id="ek-maxrev">Max Rev: —</div></div>
            <div class="kpi-card"><div class="kpi-label">|e(P*)|</div><div class="kpi-val purple" id="ek-eopt">—</div><div class="kpi-sub" id="ek-int">Unit condition</div></div>
            <div class="kpi-card"><div class="kpi-label">R&sup2;</div><div class="kpi-val" id="ek-r2">—</div><div class="kpi-sub">Goodness of fit</div></div>
            <div class="kpi-card"><div class="kpi-label">RMSE</div><div class="kpi-val" id="ek-rmse">—</div><div class="kpi-sub">Quantity error</div></div>
          </div>

          <div class="glass-panel panel-pad lift">
            <div class="chart-header">
              <strong style="color:var(--text)">Demand Q(P) &amp; Revenue R(P) Curves</strong>
              <div class="legend">
                <span><i style="background:var(--purple-400)"></i>Fitted Q(P)</span>
                <span><i style="background:var(--magenta)"></i>Order Book</span>
                <span><i style="background:var(--positive)"></i>Revenue R(P)</span>
                <span><i style="background:var(--warning)"></i>Target P / Opt P*</span>
              </div>
            </div>
            <div class="chart-box">
              <svg id="elasticity-chart" class="chart" viewBox="0 0 680 250" aria-label="Demand and Revenue Elasticity Chart"></svg>
            </div>
          </div>

          <div class="glass-panel panel-pad">
            <div class="section-title"><span>Sensitivity Grid</span></div>
            <div class="table-wrap" style="max-height:260px">
              <table id="el-sens-table" aria-label="Price elasticity sensitivity table">
                <thead>
                  <tr>
                    <th>Price</th>
                    <th>Demand Q(P)</th>
                    <th>Revenue R(P)</th>
                    <th>Elasticity e(P)</th>
                    <th>Marginal Rev</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody id="el-sens-tbody">
                  <tr><td colspan="6" style="text-align:center;color:var(--text-dim)">Run Optimize Proceeds to inspect sensitivity.</td></tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </section>
  </main>

  <script>
    (function () {
      const reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      const $ = (id) => document.getElementById(id);

      // Cursor specular highlight tracking via rAF (no layout thrashing)
      let pointerRaf = null;
      document.addEventListener('pointermove', (ev) => {
        const target = ev.target && ev.target.closest ? ev.target.closest('.glass-panel, .btn-primary') : null;
        if (!target || pointerRaf) return;
        const x = ev.clientX;
        const y = ev.clientY;
        pointerRaf = requestAnimationFrame(() => {
          pointerRaf = null;
          const rect = target.getBoundingClientRect();
          target.style.setProperty('--mx', (x - rect.left).toFixed(1) + 'px');
          target.style.setProperty('--my', (y - rect.top).toFixed(1) + 'px');
        });
      }, { passive: true });

      // Formatting & Decimal tooltip helper
      function fmtDec(strVal, digits) {
        if (strVal === null || strVal === undefined || strVal === '') return '—';
        const n = Number(strVal);
        if (!Number.isFinite(n)) return String(strVal);
        return n.toLocaleString(undefined, { minimumFractionDigits: digits, maximumFractionDigits: digits });
      }

      function setKpi(el, exactStr, digits) {
        if (!el) return;
        if (exactStr === null || exactStr === undefined || exactStr === '') {
          el.textContent = '—';
          el.removeAttribute('title');
          return;
        }
        el.title = 'Exact Decimal: ' + exactStr;
        const target = Number(exactStr);
        if (reducedMotion || !Number.isFinite(target)) {
          el.textContent = fmtDec(exactStr, digits);
          return;
        }
        const prev = Number(el.dataset.numVal || '0');
        el.dataset.numVal = String(target);
        const start = performance.now();
        const dur = 320;
        function step(now) {
          const t = Math.min(1, (now - start) / dur);
          const eased = 1 - Math.pow(1 - t, 3);
          const cur = prev + (target - prev) * eased;
          el.textContent = cur.toLocaleString(undefined, { minimumFractionDigits: digits, maximumFractionDigits: digits });
          if (t < 1) requestAnimationFrame(step);
          else el.textContent = fmtDec(exactStr, digits);
        }
        requestAnimationFrame(step);
      }

      function highlightJson(obj) {
        const raw = JSON.stringify(obj, null, 2)
          .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
        return raw.replace(
          /("(\\u[a-zA-Z0-9]{4}|\\[^u]|[^\\"])*"(\s*:)?|\b(true|false|null)\b|-?\d+(?:\.\d*)?(?:[eE][+-]?\d+)?)/g,
          (m) => {
            if (/^"/.test(m)) {
              return /:$/.test(m) ? '<span class="jk">' + m + '</span>' : '<span class="js">' + m + '</span>';
            }
            if (/true|false|null/.test(m)) return '<span class="jb">' + m + '</span>';
            return '<span class="jn">' + m + '</span>';
          }
        );
      }

      function showBanner(el, errObj) {
        const msg = errObj.message || (Array.isArray(errObj.detail) ? errObj.detail.map(d => (d.loc ? d.loc.join('.') + ': ' : '') + d.msg).join('; ') : JSON.stringify(errObj));
        const code = errObj.error || 'RequestError';
        el.innerHTML =
          '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" style="flex-shrink:0;margin-top:2px"><circle cx="12" cy="12" r="10" stroke="#FB7185" stroke-width="2"/><path d="M12 7v6M12 16.5v.5" stroke="#FB7185" stroke-width="2" stroke-linecap="round"/></svg>' +
          '<div><strong>' + code + '</strong><div>' + msg.replace(/</g, '&lt;') + '</div></div>';
        el.classList.add('visible');
      }
      function clearBanner(el) {
        el.classList.remove('visible');
        el.innerHTML = '';
      }

      // 1. Health Check
      async function checkHealth() {
        const dot = $('health-dot');
        const lbl = $('health-label');
        try {
          const r = await fetch('/health');
          const d = await r.json();
          if (r.ok && d.status === 'ok') {
            dot.className = 'status-dot ok';
            lbl.textContent = 'Healthy v' + d.version + ' • ' + (d.calendars ? d.calendars.length : 0) + ' calendars';
          } else {
            dot.className = 'status-dot err';
            lbl.textContent = 'Degraded';
          }
        } catch (_) {
          dot.className = 'status-dot err';
          lbl.textContent = 'Unreachable';
        }
      }
      $('health-pill').addEventListener('click', checkHealth);

      // 2. Accessible Tabs
      const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
      const panels = Array.from(document.querySelectorAll('[role="tabpanel"]'));
      function activateTab(tab) {
        tabs.forEach((t) => {
          const on = t === tab;
          t.setAttribute('aria-selected', on ? 'true' : 'false');
          t.tabIndex = on ? 0 : -1;
        });
        panels.forEach((p) => {
          p.hidden = p.id !== tab.getAttribute('aria-controls');
        });
      }
      tabs.forEach((tab, idx) => {
        tab.addEventListener('click', () => activateTab(tab));
        tab.addEventListener('keydown', (e) => {
          if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
            e.preventDefault();
            const next = e.key === 'ArrowRight' ? (idx + 1) % tabs.length : (idx - 1 + tabs.length) % tabs.length;
            tabs[next].focus();
            activateTab(tabs[next]);
          }
        });
      });

      // 3. Pricer Tab
      let lastPricePayload = null;
      const sampleBonds = [
        {
          id: 'IN0020240019', face: '1000', cpn: '0.0718', freq: '2', mode: 'ytm', quote: '0.0695',
          issue: '2023-08-14', mat: '2033-08-14', settle: '2025-04-15', exdays: '7',
          dcc: 'ACT/365F', bdc: 'MODIFIED_FOLLOWING', cal: 'INDIA_NSE', stub: 'AUTO', callDate: '', callPx: '102'
        },
        {
          id: 'YUBI_CALL_2030', face: '100', cpn: '0.0875', freq: '2', mode: 'ytm', quote: '0.0740',
          issue: '2024-01-15', mat: '2030-01-15', settle: '2025-04-15', exdays: '0',
          dcc: 'ACT/ACT_ICMA', bdc: 'MODIFIED_FOLLOWING', cal: 'INDIA_NSE', stub: 'AUTO', callDate: '2027-01-15', callPx: '102'
        },
        {
          id: 'STUB_SHORT_FIRST', face: '100', cpn: '0.0650', freq: '4', mode: 'ytm', quote: '0.0640',
          issue: '2024-11-10', mat: '2028-09-30', settle: '2025-04-15', exdays: '0',
          dcc: '30E/360', bdc: 'MODIFIED_FOLLOWING', cal: 'WEEKEND', stub: 'SHORT_FIRST', callDate: '', callPx: '102'
        }
      ];
      let sampleIdx = 0;

      $('b_freq').addEventListener('change', () => {
        if ($('b_freq').value === '0') $('b_cpn').value = '0';
      });

      $('b_input_mode').addEventListener('change', () => {
        const m = $('b_input_mode').value;
        $('b_quote_label').textContent = m === 'ytm' ? 'YTM (dec)' : (m === 'clean' ? 'Clean Price' : 'Dirty Price');
      });

      $('load-sample-bond').addEventListener('click', () => {
        sampleIdx = (sampleIdx + 1) % sampleBonds.length;
        const s = sampleBonds[sampleIdx];
        $('b_id').value = s.id;
        $('b_face').value = s.face;
        $('b_cpn').value = s.cpn;
        $('b_freq').value = s.freq;
        $('b_input_mode').value = s.mode;
        $('b_quote_label').textContent = 'YTM (dec)';
        $('b_quote').value = s.quote;
        $('b_issue').value = s.issue;
        $('b_mat').value = s.mat;
        $('b_settle').value = s.settle;
        $('b_exdays').value = s.exdays;
        $('b_dcc').value = s.dcc;
        $('b_bdc').value = s.bdc;
        $('b_cal').value = s.cal;
        $('b_stub').value = s.stub;
        $('b_call_date').value = s.callDate;
        $('b_call_px').value = s.callPx;
        runPrice();
      });

      function validatePricerForm() {
        let ok = true;
        const setErr = (id, msg) => {
          const inp = $(id);
          const err = $('err-' + id);
          if (msg) {
            inp.classList.add('invalid');
            if (err) err.textContent = msg;
            ok = false;
          } else {
            inp.classList.remove('invalid');
            if (err) err.textContent = '';
          }
        };
        setErr('b_id', $('b_id').value.trim() ? '' : 'Required');
        const face = Number($('b_face').value);
        setErr('b_face', Number.isFinite(face) && face > 0 ? '' : 'Must be > 0');
        const cpn = Number($('b_cpn').value);
        setErr('b_cpn', Number.isFinite(cpn) && cpn >= 0 ? '' : 'Must be >= 0');
        const q = Number($('b_quote').value);
        setErr('b_quote', Number.isFinite(q) ? '' : 'Invalid number');
        const iss = $('b_issue').value;
        const mat = $('b_mat').value;
        const stl = $('b_settle').value;
        setErr('b_mat', mat > iss ? '' : 'Must follow issue date');
        setErr('b_settle', (stl >= iss && stl < mat) ? '' : 'Must be in [issue, maturity)');
        return ok;
      }

      function renderPriceYieldSvg(data, freq) {
        const svg = $('py-chart');
        if (!data || !data.cash_flows || !data.cash_flows.length) {
          svg.innerHTML = '';
          return;
        }
        const y0 = Number(data.ytm);
        const m = freq === 0 ? 1 : freq;
        const cfs = data.cash_flows;
        const settleDt = new Date(data.settlement_date + 'T00:00:00Z');

        let exponents = [];
        let amounts = [];
        if (freq === 0) {
          for (const cf of cfs) {
            const endDt = new Date(cf.accrual_end + 'T00:00:00Z');
            const yrs = Math.max(1e-6, (endDt - settleDt) / (86400000 * 365));
            exponents.push(yrs);
            amounts.push(Number(cf.total_amount));
          }
        } else {
          const c0 = Number(cfs[0].coupon_amount);
          const ai = Number(data.accrued_interest);
          let rem = 1.0;
          if (c0 > 0) {
            rem = ai >= 0 ? Math.max(0, 1 - ai / c0) : Math.min(1, -ai / c0);
          }
          for (let i = 0; i < cfs.length; i++) {
            exponents.push(rem + i);
            amounts.push(i === 0 && data.is_ex_coupon ? Number(cfs[i].principal_amount) : Number(cfs[i].total_amount));
          }
        }

        const evalP = (y) => {
          const base = 1 + y / m;
          if (base <= 0) return NaN;
          let sum = 0;
          for (let i = 0; i < amounts.length; i++) sum += amounts[i] * Math.pow(base, -exponents[i]);
          return sum;
        };

        // Calibrate slight stub/convention vertical offset so curve intersects exact API dirty_price at y0
        const rawAtY0 = evalP(y0);
        const exactDirty = Number(data.dirty_price);
        const offset = Number.isFinite(rawAtY0) ? (exactDirty - rawAtY0) : 0;

        const minY = Math.max(-m * 0.45, y0 - 0.04);
        const maxY = y0 + 0.04;
        const pts = [];
        const steps = 36;
        for (let i = 0; i <= steps; i++) {
          const y = minY + (maxY - minY) * (i / steps);
          const p = evalP(y) + offset;
          if (Number.isFinite(p)) pts.push({ y, p });
        }
        if (pts.length < 2) return;

        const W = 680, H = 210, padL = 58, padR = 20, padT = 18, padB = 30;
        const pVals = pts.map(d => d.p);
        const pMin = Math.min(...pVals), pMax = Math.max(...pVals);
        const pSpan = Math.max(1e-6, pMax - pMin);
        const sx = (y) => padL + ((y - minY) / (maxY - minY)) * (W - padL - padR);
        const sy = (p) => padT + (1 - (p - (pMin - pSpan * 0.08)) / (pSpan * 1.16)) * (H - padT - padB);

        const pathD = pts.map((pt, idx) => (idx === 0 ? 'M' : 'L') + sx(pt.y).toFixed(1) + ',' + sy(pt.p).toFixed(1)).join(' ');
        const areaD = pathD + ` L${sx(pts[pts.length - 1].y).toFixed(1)},${(H - padB).toFixed(1)} L${sx(pts[0].y).toFixed(1)},${(H - padB).toFixed(1)} Z`;

        let grid = '';
        for (let g = 0; g <= 4; g++) {
          const gy = padT + ((H - padT - padB) * g) / 4;
          const pLbl = (pMax + pSpan * 0.08) - ((pSpan * 1.16) * g) / 4;
          grid += `<line x1="${padL}" y1="${gy.toFixed(1)}" x2="${W - padR}" y2="${gy.toFixed(1)}" stroke="rgba(255,255,255,0.07)" />`;
          grid += `<text x="${padL - 8}" y="${(gy + 4).toFixed(1)}" text-anchor="end" fill="#A5A0BD" font-size="10" font-family="JetBrains Mono, monospace">${pLbl.toFixed(1)}</text>`;
        }
        for (let g = 0; g <= 4; g++) {
          const yTick = minY + ((maxY - minY) * g) / 4;
          const gx = sx(yTick);
          grid += `<text x="${gx.toFixed(1)}" y="${H - 8}" text-anchor="middle" fill="#A5A0BD" font-size="10" font-family="JetBrains Mono, monospace">${(yTick * 100).toFixed(1)}%</text>`;
        }

        const cx = sx(y0).toFixed(1), cy = sy(exactDirty).toFixed(1);
        svg.innerHTML =
          `<defs><linearGradient id="pyArea" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#8B5CF6" stop-opacity="0.34"/><stop offset="100%" stop-color="#8B5CF6" stop-opacity="0.0"/></linearGradient></defs>` +
          grid +
          `<path d="${areaD}" fill="url(#pyArea)" />` +
          `<path d="${pathD}" fill="none" stroke="#A78BFA" stroke-width="2.5" stroke-linecap="round" />` +
          `<line x1="${cx}" y1="${padT}" x2="${cx}" y2="${H - padB}" stroke="rgba(52,211,153,0.45)" stroke-dasharray="4 4" />` +
          `<circle cx="${cx}" cy="${cy}" r="6" fill="#34D399" stroke="#05030A" stroke-width="2" />` +
          `<text x="${Math.min(W - 120, Number(cx) + 10)}" y="${Math.max(padT + 12, Number(cy) - 10)}" fill="#EDE9FE" font-size="11" font-family="JetBrains Mono, monospace">(${(y0 * 100).toFixed(2)}%, ${exactDirty.toFixed(2)})</text>`;
      }

      function renderCashFlowsTable(cfs) {
        const tbody = $('cf-tbody');
        if (!cfs || !cfs.length) {
          tbody.innerHTML = '<tr><td colspan="8" style="text-align:center;color:var(--text-dim)">No remaining cash flows.</td></tr>';
          return;
        }
        tbody.innerHTML = cfs.map((cf) => {
          const badge = cf.is_stub
            ? '<span class="badge badge-stub">Stub</span>'
            : '<span class="badge badge-reg">Regular</span>';
          return `<tr>
            <td>${cf.period_index}</td>
            <td>${cf.accrual_start}</td>
            <td>${cf.accrual_end}</td>
            <td>${cf.payment_date}</td>
            <td title="Exact: ${cf.coupon_amount}">${fmtDec(cf.coupon_amount, 4)}</td>
            <td title="Exact: ${cf.principal_amount}">${fmtDec(cf.principal_amount, 4)}</td>
            <td title="Exact: ${cf.total_amount}" style="color:var(--text);font-weight:600">${fmtDec(cf.total_amount, 4)}</td>
            <td>${badge}</td>
          </tr>`;
        }).join('');
      }

      async function runPrice(ev) {
        if (ev) ev.preventDefault();
        clearBanner($('price-error'));
        if (!validatePricerForm()) return;

        const freq = Number($('b_freq').value);
        const callDt = $('b_call_date').value;
        const bond = {
          bond_id: $('b_id').value.trim(),
          face_value: $('b_face').value.trim(),
          coupon_rate: freq === 0 ? '0' : $('b_cpn').value.trim(),
          frequency: freq,
          issue_date: $('b_issue').value,
          maturity_date: $('b_mat').value,
          day_count: $('b_dcc').value,
          business_day_convention: $('b_bdc').value,
          calendar_id: $('b_cal').value,
          stub_rule: $('b_stub').value,
          ex_coupon_days: Number($('b_exdays').value || 0),
          call_schedule: callDt ? [{ option_date: callDt, price: $('b_call_px').value.trim() || '100' }] : []
        };
        const mode = $('b_input_mode').value;
        const payload = { settlement_date: $('b_settle').value, bond };
        if (mode === 'ytm') payload.ytm = $('b_quote').value.trim();
        else { payload.market_price = $('b_quote').value.trim(); payload.price_type = mode; }

        $('price-skeleton').classList.add('active');
        $('btn-price-run').disabled = true;
        try {
          const r = await fetch('/price', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
          });
          const d = await r.json();
          if (!r.ok) {
            showBanner($('price-error'), d);
            return;
          }
          lastPricePayload = d;
          setKpi($('k_clean'), d.clean_price, 4);
          $('k_clean_pct').textContent = '% of par: ' + fmtDec(d.clean_price_pct, 4) + '%';
          setKpi($('k_dirty'), d.dirty_price, 4);
          $('k_pv_chk').title = 'Exact PV sum: ' + d.pv_sum_check;
          setKpi($('k_accrued'), d.accrued_interest, 4);
          $('k_ex_flag').textContent = d.is_ex_coupon ? 'Ex-coupon (negative AI)' : 'Cum-coupon';
          setKpi($('k_ytm'), d.ytm, 6);
          $('k_ytw').textContent = d.ytw ? ('YTW: ' + fmtDec(d.ytw, 6)) : 'YTW: n/a';
          if (d.ytw) $('k_ytw').title = 'Exact YTW: ' + d.ytw;

          setKpi($('k_mod'), d.risk.modified_duration, 4);
          setKpi($('k_mac'), d.risk.macaulay_duration, 4);
          setKpi($('k_conv'), d.risk.convexity, 4);
          setKpi($('k_dv01'), d.risk.dv01, 4);

          const modDiff = Math.abs(Number(d.risk.modified_duration) - Number(d.risk.fd_modified_duration));
          const convDiff = Math.abs(Number(d.risk.convexity) - Number(d.risk.fd_convexity));
          $('k_mod_fd').textContent = 'FD diff: ' + modDiff.toExponential(1);
          $('k_conv_fd').textContent = 'FD diff: ' + convDiff.toExponential(1);

          renderCashFlowsTable(d.cash_flows);
          renderPriceYieldSvg(d, freq);
          $('price-json-pre').innerHTML = highlightJson(d);
        } catch (err) {
          showBanner($('price-error'), { error: 'NetworkError', message: String(err) });
        } finally {
          $('price-skeleton').classList.remove('active');
          $('btn-price-run').disabled = false;
        }
      }
      $('pricer-form').addEventListener('submit', runPrice);

      $('btn-copy-json').addEventListener('click', async () => {
        if (!lastPricePayload) return;
        await navigator.clipboard.writeText(JSON.stringify(lastPricePayload, null, 2));
        const btn = $('btn-copy-json');
        btn.textContent = 'Copied!';
        setTimeout(() => { btn.textContent = 'Copy JSON'; }, 1400);
      });

      $('btn-dl-csv').addEventListener('click', () => {
        if (!lastPricePayload || !lastPricePayload.cash_flows) return;
        const cols = ['period_index', 'accrual_start', 'accrual_end', 'payment_date', 'year_fraction', 'outstanding_principal', 'coupon_amount', 'principal_amount', 'total_amount', 'is_stub'];
        const lines = [cols.join(',')];
        for (const cf of lastPricePayload.cash_flows) lines.push(cols.map(c => cf[c]).join(','));
        const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = (lastPricePayload.bond_id || 'schedule') + '_cashflows.csv';
        a.click();
        URL.revokeObjectURL(url);
      });

      // 4. Batch Tab
      let batchRows = [];
      let batchSort = { col: 'bond_id', asc: true };

      function loadSampleBatch() {
        const sample = {
          settlement_date: '2025-04-15',
          mode: $('batch-mode').value,
          items: [
            { bond: { bond_id: 'IN0020240019', face_value: '1000', coupon_rate: '0.0718', frequency: 2, issue_date: '2023-08-14', maturity_date: '2033-08-14', day_count: 'ACT/365F', calendar_id: 'INDIA_NSE', ex_coupon_days: 7 }, ytm: '0.0695' },
            { bond: { bond_id: 'YUBI_CALL_2030', face_value: '100', coupon_rate: '0.0875', frequency: 2, issue_date: '2024-01-15', maturity_date: '2030-01-15', day_count: 'ACT/ACT_ICMA', calendar_id: 'INDIA_NSE' }, ytm: '0.0740' },
            { bond: { bond_id: 'ZERO_STRIPS_30', face_value: '1000', coupon_rate: '0', frequency: 0, issue_date: '2024-02-29', maturity_date: '2030-02-28', day_count: 'ACT/ACT_ISDA', calendar_id: 'WEEKEND' }, ytm: '0.0680' },
            { bond: { bond_id: 'STUB_SHORT_Q', face_value: '100', coupon_rate: '0.0650', frequency: 4, issue_date: '2024-11-10', maturity_date: '2028-09-30', day_count: '30E/360', stub_rule: 'SHORT_FIRST' }, ytm: '0.0640' },
            { bond: { bond_id: 'CORP_US_30360', face_value: '1000', coupon_rate: '0.0785', frequency: 2, issue_date: '2022-05-15', maturity_date: '2032-05-15', day_count: '30/360_US', calendar_id: 'WEEKEND' }, ytm: '0.0720' }
          ]
        };
        $('batch-input').value = JSON.stringify(sample, null, 2);
      }
      $('btn-load-batch-sample').addEventListener('click', loadSampleBatch);

      $('batch-file-input').addEventListener('change', async (ev) => {
        const f = ev.target.files && ev.target.files[0];
        if (!f) return;
        $('batch-input').value = await f.text();
      });

      function parseBatchText(raw) {
        const text = raw.trim();
        if (!text) throw new Error('Batch payload is empty.');
        if (text.startsWith('{') || text.startsWith('[')) {
          const parsed = JSON.parse(text);
          if (Array.isArray(parsed)) {
            return { settlement_date: $('batch-settle').value, mode: $('batch-mode').value, items: parsed };
          }
          parsed.mode = $('batch-mode').value;
          if (!parsed.settlement_date) parsed.settlement_date = $('batch-settle').value;
          return parsed;
        }
        // CSV fallback
        const lines = text.split(/\r?\n/).filter(l => l.trim());
        const hdr = lines[0].split(',').map(s => s.trim().toLowerCase());
        const items = [];
        for (let i = 1; i < lines.length; i++) {
          const vals = lines[i].split(',').map(s => s.trim());
          const row = {};
          hdr.forEach((h, idx) => { row[h] = vals[idx]; });
          const item = {
            bond: {
              bond_id: row.bond_id || ('ROW_' + i),
              face_value: row.face_value || '100',
              coupon_rate: row.coupon_rate || '0',
              frequency: Number(row.frequency ?? 2),
              issue_date: row.issue_date,
              maturity_date: row.maturity_date,
              day_count: row.day_count || 'ACT/ACT_ICMA',
              calendar_id: row.calendar_id || 'WEEKEND'
            }
          };
          if (row.ytm !== undefined && row.ytm !== '') item.ytm = row.ytm;
          else if (row.market_price !== undefined && row.market_price !== '') item.market_price = row.market_price;
          items.push(item);
        }
        return { settlement_date: $('batch-settle').value, mode: $('batch-mode').value, items };
      }

      function renderBatchTable() {
        const tbody = $('batch-tbody');
        if (!batchRows.length) {
          tbody.innerHTML = '<tr><td colspan="10" style="text-align:center;color:var(--text-dim)">No results.</td></tr>';
          return;
        }
        const sorted = [...batchRows].sort((a, b) => {
          const va = a[batchSort.col], vb = b[batchSort.col];
          const na = Number(va), nb = Number(vb);
          const cmp = (Number.isFinite(na) && Number.isFinite(nb)) ? (na - nb) : String(va).localeCompare(String(vb));
          return batchSort.asc ? cmp : -cmp;
        });
        tbody.innerHTML = sorted.map(r => `<tr>
          <td style="font-weight:600;color:var(--text)">${r.bond_id}</td>
          <td title="Exact: ${r.ytm}">${fmtDec(r.ytm, 6)}</td>
          <td title="Exact: ${r.clean_price}" style="color:var(--positive)">${fmtDec(r.clean_price, 4)}</td>
          <td title="Exact: ${r.dirty_price}">${fmtDec(r.dirty_price, 4)}</td>
          <td title="Exact: ${r.accrued_interest}">${fmtDec(r.accrued_interest, 4)}</td>
          <td title="Exact: ${r.clean_price_pct}">${fmtDec(r.clean_price_pct, 4)}%</td>
          <td title="Exact: ${r.modified_duration}">${fmtDec(r.modified_duration, 4)}</td>
          <td title="Exact: ${r.macaulay_duration}">${fmtDec(r.macaulay_duration, 4)}</td>
          <td title="Exact: ${r.convexity}">${fmtDec(r.convexity, 4)}</td>
          <td title="Exact: ${r.dv01}">${fmtDec(r.dv01, 4)}</td>
        </tr>`).join('');
      }

      document.querySelectorAll('#batch-table th.sortable').forEach((th) => {
        th.addEventListener('click', () => {
          const col = th.dataset.col;
          if (batchSort.col === col) batchSort.asc = !batchSort.asc;
          else { batchSort.col = col; batchSort.asc = true; }
          renderBatchTable();
        });
      });

      async function runBatch() {
        clearBanner($('batch-error'));
        let payload;
        try {
          payload = parseBatchText($('batch-input').value);
        } catch (err) {
          showBanner($('batch-error'), { error: 'ParseError', message: err.message });
          return;
        }
        $('batch-progress').classList.add('active');
        $('btn-batch-run').disabled = true;
        const t0 = performance.now();
        try {
          const r = await fetch('/batch', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
          });
          const d = await r.json();
          const elapsedMs = Math.max(0.01, performance.now() - t0);
          if (!r.ok) {
            showBanner($('batch-error'), d);
            return;
          }
          batchRows = d.results || [];
          $('bt-count').textContent = String(d.count);
          $('bt-mode').textContent = 'Mode: ' + d.mode;
          $('bt-time').textContent = elapsedMs.toFixed(2);
          $('bt-tput').textContent = Math.round((d.count / elapsedMs) * 1000).toLocaleString();
          $('bt-sha').textContent = (d.sha256 || '').slice(0, 14) + '…';
          $('bt-sha').title = 'Full SHA-256: ' + d.sha256;
          renderBatchTable();
        } catch (err) {
          showBanner($('batch-error'), { error: 'NetworkError', message: String(err) });
        } finally {
          $('batch-progress').classList.remove('active');
          $('btn-batch-run').disabled = false;
        }
      }
      $('btn-batch-run').addEventListener('click', runBatch);

      $('btn-batch-csv').addEventListener('click', () => {
        if (!batchRows.length) return;
        const cols = ['bond_id', 'ytm', 'clean_price', 'dirty_price', 'accrued_interest', 'clean_price_pct', 'modified_duration', 'macaulay_duration', 'convexity', 'dv01'];
        const lines = [cols.join(',')];
        for (const r of batchRows) lines.push(cols.map(c => r[c]).join(','));
        const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = 'batch_results.csv';
        a.click();
        URL.revokeObjectURL(url);
      });

      // 5. Elasticity Tab
      let obJsonMode = false;
      const sampleOrderBook = [
        { price: '96.50', quantity: '940' },
        { price: '97.50', quantity: '885' },
        { price: '98.50', quantity: '805' },
        { price: '99.50', quantity: '695' },
        { price: '100.50', quantity: '565' },
        { price: '101.50', quantity: '425' },
        { price: '102.50', quantity: '295' },
        { price: '103.50', quantity: '190' },
        { price: '104.50', quantity: '115' }
      ];

      function renderObTable(rows) {
        const tbody = $('ob-tbody');
        tbody.innerHTML = '';
        rows.forEach((row) => {
          const tr = document.createElement('tr');
          tr.innerHTML = `
            <td><input class="ob-input ob-px" type="text" inputmode="decimal" value="${row.price ?? ''}" aria-label="Order price" /></td>
            <td><input class="ob-input ob-qty" type="text" inputmode="decimal" value="${row.quantity ?? ''}" aria-label="Order quantity" /></td>
            <td style="text-align:right"><button type="button" class="btn btn-sm ob-del" aria-label="Remove row">&times;</button></td>`;
          tr.querySelector('.ob-del').addEventListener('click', () => tr.remove());
          tbody.appendChild(tr);
        });
      }

      function readObTable() {
        return Array.from($('ob-tbody').querySelectorAll('tr')).map((tr) => ({
          price: tr.querySelector('.ob-px').value.trim(),
          quantity: tr.querySelector('.ob-qty').value.trim()
        })).filter(r => r.price !== '' || r.quantity !== '');
      }

      $('btn-ob-add').addEventListener('click', () => {
        const cur = readObTable();
        const lastP = cur.length ? Number(cur[cur.length - 1].price) + 1 : 100;
        const lastQ = cur.length ? Math.max(20, Math.round(Number(cur[cur.length - 1].quantity) * 0.7)) : 500;
        cur.push({ price: String(lastP), quantity: String(lastQ) });
        renderObTable(cur);
      });

      $('btn-ob-mode-table').addEventListener('click', () => {
        if (!obJsonMode) return;
        try {
          const parsed = JSON.parse($('ob-json-text').value);
          renderObTable(parsed);
        } catch (_) {}
        obJsonMode = false;
        $('ob-table-wrap').style.display = '';
        $('ob-json-wrap').style.display = 'none';
        $('btn-ob-mode-table').style.borderColor = 'var(--purple-400)';
        $('btn-ob-mode-json').style.borderColor = 'var(--glass-border)';
      });

      $('btn-ob-mode-json').addEventListener('click', () => {
        if (obJsonMode) return;
        $('ob-json-text').value = JSON.stringify(readObTable(), null, 2);
        obJsonMode = true;
        $('ob-table-wrap').style.display = 'none';
        $('ob-json-wrap').style.display = '';
        $('btn-ob-mode-json').style.borderColor = 'var(--purple-400)';
        $('btn-ob-mode-table').style.borderColor = 'var(--glass-border)';
      });

      $('btn-load-ob-sample').addEventListener('click', () => {
        renderObTable(sampleOrderBook);
        $('ob-json-text').value = JSON.stringify(sampleOrderBook, null, 2);
        runElasticity();
      });

      function renderElasticitySvg(data, orderBook) {
        const svg = $('elasticity-chart');
        const grid = data.sensitivity_table || [];
        if (grid.length < 2) { svg.innerHTML = ''; return; }

        const ptsCurve = grid.map(r => ({ p: Number(r.price), q: Number(r.demand), rev: Number(r.revenue) }));
        const ptsOb = orderBook.map(o => ({ p: Number(o.price), q: Number(o.quantity) })).filter(o => Number.isFinite(o.p) && Number.isFinite(o.q));
        const pTgt = Number(data.target_price);
        const pStar = Number(data.optimal_price);

        const allP = [...ptsCurve.map(d => d.p), ...ptsOb.map(d => d.p), pTgt, pStar];
        const allQ = [...ptsCurve.map(d => d.q), ...ptsOb.map(d => d.q)];
        const allR = ptsCurve.map(d => d.rev);

        const pMin = Math.min(...allP), pMax = Math.max(...allP);
        const qMin = 0, qMax = Math.max(...allQ) * 1.12;
        const rMin = Math.min(...allR) * 0.9, rMax = Math.max(...allR) * 1.08;

        const W = 680, H = 250, padL = 56, padR = 62, padT = 20, padB = 32;
        const sx = (p) => padL + ((p - pMin) / Math.max(1e-6, pMax - pMin)) * (W - padL - padR);
        const syQ = (q) => padT + (1 - (q - qMin) / Math.max(1e-6, qMax - qMin)) * (H - padT - padB);
        const syR = (r) => padT + (1 - (r - rMin) / Math.max(1e-6, rMax - rMin)) * (H - padT - padB);

        const qPath = ptsCurve.map((pt, i) => (i === 0 ? 'M' : 'L') + sx(pt.p).toFixed(1) + ',' + syQ(pt.q).toFixed(1)).join(' ');
        const rPath = ptsCurve.map((pt, i) => (i === 0 ? 'M' : 'L') + sx(pt.p).toFixed(1) + ',' + syR(pt.rev).toFixed(1)).join(' ');

        let axes = '';
        for (let g = 0; g <= 4; g++) {
          const gy = padT + ((H - padT - padB) * g) / 4;
          const qLbl = qMax * (1 - g / 4);
          const rLbl = rMax - ((rMax - rMin) * g) / 4;
          axes += `<line x1="${padL}" y1="${gy.toFixed(1)}" x2="${W - padR}" y2="${gy.toFixed(1)}" stroke="rgba(255,255,255,0.07)" />`;
          axes += `<text x="${padL - 8}" y="${(gy + 4).toFixed(1)}" text-anchor="end" fill="#A78BFA" font-size="10" font-family="JetBrains Mono, monospace">${qLbl.toFixed(0)}</text>`;
          axes += `<text x="${W - padR + 8}" y="${(gy + 4).toFixed(1)}" text-anchor="start" fill="#34D399" font-size="10" font-family="JetBrains Mono, monospace">${(rLbl / 1000).toFixed(1)}k</text>`;
        }
        for (let g = 0; g <= 4; g++) {
          const ptTick = pMin + ((pMax - pMin) * g) / 4;
          axes += `<text x="${sx(ptTick).toFixed(1)}" y="${H - 8}" text-anchor="middle" fill="#A5A0BD" font-size="10" font-family="JetBrains Mono, monospace">${ptTick.toFixed(1)}</text>`;
        }

        const dots = ptsOb.map(o => `<circle cx="${sx(o.p).toFixed(1)}" cy="${syQ(o.q).toFixed(1)}" r="4.5" fill="#D946EF" stroke="#EDE9FE" stroke-width="1.4" />`).join('');
        const xTgt = sx(pTgt).toFixed(1), xOpt = sx(pStar).toFixed(1);
        const yOptQ = syQ(Number(data.optimal_demand)).toFixed(1);
        const yOptR = syR(Number(data.max_revenue)).toFixed(1);
        const tgtAnchor = Number(xTgt) > W - padR - 85 ? 'end' : 'start';
        const tgtX = Number(xTgt) > W - padR - 85 ? Number(xTgt) - 5 : Number(xTgt) + 5;
        const optAnchor = Number(xOpt) < padL + 95 ? 'start' : 'end';
        const optX = Number(xOpt) < padL + 95 ? Number(xOpt) + 6 : Number(xOpt) - 6;

        svg.innerHTML =
          axes +
          `<path d="${qPath}" fill="none" stroke="#A78BFA" stroke-width="2.6" stroke-linecap="round" />` +
          `<path d="${rPath}" fill="none" stroke="#34D399" stroke-width="2.1" stroke-dasharray="5 4" />` +
          `<line x1="${xTgt}" y1="${padT}" x2="${xTgt}" y2="${H - padB}" stroke="#FBBF24" stroke-width="1.5" stroke-dasharray="3 3" />` +
          `<text x="${tgtX.toFixed(1)}" y="${padT + 12}" text-anchor="${tgtAnchor}" fill="#FBBF24" font-size="10" font-family="JetBrains Mono, monospace">P=${pTgt.toFixed(2)}</text>` +
          `<line x1="${xOpt}" y1="${padT}" x2="${xOpt}" y2="${H - padB}" stroke="#34D399" stroke-width="1.8" />` +
          `<circle cx="${xOpt}" cy="${yOptQ}" r="5" fill="#34D399" stroke="#05030A" stroke-width="2" />` +
          `<circle cx="${xOpt}" cy="${yOptR}" r="5" fill="#34D399" stroke="#05030A" stroke-width="2" />` +
          `<text x="${optX.toFixed(1)}" y="${padT + 25}" text-anchor="${optAnchor}" fill="#34D399" font-size="10.5" font-weight="700" font-family="JetBrains Mono, monospace">P*=${pStar.toFixed(2)}</text>` +
          dots;
      }

      async function runElasticity() {
        clearBanner($('el-error'));
        let book;
        try {
          book = obJsonMode ? JSON.parse($('ob-json-text').value) : readObTable();
        } catch (err) {
          showBanner($('el-error'), { error: 'ParseError', message: err.message });
          return;
        }
        const payload = {
          model_type: $('e_model').value,
          target_price: $('e_tgt').value.trim(),
          order_book: book,
          grid_points: 21
        };
        $('btn-el-run').disabled = true;
        try {
          const r = await fetch('/elasticity', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
          });
          const d = await r.json();
          if (!r.ok) {
            showBanner($('el-error'), d);
            return;
          }
          setKpi($('ek-ep'), d.price_elasticity, 4);
          setKpi($('ek-pstar'), d.optimal_price, 4);
          $('ek-maxrev').textContent = 'Max Rev: ' + fmtDec(d.max_revenue, 2);
          $('ek-maxrev').title = 'Exact Max Revenue: ' + d.max_revenue;
          const absE = String(Math.abs(Number(d.elasticity_at_optimal)));
          setKpi($('ek-eopt'), absE, 6);
          $('ek-eopt').title = 'Exact e(P*): ' + d.elasticity_at_optimal;
          $('ek-int').textContent = d.has_interior_optimum ? 'Interior |e(P*)| = 1' : 'Boundary optimum';
          setKpi($('ek-r2'), d.r_squared, 6);
          setKpi($('ek-rmse'), d.rmse, 3);

          renderElasticitySvg(d, book);
          const tbody = $('el-sens-tbody');
          tbody.innerHTML = (d.sensitivity_table || []).map((row) => {
            const badge = row.is_optimal ? '<span class="badge badge-opt">Optimal P*</span>' : '<span class="badge badge-reg">Grid</span>';
            return `<tr>
              <td title="Exact: ${row.price}">${fmtDec(row.price, 4)}</td>
              <td title="Exact: ${row.demand}">${fmtDec(row.demand, 2)}</td>
              <td title="Exact: ${row.revenue}" style="color:${row.is_optimal ? 'var(--positive)' : 'var(--text)'}">${fmtDec(row.revenue, 2)}</td>
              <td title="Exact: ${row.elasticity}">${fmtDec(row.elasticity, 4)}</td>
              <td title="Exact: ${row.marginal_revenue}">${fmtDec(row.marginal_revenue, 2)}</td>
              <td>${badge}</td>
            </tr>`;
          }).join('');
        } catch (err) {
          showBanner($('el-error'), { error: 'NetworkError', message: String(err) });
        } finally {
          $('btn-el-run').disabled = false;
        }
      }
      $('btn-el-run').addEventListener('click', runElasticity);

      // Initialize defaults & run initial Pricer + Health
      checkHealth();
      loadSampleBatch();
      renderObTable(sampleOrderBook);
      $('ob-json-text').value = JSON.stringify(sampleOrderBook, null, 2);
      runPrice();
      runElasticity();
    })();
  </script>
</body>
</html>
"""
