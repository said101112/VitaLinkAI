import { useCallback, useEffect, useRef, useState } from "react";
import { friendlyErrorMessage, getHealth } from "../services/api";
import type { HealthResponse } from "../types";

export interface UseHealthResult {
  health: HealthResponse | null;
  error: string | null;
  isChecking: boolean;
  refresh: () => Promise<void>;
}

export function useHealth(pollIntervalMs = 30000): UseHealthResult {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isChecking, setIsChecking] = useState(true);
  const requestIdRef = useRef(0);

  const refresh = useCallback(async (): Promise<void> => {
    const requestId = requestIdRef.current + 1;
    requestIdRef.current = requestId;
    setIsChecking(true);
    try {
      const result = await getHealth();
      if (requestId === requestIdRef.current) {
        setHealth(result);
        setError(null);
      }
    } catch (caught) {
      if (requestId === requestIdRef.current) {
        setHealth(null);
        setError(friendlyErrorMessage(caught));
      }
    } finally {
      if (requestId === requestIdRef.current) {
        setIsChecking(false);
      }
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => {
      void refresh();
    }, pollIntervalMs);
    return () => window.clearInterval(timer);
  }, [pollIntervalMs, refresh]);

  return { health, error, isChecking, refresh };
}
