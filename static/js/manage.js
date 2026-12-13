// Yönetim sekmeleri (yalnızca yönetici): rapor, geçmiş, ürünler, kategoriler, masalar, personel.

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

// Menü sekmesi: ürünler ve kategoriler aynı sayfada; biri değişince ikisi de yenilenir.
async function loadMenuTab() {
  await loadItems();
  await loadCategories();
}

// Panel (panel.js) sekme açılınca ilgili fonksiyonu bu tablodan çağırır.
const manageLoaders = {
  report: () => { loadReport(); loadOrders(); },
  items: loadMenuTab,
  tables: loadTables,
  account: () => (currentUser && currentUser.role === "admin" ? Promise.all([loadUsers(), loadMemories(), loadSite()]) : null),
};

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
    await loadMenuTab();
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
        <button class="btn-sm" data-regen-table="${t.id}">QR'ı yenile</button>
        <button class="btn-sm" data-toggle-table="${t.id}" data-active="${t.is_active}">${t.is_active ? "Kapat" : "Aç"}</button>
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

async function loadSite() {
  const info = await admin("GET", "/site");
  const f = $("site-form").elements;
  f.instagram.value = info.instagram;
  f.phone.value = info.phone;
}

$("site-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const f = event.target.elements;
  safely(async () => {
    await admin("PUT", "/site", { instagram: f.instagram.value, phone: f.phone.value });
    toast("Kaydedildi.");
    await loadSite();
  });
});

async function loadMemories() {
  const list = await admin("GET", "/memories");
  $("memories-admin").innerHTML = list.length ? list.map((x) => `
    <figure>
      <img src="${esc(x.image)}" alt="" loading="lazy">
      <figcaption>${esc(x.caption)}</figcaption>
      <button class="btn-sm btn-danger" data-delete-memory="${x.id}">Sil</button>
    </figure>`).join("") : `<p class="empty">Henüz fotoğraf yok.</p>`;
}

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
          `<button class="btn-sm" data-toggle-user="${u.id}" data-active="${u.is_active}">${u.is_active ? "Kapat" : "Aç"}</button>`}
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
  } else if (d.deleteMemory) {
    if (!confirm("Fotoğraf silinsin mi?")) return;
    safely(async () => { await admin("DELETE", `/memories/${d.deleteMemory}`); await loadMemories(); });
  } else if (d.deleteItem) {
    if (!confirm("Ürün silinsin mi? Geçmiş siparişler etkilenmez.")) return;
    safely(async () => { await admin("DELETE", `/items/${d.deleteItem}`); await loadItems(); });
  } else if (d.renameCategory) {
    const name = prompt("Yeni kategori adı:", d.name);
    if (!name) return;
    safely(async () => { await admin("PATCH", `/categories/${d.renameCategory}`, { name }); await loadMenuTab(); });
  } else if (d.deleteCategory) {
    if (!confirm("Kategori silinsin mi?")) return;
    safely(async () => { await admin("DELETE", `/categories/${d.deleteCategory}`); await loadMenuTab(); });
  } else if (d.regenTable) {
    if (!confirm("QR yenilenirse eski QR kod çalışmaz. Devam edilsin mi?")) return;
    safely(async () => { await admin("POST", `/tables/${d.regenTable}/regenerate-token`); await loadTables(); });
  } else if (d.toggleTable) {
    safely(async () => {
      await admin("PATCH", `/tables/${d.toggleTable}`, { is_active: d.active !== "true" });
      await loadTables();
    });
  } else if (d.passwordUser) {
    safely(async () => {
      const password = await askPassword(`${d.name} için yeni parola`);
      if (!password) return;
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
