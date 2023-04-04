from __future__ import annotations

import hashlib

from scripts.create_operator_key import create_operator_key


def test_operator_key_digest_matches_key() -> None:
    key, digest = create_operator_key()

    assert len(key) >= 40
    assert digest == hashlib.sha256(key.encode()).hexdigest()


def test_operator_keys_are_unique() -> None:
    assert create_operator_key()[0] != create_operator_key()[0]
