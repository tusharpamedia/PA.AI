"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { useRouter } from "next/navigation";
import { MarkdownView, SourceLines } from "@/components/MarkdownView";
import { Elapsed, Panel, StatusBadge } from "@/components/Shell";
import { ApiError, deleteDocument, documentDetail, documentSummary, errorText, retryDocument, reviewDocument } from "@/lib/api";
import type { DocumentItem, EvidenceItem, Summary, SummaryContent } from "@/lib/types";

const SECTIONS: Array<{ key: keyof SummaryContent; label: string }> = [
  { key: "key_learnings", label: "Key learnings" },
  { key: "decisions", label: "Decisions" },
  { key: "completed_work", label: "Completed work" },
  { key: "open_tasks", label: "Open tasks" },
  { key: "blockers", label: "Blockers" },
  { key: "next_steps", label: "Next steps" },
];

const EMPTY: SummaryContent = {
  overview: "",
  overview_passage_ids: [],
  key_learnings: [],
  decisions: [],
  completed_work: [],
  open_tasks: [],
  blockers: [],
  next_steps: [],
};

export default function DocumentPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const documentId = Number(params.id);
  const [doc, setDoc] = useState<DocumentItem | null>(null);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [summaryMissing, setSummaryMissing] = useState("");
  const [error, setError] = useState("");
  const [showOriginal, setShowOriginal] = useState(false);
  const [draft, setDraft] = useState<SummaryContent>(EMPTY);
  const [activeLine, setActiveLine] = useState<number | undefined>(undefined);

  async function load() {
    const current = await documentDetail(documentId);
    setDoc(current);
    try {
      const next = await documentSummary(documentId);
      setSummary(next);
      setSummaryMissing("");
      setDraft(next.display);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 404) {
        setSummary(null);
        setSummaryMissing(caught.detail);
        return;
      }
      throw caught;
    }
  }

  useEffect(() => {
    load().catch((caught) => setError(errorText(caught, "This document is unavailable.")));
  }, [documentId]);

  useEffect(() => {
    const readHash = () => {
      const match = window.location.hash.match(/^#line-(\d+)$/);
      const line = match ? Number(match[1]) : undefined;
      setActiveLine(line);
      if (match) document.getElementById(`line-${match[1]}`)?.scrollIntoView({ block: "center" });
    };
    readHash();
    window.addEventListener("hashchange", readHash);
    return () => window.removeEventListener("hashchange", readHash);
  }, [doc]);

  async function onRetry() {
    if (!doc) return;
    const started = new Date().toISOString();
    setError("");
    setDoc({ ...doc, processing_status: "pending", safe_error: "", updated_at: started });
    try {
      const result = await retryDocument(doc.id);
      setDoc(result.document);
    } catch (caught) {
      setError(errorText(caught, "Could not retry this document."));
      load().catch(() => undefined);
    }
  }

  const waiting = doc?.processing_status === "pending" || doc?.processing_status === "processing";
  useEffect(() => {
    if (!waiting) return;
    const timer = window.setInterval(() => {
      load().catch(() => undefined);
    }, 5000);
    return () => window.clearInterval(timer);
  }, [waiting, documentId]);

  function updateItem(section: keyof SummaryContent, index: number, text: string) {
    setDraft((current) => {
      const items = [...(current[section] as EvidenceItem[])];
      items[index] = { ...items[index], text };
      return { ...current, [section]: items };
    });
  }

  if (!doc && !error) return <p className="text-[var(--muted)]">Loading document…</p>;
  if (!doc) return <p className="text-[var(--clay)]">{error || "Document unavailable."}</p>;
  const content = showOriginal && summary ? summary.original : summary?.display;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link className="text-sm text-[var(--teal)]" href={`/projects/${doc.project}`}>Back to project</Link>
          <h1 className="mt-2 text-4xl">{doc.filename}</h1>
          <p className="mt-2 text-sm text-[var(--muted)]">
            Uploaded by {doc.uploader} at {new Date(doc.uploaded_at).toLocaleString()} · {doc.content_hash.slice(0, 12)}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {waiting ? <span className="text-sm tabular-nums text-[var(--muted)]"><Elapsed since={doc.updated_at || doc.uploaded_at} /></span> : null}
          <StatusBadge status={doc.processing_status} />
          {doc.processing_status === "failed" ? (
            <button className="rounded-lg border border-[var(--line)] px-3 py-1" onClick={onRetry}>Retry</button>
          ) : null}
          {doc.permissions.delete ? (
            <button
              className="rounded-lg border border-[var(--clay)] px-3 py-1 text-[var(--clay)]"
              onClick={() => deleteDocument(doc.id).then(() => router.push(`/projects/${doc.project}`))}
            >
              Delete
            </button>
          ) : null}
        </div>
      </div>
      {error ? <p className="text-[var(--clay)]">{error}</p> : null}
      {doc.safe_error ? <p className="rounded-xl bg-[#f8e6e1] px-3 py-2 text-sm text-[var(--clay)]">{doc.safe_error}</p> : null}
      {waiting ? <p className="text-sm text-[var(--muted)]">Processing is still running. This page checks again every few seconds.</p> : null}

      <Panel title="Summary">
        {summaryMissing && !summary ? <p className="text-[var(--muted)]">{summaryMissing}</p> : null}
        {summary && content ? (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <span className="rounded-full bg-[#f4ead2] px-2 py-1 text-[var(--gold)]">{summary.label}</span>
              {summary.ai_generated ? <span>Originally generated by {summary.model_name}</span> : <span>No model was used.</span>}
              {summary.reviewer ? <span>Reviewed by {summary.reviewer}</span> : <span>Unreviewed</span>}
              <button className="underline" onClick={() => setShowOriginal((value) => !value)}>
                {showOriginal ? "Show current version" : "Show original generation"}
              </button>
            </div>
            <p>{content.overview || "No overview was supported."}</p>
            {SECTIONS.map((section) => (
              <div key={section.key}>
                <h3 className="text-lg">{section.label}</h3>
                {(content[section.key] as EvidenceItem[]).length === 0 ? <p className="text-sm text-[var(--muted)]">None recorded.</p> : null}
                <ul className="list-disc space-y-2 pl-5">
                  {(content[section.key] as EvidenceItem[]).map((item, index) => (
                    <li key={`${section.key}-${index}`}>
                      <p>{item.text}</p>
                      {item.uncertainty_note ? <p className="text-sm text-[var(--gold)]">{item.uncertainty_note}</p> : null}
                      <p className="text-xs text-[var(--muted)]">{(item.source_passage_ids || []).join(", ")}</p>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
            {summary.source_references.length ? (
              <div>
                <h3 className="text-lg">Source passages</h3>
                <ul className="space-y-1 text-sm">
                  {summary.source_references.map((reference) => (
                    <li key={reference.passage_id}>
                      <a className="underline" href={`#line-${reference.start_line}`}>{reference.passage_id} · lines {reference.start_line}–{reference.end_line}</a>
                      <span className="text-[var(--muted)]"> {reference.excerpt}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </div>
        ) : null}
      </Panel>

      {summary && doc.permissions.review ? (
        <Panel title="Review">
          <p className="mb-3 text-sm text-[var(--muted)]">Corrections stay separate from the original model output.</p>
          <label className="block text-sm">
            Overview
            <textarea className="mt-1 w-full rounded-xl border border-[var(--line)] px-3 py-2" rows={3} value={draft.overview} onChange={(event) => setDraft({ ...draft, overview: event.target.value })} />
          </label>
          {SECTIONS.map((section) => (
            <div key={section.key} className="mt-3">
              <div className="flex items-center justify-between">
                <h3 className="text-lg">{section.label}</h3>
                <button
                  className="text-sm underline"
                  onClick={() => setDraft({ ...draft, [section.key]: [...(draft[section.key] as EvidenceItem[]), { text: "" }] })}
                >
                  Add
                </button>
              </div>
              {(draft[section.key] as EvidenceItem[]).map((item, index) => (
                <input
                  key={`${section.key}-${index}`}
                  className="mt-2 w-full rounded-xl border border-[var(--line)] px-3 py-2"
                  value={item.text}
                  onChange={(event) => updateItem(section.key, index, event.target.value)}
                />
              ))}
            </div>
          ))}
          <div className="mt-4 flex gap-2">
            <button
              className="rounded-xl bg-[var(--teal)] px-3 py-2 text-white"
              onClick={() => reviewDocument(doc.id, { action: "approve" }).then(setSummary).catch((caught) => setError(errorText(caught, "Review failed.")))}
            >
              Approve
            </button>
            <button
              className="rounded-xl bg-[var(--ink)] px-3 py-2 text-white"
              onClick={() => reviewDocument(doc.id, { action: "correct", corrections: draft }).then((next) => { setSummary(next); setDraft(next.display); setShowOriginal(false); }).catch((caught) => setError(errorText(caught, "Correction failed.")))}
            >
              Save correction
            </button>
          </div>
          {summary.history.length ? (
            <ul className="mt-4 space-y-1 text-sm text-[var(--muted)]">
              {summary.history.map((event) => (
                <li key={event.id}>{event.action} {event.reviewer ? `by ${event.reviewer}` : ""} · {new Date(event.created_at).toLocaleString()}</li>
              ))}
            </ul>
          ) : null}
        </Panel>
      ) : null}

      <Panel title="Rendered Markdown">
        <MarkdownView markdown={doc.markdown_text || ""} />
      </Panel>
      <Panel title="Source lines">
        <SourceLines markdown={doc.markdown_text || ""} activeLine={activeLine} />
      </Panel>
    </div>
  );
}
