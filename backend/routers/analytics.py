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


@router.get("/summary")
def get_analytics_summary(db: Session = Depends(get_db)):
    total_issues = db.query(models.Issue).count()

    status_counts = (
        db.query(models.Issue.status, func.count(models.Issue.id))
        .group_by(models.Issue.status)
        .all()
    )
    category_counts = (
        db.query(models.Issue.category, func.count(models.Issue.id))
        .group_by(models.Issue.category)
        .all()
    )

    return {
        "total": total_issues,
        "by_status": {st.value if hasattr(st, "value") else st: count for st, count in status_counts},
        "by_category": {cat.value if hasattr(cat, "value") else cat: count for cat, count in category_counts},
    }


@router.get("/weekly-digest")
async def get_weekly_digest(db: Session = Depends(get_db)):
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    recent_issues = db.query(models.Issue).filter(models.Issue.created_at >= cutoff).all()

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
