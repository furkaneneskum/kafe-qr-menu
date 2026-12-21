// Müşterinin telefonunda açılan menü sayfası.
// Link: /menu.html?t=<masa_token>

const tableToken = new URLSearchParams(location.search).get("t");
const base = `/api/public/tables/${encodeURIComponent(tableToken || "")}`;
const ORDERS_KEY = `kafe_orders_${tableToken}`;

const items = new Map();   // ürün id -> ürün bilgisi
const cart = new Map();    // ürün id -> { qty, note }


// --- Menüyü yükle ------------------------------------------------------------

async function loadMenu() {
  if (!tableToken) {
    showLoadError("Masa bilgisi bulunamadı. Lütfen masadaki QR kodu okutun.");
    return;
  }
  try {
    const data = await api("GET", `${base}/menu`);
    $("cafe-name").textContent = data.cafe.name;
    document.title = `${data.cafe.name} · Menü`;
    $("table-name").textContent = data.table.name;
    showBrand(data.cafe.name, data.table.name);
    showContact(data.cafe);
    renderMenu(data.categories);
  } catch (err) {
    showLoadError(err.message);
  }
}

// Alttaki sabit çubukta kafenin adı ve logosu (şimdilik adın baş harfi) görünür.
function showBrand(cafeName, tableName) {
  $("dock-name").textContent = cafeName;
  $("dock-table").textContent = tableName;
  $("cafe-logo").textContent = cafeName.trim().charAt(0).toLocaleUpperCase("tr") || "K";
}

function showContact(cafe) {
  const ig = $("contact-ig"), tel = $("contact-tel");
  if (cafe.instagram) {
    ig.href = `https://instagram.com/${encodeURIComponent(cafe.instagram)}`;
    $("contact-ig-text").textContent = "@" + cafe.instagram;
    ig.classList.remove("hidden");
  }
  if (cafe.phone) {
    tel.href = "tel:" + cafe.phone.replace(/[^0-9+]/g, "");
    $("contact-tel-text").textContent = cafe.phone;
    tel.classList.remove("hidden");
  }
  $("contact").classList.toggle("hidden", !cafe.instagram && !cafe.phone);
}

function showLoadError(message) {
  $("table-name").textContent = "";
  $("menu").innerHTML = "";
  $("load-error").textContent = message;
  $("load-error").classList.remove("hidden");
  document.querySelectorAll("[data-call]").forEach((b) => (b.disabled = true));
}

function renderMenu(categories) {
  items.clear();
  if (!categories.length) {
    $("chips").innerHTML = "";
    $("menu").innerHTML = `<p class="notice muted">Şu an menüde ürün yok.</p>`;
  } else {
    $("chips").innerHTML = categories
      .map((c) => `<a class="btn chip" href="#cat-${c.id}">${esc(c.name)}</a>`)
      .join("");
    $("menu").innerHTML = categories
      .map((c) => {
        const rows = c.items.map((item) => {
          items.set(item.id, item);
          return `
            <div class="item">
              ${thumb(item)}
              <div class="item-body">
                <div class="item-name">${esc(item.name)}</div>
                ${item.description ? `<div class="item-desc">${esc(item.description)}</div>` : ""}
                <div class="item-foot">
                  <span class="item-price">${money(item.price_cents)}</span>
                  <div class="qty" data-item="${item.id}">
                    <button aria-label="Azalt" data-delta="-1">−</button>
                    <span>0</span>
                    <button aria-label="Ekle" data-delta="1">+</button>
                  </div>
                </div>
              </div>
            </div>`;
        }).join("");
        return `<h2 class="cat-title" id="cat-${c.id}">${esc(c.name)}</h2>${rows}`;
      })
      .join("");
  }
  updateActiveChip();
  // Menü yenilendiğinde artık satışta olmayan ürünleri sepetten çıkar.
  for (const id of [...cart.keys()]) {
    if (!items.has(id)) cart.delete(id);
  }
  renderCart();
}

// Kaydırırken üstteki kategori satırında o an görünen kategori vurgulanır.
let spyQueued = false;
function updateActiveChip() {
  spyQueued = false;
  const chips = $("chips");
  const titles = [...document.querySelectorAll("#menu .cat-title")];
  if (!titles.length) return;
  const line = chips.offsetHeight + 24;
  let current = titles[0];
  for (const t of titles) {
    if (t.getBoundingClientRect().top <= line) current = t;
  }
  // Sayfanın en altına gelindiyse son kategori seçili olsun.
  if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4) {
    current = titles[titles.length - 1];
  }
  chips.querySelectorAll(".chip").forEach((chip) => {
    const on = chip.getAttribute("href") === `#${current.id}`;
    chip.classList.toggle("on", on);
    if (on) {
      chip.setAttribute("aria-current", "true");
      // Satırı yatay kaydır; sayfayı oynatmaz.
      const left = chip.offsetLeft - (chips.clientWidth - chip.offsetWidth) / 2;
      chips.scrollTo({ left: Math.max(0, left), behavior: "auto" });
    } else {
      chip.removeAttribute("aria-current");
    }
  });
}
window.addEventListener("scroll", () => {
  if (!spyQueued) { spyQueued = true; requestAnimationFrame(updateActiveChip); }
}, { passive: true });

// Ürün fotoğrafı; yoksa ürün adının baş harfiyle sade bir kutu.
function thumb(item) {
  if (item.image) {
    return `<img class="thumb" src="${esc(item.image)}" alt="" loading="lazy" width="88" height="88">`;
  }
  return `<div class="thumb thumb-empty" aria-hidden="true">${esc(item.name.charAt(0))}</div>`;
}

// --- Sepet -------------------------------------------------------------------

function changeQty(itemId, delta) {
  const line = cart.get(itemId) || { qty: 0, note: "" };
  line.qty = Math.min(20, Math.max(0, line.qty + delta));
  if (line.qty === 0) cart.delete(itemId);
  else cart.set(itemId, line);
  renderCart();
}

function cartTotal() {
  // Bu toplam sadece GÖSTERİM içindir; gerçek tutarı sunucu hesaplar.
  let total = 0;
  for (const [id, line] of cart) total += items.get(id).price_cents * line.qty;
  return total;
}

function renderCart() {
  // Menüdeki adet sayaçlarını güncelle
  document.querySelectorAll("#menu .qty[data-item]").forEach((el) => {
    const line = cart.get(Number(el.dataset.item));
    el.querySelector("span").textContent = line ? line.qty : 0;
  });

  const count = [...cart.values()].reduce((sum, line) => sum + line.qty, 0);
  $("open-cart").classList.toggle("hidden", count === 0);
  $("cart-count").textContent = `Sepeti gör (${count})`;
  $("cart-total").textContent = money(cartTotal());
  $("sheet-total").textContent = money(cartTotal());

  $("cart-lines").innerHTML = [...cart].map(([id, line]) => {
    const item = items.get(id);
    return `
      <div class="cart-line">
        <div class="line">
          <div>
            <div class="item-name">${esc(item.name)}</div>
            <div class="muted">${money(item.price_cents * line.qty)}</div>
          </div>
          <div class="qty" data-item="${id}">
            <button aria-label="Azalt" data-delta="-1">−</button>
            <span>${line.qty}</span>
            <button aria-label="Ekle" data-delta="1">+</button>
          </div>
        </div>
        <input class="line-note" data-note="${id}" maxlength="120"
               placeholder="Not ekle (ör. şekersiz)" value="${esc(line.note)}">
      </div>`;
  }).join("");

  if (count === 0) closeCart();
}

function openCart() {
  $("order-error").textContent = "";
  $("sheet").classList.remove("hidden");
  $("backdrop").classList.remove("hidden");
}

function closeCart() {
  $("sheet").classList.add("hidden");
  $("backdrop").classList.add("hidden");
}

// Hem menüdeki hem sepetteki +/- butonları için tek dinleyici (event delegation).
document.addEventListener("click", (event) => {
  const btn = event.target.closest("[data-delta]");
  if (!btn) return;
  const id = Number(btn.closest("[data-item]").dataset.item);
  changeQty(id, Number(btn.dataset.delta));
});

// Satır notları yazıldıkça sepete kaydedilir.
document.addEventListener("input", (event) => {
  const input = event.target.closest("[data-note]");
  if (!input) return;
  const line = cart.get(Number(input.dataset.note));
  if (line) line.note = input.value;
});

$("open-cart").addEventListener("click", openCart);
$("close-cart").addEventListener("click", closeCart);
$("backdrop").addEventListener("click", closeCart);

// --- Siparişi gönder ---------------------------------------------------------

$("send-order").addEventListener("click", async () => {
  const btn = $("send-order");
  btn.disabled = true; // çift tıklamayla iki sipariş gitmesin
  btn.textContent = "Gönderiliyor…";
  $("order-error").textContent = "";
  try {
    const order = await api("POST", `${base}/orders`, {
      // Sadece ürün id, adet ve not gönderiyoruz. Fiyat göndermiyoruz!
      items: [...cart].map(([menu_item_id, line]) => ({
        menu_item_id, quantity: line.qty, note: line.note.trim(),
      })),
      note: $("order-note").value,
    });
    rememberOrder(order.id);
    cart.clear();
    $("order-note").value = "";
    renderCart();
    closeCart();
    toast("Siparişiniz alındı, hazırlanınca haber vereceğiz.");
    await refreshMyOrders();
    $("my-orders").scrollIntoView({ behavior: "smooth" });
  } catch (err) {
    $("order-error").textContent = err.message;
    if (err.message.includes("tükendi")) loadMenu(); // menüyü güncelle
  } finally {
    btn.disabled = false;
    btn.textContent = "Siparişi gönder";
  }
});

// --- Siparişlerimi takip et --------------------------------------------------
// Bu tarayıcıdan verilen sipariş numaralarını hatırlayıp durumlarını
// 5 saniyede bir soruyoruz (polling).

function myOrderIds() {
  try { return JSON.parse(sessionStorage.getItem(ORDERS_KEY)) || []; } catch { return []; }
}

function rememberOrder(id) {
  const ids = [...myOrderIds(), id].slice(-10);
  try { sessionStorage.setItem(ORDERS_KEY, JSON.stringify(ids)); } catch { /* yoksay */ }
}

async function refreshMyOrders() {
  const ids = myOrderIds();
  if (!ids.length) return;
  const results = await Promise.all(
    ids.map((id) => api("GET", `${base}/orders/${id}`).catch(() => null))
  );
  const orders = results.filter(Boolean).reverse();
  $("my-orders").classList.toggle("hidden", orders.length === 0);
  $("my-orders-link").classList.toggle("hidden", orders.length === 0);
  $("my-orders-link").textContent = `Siparişlerim (${orders.length})`;
  $("my-orders-list").innerHTML = orders.map((o) => `
    <div class="card my-order">
      <div class="ticket-head">
        <span>Sipariş #${o.id} · ${localTime(o.created_at)}</span>
        ${statusBadge(o.status)}
      </div>
      <ul class="plain">
        ${o.items.map((i) => `<li>${i.quantity}× ${esc(i.name)}${i.note ? ` <span class="muted">(${esc(i.note)})</span>` : ""}</li>`).join("")}
      </ul>
      <div class="line-total"><span>Tutar</span><span>${money(o.total_cents)}</span></div>
    </div>`).join("");

  // Ödenmemiş (iptal ve ödendi dışındaki) siparişlerin toplamı = masanın hesabı.
  const open = orders.filter((o) => o.status !== "cancelled" && o.status !== "paid");
  const due = open.reduce((sum, o) => sum + o.total_cents, 0);
  $("bill-total").innerHTML = open.length
    ? `<span>Ödenecek toplam</span><strong>${money(due)}</strong>` : "";
}

// --- Garson / hesap ----------------------------------------------------------

document.querySelectorAll("[data-call]").forEach((btn) => {
  btn.addEventListener("click", async () => {
    btn.disabled = true;
    try {
      await api("POST", `${base}/requests`, { kind: btn.dataset.call });
      toast(btn.dataset.call === "bill" ? "Hesap isteğiniz iletildi." : "Garsonumuz geliyor.");
    } catch (err) {
      toast(err.message);
    } finally {
      setTimeout(() => (btn.disabled = false), 3000);
    }
  });
});

loadMenu();
refreshMyOrders();
setInterval(refreshMyOrders, 5000);


// --- Anı duvarı ----------------------------------------------------------------

async function loadMemories() {
  try {
    const list = await api("GET", `${base}/memories`);
    $("memories").classList.toggle("hidden", list.length === 0);
    $("memory-grid").innerHTML = list.map((x) => `
      <figure>
        <img src="${esc(x.image)}" alt="" loading="lazy">
        ${x.caption ? `<figcaption>${esc(x.caption)}</figcaption>` : ""}
      </figure>`).join("");
  } catch { /* duvar yüklenmezse menü yine çalışır */ }
}

$("memory-file").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  try {
    const dataUrl = await resizeImage(file, 1000);
    await api("POST", `${base}/memories`, { data_url: dataUrl, caption: "" });
    toast("Fotoğraf eklendi.");
    await loadMemories();
  } catch (err) {
    toast(err.message);
  }
});

if (tableToken) loadMemories();
