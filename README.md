# Digital Health Assistant

A full-stack **digital health companion** for guided self-care, facility discovery, and care coordination. The solution pairs an **Expo (React Native)** mobile client with a **FastAPI** backend backed by **Google Cloud Firestore**, optional **Firebase Cloud Messaging (FCM)** for push, and **Google Gemini** for conversational support (server-side only).

> **Medical disclaimer:** This application provides general health information and wellness tooling only. It is **not** a substitute for professional medical advice, diagnosis, or treatment. Always consult a qualified clinician for medical concerns. Emergency guidance references **South Africa 10177** where applicable.

---

## Table of contents

1. [Overview](#overview)
2. [Architecture](#architecture)
3. [Technology stack](#technology-stack)
4. [Repository layout](#repository-layout)
5. [Prerequisites](#prerequisites)
6. [Getting started](#getting-started)
7. [Configuration](#configuration)
8. [API overview](#api-overview)
9. [Nearby healthcare (location-aware)](#nearby-healthcare-location-aware)
10. [AI health chat (Gemini)](#ai-health-chat-gemini)
11. [Healthcare facility data](#healthcare-facility-data)
12. [Push notifications](#push-notifications)
13. [Testing](#testing)

---

## Overview

The Digital Health Assistant helps users:

- **Authenticate** with email and password; sessions are backed by **JWTs** issued by the API (default seven-day expiry).
- **Check symptoms** through a guided flow with rule-based urgency hints (`EMERGENCY`, `CONSULT`, `SELF_CARE`) and persisted history—without claiming a clinical diagnosis.
- **Chat** with an AI assistant grounded in safety-oriented system instructions; optional handoff from a completed symptom check.
- **Browse and locate care** via a clinic directory plus **location-based** nearby healthcare results (Firestore with optional **hybrid** enrichment when Google Places is configured).
- **Manage medications** with logging (`taken` / `skipped`), adherence streaks, and optional reminder notifications orchestrated by the API.
- **Request appointments** (including email-driven booking flows to facilities where configured) and track requests.
- **Use an admin console** (role-protected) for operational summaries, appointment status updates, clinic and tip management, notification dispatch controls, and high-level product metrics.

---

## Architecture

| Layer | Responsibility |
|--------|----------------|
| **FastAPI** (`apps/api`) | Authentication (JWT), business rules, symptom checker, **AI chat (Gemini, API key only on server)**, appointments and requests, medications, health tips, user profile and onboarding, timeline aggregation, **hybrid nearby healthcare** when Places is available, device token registration, medication reminder scheduling (APScheduler), and admin operations. |
| **Firestore** | Primary data store for users, profiles, tips, symptoms, chat, clinics, appointments and requests, medications and logs, device tokens, notification dispatches, analytics-style events, and related documents. |
| **Firebase** | Firestore persistence, optional **FCM** delivery to devices (especially Android via Expo’s push pipeline), and optional **Firebase Analytics** on the client. |
| **Expo mobile app** (`apps/mobile`) | End-user UI, secure session handling, and registration of push tokens with the API. |

The mobile app **never** holds the Gemini API key; all model traffic goes through the backend.

---

## Technology stack

| Area | Choice |
|------|--------|
| Mobile | Expo, React Native |
| API | Python 3, FastAPI, Uvicorn |
| Data | Firestore (Firebase Admin SDK) |
| Auth | Email/password + JWT (API-managed) |
| Push | Expo notifications + FCM (Android); EAS credentials for production tokens |
| AI | Google Gemini (`GEMINI_API_KEY` on API only) |
| Scheduling | APScheduler (medication reminder cycles in the API process) |

---

## Repository layout

| Path | Purpose |
|------|---------|
| `apps/api` | FastAPI application, scripts, seeds, and facility tooling |
| `apps/mobile` | Expo React Native client (submodule-friendly layout in this monorepo) |
| `docs` | Reserved for supplementary documentation |
| `packages` | Reserved for future shared libraries |

---

## Prerequisites

- **Python 3.11+** (recommended) for the API  
- **Node.js** and **npm** for the mobile app  
- **Firebase** project with Firestore enabled and a **service account** for the API  
- (Optional) **Google Gemini** API key for chat  
- (Optional) **Google Places** API key on the API for hybrid nearby search  
- (Optional) **Expo / EAS** account and Android FCM credentials for reliable push outside Expo Go  

---

## Getting started

### Backend (`apps/api`)

1. `cd apps/api`
2. Create and activate a virtual environment.
3. `pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and set Firebase Admin credentials (`FIREBASE_SERVICE_ACCOUNT_PATH` or `FIREBASE_SERVICE_ACCOUNT_JSON`).
5. Optional: seed an admin user — `python -m scripts.seed_admin`
6. Optional: seed health tips — `python -m scripts.seed_health_tips`
7. Run the API **from `apps/api`** so imports resolve (`app.main`):

   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```

   Or use `apps/api/run_dev.ps1` (PowerShell) or `apps/api/run_dev.sh` (bash), which change into `apps/api` before starting Uvicorn.

### Mobile (`apps/mobile`)

1. `cd apps/mobile`
2. `npm install`
3. Copy `.env.example` to `.env` and set `EXPO_PUBLIC_API_BASE_URL` to your machine’s LAN URL or tunnel (e.g. `http://192.168.1.10:8000`). **Do not commit** `.env`.
4. `npx expo start`

For Firebase client SDK values on mobile, see [Configuration](#configuration).

---

## Configuration

### API (`apps/api/.env`)

| Variable | Purpose |
|----------|---------|
| `FIREBASE_SERVICE_ACCOUNT_PATH` / `FIREBASE_SERVICE_ACCOUNT_JSON` | Firebase Admin credentials (required for production-like runs) |
| `JWT_SECRET_KEY` | Signing key for access tokens |
| `GEMINI_API_KEY` | Enables AI chat; safe fallback responses if missing or errors occur |
| `GEMINI_MODEL` | Optional override (default `gemini-2.0-flash`) |
| `GOOGLE_PLACES_API_KEY` | Optional; enables **hybrid** nearby healthcare blending Places results with Firestore |
| `REMINDERS_SCHEDULER_ENABLED` | `true` / `false` — APScheduler medication reminder loop |
| `REMINDERS_SCHEDULER_INTERVAL_SECONDS` | Poll interval (default `60`) |

### Mobile (`apps/mobile/.env`)

```env
EXPO_PUBLIC_FIREBASE_API_KEY=your_api_key
EXPO_PUBLIC_FIREBASE_AUTH_DOMAIN=your_project_id.firebaseapp.com
EXPO_PUBLIC_FIREBASE_PROJECT_ID=your_project_id
EXPO_PUBLIC_FIREBASE_STORAGE_BUCKET=your_project_id.appspot.com
EXPO_PUBLIC_FIREBASE_MESSAGING_SENDER_ID=your_sender_id
EXPO_PUBLIC_FIREBASE_APP_ID=your_app_id
EXPO_PUBLIC_API_BASE_URL=http://YOUR_HOST:8000
```

Obtain Firebase web app values from **Firebase Console → Project settings → General**. Keep secrets local and gitignored.

---

## API overview

Grouped by concern (all paths are relative to the API root, e.g. `http://localhost:8000`).

**System**

- `GET /health` — Liveness check.

**Authentication**

- `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `POST /auth/logout`

**Dashboard & content**

- `GET /dashboard` — Personalized dashboard (care plan hints, daily tip, quick actions).
- `GET /tips`, `GET /tips/daily`

**Symptoms**

- `POST /symptoms/check`, `GET /symptoms/history`

**Chat**

- `POST /chat/message`, `GET /chat/history`, `DELETE /chat/history`

**Clinics & healthcare**

- `GET /clinics`, `GET /clinics/{id}` — Directory search/filter (`search`, `city`, `type` query params).
- `GET /healthcare/nearby` — Location-aware listing; see [Nearby healthcare](#nearby-healthcare-location-aware).

**Appointments**

- `GET /appointments`, `POST /appointments`, `PATCH /appointments/{id}/cancel` — Classic appointment records.
- `POST /appointments/request`, `GET /appointments/requests`, `PATCH /appointments/requests/{request_id}/cancel` — Email-oriented booking requests where facilities support them.
- `GET|POST /appointments/respond` — HTML flows for facility responses (email links).

**Medications**

- `GET /medications`, `POST /medications`, `PATCH /medications/{id}`, `PATCH /medications/{id}/taken`, `PATCH /medications/{id}/skipped`, `DELETE /medications/{id}`
- `GET /medications/adherence/weekly` — Weekly adherence summary.

**Profile & timeline**

- `GET /profile`, `PATCH /profile`, `PATCH /profile/onboarding`
- `GET /timeline` — Aggregated activity with optional `category`, `start`, `end` filters.

**Notifications**

- `POST /notifications/register-device` — Register Expo push token (authenticated).
- `POST /notifications/dispatch-medication-reminders`, `POST /notifications/retry-dispatches` — **Admin** triggers.

**Admin**

- `GET /admin/dashboard`, `GET /admin/appointments`, `PATCH /admin/appointments/{id}/status`
- `POST /admin/clinics`, `PATCH /admin/clinics/{id}`, `DELETE /admin/clinics/{id}`
- `POST /admin/tips`, `PATCH /admin/tips/{id}`, `DELETE /admin/tips/{id}`

**Product metrics (admin)**

- `GET /metrics/product` — Aggregate usage counters derived from stored events.

Non-admin callers receive **403** on admin-only routes.

---

## Nearby healthcare (location-aware)

`GET /healthcare/nearby` accepts **`lat`**, **`lng`**, optional **`radius_km`** (0.5–100, default 15), **`category`**, **`urgency`**, and **`open_now`**.

- Results are ranked and normalized from **Firestore** facilities.
- When **`GOOGLE_PLACES_API_KEY`** is set and Places returns candidates, the API may respond with **`source`** metadata such as `firestore`, `hybrid`, or `google`, reflecting how rows were composed.
- The mobile app should obtain coordinates via the platform location APIs (e.g. `expo-location`) and user consent where required.

---

## AI health chat (Gemini)

- The **Expo client never stores** the Gemini key; all calls go through **FastAPI**.
- Configure **`GEMINI_API_KEY`** and optional **`GEMINI_MODEL`** in `apps/api/.env`. If the key is absent or the provider errors, the API returns a **safe fallback** message and may still persist the exchange depending on implementation.
- The server applies a **fixed system prompt**: no definitive diagnosis, no prescribing, encouragement to seek professional care, and **South Africa 10177** when appropriate.
- **Chat history** is stored per user; **`DELETE /chat/history`** clears it.
- **Symptom checker handoff:** the client may send **`symptom_check_id`** on `POST /chat/message`; the server verifies ownership and injects a factual summary (not a client-supplied diagnosis).

---

## Healthcare facility data

**Trust requirement:** Do not seed clinics with synthetic “suburb clone” names or fabricated branches. The API includes validation and cleanup tooling to protect data quality.

**Allowed sources**

1. **`apps/api/data/verified_facilities.seed.json`** — Canonical verified rows; upsert from `apps/api`:
   - `python scripts/upsert_verified_seed_facilities.py` (dry-run)
   - `python scripts/upsert_verified_seed_facilities.py --apply`
2. **Manual Firestore** entries you have verified in Console or another controlled admin process.

The legacy `apps/api/scripts/seed_clinics.py` **does not write**; it prints guidance only.

**Discovery helper (review only, not a direct DB write)**

```bash
python scripts/find_durban_facilities.py
python scripts/find_durban_facilities.py --dry-run
```

Writes `apps/api/data/durban_facility_candidates.json` when not using `--dry-run`.

**Cleaning duplicates and re-upserting verified seed**

From `apps/api` (Firebase credentials required):

1. `python scripts/cleanup_synthetic_healthcare.py` — preview  
2. `python scripts/cleanup_synthetic_healthcare.py --execute` — delete flagged clones  
3. `python scripts/upsert_verified_seed_facilities.py` then `--apply` — verified upsert  

**Audits**

- `python scripts/report_facility_email_booking_coverage.py`
- `python scripts/report_duplicate_facility_clusters.py` (optional `--weak-geo`)

Trust and deduplication logic lives under `app/services/facility_trust.py`, `app/services/facility_dedupe.py`, and `app/services/facility_validation.py`.

---

## Push notifications

The stack uses **Expo** for native integration and the **Expo push pipeline**, with **FCM** handling delivery (especially on **Android**). Use a **development build** or **EAS build**; push is **not reliable in Expo Go**.

**Local secrets (never commit)**

1. Download **`google-services.json`** from Firebase for the Android app matching `android.package` in `apps/mobile/app.json`.
2. Place at `apps/mobile/google-services.json` (gitignored).
3. Ensure `app.json` references it via `android.googleServicesFile`.

**Dependencies (mobile):** `expo-notifications`, `expo-device`, `expo-constants`.

**EAS project ID:** Run `npx eas init` (or `eas build:configure`) and set `extra.eas.projectId` in `app.json` or `EXPO_PUBLIC_EAS_PROJECT_ID` in `.env`.

**FCM via EAS:** In Expo, configure **Google Service Account (FCM V1)** credentials matching your Firebase project.

**Backend contract**

- After login, the app calls `POST /notifications/register-device` with `{ "token": "<ExponentPushToken[...]>", "platform": "android" | "ios" }`.
- Tokens are stored per user in **`device_tokens`**. The API decides **when** to send; FCM delivers **to the device**.

**Scheduler (`apps/api/.env`)**

```env
REMINDERS_SCHEDULER_ENABLED=true
REMINDERS_SCHEDULER_INTERVAL_SECONDS=60
```

---

## Testing

```bash
cd apps/api
pytest -q
```

Tests cover authentication, authorization, dashboard, tips, symptom checker, device registration, chat, clinics, healthcare nearby behavior, appointments, medications, admin boundaries, and related services.

---

## License

No license file is bundled in this repository yet. Add a `LICENSE` at the root when you publish or distribute the project.
