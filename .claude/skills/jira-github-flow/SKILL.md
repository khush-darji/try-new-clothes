---
name: jira-github-flow
description: Use for the automatic ticket-to-PR workflow — picking up a Jira issue in project TNC, creating a branch, implementing, committing, opening a GitHub pull request into main, and moving the Jira issue. Trigger on "work on TNC-123", "pick up the next ticket", "open a PR for this", or "update Jira".
---

# Jira → GitHub flow

- Jira site `khushdarji.atlassian.net`, project key **TNC**
- GitHub repo `khush-darji/try-new-clothes`, base branch **main** (protected, no direct pushes)
- MCP servers (see `.mcp.json`): `jira` (Atlassian, OAuth via `/mcp`) and `github` (needs `GITHUB_PERSONAL_ACCESS_TOKEN`). The `gh` CLI is a fallback for GitHub.

## Steps

1. **Read the ticket:** `getJiraIssue` for `TNC-<n>`. Restate the acceptance criteria. If they are missing, ask before coding.
2. **Start:** transition the issue to *In Progress*, then branch from an up-to-date main:
   `git switch main && git pull && git switch -c <type>/TNC-<n>-<short-slug>` (type: `feat`, `fix`, `chore`, `docs`, `refactor`).
3. **Implement:** follow the relevant domain skill (`virtual-try-on`, `outfit-stylist`, `garment-ingestion`, `look-export-ar-vr`, `monorepo-dev`). Run checks before committing:
   `npm run typecheck` and `cd apps/api && pytest && ruff check .`
4. **Commit:** Conventional Commits with the Jira key: `feat(TNC-<n>): <imperative summary>`.
   - Author is the repository's git user (Khush Darji). **Do not add `Co-Authored-By`, "Generated with", or any AI/assistant attribution** to commits or PRs.
5. **PR:** push the branch and open a PR into `main` titled `TNC-<n>: <summary>`, using `.github/pull_request_template.md` (summary, Jira link, test plan, screenshots for UI changes). Do not merge. The owner reviews.
6. **Close the loop:** comment the PR URL on the Jira issue and transition it to *In Review*.

## Never

- Push to or merge into `main`, force-push shared branches, or commit `.env` files, photos, or credentials.
- Create Jira issues or change ticket scope unless asked.
