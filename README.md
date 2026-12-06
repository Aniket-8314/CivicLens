# CivicLens — Full-Stack Civic Infrastructure Management Platform

A modern, AI-assisted civic-tech platform that empowers citizens to report public infrastructure issues and enables municipal authorities and field crews to triage, assign, and resolve them within SLA targets through an interactive geospatial dashboard.

---

## 🌐 Live Demo

### Frontend
**https://civiclens-profile.vercel.app/**

### Backend API
**https://civiclensapi.onrender.com/**

---

## 📖 Overview

CivicLens bridges the gap between citizens, municipal authorities, and on-ground field crews by providing a centralized platform for reporting and managing civic infrastructure issues:

* **Road** damage and potholes
* **Water** supply leaks and drainage
* **Electricity** and streetlight faults
* **Sanitation** and waste management

Built to run **100% on free-tier infrastructure**, CivicLens includes AI photo/text categorization, geospatial duplicate detection, weighted priority scoring, multi-worker crew assignment, SLA tracking, Before/After proof-of-fix timelines, English/Hindi UI, PWA offline drafts, and automated CI testing.

---

## ✨ Key Features

### 👥 Citizen Portal
* **Optional Login & Anonymous Reporting**: Browse the live feed and submit reports anonymously (with optional email for updates) or sign in for full tracking.
* **AI Auto-Detect**: Upload a photo or short note and **Gemini Vision** (with heuristic fallback) suggests the category, severity (`1–5`), and title.
* **Duplicate Detection**: Checks nearby open reports (`250m` Haversine radius + text similarity) before submission and offers a 1-click **Upvote Instead** option.
* **Interactive Location Picker**: Use browser GPS or click directly on the Leaflet map to drop/adjust the pin.
* **Client-Side Image Compression**: Compresses photos via HTML5 Canvas before upload to stay within Supabase Storage's free tier.
* **Status Timeline, Before/After Photos & Comments**: Track every transition (`Reported → Acknowledged → In Progress → Resolved → Reopened`), view proof-of-fix photos, confirm or reopen resolved tickets, and comment.
* **Multilingual UI (EN / हिं)** & **PWA Offline Drafts**: Installable web app with local draft queuing and one-click sync when connectivity returns.

### 🏛️ Authority & Field Crew Portal
* **Separate Role-Based Access**: Distinct registration codes for **Authorities/Admins** (`ADMIN_KEY`) and **Field Workers** (`FIELD_WORKER_KEY`).
* **Priority-Scored Triage Queue**: Automatically ranks issues by severity, upvotes, age, and nearby context (`Hospital`, `School`, `Main Road`).
* **Multi-Worker Crew Assignment**: A **Supervising Authority** can assign multiple **Field Workers** to collaborate on an issue.
* **SLA Tracking & Overdue Alerts**: Category-specific SLA targets (`Electricity: 24h`, `Water/Sanitation: 48h`, `Road: 72h`) with automatic overdue highlighting.
* **Before/After Proof & Audit Log**: Authorities and assigned field workers can upload proof-of-fix photos; every status and assignment change is recorded in `AuditLog`.
* **CSV Export**: One-click export of prioritized issues and SLA status.

### 📊 Analytics & Intelligence Portal
* **KPI Summary**: Total reports, pending backlog, resolved count, **Average Resolution Time (hrs)**, and **SLA Compliance %**.
* **Weekly Authority Digest**: AI-generated (or template fallback) 7-day executive summary of top categories and hotspot landmarks.
* **Visualizations**: Category bar chart, status breakdown donut chart, 7-day Submitted vs. Resolved trend chart, and a **Problem Hotspot Heatmap** on Leaflet.

### 🔔 Free-Tier Notifications
* Asynchronous status alerts via **Telegram Bot API** and **Resend** email (`BackgroundTasks`), configured optionally via environment variables.

---

## 🏗️ System Architecture

```text
┌──────────────────────────────┐
│  React + Vite + Tailwind PWA │
│  TanStack Query · Leaflet    │
│          (Vercel)            │
└──────────────┬───────────────┘
               │
               ▼
┌──────────────────────────────┐
│       FastAPI Backend        │
│  JWT RBAC · Rate Limiter     │
│  Priority & Duplicate Engine │
│          (Render)            │
└──────┬───────────────┬───────┘
       │               │
 ┌─────┴─────┐   ┌─────┴──────────────┐
 ▼           ▼   ▼                    ▼
PostgreSQL  Supabase Storage    Gemini AI / Telegram / Resend
(SQLAlchemy) (Compressed Photos) (Free-Tier Integrations)
```

---

## 🛠️ Tech Stack

* **Frontend**: React 19, Vite, Tailwind CSS, TanStack React Query, React Router v7, Axios, React Leaflet, `leaflet.markercluster`, Recharts, PWA Service Worker
* **Backend**: FastAPI, SQLAlchemy ORM, Pydantic, `python-jose` (JWT), `pwdlib`, `httpx`
* **Database & Storage**: PostgreSQL (Supabase) / SQLite (local dev), Supabase Object Storage (with automatic local fallback in dev)
* **AI & Notifications**: Google Gemini Free Tier (`gemini-2.5-flash`), Telegram Bot API, Resend Free Tier
* **Testing & CI**: `pytest`, GitHub Actions (`.github/workflows/ci.yml`)

---

## 🗄️ Database Models

* **`User`**: `id`, `email`, `hashed_password`, `full_name`, `role` (`citizen`, `field_worker`, `authority`, `admin`), `is_authority`, `telegram_chat_id`, `created_at`
* **`Issue`**: `id`, `title`, `description`, `category`, `status`, `severity`, `location_context`, `priority_score`, `latitude`, `longitude`, `landmark`, `image_url`, `proof_image_url`, `resolution_note`, `upvote_count`, `sla_due_at`, `assigned_to_id`, `supervising_authority_id`, `reporter_id`, `is_anonymous`, `reporter_contact`, `created_at`, `updated_at`
* **`IssueAssignment`**: Composite PK `(issue_id, worker_id)` for multi-worker crew assignment
* **`Upvote`**: Composite PK `(user_id, issue_id)` for idempotent voting
* **`IssueTimelineEvent`**: Immutable status transition log with actor, note, and proof photo
* **`Comment`**: Community & authority discussion threads
* **`AuditLog`**: Administrative action audit trail
* **`RateLimit`**: Postgres-backed sliding-window rate limiter

---

## 🔄 Issue Lifecycle

```text
Reported ──▶ Acknowledged ──▶ In Progress ──▶ Resolved
   ▲                                             │
   └────────────────── Reopened ◀────────────────┘
                 (by Citizen / Authority)
```

---

## 🚦 API Endpoints

### User APIs
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/users/register` | Register citizen, field worker (`FIELD_WORKER_KEY`), or authority (`ADMIN_KEY`) |
| `POST` | `/users/login` | Authenticate and issue JWT |
| `GET` | `/users/me` | Fetch current user profile |
| `PATCH` | `/users/me/preferences` | Update notification preferences (`telegram_chat_id`) |
| `GET` | `/users/field-workers` | List staff/field workers (Authority only) |

### Issue APIs
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/issues/analyze-preview` | AI category, severity & title suggestion |
| `POST` | `/issues/check-duplicates` | Geo-radius + text similarity duplicate check |
| `POST` | `/issues/upload-image` | Upload compressed evidence photo |
| `POST` | `/issues/create` | Create issue (authenticated or rate-limited anonymous) |
| `GET` | `/issues/fetch` | Filter by category, status, search, `assigned_to_me`, and sort (`priority`, `upvotes`, `newest`) |
| `GET` | `/issues/{id}` | Fetch single issue |
| `PATCH` | `/issues/{id}/assign` | Assign multiple field workers & supervising authority |
| `PATCH` | `/issues/{id}/status` | Update status, resolution note & proof-of-fix photo |
| `POST` | `/issues/{id}/confirm-fix` | Reporter confirms resolution |
| `POST` | `/issues/{id}/reopen` | Reporter/authority reopens resolved issue |
| `GET` | `/issues/{id}/timeline` | Fetch issue status timeline |
| `GET` / `POST` | `/issues/{id}/comments` | List or add comments |
| `POST` | `/issues/{id}/upvote` | Toggle upvote & recompute priority score |
| `GET` | `/issues/export/csv` | Export issues as CSV (Authority only) |

### Analytics APIs
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/analytics/summary` | KPIs, category/status counts, SLA compliance, 7-day trends, heatmap points |
| `GET` | `/analytics/weekly-digest` | 7-day AI/automated summary |

---

## 💻 Local Development & Testing

### 1. Backend
```bash
cd backend
python -m venv venv
# Windows: .\venv\Scripts\activate  |  macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn main:app --reload
```
Run backend tests:
```bash
cd backend
pytest -v
```

### 2. Frontend
```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```
Run lint & production build:
```bash
cd frontend
npm run lint
npm run build
```

---

## 👨‍💻 Team

CivicLens was developed collaboratively by:
* **Kumar Yash Raj**
* **Aniket Kumar**
