import { useEffect, useMemo, useRef, useState } from "react";
import { Flame, Pause, Play } from "lucide-react";
import L from "../utils/leafletSetup";
import { ValueHeatLayer } from "../utils/ValueHeatLayer";
import { escapeHtml } from "../utils/escape";
import { formatEta, getRiskStyle, metricLevel, RISK_COLORS } from "../utils/riskStyles";

const METRICS = [
  { id: "risk", label: "Risk", unit: "" },
  { id: "wind", label: "Wind", unit: "mph", frame: 0 },
  { id: "rain", label: "Rain", unit: "in/hr", frame: 1 },
  { id: "snow", label: "Snow", unit: "in/hr", frame: 2 },
];
const RISK_FRAME = 3;
const PLAY_INTERVAL_MS = 450;

function checkpointPopup(cp, routeName) {
  const wx = cp.weather;
  const level = cp.risk.overall_risk;
  const color = getRiskStyle(level).hex;
  const rule = cp.risk.load_rule_applied
    ? `<div class="popup-rule"><strong>Load rule:</strong> ${escapeHtml(cp.risk.load_rule_applied)}</div>`
    : "";
  const note = cp.forecast_extrapolated
    ? `<div class="popup-note">Beyond forecast window - last available hour used.</div>`
    : "";
  return `
    <div class="popup">
      <div class="popup-top">
        <strong>Mile ${escapeHtml(cp.milepost)}</strong>
        <span class="popup-pill" style="background:${color}">${escapeHtml(level)}</span>
      </div>
      <div class="popup-route">${escapeHtml(routeName)}</div>
      <div class="popup-eta">ETA <strong>${escapeHtml(formatEta(cp.eta_iso))}</strong></div>
      <div class="popup-grid">
        <div>Wind <strong>${escapeHtml(wx.wind_mph)} mph</strong></div>
        <div>Gusts <strong>${escapeHtml(wx.gust_mph)} mph</strong></div>
        <div>Rain <strong>${escapeHtml(wx.rain_in_hr)} in/hr</strong></div>
        <div>Snow <strong>${escapeHtml(wx.snow_in_hr)} in/hr</strong></div>
        <div>Temp <strong>${wx.temp_f !== null ? `${escapeHtml(wx.temp_f)}°F` : "—"}</strong></div>
      </div>
      ${rule}${note}
    </div>`;
}

export default function RouteMap({
  origin,
  destination,
  routes,
  selectedRouteId,
  onSelectRoute,
  heatmap,
  focusedCheckpoint,
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const routeLayerRef = useRef(null);
  const checkpointLayerRef = useRef(null);
  const markerLayerRef = useRef(null);
  const heatLayerRef = useRef(null);
  const cpMarkersRef = useRef(new Map());
  const onSelectRef = useRef(onSelectRoute);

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

  useEffect(() => {
    onSelectRef.current = onSelectRoute;
  }, [onSelectRoute]);

  const selectedRoute = useMemo(
    () => routes?.find((r) => r.id === selectedRouteId) ?? null,
    [routes, selectedRouteId],
  );

  // ---- map lifecycle (once) ------------------------------------------------
  useEffect(() => {
    const map = L.map(containerRef.current, { center: [39.8283, -98.5795], zoom: 4, preferCanvas: true });
    L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}", {
      attribution: "Tiles &copy; Esri &mdash; Source: Esri, HERE, Garmin, USGS, Intermap, INCREMENT P, NRCan, Esri Japan, METI, Esri China (Hong Kong), Esri Korea, Esri (Thailand), NGCC, (c) OpenStreetMap contributors, and the GIS User Community",
      maxZoom: 18,
    }).addTo(map);

    routeLayerRef.current = L.layerGroup().addTo(map);
    checkpointLayerRef.current = L.layerGroup().addTo(map);
    markerLayerRef.current = L.layerGroup().addTo(map);
    heatLayerRef.current = new ValueHeatLayer();
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // ---- new trip: reset slider (derived-state pattern, no effect needed) -------
  const [seenHeatmap, setSeenHeatmap] = useState(heatmap);
  if (heatmap !== seenHeatmap) {
    setSeenHeatmap(heatmap);
    setForecastHour(0);
    setIsPlaying(false);
  }

  // ---- fit the map when a new trip arrives (not on every route click) ----------
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !routes?.length) return;
    const bounds = L.latLngBounds([]);
    routes.forEach((r) => r.geometry.forEach((p) => bounds.extend(p)));
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [50, 50] });
  }, [routes]);

  // ---- play / pause ----------------------------------------------------------
  const hourCount = heatmap?.hour_count ?? 49;
  useEffect(() => {
    if (!isPlaying) return undefined;
    const timer = setInterval(() => setForecastHour((h) => (h + 1 >= hourCount ? 0 : h + 1)), PLAY_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [isPlaying, hourCount]);

  // ---- routes (risk-coloured for the selected one) + A/B pins -----------------
  useEffect(() => {
    const layer = routeLayerRef.current;
    const pins = markerLayerRef.current;
    layer.clearLayers();
    pins.clearLayers();
    if (!routes?.length) return;

    const addInteractions = (poly, route) => {
      poly.on("click", () => onSelectRef.current(route.id));
      poly.bindTooltip(
        `<strong>${escapeHtml(route.name)}</strong><br/>${escapeHtml(route.duration_text)} • ${escapeHtml(route.distance_miles)} mi`,
        { sticky: true },
      );
    };

    // Unselected first (muted, dashed), selected on top.
    routes
      .filter((r) => r.id !== selectedRouteId)
      .forEach((route) => {
        const poly = L.polyline(route.geometry, { color: "#64748b", weight: 4, opacity: 0.6, dashArray: "7 7" });
        addInteractions(poly, route);
        poly.addTo(layer);
      });

    if (selectedRoute) {
      // White casing + coloured segments so the risk of each stretch reads at a glance.
      L.polyline(selectedRoute.geometry, { color: "#ffffff", weight: 10, opacity: 0.95, interactive: false }).addTo(layer);
      const segments = selectedRoute.segments?.length
        ? selectedRoute.segments
        : [{ risk: "Low", coords: selectedRoute.geometry }];
      segments.forEach((seg) => {
        const poly = L.polyline(seg.coords, {
          color: getRiskStyle(seg.risk).hex,
          weight: 6,
          opacity: 0.95,
          lineCap: "butt",
        });
        addInteractions(poly, selectedRoute);
        poly.addTo(layer);
      });
    }

    const pin = (cls, label, point, title) =>
      L.marker([point.lat, point.lon], {
        icon: L.divIcon({ className: `custom-pin ${cls}`, html: `<span>${label}</span>`, iconSize: [28, 28], iconAnchor: [14, 14] }),
        keyboard: false,
      })
        .bindPopup(`<strong>${title}</strong><br/>${escapeHtml(point.display_name)}`)
        .addTo(pins);
    if (origin) pin("origin-pin", "A", origin, "Origin");
    if (destination) pin("dest-pin", "B", destination, "Destination");
  }, [routes, selectedRoute, selectedRouteId, origin, destination]);

  // ---- checkpoints: full markers on the selected route, small dots on the others
  useEffect(() => {
    const layer = checkpointLayerRef.current;
    layer.clearLayers();
    cpMarkersRef.current = new Map();
    if (!routes?.length) return;

    routes.forEach((route) => {
      const active = route.id === selectedRouteId;
      route.checkpoints?.forEach((cp) => {
        const level = cp.risk.overall_risk;
        const severe = level === "Severe" || level === "No Travel";
        const marker = L.circleMarker([cp.lat, cp.lon], {
          radius: active ? (severe ? 8 : 6) : 3,
          fillColor: getRiskStyle(level).hex,
          color: "#ffffff",
          weight: active ? 2 : 1,
          fillOpacity: active ? 0.95 : 0.7,
        });
        marker.bindPopup(checkpointPopup(cp, route.name));
        marker.addTo(layer);
        if (active) cpMarkersRef.current.set(cp.index, marker);
      });
    });
  }, [routes, selectedRouteId]);

  // ---- focus a checkpoint chosen from the table ------------------------------
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !focusedCheckpoint) return;
    map.setView([focusedCheckpoint.lat, focusedCheckpoint.lon], Math.max(map.getZoom(), 8), { animate: true });
    cpMarkersRef.current.get(focusedCheckpoint.index)?.openPopup();
  }, [focusedCheckpoint]);

  // ---- heatmap: attach / detach, points, then per-hour levels -----------------
  useEffect(() => {
    const map = mapRef.current;
    const layer = heatLayerRef.current;
    if (!map || !layer) return;
    const wanted = showHeatmap && heatmap?.points?.length > 0;
    if (wanted && !map.hasLayer(layer)) layer.addTo(map);
    if (!wanted && map.hasLayer(layer)) map.removeLayer(layer);
    if (wanted) layer.setPoints(heatmap.points);
  }, [heatmap, showHeatmap]);

  useEffect(() => {
    const layer = heatLayerRef.current;
    const map = mapRef.current;
    if (!layer || !map?.hasLayer(layer) || !heatmap?.points) return;
    const metric = METRICS.find((m) => m.id === heatMetric);
    const levels = heatmap.points.map((pt) => {
      const frame = pt.frames[Math.min(forecastHour, pt.frames.length - 1)];
      return heatMetric === "risk" ? frame[RISK_FRAME] : metricLevel(heatMetric, frame[metric.frame]);
    });
    layer.setLevels(levels);
  }, [heatmap, forecastHour, heatMetric, showHeatmap]);

  // ---- slider presentation ---------------------------------------------------
  const hourDate = heatmap ? new Date(new Date(heatmap.start_iso).getTime() + forecastHour * 3_600_000) : null;
  const tripPct = selectedRoute ? Math.min(100, (selectedRoute.duration_seconds / 3600 / (hourCount - 1)) * 100) : 0;

  return (
    <div className="map-wrapper">
      <div ref={containerRef} className="leaflet-container-el" aria-label="Route map" />

      <div className="map-legend" aria-label="Risk legend">
        {Object.entries(RISK_COLORS).map(([label, style]) => (
          <div key={label} className="legend-item">
            <span className="legend-dot" style={{ backgroundColor: style.hex }} />
            <span>{label}</span>
          </div>
        ))}
      </div>

      {heatmap?.points?.length > 0 && (
        <div className="heatmap-controls">
          <div className="heatmap-header">
            <div className="heatmap-title">
              <button
                type="button"
                className={`heat-toggle ${showHeatmap ? "active" : ""}`}
                aria-pressed={showHeatmap}
                onClick={() => setShowHeatmap((v) => !v)}
              >
                <Flame size={14} />
                {showHeatmap ? "Heatmap On" : "Heatmap Off"}
              </button>
              <div className="metric-pills" role="group" aria-label="Heatmap metric">
                {METRICS.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    className={`metric-pill ${heatMetric === m.id ? "active" : ""}`}
                    aria-pressed={heatMetric === m.id}
                    onClick={() => setHeatMetric(m.id)}
                  >
                    {m.label}
                  </button>
                ))}
              </div>
            </div>
            <div className="forecast-time">
              <span className="hour-badge">T+{forecastHour}h</span>
              <span>{hourDate ? formatEta(hourDate.toISOString()) : ""}</span>
            </div>
          </div>

          <div className="slider-row">
            <button
              type="button"
              className="play-btn"
              onClick={() => setIsPlaying((p) => !p)}
              aria-label={isPlaying ? "Pause forecast animation" : "Play forecast animation"}
            >
              {isPlaying ? <Pause size={15} /> : <Play size={15} />}
            </button>
            <span className="slider-bound">0h</span>
            <input
              type="range"
              min="0"
              max={hourCount - 1}
              step="1"
              value={forecastHour}
              aria-label="Forecast hour"
              style={{ "--trip-pct": `${tripPct}%` }}
              onChange={(e) => {
                setIsPlaying(false);
                setForecastHour(Number(e.target.value));
              }}
              className="forecast-slider"
            />
            <span className="slider-bound">{hourCount - 1}h</span>
          </div>
          <div className="slider-hint">
            {selectedRoute ? "Highlighted track = hours you'd be on the road. " : ""}
            T+0 is your departure; colours use the same thresholds as the risk table.
          </div>
        </div>
      )}
    </div>
  );
}
