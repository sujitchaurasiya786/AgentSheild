# AgentShield

AgentShield's Django REST Framework foundation uses an existing WampServer MySQL database. The Django configuration lives in `config/`, and `accounts/` defines the custom user model. API routes are namespaced under `/api/v1/`.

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
& $python manage.py spectacular --api-version v1 --validate --fail-on-warn
& $python manage.py runserver 127.0.0.1:8000
```

| Local endpoint | URL |
| --- | --- |
| Django development server | http://127.0.0.1:8000/ |
| Swagger UI | http://127.0.0.1:8000/api/v1/docs/ |
| OpenAPI schema | http://127.0.0.1:8000/api/v1/schema/ |
| API health | http://127.0.0.1:8000/api/v1/health/ |
| Django admin | http://127.0.0.1:8000/admin/ |

The health endpoint verifies the application responds. Swagger UI loads the browser assets from a CDN. Keep `CORS_ALLOWED_ORIGINS` empty for same-origin access or set an explicit comma-separated allowlist.

## Git workflow

Use `main` for stable code, `develop` for integration, and feature branches for changes. Obtain approval before pushing or merging.
