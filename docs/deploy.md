# Deploying

| Part | Where | Trigger | Workflow |
|---|---|---|---|
| API | Cloud Run (`tnc-api-staging`, `tnc-api`) | staging on push to `main` (when `apps/api` changed), production on a `v*` tag | `deploy-api.yml` |
| Web | Vercel | preview per PR (Vercel Git integration), production on a `v*` tag | `deploy-web.yml` |
| Mobile | EAS Build, TestFlight, Play internal track | `v*` tag (production), or run manually for `preview` | `deploy-mobile.yml` |

Every workflow checks its configuration first and exits green with "skipping" when it is missing, so the repo
stays deployable-by-config rather than by code change.

## API (Cloud Run)
- Image: `apps/api/Dockerfile` (non-root, `PORT` from Cloud Run). `RUN_MIGRATIONS=true` runs Alembic at start;
  staging sets it, production migrates deliberately before a tagged release.
- Repository **variables**: `GCP_PROJECT_ID`, `GCP_REGION` (optional), `GCP_WORKLOAD_IDENTITY_PROVIDER`,
  `GCP_DEPLOY_SERVICE_ACCOUNT`. Auth is Workload Identity Federation, so there are no service-account keys.
- GitHub environments `staging` and `production` (add required reviewers on `production`).
- Artifact Registry repo `tnc` in the region; Cloud SQL / Postgres 17 reachable from Cloud Run.
- Secret Manager secrets mounted by the deploy: `tnc-database-url`, `tnc-clerk-secret-key`, `tnc-anthropic-api-key`.
  Other env (`GCS_BUCKET`, `CLERK_ISSUER`, `TRYON_PROVIDER`, ...) are set on the service; names are in `.env.example`.

## Web (Vercel)
- Link the project with root directory `apps/web` (see `apps/web/vercel.json`), set the env vars from `.env.example`
  in Vercel (`NEXT_PUBLIC_API_URL`, Clerk keys). Previews need nothing else.
- For the tag workflow add secrets `VERCEL_TOKEN`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID`.

## Mobile (EAS)
- `apps/mobile/eas.json` has `development`, `preview` (internal APK / ad-hoc) and `production` profiles.
- Secrets: `EXPO_TOKEN`. Run `eas init` once to link the Expo project, `eas credentials` for iOS/Android signing,
  and fill `ascAppId` and a Play service-account key in EAS for `eas submit`.
- Set `EXPO_PUBLIC_API_URL` and the Clerk key as EAS environment variables, not in the repo.

## Secrets
Nothing sensitive is committed. Runtime secrets live in Secret Manager (API), Vercel env (web) and EAS env (mobile);
CI-only tokens are GitHub secrets.

## Error reporting (Sentry, TNC-42)
Off everywhere until a DSN is set. Every event is scrubbed before it leaves the process (request
bodies, cookies, auth headers and user details dropped; tokens, signed URLs and image data redacted).

| Where | Variables |
|---|---|
| API (Secret Manager) | `SENTRY_DSN`, `SENTRY_ENVIRONMENT` |
| Web (Vercel env) | `NEXT_PUBLIC_SENTRY_DSN`, `NEXT_PUBLIC_SENTRY_ENVIRONMENT` (browser); `SENTRY_DSN`, `SENTRY_ENVIRONMENT` (server) |
| Mobile (EAS env, build time) | `EXPO_PUBLIC_SENTRY_DSN`, `EXPO_PUBLIC_SENTRY_ENVIRONMENT` |

Source-map upload is not wired: it needs a Sentry auth token and the `@sentry/react-native` Expo
config plugin / `withSentryConfig`. Add them together when the Sentry project exists.

## Health checks (TNC-94)
- `GET /health`: liveness. The process is up; it has no dependencies, so a slow database never restarts the container.
- `GET /health/ready`: readiness. Runs `SELECT 1` against the database with a 3 s timeout. Returns 200 `{"status":"ready","database":"ok"}`, or 503 `{"status":"not ready","database":"unavailable"}` with no error details.

The deploy workflow's smoke test checks both after each deploy. On Cloud Run, set `/health/ready` as the service's
startup probe (HTTP GET, port 8080) in the service settings or YAML, so a revision that can't reach the database never
receives traffic, and keep `/health` as the liveness probe.
