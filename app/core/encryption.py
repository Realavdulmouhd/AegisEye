from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from typing import Iterable

import numpy as np
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


@dataclass(frozen=True)
class ProtectedTemplate:
    encrypted_template: bytes
    reference_hash: str
    byte_length: int


class TemplateProtectionError(RuntimeError):
    pass


class TemplateProtector:
    """
    Protects biometric templates before database storage.

    The database should store encrypted embeddings, not raw biometric samples.
    The reference hash is for exact protected reference checks only. Similarity
    matching must still be done through controlled biometric comparison logic,
    not by pretending a hash can compare faces or voices.
    """

    def __init__(
        self,
        encryption_key: str | None = None,
        pepper: str | None = None,
    ) -> None:
        settings = get_settings()

        self._encryption_key = encryption_key or settings.biometric_template_encryption_key
        self._pepper = pepper or settings.secret_key

        try:
            self._fernet = Fernet(self._encryption_key.encode("utf-8"))
        except Exception as exc:
            raise TemplateProtectionError(
                "Invalid BIOMETRIC_TEMPLATE_ENCRYPTION_KEY. Generate a valid Fernet key "
                "with: python -c \"from cryptography.fernet import Fernet; "
                "print(Fernet.generate_key().decode())\""
            ) from exc

    def serialize_vector(self, vector: Iterable[float]) -> bytes:
        try:
            array = np.asarray(list(vector), dtype=np.float32)
        except (TypeError, ValueError) as exc:
            raise TemplateProtectionError("Biometric template vector must contain numbers.") from exc

        if array.ndim != 1:
            raise TemplateProtectionError("Biometric template vector must be one-dimensional.")

        if array.size == 0:
            raise TemplateProtectionError("Biometric template vector cannot be empty.")

        # json.dumps would write NaN and Infinity as non-standard tokens, and
        # a non-finite template can never be matched meaningfully.
        if not np.isfinite(array).all():
            raise TemplateProtectionError("Biometric template vector must be finite.")

        payload = {
            "dtype": "float32",
            "shape": [int(array.size)],
            "values": [round(float(value), 7) for value in array.tolist()],
        }

        return json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")

    def encrypt_template(self, serialized_template: bytes) -> bytes:
        if not serialized_template:
            raise TemplateProtectionError("Cannot encrypt an empty biometric template.")

        return self._fernet.encrypt(serialized_template)

    def decrypt_template(self, encrypted_template: bytes) -> bytes:
        try:
            return self._fernet.decrypt(encrypted_template)
        except InvalidToken as exc:
            raise TemplateProtectionError(
                "Biometric template could not be decrypted. The key may be wrong "
                "or the encrypted template may have been modified."
            ) from exc

    def template_reference_hash(self, serialized_template: bytes) -> str:
        """
        Builds a keyed hash for exact reference integrity checks.

        This is not a replacement for biometric similarity matching. It only
        helps us identify exact protected reference reuse in controlled cases.
        """

        if not serialized_template:
            raise TemplateProtectionError("Cannot hash an empty biometric template.")

        return hmac.new(
            self._pepper.encode("utf-8"),
            serialized_template,
            hashlib.sha256,
        ).hexdigest()

    def protect_vector(self, vector: Iterable[float]) -> ProtectedTemplate:
        serialized = self.serialize_vector(vector)
        encrypted = self.encrypt_template(serialized)
        reference_hash = self.template_reference_hash(serialized)

        return ProtectedTemplate(
            encrypted_template=encrypted,
            reference_hash=reference_hash,
            byte_length=len(serialized),
        )