from cryptography.fernet import Fernet

from app.core.encryption import TemplateProtector


def test_template_vector_is_encrypted_and_decrypted() -> None:
    key = Fernet.generate_key().decode("utf-8")

    protector = TemplateProtector(
        encryption_key=key,
        pepper="test-only-pepper",
    )

    original_vector = [0.12, 0.34, 0.56, 0.78]

    protected = protector.protect_vector(original_vector)
    serialized = protector.serialize_vector(original_vector)

    assert protected.encrypted_template != serialized
    assert protected.byte_length == len(serialized)
    assert protected.reference_hash == protector.template_reference_hash(serialized)

    decrypted = protector.decrypt_template(protected.encrypted_template)

    assert decrypted == serialized