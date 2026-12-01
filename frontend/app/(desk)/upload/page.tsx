"use client";

import { DragEvent, FormEvent, Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useOrganizationScope } from "@/components/Shell";
import { createProject, errorText, projects, uploadDocuments } from "@/lib/api";
import { MAX_IMPORT_BYTES, MAX_IMPORT_FILES, prepareImport, type PreparedConversation } from "@/lib/conversation";
import type { Project } from "@/lib/types";

const NEW_PROJECT = "new";
const EDITOR_LIMIT = 24_000;

type Draft = PreparedConversation & { id: string; editing: boolean };

export default function UploadPage() {
  return (
    <Suspense fallback={<p className="text-[var(--muted)]">Loading import…</p>}>
      <UploadForm />
    </Suspense>
  );
}

function UploadForm() {
  const params = useSearchParams();
  const scope = useOrganizationScope();
  const requested = Number(params.get("project"));
  const [items, setItems] = useState<Project[] | null>(null);
  const [projectId, setProjectId] = useState("");
  const [projectName, setProjectName] = useState("");
  const [projectDescription, setProjectDescription] = useState("");
  const [mode, setMode] = useState<"file" | "paste">("file");
  const [paste, setPaste] = useState("");
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [dragging, setDragging] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    if (!busy) {
      setSlow(false);
      return;
    }
    const timer = window.setTimeout(() => setSlow(true), 8000);
    return () => window.clearTimeout(timer);
  }, [busy]);

  useEffect(() => {
    projects()
      .then((page) => {
        setItems(page.results);
        const match = page.results.find((item) => item.id === requested);
        setProjectId(match ? String(match.id) : page.results[0] ? String(page.results[0].id) : NEW_PROJECT);
      })
      .catch((caught) => {
        setItems([]);
        setProjectId((current) => current || NEW_PROJECT);
        const text = errorText(caught, "Projects could not be loaded.");
        setError(text === "Internal Server Error" ? "Projects could not be loaded." : text);
      });
  }, [requested, scope]);

  function addDrafts(prepared: PreparedConversation[]) {
    setDrafts((current) => [...current, ...withUniqueNames(current, prepared)]);
  }

  async function addFiles(list: FileList | File[] | null) {
    const incoming = Array.from(list || []);
    if (!incoming.length) return;
    setError("");
    setMessage("");
    const problems: string[] = [];
    const prepared: PreparedConversation[] = [];
    for (const file of incoming) {
      try {
        prepared.push(...(await readConversationFile(file)));
      } catch (caught) {
        problems.push(caught instanceof Error ? caught.message : `${file.name} could not be imported.`);
      }
    }
    if (prepared.length) addDrafts(prepared);
    setError(problems.join(" "));
  }

  function addPaste() {
    if (!paste.trim()) {
      setError("Paste a conversation first.");
      return;
    }
    if (new Blob([paste]).size > MAX_IMPORT_BYTES) {
      setError(`That paste is larger than ${Math.round(MAX_IMPORT_BYTES / 1000)} KB. Split it into smaller parts.`);
      return;
    }
    setError("");
    setMessage("");
    try {
      const name = "pasted-conversation.txt";
      addDrafts(prepareImport(name, paste.replace(/\r\n/g, "\n").replace(/\r/g, "\n")));
      setPaste("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "That conversation could not be prepared.");
    }
  }

  function onDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setDragging(false);
    void addFiles(event.dataTransfer.files);
  }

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
    if (!drafts.length) {
      setError("Add a file or paste a conversation, then preview it.");
      return;
    }
    if (drafts.length > MAX_IMPORT_FILES) {
      setError(`Import at most ${MAX_IMPORT_FILES} conversations at once. Remove the ones you do not need.`);
      return;
    }
    const oversized = drafts.find((draft) => new Blob([draft.markdown]).size > MAX_IMPORT_BYTES);
    if (oversized) {
      setError(`${oversized.filename} is larger than ${Math.round(MAX_IMPORT_BYTES / 1000)} KB. Edit it down or split it.`);
      return;
    }
    const empty = drafts.find((draft) => !draft.markdown.trim());
    if (empty) {
      setError(`${empty.filename} is empty. Restore the conversation or remove it.`);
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
      const files = drafts.map(
        (draft) => new File([draft.markdown], draft.filename, { type: "text/markdown" }),
      );
      const result = await uploadDocuments(targetId, files);
      const duplicates = result.results.filter((entry) => entry.duplicate).length;
      const stored = result.results.length - duplicates;
      setMessage(
        duplicates
          ? `Imported ${stored} of ${files.length} conversation(s) into ${targetName}. ${duplicates} matched an existing document.`
          : `Imported ${stored} conversation(s) into ${targetName}. Claude Sonnet 5 will summarize them next.`,
      );
      setDrafts([]);
    } catch (caught) {
      setError(errorText(caught, "Import failed."));
    } finally {
      setBusy(false);
    }
  }

  const tooMany = drafts.length > MAX_IMPORT_FILES;

  return (
    <div className="max-w-3xl">
      <p className="eyebrow">Chat history</p>
      <h1 className="page-title">Import a conversation</h1>
      <p className="mt-2 text-[var(--muted)]">
        Paste a chat or upload Markdown, text, or a ChatGPT or Claude JSON export. Check the preview, remove anything you do not want, then send it for summary.
      </p>
      <p className="mt-2 text-sm text-[var(--muted)]">
        <Link className="underline" href="/guide">How to import your AI conversations</Link>
      </p>
      {error ? <p className="mt-4 rounded-xl bg-[#f8e6e1] px-3 py-2 text-sm text-[var(--clay)]">{error}</p> : null}
      {message ? <p className="mt-4 rounded-xl bg-[#e5f4ef] px-3 py-2 text-sm text-[var(--teal)]">{message}</p> : null}
      <form className="mt-6 space-y-5" onSubmit={onSubmit}>
        <section className="card p-5">
          <label className="block text-sm">
            Project
            <select className="field mt-1" value={projectId} onChange={(event) => setProjectId(event.target.value)}>
              {items === null ? <option value="">Loading projects…</option> : null}
              <option value={NEW_PROJECT}>Create a new project</option>
              {items?.map((item) => (
                <option key={item.id} value={item.id}>{item.name}</option>
              ))}
            </select>
          </label>
          {projectId === NEW_PROJECT ? (
            <div className="mt-3 space-y-3">
              <label className="block text-sm">
                New project name
                <input className="field mt-1" value={projectName} onChange={(event) => setProjectName(event.target.value)} placeholder="Project name" />
              </label>
              <label className="block text-sm">
                Description
                <textarea className="field mt-1" rows={3} value={projectDescription} onChange={(event) => setProjectDescription(event.target.value)} placeholder="Optional" />
              </label>
            </div>
          ) : null}
        </section>

        <section className="card p-5">
          <div className="grid grid-cols-1 gap-2 rounded-xl bg-[#eef4f1] p-1 text-sm sm:grid-cols-2">
            <button className={`btn w-full ${mode === "file" ? "btn-ink" : "bg-white"}`} type="button" onClick={() => setMode("file")}>Upload a file</button>
            <button className={`btn w-full ${mode === "paste" ? "btn-ink" : "bg-white"}`} type="button" onClick={() => setMode("paste")}>Paste conversation</button>
          </div>
          {mode === "file" ? (
            <label
              className={`mt-4 block cursor-pointer rounded-2xl border border-dashed px-4 py-8 text-center ${dragging ? "border-[var(--teal)] bg-[#e5f4ef]" : "border-[var(--line)]"}`}
              onDragEnter={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragOver={(event) => event.preventDefault()}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
            >
              <span className="block font-medium">Drop a conversation here, or choose files</span>
              <span className="mt-1 block text-sm text-[var(--muted)]">.md, .markdown, .txt, or .json · up to {Math.round(MAX_IMPORT_BYTES / 1000)} KB each</span>
              <input
                className="sr-only"
                type="file"
                accept=".md,.markdown,.txt,.json,text/markdown,text/plain,application/json"
                multiple
                onChange={(event) => {
                  void addFiles(event.target.files);
                  event.target.value = "";
                }}
              />
            </label>
          ) : (
            <div className="mt-4">
              <label className="block text-sm">
                Conversation
                <textarea
                  className="field mt-1 min-h-48 font-mono text-sm"
                  value={paste}
                  onChange={(event) => setPaste(event.target.value)}
                  placeholder={"Paste the full chat. User and assistant lines, code blocks, lists, and timestamps are kept."}
                />
              </label>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
                <p className="text-xs text-[var(--muted)]">{paste.trim() ? `${paste.length.toLocaleString()} characters` : "No file needed."}</p>
                <button className="btn btn-primary" type="button" onClick={addPaste}>Preview paste</button>
              </div>
            </div>
          )}
        </section>

        <section className="space-y-3">
          <div className="flex flex-wrap items-end justify-between gap-2">
            <div>
              <h2 className="text-xl">Preview</h2>
              <p className="text-sm text-[var(--muted)]">
                {drafts.length ? `${drafts.length} conversation${drafts.length === 1 ? "" : "s"} ready` : "Nothing to import yet."}
                {tooMany ? ` Remove conversations until ${MAX_IMPORT_FILES} or fewer remain.` : ""}
              </p>
            </div>
          </div>
          {drafts.map((draft) => (
            <article key={draft.id} className="card p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <h3 className="truncate text-base">{headingOf(draft)}</h3>
                  <p className="text-xs text-[var(--muted)]">
                    {draft.filename}
                    {draft.messages ? ` · ${draft.messages} ${draft.messages === 1 ? "message" : "messages"}` : ""}
                    {` · ${Math.max(1, Math.round(new Blob([draft.markdown]).size / 1000))} KB`}
                  </p>
                </div>
                <div className="flex gap-2">
                  <button
                    className="btn"
                    type="button"
                    onClick={() => setDrafts((current) => current.map((item) => item.id === draft.id ? { ...item, editing: !item.editing } : item))}
                  >
                    {draft.editing ? "Done" : "Edit"}
                  </button>
                  <button
                    className="btn text-[var(--clay)]"
                    type="button"
                    onClick={() => setDrafts((current) => current.filter((item) => item.id !== draft.id))}
                  >
                    Remove
                  </button>
                </div>
              </div>
              {draft.editing ? (
                <textarea
                  aria-label="Edit conversation"
                  className="field mt-3 min-h-56 font-mono text-sm"
                  value={draft.markdown}
                  onChange={(event) => {
                    const markdown = event.target.value;
                    setDrafts((current) => current.map((item) => item.id === draft.id ? { ...item, markdown, messages: countRoles(markdown) } : item));
                  }}
                />
              ) : (
                <pre aria-label="Conversation preview" className="mt-3 max-h-56 overflow-auto whitespace-pre-wrap rounded-xl bg-[#f6f3ec] px-3 py-3 text-sm text-[var(--ink)]">
                  {draft.markdown.length > EDITOR_LIMIT
                    ? `${draft.markdown.slice(0, 1800)}\n\n… ${draft.markdown.length.toLocaleString()} characters kept. Press Edit to change the full conversation.`
                    : draft.markdown}
                </pre>
              )}
            </article>
          ))}
        </section>

        <button className="btn btn-primary" type="submit" disabled={busy || !projectId || drafts.length === 0 || tooMany}>
          {busy ? "Importing…" : projectId === NEW_PROJECT ? "Create project and import" : "Import and summarize"}
        </button>
        {slow ? (
          <p className="text-sm text-[var(--muted)]">
            This conversation is short. The wait is the free server waking up, not the length of the chat. Saving it does not send the whole chat to the model first.
          </p>
        ) : null}
      </form>
    </div>
  );
}

async function readConversationFile(file: File) {
  const extension = file.name.includes(".") ? file.name.toLowerCase().split(".").pop() || "" : "";
  if (!["md", "markdown", "txt", "json"].includes(extension)) {
    throw new Error(`${file.name} must be a .md, .markdown, .txt, or .json file.`);
  }
  if (file.size > MAX_IMPORT_BYTES) {
    throw new Error(`${file.name} is larger than ${Math.round(MAX_IMPORT_BYTES / 1000)} KB. Split the conversation and import it in smaller parts.`);
  }
  const text = (await file.text()).replace(/\r\n/g, "\n").replace(/\r/g, "\n");
  if (text.includes("\u0000")) {
    throw new Error(`${file.name} is not a text conversation. Upload Markdown, text, or a JSON export.`);
  }
  if (!text.trim()) throw new Error(`${file.name} is empty.`);
  return prepareImport(file.name, text);
}

function withUniqueNames(existing: Draft[], incoming: PreparedConversation[]): Draft[] {
  const used = new Set(existing.map((item) => item.filename.toLowerCase()));
  return incoming.map((item) => {
    let filename = item.filename.toLowerCase().endsWith(".md") ? item.filename : `${item.filename.replace(/\.[^.]+$/, "")}.md`;
    let number = 2;
    while (used.has(filename.toLowerCase())) {
      filename = `${filename.replace(/\.md$/i, "")}-${number}.md`;
      number += 1;
    }
    used.add(filename.toLowerCase());
    return { ...item, filename, id: crypto.randomUUID(), editing: false };
  });
}

function headingOf(draft: Draft) {
  const heading = draft.markdown.split("\n").find((line) => line.startsWith("# "));
  return heading ? heading.slice(2).trim() : draft.filename;
}

function countRoles(markdown: string) {
  return (markdown.match(/^## (User|Assistant|System)$/gm) || []).length;
}
