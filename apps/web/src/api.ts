import { useEffect, useState } from "react";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") ?? "/api/v1";

async function requestJson<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(API_BASE_URL + path, { signal });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = typeof body?.detail === "string" ? body.detail : null;
    throw new Error(detail || "The API returned HTTP " + response.status + ".");
  }
  return (await response.json()) as T;
}

type Result<T> = { data: T; error?: never } | { data?: never; error: string };

export function useApi<T>(path: string | null) {
  const [attempt, setAttempt] = useState(0);
  const [request, setRequest] = useState<{ path: string; attempt: number; result: Result<T> }>();

  useEffect(() => {
    if (path === null) return;

    const controller = new AbortController();
    function finish(result: Result<T>) {
      if (!controller.signal.aborted && path !== null) setRequest({ path, attempt, result });
    }

    requestJson<T>(path, controller.signal).then(
      (data) => finish({ data }),
      (error: unknown) => finish({
        error: error instanceof Error && !(error instanceof TypeError)
          ? error.message
          : "Could not reach the API.",
      }),
    );

    return () => controller.abort();
  }, [path, attempt]);

  const result = request?.path === path && request.attempt === attempt ? request.result : undefined;
  return {
    data: result?.data,
    error: result?.error,
    loading: path !== null && result === undefined,
    retry: () => setAttempt((previous) => previous + 1),
  };
}
