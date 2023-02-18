# AegisEye Threat Model

AegisEye is designed as a security-first biometric access-control prototype.

## Protected Assets

- User identity records
- Biometric templates
- Door access decisions
- Admin accounts
- Audit logs
- Access policies
- Encryption keys
- Authentication attempts

## Main Threats

### Presentation Attacks

An attacker may try to use a printed face, phone screen, recorded voice, synthetic voice, or fake biometric signal.

### Replay Attacks

An attacker may try to replay a previous biometric capture or a previous unlock decision.

### Duplicate Enrollment

A person may attempt to enroll the same biometric identity under multiple accounts.

### Insider Abuse

An admin or operator may attempt to approve unauthorized users, modify policies, or delete evidence.

### Database Theft

An attacker may steal the database and attempt to recover biometric information.

### System Failure

If the system crashes or cannot verify a user safely, the door should remain locked by default.

## Security Principle

AegisEye should fail secure, not fail open.