"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useLayoutEffect, useRef, useState } from "react";
import { aiProvider, ApiError, logout, me, processingFeed, setOrganizationHeader } from "@/lib/api";
import type { AiProviderSettings, Organization, ProcessingItem, User } from "@/lib/types";

const AiSettingsContext = createContext<AiProviderSettings | null>(null);
const CurrentUserContext = createContext<User | null>(null);
const OrganizationScopeContext = createContext<"" | Organization>("");

export type OrganizationScope = "" | Organization;

export function useAiSettings() {
  return useContext(AiSettingsContext);
}

export function useCurrentUser() {
  return useContext(CurrentUserContext);
}

export function useOrganizationScope() {
  return useContext(OrganizationScopeContext);
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [user, setUser] = useState<User | null>(null);
  const [failed, setFailed] = useState("");
  const [ai, setAi] = useState<AiProviderSettings | null>(null);
  const [scope, setScope] = useState<OrganizationScope>("");

  useLayoutEffect(() => {
    const saved = sessionStorage.getItem("paai-org");
    if (saved === "PA" || saved === "HOMMEA") setScope(saved);
  }, []);

  if (typeof window !== "undefined") {
    setOrganizationHeader(user?.role === "super_admin" ? scope : "");
  }

  useEffect(() => {
    me().then(setUser).catch((error: unknown) => {
      if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
        router.replace("/login");
        return;
      }
      setFailed("The desk could not reach the API.");
    });
    aiProvider().then(setAi).catch(() => undefined);
  }, [router]);

  async function onLogout() {
    await logout();
    router.replace("/login");
  }

  return (
    <div className="min-h-screen md:grid md:grid-cols-[260px_1fr]">
      <aside className="flex flex-col bg-[var(--teal-deep)] text-[#f6f1e6] md:min-h-screen">
        <div className="flex items-center justify-between gap-4 px-5 py-5 md:block">
          <Link href="/projects" className="block">
            <p className="text-xs uppercase tracking-[0.18em] text-[#b7d8d2]">INX</p>
            <span className="font-serif text-2xl">Knowledge Desk</span>
          </Link>
          <button className="rounded-full border border-white/20 px-3 py-1 text-sm md:hidden" onClick={onLogout}>
            Log out
          </button>
        </div>
        <div className="mx-4 mb-4 rounded-2xl border border-white/10 bg-white/10 px-3 py-3">
          <p className="text-[11px] uppercase tracking-[0.16em] text-[#9ec7c0]">Model</p>
          <p className="mt-1 text-sm font-medium">Claude Sonnet 5</p>
          <p className="mt-1 text-xs leading-5 text-[#d5ebe6]">
            {ai?.choices[0]?.detail || "Summaries and answers use Claude Sonnet 5."}
          </p>
        </div>
        <nav className="px-3 text-sm text-[#d5ebe6]">
          <Link className={`nav-link ${pathname === "/projects" ? "nav-link-active" : ""}`} href="/projects">Projects</Link>
          <Link className={`nav-link ${pathname === "/guide" ? "nav-link-active" : ""}`} href="/guide">How to use</Link>
          <Link className={`nav-link ${pathname.startsWith("/upload") ? "nav-link-active" : ""}`} href="/upload">Upload chat history</Link>
          <Link className={`nav-link ${pathname === "/projects/new" ? "nav-link-active" : ""}`} href="/projects/new">New project</Link>
          {user && user.role !== "normal" ? (
            <Link className={`nav-link ${pathname === "/users" ? "nav-link-active" : ""}`} href="/users">Users</Link>
          ) : null}
          {user && user.role !== "normal" ? (
            <Link className={`nav-link ${pathname === "/analytics" ? "nav-link-active" : ""}`} href="/analytics">Analytics</Link>
          ) : null}
        </nav>
        {user?.role === "super_admin" ? (
          <label className="mx-4 mb-4 block text-xs text-[#d5ebe6]">
            Show data for
            <select
              className="mt-1 w-full rounded-xl border border-white/15 bg-white px-2 py-2 text-sm text-[#17241f]"
              value={scope}
              onChange={(event) => {
                const next = event.target.value === "PA" || event.target.value === "HOMMEA" ? event.target.value : "";
                setScope(next);
                sessionStorage.setItem("paai-org", next);
                setOrganizationHeader(next);
              }}
            >
              <option value="">Both organizations</option>
              <option value="PA">PA</option>
              <option value="HOMMEA">HOMMEA</option>
            </select>
          </label>
        ) : null}
        {user?.role === "admin" ? (
          <p className="mx-4 mb-4 rounded-xl border border-white/10 px-3 py-2 text-xs text-[#d5ebe6]">
            Your organization
            <span className="mt-1 block text-sm font-medium text-white">{user.organization || "Not assigned yet"}</span>
          </p>
        ) : null}
        {user ? (
          <div className="mt-auto hidden px-4 py-5 md:block">
            <div className="rounded-2xl border border-white/10 bg-black/15 px-3 py-3">
              <p className="text-sm font-medium">{user.username}</p>
              <p className="mt-1 text-xs capitalize text-[#9ec7c0]">{user.role.replace("_", " ")}</p>
              <p className="text-xs text-[#9ec7c0]">
                {user.role === "super_admin" ? (scope ? scope : "PA and HOMMEA") : user.organization || "No organization"}
              </p>
              <button className="mt-3 text-sm text-[#d5ebe6] underline-offset-4 hover:underline" onClick={onLogout}>
                Log out
              </button>
            </div>
          </div>
        ) : null}
      </aside>
      <main className="px-4 py-6 md:px-10 md:py-8">
        <CurrentUserContext.Provider value={user}>
          <OrganizationScopeContext.Provider value={user?.role === "super_admin" ? scope : user?.role === "admin" ? user.organization || "" : ""}>
            <AiSettingsContext.Provider value={ai}>
              {failed ? <p className="mb-4 rounded-lg bg-[#f6e4dc] px-3 py-2 text-[var(--clay)]">{failed}</p> : null}
              {user ? <ProcessingWatcher /> : null}
              {children}
            </AiSettingsContext.Provider>
          </OrganizationScopeContext.Provider>
        </CurrentUserContext.Provider>
      </main>
    </div>
  );
}

type Notice = { key: string; text: string; tone: "done" | "failed" };

function ProcessingWatcher() {
  const scope = useOrganizationScope();
  const seen = useRef<Map<number, ProcessingItem["processing_status"]> | null>(null);
  const [active, setActive] = useState<ProcessingItem[]>([]);
  const [notices, setNotices] = useState<Notice[]>([]);

  useEffect(() => {
    let stop = false;

    async function tick() {
      try {
        const page = await processingFeed();
        if (stop) return;
        const items = page.results;
        setActive(items.filter((item) => item.processing_status === "pending" || item.processing_status === "processing"));
        if (seen.current === null) {
          seen.current = new Map(items.map((item) => [item.id, item.processing_status]));
          return;
        }
        const fresh: Notice[] = [];
        for (const item of items) {
          const previous = seen.current.get(item.id);
          seen.current.set(item.id, item.processing_status);
          if (!previous || previous === item.processing_status) continue;
          if (item.processing_status === "pending" || item.processing_status === "processing") {
            setNotices((current) => current.filter((notice) => !notice.key.startsWith(`${item.id}-`)));
            continue;
          }
          if (previous !== "pending" && previous !== "processing") continue;
          if (item.processing_status === "completed") {
            fresh.push({
              key: `${item.id}-completed-${item.updated_at}`,
              text: `${item.filename} in ${item.project_name} is ready.`,
              tone: "done",
            });
          } else if (item.processing_status === "failed") {
            fresh.push({
              key: `${item.id}-failed-${item.updated_at}`,
              text: `${item.filename} in ${item.project_name} could not be parsed.${item.safe_error ? ` ${item.safe_error}` : ""}`,
              tone: "failed",
            });
          }
        }
        if (fresh.length) setNotices((current) => [...fresh, ...current].slice(0, 5));
      } catch {
        // The desk redirects signed-out users. Ignore a missed poll.
      }
    }

    let timer = 0;
    async function loop() {
      await tick();
      if (stop) return;
      const waiting = seen.current
        ? [...seen.current.values()].some((status) => status === "pending" || status === "processing")
        : false;
      timer = window.setTimeout(loop, waiting ? 4000 : 15000);
    }
    loop();
    return () => {
      stop = true;
      window.clearTimeout(timer);
    };
  }, [scope]);

  if (!active.length && !notices.length) return null;

  return (
    <div className="mb-4 space-y-2">
      {active.map((item) => (
        <p key={item.id} className="rounded-xl bg-[#f4ead2] px-3 py-2 text-sm text-[var(--gold)]">
          {item.processing_status === "processing" ? "Parsing" : "Queued"} {item.filename} in {item.project_name}. Refreshing this page does not start it again.
          <span className="ml-2 font-medium tabular-nums"><Elapsed since={item.updated_at || item.uploaded_at} /></span>
        </p>
      ))}
      {notices.map((notice) => (
        <p
          key={notice.key}
          className={`flex items-start justify-between gap-3 rounded-xl px-3 py-2 text-sm ${notice.tone === "done" ? "bg-[#e5f4ef] text-[var(--teal)]" : "bg-[#f8e6e1] text-[var(--clay)]"}`}
        >
          <span>{notice.text}</span>
          <button type="button" className="shrink-0 underline" onClick={() => setNotices((current) => current.filter((item) => item.key !== notice.key))}>
            Dismiss
          </button>
        </p>
      ))}
    </div>
  );
}

export function Elapsed({ since }: { since: string }) {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const seconds = Math.max(0, Math.floor((now - new Date(since).getTime()) / 1000));
  const minutes = Math.floor(seconds / 60);
  const rest = seconds % 60;
  return <span>{minutes}:{rest.toString().padStart(2, "0")}</span>;
}

export function StatusBadge({ status }: { status: string }) {
  const tone =
    status === "completed"
      ? "bg-[#e5f4ef] text-[var(--teal)]"
      : status === "failed"
        ? "bg-[#f8e6e1] text-[var(--clay)]"
        : status === "processing"
          ? "bg-[#e7f0f8] text-[#1d4f73]"
          : "bg-[#f4ead2] text-[var(--gold)]";
  return <span className={`rounded-full px-2.5 py-1 text-xs uppercase tracking-wide ${tone}`}>{status}</span>;
}

export function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="card p-5">
      <h2 className="mb-3 text-xl">{title}</h2>
      {children}
    </section>
  );
}
