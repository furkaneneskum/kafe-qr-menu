// Mutfak ve servis sekmesi: aktif siparişleri sütunlarda gösterir.
// Panel açıkken başka sekmede olunsa da arka planda yenilenir ve yeni siparişte ses çalar.

const COLUMNS = ["received", "preparing", "ready", "served"];

// Her durumdan sonraki adım ve butonun yazısı.
const NEXT_STEP = {
  received: { status: "preparing", label: "Hazırlamaya başla" },
  preparing: { status: "ready", label: "Hazır" },
  ready: { status: "served", label: "Servis edildi" },
  served: { status: "paid", label: "Ödendi" },
};
const CANCELLABLE = new Set(["received", "preparing"]);
const LATE_MINUTES = 15;

let timer = null;
let knownIds = null;        // daha önce görülen sipariş ve çağrılar (ilk yüklemede null)
let soundOn = true;

async function refresh() {
  try {
    const query = COLUMNS.map((s) => `status=${s}`).join("&");
    const [orders, requests] = await Promise.all([
      api("GET", `/api/orders?${query}`, undefined, { auth: true }),
      api("GET", "/api/requests", undefined, { auth: true }),
    ]);
    notifyIfNew(orders, requests);
    renderOrders(orders);
    renderRequests(requests);
    const waiting = orders.filter((o) => o.status === "received").length;
    document.title = waiting ? `(${waiting}) Panel` : "Panel";
    const badge = $("board-count");
    badge.textContent = waiting;
    badge.classList.toggle("hidden", waiting === 0);
    $("last-update").textContent = "Son güncelleme: " + new Date().toLocaleTimeString("tr-TR");
    $("last-update").classList.remove("offline");
  } catch (err) {
    if (!handleAuthError(err)) {
      $("last-update").textContent = "Bağlantı yok, tekrar deneniyor…";
      $("last-update").classList.add("offline");
    }
  }
}

// Yeni sipariş veya çağrı geldiyse kısa bir ses çal.
function notifyIfNew(orders, requests) {
  const ids = new Set([...orders.map((o) => "o" + o.id), ...requests.map((r) => "r" + r.id)]);
  if (knownIds !== null && [...ids].some((id) => !knownIds.has(id))) beep();
  knownIds = ids;
}

let audioCtx = null;
function beep() {
  if (!soundOn) return;
  try {
    audioCtx = audioCtx || new AudioContext();
    const osc = audioCtx.createOscillator();
    const gain = audioCtx.createGain();
    osc.frequency.value = 880;
    gain.gain.setValueAtTime(0.2, audioCtx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + 0.4);
    osc.connect(gain).connect(audioCtx.destination);
    osc.start();
    osc.stop(audioCtx.currentTime + 0.4);
  } catch { /* tarayıcı ses desteklemiyorsa sessizce geç */ }
}

$("sound").addEventListener("click", () => {
  soundOn = !soundOn;
  $("sound").textContent = soundOn ? "🔔 Ses açık" : "🔕 Ses kapalı";
  if (soundOn) beep(); // tarayıcılar sesi ancak bir tıklamadan sonra izin verir
});

function renderOrders(orders) {
  for (const status of COLUMNS) {
    const list = orders.filter((o) => o.status === status);
    $(`c-${status}`).textContent = list.length;
    $(status).innerHTML = list.length ? list.map(ticket).join("") : `<p class="empty">Sipariş yok</p>`;
  }
}

function ticket(order) {
  const minutes = minutesSince(order.created_at);
  const isNew = order.status === "received" && minutes < 2; // son 2 dakikada gelenleri vurgula
  const late = minutes >= LATE_MINUTES && order.status !== "served";
  const next = NEXT_STEP[order.status];
  return `
    <article class="card ticket ${isNew ? "is-new" : ""}">
      <div class="ticket-head">
        <span>${esc(order.table_name)}</span>
        <span class="${late ? "late" : "muted"}">${minutes} dk</span>
      </div>
      <div class="muted">#${order.id} · ${localTime(order.created_at)} · ${money(order.total_cents)}</div>
      <ul>
        ${order.items.map((i) => `
          <li><strong>${i.quantity}×</strong> ${esc(i.name)}
            ${i.note ? `<div class="note">${esc(i.note)}</div>` : ""}
          </li>`).join("")}
      </ul>
      ${order.note ? `<div class="note">Not: ${esc(order.note)}</div>` : ""}
      <div class="actions">
        ${next ? `<button class="btn-primary btn-sm" data-order="${order.id}" data-status="${next.status}">${next.label}</button>` : ""}
        ${CANCELLABLE.has(order.status) ? `<button class="btn-danger btn-sm" data-order="${order.id}" data-status="cancelled">İptal</button>` : ""}
      </div>
    </article>`;
}

function renderRequests(requests) {
  $("requests").innerHTML = requests.map((r) => `
    <div class="card request">
      <strong>${esc(r.table_name)}</strong>
      <span>${r.kind === "bill" ? "Hesap istiyor" : "Garson çağırıyor"}</span>
      <span class="muted">${minutesSince(r.created_at)} dk</span>
      <button class="btn-sm" data-request="${r.id}">Tamam</button>
    </div>`).join("");
}

document.addEventListener("click", async (event) => {
  const orderBtn = event.target.closest("[data-order]");
  const requestBtn = event.target.closest("[data-request]");
  try {
    if (orderBtn) {
      if (orderBtn.dataset.status === "cancelled" && !confirm("Sipariş iptal edilsin mi?")) return;
      orderBtn.disabled = true;
      await api("PATCH", `/api/orders/${orderBtn.dataset.order}/status`,
        { status: orderBtn.dataset.status }, { auth: true });
      await refresh();
    } else if (requestBtn) {
      requestBtn.disabled = true;
      await api("POST", `/api/requests/${requestBtn.dataset.request}/resolve`, undefined, { auth: true });
      await refresh();
    }
  } catch (err) {
    if (!handleAuthError(err)) { toast(err.message); refresh(); }
  }
});

// Panel giriş yapılınca başlatır, çıkışta durdurur.
function startBoard() {
  refresh();
  clearInterval(timer);
  timer = setInterval(refresh, 5000);
}
function stopBoard() {
  clearInterval(timer);
  timer = null;
  knownIds = null;
}
