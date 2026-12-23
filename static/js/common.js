// Tüm sayfaların ortak yardımcıları.

const TOKEN_KEY = "kafe_token";

// Giriş token'ını sekme kapanınca silinen sessionStorage'da tutuyoruz.
function getToken() {
  try { return sessionStorage.getItem(TOKEN_KEY); } catch { return null; }
}
function setToken(token) {
  try {
    if (token) sessionStorage.setItem(TOKEN_KEY, token);
    else sessionStorage.removeItem(TOKEN_KEY);
  } catch { /* depolama kapalıysa sessizce geç */ }
}

// fetch etrafında küçük bir sarmalayıcı: JSON gönderir/alır, hataları anlamlı mesaja çevirir.
async function api(method, path, body, { auth = false } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (auth) {
    const token = getToken();
    if (token) headers["Authorization"] = "Bearer " + token;
  }
  const res = await fetch(path, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (res.status === 204) return null;
  let data = null;
  try { data = await res.json(); } catch { /* gövde yok */ }
  if (!res.ok) {
    const err = new Error(errorMessage(data, res.status));
    err.status = res.status;
    throw err;
  }
  return data;
}

function errorMessage(data, status) {
  if (data && typeof data.detail === "string") return data.detail;
  if (data && Array.isArray(data.detail)) {
    return "Geçersiz veri: " + data.detail.map((d) => d.msg).join(", ");
  }
  return "Bir hata oluştu (" + status + ").";
}

// Kuruş -> "120,00 ₺"
function money(cents) {
  return (cents / 100).toLocaleString("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " ₺";
}

// "120,50" veya "120.5" -> 12050
function toCents(text) {
  const value = parseFloat(String(text).replace(",", "."));
  return Number.isFinite(value) ? Math.round(value * 100) : NaN;
}

// XSS koruması: kullanıcıdan gelen metni (ürün adı, müşteri notu) HTML'e
// koymadan önce özel karakterleri kaçırıyoruz. Aksi halde not alanına
// <script> yazan biri mutfak ekranında kod çalıştırabilirdi.
function esc(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

const STATUS_LABELS = {
  received: "Alındı",
  preparing: "Hazırlanıyor",
  ready: "Hazır",
  served: "Servis edildi",
  paid: "Ödendi",
  cancelled: "İptal edildi",
};

function statusBadge(status) {
  return `<span class="badge st-${esc(status)}">${esc(STATUS_LABELS[status] || status)}</span>`;
}

function minutesSince(isoTime) {
  return Math.max(0, Math.floor((Date.now() - new Date(isoTime).getTime()) / 60000));
}

function localTime(isoTime) {
  return new Date(isoTime).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
}

let toastTimer = null;
function toast(message) {
  let el = document.getElementById("toast");
  if (!el) {
    el = document.createElement("div");
    el.id = "toast";
    el.className = "toast";
    el.setAttribute("role", "status");
    document.body.appendChild(el);
  }
  el.textContent = message;
  el.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 3000);
}

const $ = (id) => document.getElementById(id);

// Parola isteyen küçük pencere. window.prompt() yazılanı düz metin gösterir;
// bu pencere gerçek bir parola kutusu (noktalı) kullanır. Vazgeçilirse null döner.
function askPassword(title) {
  return new Promise((resolve) => {
    const dialog = document.createElement("dialog");
    dialog.className = "ask";
    dialog.innerHTML = `
      <form method="dialog">
        <h3>${esc(title)}</h3>
        <div class="field"><input type="password" name="pw" minlength="8" maxlength="200"
          autocomplete="new-password" placeholder="En az 8 karakter" required></div>
        <div class="row" style="justify-content:flex-end">
          <button type="button" data-cancel style="flex:0 0 auto">Vazgeç</button>
          <button class="btn-primary" type="submit" style="flex:0 0 auto">Kaydet</button>
        </div>
      </form>`;
    document.body.appendChild(dialog);
    const input = dialog.querySelector("input");
    let result = null;
    dialog.querySelector("form").addEventListener("submit", () => { result = input.value; });
    dialog.querySelector("[data-cancel]").addEventListener("click", () => dialog.close());
    dialog.addEventListener("close", () => { dialog.remove(); resolve(result); });
    dialog.showModal();
    input.focus();
  });
}

// Token süresi dolarsa (401) giriş ekranına dön.
function handleAuthError(err) {
  if (err.status === 401) {
    setToken(null);
    location.reload();
    return true;
  }
  return false;
}

// Seçilen fotoğrafı küçültüp JPEG metni (data URL) olarak döndürür.
function resizeImage(file, maxSize = 800) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      const scale = Math.min(1, maxSize / Math.max(img.width, img.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(img.width * scale);
      canvas.height = Math.round(img.height * scale);
      canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
      URL.revokeObjectURL(url);
      resolve(canvas.toDataURL("image/jpeg", 0.82));
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("Bu dosya açılamadı. JPEG veya PNG bir fotoğraf seçin."));
    };
    img.src = url;
  });
}


// --- Fotoğraf görüntüleyici (anı duvarı) ---------------------------------------
// Duvardaki bir fotoğrafa dokununca tam ekran açılır; oklarla diğerlerine geçilir,
// "İndir" düğmesi dosyayı kaydeder. Hem menüde hem panelde çalışır.

(function () {
  let box = null, imgEl = null, countEl = null, dlEl = null;
  let list = [], index = 0;

  function build() {
    box = document.createElement("div");
    box.className = "viewer hidden";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-modal", "true");
    box.setAttribute("aria-label", "Fotoğraf");
    box.innerHTML = `
      <div class="viewer-bar">
        <span class="viewer-count"></span>
        <a class="btn-sm viewer-dl" download>İndir</a>
        <button type="button" class="btn-sm viewer-close">Kapat</button>
      </div>
      <button type="button" class="viewer-nav viewer-prev" aria-label="Önceki">‹</button>
      <img alt="">
      <button type="button" class="viewer-nav viewer-next" aria-label="Sonraki">›</button>`;
    document.body.appendChild(box);
    imgEl = box.querySelector("img");
    countEl = box.querySelector(".viewer-count");
    dlEl = box.querySelector(".viewer-dl");
    box.querySelector(".viewer-close").addEventListener("click", close);
    box.querySelector(".viewer-prev").addEventListener("click", () => step(-1));
    box.querySelector(".viewer-next").addEventListener("click", () => step(1));
    // Fotoğrafın dışındaki boş alana dokununca kapanır.
    box.addEventListener("click", (e) => { if (e.target === box) close(); });
    document.addEventListener("keydown", (e) => {
      if (box.classList.contains("hidden")) return;
      if (e.key === "Escape") close();
      else if (e.key === "ArrowLeft") step(-1);
      else if (e.key === "ArrowRight") step(1);
    });
    // Telefonda parmakla sola/sağa kaydırınca diğer fotoğrafa geçer.
    let startX = null;
    box.addEventListener("touchstart", (e) => { startX = e.touches[0].clientX; }, { passive: true });
    box.addEventListener("touchend", (e) => {
      if (startX === null) return;
      const dx = e.changedTouches[0].clientX - startX;
      startX = null;
      if (Math.abs(dx) > 60) step(dx < 0 ? 1 : -1);
    });
  }

  function show() {
    const src = list[index];
    imgEl.src = src;
    dlEl.href = src;
    dlEl.setAttribute("download", src.split("/").pop() || "fotograf.jpg");
    countEl.textContent = list.length > 1 ? `${index + 1} / ${list.length}` : "";
    box.classList.toggle("single", list.length < 2);
  }
  function step(d) {
    if (list.length < 2) return;
    index = (index + d + list.length) % list.length;
    show();
  }
  function close() {
    box.classList.add("hidden");
    imgEl.removeAttribute("src");
    document.body.classList.remove("viewer-open");
  }

  document.addEventListener("click", (e) => {
    const img = e.target.closest(".memory-grid img");
    if (!img) return;
    if (!box) build();
    const imgs = [...img.closest(".memory-grid").querySelectorAll("img")];
    list = imgs.map((i) => i.getAttribute("src"));
    index = imgs.indexOf(img);
    show();
    box.classList.remove("hidden");
    document.body.classList.add("viewer-open");
    box.querySelector(".viewer-close").focus();
  });
})();
