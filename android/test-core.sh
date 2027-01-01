#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
src=src/main/java/com/madar/field
javac --release 17 -d "$work" "$src"/{ConnectionState,SessionClock,QueueCipher,SyncOrder,BusinessIntent,NativePushEnvelope,MadarPalette,OfficeWorkspace,GpsWorkspace,LoginExperience,ReturnWorkspace,ReturnCommand,CustodyCommand,NativeWorkspacePresentation,CustomerWorkspace,WarehouseWorkspace}.java tests/{ConnectionStateTest,TrackingCoreTest,BusinessIntentTest,NativePushEnvelopeTest,MadarPaletteTest,OfficeWorkspaceTest,GpsWorkspaceTest,LoginExperienceTest,ReturnWorkspaceTest,ReturnCommandTest,CustodyCommandTest,NativeWorkspacePresentationTest,CustomerWorkspaceTest,WarehouseWorkspaceTest}.java
java -cp "$work" com.madar.field.ConnectionStateTest
java -cp "$work" com.madar.field.TrackingCoreTest
java -cp "$work" com.madar.field.BusinessIntentTest
java -cp "$work" com.madar.field.NativePushEnvelopeTest

java -cp "$work" com.madar.field.MadarPaletteTest

java -cp "$work" com.madar.field.OfficeWorkspaceTest

java -cp "$work" com.madar.field.GpsWorkspaceTest

java -cp "$work" com.madar.field.LoginExperienceTest

java -cp "$work" com.madar.field.ReturnWorkspaceTest

java -cp "$work" com.madar.field.ReturnCommandTest

java -cp "$work" com.madar.field.CustodyCommandTest


java -cp "$work" com.madar.field.NativeWorkspacePresentationTest


java -cp "$work" com.madar.field.CustomerWorkspaceTest

java -cp "$work" com.madar.field.WarehouseWorkspaceTest
