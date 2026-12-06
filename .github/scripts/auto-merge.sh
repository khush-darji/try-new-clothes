#!/usr/bin/env bash
# Opt-in auto-merge for PRs whose merge-ready status is green, then walk up the PR stack.
#   auto-merge.sh check <sha>          refresh merge-ready for <sha>; merge its PRs if green + opted in
#   auto-merge.sh merged <head> <base> a PR from branch <head> merged into <base>: retarget the PRs
#                                      stacked on <head> to <base> and check them
# A PR opts in with "- [x] Merge automatically when all checks pass" in its description or the
# `automerge` label. Only PRs targeting main are merged, so nothing lands on a stale feature branch.
# Merges made with the workflow token don't trigger other workflows, so this script follows the
# stack itself (merge -> retarget the next PR -> check it) instead of relying on new events.
# Env: GH_TOKEN, REPO.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"

retarget_and_check() {  # <merged head branch> <its base>
  local n sha
  for n in $(gh pr list --repo "$REPO" --base "$1" --state open --json number --jq '.[].number'); do
    echo "Retargeting #$n: $1 -> $2"
    gh pr edit "$n" --repo "$REPO" --base "$2" >/dev/null
    gh pr comment "$n" --repo "$REPO" --body "Base changed to \`$2\` because the PR below it merged. With auto-merge ticked, this PR merges as soon as its checks are green." >/dev/null
    sha=$(gh pr view "$n" --repo "$REPO" --json headRefOid --jq .headRefOid)
    check "$sha"
  done
}

check() {  # <sha>
  local sha="$1" state n pr wants base head
  state=$("$here/merge-ready.sh" "$sha" | sed -n 's/.* -> \([a-z]*\):.*/\1/p')
  [ "$state" = success ] || return 0
  for n in $(gh api "repos/$REPO/commits/$sha/pulls" --jq '.[] | select(.state == "open") | .number'); do
    pr=$(gh pr view "$n" --repo "$REPO" --json baseRefName,headRefName,isDraft,headRefOid,body,labels)
    [ "$(jq -r .headRefOid <<<"$pr")" = "$sha" ] || continue
    wants=$(jq -r '((.body // "") | test("- \\[[xX]\\] Merge automatically")) or ([.labels[].name] | index("automerge") != null)' <<<"$pr")
    [ "$wants" = true ] || { echo "#$n is ready; auto-merge not ticked"; continue; }
    [ "$(jq -r .isDraft <<<"$pr")" = false ] || { echo "#$n is a draft"; continue; }
    base=$(jq -r .baseRefName <<<"$pr"); head=$(jq -r .headRefName <<<"$pr")
    if [ "$base" != main ]; then
      echo "::notice::#$n is ready but targets $base; it auto-merges after the PR below it merges."
      continue
    fi
    echo "Auto-merging #$n into main"
    if gh pr merge "$n" --repo "$REPO" --merge --match-head-commit "$sha"; then
      retarget_and_check "$head" main
    else
      echo "::warning::#$n could not be merged automatically (conflict, or the branch changed)"
    fi
  done
}

case "${1:-}" in
  check) check "$2" ;;
  merged) retarget_and_check "$2" "$3" ;;
  *) echo "usage: $0 check <sha> | merged <head> <base>" >&2; exit 2 ;;
esac
