import { useCallback, useState } from "react";
import { Info, Truck, X } from "lucide-react";
import CheckpointTable from "./components/CheckpointTable";
import RouteCards from "./components/RouteCards";
import RouteForm from "./components/RouteForm";
import RouteMap from "./components/RouteMap";
import { toLocalDateTimeInput } from "./utils/riskStyles";
import "./App.css";

const API_BASE = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

export default function App() {
  const [origin, setOrigin] = useState("Chicago, IL");
  const [destination, setDestination] = useState("Denver, CO");
  const [departureTime, setDepartureTime] = useState(() => toLocalDateTimeInput());
  const [loadWeight, setLoadWeight] = useState(42000);
  const [intervalMiles, setIntervalMiles] = useState(25);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [tripData, setTripData] = useState(null);
  const [selectedRouteId, setSelectedRouteId] = useState(null);
  const [focusedCheckpoint, setFocusedCheckpoint] = useState(null);
  const [showRulesModal, setShowRulesModal] = useState(false);

  const handlePlanRoute = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    setFocusedCheckpoint(null);

    try {
      const isoDeparture = new Date(departureTime).toISOString();
      const resp = await fetch(`${API_BASE}/api/plan-route/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          origin,
          destination,
          departure_time: isoDeparture,
          load_weight: Number(loadWeight),
          sample_interval_miles: Number(intervalMiles),
        }),
      });

      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.error || "Failed to plan route.");
      }

      setTripData(data);
      const recommended = data.routes?.find((r) => r.is_recommended) || data.routes?.[0];
      setSelectedRouteId(recommended ? recommended.id : null);
    } catch (err) {
      setError(err.message || "Network error contacting routing server.");
    } finally {
      setLoading(false);
    }
  };

  const handleSelectRoute = useCallback((routeId) => {
    setSelectedRouteId(routeId);
    setFocusedCheckpoint(null);
  }, []);

  const selectedRoute = tripData?.routes?.find((r) => r.id === selectedRouteId) || null;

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

        <button
          type="button"
          className="rules-btn"
          onClick={() => setShowRulesModal(true)}
        >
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
            onSubmit={handlePlanRoute}
          />

          {error && <div className="error-banner">{error}</div>}

          {tripData ? (
            <RouteCards
              routes={tripData.routes}
              selectedRouteId={selectedRouteId}
              onSelectRoute={handleSelectRoute}
            />
          ) : (
            <div className="empty-state">
              Enter your origin, destination, departure time, and load weight to evaluate 3 routes
              with live hourly weather forecasts.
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

          <CheckpointTable
            route={selectedRoute}
            onFocusCheckpoint={(cp) => setFocusedCheckpoint({ ...cp })}
          />
        </main>
      </div>

      {showRulesModal && (
        <div className="modal-backdrop" onClick={() => setShowRulesModal(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h2>Weather Risk &amp; Load Rules</h2>
              <button
                type="button"
                className="close-btn"
                onClick={() => setShowRulesModal(false)}
              >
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
                <tr>
                  <td>Wind</td>
                  <td>&lt;25 mph</td>
                  <td>25–34</td>
                  <td>35–44</td>
                  <td>45–54</td>
                  <td>&ge;55 mph</td>
                </tr>
                <tr>
                  <td>Rain</td>
                  <td>&lt;0.10 in/hr</td>
                  <td>0.10–0.25</td>
                  <td>0.25–0.50</td>
                  <td>0.50–1.00</td>
                  <td>&gt;1.00</td>
                </tr>
                <tr>
                  <td>Snow</td>
                  <td>&lt;0.5 in/hr</td>
                  <td>0.5–1.0</td>
                  <td>1.0–2.0</td>
                  <td>2.0–3.0</td>
                  <td>&gt;3.0</td>
                </tr>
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
                <li>Fewest No Travel / Severe miles</li>
                <li>Fewest High miles</li>
                <li>Lowest average risk</li>
                <li>Shortest travel time</li>
              </ol>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
