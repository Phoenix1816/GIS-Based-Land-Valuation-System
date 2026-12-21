/* LandScout — Sahibinden adaptörü (YER TUTUCU).
 * Bu sürümde uygulanmadı ve hiçbir sayfa üzerinde test edilmedi. Eklemek için BaseAdapter'dan türetip
 * extract() içinde Emlakjet adaptöründeki gibi etiket/değer eşlemesi yazın; ardından implemented=true yapın.
 */
(() => {
  const NS = globalThis.__LandScout;
  if (!NS || NS.sahibindenLoaded) return;
  NS.sahibindenLoaded = true;
  class SahibindenAdapter extends NS.BaseAdapter {
    constructor() { super(); this.id = "sahibinden"; this.label = "Sahibinden"; this.hosts = ["sahibinden.com"]; this.implemented = false; }
  }
  NS.register(new SahibindenAdapter());
})();
