import React, { useEffect, useRef } from "react";
import L from "leaflet";
import { cellToBoundary } from "h3-js";

/** Carte Leaflet (fond OpenStreetMap). `layers` : [{type:"circles"|"hexes", data, ...}] redessinées à chaque changement. */
export default function Map({ center = [7.5, -5.5], zoom = 6, layers = [], height = 480, onPick }) {
  const el = useRef(null), map = useRef(null), group = useRef(null);
  useEffect(() => {
    map.current = L.map(el.current, { zoomControl: true, scrollWheelZoom: true, preferCanvas: true }).setView(center, zoom);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {   // fond OpenStreetMap (le fond CARTO exige désormais une clé d'API)
      attribution: "© OpenStreetMap", maxZoom: 18,
    }).addTo(map.current);
    group.current = L.layerGroup().addTo(map.current);
    return () => map.current.remove();
  }, []);
  useEffect(() => {
    const m = map.current, g = group.current;
    g.clearLayers();
    const pts = [];
    layers.forEach((ly) => {
      if (ly.type === "hexes") {
        ly.data.forEach((d) => {
          const ring = cellToBoundary(d.h3);
          L.polygon(ring, { color: "#fff", weight: 0.5, fillColor: ly.color(d), fillOpacity: 0.8 })
            .bindTooltip(ly.tip(d)).addTo(g);
          pts.push(ring[0]);
        });
      } else {
        ly.data.filter((d) => d.lat != null && d.lon != null).forEach((d) => {
          const c = L.circleMarker([d.lat, d.lon], {
            radius: ly.radius ? ly.radius(d) : 5, color: ly.stroke || "#fff", weight: 1,
            fillColor: ly.color(d), fillOpacity: 0.85,
          }).bindTooltip(ly.tip(d)).addTo(g);
          if (onPick) c.on("click", () => onPick(d));
          pts.push([d.lat, d.lon]);
        });
      }
    });
    if (pts.length) m.fitBounds(L.latLngBounds(pts).pad(0.12), { maxZoom: 13, animate: false });
    setTimeout(() => m.invalidateSize(), 50);
  }, [layers]);
  return <div ref={el} className="map" style={{ height }} />;
}
