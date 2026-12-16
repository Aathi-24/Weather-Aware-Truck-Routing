import { AlertTriangle, Award, Clock, Route as RouteIcon, ShieldAlert } from "lucide-react";
import { getRiskStyle } from "../utils/riskStyles";

export default function RouteCards({ routes, selectedRouteId, onSelectRoute }) {
  if (!routes || routes.length === 0) return null;

  return (
    <div className="routes-list">
      <div className="section-header">
        <h3>Route Options ({routes.length})</h3>
        <span className="section-sub">Ranked by safety &amp; travel time</span>
      </div>

      {routes.map((route) => {
        const isSelected = route.id === selectedRouteId;
        const s = route.summary;
        const maxStyle = getRiskStyle(s.max_risk);

        return (
          <div
            key={route.id}
            className={`route-card ${isSelected ? "selected" : ""} ${
              route.is_recommended ? "recommended" : ""
            }`}
            onClick={() => onSelectRoute(route.id)}
          >
            <div className="route-card-top">
              <div className="route-badges">
                {route.is_recommended ? (
                  <span className="badge-recommended">
                    <Award size={13} /> #1 Recommended
                  </span>
                ) : (
                  <span className="badge-rank">Option #{route.rank}</span>
                )}
              </div>

              <span
                className="risk-pill"
                style={{
                  backgroundColor: maxStyle.bg,
                  color: maxStyle.text,
                  borderColor: maxStyle.border,
                }}
              >
                Max: {s.max_risk}
              </span>
            </div>

            <div className="route-title">{route.name}</div>

            <div className="route-metrics">
              <span>
                <Clock size={13} /> {route.duration_text}
              </span>
              <span>
                <RouteIcon size={13} /> {route.distance_miles} mi
              </span>
              <span>Avg Risk: {s.avg_risk.toFixed(2)}</span>
            </div>

            <div className="risk-miles-bar">
              {s.no_travel_miles > 0 && (
                <span className="mile-tag no-travel">No Travel: {s.no_travel_miles} mi</span>
              )}
              <span className={`mile-tag ${s.severe_miles > 0 ? "severe" : "zero"}`}>
                Severe: {s.severe_miles} mi
              </span>
              <span className={`mile-tag ${s.high_miles > 0 ? "high" : "zero"}`}>
                High: {s.high_miles} mi
              </span>
            </div>

            {s.load_rules_triggered && s.load_rules_triggered.length > 0 && (
              <div className="load-alert">
                <ShieldAlert size={13} />
                <span>{s.load_rules_triggered[0]}</span>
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
