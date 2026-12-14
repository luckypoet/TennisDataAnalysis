#!/usr/bin/env bash
set -euo pipefail
# 必须在 macOS + Xcode 环境执行。Windows 本机不具备条件。
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

BUILD="$ROOT/build/ios"
rm -rf "$BUILD"
cmake -S "$ROOT/core" -B "$BUILD" \
  -DCMAKE_SYSTEM_NAME=iOS \
  -DCMAKE_OSX_ARCHITECTURES=arm64 \
  -DCMAKE_OSX_DEPLOYMENT_TARGET=17.0 \
  -DCMAKE_INSTALL_PREFIX="$BUILD/install"

cmake --build "$BUILD" --target tennis_core --configuration Release
cmake --install "$BUILD"

xcodebuild -create-xcframework \
  -library "$BUILD/install/lib/libtennis_core.a" \
  -headers "$ROOT/core/include" \
  -output "$ROOT/ios/TennisAnalyzer/Frameworks/TennisCore.xcframework"

echo "XCFramework created"
