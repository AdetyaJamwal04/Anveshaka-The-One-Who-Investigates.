import { StrictMode } from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import LandingPage from "@/app/page";
import ResearchPage from "@/app/research/page";
import ReportsArchivePage from "@/app/reports/page";
import ReportViewerPage from "@/app/report/[id]/page";
import { ThemeProvider } from "@/components/ThemeProvider";
import * as api from "@/lib/api";
import type { SSEEvent } from "@/lib/types";

jest.mock("@/lib/api", () => ({
  healthCheck: jest.fn(),
  listReports: jest.fn(),
  getReport: jest.fn(),
  streamResearch: jest.fn(),
}));

const mockPush = jest.fn();
let mockPathname = "/";
let mockParams: Record<string, string> = { id: "sample_report.md" };
let mockSearchParams = new URLSearchParams();

jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush }),
  usePathname: () => mockPathname,
  useParams: () => mockParams,
  useSearchParams: () => mockSearchParams,
}));

jest.mock("react-markdown", () => {
  return function MockReactMarkdown({
    children,
    components,
  }: {
    children: string;
    components?: Record<string, React.ComponentType<{ children?: React.ReactNode }>>;
  }) {
    const H1 = components?.h1 ?? "h1";
    const H2 = components?.h2 ?? "h2";
    const H3 = components?.h3 ?? "h3";
    const lines = String(children || "").split(/\r?\n/);
    let inFence = false;
    return (
      <div>
        {lines.map((line, i) => {
          if (/^\s*```/.test(line)) {
            inFence = !inFence;
            return null;
          }
          if (inFence) return <pre key={i}>{line}</pre>;
          if (line.startsWith("### ")) return <H3 key={i}>{line.slice(4)}</H3>;
          if (line.startsWith("## ")) return <H2 key={i}>{line.slice(3)}</H2>;
          if (line.startsWith("# ")) return <H1 key={i}>{line.slice(2)}</H1>;
          return line ? <p key={i}>{line}</p> : null;
        })}
      </div>
    );
  };
});

jest.mock("remark-gfm", () => () => {});

jest.mock("html2pdf.js", () => ({
  __esModule: true,
  default: () => ({ set: () => ({ from: () => ({ save: jest.fn() }) }) }),
}));

function wrap(ui: React.ReactNode) {
  return <ThemeProvider>{ui}</ThemeProvider>;
}

describe("Frontend Pages Integration", () => {
  beforeEach(() => {
    mockPush.mockReset();
    mockPathname = "/";
    mockParams = { id: "sample_report.md" };
    mockSearchParams = new URLSearchParams();
    window.matchMedia = jest.fn().mockImplementation((q: string) => ({
      matches: false,
      media: q,
      addEventListener: jest.fn(),
      removeEventListener: jest.fn(),
    }));
  });

  afterEach(() => {
    jest.restoreAllMocks();
  });

  it("LandingPage validates min 5 chars, renders asymmetrical obsidian bento, and shows total report count", async () => {
    (api.listReports as jest.Mock).mockResolvedValue(
      Array.from({ length: 5 }, (_, i) => ({
        filename: `topic_${i}.md`,
        path: `topic_${i}.md`,
        size_bytes: 2048,
        modified: "2026-12-05T10:00:00",
        query: `Research question ${i}`,
        read_time_minutes: 5 + i,
      }))
    );

    render(wrap(<LandingPage />));
    expect(screen.queryByText(/State Graph Architecture/i)).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: /Explore ideas with precision/i })).toBeInTheDocument();
    expect(screen.getByText("Calm Research Flow")).toBeInTheDocument();

    const input = screen.getByPlaceholderText(/Ask a question/i);
    fireEvent.change(input, { target: { value: "hi" } });
    fireEvent.submit(input.closest("form")!);

    expect(mockPush).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent(/at least 5 characters/i);

    await waitFor(() => {
      expect(screen.getByRole("link", { name: /View all \(5\)/i })).toBeInTheDocument();
      expect(screen.getByText("Research question 0")).toBeInTheDocument();
      expect(screen.getByText("Research question 1")).toBeInTheDocument();
    });
  });

  it("ResearchPage maps calm stages, resets dossierId, closes stream on unmount, and handles empty END", async () => {
    mockPathname = "/research";
    let capturedOnEvent: ((e: SSEEvent) => void) | null = null;
    let capturedOnComplete: (() => void) | null = null;
    const cleanupSpy = jest.fn();

    (api.streamResearch as jest.Mock).mockImplementation((_q, onEvent, _onError, onComplete) => {
      capturedOnEvent = onEvent;
      capturedOnComplete = onComplete;
      return cleanupSpy;
    });

    const { unmount } = render(wrap(<ResearchPage />));

    expect(screen.queryByText(/Execution Log/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Iteration Round/i)).not.toBeInTheDocument();

    const input = screen.getByPlaceholderText(/What would you like to research/i);
    fireEvent.change(input, { target: { value: "Quantum computing impact on RSA" } });
    fireEvent.submit(input.closest("form")!);

    expect(api.streamResearch).toHaveBeenCalledTimes(1);

    // generate_queries keeps Searching active (does not jump to Verifying)
    act(() => {
      capturedOnEvent?.({ node: "generate_queries", stage: "Search", status: "completed", query_count: 4 });
    });
    expect(screen.getByText("Searching").closest("[aria-current='step']")).not.toBeNull();

    // execute_searches advances Searching -> Verifying
    act(() => {
      capturedOnEvent?.({ node: "execute_searches", stage: "Search", status: "completed", result_count: 6 });
    });
    expect(screen.getByText("Verifying").closest("[aria-current='step']")).not.toBeNull();

    // reflect needs_more loops Verifying back to Searching when budget allows
    act(() => {
      capturedOnEvent?.({
        node: "reflect",
        stage: "Reflect",
        status: "completed",
        will_continue: true,
        verdicts: [{ sub_question_id: "sq_1", verdict: "needs_more" }],
      });
    });
    expect(screen.getByText("Searching").closest("[aria-current='step']")).not.toBeNull();

    // Final-round reflect with will_continue: false advances straight to Writing
    act(() => {
      capturedOnEvent?.({
        node: "reflect",
        stage: "Reflect",
        status: "completed",
        will_continue: false,
        verdicts: [{ sub_question_id: "sq_1", verdict: "needs_more" }],
      });
    });
    expect(screen.getByText("Writing").closest("[aria-current='step']")).not.toBeNull();

    // END with report & dossier_id
    act(() => {
      capturedOnEvent?.({
        node: "END",
        stage: "Complete",
        status: "completed",
        report: "# Quantum Findings\n\nDetailed evidence.",
        dossier_id: "quantum_2026",
      });
      capturedOnComplete?.();
    });

    expect(screen.getByText("Quantum Findings")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Open in Library/i })).toHaveAttribute(
      "href",
      "/report/quantum_2026"
    );

    // Reset clears dossierId and report
    fireEvent.click(screen.getByRole("button", { name: /New Research/i }));
    expect(cleanupSpy).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("link", { name: /Open in Library/i })).not.toBeInTheDocument();

    // Test empty report END error + unmount cleanup
    fireEvent.change(screen.getByPlaceholderText(/What would you like to research/i), {
      target: { value: "Sodium ion batteries vs LFP" },
    });
    fireEvent.submit(screen.getByPlaceholderText(/What would you like to research/i).closest("form")!);

    act(() => {
      capturedOnEvent?.({ node: "END", stage: "Complete", status: "completed", report: "" });
      capturedOnComplete?.();
    });
    expect(screen.getByRole("alert")).toHaveTextContent(/did not return a report/i);

    unmount();
    expect(cleanupSpy).toHaveBeenCalledTimes(2);
  });

  it("ReportsArchivePage formats ISO dates, filters by query, uses ?raw=1 MD link, and shows errors", async () => {
    mockPathname = "/reports";
    (api.listReports as jest.Mock).mockResolvedValue([
      {
        filename: "short_slug_20261205_100000.md",
        path: "short_slug_20261205_100000.md",
        size_bytes: 4096,
        modified: "2026-12-05T10:00:00",
        query: "Compare sodium-ion vs lithium iron phosphate batteries",
        sources_count: 7,
        read_time_minutes: 5,
      },
    ]);

    render(wrap(<ReportsArchivePage />));

    await waitFor(() => {
      expect(screen.getByText(/Compare sodium-ion vs lithium iron phosphate/i)).toBeInTheDocument();
    });

    expect(screen.queryByText(/Jan 1, 1970/i)).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /MD/i })).toHaveAttribute(
      "href",
      "/api/reports/short_slug_20261205_100000.md?raw=1"
    );

    const searchInput = screen.getByPlaceholderText(/Search reports/i);
    fireEvent.change(searchInput, { target: { value: "phosphate" } });
    expect(screen.getByText(/Compare sodium-ion vs lithium iron phosphate/i)).toBeInTheDocument();
  });

  it("ReportsArchivePage renders error card when listReports fails", async () => {
    mockPathname = "/reports";
    (api.listReports as jest.Mock).mockRejectedValueOnce(new Error("502"));

    render(wrap(<ReportsArchivePage />));
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/Library Unavailable/i);
    });
  });

  it("ReportViewerPage links Outline ToC to matching heading IDs and avoids double-decoding", async () => {
    mockPathname = "/report/100%25_test.md";
    mockParams = { id: "100%_test.md" };
    const getReportMock = api.getReport as jest.Mock;
    getReportMock.mockResolvedValue({
      filename: "100%_test.md",
      query: "100% Renewable Grid Analysis",
      sources_count: 9,
      read_time_minutes: 6,
      content: "# Overview\n\n```python\n# Code Comment\n```\n\n## Storage Economics\n\nDetails.",
    });

    const { container } = render(
      <StrictMode>{wrap(<ReportViewerPage />)}</StrictMode>
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 1, name: "100% Renewable Grid Analysis" })).toBeInTheDocument();
    });

    expect(getReportMock).toHaveBeenCalledWith("100%_test.md", expect.any(AbortSignal));
    const tocLink = screen.getByRole("link", { name: "Storage Economics" });
    expect(tocLink).toHaveAttribute("href", "#storage-economics");
    expect(container.querySelector("#storage-economics")).not.toBeNull();

    // Clicking Outline triggers setActiveSection re-render; heading IDs must stay stable
    fireEvent.click(tocLink);
    expect(container.querySelector("#storage-economics")).not.toBeNull();
    expect(container.querySelector("#storage-economics-2")).toBeNull();

    expect(screen.queryByRole("link", { name: "Code Comment" })).not.toBeInTheDocument();
    expect(container.querySelector(".prose-ledger.report-content")).not.toBeNull();
  });
});
