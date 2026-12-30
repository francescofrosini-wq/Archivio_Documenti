"""Generatore dell'hub unico di officina: dev/officina.html.

Rigenera (se eseguibili) dashboard_tempi.html e cruscotto_note.html senza duplicare
logica o dati, poi crea un'unica pagina HTML a schede apribile anche da file://
senza server Python in background.
"""

from __future__ import annotations

import datetime as dt
import html
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEV_DIR = ROOT / "dev"
VERSION_FILE = ROOT / "backend" / "version.py"
OUTPUT_HTML = DEV_DIR / "officina.html"

SUB_SCRIPTS = [
    ("dashboard_tempi.html", DEV_DIR / "report_tempi_risorse.py"),
    ("cruscotto_note.html", DEV_DIR / "cruscotto_note.py"),
]

DOC_LINKS = [
    ("Stato Corrente", "STATO_CORRENTE.md", "../STATO_CORRENTE.md", "Lavagna unica della sessione attiva e ripresa automatica"),
    ("Coda Lavori", "CODA_LAVORI.md", "../CODA_LAVORI.md", "Stato di tutti i task per versione"),
    ("Changelog", "CHANGELOG.md", "../CHANGELOG.md", "Cronologia rilasci in italiano"),
    ("Piano Collaudo Reale", "docs/collaudi/piano_collaudo_reale.md", "../docs/collaudi/piano_collaudo_reale.md", "Checklist TC-01..TC-55 e verbali"),
    ("Roadmap", "docs/roadmap.md", "../docs/roadmap.md", "Tappe da v0.1.0 a v1.0.0"),
    ("Idee & Promemoria", "docs/idee_e_promemoria.md", "../docs/idee_e_promemoria.md", "Registro idee, rischi e priorità"),
    ("Obiettivi Progetto", "docs/obiettivi_progetto.json", "../docs/obiettivi_progetto.json", "Date obiettivo e tappe Beta"),
    ("Coda Ricerche", "docs/coda_ricerche.md", "../docs/coda_ricerche.md", "Approfondimenti e ricerche notturne"),
    ("Mappa Moduli", "docs/mappa_moduli.md", "../docs/mappa_moduli.md", "Struttura modulare dell'applicazione"),
    ("Guida Ufficio", "docs/guida_ufficio.md", "../docs/guida_ufficio.md", "Manuale operativo d'ufficio"),
    ("Registro Tempi & Costi", "docs/registro_tempi_sviluppo.md", "../docs/registro_tempi_sviluppo.md", "Storico tempi e risorse in Markdown"),
]


def read_app_version() -> str:
    if not VERSION_FILE.exists():
        return "0.0.0"
    text = VERSION_FILE.read_text(encoding="utf-8")
    match = re.search(r'APP_VERSION\s*=\s*["\']([^"\']+)["\']', text)
    return match.group(1) if match else "0.0.0"


def run_sub_scripts() -> list[str]:
    warnings: list[str] = []
    for label, script_path in SUB_SCRIPTS:
        if not script_path.exists():
            warnings.append(f"Script mancante: {script_path.name}")
            continue
        try:
            proc = subprocess.run(
                [sys.executable, str(script_path)],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            if proc.returncode != 0:
                warnings.append(f"Errore rigenerazione {label} (exit {proc.returncode})")
        except Exception as exc:
            warnings.append(f"Impossibile eseguire {script_path.name}: {exc}")
    return warnings


def build_doc_cards() -> str:
    cards: list[str] = []
    for title, display_path, rel_href, desc in DOC_LINKS:
        exists = (DEV_DIR / rel_href).resolve().exists()
        status_cls = "ok" if exists else "missing"
        status_txt = "Disponibile" if exists else "Non trovato"
        cards.append(
            f"""
            <a class="doc-card" href="{html.escape(rel_href)}" target="_blank" rel="noopener">
              <div class="doc-card-head">
                <span class="doc-title">{html.escape(title)}</span>
                <span class="doc-badge {status_cls}">{status_txt}</span>
              </div>
              <div class="doc-desc">{html.escape(desc)}</div>
              <div class="doc-path">{html.escape(display_path)}</div>
            </a>"""
        )
    return "\n".join(cards)


def build_html(version: str, generated_at: str, warnings: list[str]) -> str:
    warn_banner = ""
    if warnings:
        items = " · ".join(html.escape(w) for w in warnings)
        warn_banner = f'<div class="warn-bar">⚠️ Alcuni sotto-cruscotti non si sono aggiornati: {items}</div>'

    doc_cards = build_doc_cards()

    return f"""<!DOCTYPE html>
<html lang="it" data-theme="dark">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Officina — Archivio Documenti Pro v{html.escape(version)}</title>
  <style>
    :root {{
      --bg: #0f172a;
      --surface: #1e293b;
      --surface-alt: #0b1220;
      --border: #334155;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --accent-bg: rgba(56, 189, 248, 0.14);
      --warn-bg: rgba(245, 158, 11, 0.16);
      --warn-text: #fde68a;
      --ok: #34d399;
      --miss: #f87171;
    }}
    html[data-theme="light"] {{
      --bg: #f1f5f9;
      --surface: #ffffff;
      --surface-alt: #e2e8f0;
      --border: #cbd5e1;
      --text: #0f172a;
      --muted: #475569;
      --accent: #0284c7;
      --accent-bg: rgba(2, 132, 199, 0.12);
      --warn-bg: #fef3c7;
      --warn-text: #92400e;
      --ok: #059669;
      --miss: #dc2626;
    }}
    * {{ box-sizing: border-box; }}
    html, body {{
      margin: 0;
      padding: 0;
      height: 100%;
      font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
      background: var(--bg);
      color: var(--text);
      overflow: hidden;
    }}
    .shell {{
      display: flex;
      flex-direction: column;
      height: 100vh;
    }}
    .topbar {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 8px 16px;
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      flex-wrap: wrap;
    }}
    .brand {{
      display: flex;
      align-items: center;
      gap: 10px;
      font-weight: 700;
      font-size: 14px;
      white-space: nowrap;
    }}
    .ver-pill {{
      font-size: 12px;
      font-weight: 600;
      color: var(--accent);
      background: var(--accent-bg);
      padding: 2px 8px;
      border-radius: 999px;
    }}
    .tabs {{
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
    }}
    .tab-btn {{
      appearance: none;
      border: 1px solid transparent;
      background: transparent;
      color: var(--muted);
      font-size: 13px;
      font-weight: 600;
      padding: 6px 12px;
      border-radius: 8px;
      cursor: pointer;
      transition: background 0.15s, color 0.15s, border-color 0.15s;
    }}
    .tab-btn:hover {{
      color: var(--text);
      background: var(--surface-alt);
    }}
    .tab-btn.active {{
      color: var(--accent);
      background: var(--accent-bg);
      border-color: var(--accent);
    }}
    .actions {{
      display: flex;
      align-items: center;
      gap: 8px;
      font-size: 12px;
      color: var(--muted);
    }}
    .icon-btn {{
      appearance: none;
      border: 1px solid var(--border);
      background: var(--surface-alt);
      color: var(--text);
      font-size: 12px;
      font-weight: 600;
      padding: 5px 10px;
      border-radius: 6px;
      cursor: pointer;
      text-decoration: none;
    }}
    .icon-btn:hover {{
      border-color: var(--accent);
      color: var(--accent);
    }}
    .warn-bar {{
      padding: 6px 16px;
      font-size: 12px;
      background: var(--warn-bg);
      color: var(--warn-text);
      border-bottom: 1px solid var(--border);
    }}
    .content {{
      flex: 1;
      position: relative;
      background: var(--bg);
      min-height: 0;
    }}
    .pane {{
      position: absolute;
      inset: 0;
      display: none;
    }}
    .pane.active {{
      display: block;
    }}
    iframe {{
      width: 100%;
      height: 100%;
      border: 0;
      display: block;
      background: var(--bg);
    }}
    .docs-pane {{
      height: 100%;
      overflow-y: auto;
      padding: 24px;
    }}
    .docs-inner {{
      max-width: 1100px;
      margin: 0 auto;
    }}
    .docs-inner h2 {{
      margin: 0 0 6px 0;
      font-size: 18px;
    }}
    .docs-sub {{
      margin: 0 0 20px 0;
      font-size: 13px;
      color: var(--muted);
    }}
    .docs-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
      gap: 12px;
    }}
    .doc-card {{
      display: flex;
      flex-direction: column;
      gap: 6px;
      padding: 14px;
      border-radius: 10px;
      background: var(--surface);
      border: 1px solid var(--border);
      text-decoration: none;
      color: var(--text);
      transition: border-color 0.15s, transform 0.15s;
    }}
    .doc-card:hover {{
      border-color: var(--accent);
      transform: translateY(-1px);
    }}
    .doc-card-head {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }}
    .doc-title {{
      font-weight: 700;
      font-size: 14px;
    }}
    .doc-badge {{
      font-size: 11px;
      font-weight: 600;
    }}
    .doc-badge.ok {{ color: var(--ok); }}
    .doc-badge.missing {{ color: var(--miss); }}
    .doc-desc {{
      font-size: 12px;
      color: var(--muted);
      line-height: 1.4;
    }}
    .doc-path {{
      font-family: Consolas, monospace;
      font-size: 11px;
      color: var(--accent);
      margin-top: auto;
    }}
  </style>
</head>
<body>
  <div class="shell">
    <header class="topbar">
      <div class="brand">
        <span>🛠️ Officina Progetto</span>
        <span class="ver-pill">v{html.escape(version)}</span>
      </div>
      <nav class="tabs" role="tablist" aria-label="Sezioni officina">
        <button class="tab-btn active" role="tab" data-tab="sviluppo" data-url="dashboard_tempi.html">📊 Sviluppo &amp; Spese</button>
        <button class="tab-btn" role="tab" data-tab="note" data-url="cruscotto_note.html">📝 Note &amp; Obiettivi</button>
        <button class="tab-btn" role="tab" data-tab="docs" data-url="">📎 Link &amp; Documenti</button>
      </nav>
      <div class="actions">
        <span id="updatedAt" title="Ultimo aggiornamento hub">Agg. {html.escape(generated_at)}</span>
        <a id="openStandalone" class="icon-btn" href="dashboard_tempi.html" target="_blank" rel="noopener" title="Apri la scheda corrente in una nuova finestra">↗ Apri</a>
        <button id="themeToggle" class="icon-btn" type="button" title="Cambia tema Scuro/Chiaro">🌓 Tema</button>
      </div>
    </header>
    {warn_banner}
    <main class="content">
      <section class="pane active" id="pane-sviluppo">
        <iframe src="dashboard_tempi.html" title="Dashboard Sviluppo, Tempi e Spese"></iframe>
      </section>
      <section class="pane" id="pane-note">
        <iframe src="cruscotto_note.html" title="Cruscotto Note e Obiettivi"></iframe>
      </section>
      <section class="pane" id="pane-docs">
        <div class="docs-pane">
          <div class="docs-inner">
            <h2>Link Rapidi &amp; Documentazione di Progetto</h2>
            <p class="docs-sub">Apri in un clic i file principali senza cercare nelle cartelle. Ogni scheda legge direttamente il file sorgente.</p>
            <div class="docs-grid">
              {doc_cards}
            </div>
          </div>
        </div>
      </section>
    </main>
  </div>
  <script>
    (function () {{
      var buttons = document.querySelectorAll('.tab-btn');
      var panes = {{
        sviluppo: document.getElementById('pane-sviluppo'),
        note: document.getElementById('pane-note'),
        docs: document.getElementById('pane-docs')
      }};
      var openBtn = document.getElementById('openStandalone');

      function activate(tabId) {{
        buttons.forEach(function (btn) {{
          var isMatch = btn.getAttribute('data-tab') === tabId;
          btn.classList.toggle('active', isMatch);
          btn.setAttribute('aria-selected', isMatch ? 'true' : 'false');
          if (isMatch) {{
            var url = btn.getAttribute('data-url');
            if (url) {{
              openBtn.href = url;
              openBtn.style.display = 'inline-block';
            }} else {{
              openBtn.style.display = 'none';
            }}
          }}
        }});
        Object.keys(panes).forEach(function (key) {{
          panes[key].classList.toggle('active', key === tabId);
        }});
        try {{ localStorage.setItem('officina_tab', tabId); }} catch (e) {{}}
      }}

      buttons.forEach(function (btn) {{
        btn.addEventListener('click', function () {{
          activate(btn.getAttribute('data-tab'));
        }});
      }});

      try {{
        var saved = localStorage.getItem('officina_tab');
        if (saved && panes[saved]) {{ activate(saved); }}
      }} catch (e) {{}}

      var root = document.documentElement;
      try {{
        var savedTheme = localStorage.getItem('officina_theme');
        if (savedTheme === 'light' || savedTheme === 'dark') {{
          root.setAttribute('data-theme', savedTheme);
        }}
      }} catch (e) {{}}

      document.getElementById('themeToggle').addEventListener('click', function () {{
        var next = root.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
        root.setAttribute('data-theme', next);
        try {{ localStorage.setItem('officina_theme', next); }} catch (e) {{}}
      }});
    }})();
  </script>
</body>
</html>
"""


def main() -> int:
    warnings = run_sub_scripts()
    version = read_app_version()
    now_str = dt.datetime.now().strftime("%d/%m/%Y %H:%M")
    content = build_html(version, now_str, warnings)
    OUTPUT_HTML.write_text(content, encoding="utf-8")
    print(f"Hub generato: {OUTPUT_HTML}")
    for w in warnings:
        print(f"AVVISO: {w}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
