"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { analytics, errorText } from "@/lib/api";
import { useCurrentUser } from "@/components/Shell";
import type { AnalyticsReport } from "@/lib/types";

export default function AnalyticsPage() {
  const router = useRouter();
  const user = useCurrentUser();
  const [report, setReport] = useState<AnalyticsReport | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!user) return;
    if (user.role === "normal") {
      router.replace("/projects");
      return;
    }
    analytics()
      .then(setReport)
      .catch((caught) => setError(errorText(caught, "Analytics could not be loaded.")));
  }, [router, user]);

  const maxEvents = Math.max(1, ...(report?.trend.map((day) => day.events) || [1]));

  return (
    <div className="space-y-6">
      <div>
        <p className="eyebrow">Analytics</p>
        <h1 className="page-title">How the desk is being used</h1>
        <p className="mt-2 max-w-2xl text-[var(--muted)]">
          {report
            ? `Last ${report.window_days} days · ${report.scope} · ${report.model}`
            : "Activity, summaries, questions, and estimated model cost."}
        </p>
      </div>
      {error ? <p className="text-[var(--clay)]">{error}</p> : null}
      {!report && !error ? <p className="text-[var(--muted)]">Loading analytics…</p> : null}
      {report ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Metric label="Active people" value={String(report.totals.active_users)} hint={`${report.totals.sign_ins} sign-ins · ${report.totals.events} actions`} />
            <Metric label="Uploads" value={String(report.totals.uploads)} hint={`${report.totals.projects_created} new projects`} />
            <Metric label="Questions" value={String(report.totals.asks)} hint={`${report.totals.searches} searches`} />
            <Metric label="Estimated cost" value={`$${report.totals.estimated_cost_usd}`} hint={`${report.totals.input_tokens.toLocaleString()} in · ${report.totals.output_tokens.toLocaleString()} out`} />
          </div>

          <section className="card p-5">
            <h2 className="text-xl">Usage over time</h2>
            <p className="mt-1 text-sm text-[var(--muted)]">Daily actions, with questions and uploads called out.</p>
            <ul className="mt-4 space-y-2">
              {report.trend.map((day) => (
                <li key={day.date} className="grid grid-cols-[72px_1fr_auto] items-center gap-3 text-sm">
                  <span className="text-[var(--muted)]">{day.date.slice(5)}</span>
                  <span className="h-2 overflow-hidden rounded-full bg-[var(--line)]">
                    <span className="block h-full rounded-full bg-[var(--teal)]" style={{ width: `${Math.max(4, (day.events / maxEvents) * 100)}%` }} />
                  </span>
                  <span className="tabular-nums text-[var(--muted)]">{day.events} · {day.asks} asks · {day.uploads} uploads</span>
                </li>
              ))}
            </ul>
          </section>

          <div className="grid gap-4 lg:grid-cols-[1.3fr_0.7fr]">
            <section className="card p-5">
              <h2 className="text-xl">People and workload</h2>
              <p className="mt-1 text-sm text-[var(--muted)]">Who is uploading, asking, and using the model.</p>
              {report.users.length === 0 ? <p className="mt-4 text-sm text-[var(--muted)]">No activity in this window yet.</p> : null}
              <ul className="mt-3 divide-y divide-[var(--line)]">
                {report.users.map((person) => (
                  <li key={person.username} className="flex flex-wrap items-baseline justify-between gap-2 py-3 text-sm">
                    <div>
                      <p className="font-medium">{person.username}</p>
                      <p className="text-[var(--muted)]">{person.organization} · {person.uploads} uploads · {person.asks} questions</p>
                    </div>
                    <p className="text-[var(--muted)]">{person.events} actions · {(person.input_tokens + person.output_tokens).toLocaleString()} tokens · ${person.estimated_cost_usd}</p>
                  </li>
                ))}
              </ul>
            </section>
            <section className="card p-5">
              <h2 className="text-xl">Features</h2>
              <ul className="mt-3 space-y-2 text-sm">
                {report.features.map((item) => (
                  <li key={item.feature} className="flex justify-between gap-3">
                    <span>{item.feature}</span>
                    <span className="tabular-nums text-[var(--muted)]">{item.count}</span>
                  </li>
                ))}
              </ul>
              <h2 className="mt-6 text-xl">Summaries</h2>
              <ul className="mt-3 space-y-2 text-sm">
                <li className="flex justify-between"><span>Completed</span><span>{report.totals.summaries_completed}</span></li>
                <li className="flex justify-between"><span>Failed</span><span>{report.totals.summaries_failed}</span></li>
                <li className="flex justify-between"><span>Still open</span><span>{report.totals.summaries_open}</span></li>
                <li className="flex justify-between"><span>Average time</span><span>{report.totals.average_summary_seconds}s</span></li>
              </ul>
              <p className="mt-4 text-xs text-[var(--muted)]">
                File and summary counts cover the last {report.window_days} days. People, questions, and cost start from activity recorded after this dashboard was added. Cost uses an estimate of $3 per million input tokens and $15 per million output tokens.
              </p>
            </section>
          </div>
        </>
      ) : null}
    </div>
  );
}

function Metric({ label, value, hint }: { label: string; value: string; hint: string }) {
  return (
    <section className="card p-4">
      <p className="text-xs uppercase tracking-[0.14em] text-[var(--muted)]">{label}</p>
      <p className="mt-2 text-3xl font-semibold tracking-tight">{value}</p>
      <p className="mt-1 text-sm text-[var(--muted)]">{hint}</p>
    </section>
  );
}
