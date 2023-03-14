# 3. Audit entries form a verifiable hash chain

## Problem

Audit rows already stored a hash and the previous row's hash, but nothing verified them. Two events in one transaction both linked to the same earlier row, because the session does not autoflush, and the tail was chosen by timestamp with a random id as tie-breaker.

## Options

1. Keep the chain and add verification.
2. Sign each entry with a key held outside the database.
3. Send entries to an append-only external store.

## Decision

Option 1 now. `create_event` flushes each row, finds the tail as the row nothing points to, and takes a PostgreSQL advisory lock. `verify_chain` recomputes hashes and walks the chain, and accepts a previously recorded head hash to detect truncation. Timestamps are normalised to UTC before hashing, which matches how existing rows were hashed.

## Consequences

Edits, deletions and forks are detectable. A full rewrite by someone with database access is not, unless a head hash was recorded elsewhere. Options 2 and 3 address that and remain open.
