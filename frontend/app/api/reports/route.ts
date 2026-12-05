import { getBackendBaseUrl, getBackendHeaders } from "@/lib/backend";

export async function GET() {
  try {
    const res = await fetch(`${getBackendBaseUrl()}/reports`, {
      headers: getBackendHeaders(),
      cache: "no-store",
      signal: AbortSignal.timeout(10_000),
    });
    if (!res.ok) {
      return Response.json({ error: "Upstream archive unavailable" }, { status: 502 });
    }
    const data = await res.json();
    if (!Array.isArray(data)) {
      return Response.json({ error: "Unexpected archive response" }, { status: 502 });
    }
    return Response.json(data);
  } catch {
    return Response.json({ error: "Backend archive unavailable" }, { status: 503 });
  }
}
