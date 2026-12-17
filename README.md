# RigWeather — Weather-Aware Truck Routing

React + Django app that compares **3 driving routes** and recommends the safest one using hourly weather forecasts sampled at the truck's **own ETA** at each checkpoint, adjusted for **load weight**.

## Features
- Origin / destination (with autocomplete), departure time, load weight, sample interval **10 / 25 / 50 mi**
- 3 route options (OSRM alternatives, with via-point fallback), ranked and recommended
- Per-checkpoint weather (wind, gusts, rain, snow, temp) at the ETA, risk level, load-rule escalations
- Selected route drawn **coloured by risk**; all checkpoints on the map with popups; checkpoint table + CSV export
- **Weather heatmap** along the corridor with a **0–48 h slider**, play/pause, and Risk / Wind / Rain / Snow layers
- **Departure-window advisor**: how the best route's risk changes if you leave in the next 24 h (one click to re-plan)

## Risk logic (`backend/routing/services/risk_engine.py`)
Thresholds and load rules exactly as in the brief; the checkpoint's level is the worst of wind / rain / snow.
Recommendation order: **No Travel miles (safety gate) → Severe miles → High miles → average risk → travel time.**
Miles are distance-weighted (each checkpoint covers half the gap to its neighbours, so segments sum to the trip length). Classification uses un-rounded forecast values.

## Run locally
```bash
# backend
cd backend && python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py runserver            # http://127.0.0.1:8000
python manage.py test                 # 22 tests (external APIs mocked)

# frontend (second terminal)
cd frontend && npm ci && npm run dev  # http://localhost:5173
npm test                              # unit tests
```

## Deploy (single service)
`Dockerfile` builds the React app and serves it, plus the API, from Django/WhiteNoise. `render.yaml` is ready for Render (set nothing else; the secret key is generated). For other hosts set `DJANGO_DEBUG=false`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`. See `.env.example`.

## API
- `POST /api/plan-route/` `{origin, destination, departure_time (ISO), load_weight, sample_interval_miles}`
- `GET /api/geocode/?q=` autocomplete · `GET /api/health/`
Errors: `{ "error": "...", "code": "invalid_input | geocoding_failed | routing_failed | weather_failed" }`. Plan endpoint is rate-limited per IP.

## Data sources & assumptions
OSRM public server (routing), Nominatim / Open-Meteo (geocoding), Open-Meteo (hourly forecast, rain = rain + showers). OSRM uses a car profile, so durations are stretched by `TRUCK_DURATION_FACTOR` (1.10). Constant average speed between checkpoints. Forecast is available ~14 days ahead; ETAs beyond the window use the last hour and raise a warning. The public OSRM/Nominatim servers are for demos — point `OSRM_BASE_URL` at your own instance for production.
