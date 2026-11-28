# Vision Monitor
Real-time workplace activity detection platform (manager-only dashboard).
## Manager dashboard quick start

1. If `.env` is missing, run `Copy-Item .env.example .env` in PowerShell. Set your local database credentials and a random `JWT_SECRET` of at least 32 bytes. Keep the real `.env` out of Git.
2. Run `docker compose up -d --build postgres redis api`, then apply the migrations with `make migrate`.
3. [Create your first manager](services/api/README.md#create-the-first-demo-manager). Set `AUTH_ORG_ID` in your local `.env` to the organization ID printed by the command.
4. Run `docker compose up -d --build api web`. Open [http://localhost:3000](http://localhost:3000) and sign in.

The website checks your session with the API before it shows the dashboard. This version includes the navigation and sign-in flow. Employee enrollment, live video, alerts, and reports arrive in later phases.

Read AGENTS.md and docs/ first. Build order for Codex: docs/PROMPTS.md.
