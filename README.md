# RigWeather — Weather-Aware Truck Routing

A React + Django web application that helps truck drivers choose the safest route based on live hourly weather forecasts, load weight, and travel time.

## Features

- **3 Route Options:** Generates up to 3 distinct driving routes using OSRM (with automatic via-point fallback if fewer than 3 alternatives are returned).
- **Checkpoint Weather Sampling:** Samples weather every **10**, **25**, or **50** miles using the truck's estimated arrival time (ETA) at each checkpoint via Open-Meteo.
- **Risk & Load Rules Engine:** Evaluates wind, rain, and snow at each checkpoint and applies truck load-weight escalation rules.
- **Route Recommendation:** Ranks routes by fewest `No Travel` / `Severe` miles, fewest `High` miles, lowest distance-weighted average risk, and shortest travel time.
- **Interactive Map & 0–48h Corridor Heatmap:** Displays all 3 routes, color-coded checkpoints with ETA/weather popups, a clickable checkpoint table, and a 0–48 hour corridor heatmap slider (`Risk`, `Wind`, `Rain`, `Snow`) with Play/Pause animation.

## Risk & Load Rules

| Condition | Low | Moderate | High | Severe | No Travel |
| --- | --- | --- | --- | --- | --- |
| **Wind** | `<25 mph` | `25–34 mph` | `35–44 mph` | `45–54 mph` | `≥55 mph` |
| **Rain** | `<0.10 in/hr` | `0.10–0.25` | `0.25–0.50` | `0.50–1.00` | `>1.00` |
| **Snow** | `<0.5 in/hr` | `0.5–1.0` | `1.0–2.0` | `2.0–3.0` | `>3.0` |

**Load Rules:**
- `≥55 mph` → **No Travel** for any load
- `45–54 mph` + `>30,000 lb` → **No Travel**
- `35–44 mph` + `>40,000 lb` → **Severe**

## Tech Stack

- **Backend:** Django, Django REST Framework, `django-cors-headers`, `requests`
- **Frontend:** React, Vite, Leaflet, `leaflet.heat`, `lucide-react`
- **External APIs (Keyless):** OpenStreetMap Nominatim & Open-Meteo Geocoding, OSRM Routing, Open-Meteo Hourly Forecast, OpenStreetMap Tiles

## Local Setup

### 1. Backend (Django)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py test routing
python manage.py runserver
```

### 2. Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```

Set `VITE_API_URL` in `frontend/.env` when deploying to point to your hosted Django backend (defaults to `http://127.0.0.1:8000`).
