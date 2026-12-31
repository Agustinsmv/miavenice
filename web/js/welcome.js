import { applyTranslations, getCurrentLang } from "./i18n.js";
import "./helpModal.js";

const PROFILE_STORAGE_KEY = "miavenice_profile";

// Fotos propias optimizadas en web/assets/fotos/ (se barajan en cada carga y se muestran 8)
const HERO_PHOTOS = Array.from(
  { length: 22 },
  (_, idx) => `./assets/fotos/venecia-${idx + 1}.jpg`
);

function pickRandomPhotos(list, count = 8) {
  const arr = list.slice();
  for (let i = arr.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [arr[i], arr[j]] = [arr[j], arr[i]];
  }
  return arr.slice(0, count);
}

function enterWithProfile(profile) {
  try {
    localStorage.setItem(PROFILE_STORAGE_KEY, profile);
  } catch {}
  window.location.href = `mapa.html?perfil=${encodeURIComponent(profile)}`;
}

function openLightbox(src) {
  const modal = document.getElementById("welcome-lightbox");
  const img = document.getElementById("welcome-lightbox-img");
  if (!modal || !img) return;
  img.src = src;
  modal.hidden = false;
}

function closeLightbox() {
  const modal = document.getElementById("welcome-lightbox");
  const img = document.getElementById("welcome-lightbox-img");
  if (modal) modal.hidden = true;
  if (img) img.removeAttribute("src");
}

function renderAvailablePhotos() {
  const strip = document.getElementById("welcome-photo-strip");
  if (!strip) return;
  pickRandomPhotos(HERO_PHOTOS, 8).forEach((src) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "welcome-photo-btn";
    btn.setAttribute("aria-label", "Ampliar foto de Venecia");

    const img = new Image();
    img.className = "welcome-photo-thumb";
    img.alt = "Venecia";
    img.onerror = () => btn.remove();
    img.src = src;

    btn.appendChild(img);
    btn.addEventListener("click", () => openLightbox(src));
    strip.appendChild(btn);
  });
}

document.addEventListener("DOMContentLoaded", () => {
  applyTranslations(getCurrentLang());

  document.querySelectorAll(".lang-btn[data-lang]").forEach((btn) => {
    btn.addEventListener("click", () => {
      applyTranslations(btn.dataset.lang);
    });
  });

  document.getElementById("btn-enter-tourist")?.addEventListener("click", () => {
    enterWithProfile("turista");
  });

  document.getElementById("btn-enter-noialtri")?.addEventListener("click", () => {
    enterWithProfile("noialtri");
  });

  document.getElementById("welcome-lightbox-close")?.addEventListener("click", closeLightbox);
  document.getElementById("welcome-lightbox")?.addEventListener("click", (e) => {
    if (e.target?.id === "welcome-lightbox") closeLightbox();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeLightbox();
  });

  renderAvailablePhotos();
});
