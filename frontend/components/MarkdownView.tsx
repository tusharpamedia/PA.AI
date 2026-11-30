"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

export function MarkdownView({ markdown }: { markdown: string }) {
  return (
    <div className="markdown space-y-3 text-[15px] leading-7">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        components={{
          a: ({ children }) => <span>{children}</span>,
          code: ({ children }) => (
            <code className="rounded bg-[#efe7d8] px-1 py-0.5 text-[0.92em]">{children}</code>
          ),
          pre: ({ children }) => (
            <pre className="overflow-x-auto rounded-xl bg-[#241f1a] p-3 text-sm text-[#f6f1e6]">{children}</pre>
          ),
        }}
      >
        {markdown}
      </ReactMarkdown>
    </div>
  );
}

export function SourceLines({ markdown, activeLine }: { markdown: string; activeLine?: number }) {
  const lines = markdown.split("\n");
  return (
    <div className="overflow-x-auto rounded-xl border border-[var(--line)] bg-[#faf7f1]">
      {lines.map((line, index) => {
        const number = index + 1;
        const active = activeLine === number;
        return (
          <div
            id={`line-${number}`}
            key={number}
            className={`grid grid-cols-[3.5rem_1fr] gap-3 px-3 py-0.5 font-mono text-sm ${active ? "bg-[#d9efe9]" : ""}`}
          >
            <span className="text-right text-[var(--muted)]">{number}</span>
            <span className="whitespace-pre-wrap">{line || " "}</span>
          </div>
        );
      })}
    </div>
  );
}
