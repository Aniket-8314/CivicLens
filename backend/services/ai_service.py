import base64
import json
import math
import os
from datetime import datetime, timezone
from typing import List, Optional

import httpx

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_EMBED_MODEL = os.getenv("GEMINI_EMBED_MODEL", "text-embedding-004")

LOCATION_BONUS = {
    "Hospital": 15.0,
    "School": 12.0,
    "Main Road": 8.0,
    "General": 0.0,
}

CATEGORY_KEYWORDS = {
    "Road": ["pothole", "road", "street", "asphalt", "crack", "speedbreaker", "traffic", "bridge", "footpath"],
    "Water": ["water", "pipe", "leak", "drain", "drainage", "flood", "sewage", "tap", "supply", "overflow"],
    "Electricity": ["light", "streetlight", "wire", "pole", "transformer", "power", "outage", "electric", "spark"],
    "Sanitation": ["garbage", "trash", "waste", "dump", "dirty", "smell", "bin", "toilet", "sanitation", "cleaning"],
}


def compute_priority_score(
    severity: int,
    upvote_count: int,
    created_at: Optional[datetime],
    location_context: str = "General",
) -> float:
    """Compute weighted triage priority score in [0, 100+]."""
    clamped_severity = max(1, min(5, int(severity or 3)))
    severity_pts = clamped_severity * 15.0
    upvote_pts = min(max(0, int(upvote_count or 0)) * 4.0, 40.0)

    age_pts = 0.0
    if created_at is not None:
        now = datetime.now(timezone.utc)
        created = created_at if created_at.tzinfo else created_at.replace(tzinfo=timezone.utc)
        age_days = max(0.0, (now - created).total_seconds() / 86400.0)
        age_pts = min(age_days * 1.5, 25.0)

    loc_pts = LOCATION_BONUS.get(location_context or "General", 0.0)
    return round(severity_pts + upvote_pts + age_pts + loc_pts, 1)


def _heuristic_classify(title: str, description: str, landmark: str) -> dict:
    text = f"{title} {description} {landmark}".lower()
    best_cat = "Road"
    best_hits = 0

    for category, keywords in CATEGORY_KEYWORDS.items():
        hits = sum(1 for kw in keywords if kw in text)
        if hits > best_hits:
            best_hits = hits
            best_cat = category

    severity = 3
    if any(w in text for w in ["danger", "accident", "spark", "burst", "flood", "huge", "massive", "hospital", "school"]):
        severity = 5
    elif any(w in text for w in ["broken", "blocked", "dark", "overflow", "leak", "deep"]):
        severity = 4
    elif any(w in text for w in ["minor", "small", "paint"]):
        severity = 2

    suggested_title = title.strip() or f"{best_cat} issue near {landmark.strip() or 'reported location'}"
    return {
        "category": best_cat,
        "severity": severity,
        "suggested_title": suggested_title[:100],
        "reasoning": "Classified using keyword and severity heuristics (configure GEMINI_API_KEY for vision AI).",
        "ai_provider": "heuristic",
    }


async def analyze_issue_preview(
    title: str = "",
    description: str = "",
    landmark: str = "",
    image_bytes: Optional[bytes] = None,
    mime_type: Optional[str] = None,
) -> dict:
    """Suggest category, severity, and title using Gemini free tier with heuristic fallback."""
    if not GEMINI_API_KEY:
        return _heuristic_classify(title, description, landmark)

    prompt = (
        "You are a civic infrastructure triage assistant. Analyze the provided photo and/or text. "
        "Return ONLY valid JSON with keys: "
        '"category" (one of "Road", "Water", "Electricity", "Sanitation"), '
        '"severity" (integer 1 to 5, where 5 is urgent/hazardous), '
        '"suggested_title" (concise <= 60 chars), '
        '"reasoning" (one short sentence). '
        f"Context -> Title: {title!r}, Description: {description!r}, Landmark: {landmark!r}."
    )

    parts = [{"text": prompt}]
    if image_bytes and mime_type:
        parts.append(
            {
                "inline_data": {
                    "mime_type": mime_type,
                    "data": base64.b64encode(image_bytes).decode("ascii"),
                }
            }
        )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
    }

    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            res = await client.post(url, params={"key": GEMINI_API_KEY}, json=payload)
            res.raise_for_status()
            data = res.json()
            raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
            parsed = json.loads(raw_text)

        category = parsed.get("category", "Road")
        if category not in CATEGORY_KEYWORDS:
            category = "Road"
        severity = max(1, min(5, int(parsed.get("severity", 3))))
        suggested_title = str(parsed.get("suggested_title") or title or f"{category} issue").strip()[:100]
        reasoning = str(parsed.get("reasoning") or "Suggested by Gemini Vision.").strip()
        return {
            "category": category,
            "severity": severity,
            "suggested_title": suggested_title,
            "reasoning": reasoning,
            "ai_provider": "gemini",
        }
    except Exception:
        return _heuristic_classify(title, description, landmark)


async def generate_weekly_digest_text(stats: dict) -> tuple[str, str]:
    """Generate a concise weekly digest summary via Gemini or deterministic template."""
    total_new = stats.get("total_new", 0)
    resolved_count = stats.get("resolved_count", 0)
    by_category = stats.get("by_category", {})
    top_landmarks = stats.get("top_landmarks", [])

    if total_new == 0:
        return "No new civic issues were reported in the last 7 days.", "template"

    top_cat = max(by_category.items(), key=lambda kv: kv[1])[0] if by_category else "Road"
    top_cat_pct = round((by_category.get(top_cat, 0) / total_new) * 100) if total_new else 0
    area_note = f" Hotspot areas include {', '.join(top_landmarks[:3])}." if top_landmarks else ""
    fallback_summary = (
        f"{total_new} new reports were submitted in the last 7 days ({resolved_count} resolved). "
        f"{top_cat} accounts for {top_cat_pct}% of recent reports.{area_note}"
    )

    if not GEMINI_API_KEY:
        return fallback_summary, "template"

    prompt = (
        "Summarize these 7-day municipal civic issue metrics in 2 concise, actionable sentences for city authorities: "
        + json.dumps(stats)
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.post(
                url,
                params={"key": GEMINI_API_KEY},
                json={"contents": [{"parts": [{"text": prompt}]}]},
            )
            res.raise_for_status()
            text = res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            return (text or fallback_summary), "gemini"
    except Exception:
        return fallback_summary, "template"


def get_text_embedding(text: str) -> Optional[List[float]]:
    """Fetch a semantic embedding vector via Gemini free tier (returns None if unconfigured)."""
    if not GEMINI_API_KEY or not text.strip():
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_EMBED_MODEL}:embedContent"
    payload = {
        "model": f"models/{GEMINI_EMBED_MODEL}",
        "content": {"parts": [{"text": text[:2000]}]},
    }
    try:
        with httpx.Client(timeout=8.0) as client:
            res = client.post(url, params={"key": GEMINI_API_KEY}, json=payload)
            res.raise_for_status()
            values = res.json().get("embedding", {}).get("values")
            return values if isinstance(values, list) and values else None
    except Exception:
        return None


def cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    """Compute cosine similarity between two equal-length embedding vectors."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))
