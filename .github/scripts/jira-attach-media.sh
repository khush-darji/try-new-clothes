#!/usr/bin/env bash
# Attach e2e media to every Jira issue named in the PR title/branch, with a comment.
# Usage: jira-attach-media.sh <media-dir> <label>   (skips silently without JIRA_API_TOKEN)
set -euo pipefail
media_dir="$1"; label="$2"
[ -z "${JIRA_API_TOKEN:-}" ] && { echo "JIRA_API_TOKEN not set; skipping Jira"; exit 0; }
shopt -s nullglob
files=("$media_dir"/*.png "$media_dir"/*.webm "$media_dir"/*.mp4)
[ ${#files[@]} -eq 0 ] && exit 0
for key in $(node .github/scripts/jira.mjs keys); do
  node .github/scripts/jira.mjs attach "$key" "${files[@]}"
  {
    echo "h3. ${label}: screenshots and video for PR #${PR_NUMBER} (commit ${HEAD_SHA:0:7})"
    echo "PR: ${PR_URL}"
    [ -n "${DEST:-}" ] && echo "Media: https://github.com/${REPO}/tree/pr-media/${DEST}"
    echo
    for f in "$media_dir"/*.png; do echo "!$(basename "$f")|thumbnail!"; done
    for f in "$media_dir"/*.webm "$media_dir"/*.mp4; do echo "* [^$(basename "$f")]"; done
  } > /tmp/jira-comment.txt
  node .github/scripts/jira.mjs comment "$key" /tmp/jira-comment.txt
done
