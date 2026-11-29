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

# API
cd apps/api && python3 -m venv .venv && source .venv/bin/activate && pip install -e '.[dev]' && cd ../..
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

## Checks

```bash
npm run typecheck
cd apps/api && pytest && ruff check .
```
