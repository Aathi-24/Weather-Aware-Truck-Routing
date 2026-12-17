import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, Info, Truck, X } from "lucide-react";
import CheckpointTable from "./components/CheckpointTable";
import DepartureAdvisor from "./components/DepartureAdvisor";
import RouteCards from "./components/RouteCards";
import RouteForm, { MAX_LOAD_LBS } from "./components/RouteForm";
import RouteMap from "./components/RouteMap";
import { planRoute } from "./utils/api";
import { toLocalDateTimeInput } from "./utils/riskStyles";
import "./App.css";

const STORAGE_KEY = "rigweather:form:v1";
const LOADING_STEPS = [
  "Finding 3 routes…",
  "Sampling weather at each ETA…",
  "Scoring risk & ranking…",
  "Building 48h heatmap…",
];

function loadSaved() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY)) ?? {};
  } catch {
    return {};
  }
}

export default function App() {
  const [saved] = useState(loadSaved);
  const [origin, setOrigin] = useState(saved.origin ?? "Chicago, IL");
  const [destination, setDestination] = useState(saved.destination ?? "Denver, CO");
  const [departureTime, setDepartureTime] = useState(() => toLocalDateTimeInput());
  const [loadWeight, setLoadWeight] = useState(saved.loadWeight ?? 42000);
  const [intervalMiles, setIntervalMiles] = useState(saved.intervalMiles ?? 25);

  const [loading, setLoading] = useState(false);
  const [stepIndex, setStepIndex] = useState(0);
  const [error, setError] = useState("");
  const [tripData, setTripData] = useState(null);
  const [selectedRouteId, setSelectedRouteId] = useState(null);
  const [focusedCheckpoint, setFocusedCheckpoint] = useState(null);
  const [showRulesModal, setShowRulesModal] = useState(false);
  const abortRef = useRef(null);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({ origin, destination, loadWeight, intervalMiles }));
    } catch {
      /* storage unavailable (private mode): the form simply won't be remembered */
    }
  }, [origin, destination, loadWeight, intervalMiles]);

  useEffect(() => {
    if (!loading) return undefined;
    const timer = setInterval(() => setStepIndex((i) => Math.min(i + 1, LOADING_STEPS.length - 1)), 2500);
    return () => clearInterval(timer);
  }, [loading]);

  useEffect(() => {
    if (!showRulesModal) return undefined;
    const onKey = (e) => e.key === "Escape" && setShowRulesModal(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [showRulesModal]);

  const runPlan = useCallback(
    async (departureOverride) => {
      const weight = Number(loadWeight);
      if (!Number.isFinite(weight) || weight < 0 || weight > MAX_LOAD_LBS) {
        setError(`Load weight must be between 0 and ${MAX_LOAD_LBS.toLocaleString()} lb.`);
        return;
      }
      const departure = departureOverride ? new Date(departureOverride) : new Date(departureTime);
      if (Number.isNaN(departure.getTime())) {
        setError("Please choose a valid departure date and time.");
        return;
      }

      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      setLoading(true);
      setStepIndex(0);
      setError("");
      setFocusedCheckpoint(null);

      try {
        const data = await planRoute(
          {
            origin: origin.trim(),
            destination: destination.trim(),
            departure_time: departure.toISOString(),
            load_weight: weight,
            sample_interval_miles: Number(intervalMiles),
          },
          controller.signal,
        );
        if (controller.signal.aborted) return;
        setTripData(data);
        const recommended = data.routes?.find((r) => r.is_recommended) ?? data.routes?.[0];
        setSelectedRouteId(recommended?.id ?? null);
        if (departureOverride) setDepartureTime(toLocalDateTimeInput(departure));
      } catch (err) {
        if (controller.signal.aborted) return; // cancelled or superseded by a newer request
        setError(err.message || "Network error contacting routing server.");
      } finally {
        if (abortRef.current === controller) {
          setLoading(false);
          abortRef.current = null;
        }
      }
    },
    [origin, destination, departureTime, loadWeight, intervalMiles],
  );

  const handleSubmit = (e) => {
    e.preventDefault();
    runPlan();
  };

  const handleCancel = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setLoading(false);
  };

  const handleSelectRoute = useCallback((routeId) => {
    setSelectedRouteId(routeId);
    setFocusedCheckpoint(null);
  }, []);

  const selectedRoute = tripData?.routes?.find((r) => r.id === selectedRouteId) ?? null;

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="brand">
          <div className="brand-icon">
            <Truck size={20} />
          </div>
          <div>
            <h1>RigWeather</h1>
            <p>Weather- &amp; Load-Aware Truck Route Planner</p>
          </div>
        </div>

        <button type="button" className="rules-btn" onClick={() => setShowRulesModal(true)}>
          <Info size={15} /> Risk &amp; Load Rules
        </button>
      </header>

      <div className="main-layout">
        <aside className="sidebar">
          <RouteForm
            origin={origin}
            setOrigin={setOrigin}
            destination={destination}
            setDestination={setDestination}
            departureTime={departureTime}
            setDepartureTime={setDepartureTime}
            loadWeight={loadWeight}
            setLoadWeight={setLoadWeight}
            intervalMiles={intervalMiles}
            setIntervalMiles={setIntervalMiles}
            loading={loading}
            loadingMessage={LOADING_STEPS[stepIndex]}
            onSubmit={handleSubmit}
            onCancel={handleCancel}
          />

          {error && (
            <div className="error-banner" role="alert">
              <span>{error}</span>
              <button type="button" onClick={() => setError("")} aria-label="Dismiss error">
                <X size={14} />
              </button>
            </div>
          )}

          {tripData?.warnings?.map((w) => (
            <div key={w} className="warning-banner" role="status">
              <AlertTriangle size={14} /> <span>{w}</span>
            </div>
          ))}

          {tripData ? (
            <>
              <RouteCards routes={tripData.routes} selectedRouteId={selectedRouteId} onSelectRoute={handleSelectRoute} />
              <DepartureAdvisor
                options={tripData.departure_options}
                routes={tripData.routes}
                disabled={loading}
                onPickDeparture={runPlan}
              />
            </>
          ) : (
            <div className="empty-state">
              Enter your origin, destination, departure time, and load weight to compare 3 routes against hourly
              weather forecasts at your actual arrival time at each checkpoint.
            </div>
          )}
        </aside>

        <main className="map-area">
          <RouteMap
            origin={tripData?.origin}
            destination={tripData?.destination}
            routes={tripData?.routes}
            selectedRouteId={selectedRouteId}
            onSelectRoute={handleSelectRoute}
            heatmap={tripData?.heatmap}
            focusedCheckpoint={focusedCheckpoint}
          />

          <CheckpointTable route={selectedRoute} onFocusCheckpoint={(cp) => setFocusedCheckpoint({ ...cp })} />
        </main>
      </div>

      {showRulesModal && (
        <div className="modal-backdrop" onClick={() => setShowRulesModal(false)}>
          <div className="modal-card" role="dialog" aria-modal="true" aria-label="Weather risk and load rules" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h2>Weather Risk &amp; Load Rules</h2>
              <button type="button" className="close-btn" onClick={() => setShowRulesModal(false)} aria-label="Close">
                <X size={18} />
              </button>
            </div>

            <table className="rules-table">
              <thead>
                <tr>
                  <th>Condition</th>
                  <th>Low</th>
                  <th>Moderate</th>
                  <th>High</th>
                  <th>Severe</th>
                  <th>No Travel</th>
                </tr>
              </thead>
              <tbody>
                <tr><td>Wind</td><td>&lt;25 mph</td><td>25–34</td><td>35–44</td><td>45–54</td><td>&ge;55 mph</td></tr>
                <tr><td>Rain</td><td>&lt;0.10 in/hr</td><td>0.10–0.25</td><td>0.25–0.50</td><td>0.50–1.00</td><td>&gt;1.00</td></tr>
                <tr><td>Snow</td><td>&lt;0.5 in/hr</td><td>0.5–1.0</td><td>1.0–2.0</td><td>2.0–3.0</td><td>&gt;3.0</td></tr>
              </tbody>
            </table>

            <div className="modal-section">
              <h4>Load-Weight Escalation Rules</h4>
              <ul>
                <li><strong>&ge;55 mph wind:</strong> No Travel for any load</li>
                <li><strong>45–54 mph wind + &gt;30,000 lb:</strong> Escalates to No Travel</li>
                <li><strong>35–44 mph wind + &gt;40,000 lb:</strong> Escalates to Severe</li>
              </ul>
            </div>

            <div className="modal-section">
              <h4>Route Recommendation Priority</h4>
              <ol>
                <li>Avoid any No Travel miles (safety gate), then fewest Severe miles</li>
                <li>Fewest High miles</li>
                <li>Lowest distance-weighted average risk</li>
                <li>Shortest travel time</li>
              </ol>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
