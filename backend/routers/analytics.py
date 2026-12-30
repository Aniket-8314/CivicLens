from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

import models
from database import get_db
from services.ai_service import generate_weekly_digest_text

router = APIRouter(
    prefix="/analytics",
    tags=["Analytics"],
)


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


@router.get("/summary")
def get_analytics_summary(db: Session = Depends(get_db)):
    active_query = db.query(models.Issue).filter(models.Issue.status != models.IssueStatus.WITHDRAWN)
    total_issues = active_query.count()

    status_counts = (
        db.query(models.Issue.status, func.count(models.Issue.id))
        .filter(models.Issue.status != models.IssueStatus.WITHDRAWN)
        .group_by(models.Issue.status)
        .all()
    )
    category_counts = (
        db.query(models.Issue.category, func.count(models.Issue.id))
        .filter(models.Issue.status != models.IssueStatus.WITHDRAWN)
        .group_by(models.Issue.category)
        .all()
    )

    all_issues = active_query.all()
    now = datetime.now(timezone.utc)

    resolution_hours = []
    sla_met_count = 0
    resolved_with_sla = 0
    overdue_count = 0

    for issue in all_issues:
        if issue.status == models.IssueStatus.RESOLVED:
            if issue.created_at and issue.updated_at:
                hours = max(0.0, (_as_utc(issue.updated_at) - _as_utc(issue.created_at)).total_seconds() / 3600.0)
                resolution_hours.append(hours)
                if issue.sla_due_at:
                    resolved_with_sla += 1
                    if _as_utc(issue.updated_at) <= _as_utc(issue.sla_due_at):
                        sla_met_count += 1
        elif issue.sla_due_at and _as_utc(issue.sla_due_at) < now:
            overdue_count += 1

    avg_resolution_hours = round(sum(resolution_hours) / len(resolution_hours), 1) if resolution_hours else 0.0
    sla_compliance_pct = round((sla_met_count / resolved_with_sla) * 100, 1) if resolved_with_sla else 100.0

    # 7-day daily trend (submitted vs resolved)
    daily_trends = []
    for days_ago in range(6, -1, -1):
        day_date = (now - timedelta(days=days_ago)).date()
        submitted = sum(1 for i in all_issues if i.created_at and _as_utc(i.created_at).date() == day_date)
        resolved = sum(
            1
            for i in all_issues
            if i.status == models.IssueStatus.RESOLVED and i.updated_at and _as_utc(i.updated_at).date() == day_date
        )
        daily_trends.append({"date": day_date.strftime("%b %d"), "submitted": submitted, "resolved": resolved})

    heatmap_points = [
        [issue.latitude, issue.longitude, min(1.0, 0.35 + (issue.severity or 3) * 0.13)]
        for issue in all_issues
    ]

    return {
        "total": total_issues,
        "by_status": {st.value if hasattr(st, "value") else st: count for st, count in status_counts},
        "by_category": {cat.value if hasattr(cat, "value") else cat: count for cat, count in category_counts},
        "avg_resolution_hours": avg_resolution_hours,
        "sla_compliance_pct": sla_compliance_pct,
        "overdue_count": overdue_count,
        "daily_trends": daily_trends,
        "heatmap_points": heatmap_points,
    }


@router.get("/weekly-digest")
async def get_weekly_digest(db: Session = Depends(get_db)):
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    recent_issues = (
        db.query(models.Issue)
        .filter(
            models.Issue.created_at >= cutoff,
            models.Issue.status != models.IssueStatus.WITHDRAWN,
        )
        .all()
    )

    by_category = Counter(
        issue.category.value if hasattr(issue.category, "value") else str(issue.category)
        for issue in recent_issues
    )
    resolved_count = sum(1 for issue in recent_issues if issue.status == models.IssueStatus.RESOLVED)
    landmark_counts = Counter(
        issue.landmark.strip() for issue in recent_issues if issue.landmark and issue.landmark.strip()
    )
    top_landmarks = [name for name, _ in landmark_counts.most_common(3)]

    stats = {
        "period_days": 7,
        "total_new": len(recent_issues),
        "resolved_count": resolved_count,
        "by_category": dict(by_category),
        "top_landmarks": top_landmarks,
    }
    summary, ai_provider = await generate_weekly_digest_text(stats)
    return {**stats, "summary": summary, "ai_provider": ai_provider}
