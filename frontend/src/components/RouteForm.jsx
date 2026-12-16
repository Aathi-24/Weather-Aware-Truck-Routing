import { ArrowUpDown, Calendar, Loader2, MapPin, Navigation, Scale } from "lucide-react";

const PRESETS = [
  { label: "Chicago → Denver", origin: "Chicago, IL", destination: "Denver, CO" },
  { label: "Seattle → Salt Lake", origin: "Seattle, WA", destination: "Salt Lake City, UT" },
  { label: "Buffalo → Boston", origin: "Buffalo, NY", destination: "Boston, MA" },
];

const WEIGHT_PRESETS = [20000, 35000, 45000, 80000];
const INTERVALS = [10, 25, 50];

export default function RouteForm({
  origin,
  setOrigin,
  destination,
  setDestination,
  departureTime,
  setDepartureTime,
  loadWeight,
  setLoadWeight,
  intervalMiles,
  setIntervalMiles,
  loading,
  onSubmit,
}) {
  const handleSwap = () => {
    setOrigin(destination);
    setDestination(origin);
  };

  return (
    <form className="route-form" onSubmit={onSubmit}>
      <div className="presets-row">
        <span className="presets-label">Quick routes:</span>
        {PRESETS.map((p) => (
          <button
            key={p.label}
            type="button"
            className="preset-chip"
            onClick={() => {
              setOrigin(p.origin);
              setDestination(p.destination);
            }}
          >
            {p.label}
          </button>
        ))}
      </div>

      <div className="location-group">
        <div className="input-row">
          <MapPin size={16} className="input-icon origin-icon" />
          <input
            type="text"
            value={origin}
            onChange={(e) => setOrigin(e.target.value)}
            placeholder="Origin (e.g., Chicago, IL)"
            required
          />
        </div>
        <button
          type="button"
          className="swap-btn"
          onClick={handleSwap}
          title="Swap origin and destination"
        >
          <ArrowUpDown size={14} />
        </button>
        <div className="input-row">
          <Navigation size={16} className="input-icon dest-icon" />
          <input
            type="text"
            value={destination}
            onChange={(e) => setDestination(e.target.value)}
            placeholder="Destination (e.g., Denver, CO)"
            required
          />
        </div>
      </div>

      <div className="form-grid-2">
        <label className="field-label">
          <span>
            <Calendar size={13} /> Departure
          </span>
          <input
            type="datetime-local"
            value={departureTime}
            onChange={(e) => setDepartureTime(e.target.value)}
            required
          />
        </label>

        <label className="field-label">
          <span>
            <Scale size={13} /> Load Weight (lbs)
          </span>
          <input
            type="number"
            min="0"
            max="120000"
            step="500"
            value={loadWeight}
            onChange={(e) => setLoadWeight(Number(e.target.value))}
            required
          />
        </label>
      </div>

      <div className="weight-pills">
        {WEIGHT_PRESETS.map((w) => (
          <button
            key={w}
            type="button"
            className={`pill-btn ${Number(loadWeight) === w ? "active" : ""}`}
            onClick={() => setLoadWeight(w)}
          >
            {(w / 1000).toFixed(0)}k lb
          </button>
        ))}
      </div>

      <div className="interval-row">
        <span className="interval-label">Weather Sample Every:</span>
        <div className="segmented-control">
          {INTERVALS.map((val) => (
            <button
              key={val}
              type="button"
              className={`seg-btn ${intervalMiles === val ? "active" : ""}`}
              onClick={() => setIntervalMiles(val)}
            >
              {val} mi
            </button>
          ))}
        </div>
      </div>

      <button type="submit" className="submit-btn" disabled={loading}>
        {loading ? (
          <>
            <Loader2 size={16} className="spin" />
            Analyzing 3 Routes &amp; 48h Weather...
          </>
        ) : (
          "Find Safest Route"
        )}
      </button>
    </form>
  );
}
