/* LandScout — ortak adaptör altyapısı (içerik betiği).
 * YALNIZCA kullanıcı "Sayfayı analiz et" düğmesine bastığında, o an açık sayfada çalışır.
 * Satıcı adı / telefon / e-posta ASLA okunmaz veya gönderilmez (açıklamadaki telefon/e-posta ayrıca maskelenir).
 */
(() => {
  const NS = (globalThis.__LandScout = globalThis.__LandScout || { adapters: [] });
  if (NS.baseLoaded) return;
  NS.baseLoaded = true;

  const TR = { "ç": "c", "ğ": "g", "ı": "i", "İ": "i", "I": "i", "ö": "o", "ş": "s", "ü": "u", "â": "a", "î": "i", "û": "u",
               "Ç": "c", "Ğ": "g", "Ö": "o", "Ş": "s", "Ü": "u" };
  const fold = (s) => String(s ?? "").replace(/[çğıİIöşüâîûÇĞÖŞÜ]/g, (c) => TR[c]).toLowerCase();
  const clean = (s) => String(s ?? "").replace(/ /g, " ").replace(/\s+/g, " ").trim();
  const labelKey = (s) => fold(s).replace(/[^a-z0-9²]/g, "").replace(/²/g, "2");
  const PLACEHOLDER = new Set(["", "-", "--", "yok", "belirtilmemis", "bilinmiyor", "bilgi yok"]);
  const isPlaceholder = (s) => PLACEHOLDER.has(fold(clean(s)));

  const PHONE = /(?<![\d.,])(?:\+?90[\s\-.]*)?\(?0?[2-5]\d{2}\)?[\s\-.]*\d{3}[\s\-.]*\d{2}[\s\-.]*\d{2}(?!\d)/g;
  const EMAIL = /[\w.+-]+@[\w-]+(?:\.[\w-]+)+/g;
  const redact = (s) => String(s ?? "").replace(EMAIL, "[e-posta]").replace(PHONE, "[telefon]");

  const textOf = (el) => clean(el?.innerText ?? el?.textContent ?? "");

  /** Sayfadaki etiket/değer çiftlerini toplar. Strateji adı tanılama için saklanır. */
  function collectPairs(root) {
    const pairs = [];
    const seen = new Set();
    const push = (label, value, strategy) => {
      label = clean(label).replace(/:$/, "").trim();
      value = clean(value);
      if (!label || label.length > 60 || !value || value.length > 400) return;
      const k = labelKey(label) + "|" + value;
      if (seen.has(k)) return;
      seen.add(k);
      pairs.push({ label, value, strategy });
    };
    // 1) <dl><dt>..</dt><dd>..</dd>
    root.querySelectorAll("dt").forEach((dt) => {
      const dd = dt.nextElementSibling;
      if (dd && dd.tagName === "DD") push(textOf(dt), textOf(dd), "dl");
    });
    // 2) tablo satırları (2 hücre)
    root.querySelectorAll("tr").forEach((tr) => {
      const cells = [...tr.children].filter((c) => c.tagName === "TD" || c.tagName === "TH");
      if (cells.length === 2) push(textOf(cells[0]), textOf(cells[1]), "table");
    });
    // 3) tam iki alt öğeli kapsayıcılar: <li><span>Etiket</span><span>Değer</span></li>
    root.querySelectorAll("li, div, p, span").forEach((el) => {
      if (el.children.length !== 2) return;
      const [a, b] = el.children;
      const ta = textOf(a), tb = textOf(b);
      if (ta && tb && ta.length <= 40 && tb.length <= 400 && ta !== tb) push(ta, tb, "pair-children");
    });
    // 4) "Etiket: değer" metni (yaprak benzeri öğeler)
    root.querySelectorAll("li, p, div, span").forEach((el) => {
      if (el.children.length > 3) return;
      const t = textOf(el);
      if (t.length > 200) return;
      const m = t.match(/^([^:\n]{1,40}):\s*(\S.{0,180})$/);
      if (m) push(m[1], m[2], "label-colon");
    });
    return pairs;
  }

  /** Eş anlamlı etiketlerden ham değer + aday listesi üretir. */
  function pick(pairs, synonyms, source = "Listing page") {
    const keys = new Set(synonyms.map(labelKey));
    const hits = pairs.filter((p) => keys.has(labelKey(p.label)));
    if (!hits.length) return null;
    const seen = new Set(), cands = [];
    for (const h of hits) {
      const f = fold(h.value);
      if (!seen.has(f)) { seen.add(f); cands.push(h.value); }
    }
    return { raw: hits[0].value, candidates: cands.length > 1 ? cands : [], source,
             origin: `${hits[0].strategy}:${hits[0].label}` };
  }

  function readJsonLd(doc) {
    const out = [];
    doc.querySelectorAll('script[type="application/ld+json"]').forEach((s) => {
      try {
        const j = JSON.parse(s.textContent);
        const stack = Array.isArray(j) ? [...j] : [j];
        while (stack.length) {
          const o = stack.pop();
          if (!o || typeof o !== "object") continue;
          out.push(o);
          for (const v of Object.values(o)) if (v && typeof v === "object") stack.push(v);
        }
      } catch (_) { /* geçersiz JSON-LD yok sayılır */ }
    });
    return out;
  }

  const META = (doc, ...names) => {
    for (const n of names) {
      const el = doc.querySelector(`meta[property="${n}"], meta[name="${n}"]`);
      if (el?.content) return clean(el.content);
    }
    return null;
  };

  class BaseAdapter {
    /** Alt sınıflar: id, label, hosts, extract(doc, loc) */
    constructor() { this.id = "base"; this.label = "Base"; this.hosts = []; this.implemented = false; }
    matches(loc) { return this.hosts.some((h) => loc.hostname === h || loc.hostname.endsWith("." + h)); }
    isListingPage(_loc) { return true; }
    extract(_doc, _loc) { throw new Error("extract() uygulanmadı"); }
  }

  Object.assign(NS, { fold, clean, labelKey, isPlaceholder, redact, textOf, collectPairs, pick, readJsonLd, META,
                      BaseAdapter, register(a) { NS.adapters.push(a); } });
})();
