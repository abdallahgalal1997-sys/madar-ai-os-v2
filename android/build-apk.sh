#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
command -v java >/dev/null || { echo 'JDK 17 is required' >&2; exit 2; }
command -v gradle >/dev/null || { echo 'Gradle 8.9 is required (Android Gradle Plugin 8.7.3)' >&2; exit 2; }
SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}"
if [[ -z "$SDK" || ! -f "$SDK/platforms/android-35/android.jar" ]]; then
  echo 'Android SDK Platform 35 is required; set ANDROID_HOME.' >&2
  exit 2
fi
export ANDROID_HOME="$SDK"
# A debug APK is only for controlled installation and acceptance testing.
args=()
if [[ -n "${MADAR_PREVIEW_ORIGIN:-}" ]]; then
  args+=("-PmadarPreviewOrigin=$MADAR_PREVIEW_ORIGIN")
fi
gradle --no-daemon --console=plain "${args[@]}" assembleDebug
APK=build/outputs/apk/debug/MadarField-debug.apk
if [[ ! -f "$APK" ]]; then
  APK=$(find build/outputs/apk/debug -maxdepth 1 -name '*.apk' -print -quit)
fi
[[ -n "$APK" && -f "$APK" ]] || { echo 'No APK produced' >&2; exit 3; }
printf 'Debug APK: %s/%s\n' "$PWD" "$APK"
sha256sum "$APK"
