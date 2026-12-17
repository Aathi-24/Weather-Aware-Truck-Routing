import { Clock3 } from "lucide-react";
import { adviseDeparture, optionLevel } from "../utils/departureAdvice";
import { formatEta, formatHourOffset, getRiskStyle } from "../utils/riskStyles";

/** Shows how the best route's weather risk changes if the driver leaves later (next 24 h). */
export default function DepartureAdvisor({ options, routes, onPickDeparture, disabled }) {
  const advice = adviseDeparture(options);
  if (!advice) return null;
  const { best, baseline, improves } = advice;
  const routeName = (id) => routes?.find((r) => r.id === id)?.name ?? "the best route";
  const maxAvg = Math.max(...options.map((o) => o.avg_risk), 2);

  return (
    <section className="advisor" aria-label="Departure time advice">
      <div className="section-header">
        <h3><Clock3 size={14} /> Departure window</h3>
        <span className="section-sub">Next 24 h, best route each time</span>
      </div>

      <p className="advisor-text">
        {improves ? (
          <>
            Leaving <strong>{formatHourOffset(best.offset_hours)}</strong> ({formatEta(best.departure_iso)}) cuts exposure
            from {baseline.severe_miles + baseline.no_travel_miles} to {best.severe_miles + best.no_travel_miles} Severe-or-worse
            miles on {routeName(best.best_route_id)}.
          </>
        ) : (
          <>Leaving now is as good as any slot in the next 24 hours.</>
        )}
      </p>

      <div className="advisor-bars" role="list">
        {options.map((o) => {
          const level = optionLevel(o);
          return (
            <button
              key={o.offset_hours}
              type="button"
              role="listitem"
              disabled={disabled}
              className={`advisor-bar ${o === best ? "best" : ""}`}
              title={`Depart ${formatEta(o.departure_iso)} - ${level}: ${o.severe_miles} Severe mi, ${o.high_miles} High mi. Click to re-plan from then.`}
              onClick={() => onPickDeparture(o.departure_iso)}
            >
              <span
                className="advisor-fill"
                style={{ height: `${Math.max(14, (o.avg_risk / maxAvg) * 100)}%`, backgroundColor: getRiskStyle(level).hex }}
              />
              <span className="advisor-label">{o.offset_hours === 0 ? "Now" : `+${o.offset_hours}h`}</span>
            </button>
          );
        })}
      </div>
    </section>
  );
}
