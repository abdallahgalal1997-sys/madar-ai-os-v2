# MADAR Preview — synthetic, loopback-only
Product source: 5bb217a6bd4cfa810dd8f7389ef848b8f430f1af. This package is the accepted product with separate preview launch support, not a production deployment or new application.
 
## Run
Linux/WSL2 with Python 3.12, Docker Engine / Docker Desktop (Compose v2), and available loopback ports 55432/55433. The script creates two disposable PostgreSQL 16 containers, uses existing synthetic acceptance fixtures, starts the actual existing HTTP runtime on localhost, and prints its assigned port. No production connection, no real data. From the root:
 
```bash
bash preview/run.sh --serve
```
 
Visit the displayed URL. Synthetic accounts: direct@example.test (owner), approval@example.test (other company owner), rep@example.test (rep), procurement-accountant@example.test (accountant). Password: test-password-only. These credentials are for generated test data only. Ctrl+C stops the loopback server and removes the two preview containers/volumes. This does NOT prove a production-safe runtime, real APK, FCM, complete business journey acceptance, or remote private preview. No port forwarding to public networks. Do not run against a real database.
 
```bash
bash preview/run.sh --smoke
```
 
Writes the operational smoke receipt and actual owner desktop screenshot to preview-evidence. The first run downloads free open-source dependencies and images; requires internet and local Docker capacity. GitHub workflow runs the same launch script in isolated disposable infrastructure, with a sanitized OpenRouter free-model advice check (no source, customer data, or credentials sent in prompts). All checks are deterministic; model output is never executed.
