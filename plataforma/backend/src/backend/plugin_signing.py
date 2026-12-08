"""Ed25519 signatures of plugin archives (ARCHITECTURE §9.4, P9): an index publishes its public key
(32 raw bytes, base64) and each entry carries `assinatura`, the base64 signature of the archive
bytes. Standard Ed25519 from `cryptography` (pyca); no custom crypto."""

import base64
import binascii

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


class SignatureError(ValueError):
    pass


def public_key(key_b64: str) -> Ed25519PublicKey:
    try:
        raw = base64.b64decode(key_b64, validate=True)
    except (binascii.Error, ValueError) as e:
        raise SignatureError("Chave pública inválida (base64)") from e
    if len(raw) != 32:
        raise SignatureError("Chave pública Ed25519 deve ter 32 bytes")
    return Ed25519PublicKey.from_public_bytes(raw)


def verify(key_b64: str, data: bytes, signature_b64: str) -> None:
    """Raises SignatureError unless `signature_b64` signs `data` with the key."""
    key = public_key(key_b64)
    try:
        signature = base64.b64decode(signature_b64, validate=True)
    except (binascii.Error, ValueError) as e:
        raise SignatureError("Assinatura inválida (base64)") from e
    try:
        key.verify(signature, data)
    except InvalidSignature as e:
        raise SignatureError("Assinatura não confere com a chave do índice") from e
