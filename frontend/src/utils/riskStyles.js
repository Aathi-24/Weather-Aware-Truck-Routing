export const RISK_LEVELS = ["Low", "Moderate", "High", "Severe", "No Travel"];

export const RISK_COLORS = {
  Low: { hex: "#10b981", bg: "rgba(16, 185, 129, 0.14)", border: "rgba(16, 185, 129, 0.45)", text: "#047857" },
  Moderate: { hex: "#f59e0b", bg: "rgba(245, 158, 11, 0.16)", border: "rgba(245, 158, 11, 0.5)", text: "#b45309" },
  High: { hex: "#f97316", bg: "rgba(249, 115, 22, 0.16)", border: "rgba(249, 115, 22, 0.5)", text: "#c2410c" },
  Severe: { hex: "#ef4444", bg: "rgba(239, 68, 68, 0.16)", border: "rgba(239, 68, 68, 0.5)", text: "#b91c1c" },
  "No Travel": { hex: "#7e22ce", bg: "rgba(126, 34, 206, 0.16)", border: "rgba(126, 34, 206, 0.55)", text: "#6b21a8" },
};

export function getRiskStyle(level) {
  return RISK_COLORS[level] || RISK_COLORS.Low;
}

export function formatEta(isoString) {
  if (!isoString) return "—";
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

export function formatHourOffset(hours) {
  return hours === 0 ? "now" : `in ${hours}h`;
}

/** Value for <input type="datetime-local"> in the user's local time zone. */
export function toLocalDateTimeInput(date = new Date()) {
  const pad = (n) => String(n).padStart(2, "0");
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  );
}

// Thresholds (lower bound of Moderate, High, Severe, No Travel) used to colour the heatmap with
// exactly the same breakpoints as the risk table, so map colours match the legend.
export const METRIC_THRESHOLDS = {
  wind: [25, 35, 45, 55],
  rain: [0.1, 0.25, 0.5, 1.0],
  snow: [0.5, 1.0, 2.0, 3.0],
};

/** Continuous 1..5 level for a metric value (1 = Low ... 5 = No Travel). */
export function metricLevel(metric, value) {
  const t = METRIC_THRESHOLDS[metric];
  if (!t || !(value > 0)) return 1;
  if (value < t[0]) return 1 + value / t[0]; // Low blends up towards Moderate so the map stays continuous
  for (let i = 0; i < t.length - 1; i += 1) {
    if (value < t[i + 1]) return 2 + i + (value - t[i]) / (t[i + 1] - t[i]);
  }
  return 5;
}

function hexToRgb(hex) {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

const LEVEL_RGB = RISK_LEVELS.map((l) => hexToRgb(RISK_COLORS[l].hex));

/** [r, g, b] for a continuous level between 1 and 5. */
export function levelColor(level) {
  const x = Math.min(4, Math.max(0, level - 1));
  const i = Math.min(3, Math.floor(x));
  const f = x - i;
  const a = LEVEL_RGB[i];
  const b = LEVEL_RGB[i + 1];
  return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f];
}
