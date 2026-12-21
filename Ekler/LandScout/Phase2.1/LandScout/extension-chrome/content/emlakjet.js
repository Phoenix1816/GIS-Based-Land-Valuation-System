/* LandScout — Emlakjet adaptörü.
 * UYARI: Emlakjet DOM'u bu geliştirme ortamından doğrulanamadı (site otomatik erişimi reddetti). Adaptör, belirli CSS
 * sınıflarına bağlı kalmamak için genel stratejiler kullanır (etiket/değer çiftleri, JSON-LD, meta, breadcrumb).
 * Gerçek bir ilanda test etmek için yan paneldeki "Tanılama" bölümünü kullanın.
 */
(() => {
  const NS = globalThis.__LandScout;
  if (!NS || NS.emlakjetLoaded) return;
  NS.emlakjetLoaded = true;
  const { fold, clean, isPlaceholder, redact, textOf, collectPairs, pick, readJsonLd, META, BaseAdapter } = NS;

  const SYNONYMS = {
    ilan_no: ["İlan No", "İlan Numarası", "İlan Kodu", "Emlakjet İlan No"],
    listing_date: ["İlan Güncelleme Tarihi", "İlan Tarihi", "Güncelleme Tarihi", "İlan Giriş Tarihi", "Yayın Tarihi", "İlan Oluşturma Tarihi"],
    province: ["İl", "Şehir"],
    district: ["İlçe"],
    neighborhood: ["Mahalle"],
    property_type: ["Emlak Tipi", "Tipi", "Tip", "Kategori", "Kategorisi", "Arsa Tipi", "Emlak Türü"],
    zoning_status: ["İmar Durumu", "İmar"],
    area_m2: ["m²", "m2", "Metrekare", "Arsa Alanı", "Arsa Metrekare", "Brüt m²", "Brüt Metrekare", "Net m²", "Alan", "Toplam m²"],
    price_tl: ["Fiyat", "Satış Fiyatı"],
    kaks: ["KAKS", "KAKS (Emsal)", "Emsal (KAKS)", "Emsal", "Emsal Oranı", "Kat Alanı Kat Sayısı"],
    gabari: ["Gabari", "Gabarisi", "Yükseklik", "Yençok"],
    title_deed: ["Tapu Durumu", "Tapu", "Tapu Tipi", "Tapu Türü"],
    listed_by: ["Kimden"],           // yalnızca kategori (Sahibinden / Emlak Ofisinden / ...); isim okunmaz
    ada: ["Ada", "Ada No", "Ada Numarası"],
    parsel: ["Parsel", "Parsel No", "Parsel Numarası"],
    pafta: ["Pafta", "Pafta No"],
    parcel_area_m2: ["Parsel Alanı", "Tapu Alanı"],
  };

  const stripCategory = (s) => clean(s).replace(/\s+(satılık|kiralık|günlük kiralık|devren)\b.*$/i, "").trim();
// "Ankara Gölbaşı" -> "Gölbaşı" (breadcrumb ilçe adının önüne il adını koyabilir); geriye anlamlı ad kalmazsa dokunmaz
const stripPrefix = (name, prefix) => {
  const n = clean(name), p = clean(prefix);
  if (!p || fold(n).startsWith(fold(p) + " ")) { const rest = n.slice(p.length).trim(); if (p && rest && !/^(mahallesi|mah\.?|köyü)$/i.test(rest)) return rest; }
  return n;
};
  const NEIGHBORHOOD_SUFFIX = /(mahallesi|mah\.?|köyü|mevkii)$/i;
  const GENERIC_CRUMBS = new Set(["ana sayfa", "anasayfa", "emlakjet", "satilik", "kiralik", "arsa", "konut", "isyeri"]);

  function breadcrumbNames(doc, ld) {
    for (const o of ld) {
      if (o["@type"] === "BreadcrumbList" && Array.isArray(o.itemListElement)) {
        const names = o.itemListElement
          .sort((a, b) => (a.position ?? 0) - (b.position ?? 0))
          .map((i) => clean(i.name ?? i.item?.name ?? ""))
          .filter(Boolean);
        if (names.length) return { names, origin: "jsonld-breadcrumb" };
      }
    }
    const els = doc.querySelectorAll('[aria-label*="readcrumb" i] a, nav[class*="readcrumb" i] a, ol[class*="readcrumb" i] li, [class*="readcrumb" i] a');
    const names = [...els].map(textOf).filter(Boolean);
    return names.length ? { names: [...new Set(names)], origin: "dom-breadcrumb" } : { names: [], origin: null };
  }

  function findDescription(doc) {
    // a) "İlan Açıklaması" başlığından sonraki blok
    const heads = [...doc.querySelectorAll("h1,h2,h3,h4,h5,div,span,p,strong")].filter(
      (e) => e.children.length === 0 && /^(ilan )?aciklama(si)?$/.test(fold(textOf(e)).replace(/[^a-z ]/g, "").trim()));
    for (const h of heads) {
      const cands = [h.nextElementSibling, h.parentElement?.nextElementSibling, h.parentElement];
      for (const c of cands) {
        const t = textOf(c).replace(textOf(h), "").trim();
        if (t.length > 20) return { text: t, origin: "heading:İlan Açıklaması" };
      }
    }
    // b) sınıf/id ipuçları
    let best = "";
    doc.querySelectorAll('[class*="description" i], [class*="aciklama" i], [id*="description" i], [id*="aciklama" i]').forEach((e) => {
      const t = textOf(e);
      if (t.length > best.length && t.length < 20000) best = t;
    });
    return best ? { text: best, origin: "class-hint:description" } : { text: "", origin: null };
  }

  class EmlakjetAdapter extends BaseAdapter {
    constructor() { super(); this.id = "emlakjet"; this.label = "Emlakjet"; this.hosts = ["emlakjet.com"]; this.implemented = true; }
    isListingPage(loc) { return /^\/ilan\//.test(loc.pathname); }

    extract(doc, loc) {
      const diag = { origins: {}, pairCount: 0, notes: [] };
      const fields = {};
      const set = (key, v) => { if (v) { fields[key] = v; diag.origins[key] = v.origin || v.note || "?"; } };

      const root = doc.querySelector("main") || doc.body;
      const pairs = collectPairs(root);
      diag.pairCount = pairs.length;
      const ld = readJsonLd(doc);

      for (const [key, syn] of Object.entries(SYNONYMS)) {
        if (key === "price_tl") continue;
        const hit = pick(pairs, syn);
        if (hit) set(key, hit);
      }

      // ---- ilan no: etiket ("İlan No") asıl kaynak; URL sonundaki sayı / başlıktaki #123 çapraz kontrol ve yedek.
      // Veritabanı satır kimliği (id) ile ilgisi yoktur; bulunamazsa alan boş bırakılır.
      const m = loc.pathname.match(/-(\d{5,})\/?$/) || (doc.title || "").match(/#(\d{5,})/);
      const urlId = m ? m[1] : null;
      if (fields.ilan_no) {
        const labelId = (fields.ilan_no.raw.match(/\d{5,}/) || [null])[0];
        if (urlId && labelId && urlId !== labelId) {
          fields.ilan_no.candidates = [fields.ilan_no.raw, urlId];
          fields.ilan_no.note = "Sayfa etiketi ile adresteki numara farklı";
        }
      } else if (urlId) {
        set("ilan_no", { raw: urlId, source: "Listing page", note: "İlan adresinden/başlıktan alındı", origin: "url/title" });
      }

      // ---- fiyat: JSON-LD > meta > etiket > (zayıf) fiyat sınıfı
      const priceCands = [];
      for (const o of ld) {
        const offer = o.offers && (Array.isArray(o.offers) ? o.offers[0] : o.offers);
        const price = offer?.price ?? o.price;
        if (price != null && price !== "") priceCands.push({ raw: `${price} ${offer?.priceCurrency ?? o.priceCurrency ?? ""}`.trim(), origin: "jsonld" });
      }
      const metaPrice = META(doc, "product:price:amount", "og:price:amount");
      if (metaPrice) priceCands.push({ raw: `${metaPrice} ${META(doc, "product:price:currency", "og:price:currency") ?? ""}`.trim(), origin: "meta" });
      const labelPrice = pick(pairs, SYNONYMS.price_tl);
      if (labelPrice) priceCands.push({ raw: labelPrice.raw, origin: labelPrice.origin });
      if (priceCands.length) {
        const first = priceCands[0];
        const uniq = [...new Set(priceCands.map((p) => p.raw))];
        set("price_tl", { raw: first.raw, candidates: uniq.length > 1 ? uniq : [], source: "Listing page", origin: first.origin });
      } else {
        const el = [...root.querySelectorAll('[class*="price" i]')].find((e) => /(TL|₺)/.test(textOf(e)) && textOf(e).length < 40);
        if (el) set("price_tl", { raw: textOf(el), source: "Listing page", weak: true,
                                  note: "İlk fiyat öğesi alındı (benzer ilan fiyatlarıyla karışmış olabilir); kontrol edin", origin: "class-hint:price" });
      }

      // ---- konum: etiket yoksa breadcrumb
      const bc = breadcrumbNames(doc, ld);
      if (bc.names.length && (!fields.neighborhood || !fields.district || !fields.province)) {
        const crumbs = bc.names.map(stripCategory).filter((n) => n && !GENERIC_CRUMBS.has(fold(n)));
        const i = crumbs.findIndex((n) => NEIGHBORHOOD_SUFFIX.test(n));
        if (i >= 0) {
          const prov = i >= 2 ? crumbs[i - 2] : "";
          const dist = i >= 1 ? stripPrefix(crumbs[i - 1], prov) : "";
          if (!fields.neighborhood) set("neighborhood", { raw: stripPrefix(crumbs[i], dist), source: "Listing page", origin: bc.origin });
          if (!fields.district && i >= 1) set("district", { raw: dist, source: "Listing page", weak: true,
            note: "Sayfa yolundaki sıradan çıkarıldı (ilçe); kontrol edin", origin: bc.origin });
          if (!fields.province && i >= 2) set("province", { raw: crumbs[i - 2], source: "Listing page", weak: true,
            note: "Sayfa yolundaki sıradan çıkarıldı (il); kontrol edin", origin: bc.origin });
        } else {
          diag.notes.push("Breadcrumb bulundu ancak mahalle öğesi tanınamadı.");
        }
      }

      // ---- açıklama (telefon/e-posta maskelenir)
      const d = findDescription(doc);
      const description = redact(d.text).slice(0, 20000);
      diag.origins.description = d.origin || "bulunamadı";
      if (!description) diag.notes.push("İlan açıklaması bulunamadı; ada/parsel yalnızca alan etiketlerinden aranır.");

      // ---- tanılama için etiket listesi (yalnızca etiket adları, değer yok)
      diag.labelsSeen = [...new Set(pairs.map((p) => p.label))].slice(0, 80);

      return { site: this.id, page_url: loc.origin + loc.pathname, fields, description, diagnostics: diag };
    }
  }
  NS.register(new EmlakjetAdapter());
})();
