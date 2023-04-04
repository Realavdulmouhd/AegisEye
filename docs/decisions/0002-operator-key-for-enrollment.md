# 2. A hashed operator key protects enrollment

## Problem

`POST /enrollments` had no authentication. Anyone who could reach the API could create users, including OWNER and ADMIN, with their own templates.

## Options

1. Full user accounts with passwords and sessions or tokens.
2. A single operator key, checked against a stored digest.
3. Network-level protection only.

## Decision

Option 2, as the smallest change that closes the hole. The server keeps the SHA-256 digest, compares in constant time, disables operator endpoints when no digest is set, and limits repeated failures per client. The API refuses privileged roles whatever the key; those need direct database access.

## Consequences

A leaked key can enroll employees and visitors and revoke or erase users, but not create administrators. Every operator shares one identity, so the audit log cannot say who acted. Per-operator accounts are the next step. The limiter lives in process memory and is keyed by client address.
