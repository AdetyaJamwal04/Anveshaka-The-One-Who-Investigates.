/**
 * Shared server-side helpers for Next.js backend proxy routes.
 * Centralizes BACKEND_URL resolution, server-side API key headers,
 * and bounded per-client rate limiting.
 */

const rateWindows = new Map<string, number[]>();
const MAX_TRACKED_KEYS = 4096;

export function getBackendBaseUrl(): string {
  return (process.env.BACKEND_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
}

export function getBackendHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const headers: Record<string, string> = { ...extra };
  const apiKey = (process.env.BACKEND_API_KEY || "").trim();
  if (apiKey) {
    headers["X-API-Key"] = apiKey;
  }
  return headers;
}

export function getClientIp(request: Request): string {
  const forwarded = request.headers.get("x-forwarded-for");
  if (forwarded) {
    const first = forwarded.split(",")[0]?.trim();
    if (first) return first;
  }
  const realIp = request.headers.get("x-real-ip")?.trim();
  return realIp || "local";
}

export function checkProxyRateLimit(
  request: Request,
  bucket: string,
  defaultLimit = 10,
  defaultWindowSec = 60
): boolean {
  const parsedLimit = Number.parseInt(process.env.PROXY_RESEARCH_RATE_LIMIT || "", 10);
  const limit = Number.isFinite(parsedLimit) && parsedLimit > 0 ? parsedLimit : defaultLimit;
  const parsedWindow = Number.parseInt(process.env.PROXY_RATE_LIMIT_WINDOW_SECONDS || "", 10);
  const windowMs =
    (Number.isFinite(parsedWindow) && parsedWindow > 0 ? parsedWindow : defaultWindowSec) * 1000;

  const now = Date.now();
  const cutoff = now - windowMs;
  const key = `${bucket}:${getClientIp(request)}`;

  if (!rateWindows.has(key) && rateWindows.size >= MAX_TRACKED_KEYS) {
    for (const [k, stamps] of rateWindows.entries()) {
      const recent = stamps.filter((t) => t > cutoff);
      if (recent.length === 0) {
        rateWindows.delete(k);
      } else {
        rateWindows.set(k, recent);
      }
    }
    if (rateWindows.size >= MAX_TRACKED_KEYS) {
      const oldestKey = rateWindows.keys().next().value;
      if (oldestKey) rateWindows.delete(oldestKey);
    }
  }

  const hits = (rateWindows.get(key) ?? []).filter((t) => t > cutoff);
  if (hits.length >= limit) {
    rateWindows.set(key, hits);
    return false;
  }
  hits.push(now);
  rateWindows.set(key, hits);
  return true;
}

export function clearProxyRateLimits(): void {
  rateWindows.clear();
}
