import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

/**
 * Stabilizes incomplete Markdown tables while streaming so raw `| col | col |`
 * lines do not flash as malformed pipe syntax before the separator row arrives.
 */
export function stabilizeStreamingMarkdown(raw: string, streaming = false): string {
  if (!raw) return "";
  if (!streaming) return raw;
  const lines = raw.split(/\r?\n/);
  const out: string[] = [];
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const trimmed = line.trim();
    const isPipeRow = trimmed.startsWith("|") && trimmed.split("|").length >= 3;
    const isSepRow = /^\|(?:\s*:?-+:?\s*\|)+$/.test(trimmed);
    const prev = i > 0 ? lines[i - 1].trim() : "";
    const next = i + 1 < lines.length ? lines[i + 1].trim() : "";
    const prevIsTable = prev.startsWith("|") && prev.split("|").length >= 3;
    const nextIsSep = /^\|(?:\s*:?-+:?\s*\|)+$/.test(next);

    if (isPipeRow && !isSepRow && !prevIsTable && !nextIsSep && i === lines.length - 1) {
      // Hold back an unfinished trailing single pipe row until the separator row arrives.
      continue;
    }
    if (isSepRow && i === lines.length - 1) {
      out.push(line);
      continue;
    }
    out.push(line);
  }
  return out.join("\n");
}

const MARKDOWN_COMPONENTS: Components = {
  table: ({ children }) => (
    <div className="my-2 w-full overflow-x-auto rounded-xl border border-line bg-cream/30">
      <table className="w-full min-w-[280px] border-collapse text-left text-xs">
        {children}
      </table>
    </div>
  ),
  thead: ({ children }) => (
    <thead className="bg-cream/80 text-[11px] font-semibold uppercase tracking-wide text-ink-muted">
      {children}
    </thead>
  ),
  th: ({ children }) => (
    <th className="border-b border-line px-3 py-2 font-semibold text-ink whitespace-nowrap">
      {children}
    </th>
  ),
  td: ({ children }) => (
    <td className="border-b border-line/60 px-3 py-2 text-ink align-top break-words">
      {children}
    </td>
  ),
  tr: ({ children }) => <tr className="last:[&>td]:border-b-0">{children}</tr>,
  p: ({ children }) => <p className="my-1.5 leading-relaxed break-words">{children}</p>,
  ul: ({ children }) => <ul className="my-1.5 list-disc space-y-1 pl-5 break-words">{children}</ul>,
  ol: ({ children }) => <ol className="my-1.5 list-decimal space-y-1 pl-5 break-words">{children}</ol>,
  h1: ({ children }) => <h3 className="mt-2 mb-1 text-sm font-bold text-ink">{children}</h3>,
  h2: ({ children }) => <h3 className="mt-2 mb-1 text-sm font-bold text-ink">{children}</h3>,
  h3: ({ children }) => <h4 className="mt-2 mb-1 text-xs font-bold uppercase tracking-wide text-ink-muted">{children}</h4>,
  a: ({ href, children }) => {
    const safeHref = href && /^(https?:\/\/|\/)/i.test(href) ? href : undefined;
    if (!safeHref) return <span>{children}</span>;
    const isExternal = /^https?:\/\//i.test(safeHref);
    return (
      <a
        href={safeHref}
        target={isExternal ? "_blank" : undefined}
        rel={isExternal ? "noopener noreferrer nofollow" : undefined}
        className="font-medium text-brand-600 underline underline-offset-2 hover:text-brand-700"
      >
        {children}
      </a>
    );
  },
  code: ({ children }) => (
    <code className="rounded bg-cream px-1 py-0.5 font-mono text-[11px] text-ink break-words">
      {children}
    </code>
  ),
};

/**
 * Customer-safe Markdown renderer with GFM tables enabled and zero raw HTML execution.
 */
export function SafeMarkdown({
  content,
  streaming = false,
}: {
  content: string;
  streaming?: boolean;
}) {
  const prepared = stabilizeStreamingMarkdown(content, streaming);
  return (
    <div className="min-w-0 max-w-full text-sm text-ink break-words">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={MARKDOWN_COMPONENTS}>
        {prepared}
      </ReactMarkdown>
    </div>
  );
}
