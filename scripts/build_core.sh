#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

cmake -S "$ROOT/core" -B "$ROOT/build/core" -DCMAKE_BUILD_TYPE=Release
cmake --build "$ROOT/build/core" --parallel

"$ROOT/build/core/core_tests"
echo "Core build and tests OK"
