/**
 * @jest-environment node
 */

import { GET as getHealth } from "@/app/api/health/route";
import { GET as getReports } from "@/app/api/reports/route";
import { GET as getReportByName } from "@/app/api/reports/[filename]/route";
import { GET as getResearchStream } from "@/app/api/research/stream/route";
import { clearProxyRateLimits } from "@/lib/backend";

describe("Next.js API Proxy Routes", () => {
  const originalFetch = global.fetch;
  const originalApiKey = process.env.BACKEND_API_KEY;
  const originalStreamLimit = process.env.PROXY_RESEARCH_RATE_LIMIT;

  afterEach(() => {
    clearProxyRateLimits();
    global.fetch = originalFetch;
    if (originalApiKey === undefined) delete process.env.BACKEND_API_KEY;
    else process.env.BACKEND_API_KEY = originalApiKey;
    if (originalStreamLimit === undefined) delete process.env.PROXY_RESEARCH_RATE_LIMIT;
    else process.env.PROXY_RESEARCH_RATE_LIMIT = originalStreamLimit;
    jest.restoreAllMocks();
  });

  it("health route returns 503 when upstream is unhealthy", async () => {
    global.fetch = jest.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: "degraded" }), { status: 503 })
    ) as unknown as typeof fetch;

    const res = await getHealth();
    expect(res.status).toBe(503);
  });

  it("reports route returns 502 on upstream error instead of 200 []", async () => {
    global.fetch = jest.fn().mockResolvedValue(
      new Response("Internal Server Error", { status: 500 })
    ) as unknown as typeof fetch;

    const res = await getReports();
    expect(res.status).toBe(502);
  });

  it("reports route returns 503 on network failure instead of 200 []", async () => {
    global.fetch = jest.fn().mockRejectedValue(new Error("ECONNREFUSED")) as unknown as typeof fetch;

    const res = await getReports();
    expect(res.status).toBe(503);
  });

  it("report detail route blocks path traversal with 400", async () => {
    global.fetch = jest.fn() as unknown as typeof fetch;

    for (const bad of [".", "..\\README.md", "../README.md", "foo..bar", "bad name"]) {
      const res = await getReportByName(new Request("http://localhost/api/reports/x"), {
        params: Promise.resolve({ filename: bad }),
      });
      expect(res.status).toBe(400);
    }
    expect(global.fetch).not.toHaveBeenCalled();
  });

  it("report detail route serves raw markdown when ?raw=1 is requested", async () => {
    global.fetch = jest.fn().mockResolvedValue(
      new Response(JSON.stringify({ filename: "sample.md", content: "# Raw Title\n\nBody" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    ) as unknown as typeof fetch;

    const res = await getReportByName(
      new Request("http://localhost/api/reports/sample.md?raw=1"),
      { params: Promise.resolve({ filename: "sample.md" }) }
    );
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("text/markdown");
    expect(await res.text()).toBe("# Raw Title\n\nBody");
  });

  it("report detail route preserves 502 vs 404 from backend", async () => {
    global.fetch = jest.fn().mockResolvedValue(
      new Response("Bad Gateway", { status: 502 })
    ) as unknown as typeof fetch;

    const res = await getReportByName(new Request("http://localhost/api/reports/sample.md"), {
      params: Promise.resolve({ filename: "sample.md" }),
    });
    expect(res.status).toBe(502);
  });

  it("research stream rejects short or overlong queries and sanitizes upstream connection errors", async () => {
    const shortRes = await getResearchStream(
      new Request("http://localhost/api/research/stream?query=hi")
    );
    expect(await shortRes.text()).toContain("at least 5 characters");

    const longQuery = "a".repeat(1001);
    const longRes = await getResearchStream(
      new Request(`http://localhost/api/research/stream?query=${longQuery}`)
    );
    expect(await longRes.text()).toContain("1000 characters");

    global.fetch = jest.fn().mockRejectedValue(new Error("connect ECONNREFUSED 127.0.0.1:8000")) as unknown as typeof fetch;
    const errRes = await getResearchStream(
      new Request("http://localhost/api/research/stream?query=quantum+computing")
    );
    const errText = await errRes.text();
    expect(errText).not.toContain("127.0.0.1:8000");
    expect(errText).not.toContain("ECONNREFUSED");
    expect(errText).toContain('"error"');
  });

  it("forwards BACKEND_API_KEY header server-side and rate-limits excessive stream calls", async () => {
    process.env.BACKEND_API_KEY = "proxy-secret-token";
    process.env.PROXY_RESEARCH_RATE_LIMIT = "2";

    const mockFetch = jest.fn().mockResolvedValue(new Response(JSON.stringify([]), { status: 200 }));
    global.fetch = mockFetch as unknown as typeof fetch;

    const reportsRes = await getReports();
    expect(reportsRes.status).toBe(200);
    const [, fetchInit] = mockFetch.mock.calls[0] as [string, RequestInit];
    expect((fetchInit.headers as Record<string, string>)["X-API-Key"]).toBe("proxy-secret-token");

    // Upstream 429 yields clean SSE rate limit error
    const sseBody = new ReadableStream();
    global.fetch = jest
      .fn()
      .mockResolvedValueOnce(new Response(sseBody, { status: 200 }))
      .mockResolvedValueOnce(new Response("Rate limit", { status: 429 })) as unknown as typeof fetch;

    const okStream = await getResearchStream(
      new Request("http://localhost/api/research/stream?query=quantum+computing", {
        headers: { "x-forwarded-for": "198.51.100.42" },
      })
    );
    expect(okStream.status).toBe(200);

    const upstream429 = await getResearchStream(
      new Request("http://localhost/api/research/stream?query=quantum+computing", {
        headers: { "x-forwarded-for": "198.51.100.42" },
      })
    );
    expect(await upstream429.text()).toContain("Too many research requests");

    // 3rd request from same IP hits proxy limiter without calling upstream fetch
    const blocked = await getResearchStream(
      new Request("http://localhost/api/research/stream?query=quantum+computing", {
        headers: { "x-forwarded-for": "198.51.100.42" },
      })
    );
    expect(await blocked.text()).toContain("Too many research requests");
    expect(global.fetch).toHaveBeenCalledTimes(2);
  });
});
