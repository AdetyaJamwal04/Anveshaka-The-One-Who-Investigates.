import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import ExportPdfButton from "@/components/ExportPdfButton";

interface PdfOptions {
  filename: string;
  pagebreak: { mode: string[] };
}

const mockSave = jest.fn().mockResolvedValue(undefined);
const mockFrom = jest.fn(() => ({ save: mockSave }));
const mockSet = jest.fn((opts: PdfOptions) => {
  void opts;
  return { from: mockFrom };
});
const mockHtml2Pdf = jest.fn(() => ({ set: mockSet }));

jest.mock("html2pdf.js", () => ({
  __esModule: true,
  default: mockHtml2Pdf,
}));

describe("ExportPdfButton", () => {
  afterEach(() => {
    document.body.innerHTML = "";
    jest.clearAllMocks();
  });

  it("shows non-blocking inline alert instead of window.alert when no report is mounted", async () => {
    const alertSpy = jest.spyOn(window, "alert").mockImplementation(() => {});
    render(<ExportPdfButton title="Missing Report" />);

    fireEvent.click(screen.getByRole("button", { name: /Export PDF/i }));
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/No report content/i);
    });
    expect(alertSpy).not.toHaveBeenCalled();
    alertSpy.mockRestore();
  });

  it("uses fallback filename for non-ASCII titles and avoids avoid-all pagebreak mode", async () => {
    const reportDiv = document.createElement("div");
    reportDiv.className = "report-content";
    reportDiv.innerHTML = "<h1>Report</h1><p>Body text</p>";
    document.body.appendChild(reportDiv);

    render(<ExportPdfButton title="日本語タイトル" />);
    fireEvent.click(screen.getByRole("button", { name: /Export PDF/i }));

    await waitFor(() => {
      expect(mockSave).toHaveBeenCalledTimes(1);
    });

    const opts = mockSet.mock.calls[0][0];
    expect(opts.filename).toBe("Anveshaka_report.pdf");
    expect(opts.pagebreak.mode).not.toContain("avoid-all");
  });
});
