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

## Phase 4: AI health chat (Gemini, backend-only)

- The **Expo app never holds** the Gemini API key. All model calls go through **FastAPI**.
- Set **`GEMINI_API_KEY`** and optional **`GEMINI_MODEL`** (default `gemini-2.0-flash`) in `apps/api/.env`. If the key is missing or the provider errors, the API returns a **safe fallback** assistant message and still persists the exchange.
- The server uses a **fixed system prompt**: no final diagnosis, no prescriptions, encourages professional care, and includes **South Africa emergency number 10177** when relevant.
- **Chat history** is stored per user in **`chat_messages`**. **`DELETE /chat/history`** clears it.
- **Symptom checker handoff:** the client may send **`symptom_check_id`** on `POST /chat/message`; the API verifies the check belongs to the user and injects a factual summary into context (not a client-supplied diagnosis).
- **Firebase / FCM** is unrelated to chat; it is only for push delivery as documented above.

## Backend setup

1. `cd apps/api`
2. Create a virtual env and activate it.
3. `pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and set **`DATABASE_URL`** to your Postgres connection string.
5. Optional admin seed: `python -m scripts.seed_admin`
6. Optional tips seed: `python -m scripts.seed_health_tips`
7. Run API: `uvicorn app.main:app --reload`

## Mobile setup

1. `cd apps/mobile`
2. `npm install`
3. Copy `.env.example` to `.env`
4. Run app: `npx expo start`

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

Tests cover auth, route protection, dashboard, health tips, symptom checker, device registration, and chat (including fallback and safety wording).

## Symptom checker (Phase 3)

- Mobile: 4-step wizard (symptoms → duration → severity → guidance).
- Backend: persisted history per user; rule-based urgency `EMERGENCY` | `CONSULT` | `SELF_CARE`.
- Emergency messaging includes South Africa **10177** where applicable.
- Copy avoids diagnosing illness; encourages professional care.
