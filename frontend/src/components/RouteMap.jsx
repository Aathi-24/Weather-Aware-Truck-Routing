import { useEffect, useRef, useState } from "react";
import { Flame, Pause, Play } from "lucide-react";
import L from "../utils/leafletSetup";
import { HeatLayer } from "leaflet.heat";
import { formatEta, getRiskStyle, RISK_COLORS } from "../utils/riskStyles";

const METRICS = [
  { id: "risk", label: "Risk" },
  { id: "wind", label: "Wind (mph)" },
  { id: "rain", label: "Rain (in/hr)" },
  { id: "snow", label: "Snow (in/hr)" },
];

export default function RouteMap({
  origin,
  destination,
  routes,
  selectedRouteId,
  onSelectRoute,
  heatmap,
  focusedCheckpoint,
}) {
  const mapContainerRef = useRef(null);
  const mapRef = useRef(null);
  const routesLayerRef = useRef(null);
  const checkpointsLayerRef = useRef(null);
  const markersLayerRef = useRef(null);
  const heatLayerRef = useRef(null);
  const cpMarkerMapRef = useRef({});

  const [forecastHour, setForecastHour] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [heatMetric, setHeatMetric] = useState("risk");
  const [prevHeatmap, setPrevHeatmap] = useState(heatmap);

  if (heatmap !== prevHeatmap) {
    setPrevHeatmap(heatmap);
    setForecastHour(0);
    setIsPlaying(false);
  }

  // Initialize Leaflet map once
  useEffect(() => {
    if (mapRef.current) return;

    const map = L.map(mapContainerRef.current, {
      center: [39.8283, -98.5795],
      zoom: 4,
      zoomControl: true,
    });

    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      maxZoom: 19,
    }).addTo(map);

    routesLayerRef.current = L.layerGroup().addTo(map);
    checkpointsLayerRef.current = L.layerGroup().addTo(map);
    markersLayerRef.current = L.layerGroup().addTo(map);

    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Play/pause 0-48h animation
  useEffect(() => {
    if (!isPlaying) return;
    const timer = setInterval(() => {
      setForecastHour((prev) => (prev >= 48 ? 0 : prev + 1));
    }, 450);
    return () => clearInterval(timer);
  }, [isPlaying]);

  // Render routes, origin/destination markers, and fit bounds
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    routesLayerRef.current.clearLayers();
    markersLayerRef.current.clearLayers();

    if (!routes || routes.length === 0) return;

    const allBounds = L.latLngBounds([]);

    // Draw unselected routes first, then selected route on top
    const ordered = [...routes].sort((a, b) =>
      a.id === selectedRouteId ? 1 : b.id === selectedRouteId ? -1 : 0
    );

    ordered.forEach((route) => {
      const isSelected = route.id === selectedRouteId;
      const poly = L.polyline(route.geometry, {
        color: isSelected ? "#2563eb" : "#64748b",
        weight: isSelected ? 6 : 4,
        opacity: isSelected ? 0.92 : 0.55,
        dashArray: isSelected ? null : "7, 7",
      });

      poly.on("click", () => onSelectRoute(route.id));
      poly.bindTooltip(
        `<strong>${route.name}</strong><br/>${route.duration_text} • ${route.distance_miles} mi`,
        { sticky: true }
      );
      poly.addTo(routesLayerRef.current);
      allBounds.extend(poly.getBounds());
    });

    if (origin) {
      const originIcon = L.divIcon({
        className: "custom-pin origin-pin",
        html: "<span>A</span>",
        iconSize: [28, 28],
        iconAnchor: [14, 14],
      });
      L.marker([origin.lat, origin.lon], { icon: originIcon })
        .bindPopup(`<strong>Origin</strong><br/>${origin.display_name}`)
        .addTo(markersLayerRef.current);
    }

    if (destination) {
      const destIcon = L.divIcon({
        className: "custom-pin dest-pin",
        html: "<span>B</span>",
        iconSize: [28, 28],
        iconAnchor: [14, 14],
      });
      L.marker([destination.lat, destination.lon], { icon: destIcon })
        .bindPopup(`<strong>Destination</strong><br/>${destination.display_name}`)
        .addTo(markersLayerRef.current);
    }

    if (allBounds.isValid()) {
      map.fitBounds(allBounds, { padding: [45, 45] });
    }
  }, [routes, selectedRouteId, origin, destination, onSelectRoute]);

  // Render checkpoints for selected route
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    checkpointsLayerRef.current.clearLayers();
    cpMarkerMapRef.current = {};

    const activeRoute = routes?.find((r) => r.id === selectedRouteId);
    if (!activeRoute || !activeRoute.checkpoints) return;

    activeRoute.checkpoints.forEach((cp) => {
      const riskLevel = cp.risk.overall_risk;
      const color = getRiskStyle(riskLevel).hex;
      const marker = L.circleMarker([cp.lat, cp.lon], {
        radius: riskLevel === "Severe" || riskLevel === "No Travel" ? 8 : 6,
        fillColor: color,
        color: "#ffffff",
        weight: 2,
        opacity: 1,
        fillOpacity: 0.95,
      });

      const wx = cp.weather;
      const ruleHtml = cp.risk.load_rule_applied
        ? `<div style="margin-top:6px;padding:4px 6px;background:#fef2f2;border:1px solid #fecaca;border-radius:4px;color:#991b1b;font-size:11px;"><strong>Load Rule:</strong> ${cp.risk.load_rule_applied}</div>`
        : "";

      marker.bindPopup(`
        <div style="min-width:200px;font-family:system-ui,sans-serif;font-size:12px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
            <strong>Mile ${cp.milepost}</strong>
            <span style="padding:2px 8px;border-radius:999px;background:${color};color:#fff;font-weight:600;font-size:11px;">
              ${riskLevel}
            </span>
          </div>
          <div style="color:#475569;margin-bottom:6px;">ETA: <strong>${formatEta(cp.eta_iso)}</strong></div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:4px;">
            <div>Wind: <strong>${wx.wind_mph} mph</strong></div>
            <div>Rain: <strong>${wx.rain_in_hr} in/hr</strong></div>
            <div>Snow: <strong>${wx.snow_in_hr} in/hr</strong></div>
            <div>Temp: <strong>${wx.temp_f !== null ? `${wx.temp_f}°F` : "—"}</strong></div>
          </div>
          ${ruleHtml}
        </div>
      `);

      marker.addTo(checkpointsLayerRef.current);
      cpMarkerMapRef.current[cp.index] = marker;
    });
  }, [routes, selectedRouteId]);

  // Focus checkpoint when clicked from table
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !focusedCheckpoint) return;
    map.setView([focusedCheckpoint.lat, focusedCheckpoint.lon], Math.max(map.getZoom(), 8), {
      animate: true,
    });
    const marker = cpMarkerMapRef.current[focusedCheckpoint.index];
    if (marker) {
      marker.openPopup();
    }
  }, [focusedCheckpoint]);

  // Render/update corridor weather heatmap for forecastHour (0..48)
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    if (!showHeatmap || !heatmap || !heatmap.points || heatmap.points.length === 0) {
      if (heatLayerRef.current) {
        map.removeLayer(heatLayerRef.current);
        heatLayerRef.current = null;
      }
      return;
    }

    const heatData = heatmap.points.map((pt) => {
      const h = pt.hours[forecastHour] || pt.hours[0];
      let intensity = 0.2;
      if (heatMetric === "risk") {
        // Scale 1..5 -> 0.18..1.0
        intensity = 0.18 + ((h.k - 1) / 4) * 0.82;
      } else if (heatMetric === "wind") {
        intensity = Math.max(0.12, Math.min(1.0, h.w / 55));
      } else if (heatMetric === "rain") {
        intensity = Math.max(0.08, Math.min(1.0, h.r / 0.8));
      } else if (heatMetric === "snow") {
        intensity = Math.max(0.08, Math.min(1.0, h.s / 2.5));
      }
      return [pt.lat, pt.lon, intensity];
    });

    if (heatLayerRef.current) {
      heatLayerRef.current.setLatLngs(heatData);
    } else {
      heatLayerRef.current = new HeatLayer(heatData, {
        radius: 36,
        blur: 26,
        maxZoom: 10,
        max: 1.0,
        gradient: {
          0.15: "#10b981",
          0.4: "#f59e0b",
          0.65: "#f97316",
          0.85: "#ef4444",
          1.0: "#7e22ce",
        },
      }).addTo(map);
    }
  }, [heatmap, forecastHour, showHeatmap, heatMetric]);

  const currentHourMeta = heatmap?.hours?.[forecastHour];

  return (
    <div className="map-wrapper">
      <div ref={mapContainerRef} className="leaflet-container-el" />

      {/* Risk Legend */}
      <div className="map-legend">
        {Object.entries(RISK_COLORS).map(([label, style]) => (
          <div key={label} className="legend-item">
            <span className="legend-dot" style={{ backgroundColor: style.hex }} />
            <span>{label}</span>
          </div>
        ))}
      </div>

      {/* 0-48 Hour Corridor Heatmap Slider */}
      {heatmap && heatmap.points && heatmap.points.length > 0 && (
        <div className="heatmap-controls">
          <div className="heatmap-header">
            <div className="heatmap-title">
              <button
                type="button"
                className={`heat-toggle ${showHeatmap ? "active" : ""}`}
                onClick={() => setShowHeatmap((v) => !v)}
              >
                <Flame size={14} />
                {showHeatmap ? "Heatmap On" : "Heatmap Off"}
              </button>

              <div className="metric-pills">
                {METRICS.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    className={`metric-pill ${heatMetric === m.id ? "active" : ""}`}
                    onClick={() => setHeatMetric(m.id)}
                  >
                    {m.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="forecast-time">
              <span className="hour-badge">T+{forecastHour}h</span>
              <span>{formatEta(currentHourMeta?.timestamp_iso)}</span>
            </div>
          </div>

          <div className="slider-row">
            <button
              type="button"
              className="play-btn"
              onClick={() => setIsPlaying((p) => !p)}
              title={isPlaying ? "Pause 48h forecast" : "Play 48h forecast"}
            >
              {isPlaying ? <Pause size={15} /> : <Play size={15} />}
            </button>
            <span className="slider-bound">0h</span>
            <input
              type="range"
              min="0"
              max="48"
              step="1"
              value={forecastHour}
              onChange={(e) => {
                setIsPlaying(false);
                setForecastHour(Number(e.target.value));
              }}
              className="forecast-slider"
            />
            <span className="slider-bound">48h</span>
          </div>
        </div>
      )}
    </div>
  );
}
