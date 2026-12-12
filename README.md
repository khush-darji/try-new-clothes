# Try New Clothes

See clothes on yourself before you buy them. Get matching outfit suggestions with shop links, and save looks for AR/VR.

- **Try on:** upload your photo, then add a garment as a photo or a product link. Your face stays as it is (light makeup is optional). You can change your pose, but your body size never changes.
- **Pairing:** get bottoms, summer and winter layers, shoes, hairstyles, and accessories, each with shop links.
- **Saved looks:** keep looks and export them later as GLB/USDZ for AR and VR.

## Stack

| App | Tech |
|---|---|
| `apps/web` | Next.js 15, React 19 |
| `apps/mobile` | Expo SDK 53, expo-router (iOS and Android) |
| `apps/api` | FastAPI (try-on providers, garment ingestion, stylist) |
| `packages/shared` | zod schemas and typed API client used by web and mobile |

## Getting started

```bash
cp .env.example .env            # fill in keys you have; everything runs on mocks without them
npm install

# Database (Postgres 17 in Docker; creates `tnc` and `tnc_test`)
npm run db:up

# API
cd apps/api && python3 -m venv .venv && source .venv/bin/activate && pip install -e '.[dev]' && cd ../..
npm run db:migrate              # apply Alembic migrations
npm run dev:api                 # http://localhost:8000/docs

npm run dev:web                 # http://localhost:3000
npm run dev:mobile              # Expo dev server
```

## Claude Code setup

- Project skills live in `.claude/skills/`, and project guidance is in `CLAUDE.md`.
- MCP servers are defined in `.mcp.json`:
  - **jira** (Atlassian remote MCP): run `/mcp` in Claude Code and sign in to `khushdarji.atlassian.net`.
  - **github** (GitHub remote MCP): `export GITHUB_PERSONAL_ACCESS_TOKEN=...` (a fine-grained PAT with contents, pull requests, and issues on this repo) before starting Claude Code.
- Workflow: Jira **TNC** ticket → `feat/TNC-<n>-slug` branch → PR into `main`. See `.claude/skills/jira-github-flow/SKILL.md`.

## Sign-in (Clerk)

Without Clerk keys everything runs in **dev mode**: no sign-in, one local user. To turn sign-in on:

1. Create an application at https://dashboard.clerk.com. Enable **Email (verification code)**, **Google**, and **Apple** under *User & authentication*.
2. Copy the keys into `.env` (see `.env.example`):
   - Web: `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY`
   - Mobile: `EXPO_PUBLIC_CLERK_PUBLISHABLE_KEY` (the same publishable key)
   - API: `AUTH_MODE=clerk` and `CLERK_ISSUER` (the Frontend API URL shown with the keys)
3. Mobile Google/Apple: in Clerk -> *Native applications*, allow the redirect `trynewclothes://sso-callback`. For native Apple sign-in on iOS, add the bundle id `com.khushdarji.trynewclothes`.
4. Vercel: add the two web keys under *Project -> Settings -> Environment Variables*.

The API verifies Clerk session tokens (RS256, issuer, expiry, `azp`) and maps each Clerk user to a row in `users` (`auth_subject`). Every query is scoped to that user.

## Database

- Schema lives in `apps/api/app/db/tables.py`; migrations in `apps/api/migrations/versions/`.
- New migration: change `tables.py`, then `npm run db:revision -- "describe change"` and review the generated file.
- `npm run db:psql` opens a psql shell. `docker compose down -v` wipes the local data.
- Tests run against `tnc_test` and apply the real migrations first.

## PR automation

| When | What | Setup needed |
|---|---|---|
| PR opened or updated, push to main | `e2e.yml` runs the Playwright e2e suite (fails the PR on broken flows), posts screenshots and video on the PR, and attaches them to the Jira ticket | Jira part: secrets `JIRA_USER_EMAIL`, `JIRA_API_TOKEN` |
| Same | `e2e-mobile` job: Maestro flows on an Android emulator (product link → try-on → suggestions → save look), with screenshots and a screen recording | none |
| Same | `e2e-auth` job: real Clerk sign-in e2e (redirects, email-code sign-in, per-user data, sign-out) | Secrets `CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY` from a Clerk **development** instance; skipped until set |
| PR opened or updated | Vercel preview deployment of `apps/web` | Vercel project linked to this repo, root directory `apps/web` |
| Push to main / `v*` tag | `deploy-api.yml`, `deploy-web.yml`, `deploy-mobile.yml`: Cloud Run, Vercel production, EAS builds (see `docs/deploy.md`) | GCP/Vercel/Expo config; each skips until set |
| PR merged into main | `jira-on-merge.yml` moves `TNC-<n>` (from the PR title or branch) to Done | Same Jira secrets |

## Checks

```bash
npm run typecheck
cd apps/api && pytest && ruff check .
npm run build -w @tnc/web && npm run e2e
```

Mobile e2e locally (Maestro on the Android emulator):
```bash
curl -fsSL "https://get.maestro.mobile.dev" | bash      # one-time Maestro install
~/Library/Android/sdk/emulator/emulator -avd Pixel_8 &  # start an emulator
npm run db:up && npm run db:migrate && npm run dev:api  # API on :8000 (dev auth)
python3 -m http.server 8099 --directory e2e/fixtures/shop &   # fixture shop
npm run e2e:mobile                                      # screenshots + recording in e2e/media
```

Contract between the API and the TypeScript models:
```bash
npm run contract:update   # after changing API models: refresh packages/shared/openapi.json
npm run contract          # check zod schemas match the API (CI runs this)
```

Real sign-in e2e locally (needs Clerk dev keys in your shell; the web build must use them too):
```bash
npm run build -w @tnc/web
E2E_AUTH=clerk CLERK_ISSUER=https://<your-app>.clerk.accounts.dev npm run e2e
```

## Copyright

Copyright (c) 2026 Khush Darji. All rights reserved. This code is publicly visible but **not open source**: no permission is granted to copy, modify, distribute or use it. See [LICENSE](LICENSE).
