export const RISK_COLORS = {
  Low: {
    hex: "#10b981",
    bg: "rgba(16, 185, 129, 0.14)",
    border: "rgba(16, 185, 129, 0.45)",
    text: "#047857",
  },
  Moderate: {
    hex: "#f59e0b",
    bg: "rgba(245, 158, 11, 0.16)",
    border: "rgba(245, 158, 11, 0.5)",
    text: "#b45309",
  },
  High: {
    hex: "#f97316",
    bg: "rgba(249, 115, 22, 0.16)",
    border: "rgba(249, 115, 22, 0.5)",
    text: "#c2410c",
  },
  Severe: {
    hex: "#ef4444",
    bg: "rgba(239, 68, 68, 0.16)",
    border: "rgba(239, 68, 68, 0.5)",
    text: "#b91c1c",
  },
  "No Travel": {
    hex: "#7e22ce",
    bg: "rgba(126, 34, 206, 0.16)",
    border: "rgba(126, 34, 206, 0.55)",
    text: "#6b21a8",
  },
};

export function getRiskStyle(level) {
  return RISK_COLORS[level] || RISK_COLORS.Low;
}

export function formatEta(isoString) {
  if (!isoString) return "—";
  const d = new Date(isoString);
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function toLocalDateTimeInput(date = new Date()) {
  const pad = (n) => String(n).padStart(2, "0");
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  );
}
