"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  AlertCircle,
  ArrowRight,
  BookOpen,
  Check,
  Compass,
  Copy,
  Download,
  ExternalLink,
  Loader2,
  RotateCcw,
  Search,
  Square,
} from "lucide-react";
import ExportPdfButton from "@/components/ExportPdfButton";
import Navbar from "@/components/Navbar";
import PipelineTracker from "@/components/PipelineTracker";
import { streamResearch } from "@/lib/api";
import type { CalmStage, CalmStageState, SSEEvent } from "@/lib/types";

const INITIAL_STAGES: CalmStageState[] = [
  { name: "Understanding", status: "pending" },
  { name: "Searching", status: "pending" },
  { name: "Verifying", status: "pending" },
  { name: "Writing", status: "pending" },
];

const CURATED_TOPICS = [
  "Compare clinical efficacy of GLP-1 agonists vs SGLT2 inhibitors",
  "Techno-economic comparison of sodium-ion vs LFP batteries",
  "Impact of algorithmic trading on market liquidity",
];

function setStageCursor(activeStage: CalmStage): CalmStageState[] {
  const order: CalmStage[] = ["Understanding", "Searching", "Verifying", "Writing"];
  const idx = order.indexOf(activeStage);
  return order.map((name, i) => ({
    name,
    status: i < idx ? "completed" : i === idx ? "active" : "pending",
  }));
}

function ResearchConsole() {
  const searchParams = useSearchParams();
  const [query, setQuery] = useState(() => searchParams.get("q") || "");
  const [isResearching, setIsResearching] = useState(false);
  const [hasStarted, setHasStarted] = useState(false);
  const [stages, setStages] = useState<CalmStageState[]>(INITIAL_STAGES);
  const [statusText, setStatusText] = useState("Ready when you are.");
  const [sourceCount, setSourceCount] = useState(0);
  const [report, setReport] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dossierId, setDossierId] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const cleanupRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    return () => {
      cleanupRef.current?.();
      cleanupRef.current = null;
    };
  }, []);

  const resetAll = useCallback(() => {
    cleanupRef.current?.();
    cleanupRef.current = null;
    setIsResearching(false);
    setHasStarted(false);
    setStages(INITIAL_STAGES);
    setStatusText("Ready when you are.");
    setSourceCount(0);
    setReport(null);
    setError(null);
    setDossierId(null);
    setQuery("");
  }, []);

  const stopResearch = useCallback(() => {
    cleanupRef.current?.();
    cleanupRef.current = null;
    setIsResearching(false);
    setStatusText("Research stopped.");
  }, []);

  const handleEvent = useCallback((event: SSEEvent) => {
    if (typeof event.source_count === "number" && event.source_count > 0) {
      setSourceCount(event.source_count);
    }

    if (event.node === "END") {
      const content = typeof event.report === "string" ? event.report.trim() : "";
      if (!content) {
        setError("Research completed but did not return a report. Please try again.");
        setStatusText("Unable to finalize report.");
        setIsResearching(false);
        return;
      }
      setReport(String(event.report));
      setDossierId(event.dossier_id || null);
      setStages(INITIAL_STAGES.map((s) => ({ ...s, status: "completed" })));
      setStatusText("Report complete.");
      return;
    }

    switch (event.node) {
      case "synthesize":
        setStages(setStageCursor("Understanding"));
        setStatusText("Breaking down your question...");
        break;
      case "decompose":
        setStages(setStageCursor("Searching"));
        setStatusText("Searching across key angles...");
        break;
      case "generate_queries":
        setStages(setStageCursor("Searching"));
        setStatusText("Searching trusted sources...");
        break;
      case "execute_searches":
        setStages(setStageCursor("Verifying"));
        setStatusText("Cross-checking retrieved sources...");
        break;
      case "extract_claims":
        setStages(setStageCursor("Verifying"));
        setStatusText("Evaluating evidence depth...");
        break;
      case "reflect": {
        const needsMore = event.verdicts?.some((v) => v.verdict === "needs_more");
        const shouldContinue = Boolean(needsMore) && event.will_continue !== false;
        if (shouldContinue) {
          setStages(setStageCursor("Searching"));
          setStatusText("Filling evidence gaps with a follow-up search...");
        } else {
          setStages(setStageCursor("Writing"));
          setStatusText("Writing your cited report...");
        }
        break;
      }
      case "report":
        setStages(INITIAL_STAGES.map((s) => ({ ...s, status: "completed" })));
        setStatusText("Finalizing report...");
        break;
      default:
        break;
    }
  }, []);

  const startResearch = useCallback(
    (targetQuery?: string) => {
      const q = (targetQuery ?? query).trim();
      if (isResearching) return;

      if (q.length < 5) {
        setError("Please enter at least 5 characters to start a research run.");
        return;
      }
      if (q.length > 1000) {
        setError("Please keep your question under 1000 characters.");
        return;
      }

      if (targetQuery !== undefined) {
        setQuery(targetQuery);
      }

      cleanupRef.current?.();
      cleanupRef.current = null;

      setHasStarted(true);
      setIsResearching(true);
      setStages(setStageCursor("Understanding"));
      setStatusText("Understanding your question...");
      setSourceCount(0);
      setReport(null);
      setError(null);
      setDossierId(null);

      cleanupRef.current = streamResearch(
        q,
        handleEvent,
        (err) => {
          setError(err);
          setIsResearching(false);
          setStatusText("Research paused due to an error.");
        },
        () => {
          setIsResearching(false);
        }
      );
    },
    [query, isResearching, handleEvent]
  );

  const handleCopyReport = async () => {
    if (!report) return;
    try {
      await navigator.clipboard.writeText(report);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = report;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const handleDownloadMarkdown = () => {
    if (!report) return;
    const blob = new Blob([report], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `anveshaka-report-${Date.now()}.md`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  return (
    <div className="flex flex-col min-h-screen bg-background text-foreground">
      <Navbar />

      <main className="flex-1 px-4 sm:px-6 lg:px-8 pt-8 pb-20 max-w-5xl mx-auto w-full">
        {/* Header */}
        <div className="mb-6 flex flex-col sm:flex-row sm:items-end justify-between gap-3 print:hidden">
          <div>
            <h1 className="font-serif text-3xl sm:text-4xl font-normal tracking-[-0.02em] text-text-primary">
              Research
            </h1>
            <p className="text-sm text-text-secondary mt-1">
              Ask a question and receive a structured, source-cited report.
            </p>
          </div>

          <Link
            href="/reports"
            className="glass-pill inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-medium text-text-secondary hover:text-text-primary transition-colors self-start sm:self-auto"
          >
            <BookOpen className="h-3.5 w-3.5" />
            <span>Library</span>
          </Link>
        </div>

        {/* Search Bubble */}
        <div className="mb-6 print:hidden">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              startResearch();
            }}
            className="glass-bubble glass-prism glass-prism-halo rounded-full p-2 flex items-center gap-2 focus-within:ring-2 focus-within:ring-accent/35"
          >
            <span className="pl-3.5 text-text-muted shrink-0">
              <Search className="h-4 w-4" />
            </span>

            <input
              type="text"
              enterKeyHint="search"
              maxLength={1000}
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                if (error) setError(null);
              }}
              disabled={isResearching}
              placeholder="What would you like to research?"
              className="flex-1 bg-transparent px-2 py-2 text-sm sm:text-base text-text-primary placeholder:text-text-muted outline-none disabled:opacity-60 min-w-0"
            />

            {isResearching ? (
              <button
                type="button"
                onClick={stopResearch}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-surface-secondary border border-border text-xs sm:text-sm font-medium text-text-primary hover:bg-error-subtle hover:text-error transition-colors cursor-pointer shrink-0"
              >
                <Square className="h-3.5 w-3.5 fill-current" />
                <span>Stop</span>
              </button>
            ) : (
              <button
                type="submit"
                disabled={!query.trim()}
                className="glass-cta inline-flex items-center gap-1.5 px-5 py-2.5 rounded-full text-xs sm:text-sm font-medium disabled:opacity-45 cursor-pointer shrink-0"
              >
                <span>Start</span>
                <ArrowRight className="h-4 w-4" />
              </button>
            )}
          </form>

          {!hasStarted && !report && (
            <div className="mt-3.5 flex items-center gap-2 flex-wrap">
              {CURATED_TOPICS.map((topic) => (
                <button
                  key={topic}
                  type="button"
                  onClick={() => startResearch(topic)}
                  className="glass-pill px-3.5 py-1.5 text-xs text-text-secondary hover:text-text-primary hover:border-accent/40 transition-all cursor-pointer"
                >
                  {topic}
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Calm Progress Capsule */}
        {(hasStarted || isResearching) && !report && (
          <div className="mb-6 print:hidden">
            <PipelineTracker
              stages={stages}
              statusText={statusText}
              sourceCount={sourceCount}
            />
          </div>
        )}

        {/* Error Pill */}
        {error && (
          <div
            role="alert"
            className="mb-6 glass-bubble border-error/30 bg-error-subtle px-5 py-4 flex items-start gap-3 text-sm text-error animate-glass-in print:hidden"
          >
            <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" />
            <div className="flex-1">{error}</div>
          </div>
        )}

        {/* Completed Report */}
        {report && (
          <div className="space-y-5 animate-glass-in">
            <div className="glass-bubble px-5 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 print:hidden">
              <div className="flex items-center gap-2.5 text-xs font-medium text-text-primary">
                <span className="h-2 w-2 rounded-full bg-success" />
                <span>Report ready</span>
                {sourceCount > 0 && (
                  <span className="text-text-muted">· {sourceCount} sources referenced</span>
                )}
              </div>

              <div className="flex items-center gap-2 flex-wrap">
                <button
                  type="button"
                  onClick={handleCopyReport}
                  className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface-elevated px-3.5 py-1.5 text-xs font-medium text-text-secondary hover:text-text-primary hover:bg-surface-secondary transition-colors cursor-pointer"
                >
                  {copied ? <Check className="h-3.5 w-3.5 text-success" /> : <Copy className="h-3.5 w-3.5" />}
                  <span>{copied ? "Copied" : "Copy"}</span>
                </button>

                <button
                  type="button"
                  onClick={handleDownloadMarkdown}
                  className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface-elevated px-3.5 py-1.5 text-xs font-medium text-text-secondary hover:text-text-primary hover:bg-surface-secondary transition-colors cursor-pointer"
                >
                  <Download className="h-3.5 w-3.5" />
                  <span>Download .md</span>
                </button>

                <ExportPdfButton title={query || "Anveshaka Research Report"} />

                {dossierId && (
                  <Link
                    href={`/report/${encodeURIComponent(dossierId)}`}
                    className="glass-cta inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium"
                  >
                    <ExternalLink className="h-3.5 w-3.5" />
                    <span>Open in Library</span>
                  </Link>
                )}

                <button
                  type="button"
                  onClick={resetAll}
                  className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface px-3.5 py-1.5 text-xs font-medium text-text-muted hover:text-text-primary transition-colors cursor-pointer"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  <span>New Research</span>
                </button>
              </div>
            </div>

            <article className="glass-bubble p-6 sm:p-10">
              <div className="hidden print:block print-dossier-banner">
                <div className="banner-top">
                  <strong>ANVESHAKA · RESEARCH REPORT</strong>
                  <span>{new Date().toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" })}</span>
                </div>
                <p className="text-xl font-semibold text-gray-900 mt-1">{query || "Research Briefing"}</p>
              </div>

              <div className="prose-ledger report-content max-w-none">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>{report}</ReactMarkdown>
              </div>
            </article>
          </div>
        )}

        {/* Calm Empty State */}
        {!hasStarted && !report && !error && (
          <div className="mt-10 glass-bubble p-10 text-center max-w-xl mx-auto">
            <div className="h-12 w-12 rounded-2xl bg-accent-subtle text-accent flex items-center justify-center mx-auto mb-4">
              <Compass className="h-6 w-6" />
            </div>
            <h2 className="text-lg font-semibold text-text-primary mb-1.5">
              Start a new investigation
            </h2>
            <p className="text-sm text-text-secondary max-w-md mx-auto">
              Enter a question above or choose a suggested topic to begin.
            </p>
          </div>
        )}
      </main>
    </div>
  );
}

export default function ResearchPage() {
  return (
    <Suspense
      fallback={
        <div className="flex flex-col min-h-screen bg-background text-foreground">
          <Navbar />
          <div className="flex-1 flex items-center justify-center p-8">
            <Loader2 className="h-7 w-7 text-accent animate-spin" />
          </div>
        </div>
      }
    >
      <ResearchConsole />
    </Suspense>
  );
}
