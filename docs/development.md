# Development

## Environment

Python 3.11 or newer. `requirements.txt` holds runtime dependencies with exact versions; `requirements-dev.txt` adds the test tools.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

On Linux, `sounddevice` needs the PortAudio library (`libportaudio2` on Debian and Ubuntu) and `opencv-python` needs `libgl1`.

## Configuration

Settings come from environment variables or `.env` (see `.env.example`). `app/core/config.py` validates them when the application starts:

| Variable | Rule |
| --- | --- |
| `APP_ENV` | `development`, `test` or `production` |
| `DEBUG` | false by default; must be false in production |
| `DATABASE_URL` | SQLAlchemy URL |
| `SECRET_KEY` | at least 16 characters; at least 32, and not the example value, in production |
| `BIOMETRIC_TEMPLATE_ENCRYPTION_KEY` | a valid Fernet key |
| `OPERATOR_API_KEY_SHA256` | 64 hex characters, or empty to disable operator endpoints; required in production |
| `RISK_GRANT_THRESHOLD`, `RISK_STEP_UP_THRESHOLD` | `0 < step_up <= grant <= 1` |
| `DEFAULT_DOOR_MODE` | only `SIMULATED` |

## Database and migrations

```powershell
docker compose up -d
.\.venv\Scripts\python.exe -m alembic upgrade head
```

After changing a model, create a migration with `alembic revision --autogenerate -m "..."`, read it, and run the test suite. `tests/test_migrations.py` fails if the migrations and the models disagree.

## Checks

```powershell
.\.venv\Scripts\python.exe -m pytest -q
ruff check app tests scripts alembic/env.py
mypy app scripts
pip-audit -r requirements-dev.txt
```

`.github/workflows/tests.yml` runs the same checks on every push and pull request.

## Handling biometric data during development

- Never commit images, audio, vectors captured from a person, database dumps or `.env`. `.gitignore` covers the usual file types, but check `git status` before committing.
- The capture scripts keep frames and audio in memory and zero the audio buffer after use.
- Test with synthetic arrays. If you need real samples, use a dataset whose licence allows it and keep it outside the repository.
