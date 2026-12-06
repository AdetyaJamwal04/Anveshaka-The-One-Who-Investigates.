import { checkProxyRateLimit, getBackendBaseUrl, getBackendHeaders } from "@/lib/backend";

export const dynamic = "force-dynamic";
export const maxDuration = 300;

function sseError(message: string): Response {
  const payload = JSON.stringify({ error: message });
  return new Response(`data: ${payload}\n\n`, {
    status: 200,
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache, no-transform",
      Connection: "keep-alive",
    },
  });
}

export async function GET(request: Request) {
  const { searchParams } = new URL(request.url);
  const query = (searchParams.get("query") || "").trim();

  if (query.length < 5) {
    return sseError("Research question too short. Please provide at least 5 characters.");
  }
  if (query.length > 1000) {
    return sseError("Research question is too long. Please keep it under 1000 characters.");
  }

  if (!checkProxyRateLimit(request, "research-stream", 10, 60)) {
    return sseError("Too many research requests. Please wait a moment and try again.");
  }

  try {
    const backendUrl = `${getBackendBaseUrl()}/research/stream?query=${encodeURIComponent(query)}`;
    const backendRes = await fetch(backendUrl, {
      headers: getBackendHeaders({ Accept: "text/event-stream" }),
      cache: "no-store",
      signal: request.signal,
    });

    if (backendRes.status === 429) {
      return sseError("Too many research requests. Please wait a moment and try again.");
    }

    if (!backendRes.ok) {
      return sseError("Research service is temporarily unavailable. Please try again.");
    }

    if (!backendRes.body) {
      return sseError("Research service returned an empty stream.");
    }

    return new Response(backendRes.body, {
      status: 200,
      headers: {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache, no-transform",
        Connection: "keep-alive",
        "X-Accel-Buffering": "no",
      },
    });
  } catch {
    return sseError("Unable to reach the research service right now. Please try again.");
  }
}
