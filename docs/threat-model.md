# AegisEye threat model

AegisEye is designed as a security-first biometric access-control prototype. This document lists what it protects, who might attack it, what the code does today about each threat, and what is still open. "Open" means the code does nothing about it yet.

## Protected assets

- User identity records
- Biometric templates
- Door access decisions
- Admin accounts
- Audit logs
- Access policies
- Encryption keys
- Authentication attempts

## Trust boundaries

- **HTTP API.** Anyone who can reach the port. Health endpoints are public; enrollment and lifecycle endpoints need the operator key.
- **Database.** Anyone with the connection string can read and change every table. The API and the capture scripts both hold it.
- **Capture devices.** The camera and microphone on the machine running the capture scripts. Their output is not authenticated.
- **Evidence producers.** Whatever supplies scores to the decision engine. Today that is only tests and the demo.

## Attackers considered

- An outsider on the network with no credentials.
- Someone holding a leaked operator key.
- A person in front of the camera or microphone presenting a photo, screen, recording or synthetic media.
- An insider with database access.
- A faulty or compromised component that sends malformed evidence.

## Threats

### Presentation attacks

An attacker may try to use a printed face, phone screen, recorded voice, synthetic voice, or fake biometric signal.

**In place:** the decision engine denies on failed liveness and high replay risk, and withholds a direct grant when spoof indicators are reported. Capture quality gates reject frames without exactly one face and two eyes, and audio that is silent, clipped or too short.

**Open:** nothing produces liveness, replay or spoof signals. A quality gate is not a liveness check, and a photo held to the camera passes it.

### Replay attacks

An attacker may try to replay a previous biometric capture or a previous unlock decision.

**In place:** enrolling a template identical to a stored one is refused, and the attempt is audited. Replay risk is an input the engine can act on.

**Open:** no challenge-response, nonce or timestamp binding exists between capture and decision. Decisions are not signed.

### Injected or malformed evidence

A faulty or hostile component may send NaN, infinite, boolean, string or out-of-range values, or an impossible policy.

**In place:** `evaluate_access` validates every field and returns `SYSTEM_ERROR_SAFE_DENY` on any problem, and on any unexpected exception. Before this check, a NaN score produced `ACCESS_GRANTED`. The API rejects non-finite and oversized vectors, and validation errors do not echo submitted values.

**Open:** evidence is not authenticated. A component that sends well-formed but false scores is trusted.

### Duplicate enrollment

A person may attempt to enroll the same biometric identity under multiple accounts.

**In place:** exact duplicates are refused by a service check and a partial unique index, including under concurrent requests. Templates of revoked users still count, so a revoked person cannot re-enroll under a new name until their templates are erased.

**Open:** the check compares exact vectors. A second capture of the same person differs and is not detected. Detecting it needs a matcher.

### Unauthorized enrollment and privilege escalation

An attacker may try to enroll themselves, or create an administrator.

**In place:** enrollment needs the operator key, the server stores only its SHA-256 digest and compares in constant time, and the endpoints are disabled when no digest is configured. The API refuses privileged roles. Repeated wrong keys from one client are refused with 429 for up to five minutes.

**Open:** there is one shared operator key and no per-operator identity, so audit entries record no actor. The limiter is per process and keyed by client address; behind a proxy all clients share one address.

### Insider abuse

An admin or operator may attempt to approve unauthorized users, modify policies, or delete evidence.

**In place:** enrollment, duplicate blocks, revocation and erasure are written to the hash-chained audit log in the same transaction as the change. `scripts/verify_audit_chain.py` detects edited, deleted, reordered and forked entries, and truncation when a previously recorded head hash is supplied.

**Open:** someone with database write access can rebuild the whole chain. Only a head hash stored outside the database exposes that, and nothing stores it automatically. Policy and door changes have no service yet, so they are not audited.

### Database theft

An attacker may steal the database and attempt to recover biometric information.

**In place:** templates are encrypted with Fernet (AES-128-CBC with HMAC-SHA256). Raw images and audio are never stored. Tampered ciphertext is rejected on decryption.

**Open:** the encryption key and the database credentials sit in the same `.env` file, so stealing the application host gives both. There is no key rotation procedure. The HMAC references let anyone with `SECRET_KEY` test whether a specific vector is enrolled.

### Information leakage

Error messages, logs or responses may reveal internal details or biometric data.

**In place:** debug mode is off by default and refused in production. The database health check returns a fixed message. Enrollment responses contain no vector values, and audit metadata records modalities and counts, not vectors.

**Open:** a 409 response tells an operator that a template is already enrolled, which is inherent to duplicate detection.

### System failure

If the system crashes or cannot verify a user safely, the door should remain locked by default.

**In place:** the decision engine never raises and turns internal errors into `SYSTEM_ERROR_SAFE_DENY`. A failed enrollment rolls back completely. Unsafe settings stop the application at startup. Missing cameras, microphones and detector models raise specific errors that the scripts report.

**Open:** no component consumes decisions yet, so fail-closed behaviour at the door itself cannot be shown.

## Bias and data

The experimental descriptors were never trained or evaluated on people, so their behaviour across age, skin tone, gender, accent or disability is unknown. The Haar cascades used for detection come from OpenCV; their detection rates for different groups have not been measured here. No biometric dataset is used or included, and the tests use generated arrays only.

## Security principle

AegisEye should fail secure, not fail open.
