"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, ArrowUpRight, BookOpen, Search } from "lucide-react";
import Navbar from "@/components/Navbar";
import { listReports } from "@/lib/api";
import { formatReportDate, formatReportTitle } from "@/lib/format";
import type { ReportSummary } from "@/lib/types";

const SAMPLE_PROMPTS = [
  "GLP-1 vs SGLT2 inhibitors clinical efficacy",
  "Sodium-ion vs LFP batteries for grid storage",
  "Algorithmic trading and equity market liquidity",
];

const CALM_FLOW_STEPS = [
  { label: "Understanding", state: "completed" as const },
  { label: "Searching", state: "completed" as const },
  { label: "Verifying", state: "active" as const },
  { label: "Writing", state: "pending" as const },
];

export default function LandingPage() {
  const router = useRouter();
  const [inquiry, setInquiry] = useState("");
  const [validationError, setValidationError] = useState<string | null>(null);
  const [recentReports, setRecentReports] = useState<ReportSummary[]>([]);
  const [totalReportsCount, setTotalReportsCount] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    listReports(controller.signal)
      .then((data) => {
        if (controller.signal.aborted) return;
        setTotalReportsCount(data.length);
        setRecentReports(data.slice(0, 2));
      })
      .catch(() => {
        // Silently ignore when aborted or backend is offline on landing
      });
    return () => {
      controller.abort();
    };
  }, []);

  const handleLaunch = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = inquiry.trim();
    if (!trimmed) {
      router.push("/research");
      return;
    }
    if (trimmed.length < 5) {
      setValidationError("Please enter at least 5 characters.");
      return;
    }
    if (trimmed.length > 1000) {
      setValidationError("Please keep your question under 1000 characters.");
      return;
    }
    setValidationError(null);
    router.push(`/research?q=${encodeURIComponent(trimmed)}`);
  };

  const featuredReport = recentReports[0];
  const secondaryReport = recentReports[1];

  return (
    <div className="flex flex-col min-h-screen bg-background text-foreground">
      <Navbar />

      <main className="flex-1">
        {/* Hero & Prism Search Capsule */}
        <section className="px-4 sm:px-6 lg:px-8 pt-12 sm:pt-18 pb-12 max-w-4xl mx-auto text-center animate-glass-in">
          <h1 className="font-serif font-normal text-4xl sm:text-5xl lg:text-[3.5rem] tracking-[-0.02em] text-text-primary leading-[1.08]">
            Explore ideas with precision
          </h1>

          <p className="mt-4 text-sm sm:text-base text-text-secondary max-w-xl mx-auto leading-relaxed">
            Ask a complex question and receive a calm, source-backed briefing built from cross-checked evidence.
          </p>

          <div className="mt-8 max-w-2xl mx-auto">
            <form
              onSubmit={handleLaunch}
              className="glass-bubble glass-prism glass-prism-halo rounded-full p-2 flex items-center gap-2 focus-within:ring-2 focus-within:ring-accent/35"
            >
              <span className="pl-3.5 text-text-muted shrink-0">
                <Search className="h-4 w-4" />
              </span>
              <input
                type="text"
                maxLength={1000}
                value={inquiry}
                onChange={(e) => {
                  setInquiry(e.target.value);
                  if (validationError) setValidationError(null);
                }}
                placeholder="Ask a question or compare two topics..."
                className="flex-1 bg-transparent px-2 py-2 text-sm sm:text-base text-text-primary placeholder:text-text-muted outline-none min-w-0"
              />
              <button
                type="submit"
                className="glass-cta inline-flex items-center gap-1.5 px-5 py-2.5 rounded-full text-xs sm:text-sm font-medium shrink-0 cursor-pointer"
              >
                <span>Research</span>
                <ArrowRight className="h-4 w-4" />
              </button>
            </form>

            {validationError && (
              <p role="alert" className="mt-2.5 text-xs text-error font-medium">
                {validationError}
              </p>
            )}

            <div className="mt-4 flex items-center justify-center gap-2 flex-wrap">
              {SAMPLE_PROMPTS.map((topic) => (
                <button
                  key={topic}
                  type="button"
                  onClick={() => router.push(`/research?q=${encodeURIComponent(topic)}`)}
                  className="glass-pill px-3.5 py-1.5 text-xs text-text-secondary hover:text-text-primary hover:border-accent/40 transition-all cursor-pointer"
                >
                  {topic}
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* Asymmetrical Editorial Bento */}
        <section className="px-4 sm:px-6 lg:px-8 pb-16 max-w-5xl mx-auto animate-glass-in">
          {totalReportsCount > 2 && (
            <div className="flex items-center justify-between mb-4">
              <span className="text-xs font-medium tracking-wide uppercase text-text-muted">
                Recent Briefings
              </span>
              <Link
                href="/reports"
                className="glass-pill inline-flex items-center gap-1 px-3.5 py-1.5 text-xs font-medium text-accent hover:border-accent/40 transition-colors"
              >
                <span>View all ({totalReportsCount})</span>
                <ArrowUpRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
            {/* Left Featured Card (Tall Asymmetric Anchor) */}
            {featuredReport ? (
              <Link
                href={`/report/${encodeURIComponent(featuredReport.filename)}`}
                className="lg:col-span-7 glass-bubble glass-bubble-interactive p-6 sm:p-8 flex flex-col justify-between gap-6 min-h-[260px]"
              >
                <div>
                  <div className="flex flex-wrap items-center gap-2 mb-4">
                    <span className="glass-pill px-3 py-1 text-[11px] font-medium text-text-secondary">
                      {formatReportDate(featuredReport.modified)}
                    </span>
                    {featuredReport.read_time_minutes && (
                      <span className="glass-pill px-3 py-1 text-[11px] font-medium text-text-muted">
                        {featuredReport.read_time_minutes} min read
                      </span>
                    )}
                    {featuredReport.sources_count && (
                      <span className="glass-pill px-3 py-1 text-[11px] font-medium text-text-muted">
                        {featuredReport.sources_count} sources
                      </span>
                    )}
                  </div>

                  <h2 className="font-serif font-normal text-2xl sm:text-[1.75rem] leading-[1.2] text-text-primary line-clamp-3">
                    {featuredReport.query || formatReportTitle(featuredReport.filename)}
                  </h2>

                  <p className="mt-3 text-sm text-text-secondary leading-relaxed line-clamp-2">
                    {featuredReport.intent
                      ? `${featuredReport.intent} · Synthesized from independent web sources with verified citations.`
                      : "Synthesized briefing organized with structured headings, inline citations, and export-ready formatting."}
                  </p>
                </div>

                <div className="pt-4 border-t border-border-subtle flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <span className="rounded-full bg-accent-subtle px-3 py-1 text-[11px] font-medium text-accent">
                      Cited briefing
                    </span>
                    <span className="rounded-full bg-surface-secondary px-3 py-1 text-[11px] font-medium text-text-secondary">
                      PDF &amp; Markdown
                    </span>
                  </div>
                  <span className="inline-flex items-center gap-1 text-xs font-medium text-accent shrink-0">
                    <span>Read report</span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </span>
                </div>
              </Link>
            ) : (
              <Link
                href="/research"
                className="lg:col-span-7 glass-bubble glass-bubble-interactive p-6 sm:p-8 flex flex-col justify-between gap-6 min-h-[260px]"
              >
                <div>
                  <span className="glass-pill inline-block px-3 py-1 text-[11px] font-medium text-accent mb-4">
                    Editorial Briefings
                  </span>
                  <h2 className="font-serif font-normal text-2xl sm:text-[1.75rem] leading-[1.2] text-text-primary">
                    Multi-angle investigation built for careful reading
                  </h2>
                  <p className="mt-3 text-sm text-text-secondary leading-relaxed max-w-lg">
                    Anveshaka breaks open-ended questions into focused angles, gathers independent sources, checks for blind spots, and writes a clear cited report.
                  </p>
                </div>

                <div className="pt-4 border-t border-border-subtle flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <span className="rounded-full bg-accent-subtle px-3 py-1 text-[11px] font-medium text-accent">
                      Cross-checked
                    </span>
                    <span className="rounded-full bg-surface-secondary px-3 py-1 text-[11px] font-medium text-text-secondary">
                      Clean export
                    </span>
                  </div>
                  <span className="inline-flex items-center gap-1 text-xs font-medium text-accent shrink-0">
                    <span>Start researching</span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </span>
                </div>
              </Link>
            )}

            {/* Right Asymmetric Stack */}
            <div className="lg:col-span-5 flex flex-col gap-5">
              {/* Top Right: Calm Research Flow Preview */}
              <div className="glass-bubble glass-prism p-5 sm:p-6 flex flex-col justify-between">
                <div className="flex items-center justify-between gap-2 mb-4">
                  <h2 className="font-serif font-normal text-xl text-text-primary">
                    Calm Research Flow
                  </h2>
                  <span className="text-[11px] font-medium text-text-muted">4 quiet stages</span>
                </div>

                <div className="h-1.5 w-full rounded-full bg-surface-secondary overflow-hidden mb-3.5">
                  <div
                    className="h-full w-3/4 rounded-full"
                    style={{
                      background:
                        "linear-gradient(90deg, rgba(103, 232, 249, 0.85), rgba(167, 139, 250, 0.85), rgba(253, 186, 116, 0.8))",
                    }}
                  />
                </div>

                <div className="flex items-center justify-between gap-1 text-[11px]">
                  {CALM_FLOW_STEPS.map((step) => (
                    <span
                      key={step.label}
                      className={
                        step.state === "active"
                          ? "font-medium text-accent"
                          : step.state === "completed"
                          ? "text-text-primary"
                          : "text-text-muted"
                      }
                    >
                      {step.label}
                    </span>
                  ))}
                </div>
              </div>

              {/* Bottom Right: Secondary Saved Report or Library Entry */}
              {secondaryReport ? (
                <Link
                  href={`/report/${encodeURIComponent(secondaryReport.filename)}`}
                  className="flex-1 glass-bubble glass-bubble-interactive p-5 sm:p-6 flex flex-col justify-between gap-4"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2 mb-2.5">
                      <span className="glass-pill px-2.5 py-0.5 text-[11px] text-text-muted">
                        {formatReportDate(secondaryReport.modified)}
                      </span>
                      {secondaryReport.read_time_minutes && (
                        <span className="text-[11px] text-text-muted">
                          {secondaryReport.read_time_minutes} min read
                        </span>
                      )}
                    </div>
                    <h3 className="font-serif font-normal text-lg sm:text-xl leading-snug text-text-primary line-clamp-2">
                      {secondaryReport.query || formatReportTitle(secondaryReport.filename)}
                    </h3>
                  </div>

                  <div className="flex items-center justify-between text-xs font-medium text-accent pt-2 border-t border-border-subtle">
                    <span>Read report</span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </div>
                </Link>
              ) : (
                <Link
                  href="/reports"
                  className="flex-1 glass-bubble glass-bubble-interactive p-5 sm:p-6 flex flex-col justify-between gap-4"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <span className="text-[11px] font-medium text-text-muted block mb-1.5">
                        Saved Archive
                      </span>
                      <h3 className="font-serif font-normal text-xl text-text-primary">
                        Research Library
                      </h3>
                      <p className="mt-1.5 text-xs text-text-secondary leading-relaxed">
                        Browse completed reports with outline navigation, Markdown downloads, and PDF export.
                      </p>
                    </div>
                    <span className="h-9 w-9 rounded-full bg-surface-secondary border border-border-subtle flex items-center justify-center text-accent shrink-0">
                      <BookOpen className="h-4 w-4" />
                    </span>
                  </div>

                  <div className="flex items-center justify-between text-xs font-medium text-accent pt-2 border-t border-border-subtle">
                    <span>Open library</span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </div>
                </Link>
              )}
            </div>
          </div>
        </section>
      </main>

      <footer className="px-4 sm:px-6 lg:px-8 py-7 mt-auto border-t border-border-subtle">
        <div className="max-w-5xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-text-muted">
          <span>Anveshaka · Calm cited research</span>
          <div className="flex items-center gap-5">
            <Link href="/research" className="hover:text-text-primary transition-colors">
              Research
            </Link>
            <Link href="/reports" className="hover:text-text-primary transition-colors">
              Library
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
