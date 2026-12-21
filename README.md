# CivicLens — Full-Stack Civic Infrastructure Management Platform

[![CI](https://github.com/Aniket-8314/CivicLens/actions/workflows/ci.yml/badge.svg)](https://github.com/Aniket-8314/CivicLens/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A modern civic-tech platform that empowers citizens to report public infrastructure issues and enables municipal authorities and field crews to monitor, prioritize, and resolve them within SLA targets through an interactive geospatial dashboard.

---

## 🌐 Live Demo

### Frontend

**https://civiclens-profile.vercel.app/**

### Backend API

**https://civiclensapi.onrender.com/**

---

## 📖 Overview

CivicLens bridges the gap between citizens and local authorities by providing a centralized platform for reporting and managing civic infrastructure issues such as:

* Road damage and potholes
* Water supply leaks and drainage
* Electrical faults and streetlights
* Sanitation concerns

Citizens can submit geo-tagged reports (logged-in or anonymously) with compressed photographic evidence and AI-assisted categorization, while authorities and field crews track progress, manage multi-worker assignments, enforce SLAs, and analyze city-wide trends.

---

## ✨ Key Features

### 👥 Citizen Portal

* Optional login and anonymous reporting (with optional email for status updates)
* GPS-enabled reporting + interactive click-on-map pin placement
* Client-side photo compression & EXIF privacy stripping before upload
* **AI Auto-Detect** (Gemini Vision + heuristic fallback) for category, severity (`1–5`), and title suggestions
* **Duplicate Detection** (`250m` geo-radius + lexical & semantic embedding similarity) with 1-click **Upvote Instead**
* Community issue feed with search, category/status filters, sorting, and pagination
* Interactive clustered issue map
* **Status Timeline**, **Before/After Proof-of-Fix Photos**, **Confirm Fix / Reopen**, and community **Comments**
* **English / Hindi (`EN / हिं`)** UI toggle and **PWA** installability with offline draft syncing

### 🏛️ Authority & Field Crew Portal

* Role-based workspaces for **Authorities/Admins** (`ADMIN_KEY`) and **Field Workers** (`FIELD_WORKER_KEY`)
* **Priority-Scored Triage Queue** combining severity, upvotes, report age, and nearby context (`Hospital`, `School`, `Main Road`)
* **Multi-Worker Crew Assignment** with a **Supervising Authority** per issue
* **Per-Category SLA Tracking** (`Electricity: 24h`, `Water/Sanitation: 48h`, `Road: 72h`) with overdue alerts
* Status updates (`Reported → Acknowledged → In Progress → Resolved → Reopened`) with resolution notes and proof-of-fix uploads
* **CSV Export** and immutable `AuditLog` tracking

### 📊 Analytics Dashboard

* Total reported, pending, and resolved KPIs
* **Average Resolution Time (hrs)** & **SLA Compliance %**
* **Weekly Authority Digest** (AI-generated or automated 7-day summary)
* Category-wise bar chart, status breakdown donut chart, and 7-day Submitted vs. Resolved trend chart
* **Problem Hotspot Heatmap** on Leaflet

---

## 🏗️ System Architecture

```text
┌──────────────────────────────────┐
│   React + Vite + Tailwind PWA    │
│   TanStack Query · React.lazy    │
│            (Vercel)              │
└────────────────┬─────────────────┘
                 │
                 ▼
┌──────────────────────────────────┐
│         FastAPI Backend          │
│   JWT RBAC · Rate Limiter        │
│   Priority & Duplicate Engine    │
│            (Render)              │
└────────┬────────────────┬────────┘
         │                │
 ┌───────┴───────┐  ┌─────┴──────────────────────┐
 ▼               ▼  ▼                            ▼
PostgreSQL   Supabase Storage          Gemini AI / Telegram / Resend
(Alembic)    (Compressed Photos)       (Free-Tier AI & Notifications)
```

---

## 🛠️ Tech Stack

### Frontend

* React 19 & Vite (with `React.lazy` route & map code-splitting)
* Tailwind CSS
* TanStack React Query & Axios
* React Router v7
* React Leaflet & `leaflet.markercluster`
* Recharts
* PWA Service Worker & Offline Draft Queue

### Backend

* FastAPI
* SQLAlchemy ORM & **Alembic** Migrations
* Pydantic
* Python-Jose (JWT) & Pwdlib
* `httpx` (Gemini API, Telegram Bot API, Resend API)

### Database

* PostgreSQL (Supabase) / SQLite (local dev)

### Cloud & Free-Tier Services

* Supabase Object Storage (with local upload fallback in dev)
* Google Gemini Free Tier (`gemini-2.5-flash` & `text-embedding-004`)
* Telegram Bot API & Resend Free Tier

### Testing & Deployment

* `pytest` + GitHub Actions CI (`.github/workflows/ci.yml`)
* Vercel (Frontend)
* Render (Backend)

---

## 🔐 Authentication & Authorization

CivicLens uses a stateless JWT authentication system with separate staff registration keys (`ADMIN_KEY` for Authority/Admin, `FIELD_WORKER_KEY` for Field Workers).

### Features

* Password hashing using `pwdlib`
* JWT access tokens
* Protected API routes
* Role-Based Access Control (`citizen`, `field_worker`, `authority`, `admin`)
* Crew-scoped permissions for Field Workers

Example JWT Payload:

```json
{
  "sub": "1",
  "is_authority": true,
  "role": "authority",
  "exp": 1719253000
}
```

Authorization decisions are performed directly from token claims, reducing unnecessary database lookups.

---

## 🗺️ Geospatial & Duplicate Detection System

Citizens can report issues from their current GPS location or by clicking directly on the map.

### Workflow

1. Browser acquires GPS coordinates or user drops a pin on the map.
2. User uploads optional photo evidence (compressed & EXIF-stripped) and runs **AI Auto-Detect**.
3. `POST /issues/check-duplicates` queries open issues within `250m` (bounding box + Haversine) and scores lexical + Gemini embedding cosine similarity.
4. If similar reports exist nearby, the user can **Upvote Instead** or submit a new report.
5. Issue appears on the clustered community map and priority-sorted triage queue.

### Technologies

* Browser Geolocation API
* React Leaflet & `leaflet.markercluster`
* OpenStreetMap

---

## ☁️ Image Upload & Privacy Pipeline

CivicLens follows a two-step media upload architecture with client-side privacy protection.

### Step 1

Re-encode and compress the photo on HTML5 Canvas (stripping EXIF camera/GPS metadata) and upload to Supabase Storage (or `local_uploads/` in local dev).

```text
Client (Canvas Compression + EXIF Strip)
  │
  ▼
Supabase Storage (issue-images)
  │
  ▼
Public Image URL
```

### Step 2

Store the generated URL inside the issue record (`image_url` for reported evidence, `proof_image_url` for authority resolution proof).

```text
Issue
 ├── title
 ├── description
 ├── location & landmark
 ├── image_url (Before)
 └── proof_image_url (After)
```

### Benefits

* Prevents orphaned records
* Protects citizen device privacy (no raw EXIF metadata)
* Stays well within Supabase's 1 GB free storage tier
* Separates storage from business logic

---

## 🗄️ Database Design

### User

| Field            | Type    |
| ---------------- | ------- |
| id               | Integer |
| full_name        | String  |
| email            | String  |
| hashed_password  | String  |
| role             | String  |
| is_authority     | Boolean |
| telegram_chat_id | String  |

---

### Issue

| Field                    | Type        |
| ------------------------ | ----------- |
| id                       | Integer     |
| title                    | String      |
| description              | Text        |
| category                 | Enum        |
| status                   | Enum        |
| severity                 | Integer     |
| location_context         | String      |
| priority_score           | Float       |
| latitude / longitude     | Float       |
| landmark                 | String      |
| image_url                | String      |
| proof_image_url          | String      |
| resolution_note          | Text        |
| upvote_count             | Integer     |
| sla_due_at               | DateTime    |
| assigned_to_id           | Foreign Key |
| supervising_authority_id | Foreign Key |
| reporter_id              | Foreign Key |
| is_anonymous             | Boolean     |
| embedding_json           | Text        |

---

### Upvote & IssueAssignment

Composite Primary Keys:

```sql
upvotes (user_id, issue_id)
issue_assignments (issue_id, worker_id)
```

This ensures:

* One vote per user per issue
* Multi-worker crew assignment per issue
* Database-level uniqueness & cascading integrity

### Supporting Tables

* **`IssueTimelineEvent`**: Tracks status transitions, actors, notes, and proof photos.
* **`Comment`**: Community and authority discussion comments per issue.
* **`AuditLog`**: Logs administrative assignments and status updates.
* **`RateLimit`**: Postgres-backed sliding-window rate limiting without Redis.

---

## 📈 Analytics Engine & SLA Tracking

The analytics service aggregates issue data and SLA metrics in real time.

### Status Metrics

* Reported
* Acknowledged
* In Progress
* Resolved
* Reopened

### Category & SLA Targets

* Road (`72h`)
* Water (`48h`)
* Electricity (`24h`)
* Sanitation (`48h`)

### Visualizations

* KPI Cards (Total, Pending, Resolved, Avg Resolution Time, SLA Compliance %)
* Category Bar Chart & Status Donut Chart (Recharts)
* 7-Day Submitted vs. Resolved Trend Chart
* Problem Hotspot Heatmap (Leaflet)
* Weekly Authority Digest Summary

---

## 🔄 Issue Lifecycle

```text
Reported
    │
    ▼
Acknowledged
    │
    ▼
In Progress
    │
    ▼
Resolved ──(Citizen Reopens)──▶ Reopened
```

Authorities and assigned field workers can transition issues through each stage with notes and proof-of-fix photos, while citizens can confirm or reopen resolved fixes.

---

## 🚦 API Endpoints

### User APIs

| Method | Endpoint              | Description                                      |
| ------ | --------------------- | ------------------------------------------------ |
| POST   | /users/register       | Register citizen, field worker, or authority     |
| POST   | /users/login          | Authenticate and return JWT                      |
| GET    | /users/me             | Get current user profile                         |
| PATCH  | /users/me/preferences | Save Telegram chat ID                            |
| GET    | /users/field-workers  | List staff/field workers (Authority only)        |

### Issue APIs

| Method    | Endpoint                | Description                                            |
| --------- | ----------------------- | ------------------------------------------------------ |
| POST      | /issues/analyze-preview | AI category, severity & title suggestion               |
| POST      | /issues/check-duplicates| Geo-radius + text/embedding duplicate detection        |
| POST      | /issues/upload-image    | Upload compressed photo evidence                       |
| POST      | /issues/create          | Create issue (authenticated or anonymous)              |
| GET       | /issues/fetch           | Filter (category, status, search, assigned) & sort     |
| GET       | /issues/{id}            | Fetch single issue                                     |
| PATCH     | /issues/{id}/assign     | Assign multi-worker crew & supervising authority       |
| PATCH     | /issues/{id}/status     | Update status, note & proof-of-fix photo               |
| POST      | /issues/{id}/confirm-fix| Reporter confirms resolution                           |
| POST      | /issues/{id}/reopen     | Reporter/authority reopens resolved issue              |
| GET       | /issues/{id}/timeline   | Fetch issue status timeline                            |
| GET/POST  | /issues/{id}/comments   | View or add comments                                   |
| POST      | /issues/{id}/upvote     | Toggle upvote & recompute priority score               |
| GET       | /issues/export/csv      | Export issues CSV (Authority only)                     |

### Analytics APIs

| Method | Endpoint                 | Description                                          |
| ------ | ------------------------ | ---------------------------------------------------- |
| GET    | /analytics/summary       | KPIs, SLA metrics, 7-day trends & heatmap points     |
| GET    | /analytics/weekly-digest | 7-day AI/automated summary                           |

---

## 🔒 Security Features

* JWT Authentication & Password Hashing (`pwdlib`)
* Separate Staff Registration Keys (`ADMIN_KEY` & `FIELD_WORKER_KEY`)
* Role-Based & Crew-Scoped Authorization Checks
* Postgres-Backed Sliding-Window Rate Limiting
* Client-Side EXIF Metadata Stripping & File Size Limits
* Composite Database Constraints & Cascading Foreign Keys
* Administrative Audit Logging (`AuditLog`)

---

## 🧪 Local Setup, Testing & CI

### Backend

```bash
cd backend
.\venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn main:app --reload
```

Run backend tests:

```bash
cd backend
pytest -v
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Lint & production build:

```bash
cd frontend
npm run lint
npm run build
```

GitHub Actions (`.github/workflows/ci.yml`) automatically runs `pytest`, `eslint`, and `vite build` on pushes and pull requests.

---

## 📚 What I Learned

Through CivicLens, I gained practical experience with:

* Full-Stack Application Development & REST API Design
* FastAPI Dependency Injection & BackgroundTasks
* JWT Authentication, RBAC & Audit Logging
* SQLAlchemy ORM, PostgreSQL Modeling & Alembic Migrations
* Geospatial Queries (Haversine) & Semantic Embedding Similarity
* Client-Side Image Compression, EXIF Stripping & Cloud Storage
* React Performance Optimization (`React.lazy` Code-Splitting & TanStack Query)
* Automated Testing (`pytest`) & CI/CD Pipelines (GitHub Actions)

---

## 🚀 Future Enhancements

* Ward/Zone GeoJSON polygon auto-routing
* Real-time dashboard updates via Server-Sent Events (SSE) or WebSockets
* Playwright end-to-end browser test suite
* Docker & Docker Compose containerization

---

## 👨‍💻 Team

CivicLens was developed collaboratively by:

- Kumar Yash Raj
- Aniket Kumar

We jointly worked across the entire development lifecycle, including system design, backend development, frontend implementation, database modeling, authentication, cloud storage integration, deployment, testing, and feature development.

The project was built as a full-stack civic-tech solution to improve the reporting, tracking, and resolution of public infrastructure issues through geospatial visualization, role-based workflows, and community-driven prioritization.
