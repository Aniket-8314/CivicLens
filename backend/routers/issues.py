import csv
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
import io
import json
import math
import os
import re
import uuid
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

import auth
import models
import schemas
from database import get_db, supabase
from services.ai_service import (
    analyze_issue_preview,
    compute_priority_score,
    cosine_similarity,
    get_text_embedding,
)
from services.notification_service import send_status_notification

router = APIRouter(
    prefix="/issues",
    tags=["issues"],
)

MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
RATE_LIMIT_WINDOW_MINUTES = 10
MAX_ISSUES_PER_WINDOW = 5
MAX_UPLOADS_PER_WINDOW = 10
SLA_TARGET_HOURS = {
    "Electricity": 24,
    "Water": 48,
    "Sanitation": 48,
    "Road": 72,
}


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


def _can_view_withdrawn(issue: models.Issue, current_user: Optional[dict]) -> bool:
    """Withdrawn issues are private: visible only to the original reporter, authorities, and admins."""
    if issue.status != models.IssueStatus.WITHDRAWN:
        return True
    if not current_user:
        return False
    if current_user.get("is_authority") or current_user.get("role") == "admin":
        return True
    try:
        return issue.reporter_id == int(current_user["sub"])
    except (KeyError, TypeError, ValueError):
        return False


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

    now = datetime.now(timezone.utc)
    results = []
    for issue in issues:
        item = schemas.IssueResponse.model_validate(issue)
        item.has_upvoted = issue.id in upvoted_ids
        item.assigned_to_name = issue.assigned_to.full_name if issue.assigned_to else None
        item.supervising_authority_name = (
            issue.supervising_authority.full_name if issue.supervising_authority else None
        )
        item.assigned_workers = [
            schemas.AssignedWorkerInfo(
                id=a.worker.id,
                full_name=a.worker.full_name,
                role=a.worker.role,
            )
            for a in (issue.worker_assignments or [])
            if a.worker
        ]
        if issue.sla_due_at is not None and issue.status not in (
            models.IssueStatus.RESOLVED,
            models.IssueStatus.WITHDRAWN,
        ):
            due = issue.sla_due_at if issue.sla_due_at.tzinfo else issue.sla_due_at.replace(tzinfo=timezone.utc)
            item.is_overdue = due < now
        else:
            item.is_overdue = False
        results.append(item)
    return results


@router.post("/analyze-preview", response_model=schemas.IssueAnalyzeResponse)
async def analyze_issue(
    title: str = Form(""),
    description: str = Form(""),
    landmark: str = Form(""),
    file: Optional[UploadFile] = File(None),
    current_user: dict = Depends(auth.get_current_user),
):
    image_bytes = None
    mime_type = None
    if file is not None:
        if not file.content_type or not file.content_type.startswith("image/"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File provided is not an image.")
        image_bytes = await file.read()
        if len(image_bytes) > MAX_IMAGE_BYTES:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Image must be 5 MB or smaller.")
        mime_type = file.content_type

    result = await analyze_issue_preview(
        title=title,
        description=description,
        landmark=landmark,
        image_bytes=image_bytes,
        mime_type=mime_type,
    )
    return result


@router.post("/create", response_model=schemas.IssueResponse, status_code=status.HTTP_201_CREATED)
def create_issue(
    issue: schemas.IssueCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Optional[dict] = Depends(auth.get_optional_current_user),
):
    if current_user:
        user_id = int(current_user["sub"])
        _enforce_rate_limit(db, f"create_issue:user:{user_id}", MAX_ISSUES_PER_WINDOW)
        is_anonymous = False
    else:
        user_id = None
        client_ip = request.client.host if request.client else "unknown"
        _enforce_rate_limit(db, f"create_issue:anon:{client_ip}", MAX_ISSUES_PER_WINDOW)
        is_anonymous = True

    issue_data = issue.model_dump()
    issue_data["severity"] = max(1, min(5, int(issue_data.get("severity") or 3)))
    initial_priority = compute_priority_score(
        severity=issue_data["severity"],
        upvote_count=0,
        created_at=datetime.now(timezone.utc),
        location_context=issue_data.get("location_context", "General"),
    )

    now = datetime.now(timezone.utc)
    cat_key = issue_data["category"].value if hasattr(issue_data["category"], "value") else str(issue_data["category"])
    sla_hours = SLA_TARGET_HOURS.get(cat_key, 72)

    emb = get_text_embedding(f"{issue_data.get('title', '')} {issue_data.get('description', '')}")

    new_issue = models.Issue(
        **issue_data,
        priority_score=initial_priority,
        sla_due_at=now + timedelta(hours=sla_hours),
        reporter_id=user_id,
        is_anonymous=is_anonymous,
        embedding_json=json.dumps(emb) if emb else None,
    )

    db.add(new_issue)
    db.commit()
    db.refresh(new_issue)

    db.add(
        models.IssueTimelineEvent(
            issue_id=new_issue.id,
            actor_id=user_id,
            old_status=None,
            new_status=new_issue.status.value,
            note="Reported anonymously." if is_anonymous else "Issue reported by citizen.",
        )
    )
    db.commit()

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

    open_statuses = [
        models.IssueStatus.REPORTED,
        models.IssueStatus.ACKNOWLEDGED,
        models.IssueStatus.IN_PROGRESS,
        models.IssueStatus.REOPENED,
    ]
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
    query_embedding = get_text_embedding(query_text)
    matched = []
    for candidate in candidates:
        dist = _haversine_meters(payload.latitude, payload.longitude, candidate.latitude, candidate.longitude)
        if dist > payload.radius_meters:
            continue

        sim = _text_similarity(query_text, f"{candidate.title} {candidate.description}")
        if query_embedding and candidate.embedding_json:
            try:
                cand_emb = json.loads(candidate.embedding_json)
                emb_sim = cosine_similarity(query_embedding, cand_emb)
                sim = round(max(sim, 0.5 * sim + 0.5 * emb_sim), 3)
            except Exception:
                pass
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
    request: Request,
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

    user_id = int(current_user["sub"])
    _enforce_rate_limit(db, f"upload_image:user:{user_id}", MAX_UPLOADS_PER_WINDOW)

    file_extension = file.filename.split(".")[-1] if file.filename and "." in file.filename else "jpg"
    unique_filename = f"{uuid.uuid4()}.{file_extension}"

    if supabase is None:
        os.makedirs("local_uploads", exist_ok=True)
        local_path = os.path.join("local_uploads", unique_filename)
        with open(local_path, "wb") as f:
            f.write(file_bytes)
        base = str(request.base_url).rstrip("/")
        return {"image_url": f"{base}/local-uploads/{unique_filename}"}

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
    sort: str = Query("upvotes", pattern="^(upvotes|newest|priority)$"),
    assigned_to_me: bool = Query(False, description="Filter issues assigned to current user"),
    db: Session = Depends(get_db),
    current_user: Optional[dict] = Depends(auth.get_optional_current_user),
):
    query = db.query(models.Issue)

    if assigned_to_me and current_user:
        uid = int(current_user["sub"])
        query = query.filter(
            or_(
                models.Issue.assigned_to_id == uid,
                models.Issue.supervising_authority_id == uid,
                models.Issue.worker_assignments.any(models.IssueAssignment.worker_id == uid),
            )
        )

    if category:
        query = query.filter(models.Issue.category == category)

    if issue_status:
        query = query.filter(models.Issue.status == issue_status)
        if issue_status == models.IssueStatus.WITHDRAWN:
            if not current_user:
                return []
            if not (current_user.get("is_authority") or current_user.get("role") == "admin"):
                query = query.filter(models.Issue.reporter_id == int(current_user["sub"]))
    else:
        query = query.filter(models.Issue.status != models.IssueStatus.WITHDRAWN)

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
    elif sort == "priority":
        query = query.order_by(models.Issue.priority_score.desc(), models.Issue.upvote_count.desc())
    else:
        query = query.order_by(models.Issue.upvote_count.desc(), models.Issue.created_at.desc())

    issues = query.offset(skip).limit(limit).all()
    return _serialize_issues(issues, db, current_user)


@router.get("/export/csv")
def export_issues_csv(
    db: Session = Depends(get_db),
    current_user: dict = Depends(auth.get_current_user),
):
    if not current_user.get("is_authority"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Authority access required")

    issues = (
        db.query(models.Issue)
        .filter(models.Issue.status != models.IssueStatus.WITHDRAWN)
        .order_by(models.Issue.priority_score.desc(), models.Issue.created_at.desc())
        .all()
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["ID", "Title", "Category", "Status", "Severity", "Priority", "Upvotes", "Landmark", "Assigned To", "SLA Due", "Created At"])

    for issue in issues:
        writer.writerow([
            issue.id,
            issue.title,
            issue.category.value if hasattr(issue.category, "value") else issue.category,
            issue.status.value if hasattr(issue.status, "value") else issue.status,
            issue.severity,
            issue.priority_score,
            issue.upvote_count,
            issue.landmark or "",
            issue.assigned_to.full_name if issue.assigned_to else "",
            issue.sla_due_at.isoformat() if issue.sla_due_at else "",
            issue.created_at.isoformat() if issue.created_at else "",
        ])

    buffer.seek(0)
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=civiclens-issues.csv"},
    )


@router.get("/{issue_id}", response_model=schemas.IssueResponse)
def get_single_issue(
    issue_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[dict] = Depends(auth.get_optional_current_user),
):
    issue = db.query(models.Issue).filter(models.Issue.id == issue_id).first()
    if not issue or not _can_view_withdrawn(issue, current_user):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found")
    return _serialize_issues([issue], db, current_user)[0]


@router.patch("/{issue_id}/assign", response_model=schemas.IssueResponse)
def assign_issue(
    issue_id: int,
    payload: schemas.IssueAssignRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(auth.get_current_user),
):
    if not current_user.get("is_authority"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Authority access required")

    issue = db.query(models.Issue).filter(models.Issue.id == issue_id).first()
    if not issue:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found")
    if issue.status == models.IssueStatus.WITHDRAWN:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot assign a crew to a withdrawn issue.",
        )

    actor_id = int(current_user["sub"])

    if payload.assigned_worker_ids is not None:
        worker_ids = list(dict.fromkeys(payload.assigned_worker_ids))
    elif payload.assigned_to_id is not None:
        worker_ids = [payload.assigned_to_id]
    else:
        worker_ids = []

    workers = []
    if worker_ids:
        workers = db.query(models.User).filter(models.User.id.in_(worker_ids)).all()
        if len(workers) != len(worker_ids):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="One or more assignees not found")

    # Replace field worker assignments
    db.query(models.IssueAssignment).filter(models.IssueAssignment.issue_id == issue.id).delete(
        synchronize_session=False
    )
    for wid in worker_ids:
        db.add(models.IssueAssignment(issue_id=issue.id, worker_id=wid))

    issue.assigned_to_id = worker_ids[0] if worker_ids else None
    if payload.supervising_authority_id is not None:
        auth_user = db.query(models.User).filter(models.User.id == payload.supervising_authority_id).first()
        if not auth_user or not auth_user.is_authority:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid supervising authority")
        issue.supervising_authority_id = auth_user.id
    elif issue.supervising_authority_id is None:
        issue.supervising_authority_id = actor_id

    worker_names = ", ".join(w.full_name for w in workers) if workers else "Unassigned"
    db.add(
        models.IssueTimelineEvent(
            issue_id=issue.id,
            actor_id=actor_id,
            old_status=issue.status.value,
            new_status=issue.status.value,
            note=f"Assigned field crew: {worker_names}." if workers else "Field crew assignment cleared.",
        )
    )
    db.add(
        models.AuditLog(
            actor_id=actor_id,
            action="assign_issue",
            target_type="issue",
            target_id=issue.id,
            details=f"workers=[{worker_names}], supervisor_id={issue.supervising_authority_id}",
        )
    )
    db.commit()
    db.refresh(issue)
    return _serialize_issues([issue], db, current_user)[0]


@router.patch("/{issue_id}/status", response_model=schemas.IssueResponse)
def update_issue_status(
    issue_id: int,
    status_update: schemas.IssueStatusUpdate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: dict = Depends(auth.get_current_user),
):
    user_id = int(current_user["sub"])
    issue = db.query(models.Issue).filter(models.Issue.id == issue_id).first()
    if not issue:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found")
    if issue.status == models.IssueStatus.WITHDRAWN:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Withdrawn issues cannot change status.",
        )

    is_in_crew = issue.assigned_to_id == user_id or any(a.worker_id == user_id for a in issue.worker_assignments)
    is_assigned_worker = current_user.get("role") == "field_worker" and is_in_crew
    if not current_user.get("is_authority") and not is_assigned_worker:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You don't have permission to change issue status.",
        )

    old_status = issue.status.value
    issue.status = status_update.status
    if status_update.proof_image_url is not None:
        issue.proof_image_url = status_update.proof_image_url
    if status_update.note is not None:
        issue.resolution_note = status_update.note

    db.add(
        models.IssueTimelineEvent(
            issue_id=issue.id,
            actor_id=user_id,
            old_status=old_status,
            new_status=status_update.status.value,
            note=status_update.note,
            proof_image_url=status_update.proof_image_url,
        )
    )
    db.add(
        models.AuditLog(
            actor_id=user_id,
            action="update_status",
            target_type="issue",
            target_id=issue.id,
            details=f"{old_status} -> {status_update.status.value}",
        )
    )
    db.commit()
    db.refresh(issue)

    recipient_email = issue.reporter.email if issue.reporter else (
        issue.reporter_contact if issue.reporter_contact and "@" in issue.reporter_contact else None
    )
    telegram_chat_id = issue.reporter.telegram_chat_id if issue.reporter else None
    background_tasks.add_task(
        send_status_notification,
        issue_id=issue.id,
        issue_title=issue.title,
        new_status=status_update.status.value,
        note=status_update.note,
        recipient_email=recipient_email,
        telegram_chat_id=telegram_chat_id,
    )

    return _serialize_issues([issue], db, current_user)[0]


@router.post("/{issue_id}/reopen", response_model=schemas.IssueResponse)
def reopen_issue(
    issue_id: int,
    payload: schemas.IssueActionNote,
    db: Session = Depends(get_db),
    current_user: dict = Depends(auth.get_current_user),
):
    user_id = int(current_user["sub"])
    issue = db.query(models.Issue).filter(models.Issue.id == issue_id).first()
    if not issue:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found")
    if issue.reporter_id != user_id and not current_user.get("is_authority"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the reporter or an authority can reopen this issue.")
    if issue.status != models.IssueStatus.RESOLVED:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only resolved issues can be reopened.")

    old_status = issue.status.value
    issue.status = models.IssueStatus.REOPENED
    db.add(
        models.IssueTimelineEvent(
            issue_id=issue.id,
            actor_id=user_id,
            old_status=old_status,
            new_status=models.IssueStatus.REOPENED.value,
            note=payload.note or "Reporter reopened the issue.",
        )
    )
    db.commit()
    db.refresh(issue)
    return _serialize_issues([issue], db, current_user)[0]


@router.post("/{issue_id}/confirm-fix", response_model=schemas.IssueResponse)
def confirm_fix(
    issue_id: int,
    payload: schemas.IssueActionNote,
    db: Session = Depends(get_db),
    current_user: dict = Depends(auth.get_current_user),
):
    user_id = int(current_user["sub"])
    issue = db.query(models.Issue).filter(models.Issue.id == issue_id).first()
    if not issue:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found")
    if issue.reporter_id != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the original reporter can confirm the fix.")
    if issue.status != models.IssueStatus.RESOLVED:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Issue must be resolved before confirming.")

    db.add(
        models.IssueTimelineEvent(
            issue_id=issue.id,
            actor_id=user_id,
            old_status=issue.status.value,
            new_status=issue.status.value,
            note=payload.note or "Citizen confirmed the fix.",
        )
    )
    db.commit()
    db.refresh(issue)
    return _serialize_issues([issue], db, current_user)[0]


@router.post("/{issue_id}/withdraw", response_model=schemas.IssueResponse)
def withdraw_issue(
    issue_id: int,
    payload: schemas.IssueActionNote,
    db: Session = Depends(get_db),
    current_user: dict = Depends(auth.get_current_user),
):
    """Allow the original reporter to softly withdraw an unassigned 'Reported' issue."""
    user_id = int(current_user["sub"])
    issue = db.query(models.Issue).filter(models.Issue.id == issue_id).first()
    if not issue:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found")
    if issue.reporter_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the original reporter can withdraw this issue.",
        )
    if issue.status != models.IssueStatus.REPORTED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only issues with status 'Reported' can be withdrawn.",
        )
    if issue.assigned_to_id is not None or len(issue.worker_assignments or []) > 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot withdraw an issue after a crew has been assigned.",
        )

    old_status = issue.status.value
    issue.status = models.IssueStatus.WITHDRAWN
    reason = payload.note.strip() if payload.note and payload.note.strip() else "Reporter withdrew the issue."
    db.add(
        models.IssueTimelineEvent(
            issue_id=issue.id,
            actor_id=user_id,
            old_status=old_status,
            new_status=models.IssueStatus.WITHDRAWN.value,
            note=reason,
        )
    )
    db.add(
        models.AuditLog(
            actor_id=user_id,
            action="withdraw_issue",
            target_type="issue",
            target_id=issue.id,
            details=reason,
        )
    )
    db.commit()
    db.refresh(issue)
    return _serialize_issues([issue], db, current_user)[0]


@router.delete("/{issue_id}")
def delete_issue(
    issue_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(auth.get_current_user),
):
    """Permanently delete an issue (Admin only, e.g., spam, duplicate, or privacy violation)."""
    if current_user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can permanently delete issues.",
        )
    issue = db.query(models.Issue).filter(models.Issue.id == issue_id).first()
    if not issue:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found")

    actor_id = int(current_user["sub"])
    db.add(
        models.AuditLog(
            actor_id=actor_id,
            action="delete_issue",
            target_type="issue",
            target_id=issue.id,
            details=f"Deleted '{issue.title}' ({issue.category.value}, {issue.status.value})",
        )
    )
    db.query(models.Upvote).filter(models.Upvote.issue_id == issue.id).delete(synchronize_session=False)
    db.delete(issue)
    db.commit()
    return {"status": "deleted", "issue_id": issue_id}


@router.get("/{issue_id}/timeline", response_model=List[schemas.TimelineEventResponse])
def get_issue_timeline(
    issue_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[dict] = Depends(auth.get_optional_current_user),
):
    issue = db.query(models.Issue).filter(models.Issue.id == issue_id).first()
    if not issue or not _can_view_withdrawn(issue, current_user):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found")

    events = (
        db.query(models.IssueTimelineEvent)
        .filter(models.IssueTimelineEvent.issue_id == issue_id)
        .order_by(models.IssueTimelineEvent.created_at.asc(), models.IssueTimelineEvent.id.asc())
        .all()
    )
    return [
        schemas.TimelineEventResponse(
            id=ev.id,
            issue_id=ev.issue_id,
            actor_id=ev.actor_id,
            actor_name=ev.actor.full_name if ev.actor else "System",
            old_status=ev.old_status,
            new_status=ev.new_status,
            note=ev.note,
            proof_image_url=ev.proof_image_url,
            created_at=ev.created_at,
        )
        for ev in events
    ]


@router.get("/{issue_id}/comments", response_model=List[schemas.CommentResponse])
def get_issue_comments(
    issue_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[dict] = Depends(auth.get_optional_current_user),
):
    issue = db.query(models.Issue).filter(models.Issue.id == issue_id).first()
    if not issue or not _can_view_withdrawn(issue, current_user):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found")

    comments = (
        db.query(models.Comment)
        .filter(models.Comment.issue_id == issue_id)
        .order_by(models.Comment.created_at.asc(), models.Comment.id.asc())
        .all()
    )
    return [
        schemas.CommentResponse(
            id=c.id,
            issue_id=c.issue_id,
            author_id=c.author_id,
            author_name=c.author.full_name if c.author else "Citizen",
            author_is_authority=bool(c.author.is_authority) if c.author else False,
            content=c.content,
            created_at=c.created_at,
        )
        for c in comments
    ]


@router.post("/{issue_id}/comments", response_model=schemas.CommentResponse, status_code=status.HTTP_201_CREATED)
def add_issue_comment(
    issue_id: int,
    payload: schemas.CommentCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(auth.get_current_user),
):
    content = payload.content.strip()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Comment cannot be empty.")

    issue = db.query(models.Issue).filter(models.Issue.id == issue_id).first()
    if not issue or not _can_view_withdrawn(issue, current_user):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found")
    if issue.status == models.IssueStatus.WITHDRAWN:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot comment on a withdrawn issue.",
        )

    user_id = int(current_user["sub"])
    _enforce_rate_limit(db, f"comment:user:{user_id}", 15)

    comment = models.Comment(issue_id=issue_id, author_id=user_id, content=content)
    db.add(comment)
    db.commit()
    db.refresh(comment)

    return schemas.CommentResponse(
        id=comment.id,
        issue_id=comment.issue_id,
        author_id=comment.author_id,
        author_name=comment.author.full_name if comment.author else "Citizen",
        author_is_authority=bool(comment.author.is_authority) if comment.author else False,
        content=comment.content,
        created_at=comment.created_at,
    )


@router.post("/{id}/upvote", response_model=schemas.IssueResponse)
def toggle_upvote(
    id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(auth.get_current_user),
):
    user_id = int(current_user["sub"])
    issue = db.query(models.Issue).filter(models.Issue.id == id).first()

    if not issue or not _can_view_withdrawn(issue, current_user):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found")
    if issue.status == models.IssueStatus.WITHDRAWN:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot upvote a withdrawn issue.",
        )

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

    issue.priority_score = compute_priority_score(
        severity=issue.severity,
        upvote_count=issue.upvote_count,
        created_at=issue.created_at,
        location_context=issue.location_context,
    )

    db.commit()
    db.refresh(issue)
    return _serialize_issues([issue], db, current_user)[0]
