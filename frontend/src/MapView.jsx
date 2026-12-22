import L from "leaflet";
import { useEffect, useRef } from "react";
import { COLORS, NAMES, time } from "./levels";

export default function MapView({ data, selected, onSelect, hour }) {
  const el = useRef(), map = useRef(), routes = useRef(), heat = useRef(), cells = useRef([]);

  useEffect(() => {
    const m = (map.current = L.map(el.current, { preferCanvas: true }).setView([39, -97], 4));
    L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
      maxNativeZoom: 16, maxZoom: 18,
      attribution: "Tiles © Esri, HERE, Garmin, OpenStreetMap contributors" }).addTo(m);
    m.createPane("heat").style.zIndex = 350;
    heat.current = L.layerGroup().addTo(m);
    routes.current = L.layerGroup().addTo(m);
    return () => m.remove();
  }, []);

  // Heat circles are created once per trip; the slider only restyles them.
  useEffect(() => {
    heat.current.clearLayers();
    const renderer = L.canvas({ pane: "heat" });
    cells.current = (data?.heat ?? []).map((c) =>
      L.circle([c.lat, c.lon], { renderer, radius: 22000, stroke: false, interactive: false })
        .addTo(heat.current));
    if (data) map.current.fitBounds(data.routes.flatMap((r) => r.line), { padding: [30, 30] });
  }, [data]);

  useEffect(() => {
    cells.current.forEach((circle, i) => {
      const level = data.heat[i].levels[hour];
      circle.setStyle({ fillColor: COLORS[level], fillOpacity: level ? 0.75 : 0.3 });
    });
  }, [data, hour]);

  useEffect(() => {
    routes.current.clearLayers();
    if (!data) return;
    const order = data.routes.map((_, i) => i).sort((a) => (a === selected ? 1 : -1));
    order.forEach((i) => L.polyline(data.routes[i].line, {
      color: i === selected ? "#10243e" : "#6b7785", weight: i === selected ? 6 : 4 })
      .bindTooltip(`Route ${i + 1}`, { sticky: true })
      .on("click", () => onSelect(i)).addTo(routes.current));
    data.routes.forEach((r, i) => r.checkpoints.forEach((c) =>
      L.circleMarker([c.lat, c.lon], { radius: i === selected ? 7 : 3, color: "#fff",
        weight: 1, fillColor: COLORS[c.level], fillOpacity: 1 })
        .bindPopup(`<b>Route ${i + 1}, mile ${c.mile}: ${NAMES[c.level]}</b><br>
          ETA ${time(c.eta)}<br>Wind ${c.wind} mph<br>Rain ${c.rain} in/hr<br>Snow ${c.snow} in/hr`)
        .addTo(routes.current)));
  }, [data, selected, onSelect]);

  return <div ref={el} className="map" />;
}
