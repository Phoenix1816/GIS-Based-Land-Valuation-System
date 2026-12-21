const api = globalThis.browser ?? chrome;
const $ = (id) => document.getElementById(id);

async function check() {
  const base = $("backendUrl").value.replace(/\/$/, "");
  $("badge").textContent = "kontrol ediliyor…"; $("badge").className = "badge";
  try {
    const r = await fetch(`${base}/api/health`);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const data = await r.json();
    $("healthOut").textContent = JSON.stringify(data, null, 2);
    $("badge").textContent = "bağlı"; $("badge").className = "badge ok";
    api.storage.local.set({ backendUrl: base });
  } catch (e) {
    $("healthOut").textContent = `Hata: ${e.message}\nBackend çalışıyor mu?`;
    $("badge").textContent = "bağlantı yok"; $("badge").className = "badge err";
  }
}

$("checkBtn").addEventListener("click", check);
api.storage.local.get("backendUrl").then(({ backendUrl }) => {
  if (backendUrl) $("backendUrl").value = backendUrl;
  check();
});
