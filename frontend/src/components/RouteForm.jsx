import { ArrowUpDown, Calendar, Loader2, MapPin, Navigation, Scale, X } from "lucide-react";
import { useLocationSuggestions } from "../hooks/useLocationSuggestions";

const PRESETS = [
  { label: "Chicago → Denver", origin: "Chicago, IL", destination: "Denver, CO" },
  { label: "Seattle → Salt Lake", origin: "Seattle, WA", destination: "Salt Lake City, UT" },
  { label: "Buffalo → Boston", origin: "Buffalo, NY", destination: "Boston, MA" },
];

const WEIGHT_PRESETS = [20000, 35000, 45000, 80000];
const INTERVALS = [10, 25, 50];
export const MAX_LOAD_LBS = 150000;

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
  loadingMessage,
  onSubmit,
  onCancel,
}) {
  const originSuggestions = useLocationSuggestions(origin);
  const destinationSuggestions = useLocationSuggestions(destination);

  const handleSwap = () => {
    setOrigin(destination);
    setDestination(origin);
  };

  const sameLocation = origin.trim() !== "" && origin.trim().toLowerCase() === destination.trim().toLowerCase();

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
            list="origin-options"
            onChange={(e) => setOrigin(e.target.value)}
            placeholder="Origin (city, address or lat,lon)"
            aria-label="Origin"
            autoComplete="off"
            maxLength={200}
            required
          />
          <datalist id="origin-options">
            {originSuggestions.map((s) => <option key={s} value={s} />)}
          </datalist>
        </div>
        <button type="button" className="swap-btn" onClick={handleSwap} title="Swap origin and destination" aria-label="Swap origin and destination">
          <ArrowUpDown size={14} />
        </button>
        <div className="input-row">
          <Navigation size={16} className="input-icon dest-icon" />
          <input
            type="text"
            value={destination}
            list="destination-options"
            onChange={(e) => setDestination(e.target.value)}
            placeholder="Destination (city, address or lat,lon)"
            aria-label="Destination"
            autoComplete="off"
            maxLength={200}
            required
          />
          <datalist id="destination-options">
            {destinationSuggestions.map((s) => <option key={s} value={s} />)}
          </datalist>
        </div>
      </div>
      {sameLocation && <div className="field-hint warn">Origin and destination are the same.</div>}

      <div className="form-grid-2">
        <label className="field-label">
          <span><Calendar size={13} /> Departure</span>
          <input type="datetime-local" value={departureTime} onChange={(e) => setDepartureTime(e.target.value)} required />
        </label>

        <label className="field-label">
          <span><Scale size={13} /> Load Weight (lbs)</span>
          <input
            type="number"
            inputMode="numeric"
            min="0"
            max={MAX_LOAD_LBS}
            step="500"
            value={loadWeight}
            onChange={(e) => setLoadWeight(e.target.value === "" ? "" : Number(e.target.value))}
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
        <div className="segmented-control" role="group" aria-label="Weather sample interval">
          {INTERVALS.map((val) => (
            <button
              key={val}
              type="button"
              className={`seg-btn ${intervalMiles === val ? "active" : ""}`}
              aria-pressed={intervalMiles === val}
              onClick={() => setIntervalMiles(val)}
            >
              {val} mi
            </button>
          ))}
        </div>
      </div>

      <div className="submit-row">
        <button type="submit" className="submit-btn" disabled={loading || sameLocation}>
          {loading ? (
            <>
              <Loader2 size={16} className="spin" />
              {loadingMessage}
            </>
          ) : (
            "Find Safest Route"
          )}
        </button>
        {loading && (
          <button type="button" className="cancel-btn" onClick={onCancel} aria-label="Cancel">
            <X size={16} />
          </button>
        )}
      </div>
    </form>
  );
}
