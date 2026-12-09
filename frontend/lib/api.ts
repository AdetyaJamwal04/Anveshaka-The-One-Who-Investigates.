/**
 * Anveshaka Frontend - API client.
 * Handles REST calls and SSE streaming to the FastAPI backend
 * via Next.js API route proxies.
 */

import type { SSEEvent, ReportSummary, ReportDetail } from "./types";

const API_BASE = "/api";

export async function healthCheck(): Promise<{ status: string }> {
  const res = await fetch(`${API_BASE}/health`, { cache: "no-store" });
  if (!res.ok) throw new Error("API health check failed");
  return res.json();
}

export async function listReports(signal?: AbortSignal): Promise<ReportSummary[]> {
  const res = await fetch(`${API_BASE}/reports`, { cache: "no-store", signal });
  if (!res.ok) throw new Error("Failed to fetch reports");
  const data = await res.json();
  if (!Array.isArray(data)) {
    throw new Error("Invalid reports payload");
  }
  return data;
}

export async function getReport(filename: string, signal?: AbortSignal): Promise<ReportDetail> {
  const res = await fetch(`${API_BASE}/reports/${encodeURIComponent(filename)}`, {
    cache: "no-store",
    signal,
  });
  if (!res.ok) throw new Error("Report not found");
  return res.json();
}

export function streamResearch(
  query: string,
  onEvent: (event: SSEEvent) => void,
  onError: (error: string) => void,
  onComplete: () => void
): () => void {
  const url = `${API_BASE}/research/stream?query=${encodeURIComponent(query)}`;
  const eventSource = new EventSource(url);
  let isDone = false;

  eventSource.onmessage = (event) => {
    try {
      const data: SSEEvent = JSON.parse(event.data);

      if (data.error) {
        isDone = true;
        onError(data.error);
        eventSource.close();
        return;
      }

      onEvent(data);

      if (data.node === "END") {
        isDone = true;
        onComplete();
        eventSource.close();
      }
    } catch {
      if (!isDone) {
        isDone = true;
        onError("Received an unexpected response from the research stream.");
        eventSource.close();
      }
    }
  };

  eventSource.onerror = () => {
    if (isDone || eventSource.readyState === EventSource.CLOSED) {
      return;
    }
    isDone = true;
    onError("Connection to research server lost. Please check that the server is running and try again.");
    eventSource.close();
  };

  return () => {
    isDone = true;
    eventSource.close();
  };
}
