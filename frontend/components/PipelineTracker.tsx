"use client";

import type { CalmStageState } from "@/lib/types";
import { Check, Loader2 } from "lucide-react";

interface PipelineTrackerProps {
  stages: CalmStageState[];
  statusText?: string;
  sourceCount?: number;
}

export default function PipelineTracker({
  stages,
  statusText = "Preparing your research...",
  sourceCount = 0,
}: PipelineTrackerProps) {
  const completedCount = stages.filter((s) => s.status === "completed").length;
  const activeIndex = stages.findIndex((s) => s.status === "active");
  const progressPct =
    completedCount === stages.length
      ? 100
      : Math.max(8, Math.round(((completedCount + (activeIndex >= 0 ? 0.5 : 0)) / Math.max(1, stages.length)) * 100));

  const hasActive = activeIndex >= 0;

  return (
    <section
      className={`glass-bubble glass-prism ${hasActive ? "glass-prism-animated" : ""} p-5 sm:p-6 animate-glass-in`}
      aria-label="Research progress"
    >
      {/* Calm Header Status */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div className="flex items-center gap-2.5 min-w-0">
          {hasActive ? (
            <span className="relative flex h-2.5 w-2.5 shrink-0">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-accent opacity-50" />
              <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-accent" />
            </span>
          ) : (
            <span className="h-2.5 w-2.5 rounded-full bg-success shrink-0" />
          )}
          <p className="text-sm font-medium text-text-primary truncate">{statusText}</p>
        </div>

        {sourceCount > 0 && (
          <span className="glass-pill px-3 py-1 text-xs font-medium text-text-secondary shrink-0">
            {sourceCount} {sourceCount === 1 ? "source" : "sources"}
          </span>
        )}
      </div>

      {/* Smooth Progress Track */}
      <div className="h-1.5 w-full rounded-full bg-surface-secondary overflow-hidden mb-4">
        <div
          className="h-full rounded-full transition-all duration-500 ease-out"
          style={{
            width: `${progressPct}%`,
            background:
              "linear-gradient(90deg, rgba(103, 232, 249, 0.9), rgba(167, 139, 250, 0.9), rgba(253, 186, 116, 0.85))",
          }}
        />
      </div>

      {/* 4 Calm Phase Bubbles */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
        {stages.map((stage) => {
          const isCompleted = stage.status === "completed";
          const isActive = stage.status === "active";

          return (
            <div
              key={stage.name}
              aria-current={isActive ? "step" : undefined}
              className={`flex items-center gap-2.5 px-3.5 py-2.5 rounded-2xl border transition-all duration-300 ${
                isActive
                  ? "bg-accent-subtle border-accent/40 text-text-primary shadow-xs"
                  : isCompleted
                  ? "bg-success-subtle border-success/30 text-text-primary"
                  : "bg-surface-secondary/60 border-border-subtle text-text-muted"
              }`}
            >
              <span
                className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs ${
                  isCompleted
                    ? "bg-success text-background"
                    : isActive
                    ? "bg-surface-cta text-surface-cta-fg"
                    : "bg-surface border border-border text-text-muted"
                }`}
              >
                {isCompleted ? (
                  <Check className="h-3 w-3 stroke-[2.5]" />
                ) : isActive ? (
                  <Loader2 className="h-3 w-3 animate-spin" />
                ) : (
                  <span className="h-1.5 w-1.5 rounded-full bg-current opacity-50" />
                )}
              </span>

              <span className="text-xs font-medium truncate">{stage.name}</span>
            </div>
          );
        })}
      </div>
    </section>
  );
}
