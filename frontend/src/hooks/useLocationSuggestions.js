import { useEffect, useState } from "react";
import { suggestLocations } from "../utils/api";

/** Debounced autocomplete suggestions for a location input. */
export function useLocationSuggestions(value, { minLength = 3, delayMs = 350 } = {}) {
  const [suggestions, setSuggestions] = useState([]);

  useEffect(() => {
    const query = value.trim();
    if (query.length < minLength || /^-?\d+(\.\d+)?\s*,/.test(query)) return undefined;

    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const results = await suggestLocations(query, controller.signal);
        setSuggestions(results.map((r) => r.display_name));
      } catch {
        /* aborted or offline: suggestions are a nicety, never an error */
      }
    }, delayMs);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [value, minLength, delayMs]);

  return suggestions;
}
