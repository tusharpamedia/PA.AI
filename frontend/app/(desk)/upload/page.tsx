"use client";

import { FormEvent, Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { createProject, errorText, projects, uploadDocuments } from "@/lib/api";
import type { Project } from "@/lib/types";

const NEW_PROJECT = "new";

export default function UploadPage() {
  return (
    <Suspense fallback={<p className="text-[var(--muted)]">Loading upload…</p>}>
      <UploadForm />
    </Suspense>
  );
}

function UploadForm() {
  const params = useSearchParams();
  const requested = Number(params.get("project"));
  const [items, setItems] = useState<Project[] | null>(null);
  const [projectId, setProjectId] = useState("");
  const [projectName, setProjectName] = useState("");
  const [projectDescription, setProjectDescription] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function addFiles(list: FileList | null) {
    const incoming = Array.from(list || []);
    if (!incoming.length) return;
    setFiles((current) => {
      const next = [...current];
      for (const file of incoming) {
        const already = next.some(
          (item) => item.name === file.name && item.size === file.size && item.lastModified === file.lastModified,
        );
        if (!already) next.push(file);
      }
      return next;
    });
    setError("");
  }

  function removeFile(index: number) {
    setFiles((current) => current.filter((_, itemIndex) => itemIndex !== index));
  }

  useEffect(() => {
    projects()
      .then((page) => {
        setItems(page.results);
        const match = page.results.find((item) => item.id === requested);
        setProjectId(match ? String(match.id) : page.results[0] ? String(page.results[0].id) : NEW_PROJECT);
      })
      .catch((caught) => setError(errorText(caught, "Projects could not be loaded.")));
  }, [requested]);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const creating = projectId === NEW_PROJECT;
    if (!creating && !projectId) {
      setError("Choose a project, or create a new one.");
      return;
    }
    if (creating && !projectName.trim()) {
      setError("Enter a name for the new project.");
      return;
    }
    const accepted = files.filter((file) => /\.(md|markdown)$/i.test(file.name));
    if (!accepted.length) {
      setError("Only .md and .markdown files can be uploaded.");
      return;
    }
    setBusy(true);
    setError("");
    setMessage("");
    try {
      let targetId = Number(projectId);
      let targetName = items?.find((item) => String(item.id) === projectId)?.name || "this project";
      if (creating) {
        targetName = projectName.trim();
        const created = await createProject(targetName, projectDescription.trim());
        targetId = created.id;
        setItems((current) => [created, ...(current || [])]);
        setProjectId(String(created.id));
        setProjectName("");
        setProjectDescription("");
      }
      const result = await uploadDocuments(targetId, accepted);
      const duplicates = result.results.filter((entry) => entry.duplicate).length;
      const stored = result.results.length - duplicates;
      setMessage(
        creating
          ? `Created ${targetName} and stored ${stored} file(s).`
          : duplicates
            ? `Stored ${stored} of ${accepted.length} file(s) in ${targetName}. ${duplicates} matched an existing document.`
            : `Stored ${result.results.length} file(s) in ${targetName}. The summary worker will read them next.`,
      );
      setFiles([]);
    } catch (caught) {
      setError(errorText(caught, "Upload failed."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="max-w-2xl">
      <p className="text-xs uppercase tracking-[0.16em] text-[var(--teal)]">Chat history</p>
      <h1 className="text-4xl">Upload chat history</h1>
      <p className="mt-2 text-[var(--muted)]">
        Create a project or choose one you already have, then add the chat as a .md file.
        Open How to use in the sidebar if you still need to save the chat from ChatGPT or Claude.
      </p>
      {error ? <p className="mt-4 rounded-xl bg-[#f8e6e1] px-3 py-2 text-sm text-[var(--clay)]">{error}</p> : null}
      {message ? <p className="mt-4 rounded-xl bg-[#e5f4ef] px-3 py-2 text-sm text-[var(--teal)]">{message}</p> : null}
      <form className="mt-6 space-y-4 rounded-2xl border border-[var(--line)] bg-[var(--paper-strong)] p-5" onSubmit={onSubmit}>
        <label className="block text-sm">
          Project
          <select
            className="mt-1 w-full rounded-xl border border-[var(--line)] px-3 py-2"
            value={projectId}
            onChange={(event) => setProjectId(event.target.value)}
          >
            {items === null ? <option value="">Loading projects…</option> : null}
            <option value={NEW_PROJECT}>Create a new project</option>
            {items?.map((item) => (
              <option key={item.id} value={item.id}>{item.name}</option>
            ))}
          </select>
        </label>
        {projectId === NEW_PROJECT ? (
          <div className="space-y-3">
            <label className="block text-sm">
              New project name
              <input
                className="mt-1 w-full rounded-xl border border-[var(--line)] px-3 py-2"
                value={projectName}
                onChange={(event) => setProjectName(event.target.value)}
                placeholder="Project name"
              />
            </label>
            <label className="block text-sm">
              Description
              <textarea
                className="mt-1 w-full rounded-xl border border-[var(--line)] px-3 py-2"
                rows={3}
                value={projectDescription}
                onChange={(event) => setProjectDescription(event.target.value)}
                placeholder="Optional"
              />
            </label>
          </div>
        ) : null}
        <div className="text-sm">
          <p>Markdown files</p>
          <label className="mt-2 inline-block cursor-pointer rounded-xl border border-[var(--line)] px-3 py-2">
            Add files
            <input
              className="sr-only"
              type="file"
              accept=".md,.markdown,text/markdown"
              multiple
              onChange={(event) => {
                addFiles(event.target.files);
                event.target.value = "";
              }}
            />
          </label>
          <p className="mt-2 text-xs text-[var(--muted)]">
            In the file window, Command-click or Shift-click to choose several files at once. You can also press Add files again to include more.
          </p>
          {files.length === 0 ? <p className="mt-3 text-[var(--muted)]">No files selected yet.</p> : null}
          {files.length > 0 ? (
            <ul className="mt-3 divide-y divide-[var(--line)] rounded-xl border border-[var(--line)]">
              {files.map((file, index) => (
                <li key={`${file.name}-${file.size}-${file.lastModified}`} className="flex items-center justify-between gap-3 px-3 py-2">
                  <span className="min-w-0 truncate">{file.name}</span>
                  <button className="shrink-0 text-[var(--clay)]" type="button" onClick={() => removeFile(index)}>
                    Remove
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
        <button className="rounded-xl bg-[var(--ink)] px-4 py-2 text-white" type="submit" disabled={busy || !projectId || files.length === 0}>
          {busy ? "Uploading…" : projectId === NEW_PROJECT ? "Create project and upload" : files.length > 1 ? `Upload ${files.length} files` : "Upload"}
        </button>
      </form>
    </div>
  );
}
