#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
src=src/main/java/com/madar/field
javac --release 17 -d "$work" "$src"/{ConnectionState,SessionClock,QueueCipher,SyncOrder}.java tests/{ConnectionStateTest,TrackingCoreTest}.java
java -cp "$work" com.madar.field.ConnectionStateTest
java -cp "$work" com.madar.field.TrackingCoreTest
