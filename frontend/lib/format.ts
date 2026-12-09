export interface HeadingEntry {
  id: string;
  text: string;
  level: number;
}

export function formatReportTitle(filename: string): string {
  return filename
    .replace(/\.md$/i, "")
    .replace(/_\d{8}_\d{6}$/, "")
    .replace(/_/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

export function formatReportDate(timestampStr: string): string {
  const trimmed = (timestampStr || "").trim();
  if (!trimmed) return "Archived";

  const ms = /^\d+(\.\d+)?$/.test(trimmed)
    ? Number(trimmed) * 1000
    : Date.parse(trimmed);

  if (Number.isNaN(ms)) return "Archived";

  return new Date(ms).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function stripInlineMarkdown(raw: string): string {
  return raw
    .replace(/!\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/[`*_~]/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

export function slugifyHeading(text: string): string {
  const clean = stripInlineMarkdown(text)
    .toLowerCase()
    .replace(/[^\w\s-]/g, "")
    .trim()
    .replace(/\s+/g, "-");
  return clean || "section";
}

function scanMarkdownHeadings(markdown: string): Array<HeadingEntry & { line: number }> {
  if (!markdown) return [];
  const headings: Array<HeadingEntry & { line: number }> = [];
  const seenIds = new Map<string, number>();
  let inFence = false;

  const lines = markdown.split(/\r?\n/);
  for (let idx = 0; idx < lines.length; idx++) {
    const line = lines[idx];
    if (/^\s*```/.test(line) || /^\s*~~~/.test(line)) {
      inFence = !inFence;
      continue;
    }
    if (inFence) continue;

    const match = line.match(/^(#{1,3})\s+(.+?)(?:\s+#+)?\s*$/);
    if (!match) continue;

    const level = match[1].length;
    const text = stripInlineMarkdown(match[2]);
    if (!text) continue;

    const baseId = slugifyHeading(text);
    const count = (seenIds.get(baseId) ?? 0) + 1;
    seenIds.set(baseId, count);
    const id = count === 1 ? baseId : `${baseId}-${count}`;

    headings.push({ id, text, level, line: idx + 1 });
  }

  return headings;
}

export function extractMarkdownHeadings(markdown: string): HeadingEntry[] {
  return scanMarkdownHeadings(markdown).map(({ id, text, level }) => ({ id, text, level }));
}

export function mapHeadingLinesToIds(markdown: string): Map<number, string> {
  const map = new Map<number, string>();
  for (const h of scanMarkdownHeadings(markdown)) {
    map.set(h.line, h.id);
  }
  return map;
}
