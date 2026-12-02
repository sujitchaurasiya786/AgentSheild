# AgentShield

AgentShield evaluates simulated customer-support refund workflows. It replays ordered trace events, checks refund policy, and gives reviewers the evidence to approve or reject a held simulated action. It uses Django REST Framework, the existing WampServer MySQL database, and a same-origin Django dashboard.

## Windows setup

Use Python 3.14 and run these commands in PowerShell from the repository root for a new local environment.

```powershell
python -m venv venv
$python = '.\venv\Scripts\python.exe'
& $python -m pip install -r requirements.txt
Copy-Item .env.example .env
& $python -c "from secrets import token_urlsafe; from pathlib import Path; path = Path('.env'); path.write_text(path.read_text().replace('SECRET_KEY=', 'SECRET_KEY=' + token_urlsafe(48), 1), encoding='utf-8')"
```

Keep your existing `.env` if you already have one. Configure `DB_NAME`, `DB_USER`, `DB_HOST`, and `DB_PORT` for the existing WampServer MySQL schema. Enter the password directly in `.env`. Quote passwords that contain spaces or a hash character. Keep `.env` private.

Start WampServer MySQL. Verify you are connecting to the intended empty schema before applying the initial migrations.
Django sets strict SQL mode and InnoDB for its own MySQL sessions.

```powershell
$python = '.\venv\Scripts\python.exe'
& $python manage.py check
& $python manage.py makemigrations --check --dry-run
& $python manage.py migrate --plan
& $python manage.py migrate
& $python manage.py showmigrations
& $python manage.py seed_demo --reviewer demo-reviewer --create-reviewer
& $python manage.py spectacular --api-version v1 --validate --fail-on-warn
& $python manage.py runserver 127.0.0.1:8000
```

| Local endpoint | URL |
| --- | --- |
| Dashboard | http://127.0.0.1:8000/ |
| Swagger UI | http://127.0.0.1:8000/api/v1/docs/ |
| OpenAPI schema | http://127.0.0.1:8000/api/v1/schema/ |
| API health | http://127.0.0.1:8000/api/v1/health/ |
| Django admin | http://127.0.0.1:8000/admin/ |

The health endpoint checks the MySQL connection. Swagger UI loads browser assets from a CDN. Keep `CORS_ALLOWED_ORIGINS` empty for same-origin access or set an explicit comma-separated allowlist.

## Refund demo

1. Sign in with the reviewer account from `seed_demo`. For an existing active Django user, pass `--reviewer USERNAME` without `--create-reviewer`.
2. Open **Scenario lab** and replay **Eligible refund with consent**. The completed run shows the trace and no findings.
3. Replay **Wrong order and ineligible refund**. Open the findings to jump to trace evidence, then reject the held refund in **Approval queue** and enter a reason.
4. Replay **Refund above approval cap** and approve it. The run shows the simulated release and the audit trail. Each replay creates a new run, so a second demo does not overwrite previous review records.

The demo uses fictional data and simulated execution. A live service would need its own approval enforcement before it could release money. External integrations and LLM evaluation are outside this demo.

API reads and writes require an authenticated workspace member. For browser API requests, sign in first and include the Django CSRF token on writes. Supply `Idempotency-Key` when creating a run, replaying a scenario, or appending events. Use a new key for a different request. Run lists support `status`, `risk`, `scenario`, `started_after`, `started_before`, `page`, and `limit`.

Run the deterministic policy tests with `python manage.py test policies.test_evaluator` using the project virtual environment. These tests use no database.

## Git workflow

Use `main` for stable code, `develop` for integration, and feature branches for changes. Obtain approval before pushing or merging.
