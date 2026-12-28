#!/bin/sh
# Run from any directory. Full desktop checks, no device required.
set -eu
cd "$(dirname "$0")/.."
out=$(mktemp -d)
trap 'rm -f "$out"/*.test; rmdir "$out"' EXIT
python=${PYTHON:-.venv/bin/python}
"$python" -B -m unittest -q
node --check prism_scene.js
node --check prism_live.js
node --test tests/live.js
for src in tests/*.cpp; do
  exe="$out/$(basename "$src" .cpp).test"
  if [ "$(uname)" = Darwin ]; then
    "${CXX:-c++}" -std=c++11 -O2 -I CodexPrism -isystem "$(xcrun --show-sdk-path)/usr/include/c++/v1" "$src" -o "$exe"
  else
    "${CXX:-c++}" -std=c++11 -O2 -I CodexPrism "$src" -o "$exe"
  fi
  "$exe"
done
