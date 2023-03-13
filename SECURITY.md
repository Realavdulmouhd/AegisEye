# Security

AegisEye is a research prototype. It must not be connected to live physical access hardware or used to make operational identity decisions.

## Vulnerability reports

Please don't publish working exploits, credentials, or biometric samples in public GitHub issues. Contact the maintainer through their GitHub profile to arrange a private report.

Include the affected component, reproducible steps using synthetic data, the expected and observed behavior, and redacted logs when available.

## Sensitive data

Do not commit raw face or eye images, voice recordings, template encryption keys, application secrets, database exports, or personal biometric vectors.

If a secret is exposed, deleting it from the latest commit is not enough. Revoke it, examine repository history, and consider copies already fetched by others.

## Keys and secrets

- `BIOMETRIC_TEMPLATE_ENCRYPTION_KEY` encrypts every stored template. If it is lost, the templates cannot be read. If it leaks, treat every template as exposed and re-enroll with a new key.
- `SECRET_KEY` keys the HMAC used to detect duplicate templates. Changing it means templates enrolled before the change are no longer matched as duplicates.
- `OPERATOR_API_KEY_SHA256` is the digest of the operator key, not the key. If the key leaks, generate a new one with `python -m scripts.create_operator_key` and replace the digest.

## What is in place

- Operator authentication on enrollment and template lifecycle endpoints, with a limit on repeated wrong keys.
- Privileged roles cannot be created through the API.
- The decision engine validates its input and fails closed.
- Templates are encrypted at rest; duplicates are blocked by a check and a database constraint.
- Audit events form a hash chain that `scripts/verify_audit_chain.py` checks.

## Areas under active hardening

Replay resistance, liveness validation, matching evaluation, per-operator accountability, external anchoring of the audit chain, and separation between experimental acquisition and access decisions.
