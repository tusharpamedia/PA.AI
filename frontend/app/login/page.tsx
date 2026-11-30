"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { HowTo } from "@/components/HowTo";
import { ApiError, ensureCsrf, errorText, login } from "@/lib/api";
import type { Organization } from "@/lib/types";

const organizations: Organization[] = ["PA", "HOMMEA"];

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [organization, setOrganization] = useState<Organization | "">("");
  const [askOrganization, setAskOrganization] = useState(false);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  useEffect(() => {
    ensureCsrf().then(() => setReady(true)).catch(() => setError("Could not prepare a secure login."));
  }, []);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (askOrganization && !organization) {
      setError("Choose PA or HOMMEA.");
      return;
    }
    setPending(true);
    setError("");
    try {
      await login(username, password, askOrganization ? organization as Organization : undefined);
      router.replace("/projects");
    } catch (caught) {
      const needsOrganization = caught instanceof ApiError && Boolean(caught.errors.organization);
      if (needsOrganization && !askOrganization) {
        setAskOrganization(true);
        return;
      }
      setError(errorText(caught, "Login failed."));
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center px-5 py-10">
      <div className="card px-6 py-7">
      <p className="eyebrow">INX internal</p>
      <h1 className="page-title mt-2">Knowledge Desk</h1>
      <p className="mt-3 text-[var(--muted)]">
        Sign in with the account an admin created for you. Registration is closed.
      </p>
      <form className="mt-8 space-y-4" onSubmit={onSubmit}>
        <label className="block text-sm">
          Username
          <input
            className="field mt-1"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            autoComplete="username"
          />
        </label>
        <label className="block text-sm">
          Password
          <input
            className="field mt-1"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
          />
        </label>
        {askOrganization ? (
          <fieldset className="space-y-2 text-sm">
            <legend>Organization</legend>
            {organizations.map((item) => (
              <label key={item} className="flex items-center gap-2">
                <input
                  type="radio"
                  name="organization"
                  value={item}
                  checked={organization === item}
                  onChange={() => setOrganization(item)}
                />
                {item}
              </label>
            ))}
          </fieldset>
        ) : null}
        {error ? <p className="text-sm text-[var(--clay)]">{error}</p> : null}
        <button
          className="btn btn-primary w-full"
          disabled={!ready || pending}
          type="submit"
        >
          {pending ? "Signing in…" : askOrganization ? "Continue" : "Sign in"}
        </button>
      </form>
      </div>
      <details className="card mt-4 px-6 py-4 text-left">
        <summary className="cursor-pointer font-medium">How to import a conversation</summary>
        <div className="mt-4">
          <HowTo compact />
        </div>
      </details>
    </main>
  );
}
