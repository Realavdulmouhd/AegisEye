"""
Creates an operator key for the enrollment and lifecycle endpoints.

The key is printed once for the operator to store. Only its SHA-256 digest
goes into OPERATOR_API_KEY_SHA256, so the server never holds the key itself.
"""

from __future__ import annotations

import hashlib
import secrets


def create_operator_key() -> tuple[str, str]:
    key = secrets.token_urlsafe(32)
    return key, hashlib.sha256(key.encode("utf-8")).hexdigest()


def main() -> int:
    key, digest = create_operator_key()
    print("Operator key (store it in a password manager; it is not saved anywhere):")
    print(f"  {key}")
    print("Add this line to .env:")
    print(f"  OPERATOR_API_KEY_SHA256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
