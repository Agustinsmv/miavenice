/**
 * Visor integrado de Wikipedia (panel lateral en escritorio / bottom sheet en móvil)
 * y cliente ligero con caché en memoria para Wikipedia REST API v1.
 * Contrato desacoplado pensado para replicarse en Flutter.
 */

import { getCurrentLang } from "./i18n.js";
import { normalizeExternalUrl } from "./supabase.js";

const summaryCache = new Map();
const inflightCache = new Map();

let backdropEl = null;
let drawerEl = null;
let bodyEl = null;
let footerEl = null;
let currentDrawerItem = null;
let activeLoadSeq = 0;

const DRAWER_COPY = {
  es: {
    loading: "Cargando resumen de Wikipedia...",
    readFull: "Leer artículo completo ↗",
    attribution: "Contenido procedente de Wikipedia (CC BY-SA).",
    fallback: "No se pudo cargar la vista previa aquí, pero puedes abrir el artículo directamente.",
    close: "Cerrar panel de Wikipedia",
  },
  it: {
    loading: "Caricamento riepilogo Wikipedia...",
    readFull: "Leggi l'articolo completo ↗",
    attribution: "Contenuto proveniente da Wikipedia (CC BY-SA).",
    fallback: "Impossibile caricare l'anteprima qui, ma puoi aprire l'articolo direttamente.",
    close: "Chiudi pannello Wikipedia",
  },
  en: {
    loading: "Loading Wikipedia summary...",
    readFull: "Read full article ↗",
    attribution: "Content from Wikipedia (CC BY-SA).",
    fallback: "Could not load the preview here, but you can open the article directly.",
    close: "Close Wikipedia panel",
  },
  vec: {
    loading: "Cargamento sunto Wikipedia...",
    readFull: "Łexi l'artìcoło conpleto ↗",
    attribution: "Contegnù da Wikipedia (CC BY-SA).",
    fallback: "Inposìbiłe cargar l'anteprima cuà, ma te połi vèrxar l'artìcoło direto.",
    close: "Sara paneło Wikipedia",
  },
};

function getDrawerCopy() {
  const lang = getCurrentLang();
  return DRAWER_COPY[lang] || DRAWER_COPY.es;
}

export function getCandidateWikiUrls(item) {
  const lang = getCurrentLang();
  const ordered =
    lang === "es"
      ? [item?.wikipedia_es, item?.wikipedia_it, item?.wikipedia_en]
      : lang === "en"
        ? [item?.wikipedia_en, item?.wikipedia_it, item?.wikipedia_es]
        : [item?.wikipedia_it, item?.wikipedia_en, item?.wikipedia_es];
  const seen = new Set();
  const out = [];
  for (const raw of ordered) {
    const url = normalizeExternalUrl(raw);
    if (url && !seen.has(url)) {
      seen.add(url);
      out.push(url);
    }
  }
  return out;
}

export function resolveLocalizedWikiUrl(item) {
  return getCandidateWikiUrls(item)[0] || null;
}

function parseWikipediaUrl(wikiUrl) {
  const normalized = normalizeExternalUrl(wikiUrl);
  if (!normalized) {
    return null;
  }
  try {
    const parsed = new URL(normalized);
    const hostMatch = parsed.hostname.match(/^([a-z-]+)\.wikipedia\.org$/i);
    if (!hostMatch) {
      return null;
    }
    const lang = hostMatch[1].toLowerCase();
    const pathMatch = parsed.pathname.match(/^\/wiki\/(.+)$/);
    if (!pathMatch) {
      return null;
    }
    const title = decodeURIComponent(pathMatch[1]);
    return { lang, title, pageUrl: normalized };
  } catch {
    return null;
  }
}

/**
 * Consulta la API REST de Wikipedia con caché en memoria.
 * Devuelve { title, extract, thumbnailUrl, pageUrl, lang } o null.
 */
export async function fetchWikiSummary(wikiUrl) {
  const parsed = parseWikipediaUrl(wikiUrl);
  if (!parsed) {
    return null;
  }

  const cacheKey = `${parsed.lang}:${parsed.title}`;
  if (summaryCache.has(cacheKey)) {
    return summaryCache.get(cacheKey);
  }
  if (inflightCache.has(cacheKey)) {
    return inflightCache.get(cacheKey);
  }

  const encodedTitle = encodeURIComponent(parsed.title.replace(/ /g, "_"));
  const apiUrl = `https://${parsed.lang}.wikipedia.org/api/rest_v1/page/summary/${encodedTitle}`;

  const promise = (async () => {
    try {
      const resp = await fetch(apiUrl, {
        headers: { Accept: "application/json" },
      });
      if (!resp.ok) {
        summaryCache.set(cacheKey, null);
        return null;
      }
      const data = await resp.json();
      const title = String(data?.title || parsed.title.replace(/_/g, " ")).trim();
      const extract = String(data?.extract || "").trim();
      if (!extract) {
        summaryCache.set(cacheKey, null);
        return null;
      }
      const normalized = {
        title,
        extract,
        thumbnailUrl: data?.thumbnail?.source || null,
        pageUrl: data?.content_urls?.desktop?.page || parsed.pageUrl,
        lang: parsed.lang,
      };
      summaryCache.set(cacheKey, normalized);
      return normalized;
    } catch {
      summaryCache.set(cacheKey, null);
      return null;
    } finally {
      inflightCache.delete(cacheKey);
    }
  })();

  inflightCache.set(cacheKey, promise);
  return promise;
}

export function closeWikiDrawer() {
  activeLoadSeq += 1;
  currentDrawerItem = null;
  if (drawerEl) {
    drawerEl.classList.remove("is-open");
    drawerEl.setAttribute("aria-hidden", "true");
  }
  if (backdropEl) {
    backdropEl.classList.remove("is-open");
  }
}

function ensureDrawerElements() {
  if (drawerEl && backdropEl) {
    return;
  }

  backdropEl = document.createElement("div");
  backdropEl.className = "wiki-drawer-backdrop";
  backdropEl.addEventListener("click", closeWikiDrawer);

  drawerEl = document.createElement("aside");
  drawerEl.className = "wiki-drawer";
  drawerEl.setAttribute("role", "dialog");
  drawerEl.setAttribute("aria-modal", "true");
  drawerEl.setAttribute("aria-labelledby", "wiki-drawer-title");
  drawerEl.setAttribute("aria-hidden", "true");

  const header = document.createElement("div");
  header.className = "wiki-drawer-header";

  const badge = document.createElement("span");
  badge.className = "wiki-drawer-badge";
  badge.textContent = "Wikipedia";

  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.className = "wiki-drawer-close";
  closeBtn.textContent = "×";
  closeBtn.addEventListener("click", closeWikiDrawer);

  header.append(badge, closeBtn);

  bodyEl = document.createElement("div");
  bodyEl.className = "wiki-drawer-body";

  footerEl = document.createElement("div");
  footerEl.className = "wiki-drawer-footer";

  drawerEl.append(header, bodyEl, footerEl);
  document.body.append(backdropEl, drawerEl);

  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && drawerEl?.classList.contains("is-open")) {
      closeWikiDrawer();
    }
  });
}

function renderExternalButton(url, label) {
  footerEl.innerHTML = "";
  const extLink = document.createElement("a");
  extLink.className = "wiki-drawer-ext-link";
  extLink.href = url;
  extLink.target = "_blank";
  extLink.rel = "noopener noreferrer";
  extLink.textContent = label;
  footerEl.appendChild(extLink);
}

export async function openWikiDrawer(item) {
  const wikiUrl = resolveLocalizedWikiUrl(item);
  if (!wikiUrl) {
    return;
  }

  ensureDrawerElements();
  currentDrawerItem = item;
  const loadSeq = ++activeLoadSeq;
  const copy = getDrawerCopy();

  const closeBtn = drawerEl.querySelector(".wiki-drawer-close");
  if (closeBtn) {
    closeBtn.setAttribute("aria-label", copy.close);
  }

  bodyEl.innerHTML = "";
  const loadingEl = document.createElement("p");
  loadingEl.className = "wiki-drawer-loading";
  loadingEl.textContent = copy.loading;
  bodyEl.appendChild(loadingEl);
  renderExternalButton(wikiUrl, copy.readFull);

  backdropEl.classList.add("is-open");
  drawerEl.classList.add("is-open");
  drawerEl.setAttribute("aria-hidden", "false");

  const candidates = getCandidateWikiUrls(item);
  let summary = null;
  let resolvedUrl = wikiUrl;
  for (const candidate of candidates) {
    summary = await fetchWikiSummary(candidate);
    if (loadSeq !== activeLoadSeq) {
      return;
    }
    if (summary) {
      resolvedUrl = summary.pageUrl || candidate;
      break;
    }
  }

  bodyEl.innerHTML = "";
  if (!summary) {
    const fallbackTitle = document.createElement("h3");
    fallbackTitle.id = "wiki-drawer-title";
    fallbackTitle.className = "wiki-drawer-title";
    fallbackTitle.textContent = String(item?.nombre || "Wikipedia");

    const fallbackMsg = document.createElement("p");
    fallbackMsg.className = "wiki-drawer-fallback";
    fallbackMsg.textContent = copy.fallback;

    bodyEl.append(fallbackTitle, fallbackMsg);
    renderExternalButton(resolvedUrl, copy.readFull);
    return;
  }

  renderExternalButton(resolvedUrl, copy.readFull);

  if (summary.thumbnailUrl) {
    const img = document.createElement("img");
    img.className = "wiki-drawer-thumb";
    img.src = summary.thumbnailUrl;
    img.alt = summary.title;
    img.loading = "lazy";
    bodyEl.appendChild(img);
  }

  const titleEl = document.createElement("h3");
  titleEl.id = "wiki-drawer-title";
  titleEl.className = "wiki-drawer-title";
  titleEl.textContent = summary.title;

  const extractEl = document.createElement("p");
  extractEl.className = "wiki-drawer-extract";
  extractEl.textContent = summary.extract;

  const attrEl = document.createElement("p");
  attrEl.className = "wiki-drawer-attribution";
  attrEl.textContent = copy.attribution;

  bodyEl.append(titleEl, extractEl, attrEl);
  renderExternalButton(summary.pageUrl || wikiUrl, copy.readFull);
}

export function refreshOpenWikiDrawer() {
  if (drawerEl?.classList.contains("is-open") && currentDrawerItem) {
    openWikiDrawer(currentDrawerItem);
  }
}
