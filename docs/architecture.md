# Architecture notes

## Main boundary

AegisEye separates biometric acquisition from authorization.

The acquisition layer handles camera and microphone input, detection, quality screening, and versioned experimental descriptors. It does not decide whether a door should open.

The decision layer should evaluate trustworthy identity evidence, authorization rules, liveness, and environmental context. A capture quality score must never be interpreted as a probability of identity.

A door should not open because one biometric score looked good. It should open only when identity evidence, liveness evidence, replay resistance, policy rules and risk evaluation agree.

## Modules

| Module | Responsibility | Talks to |
| --- | --- | --- |
| `app/core/config.py` | Loads settings and rejects unsafe ones at startup | everything, through `get_settings()` |
| `app/core/encryption.py` | Serializes vectors, encrypts them with Fernet, computes the HMAC reference | enrollment service |
| `app/api/security.py` | Operator key check and failed-attempt limiter | operator routes |
| `app/api/routes/` | HTTP layer: health, enrollment, user lifecycle | services, `get_db` |
| `app/services/enrollment_service.py` | One transaction: user, encrypted templates, audit event | encryption, audit service |
| `app/services/template_lifecycle.py` | Revoke a user or erase their templates, with an audit event | audit service |
| `app/services/audit_service.py` | Append to and verify the audit hash chain | `audit_logs` table |
| `app/decision_engine/` | Validate evidence, apply hard rules, score, decide, explain | nothing outside itself |
| `app/biometrics/` | Webcam and microphone capture, detection, quality gates, experimental descriptors | capture scripts |

The decision engine has no database or network dependency. It takes a `DecisionInput` and returns a `DecisionResult`, which is why it can be tested exhaustively and demonstrated with `scripts/demo_decisions.py`.

## Enrollment

1. Obtain explicit consent.
2. Capture a short-lived sample in memory.
3. Reject invalid samples before feature extraction.
4. Create a labeled, versioned descriptor.
5. Protect the descriptor through the existing enrollment service.
6. Write database records and an enrollment audit entry.

Do not log raw samples or keep them in source control.

Two entry points reach step 5. The HTTP API requires the operator key and only creates EMPLOYEE and VISITOR accounts. The capture scripts call the service directly, which requires the database credentials and encryption key from `.env`; that is the only way to create a privileged account.

Inside `EnrollmentService.enroll_user`, everything happens in one transaction:

- The role and each modality are checked, and each vector is serialized as float32 JSON. Non-finite values are rejected.
- Each vector is encrypted with Fernet and an HMAC-SHA256 reference is computed with `SECRET_KEY`.
- If any stored template, active or not, has the same reference, the attempt is recorded as `DUPLICATE_BIOMETRIC_BLOCKED` and refused.
- The user, templates and a `USER_ENROLLED` audit event are written and committed together. Any error rolls back all of it.

The HMAC reference only catches the exact same vector. Two captures of one person produce different vectors, so this is a guard against replaying a stored template, not a biometric duplicate search. A partial unique index on active references backs up the check when two enrollments race.

## Template lifecycle

`revoke_user` sets the user to `REVOKED` and marks their templates inactive. The ciphertext stays, so the duplicate check still recognises those templates and the person cannot enroll again under a new username.

`erase_biometrics` deletes the template rows. An `ACTIVE` user becomes `PENDING_ENROLLMENT`; `SUSPENDED` and `REVOKED` stay as they are, so erasure never reactivates anyone. After erasure the database holds no biometric data for the person, only the audit event that records the erasure, its reason, and how many templates of which modalities were removed.

## Audit chain

Each audit row stores the SHA-256 of its own content and the hash of the row before it. `create_event` takes a PostgreSQL advisory lock for the rest of the transaction, finds the current tail (the row nothing points back to), and flushes the new row so a second event in the same transaction extends the chain instead of forking it.

`verify_chain` recomputes every hash and walks the chain from its first row. It reports rows whose content no longer matches their hash, rows that point at a missing row, forks, and rows that cannot be reached. Deleting rows from the end leaves a valid shorter chain, so the verifier also accepts a head hash recorded earlier and reports if it has disappeared.

The chain makes tampering visible, not impossible. Anyone who can write to the database can recompute it from scratch; only a head hash kept outside the database detects that.

## Decision flow

`evaluate_access` never raises. It works in this order:

1. **Validate.** Every score must be a real, finite number from 0 to 1 (booleans are rejected), every flag a boolean, every status an enum member, and the policy thresholds must satisfy `0 < step_up <= grant <= 1`. Anything else returns `SYSTEM_ERROR_SAFE_DENY`. An unexpected exception during scoring returns the same.
2. **Hard rules.** Duplicate biometric, door in lockdown, maintenance or disabled, unknown or inactive user, time or location policy, too many recent failures, more than one person in view, high replay risk and failed liveness each end the evaluation with a denial or lockdown.
3. **Required evidence.** If the policy needs a modality or a liveness result that is missing, the result is `STEP_UP_REQUIRED` naming what is missing.
4. **Score.** Identity confidence is the weighted mean of the scores that are present (face 0.25, eye 0.20, voice 0.20, eye movement 0.15, fingerprint 0.10, gait 0.10). Final confidence is 0.55 identity, 0.30 liveness and 0.15 context. Risk is one minus confidence.
5. **Decide.** At or above the grant threshold the result is a grant, unless spoof indicators are present or the capture device is untrusted; then it is `STEP_UP_REQUIRED` with `liveness_challenge` or `trusted_device`. Between the thresholds it is a step-up. Below the step-up threshold it is a denial, or `ADMIN_REVIEW_REQUIRED` for a high-security door.

The weights and thresholds are design choices, not values fitted to data. They should be replaced once genuine and impostor score distributions exist.

## Current local research implementation

The local work uses Python, FastAPI, PostgreSQL, SQLAlchemy, Alembic, Fernet, OpenCV, SoundDevice, and Pytest.

Current webcam descriptors are derived from image transforms (an 8 by 8 block of DCT coefficients per region). Current audio descriptors summarize spectral information (log energy in 16 bands over 4 time segments). These are processing experiments, not verified face or speaker recognition systems.

## Planned verification work

- A matching interface between live captures and stored templates.
- Measured genuine and impostor score distributions.
- Presentation-attack and replay tests.
- Liveness challenges with explicit threat assumptions.
- Calibrated decisions in a simulated door environment.
- Per-operator accounts and external anchoring of the audit head.

Decision records in [decisions/](decisions/) explain the larger choices.

## Working principle

Record what has actually been tested. Make unknowns visible. Keep acquisition quality, identity confidence, and authorization separate.
