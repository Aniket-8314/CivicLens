from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
import math
import re
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

import auth
import models
import schemas
from database import get_db, supabase

router = APIRouter(
    prefix="/issues",
    tags=["issues"],
)

MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
RATE_LIMIT_WINDOW_MINUTES = 10
MAX_ISSUES_PER_WINDOW = 5
MAX_UPLOADS_PER_WINDOW = 10


def _enforce_rate_limit(db: Session, key: str, max_hits: int, window_minutes: int = RATE_LIMIT_WINDOW_MINUTES) -> None:
    """Enforce a Postgres-backed sliding-window rate limit."""
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=window_minutes)
    db.query(models.RateLimit).filter(
        models.RateLimit.key == key,
        models.RateLimit.created_at < cutoff,
    ).delete(synchronize_session=False)

    recent_hits = db.query(models.RateLimit).filter(
        models.RateLimit.key == key,
        models.RateLimit.created_at >= cutoff,
    ).count()

    if recent_hits >= max_hits:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded. Try again in {window_minutes} minutes.",
        )

    db.add(models.RateLimit(key=key))
    db.commit()


def _haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return great-circle distance in meters between two lat/lng coordinates."""
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _text_similarity(text_a: str, text_b: str) -> float:
    """Compute blended token-overlap and sequence similarity in [0, 1]."""
    norm_a = re.sub(r"\s+", " ", text_a.lower()).strip()
    norm_b = re.sub(r"\s+", " ", text_b.lower()).strip()
    if not norm_a or not norm_b:
        return 0.0

    tokens_a = set(re.findall(r"[a-z0-9]+", norm_a))
    tokens_b = set(re.findall(r"[a-z0-9]+", norm_b))
    jaccard = len(tokens_a & tokens_b) / len(tokens_a | tokens_b) if (tokens_a | tokens_b) else 0.0
    seq = SequenceMatcher(None, norm_a, norm_b).ratio()
    return round(0.6 * jaccard + 0.4 * seq, 3)


def _serialize_issues(issues: List[models.Issue], db: Session, current_user: Optional[dict]) -> List[schemas.IssueResponse]:
    """Attach `has_upvoted` flag for the authenticated user without N+1 queries."""
    upvoted_ids = set()
    if current_user and issues:
        user_id = int(current_user["sub"])
        issue_ids = [issue.id for issue in issues]
        rows = (
            db.query(models.Upvote.issue_id)
            .filter(models.Upvote.user_id == user_id, models.Upvote.issue_id.in_(issue_ids))
            .all()
        )
        upvoted_ids = {row[0] for row in rows}

    results = []
    for issue in issues:
        item = schemas.IssueResponse.model_validate(issue)
        item.has_upvoted = issue.id in upvoted_ids
        results.append(item)
    return results


@router.post("/create", response_model=schemas.IssueResponse, status_code=status.HTTP_201_CREATED)
def create_issue(
    issue: schemas.IssueCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(auth.get_current_user),
):
    user_id = int(current_user["sub"])
    _enforce_rate_limit(db, f"create_issue:user:{user_id}", MAX_ISSUES_PER_WINDOW)

    new_issue = models.Issue(
        **issue.model_dump(),
        reporter_id=user_id,
    )

    db.add(new_issue)
    db.commit()
    db.refresh(new_issue)

    return _serialize_issues([new_issue], db, current_user)[0]


@router.post("/check-duplicates", response_model=schemas.DuplicateCheckResponse)
def check_duplicates(
    payload: schemas.DuplicateCheckRequest,
    db: Session = Depends(get_db),
    current_user: Optional[dict] = Depends(auth.get_optional_current_user),
):
    """Find nearby open issues with similar category/text before creating a new ticket."""
    # Coarse bounding box (~1 deg lat ~ 111 km) before exact Haversine check
    lat_delta = payload.radius_meters / 111000.0
    cos_lat = max(math.cos(math.radians(payload.latitude)), 0.1)
    lon_delta = payload.radius_meters / (111000.0 * cos_lat)

    open_statuses = [models.IssueStatus.REPORTED, models.IssueStatus.IN_PROGRESS]
    candidates = (
        db.query(models.Issue)
        .filter(
            models.Issue.status.in_(open_statuses),
            models.Issue.latitude.between(payload.latitude - lat_delta, payload.latitude + lat_delta),
            models.Issue.longitude.between(payload.longitude - lon_delta, payload.longitude + lon_delta),
        )
        .all()
    )

    query_text = f"{payload.title} {payload.description}"
    matched = []
    for candidate in candidates:
        dist = _haversine_meters(payload.latitude, payload.longitude, candidate.latitude, candidate.longitude)
        if dist > payload.radius_meters:
            continue

        sim = _text_similarity(query_text, f"{candidate.title} {candidate.description}")
        same_category = candidate.category == payload.category
        if same_category and (sim >= 0.25 or dist <= 75.0):
            matched.append((candidate, round(dist, 1), sim))
        elif sim >= 0.45:
            matched.append((candidate, round(dist, 1), sim))

    matched.sort(key=lambda item: (-item[2], item[1]))
    serialized = _serialize_issues([m[0] for m in matched[:5]], db, current_user)
    return schemas.DuplicateCheckResponse(
        duplicates=[
            schemas.DuplicateCandidate(
                issue=serialized[idx],
                distance_meters=matched[idx][1],
                similarity_score=matched[idx][2],
            )
            for idx in range(len(serialized))
        ]
    )


@router.post("/upload-image")
async def upload_image(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(auth.get_current_user),
):
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File provided is not an image.",
        )

    file_bytes = await file.read()
    if len(file_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Image must be 5 MB or smaller.",
        )

    if supabase is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Image storage is not configured.",
        )

    user_id = int(current_user["sub"])
    _enforce_rate_limit(db, f"upload_image:user:{user_id}", MAX_UPLOADS_PER_WINDOW)

    file_extension = file.filename.split(".")[-1] if file.filename and "." in file.filename else "jpg"
    unique_filename = f"{uuid.uuid4()}.{file_extension}"

    try:
        supabase.storage.from_("issue-images").upload(
            path=unique_filename,
            file=file_bytes,
            file_options={"content-type": file.content_type},
        )
        image_url = supabase.storage.from_("issue-images").get_public_url(unique_filename)
        return {"image_url": image_url}
    except Exception as e:
        print("SUPABASE ERROR:", repr(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Image upload failed.")


@router.get("/fetch", response_model=List[schemas.IssueResponse])
def get_issues(
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(50, ge=1, le=100, description="Number of records to return"),
    category: Optional[models.IssueCategory] = None,
    issue_status: Optional[models.IssueStatus] = Query(None, alias="status"),
    search: Optional[str] = Query(None, description="Search title, description, or landmark"),
    sort: str = Query("upvotes", pattern="^(upvotes|newest)$"),
    db: Session = Depends(get_db),
    current_user: Optional[dict] = Depends(auth.get_optional_current_user),
):
    query = db.query(models.Issue)

    if category:
        query = query.filter(models.Issue.category == category)

    if issue_status:
        query = query.filter(models.Issue.status == issue_status)

    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                models.Issue.title.ilike(pattern),
                models.Issue.description.ilike(pattern),
                models.Issue.landmark.ilike(pattern),
            )
        )

    if sort == "newest":
        query = query.order_by(models.Issue.created_at.desc())
    else:
        query = query.order_by(models.Issue.upvote_count.desc(), models.Issue.created_at.desc())

    issues = query.offset(skip).limit(limit).all()
    return _serialize_issues(issues, db, current_user)


@router.get("/{issue_id}", response_model=schemas.IssueResponse)
def get_single_issue(
    issue_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[dict] = Depends(auth.get_optional_current_user),
):
    issue = db.query(models.Issue).filter(models.Issue.id == issue_id).first()
    if not issue:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found")
    return _serialize_issues([issue], db, current_user)[0]


@router.patch("/{issue_id}/status", response_model=schemas.IssueResponse)
def update_issue_status(
    issue_id: int,
    status_update: schemas.IssueStatusUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(auth.get_current_user),
):
    if not current_user.get("is_authority"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You don't have permission to change issue status.",
        )

    issue = db.query(models.Issue).filter(models.Issue.id == issue_id).first()
    if not issue:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found")

    issue.status = status_update.status
    db.commit()
    db.refresh(issue)
    return _serialize_issues([issue], db, current_user)[0]


@router.post("/{id}/upvote", response_model=schemas.IssueResponse)
def toggle_upvote(
    id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(auth.get_current_user),
):
    user_id = int(current_user["sub"])
    issue = db.query(models.Issue).filter(models.Issue.id == id).first()

    if not issue:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found")

    existing_upvote = db.query(models.Upvote).filter(
        models.Upvote.issue_id == id,
        models.Upvote.user_id == user_id,
    ).first()

    if existing_upvote:
        db.delete(existing_upvote)
        issue.upvote_count = max(0, issue.upvote_count - 1)
    else:
        db.add(models.Upvote(issue_id=id, user_id=user_id))
        issue.upvote_count += 1

    db.commit()
    db.refresh(issue)
    return _serialize_issues([issue], db, current_user)[0]
