# AegisEye

**Risk-aware biometric authentication and secure access control**

AegisEye is a research project I'm building to understand how face, eye, and voice evidence can work together in an access control system. The idea is to look beyond a simple biometric match and examine the harder questions: Was the sample captured properly? Can the evidence be trusted? Does the person have permission to enter? What should happen when signals disagree?

My interest in this work grew from studying cybersecurity at Bayero University Kano, Nigeria, and spending more time building software. I enjoy the engineering side of security, particularly turning threat models and security requirements into systems I can test, break, and improve.

This project is still being developed. I document the decisions, limitations, and progress rather than treating a working demonstration as proof that the system is secure.

## What works today

- **FastAPI backend** with settings that are checked at startup. An invalid encryption key, unordered risk thresholds, or a door mode other than `SIMULATED` stops the app before it serves a request. In production it also refuses debug mode, the example secret, and a missing operator key.
- **PostgreSQL persistence** through SQLAlchemy, with two Alembic migrations. A test applies the migration chain to a scratch database and checks that the result matches the models.
- **Operator-only enrollment.** `POST /api/v1/enrollments` needs an operator key. The server stores only the key's SHA-256 digest, compares in constant time, and refuses OWNER, ADMIN and SECURITY_OFFICER roles. After ten wrong keys within five minutes, a client is refused until its oldest failure falls out of that window.
- **Encrypted templates.** Vectors are encrypted with Fernet before storage. A keyed HMAC of each vector is stored so the exact same template cannot be enrolled twice, and a partial unique index enforces this even when two enrollments race.
- **Template lifecycle.** An operator can revoke a user, which keeps their templates inactive so they cannot re-enroll under another name, or erase every template a user has.
- **Hash-chained audit log** with a verifier that reports edited, deleted, forked and unreachable entries.
- **Decision engine** that combines biometric scores, liveness, replay risk, device trust, door state, user state and policy into an explained decision. It validates every input and returns `SYSTEM_ERROR_SAFE_DENY` for anything malformed.
- **Webcam capture** with OpenCV face and eye detection and image quality checks.
- **Microphone capture** with audio quality checks.
- **151 automated tests** that need no database server, camera, microphone or real biometric data.

## What is experimental

- The face, eye and voice descriptors are signal-processing experiments (DCT coefficients and log spectral bands). They are not validated identity embeddings, and nothing compares a live capture with a stored template yet.
- The decision engine works on scores supplied to it. No module produces calibrated match scores or liveness results, so the engine is exercised with synthetic evidence only.
- The door is simulated. No code talks to door hardware.

**Accuracy (FAR, FRR, EER), liveness performance and latency have not been measured.** There is no dataset or matcher to measure them with, and the synthetic tests say nothing about biometric accuracy.

## How the pieces fit

Enrollment and authentication are intentionally separate concerns. Accepting a clear image or audible recording does not prove someone's identity.

```text
Camera / Microphone --> detection and quality checks --> experimental descriptor
                                                               |
Operator (X-Operator-Key) --> POST /enrollments --> EnrollmentService
                                                     |- encrypt (Fernet) + HMAC reference
                                                     |- duplicate check + unique index
                                                     '- audit event (hash chain)
                                                               |
                                                          PostgreSQL

Synthetic or future real evidence --> evaluate_access()
                                       1. validate every field (else SAFE_DENY)
                                       2. hard rules: door, user, time, lockdown, replay, liveness
                                       3. required modalities present? (else STEP_UP)
                                       4. weighted confidence against policy thresholds
                                       5. spoof indicators or an untrusted device withhold a direct grant
                                       --> decision + reasons + step-up checks
```

The second flow is a design direction, not a claim that end-to-end biometric verification and door control are validated. [docs/architecture.md](docs/architecture.md) describes each module and the decisions behind them.

## Project layout

```text
app/
  api/              routes (health, enrollment, user lifecycle) and operator authentication
  biometrics/       capture, face and eye detection, quality gates, voice capture and features
  core/             settings and template encryption
  database/         models and session setup
  decision_engine/  input validation, policy rules, risk scoring, fusion, explanations
  schemas/          request and response models
  services/         enrollment, template lifecycle, audit chain
alembic/            migrations
scripts/            demos and operator tools
tests/              unit, integration and attacker-style tests
docs/               architecture, threat model, testing, development notes, decision records
```

## Setup

You need Python 3.11 and, for the API, PostgreSQL. Docker Compose is the simplest way to get PostgreSQL.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Then fill in `.env`:

1. Generate an encryption key and paste it into `BIOMETRIC_TEMPLATE_ENCRYPTION_KEY`:
   ```powershell
   .\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```
   Keep a copy somewhere safe. Losing it makes every stored template unreadable.
2. Replace `SECRET_KEY` with a long random value.
3. Generate an operator key, store the key, and put the printed digest in `OPERATOR_API_KEY_SHA256`:
   ```powershell
   .\.venv\Scripts\python.exe -m scripts.create_operator_key
   ```

Start PostgreSQL and create the tables:

```powershell
docker compose up -d
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Compose publishes PostgreSQL on `127.0.0.1:5433`, which is what `.env.example` points at.

## Running

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

The interactive API docs are at `http://127.0.0.1:8000/docs`. Operator endpoints take the key in an `X-Operator-Key` header.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/health` | Service status and door mode |
| GET | `/api/v1/health/database` | Database reachability (503 if down) |
| POST | `/api/v1/enrollments` | Enroll an EMPLOYEE or VISITOR (operator) |
| POST | `/api/v1/users/{username}/revoke` | Revoke a user and deactivate their templates (operator) |
| POST | `/api/v1/users/{username}/biometrics/erase` | Delete all of a user's templates (operator) |

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

The suite forces an in-memory SQLite database and generated keys before the app loads, so it never touches the database in your `.env`. [docs/testing.md](docs/testing.md) lists what is covered and what still needs hardware or real data.

## Demos

The decision engine demo is safe to run anywhere. It uses synthetic scores and touches no device or database:

```powershell
.\.venv\Scripts\python.exe -m scripts.demo_decisions
```

The capture demos use your own camera and microphone. They ask for consent, keep raw frames and audio in memory only, and store nothing unless you choose enrollment and confirm again. Use test identities in a trusted development environment.

```powershell
.\.venv\Scripts\python.exe -m scripts.capture_face_eye
.\.venv\Scripts\python.exe -m scripts.capture_voice --mode validate
.\.venv\Scripts\python.exe -m scripts.capture_voice --mode multimodal
```

`capture_face_eye --enroll` and the `voice` and `multimodal` modes write encrypted descriptors through the enrollment service. They connect to the database directly, so they need the same `.env`.

To check the audit log, run `python -m scripts.verify_audit_chain`. Record the head hash it prints somewhere outside the database; passing it back with `--expected-head` shows whether entries were later removed from the end.

## Security boundaries

AegisEye is a research prototype, not a production biometric authentication system.

- The current face, eye, and voice descriptors are experimental. They are not validated identity embeddings.
- A quality check does not demonstrate liveness or defeat replay and presentation attacks.
- An exact-reference duplicate check does not establish that two different captures belong to the same person.
- The audit chain makes tampering visible; it does not prevent it. Someone with write access to the database can rewrite the whole chain unless its head hash is kept elsewhere.
- The operator key is a single shared secret. There are no per-operator accounts yet, so the audit log cannot say which operator acted.
- No experimental biometric score should be used to unlock a real door.
- Raw biometric recordings, images, datasets, encryption keys, database credentials, and `.env` files must stay out of the repository.

[docs/threat-model.md](docs/threat-model.md) covers the threats, what the code does about each, and what remains open.

## What comes next

- A matching interface that compares a capture with stored templates and reports scores on a known scale.
- Genuine and impostor score distributions from a properly licensed dataset, so thresholds can be set from data.
- Liveness and replay testing with explicit threat assumptions.
- Per-operator accounts so the audit log records who acted.
- An audited door access simulator that consumes decisions.

The goal is to build an understandable system with clear security boundaries, not just an impressive-looking recognition demo.

## Author

**Abdurrahman Suleiman**

Cybersecurity studies at Bayero University Kano, Nigeria. Interested in software engineering, applied AI, and secure systems.

GitHub: [@Realavdulmouhd](https://github.com/Realavdulmouhd)

## Status

Active development. The source is published after a review for secrets, biometric data and local configuration.
