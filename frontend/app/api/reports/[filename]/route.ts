import { getBackendBaseUrl, getBackendHeaders } from "@/lib/backend";

const SAFE_FILENAME_RE = /^[a-zA-Z0-9._-]+$/;

export async function GET(
  request: Request,
  { params }: { params: Promise<{ filename: string }> }
) {
  const { filename } = await params;
  const trimmed = (filename || "").trim();
  if (
    !trimmed ||
    trimmed === "." ||
    trimmed.includes("..") ||
    !SAFE_FILENAME_RE.test(trimmed)
  ) {
    return Response.json({ error: "Invalid report identifier" }, { status: 400 });
  }

  try {
    const res = await fetch(`${getBackendBaseUrl()}/reports/${encodeURIComponent(trimmed)}`, {
      headers: getBackendHeaders(),
      cache: "no-store",
      signal: AbortSignal.timeout(10_000),
    });
    if (res.status === 404) {
      return Response.json({ error: "Report not found" }, { status: 404 });
    }
    if (res.status === 400) {
      return Response.json({ error: "Invalid report identifier" }, { status: 400 });
    }
    if (!res.ok) {
      return Response.json({ error: "Upstream archive error" }, { status: 502 });
    }

    const data = await res.json();
    const { searchParams } = new URL(request.url);
    if (searchParams.get("raw") === "1") {
      const downloadName = trimmed.endsWith(".md") ? trimmed : `${trimmed}.md`;
      return new Response(typeof data?.content === "string" ? data.content : "", {
        status: 200,
        headers: {
          "Content-Type": "text/markdown; charset=utf-8",
          "Content-Disposition": `attachment; filename="${downloadName}"`,
          "Cache-Control": "no-store",
        },
      });
    }

    return Response.json(data);
  } catch {
    return Response.json({ error: "Backend unavailable" }, { status: 503 });
  }
}
