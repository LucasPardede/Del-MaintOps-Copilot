"""
Tema visual modern, CSS responsif satu kolom terpusat, dukungan terang/gelap,
dan JavaScript interaktif (Inspektur sidebar, sitasi, tema, penghitung karakter).
"""

from __future__ import annotations

import gradio as gr


def create_del_theme() -> gr.Theme:
    """Membangun tema kustom IT Del FITE dengan kontras tinggi dan tipografi bersih."""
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
        radius_size=gr.themes.sizes.radius_lg,
        spacing_size=gr.themes.sizes.spacing_md,
    ).set(
        body_background_fill="#f8fafc",
        body_background_fill_dark="#0b1120",
        background_fill_primary="#ffffff",
        background_fill_primary_dark="#111827",
        background_fill_secondary="#f1f5f9",
        background_fill_secondary_dark="#1e293b",
        border_color_primary="#e2e8f0",
        border_color_primary_dark="#334155",
        button_primary_background_fill="#0f4c81",
        button_primary_background_fill_hover="#0a3963",
        button_primary_text_color="#ffffff",
        button_primary_background_fill_dark="#2563eb",
        button_primary_background_fill_hover_dark="#1d4ed8",
        block_border_width="0px",
        block_radius="14px",
        container_radius="14px",
    )


CUSTOM_CSS = """
:root {
  --del-navy: #0f4c81;
  --del-navy-hover: #0a3963;
  --del-teal: #0d9488;
  --del-bg: #f8fafc;
  --del-surface: #ffffff;
  --del-surface-alt: #f1f5f9;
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
  --del-shadow: 0 4px 20px rgba(15, 23, 42, 0.06);
}

.dark, body.dark, [data-theme="dark"] {
  --del-navy: #3b82f6;
  --del-navy-hover: #2563eb;
  --del-teal: #2dd4bf;
  --del-bg: #0b1120;
  --del-surface: #111827;
  --del-surface-alt: #1e293b;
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
  --del-shadow: 0 4px 24px rgba(0, 0, 0, 0.35);
}

html, body {
  overflow-x: hidden !important;
  background: var(--del-bg) !important;
  color: var(--del-text) !important;
  font-size: 16px;
  line-height: 1.6;
}

.gradio-container {
  max-width: 100% !important;
  padding: 0 !important;
  margin: 0 !important;
  background: var(--del-bg) !important;
}

.gradio-container > .main,
.gradio-container .contain {
  max-width: 100% !important;
  padding: 0 !important;
}

/* Sembunyikan footer default Gradio agar terasa seperti produk chat utuh */
footer {
  display: none !important;
}

/* ==================== HEADER TIPIS (~56px) ==================== */
#del-topbar {
  position: sticky;
  top: 0;
  z-index: 40;
  height: 56px;
  min-height: 56px;
  padding: 0 16px !important;
  background: var(--del-surface);
  border-bottom: 1px solid var(--del-border);
  display: flex !important;
  align-items: center !important;
  justify-content: space-between !important;
  gap: 8px !important;
  flex-wrap: nowrap !important;
}

#del-topbar > * {
  min-width: 0 !important;
}

#del-topbar > .gr-column,
#del-topbar .form {
  background: transparent !important;
  border: none !important;
  padding: 0 !important;
  margin: 0 !important;
  box-shadow: none !important;
}

#del-header {
  flex: 1 1 auto !important;
  min-width: 0 !important;
  padding: 0 !important;
  margin: 0 !important;
  background: transparent !important;
  overflow: hidden !important;
}

.del-brand-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 40px;
  flex-wrap: nowrap;
}

.del-brand-title {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: var(--del-text);
  font-weight: 700;
  font-size: 1rem;
  letter-spacing: -0.015em;
  white-space: nowrap;
}

.del-logo-svg {
  width: 20px;
  height: 20px;
  color: var(--del-navy);
  flex-shrink: 0;
}

.del-mode-pill {
  font-size: 0.68rem;
  font-weight: 700;
  letter-spacing: 0.04em;
  padding: 2px 7px;
  border-radius: 999px;
  text-transform: uppercase;
}

.del-mode-live { background: var(--del-ok-bg); color: var(--del-ok-fg); }
.del-mode-mock { background: var(--del-warn-bg); color: var(--del-warn-fg); }

.del-status-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 9px;
  border-radius: 999px;
  background: var(--del-surface-alt);
  border: 1px solid var(--del-border);
  font-size: 0.75rem;
  font-weight: 500;
  color: var(--del-muted);
  white-space: nowrap;
  flex-shrink: 0;
}

.del-status-dot {
  width: 8px;
  height: 8px;
  border-radius: 999px;
  flex-shrink: 0;
}

.del-dot-ok { background: #16a34a; }
.del-dot-warn { background: #d97706; }
.del-dot-err { background: #dc2626; }

.del-topbar-actions {
  display: flex !important;
  align-items: center !important;
  justify-content: flex-end !important;
  gap: 6px !important;
  flex-wrap: nowrap !important;
  flex: 0 0 auto !important;
  width: auto !important;
}

.del-hdr-btn {
  min-width: unset !important;
  width: auto !important;
  flex: 0 0 auto !important;
  height: 34px !important;
  padding: 0 11px !important;
  border-radius: 10px !important;
  border: 1px solid var(--del-border) !important;
  background: var(--del-surface) !important;
  color: var(--del-text) !important;
  font-size: 0.82rem !important;
  font-weight: 600 !important;
  box-shadow: none !important;
  white-space: nowrap !important;
  transition: background 0.15s ease, border-color 0.15s ease !important;
}

.del-hdr-btn:hover {
  background: var(--del-surface-alt) !important;
  border-color: var(--del-navy) !important;
}

.del-hdr-icon-only {
  padding: 0 9px !important;
  min-width: 34px !important;
}

/* ==================== POPOVER PENGATURAN ==================== */
#del-settings-popover {
  position: fixed;
  top: 62px;
  right: 16px;
  z-index: 65;
  width: min(440px, calc(100vw - 24px));
  padding: 12px 14px !important;
  background: var(--del-surface) !important;
  border: 1px solid var(--del-border) !important;
  border-radius: 12px !important;
  box-shadow: var(--del-shadow) !important;
}

/* ==================== SHELL CHAT SATU KOLOM (820px) ==================== */
#del-chat-shell {
  width: 100%;
  max-width: 820px;
  margin: 0 auto !important;
  padding: 12px 16px 14px 16px !important;
  display: flex !important;
  flex-direction: column !important;
  gap: 8px !important;
  min-height: calc(100dvh - 58px);
}

#del-chat-shell > * {
  flex: 0 0 auto !important;
}

#del-chatbot {
  flex: 1 1 auto !important;
  min-height: 300px;
  height: auto !important;
  max-height: none !important;
  background: transparent !important;
  border: none !important;
  box-shadow: none !important;
}

#del-chatbot > .wrapper,
#del-chatbot .wrapper,
#del-chatbot .bubble-wrap {
  height: auto !important;
  max-height: none !important;
  background: transparent !important;
  border: none !important;
  padding: 4px 2px !important;
  overflow: visible !important;
}

/* Tombol opsi inline (HITL Setujui/Tolak & quick-reply) sejajar rapi di kiri */
#del-chatbot .options {
  display: flex !important;
  flex-direction: row !important;
  flex-wrap: wrap !important;
  justify-content: flex-start !important;
  align-items: center !important;
  gap: 8px !important;
  margin: 4px 0 8px 48px !important;
  padding: 0 !important;
}

#del-chatbot .options button.option {
  width: auto !important;
  min-width: unset !important;
  flex: 0 0 auto !important;
  padding: 7px 15px !important;
  border-radius: 10px !important;
  font-size: 0.85rem !important;
  font-weight: 600 !important;
  border: 1px solid var(--del-border) !important;
  background: var(--del-surface) !important;
  color: var(--del-text) !important;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.06) !important;
  transition: transform 0.12s ease, background 0.15s ease, border-color 0.15s ease !important;
}

#del-chatbot .options button.option:first-child {
  background: var(--del-navy) !important;
  border-color: var(--del-navy) !important;
  color: #ffffff !important;
}

#del-chatbot .options button.option:first-child:hover {
  background: var(--del-navy-hover) !important;
  transform: translateY(-1px);
}

#del-chatbot .options button.option:last-child:not(:first-child):hover {
  border-color: #dc2626 !important;
  color: var(--del-err-fg) !important;
  background: var(--del-err-bg) !important;
}

/* Pesan user rata kanan warna navy teks putih */
#del-chatbot .message.user {
  background: var(--del-navy) !important;
  color: #ffffff !important;
  border: none !important;
  border-radius: 16px 16px 4px 16px !important;
  padding: 11px 16px !important;
  max-width: 78% !important;
  font-size: 0.98rem !important;
  line-height: 1.55 !important;
  box-shadow: 0 2px 10px rgba(15, 76, 129, 0.14) !important;
}

#del-chatbot .message.user * {
  color: #ffffff !important;
}

/* Pesan asisten bersih tanpa kotak tebal */
#del-chatbot .message.bot {
  background: transparent !important;
  border: none !important;
  box-shadow: none !important;
  color: var(--del-text) !important;
  padding: 8px 4px !important;
  font-size: 1rem !important;
  line-height: 1.65 !important;
  max-width: 96% !important;
}

#del-chatbot .message-row {
  margin-bottom: 10px !important;
}

/* Empty State Hero + 4 Kartu Intent */
#del-chatbot .placeholder {
  padding: 18px 8px 8px 8px !important;
  text-align: center !important;
  display: flex !important;
  flex-direction: column !important;
  justify-content: flex-start !important;
  align-items: center !important;
  height: auto !important;
  min-height: 0 !important;
  overflow: visible !important;
}

#del-chatbot .placeholder-content {
  height: auto !important;
  overflow: visible !important;
}

.del-hero {
  max-width: 560px;
  margin: 0 auto 12px auto;
  text-align: center;
}

.del-hero-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 44px;
  height: 44px;
  border-radius: 14px;
  background: linear-gradient(135deg, #0f4c81, #0d9488);
  color: #ffffff;
  font-size: 1.35rem;
  margin-bottom: 10px;
  box-shadow: 0 6px 18px rgba(15, 76, 129, 0.22);
}

.del-hero h2 {
  margin: 0 0 6px 0 !important;
  font-size: 1.45rem !important;
  font-weight: 700 !important;
  letter-spacing: -0.02em;
  color: var(--del-text) !important;
}

.del-hero p {
  margin: 0 !important;
  font-size: 0.94rem !important;
  color: var(--del-muted) !important;
}

#del-chatbot .examples {
  display: grid !important;
  grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
  gap: 10px !important;
  max-width: 680px !important;
  margin: 8px auto 0 auto !important;
  padding: 0 4px !important;
}

#del-chatbot .examples button.example {
  display: flex !important;
  flex-direction: column !important;
  align-items: flex-start !important;
  justify-content: flex-start !important;
  text-align: left !important;
  white-space: pre-line !important;
  padding: 14px 16px !important;
  border-radius: 14px !important;
  border: 1px solid var(--del-border) !important;
  background: var(--del-surface) !important;
  color: var(--del-muted) !important;
  font-size: 0.85rem !important;
  font-weight: 400 !important;
  line-height: 1.5 !important;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.04) !important;
  transition: transform 0.15s ease, border-color 0.15s ease, box-shadow 0.15s ease !important;
}

#del-chatbot .examples button.example::first-line {
  font-size: 0.94rem !important;
  font-weight: 700 !important;
  color: var(--del-text) !important;
}

#del-chatbot .examples button.example:hover {
  transform: translateY(-1px);
  border-color: var(--del-navy) !important;
  box-shadow: var(--del-shadow) !important;
}

/* ==================== CHIP KONTEKS & INPUT MENYATU ==================== */
#del-context-chips {
  padding: 0 !important;
  margin: 0 !important;
  min-height: 0 !important;
  background: transparent !important;
}

.del-context-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  padding: 2px 4px 4px 4px;
}

.del-context-label {
  font-size: 0.75rem;
  color: var(--del-muted);
  font-weight: 600;
}

.del-ctx-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 0.76rem;
  font-weight: 600;
  background: var(--del-surface);
  border: 1px solid var(--del-border);
  color: var(--del-text);
}

.del-ctx-ticket {
  cursor: pointer;
  color: var(--del-info-fg);
  background: var(--del-info-bg);
  border-color: transparent;
}

.del-ctx-ticket:hover {
  filter: brightness(0.95);
}

.del-ctx-clear {
  border: none;
  background: transparent;
  color: var(--del-muted);
  font-size: 1rem;
  line-height: 1;
  cursor: pointer;
  padding: 0 5px;
  border-radius: 6px;
}

.del-ctx-clear:hover {
  color: var(--del-err-fg);
  background: var(--del-err-bg);
}

#del-input-dock {
  flex: 0 0 auto !important;
  position: sticky;
  bottom: 8px;
  z-index: 20;
  background: var(--del-surface);
  border: 1.5px solid var(--del-border);
  border-radius: 16px;
  padding: 6px 10px 6px 10px !important;
  gap: 2px !important;
  box-shadow: var(--del-shadow);
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}

#del-input-dock > *,
#del-input-dock .form {
  flex: 0 0 auto !important;
  background: transparent !important;
  border: none !important;
  box-shadow: none !important;
  padding: 0 !important;
  margin: 0 !important;
}

#del-input-dock:focus-within {
  border-color: var(--del-navy);
  box-shadow: 0 0 0 3px rgba(15, 76, 129, 0.14);
}

#del-user-input,
#del-user-input .wrap,
#del-user-input textarea {
  background: transparent !important;
  border: none !important;
  box-shadow: none !important;
}

#del-user-input textarea {
  font-size: 0.98rem !important;
  line-height: 1.55 !important;
  color: var(--del-text) !important;
  padding: 8px 10px !important;
}

#del-user-input .submit-button,
#del-user-input .stop-button {
  border-radius: 12px !important;
  width: 38px !important;
  height: 38px !important;
  min-width: 38px !important;
  padding: 0 !important;
  align-self: flex-end !important;
  margin-bottom: 2px !important;
}

#del-user-input .submit-button {
  background: var(--del-navy) !important;
  color: #ffffff !important;
}

#del-user-input .submit-button:hover {
  background: var(--del-navy-hover) !important;
}

#del-user-input .stop-button {
  background: #dc2626 !important;
  color: #ffffff !important;
  display: none !important;
}

body.del-generating #del-user-input .submit-button {
  display: none !important;
}

body.del-generating #del-user-input .stop-button {
  display: inline-flex !important;
}

.del-input-meta {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  padding: 2px 6px 0 6px;
  font-size: 0.76rem;
  color: var(--del-muted);
}

#del-char-counter {
  display: none;
  font-weight: 600;
  color: var(--del-warn-fg);
}

#del-char-counter.visible {
  display: inline-block;
}

.del-below-input-row {
  display: flex !important;
  align-items: center !important;
  justify-content: space-between !important;
  gap: 10px !important;
  padding: 0 4px !important;
}

.del-examples-toggle {
  min-width: unset !important;
  width: auto !important;
  flex: 0 0 auto !important;
  padding: 2px 10px !important;
  height: 28px !important;
  font-size: 0.78rem !important;
  border-radius: 999px !important;
  border: 1px solid var(--del-border) !important;
  background: var(--del-surface) !important;
  color: var(--del-muted) !important;
  box-shadow: none !important;
}

.del-disclaimer {
  font-size: 0.75rem;
  color: var(--del-muted);
  text-align: right;
  margin: 0;
}

#del-examples-drawer {
  background: var(--del-surface) !important;
  border: 1px solid var(--del-border) !important;
  border-radius: 12px !important;
  padding: 8px 10px !important;
  box-shadow: var(--del-shadow) !important;
}

.del-example-item-btn {
  text-align: left !important;
  justify-content: flex-start !important;
  font-size: 0.83rem !important;
  padding: 6px 10px !important;
  border-radius: 9px !important;
  border: 1px solid var(--del-border) !important;
  background: var(--del-surface-alt) !important;
  color: var(--del-text) !important;
  box-shadow: none !important;
}

.del-example-item-btn:hover {
  border-color: var(--del-navy) !important;
}

/* ==================== TYPING INDICATOR 3 TITIK ==================== */
.del-typing {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 2px;
}

.del-typing span {
  width: 7px;
  height: 7px;
  border-radius: 999px;
  background: var(--del-muted);
  opacity: 0.35;
  animation: delPulse 1.2s infinite ease-in-out;
}

.del-typing span:nth-child(2) { animation-delay: 0.2s; }
.del-typing span:nth-child(3) { animation-delay: 0.4s; }

@keyframes delPulse {
  0%, 80%, 100% { opacity: 0.3; transform: scale(0.9); }
  40% { opacity: 1; transform: scale(1.1); }
}

/* ==================== SITASI INTERAKTIF & KARTU KONFIRMASI ==================== */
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
  box-shadow: 0 2px 6px rgba(15, 76, 129, 0.22);
}

/* Inline options buttons di Gradio Chatbot */
#del-chatbot .options,
#del-chatbot [class*="options"] {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
}

.del-confirm-box {
  border: 1.5px solid #d97706;
  border-radius: 14px;
  padding: 12px 14px;
  background: var(--del-warn-bg);
  color: var(--del-warn-fg);
}

.del-confirm-title {
  font-weight: 700;
  font-size: 0.94rem;
  margin-bottom: 4px;
}

.del-confirm-desc {
  margin: 0 0 8px 0;
  font-size: 0.85rem;
}

.del-confirm-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.84rem;
}

.del-confirm-table td {
  padding: 3px 6px;
  border-top: 1px solid rgba(217, 119, 6, 0.22);
  vertical-align: top;
}

.del-confirm-k {
  font-weight: 600;
  width: 34%;
  white-space: nowrap;
}

/* ==================== INSPEKTUR SIDEBAR ==================== */
#del-inspector-sidebar {
  background: var(--del-surface) !important;
  border-left: 1px solid var(--del-border) !important;
  z-index: 60 !important;
}

#del-inspector-sidebar > button.toggle-button {
  position: fixed !important;
  right: -9999px !important;
  opacity: 0 !important;
  pointer-events: none !important;
}

.del-sidebar-hdr {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--del-border);
  margin-bottom: 4px;
}

.del-panel-stack {
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: calc(100dvh - 180px);
  overflow-y: auto;
  padding-right: 4px;
}

.del-card {
  border: 1px solid var(--del-border);
  background: var(--del-surface);
  color: var(--del-text);
  border-radius: 12px;
  padding: 12px 14px;
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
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
  font-size: 0.9rem;
  color: var(--del-text);
}

.del-tag {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 0.72rem;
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
  border-radius: 10px;
  padding: 8px 11px;
  background: var(--del-surface);
  color: var(--del-text);
}

details.del-tech-details {
  background: var(--del-surface-alt);
  margin-top: 6px;
  font-size: 0.82rem;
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
  font-size: 0.76rem;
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
  border-radius: 10px;
  font-size: 0.85rem;
  border: 1px solid transparent;
}

.del-alert-warn {
  background: var(--del-warn-bg);
  color: var(--del-warn-fg);
  border-color: rgba(217, 119, 6, 0.35);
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

.del-empty-box {
  padding: 18px 14px;
  border-radius: 12px;
  border: 1px dashed var(--del-border);
  text-align: center;
  color: var(--del-muted);
  font-size: 0.86rem;
}

/* ==================== AKSESIBILITAS & REDUCED MOTION ==================== */
button:focus-visible,
textarea:focus-visible,
input:focus-visible,
summary:focus-visible,
a:focus-visible {
  outline: 2px solid var(--del-navy) !important;
  outline-offset: 2px !important;
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important;
    scroll-behavior: auto !important;
  }
}

/* Pesan proses (akordeon dalam chat via Gradio metadata) */
#del-chatbot .message.thought,
#del-chatbot .thought {
  background: var(--del-surface-alt) !important;
  border: 1px solid var(--del-border) !important;
  border-radius: 12px !important;
  padding: 6px 12px !important;
  font-size: 0.84rem !important;
  color: var(--del-muted) !important;
  box-shadow: none !important;
}

/* ==================== KARTU HASIL TERSTRUKTUR (cards.py) ==================== */
.del-res-card {
  margin-top: 10px;
  padding: 12px 14px;
  border-radius: 14px;
  border: 1px solid var(--del-border);
  background: var(--del-surface);
  color: var(--del-text);
  box-shadow: 0 2px 10px rgba(15, 23, 42, 0.04);
  font-size: 0.88rem;
  line-height: 1.5;
}

.del-card-err {
  border-color: rgba(220, 38, 38, 0.35);
  background: var(--del-err-bg);
  color: var(--del-err-fg);
}

.del-card-banner {
  font-size: 0.78rem;
  font-weight: 700;
  padding: 4px 9px;
  border-radius: 8px;
  margin-bottom: 8px;
  display: inline-block;
}

.del-card-banner-ok { background: var(--del-ok-bg); color: var(--del-ok-fg); }
.del-card-banner-warn { background: var(--del-warn-bg); color: var(--del-warn-fg); }

.del-card-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 6px;
}

.del-ticket-id {
  font-weight: 700;
  font-size: 0.96rem;
  color: var(--del-navy);
}

.del-card-place {
  font-weight: 600;
  color: var(--del-text);
}

.del-urg-pill {
  font-size: 0.72rem;
  font-weight: 700;
  padding: 2px 9px;
  border-radius: 999px;
  text-transform: uppercase;
}

.del-urg-kritis { background: #dc2626; color: #ffffff; }
.del-urg-tinggi { background: var(--del-warn-bg); color: var(--del-warn-fg); }
.del-urg-sedang { background: var(--del-info-bg); color: var(--del-info-fg); }
.del-urg-rendah { background: var(--del-ok-bg); color: var(--del-ok-fg); }

.del-card-sub {
  font-size: 0.8rem;
  color: var(--del-muted);
  margin-bottom: 6px;
}

.del-stepper {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin: 8px 0;
  padding: 8px 10px;
  border-radius: 10px;
  background: var(--del-surface-alt);
}

.del-step-node {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 0.75rem;
  padding: 2px 8px;
  border-radius: 999px;
  color: var(--del-muted);
}

.del-step-dot {
  width: 7px;
  height: 7px;
  border-radius: 999px;
  background: var(--del-border);
}

.del-step-node.is-done {
  color: var(--del-ok-fg);
  background: var(--del-ok-bg);
}

.del-step-node.is-done .del-step-dot { background: #16a34a; }

.del-step-node.is-active {
  color: #ffffff;
  background: var(--del-navy);
  font-weight: 700;
}

.del-step-node.is-active .del-step-dot { background: #ffffff; }

.del-card-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 10px 16px;
  font-size: 0.81rem;
  color: var(--del-muted);
  margin-top: 4px;
}

.del-card-note, .del-card-hint {
  margin-top: 6px;
  font-size: 0.83rem;
}

.del-card-subhdr {
  margin-top: 8px;
  margin-bottom: 4px;
  font-size: 0.8rem;
  font-weight: 700;
  color: var(--del-muted);
}

.del-muted-sm {
  font-size: 0.76rem;
  color: var(--del-muted);
}

.del-route-crumb {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
  padding: 7px 9px;
  border-radius: 10px;
  background: var(--del-surface-alt);
  margin: 4px 0 6px 0;
}

.del-route-node {
  font-size: 0.8rem;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 8px;
  background: var(--del-surface);
  border: 1px solid var(--del-border);
}

.del-route-arrow {
  color: var(--del-teal);
  font-weight: 700;
}

.del-card-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.8rem;
  margin-top: 4px;
}

.del-card-table th, .del-card-table td {
  text-align: left;
  padding: 5px 6px;
  border-bottom: 1px solid var(--del-border);
  vertical-align: top;
}

.del-card-table th {
  font-weight: 700;
  color: var(--del-muted);
  font-size: 0.75rem;
}

.del-cap-wrap {
  display: flex;
  align-items: center;
  gap: 6px;
}

.del-cap-track {
  width: 64px;
  height: 7px;
  border-radius: 999px;
  background: var(--del-border);
  overflow: hidden;
  flex-shrink: 0;
}

.del-cap-fill {
  height: 100%;
  background: linear-gradient(90deg, #0d9488, #0f4c81);
}

.del-w-0 { width: 0%; }
.del-w-10 { width: 10%; }
.del-w-20 { width: 20%; }
.del-w-30 { width: 30%; }
.del-w-40 { width: 40%; }
.del-w-50 { width: 50%; }
.del-w-60 { width: 60%; }
.del-w-70 { width: 70%; }
.del-w-80 { width: 80%; }
.del-w-90 { width: 90%; }
.del-w-100 { width: 100%; }

.del-eq-list {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.del-eq-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  padding: 5px 8px;
  border-radius: 8px;
  background: var(--del-surface-alt);
}

.del-cited-strip {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px dashed var(--del-border);
}

.del-cited-lbl {
  font-size: 0.76rem;
  font-weight: 700;
  color: var(--del-muted);
}

.del-cite-pill {
  display: inline-flex;
  align-items: center;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 0.76rem;
  font-weight: 600;
  background: var(--del-info-bg);
  color: var(--del-info-fg) !important;
  text-decoration: none !important;
}

.del-cite-pill:hover { filter: brightness(0.94); }

/* ==================== PANEL TIKET, LAPOR CEPAT & SEGMENTED PERAN ==================== */
.del-role-pills {
  flex: 0 0 auto !important;
  width: auto !important;
  background: var(--del-surface-alt) !important;
  border: 1px solid var(--del-border) !important;
  border-radius: 10px !important;
  padding: 2px !important;
}

.del-role-pills .wrap {
  display: flex !important;
  flex-wrap: nowrap !important;
  gap: 2px !important;
}

.del-role-pills label {
  padding: 4px 9px !important;
  margin: 0 !important;
  border: none !important;
  border-radius: 8px !important;
  background: transparent !important;
  font-size: 0.77rem !important;
  font-weight: 600 !important;
  color: var(--del-muted) !important;
  cursor: pointer !important;
  box-shadow: none !important;
}

.del-role-pills label input[type="radio"] {
  display: none !important;
}

.del-role-pills label.selected,
.del-role-pills label:has(input:checked) {
  background: var(--del-surface) !important;
  color: var(--del-navy) !important;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.1) !important;
}

#del-tickets-drawer {
  position: fixed;
  top: 64px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 60;
  width: min(820px, calc(100vw - 24px));
  max-height: 78vh;
  overflow-y: auto;
  padding: 14px 16px !important;
  background: var(--del-surface) !important;
  border: 1px solid var(--del-border) !important;
  border-radius: 14px !important;
  box-shadow: 0 12px 36px rgba(15, 23, 42, 0.16) !important;
}

#del-quick-report-box {
  width: 100%;
  max-width: 820px;
  margin: 8px auto 0 auto !important;
  padding: 12px 14px !important;
  background: var(--del-surface) !important;
  border: 1px solid var(--del-border) !important;
  border-radius: 14px !important;
  box-shadow: var(--del-shadow) !important;
}

/* ==================== RESPONSIF MOBILE (<= 768px) ==================== */
@media (max-width: 768px) {
  #del-topbar {
    height: auto !important;
    min-height: 48px;
    padding: 4px 8px !important;
    gap: 4px !important;
    flex-wrap: wrap !important;
  }
  .del-role-pills {
    order: 3;
    width: 100% !important;
    justify-content: center !important;
  }
  .del-role-pills label {
    padding: 2px 8px !important;
    font-size: 0.72rem !important;
  }
  .del-role-pills .wrap {
    justify-content: center !important;
    width: 100% !important;
  }
  .del-brand-bar {
    gap: 6px !important;
  }
  .del-brand-title {
    font-size: 0.9rem !important;
    gap: 5px !important;
  }
  .del-logo-svg {
    width: 17px !important;
    height: 17px !important;
  }
  .del-mode-pill {
    font-size: 0.6rem !important;
    padding: 1px 5px !important;
  }
  .del-status-chip {
    display: none !important;
  }
  .del-topbar-actions {
    gap: 4px !important;
  }
  .del-hdr-btn .del-btn-lbl {
    display: none;
  }
  .del-hdr-btn {
    height: 30px !important;
    padding: 0 7px !important;
    min-width: 30px !important;
    font-size: 0.78rem !important;
  }
  #del-chat-shell {
    padding: 8px 10px 10px 10px !important;
  }
  #del-chatbot {
    min-height: 220px !important;
  }
  #del-chatbot .placeholder {
    padding: 6px 2px 4px 2px !important;
  }
  .del-hero-badge {
    width: 36px;
    height: 36px;
    font-size: 1.1rem;
    margin-bottom: 6px;
  }
  .del-hero h2 {
    font-size: 1.18rem !important;
  }
  .del-hero p {
    font-size: 0.86rem !important;
  }
  #del-chatbot .examples {
    grid-template-columns: 1fr !important;
    gap: 8px !important;
  }
  #del-chatbot .examples button.example {
    padding: 10px 12px !important;
  }
  #del-chatbot .options {
    margin-left: 0 !important;
  }
  #del-input-dock {
    position: sticky;
    bottom: 6px;
    z-index: 20;
  }
  .del-below-input-row {
    flex-direction: column !important;
    align-items: flex-start !important;
    gap: 4px !important;
  }
  .del-disclaimer {
    text-align: left;
  }
  #del-inspector-sidebar {
    width: 100vw !important;
    max-width: 100vw !important;
  }
  .del-health-grid {
    grid-template-columns: 1fr;
  }
}

.del-hidden-trigger {
  position: absolute !important;
  width: 1px !important;
  height: 1px !important;
  opacity: 0 !important;
  pointer-events: none !important;
  overflow: hidden !important;
}
"""


CUSTOM_JS = """
() => {
  if (window.__delMaintOpsBound) return;
  window.__delMaintOpsBound = true;

  // Terapkan preferensi tema tersimpan
  try {
    if (localStorage.getItem("del_maintops_theme") === "dark") {
      document.body.classList.add("dark");
    }
  } catch (e) {}

  // Helper buka/tutup Sidebar Inspektur
  const isSidebarOpen = () => {
    const sb = document.getElementById("del-inspector-sidebar");
    return Boolean(sb && sb.classList.contains("open"));
  };

  const toggleSidebar = (forceOpen = null) => {
    const sb = document.getElementById("del-inspector-sidebar");
    if (!sb) return;
    const btn = sb.querySelector("button.toggle-button");
    if (!btn) return;
    const openNow = isSidebarOpen();
    if (forceOpen === true && openNow) return;
    if (forceOpen === false && !openNow) return;
    btn.click();
  };

  // Set aria-label pada tombol submit/stop bawaan Textbox secara berkala saat DOM berubah
  const applyAriaLabels = () => {
    const tb = document.getElementById("del-user-input");
    if (tb) {
      const sub = tb.querySelector(".submit-button");
      if (sub && !sub.getAttribute("aria-label")) sub.setAttribute("aria-label", "Kirim pesan");
      const stp = tb.querySelector(".stop-button");
      if (stp && !stp.getAttribute("aria-label")) stp.setAttribute("aria-label", "Hentikan generasi");
    }
    // Tampilkan tombol Stop hanya saat asisten sedang memproses (.del-typing atau akordeon pending)
    const isGenerating = Boolean(
      document.querySelector("#del-chatbot .del-typing, #del-chatbot .pending")
    );
    document.body.classList.toggle("del-generating", isGenerating);
  };
  applyAriaLabels();
  const observer = new MutationObserver(applyAriaLabels);
  observer.observe(document.body, { childList: true, subtree: true });

  // Penghitung karakter halus hanya saat >= 1800 dari 2000
  document.addEventListener("input", (ev) => {
    const ta = ev.target;
    if (!ta || !ta.closest || !ta.closest("#del-user-input")) return;
    const counter = document.getElementById("del-char-counter");
    if (!counter) return;
    const len = (ta.value || "").length;
    if (len >= 1800) {
      counter.textContent = `${len} / 2000 karakter`;
      counter.classList.add("visible");
    } else {
      counter.classList.remove("visible");
    }
  });

  document.addEventListener("click", (ev) => {
    const target = ev.target;
    if (!target || !target.closest) return;

    // 1. Toggle Sidebar Inspektur dari header atau tombol tutup sidebar
    if (target.closest("#del-inspector-btn") || target.closest("#del-sidebar-close-btn")) {
      ev.preventDefault();
      toggleSidebar();
      return;
    }

    // 2. Toggle mode terang / gelap
    if (target.closest("#del-theme-btn")) {
      ev.preventDefault();
      const darkNow = document.body.classList.toggle("dark");
      try {
        localStorage.setItem("del_maintops_theme", darkNow ? "dark" : "light");
      } catch (e) {}
      return;
    }

    // 3. Klik chip tiket di konteks aktif -> isi input & fokus
    const ctxChip = target.closest(".del-ctx-ticket[data-fill-query]");
    if (ctxChip) {
      ev.preventDefault();
      const ta = document.querySelector("#del-user-input textarea");
      if (ta) {
        ta.value = ctxChip.getAttribute("data-fill-query") || "";
        ta.dispatchEvent(new Event("input", { bubbles: true }));
        ta.focus();
      }
      return;
    }

    // 4. Klik tombol × kosongkan konteks -> picu tombol Gradio tersembunyi
    if (target.closest("#del-ctx-clear-trigger")) {
      ev.preventDefault();
      const clr = document.querySelector("#del-clear-ctx-hidden-btn");
      if (clr) clr.click();
      return;
    }

    // 5. Klik sitasi [SOP-XX] di dalam chat -> buka Inspektur, tab Sumber, sorot kartu
    const link = target.closest('a[href^="#source-card-"]');
    if (!link) return;
    ev.preventDefault();
    const targetId = (link.getAttribute("href") || "").slice(1);
    if (!targetId) return;

    toggleSidebar(true);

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
    }, 140);
  });
}
"""
