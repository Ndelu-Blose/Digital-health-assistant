# Digital Health Assistant (MVP)

Expo React Native client + **FastAPI** backend + **Postgres** for application data. Push delivery uses **Firebase Cloud Messaging (FCM)** on supported platforms; Firebase is **not** the primary backend, auth provider, or database.

## Architecture responsibilities

| Layer | Responsibility |
|--------|------------------|
| **FastAPI** (`apps/api`) | Authentication (JWT), business rules, symptom checker logic, **AI health chat (Gemini via server-only API key)**, appointments, medications, health tips, device token registration, and any future scheduling/send orchestration. |
| **Postgres** | Source of truth for persisted app data. The API connects via `DATABASE_URL` (SQLAlchemy). |
| **Firebase / FCM** | Push notification delivery to devices (and optionally **Firebase Analytics** for product insights). FCM does **not** replace FastAPI, user auth, or Postgres. |
| **Expo mobile app** (`apps/mobile`) | User interface, secure session storage, and registering the device with the API for push (Expo push token → FastAPI). |

### Database: Postgres, not “Supabase the product”

- The database is **PostgreSQL**, configured through **`DATABASE_URL`** in the API environment (see `apps/api/.env.example`).
- **Supabase is optional** only as a **hosted Postgres** (or adjacent) provider. You can use any Postgres you control: local Docker, managed cloud Postgres, etc.
- You do **not** need Supabase Auth, Supabase Realtime, or Supabase as your app database layer unless you choose to add them later.

### Firebase: notifications (and optional analytics) only

- **Firebase is used for push notifications** through **FCM**, integrated with the app via **Expo’s push notification pipeline** (e.g. `expo-notifications`, EAS credentials, `google-services.json` on Android for FCM wiring).
- On **Android**, FCM is the typical delivery path behind Expo’s push layer.
- **Optional:** **Firebase Analytics** for engagement and feature usage insights.
- **Firebase must not** be described or used as a replacement for the **FastAPI** API, **JWT auth**, or the **Postgres** source of truth.

## Stack

- **Mobile:** Expo React Native (`apps/mobile`)
- **API:** FastAPI (`apps/api`)
- **Database:** PostgreSQL via `DATABASE_URL` (any host; Supabase optional only as Postgres)
- **Auth:** Backend-managed email/password + JWT (7-day expiry)
- **Push:** Expo push pipeline + FCM (Android); optional Firebase Analytics
- **AI chat:** Google Gemini (`GEMINI_API_KEY` on the API only); optional symptom-check context passed by id

## Safety note

This app provides general health guidance only and does not replace professional medical advice.

## Project structure

- `apps/api`: FastAPI backend
- `apps/mobile`: Expo mobile app
- `docs`: project docs
- `packages`: shared packages (reserved for later phases)

## API endpoints (summary)

- `GET /health`
- `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `POST /auth/logout`
- `GET /dashboard`
- `GET /tips`, `GET /tips/daily`
- `POST /symptoms/check`, `GET /symptoms/history`
- `POST /notifications/register-device`
- `POST /chat/message`, `GET /chat/history`, `DELETE /chat/history`
- `GET /clinics`, `GET /clinics/{id}`
- `GET /appointments`, `POST /appointments`, `PATCH /appointments/{id}/cancel`
- `GET /medications`, `POST /medications`, `PATCH /medications/{id}`, `PATCH /medications/{id}/taken`, `PATCH /medications/{id}/skipped`, `DELETE /medications/{id}`
- `GET /admin/dashboard`, `GET /admin/appointments`, `PATCH /admin/appointments/{id}/status`
- `POST /admin/clinics`, `PATCH /admin/clinics/{id}`, `DELETE /admin/clinics/{id}`
- `POST /admin/tips`, `PATCH /admin/tips/{id}`, `DELETE /admin/tips/{id}`

## Phase 4: AI health chat (Gemini, backend-only)

- The **Expo app never holds** the Gemini API key. All model calls go through **FastAPI**.
- Set **`GEMINI_API_KEY`** and optional **`GEMINI_MODEL`** (default `gemini-2.0-flash`) in `apps/api/.env`. If the key is missing or the provider errors, the API returns a **safe fallback** assistant message and still persists the exchange.
- The server uses a **fixed system prompt**: no final diagnosis, no prescriptions, encourages professional care, and includes **South Africa emergency number 10177** when relevant.
- **Chat history** is stored per user in **`chat_messages`**. **`DELETE /chat/history`** clears it.
- **Symptom checker handoff:** the client may send **`symptom_check_id`** on `POST /chat/message`; the API verifies the check belongs to the user and injects a factual summary into context (not a client-supplied diagnosis).
- **Firebase / FCM** is unrelated to chat; it is only for push delivery as documented above.

## Phase 5: Clinic Locator

- Added backend clinic directory with search/filter (`search`, `city`, `type`) and seeded South African clinic/hospital/student-clinic/pharmacy examples.
- Added mobile `ClinicLocatorScreen` with search, type chips, clinic action cards, call, directions via Google Maps lat/lng, and appointment handoff.
- Symptom checker “Find Clinic” now routes into Clinic Locator.

### Planned (Paused): Nearby Clinics

Status: planned, not implemented yet.

Future implementation checklist:

1. Store/confirm `latitude`, `longitude`, and `active` fields in Firestore `clinics`.
2. Install and use `expo-location` in mobile.
3. Ask user for runtime location permission.
4. Calculate distance with Haversine formula.
5. Sort active clinics nearest-first.
6. Show distance label on clinic cards (example: `2.4 km away`).
7. Add map view in a later iteration.

## Phase 6: Appointments

- Added authenticated appointment request flow (not live scheduling): create/list/cancel, scoped per user.
- Appointment records snapshot clinic name/email and default to pending lifecycle status.
- Mobile includes booking form with clinic prefill handoff and a “My Appointments” list with cancel for pending/sent requests.

## Phase 7: Medication UI

- Added medication CRUD and medication log actions (`taken`/`skipped`) with per-user ownership enforcement.
- Added simple adherence streak calculation from taken logs.
- Mobile medication screen supports add/edit/delete, mark taken/skipped, and streak gamification badges (`💪`, `⭐`, `🏆`).

## Phase 8: Admin Dashboard

- Added admin-only backend routes (role-guarded) for dashboard summary, appointment status updates, and clinic/tip CRUD.
- Regular users receive `403` on admin endpoints.
- Mobile includes an admin dashboard screen with summary cards, appointment status updates, and basic clinic/tip management actions.

## Backend setup

1. `cd apps/api`
2. Create a virtual env and activate it.
3. `pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and set **`DATABASE_URL`** to your Postgres connection string.
5. Run DB migrations: `alembic -c alembic.ini upgrade head`
6. Optional admin seed: `python -m scripts.seed_admin`
7. Optional tips seed: `python -m scripts.seed_health_tips`
8. Run API **from `apps/api`** (required so Python can import `app.main`; otherwise you get `No module named 'app'`):

   `uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload`

   Or use `apps/api/run_dev.ps1` (PowerShell) / `apps/api/run_dev.sh` (bash), which `cd` to `apps/api` for you.

## Mobile setup

1. `cd apps/mobile`
2. `npm install`
3. Copy `.env.example` to `.env`
4. Run app: `npx expo start`

### Firebase mobile env setup

Firebase does not use a Postgres-style database URL in mobile. Configure Firebase client values in `apps/mobile/.env`:

```env
EXPO_PUBLIC_FIREBASE_API_KEY=your_api_key
EXPO_PUBLIC_FIREBASE_AUTH_DOMAIN=your_project_id.firebaseapp.com
EXPO_PUBLIC_FIREBASE_PROJECT_ID=your_project_id
EXPO_PUBLIC_FIREBASE_STORAGE_BUCKET=your_project_id.appspot.com
EXPO_PUBLIC_FIREBASE_MESSAGING_SENDER_ID=your_sender_id
EXPO_PUBLIC_FIREBASE_APP_ID=your_app_id
EXPO_PUBLIC_API_BASE_URL=http://172.16.202.63:8000
```

Get these values from Firebase Console -> Project Settings -> General -> Your apps -> Web app config.
Keep `apps/mobile/.env` local and do not commit it.

## Push notifications (Expo + FCM)

This project uses **Expo** for native wiring and the **Expo push notification pipeline**. **Firebase (FCM)** supports **message delivery** (especially on **Android**). You do **not** need to hand-edit Gradle or `build.gradle` for the managed Expo flow; follow Expo + EAS + Firebase console steps instead.

### What you add locally (never commit secrets)

1. Download `google-services.json` from the Firebase Console (Android app registered with the same package as `android.package` in `apps/mobile/app.json`).
2. Save it as `apps/mobile/google-services.json` (gitignored).
3. `app.json` references it via `android.googleServicesFile`.

### Packages

- `expo-notifications`
- `expo-device`
- `expo-constants`

### EAS project ID (required for real push tokens)

1. Run `npx eas init` (or `eas build:configure`) in `apps/mobile` and copy the project ID.
2. Set `extra.eas.projectId` in `apps/mobile/app.json` **or** `EXPO_PUBLIC_EAS_PROJECT_ID` in `apps/mobile/.env`.

### FCM and EAS credentials

1. Firebase: Project settings → Cloud Messaging (FCM enabled).
2. Firebase: Project settings → Service accounts → generate private key JSON (**do not commit**).
3. Expo: `npx eas credentials` → Android → **Google Service Account (FCM V1)** → upload the JSON.

### Expo Go is not enough for full notification testing

Push notifications **do not work reliably in Expo Go**. Use a **development build** or **production / EAS build**:

- `npx expo prebuild` then `npx expo run:android`, or
- `npx eas build --platform android`

### Backend: device token registration

After login, on a supported device, the app can request notification permission, obtain an Expo push token, and call:

- `POST /notifications/register-device` with body `{ "token": "<ExponentPushToken[...]>", "platform": "android" | "ios" }`
- Admin dispatch trigger: `POST /notifications/dispatch-medication-reminders`
- Admin retry trigger: `POST /notifications/retry-dispatches`

Tokens are stored in **`device_tokens`** (`user_id` + `token`, unique pair). **FastAPI** remains the place that decides *when* to send; FCM delivers *to the device*.

### Product next step

Say **“connect notifications to medications”** to wire schedules/triggers and send logic against stored tokens.

## Env notes

- **`DATABASE_URL`:** Postgres connection string for the API (required for production-like runs; tests may use SQLite in memory).
- **Mobile:** `EXPO_PUBLIC_API_BASE_URL` for the API base URL.
- If you use **Supabase only as Postgres**, any Supabase-specific keys stay **backend-only** and are unrelated to Firebase push.

## Testing

Backend tests:

1. `cd apps/api`
2. `pytest -q`

Tests cover auth, route protection, dashboard, health tips, symptom checker, device registration, chat, clinics, appointments, medications, and admin controls (including role-based restrictions).

## Symptom checker (Phase 3)

- Mobile: 4-step wizard (symptoms → duration → severity → guidance).
- Backend: persisted history per user; rule-based urgency `EMERGENCY` | `CONSULT` | `SELF_CARE`.
- Emergency messaging includes South Africa **10177** where applicable.
- Copy avoids diagnosing illness; encourages professional care.
