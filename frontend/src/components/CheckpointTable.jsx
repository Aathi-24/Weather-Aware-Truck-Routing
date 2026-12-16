import { useState } from "react";
import { ChevronDown, ChevronUp, ShieldAlert } from "lucide-react";
import { formatEta, getRiskStyle } from "../utils/riskStyles";

export default function CheckpointTable({ route, onFocusCheckpoint }) {
  const [expanded, setExpanded] = useState(false);

  if (!route || !route.checkpoints) return null;

  return (
    <div className={`checkpoint-drawer ${expanded ? "open" : ""}`}>
      <button
        type="button"
        className="drawer-toggle"
        onClick={() => setExpanded((prev) => !prev)}
      >
        <span>
          <strong>{route.name}</strong> — {route.checkpoints.length} Weather Checkpoints
        </span>
        <span className="drawer-toggle-right">
          {expanded ? "Hide Table" : "Inspect Checkpoints"}
          {expanded ? <ChevronDown size={16} /> : <ChevronUp size={16} />}
        </span>
      </button>

      {expanded && (
        <div className="table-scroll">
          <table className="cp-table">
            <thead>
              <tr>
                <th>Mile</th>
                <th>ETA</th>
                <th>Wind</th>
                <th>Rain</th>
                <th>Snow</th>
                <th>Temp</th>
                <th>Risk</th>
                <th>Load Rule</th>
              </tr>
            </thead>
            <tbody>
              {route.checkpoints.map((cp) => {
                const st = getRiskStyle(cp.risk.overall_risk);
                return (
                  <tr
                    key={cp.index}
                    onClick={() => onFocusCheckpoint(cp)}
                    className="cp-row"
                    title="Click to center map on this checkpoint"
                  >
                    <td>{cp.milepost} mi</td>
                    <td>{formatEta(cp.eta_iso)}</td>
                    <td>{cp.weather.wind_mph} mph</td>
                    <td>{cp.weather.rain_in_hr} in/hr</td>
                    <td>{cp.weather.snow_in_hr} in/hr</td>
                    <td>{cp.weather.temp_f !== null ? `${cp.weather.temp_f}°F` : "—"}</td>
                    <td>
                      <span
                        className="risk-pill sm"
                        style={{
                          backgroundColor: st.bg,
                          color: st.text,
                          borderColor: st.border,
                        }}
                      >
                        {cp.risk.overall_risk}
                      </span>
                    </td>
                    <td className="rule-cell">
                      {cp.risk.load_rule_applied ? (
                        <span className="rule-badge">
                          <ShieldAlert size={12} /> {cp.risk.load_rule_applied}
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
