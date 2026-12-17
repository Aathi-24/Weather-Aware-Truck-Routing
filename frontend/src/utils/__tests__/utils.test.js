import { describe, expect, it } from "vitest";
import { escapeHtml } from "../escape";
import { checkpointsToCsv } from "../exportCsv";
import { adviseDeparture, optionLevel } from "../departureAdvice";
import { levelColor, metricLevel } from "../riskStyles";

describe("escapeHtml", () => {
  it("neutralises markup from external data", () => {
    expect(escapeHtml('<img src=x onerror="a()">')).toBe("&lt;img src=x onerror=&quot;a()&quot;&gt;");
    expect(escapeHtml(null)).toBe("");
  });
});

describe("metricLevel", () => {
  it("matches the brief's thresholds", () => {
    expect(metricLevel("wind", 0)).toBe(1);
    expect(metricLevel("wind", 25)).toBe(2); // Moderate starts
    expect(metricLevel("wind", 35)).toBe(3); // High starts
    expect(metricLevel("wind", 45)).toBe(4); // Severe starts
    expect(metricLevel("wind", 55)).toBe(5); // No Travel
    expect(metricLevel("rain", 0.5)).toBe(4);
    expect(metricLevel("snow", 3.5)).toBe(5);
  });
  it("maps levels to colours", () => {
    expect(levelColor(1)).toEqual([16, 185, 129]);
    expect(levelColor(5)).toEqual([126, 34, 206]);
  });
});

describe("adviseDeparture", () => {
  const opt = (offset, nt, sev, high, avg) => ({ offset_hours: offset, no_travel_miles: nt, severe_miles: sev, high_miles: high, avg_risk: avg });
  it("suggests waiting only when risk really drops", () => {
    const a = adviseDeparture([opt(0, 0, 40, 10, 2), opt(2, 0, 40, 10, 2), opt(4, 0, 5, 10, 1.5)]);
    expect(a.improves).toBe(true);
    expect(a.best.offset_hours).toBe(4);
    const b = adviseDeparture([opt(0, 0, 0, 0, 1), opt(2, 0, 0, 0, 1)]);
    expect(b.improves).toBe(false);
  });
  it("classifies options", () => {
    expect(optionLevel(opt(0, 5, 0, 0, 1))).toBe("No Travel");
    expect(optionLevel(opt(0, 0, 0, 0, 1))).toBe("Low");
  });
});

describe("checkpointsToCsv", () => {
  it("quotes cells containing commas", () => {
    const cp = { milepost: 0, eta_iso: "x", lat: 1, lon: 2, weather: { wind_mph: 1, gust_mph: 2, rain_in_hr: 0, snow_in_hr: 0, temp_f: null }, risk: { overall_risk: "Low", load_rule_applied: "a, b" } };
    expect(checkpointsToCsv([cp]).split("\n")[1]).toContain('"a, b"');
  });
});
