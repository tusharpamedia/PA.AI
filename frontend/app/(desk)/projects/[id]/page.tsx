"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { AnswerPoints } from "@/components/AnswerText";
import { Elapsed, Panel, StatusBadge, useAiSettings } from "@/components/Shell";
import {
  addMember,
  ask,
  deleteProject,
  documents,
  errorText,
  members,
  project,
  removeMember,
  retryDocument,
} from "@/lib/api";
import type { Answer, DocumentItem, Membership, Project } from "@/lib/types";

export default function ProjectDetailPage() {
  const router = useRouter();
  const params = useParams<{ id: string }>();
  const projectId = Number(params.id);
  const [item, setItem] = useState<Project | null>(null);
  const [docs, setDocs] = useState<DocumentItem[] | null>(null);
  const [people, setPeople] = useState<Membership[]>([]);
  const [username, setUsername] = useState("");
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const ai = useAiSettings();
  const selected = ai?.choices.find((choice) => choice.id === ai.provider);
  const providerLabel = selected ? `${selected.label}${selected.model ? ` (${selected.model})` : ""}` : "Claude Sonnet 5";

  async function load() {
    const [current, page, memberPage] = await Promise.all([
      project(projectId),
      documents(projectId),
      members(projectId),
    ]);
    setItem(current);
    setDocs(page.results);
    setPeople(memberPage.results);
  }

  useEffect(() => {
    if (!Number.isFinite(projectId)) return;
    load().catch((caught) => setError(errorText(caught, "This project is unavailable.")));
  }, [projectId]);

  const waiting = docs?.some((doc) => doc.processing_status === "pending" || doc.processing_status === "processing");
  useEffect(() => {
    if (!waiting) return;
    const timer = window.setInterval(() => {
      documents(projectId).then((page) => setDocs(page.results)).catch(() => undefined);
    }, 5000);
    return () => window.clearInterval(timer);
  }, [waiting, projectId]);

  async function onRetry(id: number) {
    const started = new Date().toISOString();
    setError("");
    setDocs((current) =>
      current?.map((doc) =>
        doc.id === id ? { ...doc, processing_status: "pending", safe_error: "", updated_at: started } : doc,
      ) ?? current,
    );
    try {
      const result = await retryDocument(id);
      setDocs((current) => current?.map((doc) => (doc.id === id ? { ...doc, ...result.document } : doc)) ?? current);
    } catch (caught) {
      setError(errorText(caught, "Could not retry this document."));
      documents(projectId).then((page) => setDocs(page.results)).catch(() => undefined);
    }
  }

  async function onAsk(event: FormEvent) {
    event.preventDefault();
    setBusy("ask");
    setError("");
    setAnswer(null);
    try {
      setAnswer(await ask(projectId, question));
    } catch (caught) {
      setError(errorText(caught, "Answering is unavailable."));
    } finally {
      setBusy("");
    }
  }

  async function onAddMember(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      await addMember(projectId, username);
      setUsername("");
      await load();
    } catch (caught) {
      setError(errorText(caught, "Could not add that member."));
    }
  }

  if (!item && !error) return <p className="text-[var(--muted)]">Loading project…</p>;
  if (!item) return <p className="text-[var(--clay)]">{error || "Project unavailable."}</p>;

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs uppercase tracking-[0.16em] text-[var(--teal)]">Project</p>
        <h1 className="text-4xl">{item.name}</h1>
        <p className="mt-3 max-w-3xl line-clamp-4 leading-6">{item.summary_excerpt}</p>
        {item.permissions.delete ? (
          <button
            className="mt-3 text-sm text-[var(--clay)]"
            onClick={() => {
              deleteProject(projectId)
                .then(() => router.push("/projects"))
                .catch((caught) => setError(errorText(caught, "Could not delete this project.")));
            }}
          >
            Delete project
          </button>
        ) : null}
      </div>
      {error ? <p className="rounded-xl bg-[#f8e6e1] px-3 py-2 text-sm text-[var(--clay)]">{error}</p> : null}

      <Panel title="Ask this project">
          <form className="space-y-2" onSubmit={onAsk}>
            <textarea className="w-full rounded-xl border border-[var(--line)] px-3 py-2" rows={4} value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Ask about the uploaded notes" />
            <button className="rounded-xl bg-[var(--ink)] px-3 py-2 text-white" type="submit">{busy === "ask" ? "Asking…" : "Ask"}</button>
          </form>
          <p className="mt-2 text-xs text-[var(--muted)]">
            Keyword retrieval selects the passages. {providerLabel} answers from that evidence only.
          </p>
          {answer ? (
            <div className="mt-4 space-y-3">
              <AnswerPoints text={answer.answer} />
              {answer.insufficient_evidence ? <p className="text-sm text-[var(--gold)]">Insufficient evidence in the uploaded material.</p> : null}
              <ul className="space-y-2 text-sm">
                {answer.citations.map((citation) => (
                  <li key={citation.passage_id}>
                    <Link className="underline" href={`/documents/${citation.document_id}#line-${citation.start_line}`}>
                      {citation.filename} · {citation.passage_id} · lines {citation.start_line}–{citation.end_line}
                    </Link>
                    <p className="text-[var(--muted)]">{citation.excerpt}</p>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </Panel>

      <div className="grid gap-4 lg:grid-cols-[1.2fr_0.8fr]">
        <Panel title="Upload">
          <p className="text-sm text-[var(--muted)]">Add Markdown on the upload page. New summaries use {providerLabel}.</p>
          <Link className="mt-3 inline-block rounded-xl bg-[var(--teal)] px-4 py-2 text-white" href={`/upload?project=${projectId}`}>
            Upload a file
          </Link>
        </Panel>
        <Panel title="Members">
          <ul className="space-y-2 text-sm">
            {people.map((person) => (
              <li key={person.id} className="flex items-center justify-between gap-3">
                <span>{person.username} · {person.role}</span>
                {item.permissions.manage_members && person.role !== "owner" ? (
                  <button className="text-[var(--clay)]" onClick={() => removeMember(projectId, person.user_id).then(load)}>
                    Remove
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
          {item.permissions.manage_members ? (
            <form className="mt-4 flex gap-2" onSubmit={onAddMember}>
              <input className="flex-1 rounded-xl border border-[var(--line)] px-3 py-2" placeholder="username" value={username} onChange={(event) => setUsername(event.target.value)} />
              <button className="rounded-xl bg-[var(--ink)] px-3 py-2 text-white" type="submit">Add</button>
            </form>
          ) : <p className="mt-3 text-sm text-[var(--muted)]">Only the owner manages membership.</p>}
        </Panel>
      </div>

      <Panel title="Documents">
        {docs === null ? <p className="text-[var(--muted)]">Loading documents…</p> : null}
        {docs && docs.length === 0 ? <p className="text-[var(--muted)]">Nothing uploaded yet.</p> : null}
        <ul className="divide-y divide-[var(--line)]">
          {docs?.map((doc) => (
            <li key={doc.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div>
                <Link className="font-medium underline decoration-[var(--line)] underline-offset-4" href={`/documents/${doc.id}`}>{doc.filename}</Link>
                <p className="text-sm text-[var(--muted)]">
                  Uploaded by {doc.uploader} at {new Date(doc.uploaded_at).toLocaleString()} · {doc.chunk_count} passages
                </p>
                {doc.safe_error ? <p className="text-sm text-[var(--clay)]">{doc.safe_error}</p> : null}
              </div>
              <div className="flex items-center gap-2">
                {doc.processing_status === "pending" || doc.processing_status === "processing" ? (
                  <span className="text-sm tabular-nums text-[var(--muted)]"><Elapsed since={doc.updated_at || doc.uploaded_at} /></span>
                ) : null}
                <StatusBadge status={doc.processing_status} />
                {doc.processing_status === "failed" ? (
                  <button className="rounded-lg border border-[var(--line)] px-2 py-1 text-sm" onClick={() => onRetry(doc.id)}>
                    Retry
                  </button>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
        {waiting ? <p className="mt-2 text-sm text-[var(--muted)]">Checking processing status…</p> : null}
      </Panel>
    </div>
  );
}
