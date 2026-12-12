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

// Personel sayfaları için giriş akışı.
// loginEl: giriş formunu içeren bölüm, appEl: girişten sonra görünen bölüm.
async function setupLogin({ loginEl, appEl, requiredRole, onReady }) {
  const form = loginEl.querySelector("form");
  const errorEl = loginEl.querySelector(".error");

  function showLogin(message = "") {
    appEl.classList.add("hidden");
    loginEl.classList.remove("hidden");
    errorEl.textContent = message;
  }

  function accept(user) {
    if (requiredRole === "admin" && user.role !== "admin") {
      setToken(null);
      showLogin("Bu sayfa için yönetici hesabı gerekir.");
      return;
    }
    loginEl.classList.add("hidden");
    appEl.classList.remove("hidden");
    onReady(user);
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    errorEl.textContent = "";
    const data = new FormData(form);
    try {
      const res = await api("POST", "/api/auth/login", {
        username: data.get("username"),
        password: data.get("password"),
      });
      setToken(res.access_token);
      form.reset();
      accept(res.user);
    } catch (err) {
      errorEl.textContent = err.message;
    }
  });

  document.querySelectorAll("[data-logout]").forEach((btn) =>
    btn.addEventListener("click", () => { setToken(null); location.reload(); })
  );

  // Daha önce giriş yapılmışsa token hâlâ geçerli mi kontrol et.
  if (getToken()) {
    try {
      accept(await api("GET", "/api/auth/me", undefined, { auth: true }));
      return;
    } catch {
      setToken(null);
    }
  }
  showLogin();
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
