"""
Tema visual, CSS responsif (desktop 2 kolom & mobile 1 kolom), serta JavaScript
interaktif untuk klik sitasi pada Dashboard Web Del-MaintOps Copilot.
"""

from __future__ import annotations

import gradio as gr


def create_del_theme() -> gr.Theme:
    """Membangun tema kustom IT Del FITE yang elegan, bersih, dan mendukung mode terang/gelap."""
    return gr.themes.Soft(
        primary_hue=gr.themes.colors.blue,
        secondary_hue=gr.themes.colors.teal,
        neutral_hue=gr.themes.colors.slate,
        font=[
            gr.themes.GoogleFont("Plus Jakarta Sans"),
            "ui-sans-serif",
            "system-ui",
            "sans-serif",
        ],
        font_mono=[
            gr.themes.GoogleFont("JetBrains Mono"),
            "ui-monospace",
            "SFMono-Regular",
            "monospace",
        ],
        radius_size=gr.themes.sizes.radius_md,
        spacing_size=gr.themes.sizes.spacing_md,
    ).set(
        button_primary_background_fill="#0f4c81",
        button_primary_background_fill_hover="#0a3963",
        button_primary_text_color="#ffffff",
        button_primary_background_fill_dark="#2563eb",
        button_primary_background_fill_hover_dark="#1d4ed8",
        block_border_width="1px",
        block_radius="12px",
        container_radius="12px",
    )


CUSTOM_CSS = """
:root {
  --del-navy: #0f4c81;
  --del-teal: #0d9488;
  --del-surface: #ffffff;
  --del-surface-alt: #f8fafc;
  --del-border: #e2e8f0;
  --del-text: #0f172a;
  --del-muted: #475569;
  --del-ok-bg: #dcfce7;
  --del-ok-fg: #166534;
  --del-warn-bg: #fef3c7;
  --del-warn-fg: #92400e;
  --del-err-bg: #fee2e2;
  --del-err-fg: #991b1b;
  --del-info-bg: #dbeafe;
  --del-info-fg: #1e40af;
}

.dark, [data-theme="dark"] {
  --del-navy: #60a5fa;
  --del-teal: #2dd4bf;
  --del-surface: #1e293b;
  --del-surface-alt: #0f172a;
  --del-border: #334155;
  --del-text: #f1f5f9;
  --del-muted: #94a3b8;
  --del-ok-bg: #14532d;
  --del-ok-fg: #bbf7d0;
  --del-warn-bg: #451a03;
  --del-warn-fg: #fde68a;
  --del-err-bg: #450a0a;
  --del-err-fg: #fecaca;
  --del-info-bg: #1e3a8a;
  --del-info-fg: #bfdbfe;
}

html, body, .gradio-container {
  overflow-x: hidden !important;
  max-width: 100% !important;
}

.del-header-card {
  background: linear-gradient(135deg, #0b355c 0%, #0f4c81 55%, #0d9488 100%);
  color: #ffffff;
  border-radius: 14px;
  padding: 16px 20px;
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  box-shadow: 0 6px 20px rgba(15, 76, 129, 0.16);
}

.del-header-title {
  margin: 0;
  font-size: 1.25rem;
  font-weight: 700;
  letter-spacing: -0.01em;
  color: #ffffff;
}

.del-header-sub {
  margin: 4px 0 0 0;
  font-size: 0.875rem;
  color: rgba(255, 255, 255, 0.88);
}

.del-badge-group {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.del-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 0.78rem;
  font-weight: 600;
  line-height: 1.3;
  white-space: nowrap;
}

.del-pill-live { background: #16a34a; color: #ffffff; }
.del-pill-mock { background: #d97706; color: #ffffff; }
.del-pill-model { background: rgba(255, 255, 255, 0.18); color: #ffffff; border: 1px solid rgba(255, 255, 255, 0.28); }
.del-pill-warm { background: rgba(255, 255, 255, 0.14); color: #ffffff; }

.del-main-row {
  gap: 16px !important;
  align-items: stretch !important;
}

@media (max-width: 960px) {
  .del-main-row {
    flex-direction: column !important;
  }
  .del-left-col, .del-right-col {
    width: 100% !important;
    min-width: 0 !important;
  }
  .del-header-card {
    padding: 14px;
  }
}

.del-stage-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
  padding: 8px 12px;
  border-radius: 10px;
  border: 1px solid var(--del-border);
  background: var(--del-surface-alt);
  font-size: 0.82rem;
}

.del-stage-step {
  padding: 3px 9px;
  border-radius: 999px;
  border: 1px solid var(--del-border);
  color: var(--del-muted);
  background: var(--del-surface);
  font-weight: 500;
}

.del-stage-step.active {
  background: var(--del-info-bg);
  color: var(--del-info-fg);
  border-color: var(--del-navy);
  font-weight: 700;
}

.del-stage-step.done {
  background: var(--del-ok-bg);
  color: var(--del-ok-fg);
  border-color: transparent;
}

/* Interactive citation pills inside Chatbot */
#del-chatbot a[href^="#source-card-"] {
  display: inline-block;
  padding: 1px 8px;
  margin: 0 2px;
  border-radius: 999px;
  background: var(--del-info-bg);
  color: var(--del-info-fg) !important;
  border: 1px solid rgba(37, 99, 235, 0.35);
  font-size: 0.84em;
  font-weight: 600;
  text-decoration: none !important;
  cursor: pointer;
  transition: transform 0.12s ease, box-shadow 0.12s ease;
}

#del-chatbot a[href^="#source-card-"]:hover {
  transform: translateY(-1px);
  box-shadow: 0 2px 6px rgba(15, 76, 129, 0.25);
}

/* Cards & Accordions in Right Panel */
.del-panel-stack {
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 700px;
  overflow-y: auto;
  padding-right: 4px;
}

.del-card {
  border: 1px solid var(--del-border);
  background: var(--del-surface);
  color: var(--del-text);
  border-radius: 10px;
  padding: 12px 14px;
  transition: border-color 0.2s ease, box-shadow 0.2s ease;
}

.del-card.source-card-highlight {
  border-color: var(--del-teal) !important;
  box-shadow: 0 0 0 3px rgba(13, 148, 136, 0.28) !important;
}

.del-card-header {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}

.del-card-title {
  font-weight: 700;
  font-size: 0.92rem;
  color: var(--del-text);
}

.del-tag {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 0.74rem;
  font-weight: 600;
}

.del-tag-ok { background: var(--del-ok-bg); color: var(--del-ok-fg); }
.del-tag-warn { background: var(--del-warn-bg); color: var(--del-warn-fg); }
.del-tag-err { background: var(--del-err-bg); color: var(--del-err-fg); }
.del-tag-info { background: var(--del-info-bg); color: var(--del-info-fg); }
.del-tag-muted { background: var(--del-surface-alt); color: var(--del-muted); border: 1px solid var(--del-border); }

.del-sim-track {
  width: 100%;
  height: 7px;
  border-radius: 999px;
  background: var(--del-border);
  overflow: hidden;
  margin: 6px 0 8px 0;
}

.del-sim-fill {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #0d9488, #2563eb);
}

details.del-trace-turn, details.del-tech-details, details.del-source-chunk {
  border: 1px solid var(--del-border);
  border-radius: 9px;
  padding: 8px 11px;
  background: var(--del-surface);
  color: var(--del-text);
}

details.del-tech-details {
  background: var(--del-surface-alt);
  margin-top: 6px;
  font-size: 0.83rem;
}

details.del-trace-turn > summary,
details.del-tech-details > summary,
details.del-source-chunk > summary {
  cursor: pointer;
  font-weight: 600;
  color: var(--del-text);
  list-style: revert;
}

.del-plain-step {
  padding: 8px 10px;
  margin-top: 8px;
  border-left: 3px solid var(--del-navy);
  background: var(--del-surface-alt);
  border-radius: 0 8px 8px 0;
}

.del-plain-step.is-err { border-left-color: #dc2626; }
.del-plain-step.is-sc { border-left-color: #0d9488; }

.del-pre-json {
  white-space: pre-wrap;
  word-break: break-word;
  font-family: "JetBrains Mono", ui-monospace, monospace;
  font-size: 0.78rem;
  background: var(--del-surface);
  border: 1px solid var(--del-border);
  border-radius: 6px;
  padding: 6px 8px;
  margin: 4px 0;
  max-height: 220px;
  overflow-y: auto;
}

.del-alert {
  padding: 10px 12px;
  border-radius: 9px;
  font-size: 0.86rem;
  border: 1px solid transparent;
}

.del-alert-warn {
  background: var(--del-warn-bg);
  color: var(--del-warn-fg);
  border-color: rgba(217, 119, 6, 0.35);
}

.del-alert-err {
  background: var(--del-err-bg);
  color: var(--del-err-fg);
  border-color: rgba(220, 38, 38, 0.35);
}

.del-tool-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 8px;
}

.del-health-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

@media (max-width: 520px) {
  .del-health-grid {
    grid-template-columns: 1fr;
  }
}

.del-confirm-box {
  border: 2px solid #d97706;
  border-radius: 12px;
  padding: 12px 14px;
  background: var(--del-warn-bg);
  color: var(--del-warn-fg);
}

.del-empty-box {
  padding: 18px 14px;
  border-radius: 10px;
  border: 1px dashed var(--del-border);
  text-align: center;
  color: var(--del-muted);
  font-size: 0.88rem;
}
"""


CUSTOM_JS = """
() => {
  if (window.__delMaintOpsCitationBound) return;
  window.__delMaintOpsCitationBound = true;

  document.addEventListener("click", (ev) => {
    const link = ev.target && ev.target.closest ? ev.target.closest('a[href^="#source-card-"]') : null;
    if (!link) return;
    ev.preventDefault();
    const targetId = (link.getAttribute("href") || "").slice(1);
    if (!targetId) return;

    // Switch right-panel tab to "Sumber Rujukan"
    const tabsRoot = document.getElementById("inspector-tabs");
    if (tabsRoot) {
      const tabButtons = tabsRoot.querySelectorAll('button[role="tab"]');
      for (const btn of tabButtons) {
        if ((btn.textContent || "").toLowerCase().includes("sumber")) {
          btn.click();
          break;
        }
      }
    }

    setTimeout(() => {
      const card = document.getElementById(targetId);
      if (!card) return;
      const details = card.querySelector("details");
      if (details) details.open = true;
      const parentDetails = card.closest("details");
      if (parentDetails) parentDetails.open = true;
      card.scrollIntoView({ behavior: "smooth", block: "nearest" });
      card.classList.remove("source-card-highlight");
      void card.offsetWidth;
      card.classList.add("source-card-highlight");
      setTimeout(() => card.classList.remove("source-card-highlight"), 2200);
    }, 80);
  });
}
"""
