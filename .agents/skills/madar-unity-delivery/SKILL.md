---
name: madar-unity-delivery
description: Develop and verify MADAR's approved unified role-aware RTL design system across web and native Android, including source-backed customer and GPS journeys.
---
# MADAR Unity delivery
- Al-Faris is the operational content reference; MADAR's current server and business workflows are authoritative. One role-aware layout per device, six palettes, light/dark, original MADAR artwork.
- Consult exact reviewed upstream references in docs/unity/SKILLS-LOCK.md. Use guidance, not remote executable scripts. No external model, external location sharing, paid services or arbitrary dependencies.
- Reuse original actions, permission checks, transactional writes, idempotency and encrypted queues. Test real behavior; diagnose failures; verify successful CI and artifact hashes, no fabricated success.
- Retain Java Views, native package, GPS foreground-service permissions, workers and queues. Safe area, IME, accessible native controls and OS haptics; actual device and signing/FCM gates remain separate.
- GPS owner only until server-authorized roles are separately proven. Show observed timestamps and gaps, never label stale readings live. Never invent geographic roads/routes.
- Review every registered screen, track API/device gaps. No production/deploy/merge, no prohibited campaign/day-close restoration. Private preview remains synthetic/read-only.
