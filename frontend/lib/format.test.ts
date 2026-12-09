import {
  extractMarkdownHeadings,
  formatReportDate,
  formatReportTitle,
  slugifyHeading,
} from "@/lib/format";

describe("formatReportTitle", () => {
  it("strips .md extension, timestamp suffix, and underscores", () => {
    expect(formatReportTitle("quantum_cryptography_20261205_141000.md")).toBe(
      "Quantum Cryptography"
    );
    expect(formatReportTitle("creatine_supplementation")).toBe(
      "Creatine Supplementation"
    );
  });
});

describe("formatReportDate", () => {
  it("formats ISO-8601 timestamps accurately without defaulting to 1970", () => {
    const formatted = formatReportDate("2026-12-05T14:30:00Z");
    expect(formatted).toContain("2026");
    expect(formatted).not.toContain("1970");
  });

  it("formats Unix epoch seconds strings accurately", () => {
    const formatted = formatReportDate("1764924000");
    expect(formatted).toContain("2025");
    expect(formatted).not.toContain("1970");
  });

  it("returns Archived for empty or unparseable timestamps", () => {
    expect(formatReportDate("")).toBe("Archived");
    expect(formatReportDate("not-a-date")).toBe("Archived");
  });
});

describe("slugifyHeading and extractMarkdownHeadings", () => {
  it("ignores headings inside fenced code blocks and strips inline markdown", () => {
    const md = [
      "# **Executive** `Summary`",
      "```bash",
      "# Shell comment should be ignored",
      "## Not a heading",
      "```",
      "## Key Findings",
      "### Sub Section",
      "## Key Findings",
    ].join("\n");

    const headings = extractMarkdownHeadings(md);
    expect(headings).toEqual([
      { id: "executive-summary", text: "Executive Summary", level: 1 },
      { id: "key-findings", text: "Key Findings", level: 2 },
      { id: "sub-section", text: "Sub Section", level: 3 },
      { id: "key-findings-2", text: "Key Findings", level: 2 },
    ]);
    expect(slugifyHeading("**Executive** `Summary`")).toBe("executive-summary");
  });

  it("preserves trailing hashes attached to words (e.g. C#) while stripping CommonMark closing hashes", () => {
    const md = ["## C#", "## F# Runtime ##", "## Overview ###"].join("\n");
    expect(extractMarkdownHeadings(md)).toEqual([
      { id: "c", text: "C#", level: 2 },
      { id: "f-runtime", text: "F# Runtime", level: 2 },
      { id: "overview", text: "Overview", level: 2 },
    ]);
  });
});
