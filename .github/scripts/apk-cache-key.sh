#!/usr/bin/env bash
# Print the cache key for the debug APK: a hash of everything that changes the *native* app
# (native modules and their versions, Expo config, config plugins, native files) via
# @expo/fingerprint. JS-only changes keep the same key, because a debug build loads its JS from
# Metro at test time. Needs node_modules installed. Run it before `expo prebuild` rewrites files.
set -euo pipefail
cd "$(dirname "$0")/../../apps/mobile"
hash=$(npx --no-install fingerprint fingerprint:generate --platform android 2>/dev/null \
  | node -e 'let s="";process.stdin.on("data",d=>s+=d).on("end",()=>process.stdout.write(JSON.parse(s).hash))')
[ -n "$hash" ] || { echo "fingerprint failed" >&2; exit 1; }
echo "apk-debug-x86_64-fp-$hash"
