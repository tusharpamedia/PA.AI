"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { AnswerPoints } from "@/components/AnswerText";
import { useAiSettings, useCurrentUser, useOrganizationScope } from "@/components/Shell";
import { askProjects, errorText, processingFeed, projects } from "@/lib/api";
import type { Answer, ProcessingItem, Project } from "@/lib/types";

export default function ProjectsPage() {
  const [items, setItems] = useState<Project[] | null>(null);
  const [error, setError] = useState("");
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [asking, setAsking] = useState(false);
  const [askError, setAskError] = useState("");
  const ai = useAiSettings();
  const providerLabel = (() => {
    const selected = ai?.choices.find((choice) => choice.id === ai.provider);
    return selected ? `${selected.label}${selected.model ? ` (${selected.model})` : ""}` : "Claude Sonnet 5";
  })();
  const [uploads, setUploads] = useState<ProcessingItem[] | null>(null);
  const user = useCurrentUser();
  const scope = useOrganizationScope();
  const isAdmin = user?.role === "admin" || user?.role === "super_admin";

  useEffect(() => {
    projects()
      .then((page) => setItems(page.results))
      .catch((caught) => setError(errorText(caught, "Projects could not be loaded.")));
  }, [scope]);

  useEffect(() => {
    if (!isAdmin) return;
    processingFeed()
      .then((page) => setUploads(page.results))
      .catch(() => setUploads([]));
  }, [isAdmin, scope]);

  async function onAsk(event: FormEvent) {
    event.preventDefault();
    setAsking(true);
    setAskError("");
    setAnswer(null);
    try {
      setAnswer(await askProjects(question));
    } catch (caught) {
      setAskError(errorText(caught, "Answering is unavailable."));
    } finally {
      setAsking(false);
    }
  }

  function projectName(projectId: number | null | undefined) {
    if (projectId == null) return "";
    return items?.find((item) => item.id === projectId)?.name || "";
  }

  return (
    <div>
      <div className="flex items-end justify-between gap-4">
        <div>
          <p className="eyebrow">Projects</p>
          <h1 className="page-title">What the team has filed</h1>
        </div>
        <Link className="btn btn-primary" href="/upload">
          Upload chat history
        </Link>
      </div>

      <form className="card mt-6 space-y-3 p-5" onSubmit={onAsk}>
        <h2 className="text-xl">Ask about your projects</h2>
        <textarea
          className="field"
          rows={4}
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder="Ask about these projects or their summaries"
          aria-label="Ask about your projects"
        />
        <button className="btn btn-ink" type="submit">
          {asking ? "Asking…" : "Ask"}
        </button>
        <p className="text-xs text-[var(--muted)]">
          {providerLabel} answers from the projects you can open, their files, and their summaries.
        </p>
        {askError ? <p className="text-sm text-[var(--clay)]">{askError}</p> : null}
        {answer ? (
          <div className="space-y-3 border-t border-[var(--line)] pt-3">
            <AnswerPoints text={answer.answer} />
            {answer.insufficient_evidence ? <p className="text-sm text-[var(--gold)]">Insufficient evidence in the uploaded material.</p> : null}
            <ul className="space-y-2 text-sm">
              {answer.citations.map((citation) => (
                <li key={citation.passage_id}>
                  <Link className="underline" href={`/documents/${citation.document_id}#line-${citation.start_line}`}>
                    {[projectName(citation.project_id), citation.filename].filter(Boolean).join(" · ")}
                    {citation.start_line ? ` · lines ${citation.start_line}–${citation.end_line}` : ""}
                  </Link>
                  <p className="text-[var(--muted)]">{citation.excerpt}</p>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </form>

      {error ? <p className="mt-4 text-[var(--clay)]">{error}</p> : null}
      {items === null && !error ? <p className="mt-6 text-[var(--muted)]">Loading projects…</p> : null}
      {items && items.length === 0 ? (
        <p className="mt-6 rounded-2xl border border-dashed border-[var(--line)] p-6 text-[var(--muted)]">
          No projects yet.
        </p>
      ) : null}
      {isAdmin ? (
        <section className="card mt-6 p-5">
          <h2 className="text-xl">Activity</h2>
          <p className="mt-1 text-sm text-[var(--muted)]">
            {user?.role === "super_admin"
              ? scope
                ? `Who in ${scope} uploaded each file, and when.`
                : "Who in PA and HOMMEA uploaded each file, and when."
              : `Who in ${user?.organization || "your organization"} uploaded each file, and when.`}
          </p>
          {uploads === null ? <p className="mt-3 text-sm text-[var(--muted)]">Loading uploads…</p> : null}
          {uploads && uploads.length === 0 ? <p className="mt-3 text-sm text-[var(--muted)]">No files uploaded yet.</p> : null}
          <ul className="mt-3 divide-y divide-[var(--line)]">
            {uploads?.map((file) => (
              <li key={file.id} className="flex flex-wrap items-baseline justify-between gap-2 py-2 text-sm">
                <Link className="font-medium" href={`/documents/${file.id}`}>{file.filename}</Link>
                <span className="text-[var(--muted)]">
                  {file.uploader}{file.organization ? ` · ${file.organization}` : ""} · {file.project_name} · {new Date(file.uploaded_at).toLocaleString()}
                </span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <div className="mt-6 grid gap-4 md:grid-cols-2">
        {items?.map((item) => (
          <Link key={item.id} href={`/projects/${item.id}`} className="card p-5">
            <h2 className="text-2xl">{item.name}</h2>
            <p className="mt-3 line-clamp-4 text-sm leading-6">{item.summary_excerpt}</p>
            <p className="mt-4 text-sm text-[var(--muted)]">
              {item.document_count} documents · owner {item.owner}
              {isAdmin && item.organization ? ` · ${item.organization}` : ""}
            </p>
          </Link>
        ))}
      </div>
    </div>
  );
}
