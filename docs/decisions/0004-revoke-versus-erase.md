# 4. Revocation and erasure are separate operations

## Problem

There was no way to withdraw access or delete a person's templates. The two needs conflict: blocking a revoked person from enrolling again requires keeping something about their templates, while erasure means keeping nothing.

## Decision

`revoke_user` marks the user `REVOKED` and their templates inactive, and the duplicate check counts inactive templates, so the person cannot enroll again under a new name. `erase_biometrics` deletes the templates, which also releases their references. Erasure never reactivates a suspended or revoked user. Both write an audit event with the reason, counts and modalities, never template data.

## Consequences

An operator chooses between keeping the block and honouring deletion. After erasure, a revoked person could enroll again under a new name, because nothing remains to match against. The database's partial unique index covers active templates only; the service check covers inactive ones too.
