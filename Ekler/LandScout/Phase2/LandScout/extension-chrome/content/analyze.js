/* LandScout — giriş noktası. Yalnızca yan panelden, kullanıcı tıklamasıyla enjekte edilip çağrılır. */
(() => {
  const NS = globalThis.__LandScout;
  NS.analyze = function analyze() {
    const adapter = NS.adapters.find((a) => a.matches(location));
    if (!adapter) return { ok: false, error: "UNSUPPORTED_SITE", hostname: location.hostname };
    if (!adapter.implemented) return { ok: false, error: "ADAPTER_NOT_IMPLEMENTED", site: adapter.id, label: adapter.label };
    if (!adapter.isListingPage(location)) return { ok: false, error: "NOT_A_LISTING_PAGE", site: adapter.id, path: location.pathname };
    try {
      return { ok: true, ...adapter.extract(document, location) };
    } catch (e) {
      return { ok: false, error: "EXTRACT_FAILED", site: adapter.id, message: String(e && e.message || e) };
    }
  };
})();
