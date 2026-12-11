#!/usr/bin/env bash
# Compute the `merge-ready` commit status for a commit: green only when every other check passed.
# The repo has no branch protection (private repo, no GitHub Pro), so this is a visible soft gate.
#   Usage: merge-ready.sh <sha>        Env: GH_TOKEN, REPO. DRY_RUN=1 prints instead of posting.
# Rules:
#   - pending: the CI or E2E workflow hasn't run for this commit yet, or any check is queued/running
#   - failure: any check (or other commit status) failed, was cancelled or timed out
#     (except a Vercel preview that hit the free plan's daily deployment quota: that isn't a build
#      error, just "try again tomorrow", so it's ignored; a real Vercel build failure still blocks)
#   - pending: checks passed but the PR is stacked on another branch (its parent must merge first)
#   - success: everything else
set -euo pipefail
sha="$1"; ctx="merge-ready"
required_workflows=("CI" "E2E")

runs="$(gh api "repos/$REPO/actions/runs?head_sha=$sha&per_page=100" \
  --jq '.workflow_runs[] | select(.name != "Merge ready") | select(.event == "pull_request" or .event == "push" or .event == "workflow_dispatch") | "\(.name)\t\(.status)\t\(.conclusion)"')"
checks="$(gh api "repos/$REPO/commits/$sha/check-runs?per_page=100" --paginate \
  --jq '.check_runs[] | select(.name != "gate" and .name != "retarget-stack" and .name != "merge-ready") | "\(.name)\t\(.status)\t\(.conclusion)"')"
statuses="$(gh api "repos/$REPO/commits/$sha/status" \
  --jq ".statuses[] | select(.context != \"$ctx\") | \"\(.context)\t\(.state)\t\(.target_url // \"\")\"")"

state=success; desc="All checks passed: OK to merge"
missing=()
for wf in "${required_workflows[@]}"; do
  printf '%s\n' "$runs" | cut -f1 | grep -qx "$wf" || missing+=("$wf")
done
failed="$( { printf '%s\n' "$checks" | awk -F'\t' '$2=="completed" && $3!="success" && $3!="skipped" && $3!="neutral" {print $1}'
             printf '%s\n' "$statuses" | awk -F'\t' '($2=="failure" || $2=="error") && $3 !~ /build-rate-limit/ {print $1}'; } | sed '/^$/d' | sort -u)"
running="$( { printf '%s\n' "$checks" | awk -F'\t' '$2!="completed" && $1!="" {print $1}'
              printf '%s\n' "$runs" | awk -F'\t' '$2!="completed" && $1!="" {print $1}'
              printf '%s\n' "$statuses" | awk -F'\t' '$2=="pending" {print $1}'; } | sed '/^$/d' | sort -u)"

if [ -n "$failed" ]; then
  state=failure; desc="Do not merge: $(echo "$failed" | paste -sd, - | sed 's/,/, /g') failed"
elif [ -n "$running" ] || [ ${#missing[@]} -gt 0 ]; then
  state=pending
  waiting="$( { echo "$running"; printf '%s\n' "${missing[@]:-}"; } | sed '/^$/d' | sort -u | paste -sd, - | sed 's/,/, /g')"
  desc="Wait: still running ($waiting)"
fi
# A stacked PR (base isn't main) must wait for the PR below it: merging it now would land it on a
# feature branch that's already merged or about to be, not on main.
if [ "$state" = success ]; then
  # Only PRs whose head IS this commit; commits/<sha>/pulls also lists every PR stacked above it.
  for base in $(gh api "repos/$REPO/commits/$sha/pulls" --jq ".[] | select(.state == \"open\" and .head.sha == \"$sha\") | .base.ref" | sort -u); do
    [ "$base" = main ] && continue
    parent=$(gh pr list --repo "$REPO" --head "$base" --state open --json number --jq '.[0].number // empty')
    state=pending
    desc="Checks passed. Stacked on ${base}: merge ${parent:+#$parent }first; this then moves to main"
  done
fi
desc="${desc:0:139}"   # GitHub limits the description to 140 characters

echo "$sha -> $state: $desc"
echo "state=$state" >> "${GITHUB_OUTPUT:-/dev/null}"
if [ "${DRY_RUN:-}" != 1 ]; then
  gh api -X POST "repos/$REPO/statuses/$sha" -f state="$state" -f context="$ctx" \
    -f description="$desc" -f target_url="https://github.com/$REPO/commit/$sha/checks" >/dev/null
fi
