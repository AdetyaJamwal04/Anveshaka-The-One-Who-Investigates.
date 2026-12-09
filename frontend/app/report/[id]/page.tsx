"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  ArrowLeft,
  BookOpen,
  Check,
  ChevronRight,
  Clock,
  Copy,
  Download,
  FileText,
  Share2,
} from "lucide-react";
import ExportPdfButton from "@/components/ExportPdfButton";
import Navbar from "@/components/Navbar";
import { getReport } from "@/lib/api";
import {
  extractMarkdownHeadings,
  formatReportTitle,
  mapHeadingLinesToIds,
  slugifyHeading,
} from "@/lib/format";
import type { ReportDetail } from "@/lib/types";

function extractNodeText(children: ReactNode): string {
  if (typeof children === "string" || typeof children === "number") {
    return String(children);
  }
  if (Array.isArray(children)) {
    return children.map(extractNodeText).join("");
  }
  if (children && typeof children === "object" && "props" in children) {
    const el = children as { props?: { children?: ReactNode } };
    return extractNodeText(el.props?.children);
  }
  return "";
}

export default function ReportViewerPage() {
  const params = useParams();
  const rawParam = params.id;
  const filename = Array.isArray(rawParam) ? rawParam[0] : rawParam || "";

  const [report, setReport] = useState<ReportDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeSection, setActiveSection] = useState("");
  const [copied, setCopied] = useState(false);
  const [shared, setShared] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    getReport(filename, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) {
          setReport(data);
          setLoading(false);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setError("Report could not be found in the library.");
          setLoading(false);
        }
      });
    return () => {
      controller.abort();
    };
  }, [filename]);

  const headings = useMemo(
    () => extractMarkdownHeadings(report?.content || ""),
    [report?.content]
  );

  const metadata = useMemo(() => {
    if (!report?.content) return null;
    const words = report.content.split(/\s+/).filter(Boolean).length;
    const uniqueCitations =
      report.sources_count && report.sources_count > 0
        ? report.sources_count
        : new Set(report.content.match(/\[\d+\]/g) || []).size;
    const readingTimeMinutes =
      report.read_time_minutes && report.read_time_minutes > 0
        ? report.read_time_minutes
        : Math.max(1, Math.round(words / 220));
    return { words, uniqueCitations, readingTimeMinutes };
  }, [report]);

  const cleanTitle = useMemo(() => {
    if (!report) return "Research Report";
    return report.query || formatReportTitle(report.filename);
  }, [report]);

  const lineToHeadingId = useMemo(
    () => mapHeadingLinesToIds(report?.content || ""),
    [report?.content]
  );

  // Stateless deterministic heading renderers safe across re-renders and React StrictMode
  const markdownComponents = useMemo(() => {
    interface HeadingNodeProp {
      position?: { start?: { line?: number } };
    }
    const resolveId = (node: HeadingNodeProp | undefined, children: ReactNode) => {
      const startLine = node?.position?.start?.line;
      if (typeof startLine === "number") {
        const mapped = lineToHeadingId.get(startLine);
        if (mapped) return mapped;
      }
      return slugifyHeading(extractNodeText(children));
    };
    return {
      h1: ({ node, children }: { node?: HeadingNodeProp; children?: ReactNode }) => (
        <h1 id={resolveId(node, children)}>{children}</h1>
      ),
      h2: ({ node, children }: { node?: HeadingNodeProp; children?: ReactNode }) => (
        <h2 id={resolveId(node, children)}>{children}</h2>
      ),
      h3: ({ node, children }: { node?: HeadingNodeProp; children?: ReactNode }) => (
        <h3 id={resolveId(node, children)}>{children}</h3>
      ),
    };
  }, [lineToHeadingId]);

  const handleCopy = async () => {
    if (!report) return;
    try {
      await navigator.clipboard.writeText(report.content);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = report.content;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const handleDownload = () => {
    if (!report) return;
    const blob = new Blob([report.content], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = report.filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const handleShare = async () => {
    try {
      if (navigator.share) {
        await navigator.share({ title: cleanTitle, url: window.location.href });
      } else {
        await navigator.clipboard.writeText(window.location.href);
        setShared(true);
        setTimeout(() => setShared(false), 2000);
      }
    } catch {
      // Ignore user share cancellation
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col min-h-screen bg-background text-foreground">
        <Navbar />
        <div className="flex-1 flex flex-col items-center justify-center p-8">
          <div className="h-8 w-8 rounded-full border-2 border-accent border-t-transparent animate-spin mb-3" />
          <span className="text-xs text-text-muted">Loading report...</span>
        </div>
      </div>
    );
  }

  if (error || !report) {
    return (
      <div className="flex flex-col min-h-screen bg-background text-foreground">
        <Navbar />
        <div className="flex-1 flex items-center justify-center p-6">
          <div className="glass-bubble text-center max-w-md p-8">
            <FileText className="h-10 w-10 text-text-muted mx-auto mb-3 opacity-50" />
            <h1 className="text-lg font-semibold text-text-primary mb-1">Report Not Found</h1>
            <p className="text-sm text-text-secondary mb-6">{error}</p>
            <Link
              href="/reports"
              className="glass-pill inline-flex items-center gap-1.5 px-4 py-2 text-xs font-medium text-text-primary hover:border-accent/40 transition-colors"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>Back to Library</span>
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col min-h-screen bg-background text-foreground">
      <Navbar />

      <main className="flex-1 pt-8 pb-20 px-4 sm:px-6 lg:px-8 max-w-6xl mx-auto w-full">
        {/* Breadcrumb */}
        <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-xs text-text-muted mb-6 print:hidden">
          <Link href="/reports" className="hover:text-text-primary transition-colors inline-flex items-center gap-1">
            <BookOpen className="h-3.5 w-3.5" />
            <span>Library</span>
          </Link>
          <ChevronRight className="h-3 w-3" />
          <span className="text-text-secondary truncate max-w-sm font-medium">{cleanTitle}</span>
        </nav>

        <div className="flex flex-col xl:flex-row gap-8 items-start">
          {/* Article */}
          <article className="flex-1 min-w-0 max-w-3xl w-full animate-glass-in">
            <div className="mb-6 print:hidden">
              <h1 className="text-3xl sm:text-4xl font-semibold text-text-primary tracking-tight leading-tight mb-3">
                {cleanTitle}
              </h1>

              {metadata && (
                <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-xs text-text-muted">
                  <span className="inline-flex items-center gap-1">
                    <Clock className="h-3.5 w-3.5" />
                    <span>{metadata.readingTimeMinutes} min read</span>
                  </span>
                  <span>·</span>
                  <span>{metadata.words.toLocaleString()} words</span>
                  {metadata.uniqueCitations > 0 && (
                    <>
                      <span>·</span>
                      <span className="text-accent font-medium">{metadata.uniqueCitations} sources</span>
                    </>
                  )}
                </div>
              )}
            </div>

            {/* Utility Toolbar */}
            <div className="flex items-center gap-2 mb-7 flex-wrap print:hidden">
              <button
                type="button"
                onClick={handleCopy}
                className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface-elevated px-3.5 py-1.5 text-xs font-medium text-text-secondary hover:text-text-primary hover:bg-surface-secondary transition-colors cursor-pointer"
              >
                {copied ? <Check className="h-3.5 w-3.5 text-success" /> : <Copy className="h-3.5 w-3.5" />}
                <span>{copied ? "Copied" : "Copy"}</span>
              </button>

              <button
                type="button"
                onClick={handleDownload}
                className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface-elevated px-3.5 py-1.5 text-xs font-medium text-text-secondary hover:text-text-primary hover:bg-surface-secondary transition-colors cursor-pointer"
              >
                <Download className="h-3.5 w-3.5" />
                <span>Download .md</span>
              </button>

              <ExportPdfButton title={cleanTitle} />

              <button
                type="button"
                onClick={handleShare}
                className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface-elevated px-3.5 py-1.5 text-xs font-medium text-text-secondary hover:text-text-primary hover:bg-surface-secondary transition-colors cursor-pointer"
              >
                {shared ? <Check className="h-3.5 w-3.5 text-success" /> : <Share2 className="h-3.5 w-3.5" />}
                <span>{shared ? "Link Copied" : "Share"}</span>
              </button>
            </div>

            {/* Print Header */}
            <div className="hidden print:block print-dossier-banner">
              <div className="banner-top">
                <strong>ANVESHAKA · RESEARCH REPORT</strong>
                <span>{new Date().toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" })}</span>
              </div>
              <p className="text-xl font-semibold text-gray-900 mt-1">{cleanTitle}</p>
              {metadata && (
                <div className="banner-meta">
                  <div>
                    <span>Reading Time</span>
                    {metadata.readingTimeMinutes} min ({metadata.words.toLocaleString()} words)
                  </div>
                  <div>
                    <span>Sources</span>
                    {metadata.uniqueCitations} cited
                  </div>
                </div>
              )}
            </div>

            {/* Rendered Markdown */}
            <div className="glass-bubble p-6 sm:p-10">
              <div className="prose-ledger report-content">
                <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>
                  {report.content}
                </ReactMarkdown>
              </div>
            </div>
          </article>

          {/* Sticky Outline */}
          {headings.length > 0 && (
            <aside className="hidden xl:block w-64 shrink-0 sticky top-24 print:hidden">
              <div className="glass-bubble p-4">
                <h2 className="text-xs uppercase tracking-wider text-text-muted font-semibold mb-3 px-2">
                  Outline
                </h2>
                <nav className="flex flex-col gap-1 max-h-[calc(100vh-180px)] overflow-y-auto pr-1">
                  {headings.map((h, i) => (
                    <a
                      key={`${h.id}-${i}`}
                      href={`#${h.id}`}
                      onClick={() => setActiveSection(h.id)}
                      className={`text-xs leading-snug py-1.5 px-2.5 rounded-xl transition-colors ${
                        activeSection === h.id
                          ? "bg-accent-subtle text-accent font-medium"
                          : "text-text-secondary hover:text-text-primary hover:bg-surface-secondary"
                      } ${h.level === 3 ? "ml-3 text-[11px]" : ""}`}
                    >
                      {h.text}
                    </a>
                  ))}
                </nav>
              </div>
            </aside>
          )}
        </div>
      </main>
    </div>
  );
}
