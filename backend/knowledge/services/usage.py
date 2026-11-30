"""Activity and model-usage records for the admin analytics page."""

import logging
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.conf import settings
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from knowledge.models import Document, ProcessingJob, UsageEvent
from knowledge.organizations import active_scope, organization_of
from knowledge.roles import ADMIN, SUPER_ADMIN, dashboard_role
from knowledge.services.ai import usage_totals

logger = logging.getLogger(__name__)

FEATURE_LABELS = {
    UsageEvent.Action.LOGIN: "Sign in",
    UsageEvent.Action.UPLOAD: "Upload Markdown",
    UsageEvent.Action.SUMMARIZE: "Summarize Markdown",
    UsageEvent.Action.ASK: "Ask",
    UsageEvent.Action.SEARCH: "Search",
    UsageEvent.Action.RETRY: "Retry summary",
    UsageEvent.Action.REVIEW: "Review summary",
    UsageEvent.Action.PROJECT: "Create project",
}


def record_event(user, action: str, *, model: str = "", tokens: tuple[int, int] | None = None) -> None:
    try:
        incoming, outgoing = tokens if tokens is not None else (0, 0)
        if tokens is None and action in (UsageEvent.Action.ASK, UsageEvent.Action.SUMMARIZE):
            incoming, outgoing = usage_totals()
        rate_in = Decimal(str(settings.SONNET_INPUT_USD_PER_MILLION))
        rate_out = Decimal(str(settings.SONNET_OUTPUT_USD_PER_MILLION))
        cost = (Decimal(incoming) * rate_in + Decimal(outgoing) * rate_out) / Decimal(1_000_000)
        UsageEvent.objects.create(
            user=user if getattr(user, "pk", None) else None,
            organization=organization_of(user) if getattr(user, "pk", None) else "",
            action=action,
            feature=FEATURE_LABELS.get(action, action),
            model=model or (settings.ANTHROPIC_MODEL if incoming or outgoing else ""),
            input_tokens=incoming,
            output_tokens=outgoing,
            estimated_cost_usd=cost.quantize(Decimal("0.000001")),
        )
    except Exception:
        logger.exception("usage event was not saved")


def analytics_payload(actor, days: int = 30) -> dict:
    since = timezone.now() - timedelta(days=days)
    events = UsageEvent.objects.filter(created_at__gte=since)
    documents = Document.objects.filter(uploaded_at__gte=since)
    jobs = ProcessingJob.objects.filter(created_at__gte=since)
    scope = active_scope()
    if dashboard_role(actor) == ADMIN:
        scope = organization_of(actor) or ""
    if scope == "":
        events = events.none()
        documents = documents.none()
        jobs = jobs.none()
    elif scope:
        events = events.filter(organization=scope)
        documents = documents.filter(uploader__desk_profile__organization=scope)
        jobs = jobs.filter(document__uploader__desk_profile__organization=scope)
    elif dashboard_role(actor) != SUPER_ADMIN:
        events = events.none()
        documents = documents.none()
        jobs = jobs.none()

    totals = events.aggregate(
        events=Count("id"),
        input_tokens=Sum("input_tokens"),
        output_tokens=Sum("output_tokens"),
        estimated_cost_usd=Sum("estimated_cost_usd"),
    )
    action_rows = list(events.values("action").annotate(count=Count("id")).order_by("-count"))
    counts = {row["action"]: row["count"] for row in action_rows}
    job_counts = {
        row["status"]: row["count"]
        for row in jobs.values("status").annotate(count=Count("id"))
    }
    finished = jobs.filter(finished_at__isnull=False, started_at__isnull=False)
    durations = [
        (job.finished_at - job.started_at).total_seconds()
        for job in finished.only("started_at", "finished_at")[:200]
    ]

    people = []
    grouped = (
        events.values("user_id", "user__username", "organization")
        .annotate(
            events=Count("id"),
            asks=Count("id", filter=_action(UsageEvent.Action.ASK)),
            uploads=Count("id", filter=_action(UsageEvent.Action.UPLOAD)),
            input_tokens=Sum("input_tokens"),
            output_tokens=Sum("output_tokens"),
            estimated_cost_usd=Sum("estimated_cost_usd"),
        )
        .order_by("-events", "user__username")[:12]
    )
    for row in grouped:
        people.append(
            {
                "username": row["user__username"] or "Removed user",
                "organization": row["organization"] or "—",
                "events": row["events"],
                "asks": row["asks"],
                "uploads": row["uploads"],
                "input_tokens": row["input_tokens"] or 0,
                "output_tokens": row["output_tokens"] or 0,
                "estimated_cost_usd": _money(row["estimated_cost_usd"]),
            }
        )

    trend = []
    by_day = {
        _day_key(row["day"]): row
        for row in events.annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(
            events=Count("id"),
            asks=Count("id", filter=_action(UsageEvent.Action.ASK)),
            uploads=Count("id", filter=_action(UsageEvent.Action.UPLOAD)),
            input_tokens=Sum("input_tokens"),
            estimated_cost_usd=Sum("estimated_cost_usd"),
        )
    }
    for offset in range(days - 1, -1, -1):
        day = (timezone.localdate() - timedelta(days=offset)).isoformat()
        row = by_day.get(day, {})
        trend.append(
            {
                "date": day,
                "events": row.get("events", 0),
                "asks": row.get("asks", 0),
                "uploads": row.get("uploads", 0),
                "input_tokens": row.get("input_tokens") or 0,
                "estimated_cost_usd": _money(row.get("estimated_cost_usd")),
            }
        )

    return {
        "window_days": days,
        "scope": scope or ("both organizations" if dashboard_role(actor) == SUPER_ADMIN else "your organization"),
        "model": settings.ANTHROPIC_MODEL,
        "totals": {
            "events": totals["events"] or 0,
            "active_users": events.values("user_id").distinct().count(),
            "asks": counts.get(UsageEvent.Action.ASK, 0),
            "uploads": documents.count(),
            "searches": counts.get(UsageEvent.Action.SEARCH, 0),
            "sign_ins": counts.get(UsageEvent.Action.LOGIN, 0),
            "projects_created": counts.get(UsageEvent.Action.PROJECT, 0),
            "summaries_completed": job_counts.get(ProcessingJob.Status.SUCCEEDED, 0),
            "summaries_failed": job_counts.get(ProcessingJob.Status.FAILED, 0),
            "summaries_open": job_counts.get(ProcessingJob.Status.QUEUED, 0) + job_counts.get(ProcessingJob.Status.RUNNING, 0),
            "input_tokens": totals["input_tokens"] or 0,
            "output_tokens": totals["output_tokens"] or 0,
            "estimated_cost_usd": _money(totals["estimated_cost_usd"]),
            "average_summary_seconds": round(sum(durations) / len(durations)) if durations else 0,
        },
        "features": [
            {"feature": FEATURE_LABELS.get(row["action"], row["action"]), "count": row["count"]}
            for row in action_rows
        ],
        "users": people,
        "trend": trend[-14:],
    }


def _day_key(value) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)[:10]


def _action(action: str):
    from django.db.models import Q

    return Q(action=action)


def _money(value) -> str:
    amount = value if isinstance(value, Decimal) else Decimal(value or 0)
    return f"{amount.quantize(Decimal('0.0001'))}"
