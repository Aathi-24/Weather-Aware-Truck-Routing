import { AlertTriangle, Award, Clock, Flag, Route as RouteIcon, ShieldAlert } from "lucide-react";
import { formatEta, getRiskStyle, RISK_COLORS } from "../utils/riskStyles";

const BAR_ORDER = [
  ["low_miles", "Low"],
  ["moderate_miles", "Moderate"],
  ["high_miles", "High"],
  ["severe_miles", "Severe"],
  ["no_travel_miles", "No Travel"],
];

function RiskBar({ summary, total }) {
  return (
    <div className="risk-bar" role="img" aria-label="Miles by risk level">
      {BAR_ORDER.map(([key, level]) =>
        summary[key] > 0 ? (
          <span
            key={key}
            title={`${level}: ${summary[key]} mi`}
            style={{ width: `${(summary[key] / total) * 100}%`, backgroundColor: RISK_COLORS[level].hex }}
          />
        ) : null,
      )}
    </div>
  );
}

export default function RouteCards({ routes, selectedRouteId, onSelectRoute }) {
  if (!routes || routes.length === 0) return null;

  return (
    <div className="routes-list">
      <div className="section-header">
        <h3>Route Options ({routes.length})</h3>
        <span className="section-sub">Ranked by weather risk, then time</span>
      </div>

      {routes.map((route) => {
        const isSelected = route.id === selectedRouteId;
        const s = route.summary;
        const maxStyle = getRiskStyle(s.max_risk);
        const total = Math.max(1, s.low_miles + s.moderate_miles + s.high_miles + s.severe_miles + s.no_travel_miles);
        const select = () => onSelectRoute(route.id);

        return (
          <div
            key={route.id}
            role="button"
            tabIndex={0}
            aria-pressed={isSelected}
            className={`route-card ${isSelected ? "selected" : ""} ${route.is_recommended ? "recommended" : ""}`}
            onClick={select}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                select();
              }
            }}
          >
            <div className="route-card-top">
              <div className="route-badges">
                {route.is_recommended ? (
                  <span className="badge-recommended">
                    <Award size={13} /> Recommended
                  </span>
                ) : (
                  <span className="badge-rank">Option #{route.rank}</span>
                )}
              </div>
              <span
                className="risk-pill"
                style={{ backgroundColor: maxStyle.bg, color: maxStyle.text, borderColor: maxStyle.border }}
              >
                Worst: {s.max_risk}
              </span>
            </div>

            <div className="route-title">{route.name}</div>

            <div className="route-metrics">
              <span><Clock size={13} /> {route.duration_text}</span>
              <span><RouteIcon size={13} /> {route.distance_miles} mi</span>
              <span title="Distance-weighted average risk, 1 (Low) to 5 (No Travel)">Avg risk {s.avg_risk.toFixed(2)}</span>
            </div>
            <div className="route-arrival">
              <Flag size={12} /> Arrive {formatEta(route.arrival_iso)}
            </div>

            <RiskBar summary={s} total={total} />

            <div className="risk-miles-bar">
              {s.no_travel_miles > 0 && <span className="mile-tag no-travel">No Travel: {s.no_travel_miles} mi</span>}
              <span className={`mile-tag ${s.severe_miles > 0 ? "severe" : "zero"}`}>Severe: {s.severe_miles} mi</span>
              <span className={`mile-tag ${s.high_miles > 0 ? "high" : "zero"}`}>High: {s.high_miles} mi</span>
            </div>

            {s.load_rules_triggered?.length > 0 && (
              <div className="load-alert">
                <ShieldAlert size={13} />
                <span>{s.load_rules_triggered.join(" · ")}</span>
              </div>
            )}
            {s.no_travel_miles > 0 && (
              <div className="no-travel-alert">
                <AlertTriangle size={13} />
                <span>Contains No Travel segments</span>
              </div>
            )}

            <div className="route-reason">{route.recommendation_reason}</div>
          </div>
        );
      })}
    </div>
  );
}
