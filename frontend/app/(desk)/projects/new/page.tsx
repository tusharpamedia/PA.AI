"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { createProject, errorText } from "@/lib/api";

export default function NewProjectPage() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setPending(true);
    setError("");
    try {
      const created = await createProject(name, description);
      router.push(`/projects/${created.id}`);
    } catch (caught) {
      setError(errorText(caught, "The project could not be created."));
      setPending(false);
    }
  }

  return (
    <div className="max-w-xl">
      <h1 className="text-4xl">New project</h1>
      <p className="mt-2 text-[var(--muted)]">A project keeps uploads, summaries, and answers together.</p>
      <form className="mt-6 space-y-4" onSubmit={onSubmit}>
        <label className="block text-sm">
          Name
          <input className="mt-1 w-full rounded-xl border border-[var(--line)] bg-white px-3 py-2" value={name} onChange={(event) => setName(event.target.value)} />
        </label>
        <label className="block text-sm">
          Description
          <textarea className="mt-1 w-full rounded-xl border border-[var(--line)] bg-white px-3 py-2" rows={4} value={description} onChange={(event) => setDescription(event.target.value)} />
        </label>
        {error ? <p className="text-sm text-[var(--clay)]">{error}</p> : null}
        <button className="rounded-xl bg-[var(--teal)] px-4 py-2 text-white disabled:opacity-60" disabled={pending} type="submit">
          {pending ? "Creating…" : "Create project"}
        </button>
      </form>
    </div>
  );
}
