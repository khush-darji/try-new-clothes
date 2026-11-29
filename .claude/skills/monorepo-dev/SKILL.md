---
name: monorepo-dev
description: Use when adding features that touch more than one app in this monorepo (apps/web Next.js, apps/mobile Expo, apps/api FastAPI, packages/shared), running the stack locally, adding dependencies, or keeping the TypeScript and Python models in sync.
---

# Monorepo development

| Path | Stack | Run |
|---|---|---|
| `apps/web` | Next.js 15 (App Router, React 19) | `npm run dev:web` → http://localhost:3000 |
| `apps/mobile` | Expo SDK 53 + expo-router | `npm run dev:mobile` (press i or a) |
| `apps/api` | FastAPI, Python 3.11+ | `npm run dev:api` → http://localhost:8000/docs |
| `packages/shared` | zod schemas, types, typed API client | imported as `@tnc/shared` |
| Postgres 17 | Docker (`docker-compose.yml`) | `npm run db:up`, then `npm run db:migrate` |
| `e2e` | Playwright (desktop + Pixel 7), records screenshots and video into `e2e/media/` | `npm run e2e` |
| `apps/mobile/.maestro` | Maestro flows on Android (Expo Go) | `npm run e2e:mobile` (emulator + Maestro installed) |

## Rules

- **One contract:** `packages/shared/src/schemas.ts` (zod) and `apps/api/app/models.py` (pydantic) must agree. Change both in the same PR, run `npm run contract:update` to refresh `packages/shared/openapi.json`, then `npm run contract` to verify. CI enforces both.
- Web and mobile call the API only through `createApiClient`. Never call `fetch` directly against the API.
- Feature parity: a user-facing flow ships on web and mobile together, or the PR says which platform is behind and links the follow-up Jira ticket.
- Dependencies: JS through npm workspaces (`npm i <pkg> -w @tnc/web`); for mobile, prefer `npx expo install <pkg>` from `apps/mobile` so versions match the Expo SDK. Python dependencies go in `apps/api/pyproject.toml`.
- Configuration goes through environment variables listed in `.env.example`. Never hard-code keys.
- Schema changes: edit `apps/api/app/db/tables.py`, then run `npm run db:revision -- "msg"` and review the migration. Never edit an applied migration.
- Every feature or fix ships with e2e tests in `e2e/tests/` (see CLAUDE.md, "E2E tests are mandatory").
- Before a PR: `npm run typecheck`, then `cd apps/api && pytest && ruff check .`, then `npm run e2e`. CI runs the same checks.
