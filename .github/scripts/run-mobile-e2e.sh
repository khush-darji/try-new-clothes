#!/usr/bin/env bash
# Run Maestro mobile e2e flows against a debug build of the app on a running Android emulator.
# Expects the API on :8000 (AUTH_MODE=dev) and the fixture shop on :8099 to be running on this host.
# Screenshots + a screen recording land in $MEDIA_DIR (default e2e/media).
#   FLOWS="try-on-flow profile-flow"  run only these flows (CI shards); default: every flow in
#                                     config.yaml flowsOrder, in order.
#   SHARD=2                           suffix for the screen recording, so shards don't collide.
#   Local: start emulator, `npm run db:up`, API, shop (see README), then `npm run e2e:mobile`.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
FLOW_DIR="$ROOT/apps/mobile/.maestro"
MEDIA_DIR="${MEDIA_DIR:-$ROOT/e2e/media}"
OUT_DIR="$MEDIA_DIR/.."
mkdir -p "$MEDIA_DIR"
export MAESTRO_CLI_NO_ANALYTICS=1 EXPO_NO_TELEMETRY=1

if [ -z "${FLOWS:-}" ]; then
  FLOWS="$("$ROOT/.github/scripts/mobile-shards.sh" 1 | sed -n 's/.*"flows":"\([^"]*\)".*/\1/p')"
fi
echo "Flows: $FLOWS"

adb wait-for-device
# The app reaches Metro, the API and the shop on the host through adb reverse, so `localhost` works.
for port in 8081 8000 8099; do adb reverse "tcp:$port" "tcp:$port"; done

# Install the debug build of our app (built by the workflow, or locally with:
#   cd apps/mobile && npx expo prebuild --platform android && cd android && ./gradlew assembleDebug)
APK="$ROOT/apps/mobile/android/app/build/outputs/apk/debug/app-debug.apk"
[ -f "$APK" ] || { echo "Missing $APK; build the Android app first"; exit 1; }
adb install -r "$APK" >/dev/null

# CI starts and warms Metro in an earlier step (while the emulator boots); start it here otherwise.
if ! curl -fs http://localhost:8081/status | grep -q running; then
  echo "Starting Metro…"
  ( cd "$ROOT/apps/mobile" && CI=1 EXPO_PUBLIC_E2E=1 npx expo start --port 8081 > "$OUT_DIR/metro.log" 2>&1 ) &
  trap 'pkill -f "expo start" 2>/dev/null || true' EXIT
  for _ in $(seq 1 120); do curl -fs http://localhost:8081/status | grep -q running && break; sleep 2; done
  curl -fs http://localhost:8081/status | grep -q running || { echo "Metro did not start"; tail -50 "$OUT_DIR/metro.log"; exit 1; }
fi

video="app-android-walkthrough${SHARD:+-shard$SHARD}.mp4"
adb shell screenrecord --bit-rate 4000000 --time-limit 180 /sdcard/tnc-e2e.mp4 &
REC_PID=$!

status=0
for flow in $FLOWS; do
  echo "::group::Maestro flow $flow"
  ( cd "$MEDIA_DIR" && maestro test "$FLOW_DIR/$flow.yaml" \
      --format junit --output "$OUT_DIR/maestro-report-$flow.xml" \
      --test-output-dir "$OUT_DIR/maestro/$flow" ) || { status=1; echo "::error::Maestro flow $flow failed"; }
  echo "::endgroup::"
done

kill -INT "$REC_PID" 2>/dev/null || true
sleep 3
adb pull /sdcard/tnc-e2e.mp4 "$MEDIA_DIR/$video" >/dev/null 2>&1 || true
# Maestro writes takeScreenshot images into its test-output folder; publish them with the rest.
find "$OUT_DIR/maestro" -name "app-android-*.png" -exec cp {} "$MEDIA_DIR/" \; 2>/dev/null || true
exit "$status"
