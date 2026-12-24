#!/usr/bin/env bash
# Publish e2e screenshots/videos to the `pr-media` branch and upsert the sticky PR comment.
# Usage: publish-media.sh <media-dir>
# Env: GH_TOKEN, REPO, PR_NUMBER, HEAD_SHA, RUN_URL. Writes `dest=<path>` to $GITHUB_OUTPUT.
# The comment lists every file in the destination folder, so jobs that publish later (e.g. the
# Clerk auth job) re-render a complete comment.
set -euo pipefail
media_dir="$1"
dest="pr-${PR_NUMBER}/${HEAD_SHA:0:7}"
remote="https://x-access-token:${GH_TOKEN}@github.com/${REPO}.git"
work="$(mktemp -d)"
bot=(-c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com")

if git ls-remote --exit-code --heads "$remote" pr-media >/dev/null; then
  # pr-media holds every PR's media (many GB), so fetch no blobs up front and check out only this PR's
  # folder plus the files written below. A full clone no longer fits in the job's timeout.
  git clone --quiet --depth 1 --filter=blob:none --sparse --branch pr-media "$remote" "$work"
  git -C "$work" sparse-checkout set "pr-${PR_NUMBER}" apps/web
else
  git -C "$work" init -q -b pr-media && git -C "$work" remote add origin "$remote"
  printf '# PR media\n\nScreenshots and videos posted to pull requests by the E2E workflow.\n' > "$work/README.md"
fi
mkdir -p "$work/$dest" && cp "$media_dir"/* "$work/$dest/"
# This branch holds only media. Vercel builds every pushed branch from the project's Root Directory
# (apps/web), so tell it to skip this branch entirely instead of failing on a missing directory.
mkdir -p "$work/apps/web"
printf '{\n  "git": { "deploymentEnabled": false },\n  "ignoreCommand": "exit 0"\n}\n' > "$work/apps/web/vercel.json"
git -C "$work" add -A
git -C "$work" "${bot[@]}" commit -q -m "media: PR #${PR_NUMBER} @ ${HEAD_SHA:0:7}" || true
for _ in 1 2 3; do
  git -C "$work" push -q origin pr-media && break
  git -C "$work" "${bot[@]}" pull -q --rebase origin pr-media
done
echo "dest=$dest" >> "${GITHUB_OUTPUT:-/dev/null}"

raw="https://github.com/${REPO}/blob/pr-media/${dest}"
cd "$work/$dest"
shopt -s nullglob
{
  echo "<!-- pr-media -->"
  echo "## E2E screenshots and video (commit \`${HEAD_SHA:0:7}\`)"
  echo
  echo "Recorded by the Playwright e2e suite against Postgres + API + web."
  echo
  echo "### Videos"
  for f in *.webm *.mp4; do echo "- [${f}](${raw}/${f})"; done
  echo
  echo "### Screenshots"
  echo
  echo "| Desktop | Mobile |"
  echo "|---|---|"
  for f in desktop-*.png; do
    m="mobile-${f#desktop-}"; right=""
    [ -f "$m" ] && right="<img src=\"${raw}/${m}?raw=true\" width=\"260\">"
    echo "| <img src=\"${raw}/${f}?raw=true\" width=\"520\"><br>\`${f#desktop-}\` | ${right} |"
  done
  section() {  # section <title> <prefix> <width>
    local files=( $(ls "$2"*.png 2>/dev/null || true) )
    [ ${#files[@]} -eq 0 ] && return
    echo; echo "### $1"; echo
    for f in "${files[@]}"; do echo "<img src=\"${raw}/${f}?raw=true\" width=\"$3\"> "; done
    echo
  }
  section "Sign-in (real Clerk)" "auth-" 520
  section "Android app (Maestro on an emulator)" "app-android-" 240
  echo
  echo "Playwright report and all files: [workflow run](${RUN_URL})"
} > "$work/comment.md"

id=$(gh api "repos/${REPO}/issues/${PR_NUMBER}/comments" --paginate \
       --jq '[.[] | select(.body | startswith("<!-- pr-media -->"))][0].id // empty')
if [ -n "$id" ]; then
  gh api -X PATCH "repos/${REPO}/issues/comments/${id}" -F body=@"$work/comment.md" >/dev/null
else
  gh pr comment "$PR_NUMBER" --repo "$REPO" --body-file "$work/comment.md"
fi
