import L from "./leafletSetup";
import { levelColor } from "./riskStyles";

const CELL = 4; // canvas cell size in CSS px; the browser smooths the upscale
const PAD = 0.25; // extra canvas around the viewport so small pans never reveal an edge
const METERS_PER_MILE = 1609.344;

/**
 * A weather "value" heatmap for a corridor.
 *
 * leaflet.heat draws point *density*: with overlapping points a calm, low-risk corridor
 * still saturates to red. Here every point carries a risk level (1..5) and each pixel shows
 * the Gaussian-weighted *average* level of nearby points, so colour means severity and
 * opacity means "we have data here". Redrawing on a slider tick touches only a few thousand
 * grid cells, so scrubbing 0-48 h stays smooth.
 */
export const ValueHeatLayer = L.Layer.extend({
  options: { radiusMiles: 22, opacity: 0.72, pane: "valueHeatPane" },

  initialize(options) {
    L.setOptions(this, options);
    this._latlngs = [];
    this._levels = [];
    this._frame = null;
  },

  onAdd(map) {
    this._map = map;
    if (!map.getPane(this.options.pane)) {
      map.createPane(this.options.pane).style.zIndex = 350; // above tiles, below routes/markers
    }
    this._canvas = L.DomUtil.create("canvas", "value-heat-canvas");
    this._canvas.style.pointerEvents = "none";
    this._canvas.style.transition = "opacity 120ms";
    map.getPane(this.options.pane).appendChild(this._canvas);
    map.on("moveend resize", this._reset, this);
    map.on("zoomstart", this._hide, this);
    this._reset();
  },

  onRemove(map) {
    map.off("moveend resize", this._reset, this);
    map.off("zoomstart", this._hide, this);
    if (this._frame) cancelAnimationFrame(this._frame);
    this._canvas.remove();
    this._canvas = null;
  },

  /** points: [{lat, lon}] */
  setPoints(points) {
    this._latlngs = points.map((p) => L.latLng(p.lat, p.lon));
    this._levels = new Array(points.length).fill(1);
    if (this._map) this._reset();
    return this;
  },

  /** levels: continuous 1..5 per point, same order as setPoints. Coalesced to one draw per frame. */
  setLevels(levels) {
    this._levels = levels;
    if (!this._map || this._frame) return this;
    this._frame = requestAnimationFrame(() => {
      this._frame = null;
      if (this._canvas) this._draw();
    });
    return this;
  },

  _hide() {
    if (this._canvas) this._canvas.style.opacity = 0;
  },

  _reset() {
    const map = this._map;
    const size = map.getSize();
    const padX = Math.round(size.x * PAD);
    const padY = Math.round(size.y * PAD);
    const w = size.x + padX * 2;
    const h = size.y + padY * 2;

    this._gw = Math.ceil(w / CELL);
    this._gh = Math.ceil(h / CELL);
    const c = this._canvas;
    c.width = this._gw;
    c.height = this._gh;
    c.style.width = `${w}px`;
    c.style.height = `${h}px`;
    L.DomUtil.setPosition(c, map.containerPointToLayerPoint([-padX, -padY]));

    // Project once per view change; slider ticks only change the levels.
    this._grid = this._latlngs.map((ll) => {
      const p = map.latLngToContainerPoint(ll);
      return { x: (p.x + padX) / CELL, y: (p.y + padY) / CELL };
    });
    const lat = this._latlngs.length ? this._latlngs[0].lat : 40;
    const metersPerPx = (40075016.686 * Math.cos((lat * Math.PI) / 180)) / (256 * 2 ** map.getZoom());
    const radiusPx = Math.min(260, Math.max(12, (this.options.radiusMiles * METERS_PER_MILE) / metersPerPx));
    this._sigma = radiusPx / CELL / 2;

    c.style.opacity = 1;
    this._draw();
  },

  _draw() {
    const { _gw: gw, _gh: gh, _sigma: sigma } = this;
    const ctx = this._canvas.getContext("2d");
    const sumW = new Float32Array(gw * gh);
    const sumWV = new Float32Array(gw * gh);
    const cutoff = Math.ceil(sigma * 2.4);
    const cutoff2 = cutoff * cutoff;
    const inv2s2 = 1 / (2 * sigma * sigma);

    this._grid.forEach((p, i) => {
      const level = this._levels[i] ?? 1;
      const x0 = Math.max(0, Math.floor(p.x) - cutoff);
      const x1 = Math.min(gw - 1, Math.floor(p.x) + cutoff);
      const y0 = Math.max(0, Math.floor(p.y) - cutoff);
      const y1 = Math.min(gh - 1, Math.floor(p.y) + cutoff);
      for (let y = y0; y <= y1; y += 1) {
        const dy = y - p.y;
        for (let x = x0; x <= x1; x += 1) {
          const dx = x - p.x;
          const d2 = dx * dx + dy * dy;
          if (d2 > cutoff2) continue;
          const w = Math.exp(-d2 * inv2s2);
          const idx = y * gw + x;
          sumW[idx] += w;
          sumWV[idx] += w * level;
        }
      }
    });

    const img = ctx.createImageData(gw, gh);
    const data = img.data;
    const maxAlpha = this.options.opacity * 255;
    for (let i = 0; i < sumW.length; i += 1) {
      const sw = sumW[i];
      if (sw < 0.04) continue;
      const level = sumWV[i] / sw;
      const [r, g, b] = levelColor(level);
      const strength = 0.5 + 0.5 * ((level - 1) / 4); // calm weather stays subtle
      const o = i * 4;
      data[o] = r;
      data[o + 1] = g;
      data[o + 2] = b;
      data[o + 3] = Math.min(1, sw * 1.3) * strength * maxAlpha;
    }
    ctx.putImageData(img, 0, 0);
  },
});
