import { getReport, healthCheck, listReports, streamResearch } from "@/lib/api";

describe("REST API client", () => {
  const originalFetch = global.fetch;

  afterEach(() => {
    global.fetch = originalFetch;
    jest.restoreAllMocks();
  });

  it("listReports throws on non-OK status", async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 502,
      json: async () => ({ error: "Bad Gateway" }),
    }) as unknown as typeof fetch;

    await expect(listReports()).rejects.toThrow("Failed to fetch reports");
  });

  it("listReports throws when payload is not an array", async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ detail: "unexpected object" }),
    }) as unknown as typeof fetch;

    await expect(listReports()).rejects.toThrow("Invalid reports payload");
  });

  it("getReport and healthCheck return parsed JSON on 200", async () => {
    global.fetch = jest
      .fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ status: "ok" }) })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ filename: "a.md", content: "# Hi" }),
      }) as unknown as typeof fetch;

    await expect(healthCheck()).resolves.toEqual({ status: "ok" });
    await expect(getReport("a.md")).resolves.toEqual({ filename: "a.md", content: "# Hi" });
  });

  it("forwards AbortSignal to listReports and getReport fetch calls", async () => {
    const controller = new AbortController();
    const mockFetch = jest
      .fn()
      .mockResolvedValueOnce({ ok: true, json: async () => [] })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ filename: "a.md", content: "# Hi" }) });
    global.fetch = mockFetch as unknown as typeof fetch;

    await listReports(controller.signal);
    await getReport("a.md", controller.signal);

    expect((mockFetch.mock.calls[0][1] as RequestInit).signal).toBe(controller.signal);
    expect((mockFetch.mock.calls[1][1] as RequestInit).signal).toBe(controller.signal);
  });
});

describe("streamResearch SSE client", () => {
  const originalEventSource = global.EventSource;

  afterEach(() => {
    global.EventSource = originalEventSource;
  });

  it("routes events, END completion, error payloads, and malformed JSON via callbacks", () => {
    const instances: Array<{
      url: string;
      onmessage: ((e: MessageEvent) => void) | null;
      onerror: ((e: Event) => void) | null;
      readyState: number;
      close: jest.Mock;
    }> = [];

    class MockEventSource {
      static CLOSED = 2;
      url: string;
      onmessage: ((e: MessageEvent) => void) | null = null;
      onerror: ((e: Event) => void) | null = null;
      readyState = 1;
      close = jest.fn(() => {
        this.readyState = 2;
      });
      constructor(url: string) {
        this.url = url;
        instances.push(this);
      }
    }

    global.EventSource = MockEventSource as unknown as typeof EventSource;

    const onEvent = jest.fn();
    const onError = jest.fn();
    const onComplete = jest.fn();

    streamResearch("quantum computing", onEvent, onError, onComplete);
    expect(instances).toHaveLength(1);
    const es = instances[0];

    es.onmessage?.({ data: JSON.stringify({ node: "synthesize", stage: "Synthesize", status: "completed" }) } as MessageEvent);
    expect(onEvent).toHaveBeenCalledTimes(1);

    es.onmessage?.({ data: "{bad-json" } as MessageEvent);
    expect(onError).toHaveBeenCalledWith(expect.stringMatching(/unexpected response|stream/i));
    expect(es.close).toHaveBeenCalled();

    // Separate stream for END
    const onEvent2 = jest.fn();
    const onError2 = jest.fn();
    const onComplete2 = jest.fn();
    streamResearch("creatine effects", onEvent2, onError2, onComplete2);
    const es2 = instances[1];
    es2.onmessage?.({
      data: JSON.stringify({ node: "END", stage: "Complete", status: "completed", report: "# Done", dossier_id: "d1" }),
    } as MessageEvent);
    expect(onComplete2).toHaveBeenCalledTimes(1);
    expect(onError2).not.toHaveBeenCalled();
  });
});
