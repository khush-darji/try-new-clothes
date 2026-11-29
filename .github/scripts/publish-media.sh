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
  git clone --quiet --depth 1 --branch pr-media "$remote" "$work"
else
  git -C "$work" init -q -b pr-media && git -C "$work" remote add origin "$remote"
  printf '# PR media\n\nScreenshots and videos posted to pull requests by the E2E workflow.\n' > "$work/README.md"
fi
mkdir -p "$work/$dest" && cp "$media_dir"/* "$work/$dest/"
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
  for f in *.webm; do echo "- [${f}](${raw}/${f})"; done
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
  others=( $(ls *.png | grep -vE '^(desktop|mobile)-' || true) )
  if [ ${#others[@]} -gt 0 ]; then
    echo
    echo "### Sign-in (real Clerk)"
    echo
    for f in "${others[@]}"; do echo "<img src=\"${raw}/${f}?raw=true\" width=\"520\"><br>\`${f}\`<br>"; done
  fi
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
