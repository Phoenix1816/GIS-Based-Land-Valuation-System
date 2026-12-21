import { ApiError, request, settings } from "./api.js";
import { ALL_KEYS, CADASTRAL_KEYS, COMPUTED, FIELD_LABELS, LISTING_KEYS, LOCATION_KIND, RESOLVE_STATUS, SITE_ERRORS,
         SOURCE_LABELS, STATUS_HELP, STATUS_LABELS } from "./labels.js";
import { renderMap } from "./map.js";

const $ = (id) => document.getElementById(id);
const chromeApi = globalThis.chrome;
const CONTENT_FILES = ["content/base-adapter.js", "content/emlakjet.js", "content/sahibinden.js", "content/hepsiemlak.js", "content/analyze.js"];
const MANUAL_SRC = "Manual user input";

/** Tüm sayfa kaynaklı metinler textContent ile yazılır (innerHTML kullanılmaz). */
function h(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "text") e.textContent = v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid != null) e.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  return e;
}

const state = {
  site: null, pageUrl: null, rawIn: {}, description: "", diag: null,
  fields: {}, edits: {}, confirms: {}, warnings: [], missing: [], duplicates: [], shared: false,
  resolve: null, file: null, lastSaved: null, vSeq: 0,
};

// --------------------------------------------------------------------------------- bildirimler
let toastTimer;
function toast(msg, kind = "ok") {
  const t = $("toast"); t.textContent = msg; t.className = `toast ${kind}`; t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => (t.hidden = true), 6000);
}
function banner(msg, kind = "warn") {
  const b = $("banner");
  if (!msg) { b.hidden = true; return; }
  b.textContent = msg; b.className = `banner ${kind}`; b.hidden = false;
}
function note(id, msg, kind = "") { const n = $(id); if (!msg) { n.hidden = true; return; } n.textContent = msg; n.className = `note ${kind}`; n.hidden = false; }
function errText(e) { return e instanceof ApiError ? `${e.message}${e.code && e.status ? ` (${e.code})` : ""}` : String(e?.message ?? e); }

// --------------------------------------------------------------------------------- A. backend
async function checkBackend() {
  settings.baseUrl = $("backendUrl").value.trim().replace(/\/$/, "");
  settings.token = $("backendToken").value;
  const badge = $("badge");
  badge.textContent = "kontrol ediliyor…"; badge.className = "badge";
  try {
    const d = await request("GET", "/api/health");
    $("healthOut").textContent = JSON.stringify(d, null, 2);
    badge.textContent = "bağlı"; badge.className = "badge ok";
    const rows = [["Sürüm", d.version], ["Veritabanı", d.db_path], ["Kayıtlı ilan", d.listing_count],
                  ["Veri seti / parsel", `${d.dataset_count ?? 0} / ${d.parcel_count ?? 0}`], ["Şema sürümü", d.schema_version]];
    $("healthInfo").replaceChildren(...rows.flatMap(([k, v]) => [h("dt", { text: k }), h("dd", { text: String(v ?? "—") })]));
    const gis = d.gis ?? {};
    const missing = ["shapely", "pyproj", "geopandas"].filter((m) => !gis[m]);
    const g = $("gisWarn");
    if (missing.length) {
      g.textContent = `GIS paketleri eksik: ${missing.join(", ")}. Parsel çözümleme/içe aktarma çalışmaz. backend\\.venv\\Scripts\\pip install -r requirements.txt komutunu çalıştırın.`;
      g.hidden = false;
    } else g.hidden = true;
    await settings.save();
    loadDatasets();
    return true;
  } catch (e) {
    $("healthOut").textContent = `Hata: ${errText(e)}`;
    badge.textContent = "bağlantı yok"; badge.className = "badge err";
    $("healthInfo").replaceChildren();
    return false;
  }
}

// --------------------------------------------------------------------------------- alan işleme
const current = (key) => (key in state.edits ? state.edits[key] : state.fields[key]?.value ?? null);

function buildRawFields() {
  const out = {};
  for (const key of ALL_KEYS) {
    const f = state.fields[key];
    if (key in state.edits) out[key] = { raw: String(state.edits[key] ?? ""), user_edited: true, source: MANUAL_SRC };
    else if (state.confirms[key]) {
      const c = state.confirms[key];
      out[key] = { raw: String(c.value), confirmed: true, source: c.source, note: c.note };
    } else if (state.rawIn[key]) out[key] = state.rawIn[key];
    else if (f && f.value != null) out[key] = { raw: String(f.value), source: f.source, note: f.note };   // açıklamadan türetilenler
    else if (f && f.candidates?.length) out[key] = { raw: null, candidates: f.candidates, source: f.source };
  }
  return out;
}

let vTimer;
function scheduleValidate() { clearTimeout(vTimer); vTimer = setTimeout(validate, 350); }

async function validate() {
  if (!state.pageUrl) { toast("Önce bir sayfa analiz edin.", "warn"); return; }
  const seq = ++state.vSeq;
  try {
    const r = await request("POST", "/api/listings/validate", {
      json: { site: state.site, page_url: state.pageUrl, fields: buildRawFields(), description: state.description || null } });
    if (seq !== state.vSeq) return;
    applyAnalysis(r);
  } catch (e) { toast(`Doğrulama hatası: ${errText(e)}`, "err"); }
}

function applyAnalysis(r) {
  state.fields = r.fields; state.warnings = r.warnings ?? []; state.missing = r.missing ?? [];
  state.duplicates = r.duplicates ?? []; state.shared = !!r.shared_ownership_suspected;
  if (state.shared && !$("sharedChk").dataset.touched) $("sharedChk").checked = true;
  renderAll();
}

function fieldRow(key) {
  const f = state.fields[key] ?? { status: "NOT_FOUND", value: null, candidates: [] };
  const edited = key in state.edits;
  const shown = edited ? state.edits[key] : f.value ?? "";
  const input = h("input", { id: `f_${key}`, value: shown ?? "", readonly: COMPUTED.has(key), spellcheck: "false",
    "aria-label": FIELD_LABELS[key],
    onchange: (ev) => { state.edits[key] = ev.target.value.trim(); setTimeout(renderAll, 0); scheduleValidate(); } });
  const meta = [];
  if (f.source) meta.push(SOURCE_LABELS[f.source] ?? f.source);
  if (f.note) meta.push(f.note);
  const chips = (f.status === "AMBIGUOUS" && !edited && f.candidates?.length)
    ? h("div", { class: "chips" }, h("span", { class: "hint", text: "Aday seç:" }),
        f.candidates.map((c) => h("button", { class: "chip", type: "button", text: c, onclick: () => chooseCandidate(key, c) })))
    : null;
  return h("div", { class: `frow st-${edited ? "VERIFIED" : f.status}` },
    h("label", { for: `f_${key}`, text: FIELD_LABELS[key] }),
    h("div", { class: "fin" }, input, badge(edited ? "VERIFIED" : f.status, edited ? "Düzenlendi" : null)),
    meta.length ? h("div", { class: "meta", text: meta.join(" · ") }) : null, chips);
}

function chooseCandidate(key, value) {
  if ((key === "ada" || key === "parsel") && /^\d+\/\d+$/.test(value)) {
    const [a, p] = value.split("/"); state.edits.ada = a; state.edits.parsel = p;
  } else state.edits[key] = value;
  renderAll(); scheduleValidate();
}

const badge = (status, label) => h("span", { class: `st st-${status}`, title: STATUS_HELP[status] ?? "", text: label ?? STATUS_LABELS[status] ?? status });

// --------------------------------------------------------------------------------- render
function renderAll() {
  const ae = document.activeElement;
  const saved = ae?.id?.startsWith("f_") ? { id: ae.id, value: ae.value, s: ae.selectionStart, e: ae.selectionEnd } : null;
  $("siteName").textContent = state.site ?? "—";
  $("pageUrl").textContent = state.pageUrl ?? "—";
  $("listingFields").replaceChildren(...LISTING_KEYS.map(fieldRow));
  $("cadastralFields").replaceChildren(...CADASTRAL_KEYS.map(fieldRow));
  if (saved) {   // yazılmakta olan (henüz kaydedilmemiş) metni ve imleci koru
    const n = document.getElementById(saved.id);
    if (n) { n.value = saved.value; n.focus(); try { n.setSelectionRange(saved.s, saved.e); } catch (_) {} }
  }

  $("warnings").replaceChildren(...state.warnings.map((w) => h("div", { class: `warnbox ${/SHARED|MISMATCH|AMBIG/.test(w.code) ? "strong" : ""}`, text: w.message })));
  const miss = state.missing.filter((k) => k !== "unit_tl_m2").map((k) => FIELD_LABELS[k]);
  note("missingBox", miss.length ? `Bulunamayan alanlar: ${miss.join(", ")}` : "");
  $("diagOut").textContent = state.diag ? JSON.stringify(state.diag, null, 2) : "—";

  const ORDER = ["ilan_no", "listing_date", "property_type", "zoning_status", "area_m2", "price_tl", "unit_tl_m2", "kaks", "gabari", "title_deed",
    "listed_by", "province", "district", "neighborhood", "ada", "parsel", "pafta", "parcel_area_m2"];
  $("validationBody").replaceChildren(...ORDER.map((k) => {
    const f = state.fields[k]; if (!f) return null;
    const edited = k in state.edits;
    return h("tr", {}, h("td", { text: FIELD_LABELS[k] }), h("td", {}, badge(edited ? "VERIFIED" : f.status)),
      h("td", { text: edited ? SOURCE_LABELS[MANUAL_SRC] : SOURCE_LABELS[f.source] ?? f.source ?? "—" }),
      h("td", { class: "expl", text: edited ? "Kullanıcı girdi; yeniden doğrulanır." : f.note || STATUS_HELP[f.status] }));
  }).filter(Boolean));

  const exact = state.duplicates.filter((d) => d.certainty === "exact");
  const poss = state.duplicates.filter((d) => d.certainty === "possible");
  const dup = $("dupBox");
  if (state.duplicates.length) {
    dup.textContent = [exact.length ? `Bu ilan zaten kayıtlı: #${exact.map((d) => d.id).join(", #")} (${exact[0].reason}).` : "",
      poss.length ? `Aynı mahalle/ada/parsel için başka kayıt(lar): #${poss.map((d) => d.id).join(", #")}.` : ""].filter(Boolean).join(" ");
    dup.hidden = false;
  } else dup.hidden = true;
  updateSaveButtons();
  renderGeo();
}

function renderGeo() {
  const r = state.resolve;
  const hasPoint = r && r.latitude != null;
  $("exportJsonBtn").disabled = !state.pageUrl;
  $("exportGeoBtn").disabled = !hasPoint;
  $("copyCoordBtn").disabled = !hasPoint;
  if (!r) {
    $("geoInfo").replaceChildren(); $("geoWarnings").replaceChildren(); renderMap($("mapSvg"), null, null);
    note("resolveMsg", ""); $("candidates").hidden = true; return;
  }
  const kv = [["Çözümleme durumu", RESOLVE_STATUS[r.status] ?? r.status]];
  if (hasPoint) {
    kv.push(["Konum türü", LOCATION_KIND[r.location_kind] ?? r.location_kind],
      ["Enlem", r.latitude.toFixed(7)], ["Boylam", r.longitude.toFixed(7)], ["Geometri türü", r.geometry_type ?? "—"],
      ["Kaynak CRS", r.source_crs], ["Görüntü CRS", r.display_crs], ["Veri kaynağı", SOURCE_LABELS[r.data_source] ?? r.data_source]);
    if (r.dataset) kv.push(["Veri seti", r.dataset]);
    if (r.parcel_area_m2 != null) kv.push(["Parsel alanı (geometriden)", `${r.parcel_area_m2} m²`]);
    if (r.attribute_area_m2 != null) kv.push(["Veri seti alan özniteliği", `${r.attribute_area_m2} m²`]);
  }
  $("geoInfo").replaceChildren(...kv.flatMap(([k, v]) => [h("dt", { text: k }), h("dd", { text: String(v) })]));
  note("resolveMsg", r.message ?? "", r.status === "RESOLVED" || r.status === "MANUAL" ? "" : "warn");
  $("geoWarnings").replaceChildren(...(r.warnings ?? []).map((w) => h("div", { class: `warnbox ${/SHARED|PRECISION|MISMATCH|DIFFERS|OUTSIDE/.test(w.code) ? "strong" : ""}`, text: w.message })));
  renderMap($("mapSvg"), r.geometry, hasPoint ? r : null);
  renderCandidates(r.candidates ?? [], r.status);
}

function renderCandidates(cands, status) {
  const box = $("candidates");
  if (!cands.length) { box.hidden = true; box.replaceChildren(); return; }
  box.hidden = false;
  const title = status === "NOT_FOUND" ? "Aynı ada/parsel başka yerde var (otomatik seçilmedi):" : "Aday parseller — birini seçin:";
  box.replaceChildren(h("div", { class: "hint", text: title }), ...cands.map((c) =>
    h("div", { class: "cand" },
      h("span", { text: `${[c.il, c.ilce, c.mahalle].filter(Boolean).join(" / ") || "(konum bilgisi yok)"} · ${c.ada}/${c.parsel} · ${c.dataset}` }),
      h("button", { class: "btn small", text: "Bunu kullan", onclick: () => resolve({ parcel_id: c.parcel_id }) }))));
}

function updateSaveButtons() {
  const ok = !!state.pageUrl && $("approveChk").checked;
  $("saveBtn").disabled = !ok;
  $("saveDupBtn").disabled = !ok;
}

// --------------------------------------------------------------------------------- B. analiz
async function activeTab() {
  const [tab] = await chromeApi.tabs.query({ active: true, currentWindow: true });
  if (!tab) throw new Error("Etkin sekme bulunamadı.");
  return tab;
}

async function analyze() {
  banner("");
  const btn = $("analyzeBtn"); btn.disabled = true; btn.textContent = "Analiz ediliyor…";
  try {
    const tab = await activeTab();
    let result;
    try {
      await chromeApi.scripting.executeScript({ target: { tabId: tab.id }, files: CONTENT_FILES });
      [{ result }] = await chromeApi.scripting.executeScript({ target: { tabId: tab.id }, func: () => globalThis.__LandScout.analyze() });
    } catch (e) {
      throw new Error("Bu sayfada çalışma izni yok veya sayfa analiz edilemiyor (yalnızca Emlakjet ilan sayfaları desteklenir). " + (e?.message ?? ""));
    }
    if (!result?.ok) {
      const base = SITE_ERRORS[result?.error] ?? "Analiz başarısız.";
      throw new Error(`${base}${result?.message ? " " + result.message : ""}${result?.hostname ? ` (${result.hostname})` : ""}`);
    }
    const rawIn = {};
    for (const [k, v] of Object.entries(result.fields)) rawIn[k] = { raw: v.raw ?? null, source: v.source ?? "Listing page", candidates: v.candidates ?? [], weak: !!v.weak, note: v.note ?? null };
    Object.assign(state, { site: result.site, pageUrl: result.page_url, rawIn, description: result.description ?? "", diag: result.diagnostics ?? null,
      edits: {}, confirms: {}, resolve: null, lastSaved: null });
    $("sharedChk").checked = false; delete $("sharedChk").dataset.touched; $("approveChk").checked = false;
    note("saveMsg", ""); $("saveDupBtn").hidden = true;
    if (!(await ensureBackend())) throw new Error("Backend'e bağlanılamadı; ham veri işlenemedi.");
    const r = await request("POST", "/api/listings/analyze", { json: { site: result.site, page_url: result.page_url, fields: rawIn, description: state.description || null } });
    applyAnalysis(r);
    toast("Analiz tamamlandı. Değerleri inceleyip düzeltin.");
  } catch (e) {
    banner(errText(e), "err");
  } finally { btn.disabled = false; btn.textContent = "Sayfayı analiz et"; }
}

async function ensureBackend() { return $("badge").classList.contains("ok") || (await checkBackend()); }

// --------------------------------------------------------------------------------- C/D. parsel çözümleme
function resolveBody(extra = {}) {
  const val = (k) => { const v = current(k); return v == null || v === "" ? null : String(v); };
  const area = Number(current("area_m2"));
  return { province: val("province"), district: val("district"), neighborhood: val("neighborhood"), ada: val("ada"), parsel: val("parsel"),
    pafta: val("pafta"), listing_area_m2: Number.isFinite(area) && area > 0 ? area : null, shared_ownership: $("sharedChk").checked, ...extra };
}

async function resolve(extra = {}) {
  const btn = $("resolveBtn"); btn.disabled = true;
  try {
    if (!(await ensureBackend())) throw new Error("Backend'e bağlanılamadı.");
    const r = await request("POST", "/api/parcels/resolve", { json: resolveBody(extra) });
    state.resolve = r;
    if (r.status === "RESOLVED") {
      for (const [k, v] of Object.entries(r.verified_fields ?? {})) { state.confirms[k] = v; delete state.edits[k]; }
      for (const [k, v] of Object.entries(r.dataset_fields ?? {})) {
        if (!(k in state.edits) && (state.fields[k]?.status === "NOT_FOUND" || !state.fields[k])) state.confirms[k] = v;
      }
      if (state.pageUrl) await validate();
    }
    renderAll();
    if (r.status === "RESOLVED") toast("Parsel çözüldü (parsel merkezi koordinatı).");
  } catch (e) {
    note("resolveMsg", errText(e), "err");
  } finally { btn.disabled = false; }
}

async function useManual() {
  const lat = Number($("manLat").value.replace(",", ".")), lon = Number($("manLon").value.replace(",", "."));
  if (!Number.isFinite(lat) || !Number.isFinite(lon) || $("manLat").value.trim() === "" || $("manLon").value.trim() === "") {
    note("resolveMsg", "Geçerli enlem ve boylam girin (ondalık nokta).", "err"); return;
  }
  await resolve({ manual: { latitude: lat, longitude: lon } });
}

// --------------------------------------------------------------------------------- F. içe/dışa aktarma
function chooseFile(kind, file) {
  state.file = file ? { kind, file } : null;
  $("fileChosen").textContent = file ? `${kind === "geojson" ? "GeoJSON" : "Shapefile ZIP"}: ${file.name} (${(file.size / 1024).toFixed(0)} KB)` : "Dosya seçilmedi.";
  $("importBtn").disabled = !file;
  $("mappingBox").hidden = true; $("mappingBox").replaceChildren(); note("importMsg", "");
}

const MAP_FIELDS = [["ada", "Ada *"], ["parsel", "Parsel *"], ["mahalle", "Mahalle"], ["pafta", "Pafta"], ["il", "İl"], ["ilce", "İlçe"], ["alan", "Alan"]];

function showMapping(details) {
  const box = $("mappingBox");
  const opts = (sel) => [h("option", { value: "", text: "(yok)" }), ...details.fields.map((f) => h("option", { value: f, text: f, selected: f === sel }))];
  box.replaceChildren(h("div", { class: "hint", text: "Alan eşlemesi: dosyadaki hangi alan neyi ifade ediyor? (* zorunlu)" }),
    ...MAP_FIELDS.map(([k, lbl]) => h("label", { class: "maprow" }, h("span", { text: lbl }), h("select", { "data-map": k }, ...opts(details.detected?.[k])))),
    details.samples ? h("details", { class: "sub" }, h("summary", { text: "Örnek değerler" }), h("pre", { text: JSON.stringify(details.samples, null, 1) })) : null);
  box.hidden = false;
}

async function doImport() {
  if (!state.file) return;
  const { kind, file } = state.file;
  const form = new FormData();
  form.append("file", file);
  if ($("dsName").value.trim()) form.append("name", $("dsName").value.trim());
  if ($("dsCrs").value.trim()) form.append("crs", $("dsCrs").value.trim());
  if (kind === "shapefile") {
    if ($("dsEncoding").value.trim()) form.append("encoding", $("dsEncoding").value.trim());
    if ($("dsShpName").value.trim()) form.append("shp_name", $("dsShpName").value.trim());
  }
  const selects = [...document.querySelectorAll("#mappingBox select[data-map]")];
  if (selects.length) {
    const m = Object.fromEntries(selects.filter((s) => s.value).map((s) => [s.dataset.map, s.value]));
    form.append("mapping", JSON.stringify(m));
  }
  const btn = $("importBtn"); btn.disabled = true;
  try {
    if (!(await ensureBackend())) throw new Error("Backend'e bağlanılamadı.");
    const r = await request("POST", kind === "geojson" ? "/api/parcels/import-geojson" : "/api/parcels/import-shapefile", { form });
    const lines = [`“${r.name}” içe aktarıldı: ${r.feature_count} parsel · CRS ${r.crs}`, ...(r.skipped_non_polygon ? [`${r.skipped_non_polygon} poligon olmayan öğe atlandı.`] : []), ...(r.warnings ?? [])];
    note("importMsg", lines.join("\n"), r.warnings?.length ? "warn" : "ok");
    $("mappingBox").hidden = true; $("mappingBox").replaceChildren();
    chooseFileKeepMsg();
    toast("Veri seti yüklendi (yalnızca yerel veritabanında).");
    loadDatasets();
  } catch (e) {
    note("importMsg", errText(e), "err");
    if (e instanceof ApiError) {
      if (e.code === "NEEDS_FIELD_MAPPING" && e.details?.fields) showMapping(e.details);
      if (["NEEDS_CRS", "CRS_MISMATCH", "MISSING_CRS"].includes(e.code)) $("dsCrs").focus();
      if (e.code === "MULTIPLE_SHAPEFILES" && Array.isArray(e.details)) {
        $("importMsg").append(document.createElement("br"), ...e.details.map((n) => h("button", { class: "chip", type: "button", text: n, onclick: () => { $("dsShpName").value = n; doImport(); } })));
      }
    }
  } finally { btn.disabled = !state.file; }
}
function chooseFileKeepMsg() { state.file = null; $("fileChosen").textContent = "Dosya seçilmedi."; $("importBtn").disabled = true; $("geojsonFile").value = ""; $("shpFile").value = ""; }

async function loadDatasets() {
  const box = $("datasets");
  try {
    const { items } = await request("GET", "/api/parcels/datasets");
    if (!items.length) { box.replaceChildren(h("span", { class: "hint", text: "Yüklü veri seti yok." })); return; }
    box.replaceChildren(...items.map((d) => h("div", { class: "ds" },
      h("div", {}, h("b", { text: d.name }), h("div", { class: "meta", text: `${d.kind} · ${d.feature_count} parsel · ${d.crs}` })),
      h("button", { class: "btn small danger", text: "Sil", onclick: async () => {
        if (!confirm(`“${d.name}” veri seti ve ${d.feature_count} parseli silinsin mi?`)) return;
        try { await request("DELETE", `/api/parcels/datasets/${d.id}`); loadDatasets(); } catch (e) { toast(errText(e), "err"); }
      } }))));
  } catch (e) { box.replaceChildren(h("span", { class: "hint", text: `Liste alınamadı: ${errText(e)}` })); }
}

function download(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = h("a", { href: url, download: name }); document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
const slug = () => (state.fields.ilan_no?.value ?? "ilan").toString().replace(/[^\w-]/g, "") || "ilan";

function exportJson() {
  const fields = Object.fromEntries(Object.entries(state.fields).map(([k, f]) => {
    const edited = k in state.edits;
    return [k, { value: edited ? state.edits[k] : f.value, status: edited ? "VERIFIED" : f.status, source: edited ? MANUAL_SRC : f.source, note: f.note }];
  }));
  const r = state.resolve;
  const location = r && r.latitude != null ? { status: r.status, location_kind: r.location_kind, latitude: r.latitude, longitude: r.longitude, crs: "EPSG:4326",
    source_crs: r.source_crs, geometry_type: r.geometry_type, data_source: r.data_source, dataset: r.dataset, parcel_area_m2_geometry: r.parcel_area_m2,
    attribute_area_m2: r.attribute_area_m2, precision_note: r.precision_note, warnings: r.warnings } : null;
  download(`landscout-${slug()}.json`, JSON.stringify({ exported_at: new Date().toISOString(), site: state.site, page_url: state.pageUrl, fields, location, warnings: state.warnings }, null, 2), "application/json");
}

function exportGeoJson() {
  const r = state.resolve; if (!r || r.latitude == null) return;
  const props = { ada: current("ada"), parsel: current("parsel"), mahalle: current("neighborhood"), ilce: current("district"), il: current("province"),
    ilan_no: current("ilan_no"), data_source: r.data_source, location_kind: r.location_kind };
  const features = [];
  if (r.geometry) features.push({ type: "Feature", properties: { ...props, kind: "parcel" }, geometry: r.geometry });
  features.push({ type: "Feature", properties: { ...props, kind: r.location_kind, note: r.precision_note ?? null }, geometry: { type: "Point", coordinates: [r.longitude, r.latitude] } });
  download(`landscout-${slug()}.geojson`, JSON.stringify({ type: "FeatureCollection", features }, null, 2), "application/geo+json");   // GeoJSON: [boylam, enlem]
}

async function copyCoords() {
  const r = state.resolve; if (!r || r.latitude == null) return;
  const text = `${r.latitude.toFixed(7)}, ${r.longitude.toFixed(7)}`;      // enlem, boylam
  try { await navigator.clipboard.writeText(text); toast(`Kopyalandı: ${text} (enlem, boylam)`); }
  catch { const t = h("textarea", { }); t.value = text; document.body.append(t); t.select(); document.execCommand("copy"); t.remove(); toast(`Kopyalandı: ${text}`); }
}

// --------------------------------------------------------------------------------- G. kaydet
async function save(allowDuplicate = false) {
  if (!$("approveChk").checked) { toast("Önce onay kutusunu işaretleyin.", "warn"); return; }
  const r = state.resolve;
  const cadastral = r && r.latitude != null ? { geometry: r.geometry, crs: r.source_crs, latitude: r.latitude, longitude: r.longitude, geometry_source: r.data_source,
    resolution_status: r.status, location_kind: r.location_kind, parcel_id: r.parcel_id, parcel_area_m2: r.parcel_area_m2 } : null;
  const btn = $("saveBtn"); btn.disabled = true;
  try {
    const res = await request("POST", "/api/listings", { json: { approved: true, allow_duplicate: allowDuplicate, site: state.site, page_url: state.pageUrl,
      fields: buildRawFields(), cadastral, review_notes: $("reviewNotes").value.trim() || null } });
    state.lastSaved = res.id;
    note("saveMsg", `Kaydedildi: #${res.id} (${res.saved_at}).`, "ok");
    toast(`Kayıt başarılı: #${res.id}`);
    $("saveDupBtn").hidden = true; $("approveChk").checked = false;
    checkBackend();
  } catch (e) {
    if (e instanceof ApiError && e.code === "DUPLICATE") {
      note("saveMsg", `Kaydedilmedi: ${e.message} ${(e.details ?? []).map((d) => `#${d.id} (${d.reason})`).join("; ")}`, "warn");
      $("saveDupBtn").hidden = false;
    } else note("saveMsg", `Kaydedilemedi: ${errText(e)}`, "err");
  } finally { updateSaveButtons(); }
}

// --------------------------------------------------------------------------------- başlangıç
function wire() {
  $("checkBtn").addEventListener("click", checkBackend);
  $("analyzeBtn").addEventListener("click", analyze);
  $("resolveBtn").addEventListener("click", () => resolve());
  $("manualBtn").addEventListener("click", useManual);
  $("validateBtn").addEventListener("click", validate);
  $("sharedChk").addEventListener("change", (e) => { e.target.dataset.touched = "1"; });
  $("geojsonFile").addEventListener("change", (e) => chooseFile("geojson", e.target.files[0]));
  $("shpFile").addEventListener("change", (e) => chooseFile("shapefile", e.target.files[0]));
  $("importBtn").addEventListener("click", doImport);
  $("exportJsonBtn").addEventListener("click", exportJson);
  $("exportGeoBtn").addEventListener("click", exportGeoJson);
  $("copyCoordBtn").addEventListener("click", copyCoords);
  $("approveChk").addEventListener("change", updateSaveButtons);
  $("saveBtn").addEventListener("click", () => save(false));
  $("saveDupBtn").addEventListener("click", () => save(true));
  $("copyDiagBtn").addEventListener("click", async () => { try { await navigator.clipboard.writeText($("diagOut").textContent); toast("Tanılama kopyalandı."); } catch { toast("Kopyalanamadı.", "err"); } });
  // Sekme değişirse eski ilan verisini yanlışlıkla başka sayfaya bağlamamak için uyar.
  chromeApi.tabs?.onUpdated.addListener((_id, info, tab) => {
    if (info.url && tab.active && state.pageUrl && !info.url.startsWith(state.pageUrl.split("?")[0])) banner("Sayfa değişti. Panelde önceki ilanın verisi var; yeni ilan için “Sayfayı analiz et”e basın.", "warn");
  });
  chromeApi.tabs?.onActivated.addListener(() => { if (state.pageUrl) banner("Sekme değişti. Panelde önceki ilanın verisi olabilir; gerekirse yeniden analiz edin.", "warn"); });
}

(async () => {
  await settings.load();
  $("backendUrl").value = settings.baseUrl; $("backendToken").value = settings.token;
  wire(); renderAll(); checkBackend();
})();

// Test kancası (yalnızca tarayıcı testleri için; veri sızdırmaz)
globalThis.__landscoutState = state;
