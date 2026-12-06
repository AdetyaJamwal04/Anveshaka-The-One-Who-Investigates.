import { getBackendBaseUrl, getBackendHeaders } from "@/lib/backend";

export async function GET() {
  try {
    const res = await fetch(`${getBackendBaseUrl()}/health`, {
      headers: getBackendHeaders(),
      cache: "no-store",
      signal: AbortSignal.timeout(10_000),
    });
    if (!res.ok) {
      return Response.json({ status: "unavailable" }, { status: 503 });
    }
    const data = await res.json();
    return Response.json(data);
  } catch {
    return Response.json({ status: "unavailable" }, { status: 503 });
  }
}
