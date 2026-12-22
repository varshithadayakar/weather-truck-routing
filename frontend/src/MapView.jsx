import L from "leaflet";
import { useEffect, useRef } from "react";
import { COLORS, NAMES, time } from "./levels";

export default function MapView({ data, selected, onSelect, hour }) {
  const el = useRef(), map = useRef(), routes = useRef(), heat = useRef(), cells = useRef([]);

  useEffect(() => {
    const m = (map.current = L.map(el.current, { preferCanvas: true }).setView([39, -97], 4));
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19, referrerPolicy: "origin",
      attribution: "© OpenStreetMap contributors" }).addTo(m);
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
      color: i === selected ? "#167c79" : "#83939d", weight: i === selected ? 5.5 : 3.5 })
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
