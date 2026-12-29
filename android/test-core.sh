#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
src=src/main/java/com/madar/field
javac --release 17 -d "$work" "$src"/{ConnectionState,SessionClock,QueueCipher,SyncOrder,BusinessIntent,NativePushEnvelope,MadarPalette}.java tests/{ConnectionStateTest,TrackingCoreTest,BusinessIntentTest,NativePushEnvelopeTest,MadarPaletteTest}.java
java -cp "$work" com.madar.field.ConnectionStateTest
java -cp "$work" com.madar.field.TrackingCoreTest
java -cp "$work" com.madar.field.BusinessIntentTest
java -cp "$work" com.madar.field.NativePushEnvelopeTest

java -cp "$work" com.madar.field.MadarPaletteTest
