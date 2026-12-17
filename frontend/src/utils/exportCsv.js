const COLUMNS = [
  ["Mile", (cp) => cp.milepost],
  ["ETA (ISO)", (cp) => cp.eta_iso],
  ["Latitude", (cp) => cp.lat],
  ["Longitude", (cp) => cp.lon],
  ["Wind (mph)", (cp) => cp.weather.wind_mph],
  ["Gust (mph)", (cp) => cp.weather.gust_mph],
  ["Rain (in/hr)", (cp) => cp.weather.rain_in_hr],
  ["Snow (in/hr)", (cp) => cp.weather.snow_in_hr],
  ["Temp (F)", (cp) => cp.weather.temp_f],
  ["Risk", (cp) => cp.risk.overall_risk],
  ["Load rule", (cp) => cp.risk.load_rule_applied],
];

function cell(value) {
  const text = value === null || value === undefined ? "" : String(value);
  return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

export function checkpointsToCsv(checkpoints) {
  const rows = [COLUMNS.map(([h]) => h), ...checkpoints.map((cp) => COLUMNS.map(([, get]) => get(cp)))];
  return rows.map((r) => r.map(cell).join(",")).join("\n");
}

export function downloadCsv(filename, csv) {
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
