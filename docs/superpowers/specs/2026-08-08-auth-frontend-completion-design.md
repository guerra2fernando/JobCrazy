# CareerAgent — Auth + Frontend Completion Design
**Date:** 2026-08-08  
**Status:** Approved

---

## 1. Scope

Complete CareerAgent from Phase 3–5 backend to a fully working product:

1. **Auth system** — JWT (HttpOnly cookies), register/login/logout/refresh/forgot-password/reset-password
2. **Phase 6 Review Queue API** — backend CRUD for `review_items` collection
3. **Frontend completion** — install shadcn@latest, all missing pages, real API calls
4. **Type alignment** — fix TS type bugs, align enums to backend Pydantic models

---

## 2. Auth Architecture

### Token Strategy
- **Access token:** JWT, HS256, 15-minute TTL
- **Refresh token:** opaque UUID v4, 7-day TTL, stored in MongoDB `refresh_tokens` collection
- Both issued as `HttpOnly; Secure; SameSite=Lax` cookies
- Frontend uses `credentials: 'include'` on every request — never reads token values

### Token Rotation
- On 401: frontend calls `POST /auth/refresh` → retries original request once
- If refresh also fails (401): clear local state, redirect to `/login`

### Password Security
- `bcrypt` with cost factor 12

### Password Reset Flow
- `POST /auth/forgot-password` → generate UUID token, store in MongoDB `password_reset_tokens` (1hr TTL), send Resend email
- Email contains link: `{FRONTEND_URL}/reset-password?token=<uuid>`
- `POST /auth/reset-password` → validate token (not expired, not used), hash new password, mark token used

---

## 3. Backend Changes

### New MongoDB Collections

**`users`**
```json
{
  "_id": "ObjectId",
  "email": "string (unique, indexed)",
  "hashed_password": "string (bcrypt)",
  "full_name": "string",
  "is_active": "bool",
  "created_at": "datetime",
  "updated_at": "datetime"
}
```

**`refresh_tokens`**
```json
{
  "_id": "ObjectId",
  "user_id": "string",
  "token": "string (UUID, indexed)",
  "expires_at": "datetime",
  "revoked": "bool",
  "created_at": "datetime"
}
```

**`password_reset_tokens`**
```json
{
  "_id": "ObjectId",
  "user_id": "string",
  "token": "string (UUID, indexed)",
  "expires_at": "datetime",
  "used": "bool",
  "created_at": "datetime"
}
```

### New Files
- `apps/api/models/user.py` — Pydantic models for user, tokens
- `apps/api/services/auth_service.py` — register, login, refresh, password reset logic
- `apps/api/services/email_service.py` — Resend email client (reset link, welcome)
- `apps/api/routes/auth.py` — all `/auth/*` endpoints
- `apps/api/routes/review.py` — Phase 6 review queue endpoints
- `apps/api/dependencies.py` — `get_current_user` FastAPI dependency (reads JWT cookie)

### Auth Endpoints
```
POST /auth/register          → 201 { user }
POST /auth/login             → 200 { user }, sets cookies
POST /auth/logout            → 200, clears cookies, revokes refresh token
POST /auth/refresh           → 200, rotates refresh token, new access token cookie
POST /auth/forgot-password   → 200 (always, prevent email enumeration)
POST /auth/reset-password    → 200
GET  /auth/me                → 200 { user } (requires valid access token)
```

### Review Queue Endpoints (Phase 6)
```
GET  /api/v1/review                    → list UNKNOWN_ANSWER items for current user
POST /api/v1/review/{item_id}/resolve  → submit answer, optionally save to profile.custom_qa_facts
POST /api/v1/review/{item_id}/skip     → mark SKIPPED
```

### Route Auth Guard
All `/api/v1/*` routes gain `current_user: UserDocument = Depends(get_current_user)`.

---

## 4. Frontend Changes

### shadcn@latest Setup
- Base color: `slate`, Dark mode: `class` strategy
- Components: Button, Card, Input, Label, Badge, Table, Dialog, Sheet, Tabs, Progress, Separator, Avatar, DropdownMenu, Alert, Skeleton, Form

### API Client (`apps/web/lib/api.ts`)
- Typed fetch wrapper, `credentials: 'include'`
- 401 interceptor: refresh → retry once → redirect `/login`

### New Pages
| Route | Description |
|-------|-------------|
| `/login` | Email + password |
| `/register` | full_name + email + password |
| `/forgot-password` | Email input |
| `/reset-password` | Token from URL + new password |
| `/jobs` | Paginated list, filters, trigger discovery |
| `/jobs/[id]` | Detail + score breakdown + prepare application |
| `/applications` | List with status badges |
| `/applications/[id]` | CV preview, fact-check panel, cover letter |
| `/profile` | View/edit profile, export to S3 |

---

## 5. Environment Variables

### Backend (`apps/api/.env`)
```
MONGODB_URI=
MONGODB_DB_NAME=careerAgent
JWT_SECRET=                          # openssl rand -hex 32
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_DAYS=7
RESEND_API_KEY=
RESEND_FROM_EMAIL=noreply@yourdomain.com
FRONTEND_URL=http://localhost:3000
ENVIRONMENT=development
AWS_REGION=
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
S3_BUCKET_NAME=
SQS_DISCOVERY_URL=
SQS_SCORING_URL=
SQS_CV_URL=
SQS_BROWSER_URL=
SQS_REVIEW_URL=
DISCOVERY_CONFIGS=[]
```

### Frontend (`apps/web/.env.local`)
```
NEXT_PUBLIC_API_URL=http://localhost:8000
```

---

## 6. Build Order

1. Backend: user model + auth service + email service + dependencies
2. Backend: auth routes + review routes
3. Backend: guard all `/api/v1/*` routes
4. Backend: update config + requirements + main.py
5. Frontend: fix TypeScript types
6. Frontend: install shadcn@latest
7. Frontend: API client + auth context + middleware
8. Frontend: auth pages
9. Frontend: layout update
10. Frontend: dashboard + review (real data)
11. Frontend: jobs, applications, profile pages
