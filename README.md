# Vision Monitor
Real-time workplace activity detection platform (manager-only dashboard).
## Manager dashboard quick start

1. If `.env` is missing, run `Copy-Item .env.example .env` in PowerShell. Set your local database credentials and a random `JWT_SECRET` of at least 32 bytes. Keep the real `.env` out of Git.
2. Before the first run, generate a setup token with `python -c "import secrets; print(secrets.token_urlsafe(32))"` and place it in your local `.env` as `SETUP_TOKEN`. Keep it private. Setup requires at least 32 characters and rejects obvious placeholder values.
3. Open Docker Desktop and double-click `start.bat`. It starts the database, applies migrations, and launches the API and website. Follow the first-run setup link on the sign-in page. Once the first manager is created, setup closes permanently. Remove `SETUP_TOKEN` from `.env` after setup.
4. Open [http://localhost:3000](http://localhost:3000) and sign in. On later runs, open Docker Desktop and double-click `start.bat`.

The website checks your session with the API before it shows the dashboard. This version includes the navigation and sign-in flow. Employee enrollment, live video, alerts, and reports arrive in later phases.

Read AGENTS.md and docs/ first. Build order for Codex: docs/PROMPTS.md.
