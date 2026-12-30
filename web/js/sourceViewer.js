/**
 * Visor modal ligero con iframe para fuentes oficiales externas (CPSM / ACTV).
 * Incluye cabecera con "Abrir aparte" y barra de respaldo visible por si el
 * portal de destino bloquea el embebido mediante X-Frame-Options o CSP.
 */

import { getCurrentLang } from "./i18n.js";

let backdropEl = null;
let dialogEl = null;
let titleEl = null;
let extLinkEl = null;
let fallbackEl = null;
let fallbackLinkEl = null;
let iframeEl = null;

const VIEWER_COPY = {
  es: {
    openExternal: "Abrir aparte ↗",
    close: "Cerrar visor",
    fallbackHint:
      "Si el portal oficial bloquea la vista integrada (X-Frame-Options / CSP) y ves el recuadro en blanco, usa «Abrir aparte».",
  },
  it: {
    openExternal: "Apri a parte ↗",
    close: "Chiudi visualizzatore",
    fallbackHint:
      "Se il portale ufficiale blocca l'anteprima integrata (X-Frame-Options / CSP) e vedi il riquadro vuoto, usa «Apri a parte».",
  },
  en: {
    openExternal: "Open externally ↗",
    close: "Close viewer",
    fallbackHint:
      "If the official portal blocks embedded viewing (X-Frame-Options / CSP) and the frame appears blank, use \"Open externally\".",
  },
};

function getCopy() {
  const lang = getCurrentLang();
  return VIEWER_COPY[lang] || VIEWER_COPY.es;
}

export function closeSourceViewer() {
  if (dialogEl) {
    dialogEl.classList.remove("is-open");
    dialogEl.setAttribute("aria-hidden", "true");
  }
  if (backdropEl) {
    backdropEl.classList.remove("is-open");
  }
  if (iframeEl) {
    iframeEl.removeAttribute("src");
  }
}

function ensureViewerElements() {
  if (dialogEl && backdropEl) {
    return;
  }

  backdropEl = document.createElement("div");
  backdropEl.className = "source-viewer-backdrop";
  backdropEl.addEventListener("click", closeSourceViewer);

  dialogEl = document.createElement("section");
  dialogEl.className = "source-viewer";
  dialogEl.setAttribute("role", "dialog");
  dialogEl.setAttribute("aria-modal", "true");
  dialogEl.setAttribute("aria-labelledby", "source-viewer-title");
  dialogEl.setAttribute("aria-hidden", "true");

  const header = document.createElement("header");
  header.className = "source-viewer-header";

  titleEl = document.createElement("h3");
  titleEl.id = "source-viewer-title";
  titleEl.className = "source-viewer-title";

  const actions = document.createElement("div");
  actions.className = "source-viewer-actions";

  extLinkEl = document.createElement("a");
  extLinkEl.className = "source-viewer-ext";
  extLinkEl.target = "_blank";
  extLinkEl.rel = "noopener noreferrer";

  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.className = "source-viewer-close";
  closeBtn.textContent = "×";
  closeBtn.addEventListener("click", closeSourceViewer);

  actions.append(extLinkEl, closeBtn);
  header.append(titleEl, actions);

  fallbackEl = document.createElement("div");
  fallbackEl.className = "source-viewer-fallback";

  const fallbackText = document.createElement("span");
  fallbackText.className = "source-viewer-fallback-text";

  fallbackLinkEl = document.createElement("a");
  fallbackLinkEl.className = "source-viewer-fallback-link";
  fallbackLinkEl.target = "_blank";
  fallbackLinkEl.rel = "noopener noreferrer";

  fallbackEl.append(fallbackText, fallbackLinkEl);

  iframeEl = document.createElement("iframe");
  iframeEl.className = "source-viewer-iframe";
  iframeEl.setAttribute("referrerpolicy", "no-referrer-when-downgrade");
  iframeEl.addEventListener("error", () => {
    if (fallbackEl) {
      fallbackEl.classList.add("is-alert");
    }
  });

  dialogEl.append(header, fallbackEl, iframeEl);
  document.body.append(backdropEl, dialogEl);

  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && dialogEl?.classList.contains("is-open")) {
      closeSourceViewer();
    }
  });
}

export function openSourceViewer({ url, title = "Fuente oficial" } = {}) {
  if (!url) {
    return;
  }
  ensureViewerElements();
  const copy = getCopy();

  titleEl.textContent = String(title || "Fuente oficial");
  extLinkEl.href = url;
  extLinkEl.textContent = copy.openExternal;

  const closeBtn = dialogEl.querySelector(".source-viewer-close");
  if (closeBtn) {
    closeBtn.setAttribute("aria-label", copy.close);
  }

  const fallbackText = fallbackEl.querySelector(".source-viewer-fallback-text");
  if (fallbackText) {
    fallbackText.textContent = copy.fallbackHint;
  }
  fallbackLinkEl.href = url;
  fallbackLinkEl.textContent = copy.openExternal;
  fallbackEl.classList.add("is-alert");

  iframeEl.title = String(title || "Fuente oficial");
  iframeEl.src = url;

  backdropEl.classList.add("is-open");
  dialogEl.classList.add("is-open");
  dialogEl.setAttribute("aria-hidden", "false");
}

export function bindSourceLink(anchorEl, titleOrGetter) {
  if (!anchorEl) {
    return;
  }
  anchorEl.addEventListener("click", (ev) => {
    const href = anchorEl.getAttribute("href");
    if (!href) {
      return;
    }
    ev.preventDefault();
    ev.stopPropagation();
    const resolvedTitle =
      typeof titleOrGetter === "function" ? titleOrGetter() : titleOrGetter;
    openSourceViewer({ url: href, title: resolvedTitle });
  });
}
