// In dev the Vite server and Django run on different ports; in production Django serves the
// built app, so a same-origin (empty) base is correct. VITE_API_URL overrides both.
export const API_BASE =
  import.meta.env.VITE_API_URL ?? (import.meta.env.DEV ? "http://127.0.0.1:8000" : "");

const PLAN_TIMEOUT_MS = 120_000;

export class ApiError extends Error {
  constructor(message, { code, status } = {}) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
  }
}

async function readJson(resp) {
  try {
    return await resp.json();
  } catch {
    return null;
  }
}

/** POST /api/plan-route/. Aborts on `signal` or after PLAN_TIMEOUT_MS. */
export async function planRoute(payload, signal) {
  const timeout = AbortSignal.timeout(PLAN_TIMEOUT_MS);
  const combined = signal ? AbortSignal.any([signal, timeout]) : timeout;
  let resp;
  try {
    resp = await fetch(`${API_BASE}/api/plan-route/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal: combined,
    });
  } catch (err) {
    if (signal?.aborted) throw err; // user cancelled: let the caller ignore it
    if (timeout.aborted) throw new ApiError("The server took too long to respond. Please try again.", { code: "timeout" });
    throw new ApiError("Can't reach the routing server. Check your connection and try again.", { code: "network" });
  }
  const data = await readJson(resp);
  if (!resp.ok) {
    const fallback = resp.status === 429 ? "Too many requests - please wait a moment." : "Failed to plan route.";
    throw new ApiError(data?.error || fallback, { code: data?.code, status: resp.status });
  }
  return data;
}

/** GET /api/geocode/?q= -> [{lat, lon, display_name}] */
export async function suggestLocations(query, signal) {
  const resp = await fetch(`${API_BASE}/api/geocode/?q=${encodeURIComponent(query)}`, { signal });
  if (!resp.ok) return [];
  const data = await readJson(resp);
  return data?.results ?? [];
}
