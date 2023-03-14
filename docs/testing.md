# Testing

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest -q --cov=app --cov-report=term
```

`tests/conftest.py` sets the environment before any application module loads: an in-memory SQLite database, a generated Fernet key, a random secret and a random operator key. The suite therefore never reads the database URL or keys in `.env`, and it runs from a fresh clone with no `.env` at all. Each test that needs a database gets its own engine.

No test uses real biometric data. Images are NumPy arrays of constant or random pixels, audio is generated sine waves with noise, and template vectors are short lists of made-up numbers.

## What the suite covers

| Area | Files | Examples |
| --- | --- | --- |
| Decision engine | `test_risk_engine.py`, `test_decision_validation.py`, `test_demo_decisions.py` | grant, step-up, deny and lockdown paths; NaN, infinite, boolean and string scores; impossible thresholds; spoof indicators and untrusted devices withholding a grant |
| Enrollment API | `test_enrollment_api.py` | missing, wrong and unconfigured operator key; privileged roles; duplicate username and template; NaN and oversized vectors; validation errors that do not echo input |
| Enrollment service | `test_enrollment_service.py`, `test_template_integrity.py` | ciphertext stored, audit written, duplicates blocked, full rollback when a step fails, database unique index |
| Lifecycle | `test_template_lifecycle.py` | revoke, erase, re-enrollment rules, audit content, API and 404 |
| Audit chain | `test_audit_service.py`, `test_verify_audit_script.py` | one chain within a transaction; edited, deleted and forked entries; truncation against a recorded head |
| Attacks and failures | `test_attacker_cases.py` | operator key guessing (429), four concurrent enrollments of one template, unavailable camera and microphone, truncated audio, missing detector model |
| Configuration and health | `test_config.py`, `test_health.py` | invalid keys and thresholds rejected, production rules, database outage returns a fixed 503 |
| Capture and quality | `test_capture_foundation.py`, `test_voice_foundation.py`, `test_small_fixes.py` | quality gate rejections, descriptor shape, finiteness and determinism |
| Schema | `test_migrations.py`, `test_models_metadata.py` | migrations applied to SQLite match the models and downgrade cleanly |

## What it does not cover

- **PostgreSQL.** The tests run on SQLite. The advisory lock in the audit service, PostgreSQL's handling of the partial unique index, and time zones are not exercised. Run the migrations and the API against the Compose database before relying on them.
- **Real devices.** Camera and microphone code is tested with fakes. The capture scripts need the manual checks below.
- **Biometric accuracy.** Nothing here measures false accept or false reject rates, equal error rate, liveness detection or latency. These are **not measured**: there is no matcher and no dataset. Passing tests do not show that any descriptor identifies people.
- **Load.** The concurrency test uses four threads on SQLite. It shows the duplicate guard holds; it is not a performance test.

## Manual checks with hardware

Use your own face and voice, or another consenting adult's, and a test username.

1. `python -m scripts.capture_face_eye`: the preview opens, a dark room or a covered face is rejected with a reason, and Q exits.
2. Press SPACE in good light: it reports a quality score, 64 face values and 128 eye values, and stores nothing without `--enroll`.
3. `python -m scripts.capture_voice --list-devices`, then `--mode validate`: silence is rejected and normal speech is accepted.
4. With the database running, `--mode multimodal`: two consent prompts, then a new user with FACE, EYE and VOICE templates.
5. `python -m scripts.verify_audit_chain`: the chain verifies.
6. Revoke and erase the test user through the API, then confirm the audit chain still verifies.
