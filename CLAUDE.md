# Try New Clothes

Users upload their own photos, add clothes (a photo or a product link), see the clothes on themselves, get matching suggestions (bottoms, summer and winter layers, shoes, hairstyles, accessories, with shop links), and save looks for later AR/VR rendering. The product ships as a web app and a mobile app.

## Product invariants (never break)
- The user's **face stays as it is**. Light makeup is the only allowed change.
- **Pose may change; body size and shape may not.**
- User photos and body data are private. Never log them, commit them, or send them to services other than the configured providers.

## Privacy rules (TNC-14)
- Try-on requires photo-processing consent (`users.photo_consent_at`; `POST/DELETE /me/photo-consent`). Keep the provider list in `apps/web/app/privacy/page.tsx` and the consent prompts accurate when adding a provider.
- `DELETE /me` relies on FK cascades from `users`. Any new user-owned table or stored file must be deleted with the account (add a test in `tests/test_privacy.py`).
- Never log image bytes, signed URLs or tokens. `app/log_scrub.py` redacts them; extend its patterns for new providers.

## Layout
- `apps/web`: Next.js 15 · `apps/mobile`: Expo SDK 53 · `apps/api`: FastAPI · `packages/shared`: zod schemas and API client
- Architecture: `docs/architecture.md`

## Skills (in `.claude/skills/`)
- `virtual-try-on`: try-on pipeline, identity and body locks
- `outfit-stylist`: pairing suggestions (Claude vision and structured output)
- `garment-ingestion`: product links and uploads → Garment
- `look-export-ar-vr`: saved looks, GLB/USDZ export
- `monorepo-dev`: running the stack, keeping TS and Python models in sync
- `jira-github-flow`: Jira TNC ticket → branch → PR into main

User-level skills that also apply: `react`, `node`, `fastapi-expert`, `python-pro`, `python-testing-patterns`, `gcp-vertexai`, `cloud-gcp`, `postgresql-table-design`, `api-designer`, `ci-cd`, `ui-ux-pro-max`, `playwright`.

## Workflow
- Jira project **TNC** (khushdarji.atlassian.net), GitHub `khush-darji/try-new-clothes`. Follow `jira-github-flow`.
- Commits and PRs are authored as Khush Darji. **No AI or assistant attribution** (no `Co-Authored-By`, no "Generated with") in commits or PR descriptions.
- Never push to `main` directly. Every change goes through a PR.

## Auth
- Clerk on web (`@clerk/nextjs`) and mobile (`@clerk/clerk-expo`, token in expo-secure-store). The API verifies Clerk JWTs (`app/auth.py`); `app/deps.py:current_user_id` gives the acting user.
- No Clerk keys means dev mode everywhere (`AUTH_MODE=dev`, one local user). Tests and CI e2e run in dev mode; `tests/test_auth.py` covers clerk mode with a local signing key.
- React versions: web uses 19.0.9 (hoisted at the root, shared with Next.js); mobile pins 19.0.0 (React Native needs an exact match) and `apps/mobile/metro.config.js` forces a single React. Don't bump one without the other's constraints.

## Database
- Postgres 17 via `docker compose up -d db` (`npm run db:up`). Schema: `apps/api/app/db/tables.py`; migrations: Alembic (`npm run db:migrate`).
- Every schema change ships with a reviewed Alembic migration; CI runs upgrade → downgrade → upgrade → `alembic check`.
- User-owned tables cascade on user delete (privacy); every query is scoped to the acting user (`app/deps.py`).

## E2E tests are mandatory
- Every feature or bug-fix PR adds or updates Playwright e2e tests (`e2e/tests/`) for the user-visible behaviour it changes. A feature isn't done until an automated test proves it, so nobody has to re-test it by hand.
- Extend `e2e/tests/walkthrough.spec.ts` (the reviewers' video) for new screens or flows, and add `shot()` screenshots.
- Sign-in flows go in `e2e/tests/auth.spec.ts` (real Clerk, `E2E_AUTH=clerk`); everything else runs in dev-auth mode.
- Mobile screens get Maestro flows in `apps/mobile/.maestro/` (run on an Android emulator in CI by the `e2e-mobile` job; locally `npm run e2e:mobile`).
- API behaviour also gets pytest coverage in `apps/api/tests/`.

## API ↔ TypeScript contract
- `packages/shared/openapi.json` is a committed snapshot of the API spec. After changing API models, run `npm run contract:update` and commit it (a pytest fails if it's stale).
- `npm run contract` checks the zod schemas in `packages/shared/src/schemas.ts` against that snapshot: fields, required/optional, nullability, enums. CI runs it.
- CI (`.github/workflows/e2e.yml`) runs the suite on every PR and push to main and fails the PR on any broken flow.

## Checks
```
npm run db:up
npm run typecheck
cd apps/api && pytest && ruff check .
npm run contract
npm run build -w @tnc/web && npm run e2e
```
