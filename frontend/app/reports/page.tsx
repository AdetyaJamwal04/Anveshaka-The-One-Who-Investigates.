"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowUpRight,
  Clock,
  Download,
  FileText,
  HardDrive,
  RefreshCw,
  Search,
} from "lucide-react";
import Navbar from "@/components/Navbar";
import { listReports } from "@/lib/api";
import { formatReportDate, formatReportTitle } from "@/lib/format";
import type { ReportSummary } from "@/lib/types";

export default function ReportsArchivePage() {
  const [reports, setReports] = useState<ReportSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const refreshAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    listReports(controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) {
          setReports(data);
          setLoading(false);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setError("Unable to reach the report library right now.");
          setLoading(false);
        }
      });
    return () => {
      controller.abort();
      refreshAbortRef.current?.abort();
    };
  }, []);

  const handleRefresh = async () => {
    refreshAbortRef.current?.abort();
    const controller = new AbortController();
    refreshAbortRef.current = controller;
    setLoading(true);
    setError(null);
    try {
      const data = await listReports(controller.signal);
      if (!controller.signal.aborted) {
        setReports(data);
      }
    } catch {
      if (!controller.signal.aborted) {
        setError("Unable to reach the report library right now.");
      }
    } finally {
      if (!controller.signal.aborted) {
        setLoading(false);
      }
    }
  };

  const filteredReports = useMemo(() => {
    const trimmed = searchQuery.trim();
    if (!trimmed) return reports;
    const q = trimmed.toLowerCase();
    return reports.filter(
      (r) =>
        (r.query || "").toLowerCase().includes(q) ||
        r.filename.toLowerCase().includes(q) ||
        formatReportTitle(r.filename).toLowerCase().includes(q)
    );
  }, [reports, searchQuery]);

  return (
    <div className="flex flex-col min-h-screen bg-background text-foreground">
      <Navbar />

      <main className="flex-1 px-4 sm:px-6 lg:px-8 pt-8 pb-20 max-w-6xl mx-auto w-full">
        <div className="mb-8 flex flex-col md:flex-row md:items-end justify-between gap-4">
          <div>
            <h1 className="font-serif text-3xl sm:text-4xl font-normal tracking-[-0.02em] text-text-primary">
              Library
            </h1>
            <p className="mt-1.5 text-sm sm:text-base text-text-secondary max-w-2xl">
              Your saved research reports, ready to revisit or export.
            </p>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={handleRefresh}
              disabled={loading}
              className="glass-pill inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium text-text-secondary hover:text-text-primary transition-colors disabled:opacity-50 cursor-pointer"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              <span>Refresh</span>
            </button>
            <Link
              href="/research"
              className="glass-cta inline-flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-medium"
            >
              <span>New Research</span>
              <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        </div>

        {/* Search Pill */}
        <div className="mb-8 max-w-md">
          <div className="glass-pill px-3.5 py-2 flex items-center gap-2.5 focus-within:ring-2 focus-within:ring-accent/30">
            <Search className="h-4 w-4 text-text-muted shrink-0" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search reports..."
              className="flex-1 bg-transparent text-sm text-text-primary placeholder:text-text-muted outline-none min-w-0"
            />
          </div>
        </div>

        {loading ? (
          <div className="py-20 flex flex-col items-center justify-center text-center">
            <div className="h-7 w-7 rounded-full border-2 border-accent border-t-transparent animate-spin mb-3" />
            <span className="text-sm text-text-muted">Loading library...</span>
          </div>
        ) : error ? (
          <div role="alert" className="glass-bubble border-error/30 bg-error-subtle p-7 text-center max-w-lg mx-auto">
            <AlertCircle className="h-8 w-8 text-error mx-auto mb-3" />
            <h2 className="text-base font-semibold text-text-primary mb-1">
              Library Unavailable
            </h2>
            <p className="text-sm text-text-secondary mb-5">{error}</p>
            <button
              type="button"
              onClick={handleRefresh}
              className="glass-pill px-4 py-2 text-xs font-medium text-text-primary hover:border-accent/40 cursor-pointer"
            >
              Try Again
            </button>
          </div>
        ) : filteredReports.length === 0 ? (
          <div className="glass-bubble p-12 text-center max-w-lg mx-auto">
            <FileText className="h-10 w-10 text-text-muted mx-auto mb-3 opacity-60" />
            <h2 className="text-base font-semibold text-text-primary mb-1">
              {searchQuery ? "No matching reports" : "No saved reports yet"}
            </h2>
            <p className="text-sm text-text-secondary mb-6">
              {searchQuery
                ? `No reports matched "${searchQuery}".`
                : "Start a research run to save your first report here."}
            </p>
            {!searchQuery && (
              <Link
                href="/research"
                className="glass-cta inline-flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-medium"
              >
                <span>Start Research</span>
                <ArrowUpRight className="h-3.5 w-3.5" />
              </Link>
            )}
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5 animate-glass-in">
            {filteredReports.map((report) => {
              const displayTitle = report.query || formatReportTitle(report.filename);
              const dateStr = formatReportDate(report.modified);
              const kbSize = (report.size_bytes / 1024).toFixed(1);

              return (
                <article
                  key={report.filename}
                  className="glass-bubble glass-bubble-interactive p-5 flex flex-col justify-between gap-4"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2 mb-3 text-xs text-text-muted">
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3 w-3" />
                        {dateStr}
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <HardDrive className="h-3 w-3" />
                        {kbSize} KB
                      </span>
                    </div>

                    <h2 className="text-base font-semibold text-text-primary leading-snug line-clamp-2 mb-3">
                      {displayTitle}
                    </h2>

                    {report.sources_count !== undefined && report.sources_count > 0 && (
                      <div className="flex items-center gap-2 flex-wrap text-[11px] text-text-secondary">
                        <span className="px-2.5 py-0.5 rounded-full bg-surface-secondary border border-border-subtle">
                          {report.sources_count} sources
                        </span>
                        {report.read_time_minutes !== undefined && (
                          <span className="px-2.5 py-0.5 rounded-full bg-surface-secondary border border-border-subtle">
                            {report.read_time_minutes} min read
                          </span>
                        )}
                      </div>
                    )}
                  </div>

                  <div className="pt-3 border-t border-border-subtle flex items-center justify-between">
                    <Link
                      href={`/report/${encodeURIComponent(report.filename)}`}
                      className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline underline-offset-4"
                    >
                      <span>Read</span>
                      <ArrowUpRight className="h-3.5 w-3.5" />
                    </Link>

                    <a
                      href={`/api/reports/${encodeURIComponent(report.filename)}?raw=1`}
                      download={report.filename}
                      className="inline-flex items-center gap-1 text-xs text-text-muted hover:text-text-primary transition-colors px-2 py-1 rounded-full hover:bg-surface-secondary"
                      title="Download Markdown"
                    >
                      <Download className="h-3.5 w-3.5" />
                      <span>MD</span>
                    </a>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </main>
    </div>
  );
}
