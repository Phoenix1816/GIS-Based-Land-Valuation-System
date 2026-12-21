/* LandScout — Hepsiemlak adaptörü (YER TUTUCU). Bkz. sahibinden.js notu. */
(() => {
  const NS = globalThis.__LandScout;
  if (!NS || NS.hepsiemlakLoaded) return;
  NS.hepsiemlakLoaded = true;
  class HepsiemlakAdapter extends NS.BaseAdapter {
    constructor() { super(); this.id = "hepsiemlak"; this.label = "Hepsiemlak"; this.hosts = ["hepsiemlak.com"]; this.implemented = false; }
  }
  NS.register(new HepsiemlakAdapter());
})();
