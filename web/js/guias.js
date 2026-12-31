/**
 * Directorio independiente de guías oficiales (`public.guias_oficiales`).
 * Sin coordenadas ni marcadores de mapa.
 */

import { applyTranslations, getCurrentLang, t } from "./i18n.js";
import "./helpModal.js";
import { getGuiasOficiales } from "./supabase.js";

let allGuides = [];
let searchTerm = "";
const selectedLanguages = new Set();

function normalizeLanguages(raw) {
  if (!Array.isArray(raw)) {
    return [];
  }
  return raw
    .map((item) => String(item || "").trim())
    .filter((item) => item.length > 0);
}

function formatProvincias(raw) {
  if (Array.isArray(raw)) {
    return raw.map((p) => String(p || "").trim()).filter(Boolean).join(", ");
  }
  if (typeof raw === "string") {
    return raw.trim();
  }
  return "";
}

function extractUniqueLanguages(guides) {
  const langs = new Set();
  for (const guide of guides) {
    for (const lang of normalizeLanguages(guide.idiomas)) {
      langs.add(lang);
    }
  }
  return Array.from(langs).sort((a, b) => a.localeCompare(b));
}

function syncLangChipStates() {
  const chips = document.querySelectorAll("#guias-lang-filter .layer-chip[data-lang]");
  const isAll = selectedLanguages.size === 0;
  chips.forEach((chip) => {
    const lang = chip.dataset.lang || "";
    const active = lang === "" ? isAll : selectedLanguages.has(lang);
    chip.classList.toggle("is-active", active);
    chip.setAttribute("aria-pressed", String(active));
  });
}

function renderLanguageChips(languages) {
  const container = document.getElementById("guias-lang-filter");
  if (!container) {
    return;
  }

  container.innerHTML = "";

  const allBtn = document.createElement("button");
  allBtn.type = "button";
  allBtn.className = "layer-chip is-active";
  allBtn.dataset.lang = "";
  allBtn.setAttribute("aria-pressed", "true");
  allBtn.setAttribute("data-i18n", "guides.allLangs");
  allBtn.textContent = t("guides.allLangs");
  allBtn.addEventListener("click", () => {
    selectedLanguages.clear();
    syncLangChipStates();
    applyFiltersAndRender();
  });
  container.appendChild(allBtn);

  for (const lang of languages) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "layer-chip";
    btn.dataset.lang = lang;
    btn.setAttribute("aria-pressed", "false");
    btn.textContent = lang;
    btn.addEventListener("click", () => {
      if (selectedLanguages.has(lang)) {
        selectedLanguages.delete(lang);
      } else {
        selectedLanguages.add(lang);
      }
      syncLangChipStates();
      applyFiltersAndRender();
    });
    container.appendChild(btn);
  }
}

async function copyEmailToClipboard(email, button) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(email);
    } else {
      const temp = document.createElement("textarea");
      temp.value = email;
      temp.style.position = "fixed";
      temp.style.opacity = "0";
      document.body.appendChild(temp);
      temp.select();
      document.execCommand("copy");
      temp.remove();
    }
    button.classList.add("is-copied");
    button.textContent = t("guides.copied");
    setTimeout(() => {
      button.classList.remove("is-copied");
      button.textContent = `${t("guides.copyEmail")}: ${email}`;
    }, 1800);
  } catch (err) {
    console.warn("[guias] No se pudo copiar el email:", err);
  }
}

function renderStatusMessage(text, isError = false) {
  const grid = document.getElementById("guias-grid");
  const countEl = document.getElementById("guias-count");
  if (countEl) {
    countEl.textContent = "0";
  }
  if (!grid) {
    return;
  }
  grid.innerHTML = "";
  const p = document.createElement("p");
  p.className = isError ? "guias-status is-error" : "guias-status";
  p.textContent = text;
  grid.appendChild(p);
}

function renderGuides(guides) {
  const grid = document.getElementById("guias-grid");
  const countEl = document.getElementById("guias-count");
  if (countEl) {
    countEl.textContent = String(guides.length);
  }
  if (!grid) {
    return;
  }

  if (guides.length === 0) {
    renderStatusMessage(t("guides.empty"));
    return;
  }

  grid.innerHTML = "";
  for (const guide of guides) {
    const card = document.createElement("article");
    card.className = "guia-card";

    const header = document.createElement("div");
    header.className = "guia-card-header";

    const seal = document.createElement("span");
    seal.className = "guia-seal";
    const burv = guide.codigo_burv ? ` · ${guide.codigo_burv}` : "";
    seal.textContent = `Albo Regionale${burv}`;
    header.appendChild(seal);

    if (guide.verificado === true) {
      const verified = document.createElement("span");
      verified.className = "guia-verified";
      verified.textContent = "✓";
      verified.title = "Verificado";
      header.appendChild(verified);
    }
    card.appendChild(header);

    const nameEl = document.createElement("h3");
    nameEl.className = "guia-name";
    nameEl.textContent = guide.nombre || "Guía oficial";
    card.appendChild(nameEl);

    const provincias = formatProvincias(guide.provincias);
    if (provincias) {
      const provEl = document.createElement("p");
      provEl.className = "guia-provincias";
      provEl.textContent = provincias;
      card.appendChild(provEl);
    }

    const langs = normalizeLanguages(guide.idiomas);
    if (langs.length > 0) {
      const langsWrap = document.createElement("div");
      langsWrap.className = "guia-langs";
      for (const lang of langs) {
        const pill = document.createElement("span");
        pill.className = "guia-lang-pill";
        pill.textContent = lang;
        langsWrap.appendChild(pill);
      }
      card.appendChild(langsWrap);
    }

    const footer = document.createElement("div");
    footer.className = "guia-card-footer";
    const email = typeof guide.email === "string" ? guide.email.trim() : "";
    const waDigits = String(guide.whatsapp || "").replace(/\D/g, "");

    if (email) {
      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "guia-copy-btn";
      copyBtn.textContent = `${t("guides.copyEmail")}: ${email}`;
      copyBtn.addEventListener("click", () => copyEmailToClipboard(email, copyBtn));
      footer.appendChild(copyBtn);
    }

    if (waDigits.length >= 7) {
      const waLink = document.createElement("a");
      waLink.className = "guia-wa-btn";
      waLink.href = `https://wa.me/${waDigits}`;
      waLink.target = "_blank";
      waLink.rel = "noopener noreferrer";
      waLink.textContent = "WhatsApp ↗";
      footer.appendChild(waLink);
    }

    if (!email && waDigits.length < 7) {
      const noEmail = document.createElement("span");
      noEmail.className = "guia-no-email";
      noEmail.textContent = t("guides.noEmail");
      footer.appendChild(noEmail);
    }
    card.appendChild(footer);

    grid.appendChild(card);
  }
}

function applyFiltersAndRender() {
  const q = searchTerm.trim().toLowerCase();
  const filtered = allGuides.filter((guide) => {
    if (q) {
      const name = String(guide.nombre || "").toLowerCase();
      const burv = String(guide.codigo_burv || "").toLowerCase();
      if (!name.includes(q) && !burv.includes(q)) {
        return false;
      }
    }
    if (selectedLanguages.size > 0) {
      const langs = normalizeLanguages(guide.idiomas);
      if (!langs.some((lang) => selectedLanguages.has(lang))) {
        return false;
      }
    }
    return true;
  });

  renderGuides(filtered);
}

function bindLanguageSwitcher() {
  document.querySelectorAll(".lang-btn[data-lang]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const lang = btn.getAttribute("data-lang");
      applyTranslations(lang);
      applyFiltersAndRender();
    });
  });
}

async function initGuiasPage() {
  applyTranslations(getCurrentLang());
  bindLanguageSwitcher();

  const searchInput = document.getElementById("guias-search-input");
  searchInput?.addEventListener("input", () => {
    searchTerm = searchInput.value;
    applyFiltersAndRender();
  });

  renderStatusMessage(t("guides.loading"));

  try {
    const data = await getGuiasOficiales();
    allGuides = Array.isArray(data) ? data : [];
    renderLanguageChips(extractUniqueLanguages(allGuides));
    applyFiltersAndRender();
  } catch (error) {
    console.warn("[guias] Error cargando guias_oficiales:", error.message);
    renderStatusMessage(t("guides.error"), true);
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initGuiasPage);
} else {
  initGuiasPage();
}
