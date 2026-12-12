// Yönetim paneli.

const $ = (id) => document.getElementById(id);
const admin = (method, path, body) => api(method, `/api/admin${path}`, body, { auth: true });

let categories = [];
let currentUser = null;

// Hata olursa: oturum düştüyse girişe dön, değilse mesaj göster.
async function safely(fn) {
  try {
    await fn();
  } catch (err) {
    if (!handleAuthError(err)) toast(err.message);
  }
}

// --- Sekmeler ------------------------------------------------------------------

const loaders = {
  report: loadReport,
  orders: loadOrders,
  items: loadItems,
  categories: loadCategories,
  tables: loadTables,
  users: loadUsers,
};

document.querySelectorAll("[data-tab]").forEach((tab) => {
  tab.addEventListener("click", () => showTab(tab.dataset.tab));
});

function showTab(name) {
  document.querySelectorAll("[data-tab]").forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
  document.querySelectorAll("[data-panel]").forEach((p) => p.classList.toggle("hidden", p.dataset.panel !== name));
  safely(loaders[name]);
}

// --- Rapor ---------------------------------------------------------------------

function todayLocal() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

async function loadReport() {
  if (!$("report-day").value) $("report-day").value = todayLocal();
  const r = await admin("GET", `/reports/daily?day=${$("report-day").value}`);
  const kpi = (label, value) => `<div class="card kpi"><div class="muted">${label}</div><div class="value">${value}</div></div>`;
  $("kpis").innerHTML =
    kpi("Ciro", money(r.revenue_cents)) +
    kpi("Tahsil edilen", money(r.paid_cents)) +
    kpi("Sipariş", r.order_count) +
    kpi("Ortalama sipariş", money(r.average_order_cents)) +
    kpi("İptal", r.cancelled_count);

  $("top-items").innerHTML = r.top_items.length
    ? `<table class="data"><tbody>${r.top_items.map((t) => `
        <tr><td>${esc(t.name)}</td><td class="num">${t.quantity} adet</td><td class="num">${money(t.revenue_cents)}</td></tr>`).join("")}
      </tbody></table>`
    : `<p class="muted">Bu gün satış yok.</p>`;

  const max = Math.max(1, ...r.hourly.map((h) => h.revenue_cents));
  $("hourly").innerHTML = r.hourly.length
    ? r.hourly.map((h) => `
        <div class="bar-row">
          <span>${String(h.hour).padStart(2, "0")}:00</span>
          <div class="bar" style="width:${(h.revenue_cents / max) * 100}%"></div>
          <span class="num">${money(h.revenue_cents)}</span>
        </div>`).join("")
    : `<p class="muted">Veri yok.</p>`;
}

$("report-refresh").addEventListener("click", () => safely(loadReport));

// --- Sipariş geçmişi ------------------------------------------------------------

async function loadOrders() {
  if (!$("orders-day").value) $("orders-day").value = todayLocal();
  const status = $("orders-status").value;
  const query = `day=${$("orders-day").value}` + (status ? `&status=${status}` : "");
  const list = await admin("GET", `/orders?${query}`);
  $("orders-body").innerHTML = list.length ? list.map((o) => `
    <tr>
      <td>#${o.id}</td>
      <td>${localTime(o.created_at)}</td>
      <td>${esc(o.table_name)}</td>
      <td>${o.items.map((i) => `${i.quantity}× ${esc(i.name)}`).join(", ")}
        ${o.note ? `<div class="muted small">Not: ${esc(o.note)}</div>` : ""}</td>
      <td>${statusBadge(o.status)}</td>
      <td class="num">${money(o.total_cents)}</td>
    </tr>`).join("") : `<tr><td colspan="6" class="empty">Bu gün için sipariş yok.</td></tr>`;
}

$("orders-day").addEventListener("change", () => safely(loadOrders));
$("orders-status").addEventListener("change", () => safely(loadOrders));

// --- Ürünler -------------------------------------------------------------------

async function loadItems() {
  categories = await admin("GET", "/categories");
  const items = await admin("GET", "/items");
  const catName = Object.fromEntries(categories.map((c) => [c.id, c.name]));

  const select = $("item-form").elements.category_id;
  const selected = select.value;
  select.innerHTML = categories.length
    ? categories.map((c) => `<option value="${c.id}">${esc(c.name)}</option>`).join("")
    : `<option value="">Önce kategori ekleyin</option>`;
  if (selected) select.value = selected;

  $("items-body").innerHTML = items.length ? items.map((i) => `
    <tr>
      <td>
        <div class="photo-cell">
          ${i.image
            ? `<img class="admin-thumb" src="${esc(i.image)}" alt="">`
            : `<div class="admin-thumb thumb-empty">${esc(i.name.charAt(0))}</div>`}
          <div><strong>${esc(i.name)}</strong><div class="muted small">${esc(i.description)}</div></div>
        </div>
      </td>
      <td>${esc(catName[i.category_id] || "")}</td>
      <td class="num">${money(i.price_cents)}</td>
      <td>
        <button class="btn-sm ${i.is_available ? "pill-ok" : "pill-off"}" data-toggle-item="${i.id}" data-available="${i.is_available}"
                title="Tıklayarak değiştir">
          ${i.is_available ? "Satışta" : "Tükendi"}
        </button>
      </td>
      <td class="num">
        <button class="btn-sm" data-photo-item="${i.id}">${i.image ? "Fotoğrafı değiştir" : "Fotoğraf ekle"}</button>
        ${i.image ? `<button class="btn-sm" data-remove-photo="${i.id}">Fotoğrafı kaldır</button>` : ""}
        <button class="btn-sm" data-edit-item='${esc(JSON.stringify(i))}'>Düzenle</button>
        <button class="btn-sm btn-danger" data-delete-item="${i.id}">Sil</button>
      </td>
    </tr>`).join("") : `<tr><td colspan="5" class="empty">Henüz ürün yok.</td></tr>`;
}

// --- Ürün fotoğrafı ---------------------------------------------------------------
// Fotoğraf sunucuya gitmeden önce tarayıcıda en fazla 800 piksele küçültülüp
// JPEG'e çevrilir. Telefonla çekilen 5 MB'lık fotoğraf ~100 KB olur; menü hızlı açılır.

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

const photoInput = document.createElement("input");
photoInput.type = "file";
photoInput.accept = "image/jpeg,image/png,image/webp";
photoInput.hidden = true;
document.body.appendChild(photoInput);
let photoItemId = null;

photoInput.addEventListener("change", () => {
  const file = photoInput.files[0];
  photoInput.value = "";
  if (!file || photoItemId === null) return;
  safely(async () => {
    toast("Fotoğraf yükleniyor…");
    const dataUrl = await resizeImage(file);
    await admin("PUT", `/items/${photoItemId}/image`, { data_url: dataUrl });
    toast("Fotoğraf kaydedildi.");
    await loadItems();
  });
});

function resetItemForm() {
  const form = $("item-form");
  form.reset();
  form.elements.id.value = "";
  $("item-form-title").textContent = "Yeni ürün";
  $("item-cancel").classList.add("hidden");
  $("item-error").textContent = "";
}

$("item-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const f = event.target.elements;
  const price = toCents(f.price.value);
  if (Number.isNaN(price) || price < 0) {
    $("item-error").textContent = "Geçerli bir fiyat girin.";
    return;
  }
  const body = {
    name: f.name.value,
    category_id: Number(f.category_id.value),
    price_cents: price,
    description: f.description.value,
  };
  try {
    if (f.id.value) await admin("PATCH", `/items/${f.id.value}`, body);
    else await admin("POST", "/items", body);
    toast("Ürün kaydedildi.");
    resetItemForm();
    await loadItems();
  } catch (err) {
    if (!handleAuthError(err)) $("item-error").textContent = err.message;
  }
});

$("item-cancel").addEventListener("click", resetItemForm);

// --- Kategoriler ---------------------------------------------------------------

async function loadCategories() {
  categories = await admin("GET", "/categories");
  const items = await admin("GET", "/items");
  const count = {};
  items.forEach((i) => (count[i.category_id] = (count[i.category_id] || 0) + 1));
  $("categories-body").innerHTML = !categories.length
    ? `<tr><td colspan="4" class="empty">Henüz kategori yok.</td></tr>`
    : categories.map((c) => `
    <tr>
      <td>${esc(c.name)}</td>
      <td class="num">${c.sort_order}</td>
      <td class="num">${count[c.id] || 0}</td>
      <td class="num">
        <button class="btn-sm" data-rename-category="${c.id}" data-name="${esc(c.name)}">Yeniden adlandır</button>
        <button class="btn-sm btn-danger" data-delete-category="${c.id}">Sil</button>
      </td>
    </tr>`).join("");
}

$("category-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const f = event.target.elements;
  safely(async () => {
    await admin("POST", "/categories", { name: f.name.value, sort_order: Number(f.sort_order.value) || 0 });
    event.target.reset();
    await loadCategories();
  });
});

// --- Masalar ve QR -------------------------------------------------------------

async function loadTables() {
  const tables = await admin("GET", "/tables");
  $("tables-grid").innerHTML = tables.map((t) => `
    <div class="card ${t.is_active ? "" : "is-inactive"}">
      <h3>${esc(t.name)}</h3>
      <div class="qr-box">${t.qr_svg}</div>
      <div class="qr-link">${esc(t.menu_url)}</div>
      <div class="card-actions no-print">
        <a class="btn btn-sm" href="${esc(t.menu_url)}" target="_blank" rel="noopener">Aç</a>
        <button class="btn-sm" data-regen-table="${t.id}">Yeni QR</button>
        <button class="btn-sm" data-toggle-table="${t.id}" data-active="${t.is_active}">${t.is_active ? "Pasifleştir" : "Aktifleştir"}</button>
      </div>
    </div>`).join("");

  if (!tables.length) $("tables-grid").innerHTML = `<p class="empty">Henüz masa yok.</p>`;
}

$("table-form").addEventListener("submit", (event) => {
  event.preventDefault();
  safely(async () => {
    await admin("POST", "/tables", { name: event.target.elements.name.value });
    event.target.reset();
    await loadTables();
  });
});

$("print-qr").addEventListener("click", () => window.print());

// --- Personel ------------------------------------------------------------------

async function loadUsers() {
  const users = await admin("GET", "/users");
  $("users-body").innerHTML = users.map((u) => `
    <tr>
      <td>${esc(u.username)}</td>
      <td>${u.role === "admin" ? "Yönetici" : "Personel"}</td>
      <td>${u.is_active ? "Aktif" : "Pasif"}</td>
      <td class="num">
        <button class="btn-sm" data-password-user="${u.id}" data-name="${esc(u.username)}">Parola değiştir</button>
        ${u.id === currentUser.id ? "<span class='muted'>(siz)</span>" :
          `<button class="btn-sm" data-toggle-user="${u.id}" data-active="${u.is_active}">${u.is_active ? "Pasifleştir" : "Aktifleştir"}</button>`}
      </td>
    </tr>`).join("");
}

$("user-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const f = event.target.elements;
  $("user-error").textContent = "";
  try {
    await admin("POST", "/users", { username: f.username.value, password: f.password.value, role: f.role.value });
    event.target.reset();
    toast("Kullanıcı eklendi.");
    await loadUsers();
  } catch (err) {
    if (!handleAuthError(err)) $("user-error").textContent = err.message;
  }
});

// --- Tablolardaki butonlar (tek dinleyici) --------------------------------------

document.addEventListener("click", (event) => {
  const el = event.target.closest("button");
  if (!el) return;
  const d = el.dataset;

  if (d.toggleItem) {
    safely(async () => {
      await admin("PATCH", `/items/${d.toggleItem}`, { is_available: d.available !== "true" });
      await loadItems();
    });
  } else if (d.photoItem) {
    photoItemId = Number(d.photoItem);
    photoInput.click();
  } else if (d.removePhoto) {
    if (!confirm("Fotoğraf kaldırılsın mı?")) return;
    safely(async () => { await admin("DELETE", `/items/${d.removePhoto}/image`); await loadItems(); });
  } else if (d.editItem) {
    const item = JSON.parse(d.editItem);
    const f = $("item-form").elements;
    f.id.value = item.id;
    f.name.value = item.name;
    f.category_id.value = item.category_id;
    f.price.value = (item.price_cents / 100).toFixed(2).replace(".", ",");
    f.description.value = item.description;
    $("item-form-title").textContent = "Ürünü düzenle";
    $("item-cancel").classList.remove("hidden");
    $("item-form").scrollIntoView({ behavior: "smooth" });
  } else if (d.deleteItem) {
    if (!confirm("Ürün silinsin mi? Geçmiş siparişler etkilenmez.")) return;
    safely(async () => { await admin("DELETE", `/items/${d.deleteItem}`); await loadItems(); });
  } else if (d.renameCategory) {
    const name = prompt("Yeni kategori adı:", d.name);
    if (!name) return;
    safely(async () => { await admin("PATCH", `/categories/${d.renameCategory}`, { name }); await loadCategories(); });
  } else if (d.deleteCategory) {
    if (!confirm("Kategori silinsin mi?")) return;
    safely(async () => { await admin("DELETE", `/categories/${d.deleteCategory}`); await loadCategories(); });
  } else if (d.regenTable) {
    if (!confirm("Yeni QR üretilirse eski QR kod çalışmaz. Devam edilsin mi?")) return;
    safely(async () => { await admin("POST", `/tables/${d.regenTable}/regenerate-token`); await loadTables(); });
  } else if (d.toggleTable) {
    safely(async () => {
      await admin("PATCH", `/tables/${d.toggleTable}`, { is_active: d.active !== "true" });
      await loadTables();
    });
  } else if (d.passwordUser) {
    const password = prompt(`${d.name} için yeni parola (en az 8 karakter):`);
    if (!password) return;
    safely(async () => {
      await admin("PATCH", `/users/${d.passwordUser}`, { password });
      toast("Parola değiştirildi.");
    });
  } else if (d.toggleUser) {
    safely(async () => {
      await admin("PATCH", `/users/${d.toggleUser}`, { is_active: d.active !== "true" });
      await loadUsers();
    });
  }
});

setupLogin({
  loginEl: $("login"),
  appEl: $("app"),
  requiredRole: "admin",
  onReady(user) {
    currentUser = user;
    $("who").textContent = `Hoş geldiniz, ${user.username}`;
    showTab("report");
  },
});
