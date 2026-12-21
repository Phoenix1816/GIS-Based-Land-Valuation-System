/** Çevrimdışı SVG önizleme: GeoJSON (EPSG:4326) poligonunu, üçüncü taraf harita karosu yüklemeden çizer. */
const NS = "http://www.w3.org/2000/svg";

function rings(geom) {
  if (!geom) return [];
  if (geom.type === "Polygon") return geom.coordinates;
  if (geom.type === "MultiPolygon") return geom.coordinates.flat();
  return [];
}

export function renderMap(svg, geometry, point) {
  svg.replaceChildren();
  const rs = rings(geometry);
  const pts = rs.flat();
  if (point) pts.push([point.longitude, point.latitude]);
  if (!pts.length) { svg.setAttribute("hidden", ""); return; }
  svg.removeAttribute("hidden");
  const lons = pts.map((p) => p[0]), lats = pts.map((p) => p[1]);
  const minLon = Math.min(...lons), maxLon = Math.max(...lons), minLat = Math.min(...lats), maxLat = Math.max(...lats);
  const k = Math.cos(((minLat + maxLat) / 2) * Math.PI / 180);       // boylam derecesini enlem derecesine göre ölçekle
  const w = Math.max((maxLon - minLon) * k, 1e-9), h = Math.max(maxLat - minLat, 1e-9);
  const W = 300, H = 200, pad = 16;
  const s = Math.min((W - 2 * pad) / w, (H - 2 * pad) / h);
  const ox = (W - w * s) / 2, oy = (H - h * s) / 2;
  const X = (lon) => ox + (lon - minLon) * k * s, Y = (lat) => H - (oy + (lat - minLat) * s);
  const bg = document.createElementNS(NS, "rect");
  bg.setAttribute("width", W); bg.setAttribute("height", H); bg.setAttribute("class", "map-bg");
  svg.appendChild(bg);
  if (rs.length) {
    const path = document.createElementNS(NS, "path");
    path.setAttribute("d", rs.map((r) => "M" + r.map((p) => `${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join("L") + "Z").join(" "));
    path.setAttribute("class", "map-poly"); path.setAttribute("fill-rule", "evenodd");
    svg.appendChild(path);
  }
  if (point) {
    const c = document.createElementNS(NS, "circle");
    c.setAttribute("cx", X(point.longitude)); c.setAttribute("cy", Y(point.latitude)); c.setAttribute("r", 4);
    c.setAttribute("class", "map-pt");
    svg.appendChild(c);
  }
  const t = document.createElementNS(NS, "text");
  t.setAttribute("x", 6); t.setAttribute("y", H - 6); t.setAttribute("class", "map-cap");
  t.textContent = "Şematik önizleme (harita altlığı yok) · EPSG:4326";
  svg.appendChild(t);
}
