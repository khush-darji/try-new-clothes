#!/usr/bin/env bash
# Run the Maestro mobile e2e suite against Expo Go on an already-running Android emulator.
# Expects the API on :8000 (AUTH_MODE=dev) and the fixture shop on :8099 to be running on this host.
# Screenshots + a screen recording land in $MEDIA_DIR (default e2e/media).
#   Local: start emulator, `npm run db:up`, API, shop (see README), then `npm run e2e:mobile`.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
MEDIA_DIR="${MEDIA_DIR:-$ROOT/e2e/media}"
mkdir -p "$MEDIA_DIR"
export MAESTRO_CLI_NO_ANALYTICS=1 EXPO_NO_TELEMETRY=1

adb wait-for-device
# The app reaches Metro, the API and the shop on the host through adb reverse, so `localhost` works.
for port in 8081 8000 8099; do adb reverse "tcp:$port" "tcp:$port"; done

echo "Starting Metro + Expo Go (installs Expo Go on the emulator if needed)…"
( cd "$ROOT/apps/mobile" && CI=1 npx expo start --android --port 8081 > "$MEDIA_DIR/../metro.log" 2>&1 ) &
METRO_PID=$!
cleanup() { kill "$METRO_PID" 2>/dev/null || true; pkill -f "expo start" 2>/dev/null || true; }
trap cleanup EXIT

for _ in $(seq 1 120); do curl -fs http://localhost:8081/status | grep -q running && break; sleep 2; done
for _ in $(seq 1 150); do adb shell pm list packages | grep -q host.exp.exponent && break; sleep 2; done
adb shell pm list packages | grep -q host.exp.exponent || { echo "Expo Go was not installed"; tail -50 "$MEDIA_DIR/../metro.log"; exit 1; }

adb shell screenrecord --bit-rate 4000000 --time-limit 180 /sdcard/tnc-e2e.mp4 &
REC_PID=$!

status=0
( cd "$MEDIA_DIR" && maestro test "$ROOT/apps/mobile/.maestro" \
    --format junit --output "$MEDIA_DIR/../maestro-report.xml" \
    --test-output-dir "$MEDIA_DIR/../maestro" ) || status=$?

kill -INT "$REC_PID" 2>/dev/null || true
sleep 3
adb pull /sdcard/tnc-e2e.mp4 "$MEDIA_DIR/app-android-walkthrough.mp4" >/dev/null 2>&1 || true
exit "$status"
