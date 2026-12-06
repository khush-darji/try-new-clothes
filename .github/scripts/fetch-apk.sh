#!/usr/bin/env bash
# Put the debug APK where run-mobile-e2e.sh expects it. CI phone jobs don't wait for the
# `android-apk` job to start: they boot the emulator first and call this afterwards.
# Uses the APK restored from cache if present; otherwise waits for this run's `android-apk`
# artifact (uploaded by the android-apk job) and downloads it.
# Env: GH_TOKEN, REPO, RUN_ID.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
dest="$ROOT/apps/mobile/android/app/build/outputs/apk/debug"
mkdir -p "$dest"
if [ -f "$ROOT/apk/app-debug.apk" ]; then cp "$ROOT/apk/app-debug.apk" "$dest/"; echo "APK from cache"; exit 0; fi
[ -f "$dest/app-debug.apk" ] && { echo "APK already present"; exit 0; }
echo "Waiting for the android-apk job…"
for _ in $(seq 1 120); do   # up to 20 min
  id=$(gh api "repos/$REPO/actions/runs/$RUN_ID/artifacts" --jq '.artifacts[] | select(.name=="android-apk") | .id' 2>/dev/null | head -1)
  if [ -n "$id" ]; then
    gh api "repos/$REPO/actions/artifacts/$id/zip" > /tmp/apk.zip && unzip -o -q /tmp/apk.zip -d "$dest"
    echo "APK from the android-apk job"; ls -la "$dest"; exit 0
  fi
  state=$(gh api "repos/$REPO/actions/runs/$RUN_ID/jobs" --jq '.jobs[] | select(.name=="android-apk") | .conclusion' 2>/dev/null || true)
  [ "$state" = failure ] || [ "$state" = cancelled ] && { echo "::error::android-apk job $state"; exit 1; }
  sleep 10
done
echo "::error::Timed out waiting for the android-apk artifact"; exit 1
