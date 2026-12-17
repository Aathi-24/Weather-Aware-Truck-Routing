"""Django settings for the Weather-Aware Truck Routing API.

Everything environment-specific is read from environment variables so the same
code runs locally (DEBUG on) and in production (DEBUG off) unchanged.
See `.env.example` for the full list.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


DEBUG = env_bool("DJANGO_DEBUG", True)

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-insecure-key-change-me"
    else:
        raise RuntimeError("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is off.")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1" if DEBUG else "")
# Render/Railway/Fly expose the public hostname through one of these.
for _host_var in ("RENDER_EXTERNAL_HOSTNAME", "RAILWAY_PUBLIC_DOMAIN", "FLY_APP_NAME"):
    _host = os.environ.get(_host_var)
    if _host:
        ALLOWED_HOSTS.append(_host if "." in _host else f"{_host}.fly.dev")

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
    "routing",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = []

# The app is stateless (no user accounts, no ORM models), so SQLite is only a
# placeholder that keeps Django's tooling happy.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- CORS -------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS")
CORS_ALLOW_ALL_ORIGINS = DEBUG and not CORS_ALLOWED_ORIGINS
CORS_URLS_REGEX = r"^/api/.*$"

# --- Static files / single-service hosting ----------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
if FRONTEND_DIST.is_dir():
    # Serve the built React app from the same origin as the API.
    WHITENOISE_ROOT = FRONTEND_DIST
    WHITENOISE_INDEX_FILE = True

# --- DRF --------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_THROTTLE_RATES": {
        "plan": os.environ.get("THROTTLE_PLAN", "20/min"),
        "geocode": os.environ.get("THROTTLE_GEOCODE", "90/min"),
    },
}

# --- Caching (geocoding + weather responses) ---------------------------------
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "truck-routing",
        "OPTIONS": {"MAX_ENTRIES": 5000},
    }
}

# --- Domain configuration ----------------------------------------------------
ROUTING = {
    # OSRM's public demo server is fine for an assessment; point this at your
    # own OSRM / Valhalla / GraphHopper instance for real traffic.
    "OSRM_BASE_URL": os.environ.get("OSRM_BASE_URL", "https://router.project-osrm.org/route/v1/driving"),
    # OSRM uses a passenger-car profile. Loaded trucks are governed/slower, so
    # durations are stretched by this factor (1.0 disables the adjustment).
    "TRUCK_DURATION_FACTOR": float(os.environ.get("TRUCK_DURATION_FACTOR", "1.10")),
    # Reject synthetic via-point alternatives slower than this multiple of the fastest route.
    "MAX_ALTERNATIVE_DETOUR": float(os.environ.get("MAX_ALTERNATIVE_DETOUR", "1.6")),
    "NOMINATIM_URL": os.environ.get("NOMINATIM_URL", "https://nominatim.openstreetmap.org/search"),
    "OPEN_METEO_URL": os.environ.get("OPEN_METEO_URL", "https://api.open-meteo.com/v1/forecast"),
    "WEATHER_CACHE_SECONDS": int(os.environ.get("WEATHER_CACHE_SECONDS", "900")),
    "GEOCODE_CACHE_SECONDS": int(os.environ.get("GEOCODE_CACHE_SECONDS", str(60 * 60 * 24))),
    "HEATMAP_SPACING_MILES": float(os.environ.get("HEATMAP_SPACING_MILES", "15")),
    "HEATMAP_MAX_POINTS": int(os.environ.get("HEATMAP_MAX_POINTS", "140")),
}

# --- Logging -----------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"std": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "std"}},
    "root": {"handlers": ["console"], "level": os.environ.get("LOG_LEVEL", "INFO")},
}

# --- Security (only enforced when DEBUG is off) ------------------------------
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SSL_REDIRECT", True)
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
    SECURE_CONTENT_TYPE_NOSNIFF = True

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_TZ = True
