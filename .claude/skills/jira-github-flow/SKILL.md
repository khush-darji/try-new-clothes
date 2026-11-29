---
name: jira-github-flow
description: Use for the automatic ticket-to-PR workflow — picking up a Jira issue in project TNC, creating a branch, implementing, committing, opening a GitHub pull request into main, and moving the Jira issue. Trigger on "work on TNC-123", "pick up the next ticket", "open a PR for this", or "update Jira".
---

# Jira → GitHub flow

- Jira site `khushdarji.atlassian.net`, project key **TNC**
- GitHub repo `khush-darji/try-new-clothes`, base branch **main** (protected, no direct pushes)
- MCP servers (see `.mcp.json`): `jira` (Atlassian, OAuth via `/mcp`) and `github` (needs `GITHUB_PERSONAL_ACCESS_TOKEN`). The `gh` CLI is a fallback for GitHub.

## Steps

Jira statuses (global transitions): **Backlog → Selected for development → In Progress → Done**. There is no "In Review" status.

1. **Read the ticket:** `getJiraIssue` for `TNC-<n>`. Restate the acceptance criteria. If they are missing, ask before coding.
2. **Start:** transition the issue to *In Progress*, then branch from an up-to-date main:
   `git switch main && git pull && git switch -c <type>/TNC-<n>-<short-slug>` (type: `feat`, `fix`, `chore`, `docs`, `refactor`).
3. **Implement:** follow the relevant domain skill (`virtual-try-on`, `outfit-stylist`, `garment-ingestion`, `look-export-ar-vr`, `monorepo-dev`). Run checks before committing:
   `npm run db:up`, `npm run typecheck`, `cd apps/api && pytest && ruff check .`, and `npm run e2e` (needs `npm run build -w @tnc/web`).
   For user-visible changes, extend `e2e/tests/walkthrough.spec.ts` so the recorded video shows the new feature, and add `shot()` screenshots for new screens.
4. **Commit:** Conventional Commits with the Jira key: `feat(TNC-<n>): <imperative summary>`.
   - Author is the repository's git user (Khush Darji). **Do not add `Co-Authored-By`, "Generated with", or any AI/assistant attribution** to commits or PRs.
5. **PR:** push the branch and open a PR into `main` titled `TNC-<n>: <summary>`, using `.github/pull_request_template.md` (summary, Jira link, test plan, screenshots for UI changes). Do not merge. The owner reviews.
6. **Close the loop:** comment the PR URL on the Jira issue. Leave it *In Progress*.

## What happens automatically (GitHub Actions)

- **PR opened or updated** → `pr-media.yml` runs the Playwright walkthrough on Postgres + API + web. It publishes the screenshots and video to the `pr-media` branch, posts or updates a sticky PR comment, and attaches the media to the Jira issue with a comment. The Jira step needs the `JIRA_USER_EMAIL` and `JIRA_API_TOKEN` repo secrets.
- **PR opened or updated** → Vercel builds a preview deployment of `apps/web` and comments its URL on the PR. This needs the Vercel project linked to the repo.
- **PR merged into main** → `jira-on-merge.yml` moves every `TNC-<n>` found in the PR title or branch to **Done** and comments the PR link.
- The issue key must appear in the PR title (`TNC-<n>: …`) or the branch name (`feat/TNC-<n>-…`) for this to work.

## Never

- Push to or merge into `main`, force-push shared branches, or commit `.env` files, photos, or credentials.
- Create Jira issues or change ticket scope unless asked.
