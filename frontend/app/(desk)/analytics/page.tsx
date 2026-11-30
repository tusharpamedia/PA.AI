"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { analytics, errorText } from "@/lib/api";
import { useCurrentUser, useOrganizationScope } from "@/components/Shell";
import type { AnalyticsReport } from "@/lib/types";

export default function AnalyticsPage() {
  const router = useRouter();
  const user = useCurrentUser();
  const scope = useOrganizationScope();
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
  }, [router, user, scope]);

  return (
    <div className="space-y-6">
      <div>
        <p className="eyebrow">Analytics</p>
        <h1 className="page-title">How the desk is being used</h1>
        <p className="mt-2 max-w-2xl text-[var(--muted)]">
          {report
            ? `Last ${report.window_days} days · ${report.scope}`
            : "People, uploads, questions, and summary results."}
        </p>
      </div>
      {error ? <p className="text-[var(--clay)]">{error}</p> : null}
      {!report && !error ? <p className="text-[var(--muted)]">Loading analytics…</p> : null}
      {report ? <ReportView report={report} /> : null}
    </div>
  );
}

function ReportView({ report }: { report: AnalyticsReport }) {
  const quiet = report.trend.every((day) => day.events === 0);
  const maxFeature = Math.max(1, ...report.features.map((item) => item.count));
  const summaryTotal = report.totals.summaries_completed + report.totals.summaries_failed + report.totals.summaries_open;

  return (
    <>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Metric label="Active people" value={String(report.totals.active_users)} hint={`${report.totals.sign_ins} sign-ins`} />
        <Metric label="Files uploaded" value={String(report.totals.uploads)} hint={`${report.totals.projects_created} new projects`} />
        <Metric label="Questions asked" value={String(report.totals.asks)} hint="Questions sent from Ask" />
        <Metric label="Estimated cost" value={money(report.totals.estimated_cost_usd)} hint="Based on recorded model tokens" />
      </div>

      <section className="card p-5">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-xl">Last 14 days</h2>
            <p className="mt-1 text-sm text-[var(--muted)]">Each group is one day. The label is the day and month, such as 17 Nov.</p>
          </div>
          <div className="flex gap-4 text-xs text-[var(--muted)]">
            <span className="inline-flex items-center gap-1"><i className="inline-block h-2.5 w-2.5 rounded-sm bg-[var(--teal)]" /> Questions</span>
            <span className="inline-flex items-center gap-1"><i className="inline-block h-2.5 w-2.5 rounded-sm bg-[#c4a15a]" /> Uploads</span>
          </div>
        </div>
        {quiet ? (
          <p className="mt-6 rounded-xl bg-[var(--paper)] px-4 py-6 text-sm text-[var(--muted)]">
            No questions or uploads were recorded in these 14 days. New activity will show up here.
          </p>
        ) : (
          <TrendChart trend={report.trend} />
        )}
      </section>

      <div className="grid gap-4 lg:grid-cols-[1.2fr_0.8fr]">
        <section className="card p-5">
          <h2 className="text-xl">People and workload</h2>
          <p className="mt-1 text-sm text-[var(--muted)]">Who uploaded files and who asked questions.</p>
          {report.users.length === 0 ? <p className="mt-4 text-sm text-[var(--muted)]">No one has recorded activity in this window yet.</p> : null}
          <ul className="mt-3 divide-y divide-[var(--line)]">
            {report.users.map((person) => (
              <li key={person.username} className="py-3 text-sm">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <p className="font-medium">{person.username}</p>
                  <p className="text-[var(--muted)]">{money(person.estimated_cost_usd)}</p>
                </div>
                <p className="mt-1 text-[var(--muted)]">
                  {person.organization} · {person.uploads} uploads · {person.asks} questions · {person.events} actions
                </p>
                <Workload asks={person.asks} uploads={person.uploads} />
              </li>
            ))}
          </ul>
        </section>
        <div className="space-y-4">
          <section className="card p-5">
            <h2 className="text-xl">What people use</h2>
            {report.features.length === 0 ? <p className="mt-3 text-sm text-[var(--muted)]">No recorded actions yet.</p> : null}
            <ul className="mt-4 space-y-3">
              {report.features.map((item) => (
                <li key={item.feature}>
                  <div className="flex justify-between text-sm">
                    <span>{item.feature}</span>
                    <span className="tabular-nums text-[var(--muted)]">{item.count}</span>
                  </div>
                  <div className="mt-1 h-2 overflow-hidden rounded-full bg-[var(--line)]">
                    <div className="h-full rounded-full bg-[var(--teal)]" style={{ width: `${(item.count / maxFeature) * 100}%` }} />
                  </div>
                </li>
              ))}
            </ul>
          </section>
          <section className="card p-5">
            <h2 className="text-xl">Summary results</h2>
            <SummaryBar
              completed={report.totals.summaries_completed}
              failed={report.totals.summaries_failed}
              open={report.totals.summaries_open}
              total={summaryTotal}
            />
            <ul className="mt-4 space-y-2 text-sm">
              <li className="flex justify-between"><span>Finished</span><span>{report.totals.summaries_completed}</span></li>
              <li className="flex justify-between"><span>Failed</span><span>{report.totals.summaries_failed}</span></li>
              <li className="flex justify-between"><span>Still working</span><span>{report.totals.summaries_open}</span></li>
              <li className="flex justify-between"><span>Average time</span><span>{report.totals.average_summary_seconds ? `${report.totals.average_summary_seconds}s` : "—"}</span></li>
            </ul>
            <p className="mt-4 text-xs text-[var(--muted)]">
              File and summary counts cover the last {report.window_days} days. Cost is an estimate and stays at $0 until a new summary or question records tokens.
            </p>
          </section>
        </div>
      </div>
    </>
  );
}

function TrendChart({ trend }: { trend: AnalyticsReport["trend"] }) {
  const max = Math.max(1, ...trend.map((day) => Math.max(day.asks, day.uploads)));
  return (
    <div className="mt-6 overflow-x-auto">
      <div className="flex h-52 min-w-[640px] items-end gap-2">
        {trend.map((day) => (
          <div key={day.date} className="flex flex-1 flex-col items-center gap-2">
            <div className="flex h-40 w-full items-end justify-center gap-1">
              <Bar value={day.asks} max={max} tone="bg-[var(--teal)]" label={`${dayLabel(day.date)}: ${day.asks} questions`} />
              <Bar value={day.uploads} max={max} tone="bg-[#c4a15a]" label={`${dayLabel(day.date)}: ${day.uploads} uploads`} />
            </div>
            <span className="text-[10px] text-[var(--muted)]">{dayLabel(day.date)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function Bar({ value, max, tone, label }: { value: number; max: number; tone: string; label: string }) {
  const height = value === 0 ? 4 : Math.max(8, (value / max) * 100);
  return <span className={`w-2 rounded-t ${tone}`} style={{ height: `${height}%` }} title={label} />;
}

function Workload({ asks, uploads }: { asks: number; uploads: number }) {
  const total = Math.max(1, asks + uploads);
  return (
    <div className="mt-2 flex h-2 overflow-hidden rounded-full bg-[var(--line)]">
      <span className="bg-[var(--teal)]" style={{ width: `${(asks / total) * 100}%` }} />
      <span className="bg-[#c4a15a]" style={{ width: `${(uploads / total) * 100}%` }} />
    </div>
  );
}

function SummaryBar({ completed, failed, open, total }: { completed: number; failed: number; open: number; total: number }) {
  if (!total) return <p className="mt-3 text-sm text-[var(--muted)]">No summaries in this window.</p>;
  return (
    <div className="mt-4 flex h-3 overflow-hidden rounded-full bg-[var(--line)]">
      <span className="bg-[var(--teal)]" style={{ width: `${(completed / total) * 100}%` }} title={`${completed} finished`} />
      <span className="bg-[var(--clay)]" style={{ width: `${(failed / total) * 100}%` }} title={`${failed} failed`} />
      <span className="bg-[#c4a15a]" style={{ width: `${(open / total) * 100}%` }} title={`${open} still working`} />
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

function dayLabel(iso: string) {
  const [year, month, day] = iso.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1, day)).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
}

function money(value: string) {
  const amount = Number(value);
  if (!Number.isFinite(amount) || amount === 0) return "$0";
  return amount < 0.01 ? "< $0.01" : `$${amount.toFixed(2)}`;
}
