/** Compare departure options using the brief's priority order (No Travel gate, Severe, High, avg risk). */
const riskKey = (o) => [o.no_travel_miles, o.severe_miles, o.high_miles, o.avg_risk];

function compareRisk(a, b) {
  const ka = riskKey(a);
  const kb = riskKey(b);
  for (let i = 0; i < ka.length; i += 1) {
    if (ka[i] !== kb[i]) return ka[i] < kb[i] ? -1 : 1;
  }
  return 0;
}

/**
 * `options` are ordered by departure offset. Returns the best (earliest among equals) option
 * and whether waiting actually reduces weather risk compared with leaving at offset 0.
 */
export function adviseDeparture(options) {
  if (!options?.length) return null;
  const baseline = options[0];
  let best = baseline;
  for (const o of options) if (compareRisk(o, best) < 0) best = o;
  return { best, baseline, improves: compareRisk(best, baseline) < 0 };
}

export function optionLevel(o) {
  if (o.no_travel_miles > 0) return "No Travel";
  if (o.severe_miles > 0) return "Severe";
  if (o.high_miles > 0) return "High";
  if (o.avg_risk >= 1.25) return "Moderate";
  return "Low";
}
