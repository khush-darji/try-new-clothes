#!/usr/bin/env bash
# Opt-in auto-merge: keep ticked PRs up to date with their base, merge them into main once green,
# and walk up the PR stack.
#   auto-merge.sh check <sha>           refresh merge-ready for <sha>; for its ticked PRs: update the
#                                       branch if it's behind its base, else merge it if green
#   auto-merge.sh merged <head> <base>  a PR from <head> merged into <base>: retarget the PRs stacked
#                                       on <head> to <base>, then refresh the ticked PRs on <base>
#   auto-merge.sh base-updated <base>   <base> moved (e.g. a push to main): update its ticked PRs
# A PR opts in with "- [x] Merge automatically when all checks pass" in its description or the
# `automerge` label. Only PRs targeting main are merged, so nothing lands on a stale feature branch.
#
# Pushes and merges made with the workflow token don't trigger other workflows, so this script:
#  - starts CI and E2E itself (workflow_dispatch) after updating a branch, and
#  - follows the stack itself (merge -> retarget the next PR -> check it) instead of waiting for events.
# Env: GH_TOKEN, REPO. DRY_RUN=1 prints the writes (update, dispatch, merge, retarget) instead.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
export DRY_RUN="${DRY_RUN:-}"

write() {  # run a mutating command, or print it in dry-run mode
  if [ "$DRY_RUN" = 1 ]; then echo "  [dry-run] $*"; else "$@"; fi
}

wants_automerge() {  # <pr json>
  jq -r '((.body // "") | test("- \\[[xX]\\] Merge automatically")) or ([.labels[].name] | index("automerge") != null)' <<<"$1"
}

post_status() {  # <sha> <state> <description>
  write gh api -X POST "repos/$REPO/statuses/$1" -f state="$2" -f context=merge-ready \
    -f description="${3:0:139}" -f target_url="https://github.com/$REPO/commit/$1/checks" >/dev/null
}

# Merge the latest <base> into the PR branch, then start CI and E2E on the new commit.
update_branch() {  # <pr number> <head sha> <head branch> <base branch>
  local n="$1" sha="$2" head="$3" base="$4" new wf
  echo "Updating #$n ($head) with the latest $base"
  [ "$DRY_RUN" = 1 ] && { echo "  [dry-run] update-branch #$n, then gh workflow run ci.yml/e2e.yml --ref $head"; return 0; }
  if ! gh api -X PUT "repos/$REPO/pulls/$n/update-branch" -f expected_head_sha="$sha" >/dev/null 2>&1; then
    echo "::warning::#$n can't be updated from $base automatically (merge conflict?)"
    post_status "$sha" failure "Can't update from $base automatically (conflict). Resolve it, then auto-merge continues."
    return 0
  fi
  for _ in $(seq 1 30); do   # the update is asynchronous
    new=$(gh pr view "$n" --repo "$REPO" --json headRefOid --jq .headRefOid)
    [ "$new" != "$sha" ] && break
    sleep 2
  done
  [ "$new" = "$sha" ] && { echo "::warning::#$n update didn't land yet"; return 0; }
  post_status "$new" pending "Updated with the latest $base; checks re-running"
  for wf in ci.yml e2e.yml; do
    gh workflow run "$wf" --repo "$REPO" --ref "$head" \
      || echo "::warning::couldn't start $wf on $head (does its workflow file have workflow_dispatch?)"
  done
}

check() {  # <sha>
  local sha="$1" state n pr base head behind
  state=$("$here/merge-ready.sh" "$sha" | sed -n 's/.* -> \([a-z]*\):.*/\1/p')
  for n in $(gh api "repos/$REPO/commits/$sha/pulls" --jq ".[] | select(.state == \"open\" and .head.sha == \"$sha\") | .number"); do
    pr=$(gh pr view "$n" --repo "$REPO" --json baseRefName,headRefName,isDraft,headRefOid,body,labels)
    [ "$(wants_automerge "$pr")" = true ] || { echo "#$n: auto-merge not ticked"; continue; }
    [ "$(jq -r .isDraft <<<"$pr")" = false ] || { echo "#$n is a draft"; continue; }
    base=$(jq -r .baseRefName <<<"$pr"); head=$(jq -r .headRefName <<<"$pr")
    behind=$(gh api "repos/$REPO/compare/$base...$head" --jq .behind_by)
    # Only PRs on main are updated: a stacked PR is brought up to date when it moves to main
    # (its parent branch doesn't have the workflow_dispatch trigger needed to restart checks).
    if [ "$behind" -gt 0 ] && [ "$base" = main ]; then
      update_branch "$n" "$sha" "$head" "$base"   # checks restart on the updated commit
      continue
    fi
    [ "$state" = success ] || { echo "#$n: up to date; waiting for checks ($state)"; continue; }
    if [ "$base" != main ]; then
      echo "#$n is ready but stacked on $base; it merges after the PR below it."
      continue
    fi
    echo "Auto-merging #$n into main"
    if write gh pr merge "$n" --repo "$REPO" --merge --match-head-commit "$sha"; then
      retarget_and_check "$head" main
      base_updated main
    else
      echo "::warning::#$n could not be merged automatically (conflict, or the branch changed)"
    fi
  done
}

retarget_and_check() {  # <merged head branch> <its base>
  local n sha
  for n in $(gh pr list --repo "$REPO" --base "$1" --state open --json number --jq '.[].number'); do
    echo "Retargeting #$n: $1 -> $2"
    write gh pr edit "$n" --repo "$REPO" --base "$2" >/dev/null
    write gh pr comment "$n" --repo "$REPO" --body "Base changed to \`$2\` because the PR below it merged. With auto-merge ticked, this PR is updated with the latest \`$2\` and merges once its checks are green." >/dev/null
    sha=$(gh pr view "$n" --repo "$REPO" --json headRefOid --jq .headRefOid)
    check "$sha"
  done
}

base_updated() {  # <base branch>: bring its ticked PRs up to date
  local n pr
  for n in $(gh pr list --repo "$REPO" --base "$1" --state open --json number --jq '.[].number'); do
    pr=$(gh pr view "$n" --repo "$REPO" --json headRefOid,body,labels,isDraft)
    [ "$(wants_automerge "$pr")" = true ] && [ "$(jq -r .isDraft <<<"$pr")" = false ] || continue
    check "$(jq -r .headRefOid <<<"$pr")"
  done
}

case "${1:-}" in
  check) check "$2" ;;
  merged) retarget_and_check "$2" "$3"; base_updated "$3" ;;
  base-updated) base_updated "$2" ;;
  *) echo "usage: $0 check <sha> | merged <head> <base> | base-updated <base>" >&2; exit 2 ;;
esac
