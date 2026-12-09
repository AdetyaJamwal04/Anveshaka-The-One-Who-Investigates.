"use client";

import { useState, useCallback } from "react";
import { FileText, Loader2 } from "lucide-react";

interface ExportPdfButtonProps {
  title?: string;
  className?: string;
}

export default function ExportPdfButton({
  title = "Anveshaka Research Report",
  className = "inline-flex items-center gap-1.5 rounded-full border border-border bg-surface-elevated px-3.5 py-1.5 text-xs font-medium text-text-secondary hover:text-text-primary hover:bg-surface-secondary transition-colors cursor-pointer",
}: ExportPdfButtonProps) {
  const [exporting, setExporting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleExport = useCallback(async () => {
    if (exporting) return;
    setErrorMsg(null);
    setExporting(true);

    try {
      const html2pdf = (await import("html2pdf.js")).default;
      const reportEl = document.querySelector(".report-content");
      if (!reportEl) {
        setErrorMsg("No report content available to export.");
        return;
      }

      const wrapper = document.createElement("div");

      const header = document.createElement("div");
      header.innerHTML = `
        <div style="border-bottom: 2px solid #0f172a; padding-bottom: 14px; margin-bottom: 20px;">
          <div style="display: flex; justify-content: space-between; align-items: center; font-size: 9px; font-family: -apple-system, 'Segoe UI', system-ui, sans-serif; color: #64748b; text-transform: uppercase; letter-spacing: 0.1em; margin-bottom: 8px;">
            <strong style="color: #0f172a; font-weight: 700;">ANVESHAKA · RESEARCH REPORT</strong>
            <span>${new Date().toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" })}</span>
          </div>
          <h1 style="font-size: 22px; font-weight: 700; color: #0f172a; line-height: 1.3; margin: 0 0 6px 0; font-family: Georgia, 'Times New Roman', serif;">${escapeHtml(title)}</h1>
          <div style="font-size: 9px; font-family: -apple-system, 'Segoe UI', system-ui, sans-serif; color: #475569;">
            Generated ${new Date().toISOString().split("T")[0]}
          </div>
        </div>
      `;
      wrapper.appendChild(header);

      const contentClone = reportEl.cloneNode(true) as HTMLElement;
      applyPrintStyles(contentClone);
      wrapper.appendChild(contentClone);

      // Force explicit light CSS custom properties so dark-mode root classes cannot bleed in
      wrapper.style.cssText = `
        --background: #ffffff;
        --foreground: #111827;
        --surface: #f8fafc;
        --surface-elevated: #f1f5f9;
        --surface-secondary: #f1f5f9;
        --text-primary: #0f172a;
        --text-secondary: #334155;
        --text-muted: #64748b;
        --border: #cbd5e1;
        --border-subtle: #e2e8f0;
        --accent: #0071e3;
        font-family: Georgia, 'Times New Roman', serif;
        color: #111827;
        font-size: 11px;
        line-height: 1.7;
        background: #ffffff;
        padding: 0;
      `;

      const sanitizedTitle =
        title
          .replace(/[^a-zA-Z0-9\s-]/g, "")
          .trim()
          .replace(/\s+/g, "_")
          .slice(0, 60) || "report";

      await html2pdf()
        .set({
          margin: [12, 14, 12, 14],
          filename: `Anveshaka_${sanitizedTitle}.pdf`,
          image: { type: "jpeg", quality: 0.98 },
          html2canvas: {
            scale: 2,
            useCORS: true,
            letterRendering: true,
            backgroundColor: "#ffffff",
          },
          jsPDF: {
            unit: "mm",
            format: "a4",
            orientation: "portrait",
          },
          pagebreak: { mode: ["css", "legacy"] },
        })
        .from(wrapper)
        .save();
    } catch {
      setErrorMsg("PDF export failed. Please try again.");
    } finally {
      setExporting(false);
    }
  }, [exporting, title]);

  return (
    <div className="inline-flex flex-col items-start gap-1">
      <button
        onClick={handleExport}
        type="button"
        disabled={exporting}
        className={className}
        title="Export PDF"
      >
        {exporting ? (
          <Loader2 className="h-3.5 w-3.5 text-accent animate-spin" />
        ) : (
          <FileText className="h-3.5 w-3.5 text-accent" />
        )}
        <span>{exporting ? "Exporting…" : "Export PDF"}</span>
      </button>
      {errorMsg && (
        <span role="alert" className="text-[11px] text-error font-medium">
          {errorMsg}
        </span>
      )}
    </div>
  );
}

function applyPrintStyles(el: HTMLElement) {
  el.style.backgroundColor = "#ffffff";
  el.style.color = "#111827";

  el.querySelectorAll("h1").forEach((h) => {
    h.style.cssText =
      "font-family: -apple-system, 'Segoe UI', system-ui, sans-serif; font-size: 18px; font-weight: 700; color: #0f172a; margin: 22px 0 10px; padding-bottom: 4px; border-bottom: 2px solid #0f172a; line-height: 1.3; break-after: avoid;";
  });
  el.querySelectorAll("h2").forEach((h) => {
    h.style.cssText =
      "font-family: -apple-system, 'Segoe UI', system-ui, sans-serif; font-size: 15px; font-weight: 700; color: #1e3a8a; margin: 18px 0 8px; padding-bottom: 3px; border-bottom: 1px solid #cbd5e1; line-height: 1.3; break-after: avoid;";
  });
  el.querySelectorAll("h3, h4, h5, h6").forEach((h) => {
    (h as HTMLElement).style.cssText =
      "font-family: -apple-system, 'Segoe UI', system-ui, sans-serif; font-size: 12.5px; font-weight: 700; color: #1e293b; margin: 14px 0 6px; line-height: 1.3; break-after: avoid;";
  });
  el.querySelectorAll("p").forEach((p) => {
    p.style.cssText = "color: #111827; margin-bottom: 10px; line-height: 1.7; font-size: 11px;";
  });
  el.querySelectorAll("ul, ol").forEach((list) => {
    (list as HTMLElement).style.cssText =
      "color: #111827; margin: 6px 0 12px 18px; padding: 0; font-size: 11px;";
  });
  el.querySelectorAll("li").forEach((li) => {
    li.style.cssText = "margin-bottom: 4px; line-height: 1.65; font-size: 11px;";
  });
  el.querySelectorAll("strong").forEach((s) => {
    s.style.cssText = "font-weight: 700; color: #0f172a;";
  });
  el.querySelectorAll("em").forEach((em) => {
    (em as HTMLElement).style.cssText = "font-style: italic; color: #111827;";
  });
  el.querySelectorAll("del").forEach((del) => {
    (del as HTMLElement).style.cssText = "text-decoration: line-through; color: #64748b;";
  });
  el.querySelectorAll("sub, sup").forEach((node) => {
    (node as HTMLElement).style.cssText = "font-size: 8.5px; line-height: 0;";
  });
  el.querySelectorAll("blockquote").forEach((bq) => {
    (bq as HTMLElement).style.cssText =
      "border-left: 3px solid #0071e3; background-color: #f8fafc; color: #334155; padding: 8px 14px; margin: 12px 0; font-style: italic; font-size: 10.5px;";
  });
  el.querySelectorAll("table").forEach((t) => {
    (t as HTMLElement).style.cssText =
      "width: 100%; border-collapse: collapse; margin: 14px 0; font-size: 10px; font-family: -apple-system, 'Segoe UI', system-ui, sans-serif;";
  });
  el.querySelectorAll("th").forEach((th) => {
    (th as HTMLElement).style.cssText =
      "background-color: #f1f5f9; color: #0f172a; font-weight: 700; border: 1px solid #94a3b8; padding: 6px 8px; text-align: left; font-size: 10px;";
  });
  el.querySelectorAll("td").forEach((td) => {
    (td as HTMLElement).style.cssText =
      "color: #1e293b; border: 1px solid #cbd5e1; padding: 5px 8px; vertical-align: top; font-size: 10px;";
  });
  el.querySelectorAll("tr").forEach((tr) => {
    (tr as HTMLElement).style.breakInside = "avoid";
  });
  el.querySelectorAll("pre").forEach((pre) => {
    (pre as HTMLElement).style.cssText =
      "background-color: #f8fafc; border: 1px solid #cbd5e1; border-radius: 4px; padding: 10px 12px; font-size: 9px; font-family: monospace; margin: 12px 0; white-space: pre-wrap; word-break: break-word;";
  });
  el.querySelectorAll("code").forEach((code) => {
    (code as HTMLElement).style.cssText =
      "font-family: monospace; background-color: #f1f5f9; color: #0f172a; font-size: 9.5px; padding: 1px 4px; border-radius: 3px;";
  });
  el.querySelectorAll("pre > code").forEach((code) => {
    (code as HTMLElement).style.cssText =
      "font-family: monospace; background-color: transparent; color: #0f172a; font-size: 9px; padding: 0; border-radius: 0;";
  });
  el.querySelectorAll("img").forEach((img) => {
    (img as HTMLElement).style.cssText = "max-width: 100%; height: auto;";
  });
  el.querySelectorAll("a").forEach((a) => {
    a.style.cssText = "color: #0071e3; text-decoration: underline; word-break: break-all;";
  });
  el.querySelectorAll("hr").forEach((hr) => {
    (hr as HTMLElement).style.cssText = "border: none; border-top: 1px solid #e2e8f0; margin: 16px 0;";
  });
  el.classList.remove("dark");
}

function escapeHtml(str: string): string {
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}
