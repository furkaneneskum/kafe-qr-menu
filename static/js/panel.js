// Panel: tek giriş, tek sayfa. Sekmeler role göre görünür:
//   personel  -> Mutfak ve servis, Hesabım
//   yönetici  -> hepsi
// Asıl yetki kontrolü sunucudadır; sekmeleri gizlemek yalnızca düzen içindir.

const PANEL_TABS = ["board", "report", "orders", "items", "categories", "tables", "users", "account"];
let panelUser = null;

function allowedTab(name) {
  if (!PANEL_TABS.includes(name)) return false;
  const el = document.querySelector(`[data-tab="${name}"]`);
  return el && !el.classList.contains("hidden");
}

function showTab(name) {
  if (!allowedTab(name)) name = "board";
  document.querySelectorAll("[data-tab]").forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
  document.querySelectorAll("[data-panel]").forEach((p) => p.classList.toggle("hidden", p.dataset.panel !== name));
  history.replaceState(null, "", "#" + name);   // yenileyince aynı sekmede kal
  if (manageLoaders[name]) safely(manageLoaders[name]);
}

document.querySelectorAll("[data-tab]").forEach((tab) => {
  tab.addEventListener("click", () => showTab(tab.dataset.tab));
});

function enter(user) {
  panelUser = user;
  currentUser = user;   // manage.js "kendi hesabın" satırını işaretlemek için kullanır
  $("setup").classList.add("hidden");
  $("login").classList.add("hidden");
  $("app").classList.remove("hidden");
  const isAdmin = user.role === "admin";
  document.querySelectorAll(".admin-only").forEach((el) => el.classList.toggle("hidden", !isAdmin));
  $("who").textContent = `${user.username} · ${isAdmin ? "Yönetici" : "Personel"}`;
  startBoard();
  showTab(location.hash.slice(1) || "board");
}

function showLogin(message = "") {
  $("setup").classList.add("hidden");
  $("app").classList.add("hidden");
  $("login").classList.remove("hidden");
  $("login").querySelector(".error").textContent = message;
}

function showSetup(enabled) {
  $("login").classList.add("hidden");
  $("app").classList.add("hidden");
  $("setup").classList.remove("hidden");
  if (!enabled) {
    $("setup-disabled").textContent =
      "Kurulum kapalı: sunucuda KAFE_SETUP_CODE (en az 8 karakter) ayarlanmamış.";
    $("setup").querySelector("form").classList.add("hidden");
  }
}

// --- Giriş -------------------------------------------------------------------------

$("login").querySelector("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  const errorEl = $("login").querySelector(".error");
  errorEl.textContent = "";
  const data = new FormData(form);
  try {
    const res = await api("POST", "/api/auth/login", {
      username: data.get("username"),
      password: data.get("password"),
    });
    setToken(res.access_token);
    form.reset();
    enter(res.user);
  } catch (err) {
    errorEl.textContent = err.message;
  }
});

// --- İlk kurulum ---------------------------------------------------------------------

$("setup").querySelector("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  const errorEl = $("setup").querySelector("form .error");
  errorEl.textContent = "";
  const data = new FormData(form);
  if (data.get("password") !== data.get("password2")) {
    errorEl.textContent = "Parolalar aynı değil.";
    return;
  }
  try {
    const res = await api("POST", "/api/auth/setup", {
      setup_code: data.get("setup_code"),
      username: data.get("username"),
      password: data.get("password"),
    });
    setToken(res.access_token);
    form.reset();
    toast("Hesap açıldı. Hoş geldiniz!");
    enter(res.user);
  } catch (err) {
    errorEl.textContent = err.message;
  }
});

// --- Hesabım: kendi parolanı değiştir ---------------------------------------------------

$("password-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  const errorEl = $("password-error");
  errorEl.textContent = "";
  const data = new FormData(form);
  if (data.get("new") !== data.get("new2")) {
    errorEl.textContent = "Yeni parolalar aynı değil.";
    return;
  }
  try {
    await api("POST", "/api/auth/password", {
      current_password: data.get("current"),
      new_password: data.get("new"),
    }, { auth: true });
    form.reset();
    toast("Parolanız değiştirildi.");
  } catch (err) {
    if (!handleAuthError(err)) errorEl.textContent = err.message;
  }
});

// --- Çıkış ve açılış -----------------------------------------------------------------------

document.querySelectorAll("[data-logout]").forEach((btn) =>
  btn.addEventListener("click", () => { stopBoard(); setToken(null); location.hash = ""; location.reload(); })
);

(async function start() {
  if (getToken()) {
    try {
      enter(await api("GET", "/api/auth/me", undefined, { auth: true }));
      return;
    } catch {
      setToken(null);
    }
  }
  try {
    const status = await api("GET", "/api/auth/setup");
    if (status.needed) { showSetup(status.enabled); return; }
  } catch { /* sunucu cevap vermezse normal giriş ekranını göster */ }
  showLogin();
})();
