# MADAR V2 — Dev.26 | Android field client

Status: source changes and server/JVM/JS checks completed; Android build and device acceptance BLOCKED.
Base: `0.120.0-dev.25`, SQLite 55 unchanged. Android app ID remains `com.madar.field`, versionCode 12026, versionName 0.120.0-dev.26; minSdk 26, compile/target 35.

## Changes
- Native tracking activity: navy/teal presentation, RTL, Android 15 insets, pending point count scoped to the current company/device/session, expiry display and refresh every five seconds while an authenticated session is displayed. Existing explicit stop and recovery actions retained.
- A button opens the configured HTTPS workspace in the default external browser. No authentication cookie or device credential is transmitted in the URL; separate browser login may be required. This is not a native implementation of all business screens or a single-sign-on integration.
- Foreground tracking notification opens the native activity; its explicit stop action remains. Tracking stops on the next service window check if notifications or the tracking channel are disabled. Existing server-authorized time limits, encrypted queue, retry logic and scope checks retained. Android process death/reboot is NOT silently resumed; reopen and reconcile via the existing recovery flow.
- Reproducible debug build entry point `android/build-apk.sh` and optional manual GitHub Actions workflow `.github/workflows/android-debug.yml`. Workflow not executed. No production signing key or credentials included.

## Actual evidence
- `javac` / `java`: existing TrackingCoreTest passed (monotonic clock, authenticated encryption, durable stop/upload ordering).
- `PYTHONPATH=.:tests python -m unittest test_location -v`: 14 passed on SQLite (server authorization, work hours, duplicate events, offline replay, route/arrival analysis and scope).
- `node --test tests/test_field_progress.cjs tests/test_tracking_dashboard.cjs`: 6 passed.
- `bash -n android/build-apk.sh`: passed. Running the build script returned exit 2 because Gradle is not installed. No Android SDK Platform 35 was found in this environment. No APK generated; Android Java changes were not compiled against the SDK, no emulator/physical-device test, no native push notifications integrated.
- The existing PostgreSQL compatibility blockers remain. No production tenant modified; no full regression rerun for Dev.26.

## Build on a prepared workstation
Install JDK 17, Gradle 8.9, Android SDK Platform 35 and Build Tools 35.0.0, accept Android SDK licenses and set ANDROID_HOME. From source root run:

```bash
bash android/build-apk.sh
```

Alternatively add the source to a private GitHub repository and run **Android debug acceptance build** from Actions. Obtain the generated APK artifact only after the workflow succeeds. Debug signing is for test devices; use a managed release signing process for distribution. The Android app requires a trusted HTTPS deployment; a local HTTP Termux server is intentionally rejected. No weakening of TLS is included. Installing over a differently signed APK may fail; do not uninstall an existing app with unsynced readings.

## Physical device acceptance gate (all pending)
1. Install on Android 13–15; test login, same server and company in the separate browser workspace. Use test account/tenant, not production.
2. Grant precise location and notification permissions, start a session within configured hours; verify persistent notification, native state and server session.
3. Lock screen for 20 minutes and walk a controlled route; verify timestamps and expected gaps in the server route. Repeat with battery saver and vendor restrictions. Record actual gaps; no promise of uninterrupted capture.
4. Disconnect internet, capture locations during work window, stop session, reconnect; verify all valid queued readings uploaded once, stop time preserved, and queue reaches zero.
5. Disable GPS / revoke location or notification permission; verify interruption or safe stop and no capture after work deadline. Reboot or kill process and reopen; reconcile without silently resuming capture.
6. Reauthenticate after expiry, attempt another company and verify isolation. Check notification stop action and reopen.
7. Verify Android business notifications separately: current notification is foreground tracking only, not native business push.
