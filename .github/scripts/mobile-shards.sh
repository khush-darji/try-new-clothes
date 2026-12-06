#!/usr/bin/env bash
# Split the Maestro flows listed in apps/mobile/.maestro/config.yaml (flowsOrder) into at most
# $1 shards (default 3), round-robin, and print a GitHub Actions matrix as JSON:
#   [{"shard":1,"flows":"try-on-flow look-detail-flow"},{"shard":2,"flows":"profile-flow"}]
# Fails if a top-level flow file is missing from flowsOrder, so no flow is silently skipped.
set -euo pipefail
max="${1:-3}"
dir="$(cd "$(dirname "$0")/../.." && pwd)/apps/mobile/.maestro"
order=()
while IFS= read -r name; do [ -n "$name" ] && order+=("$name"); done < <(
  sed -n '/flowsOrder:/,$p' "$dir/config.yaml" | sed -n 's/^[[:space:]]*-[[:space:]]*\([A-Za-z0-9_.-]*\).*/\1/p')
for f in "$dir"/*.yaml; do
  name="$(basename "$f" .yaml)"; [ "$name" = config ] && continue
  printf '%s\n' "${order[@]}" | grep -qx "$name" || { echo "Flow $name.yaml is missing from flowsOrder in config.yaml" >&2; exit 1; }
done
n=${#order[@]}; [ "$n" -lt "$max" ] && max=$n
entries=()
for ((s = 0; s < max; s++)); do
  flows=""
  for ((i = s; i < n; i += max)); do flows="${flows:+$flows }${order[$i]}"; done
  entries+=("{\"shard\":$((s + 1)),\"flows\":\"$flows\"}")
done
(IFS=,; echo "[${entries[*]}]")
