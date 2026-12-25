import sys
import base64
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "langgraph")
)


@pytest.fixture
def crypto(monkeypatch):
    key = AESGCM.generate_key(bit_length=256)

    monkeypatch.setenv(
        "CREDENTIALS_ENCRYPTION_KEY", key.hex()
    )

    import cryptographic

    monkeypatch.setattr(cryptographic, "SECRET_KEY", key)

    return cryptographic


def test_token_encryption(crypto):
    token = "example_access_token"

    encrypted = crypto.encrypt_text(token)

    assert crypto.decrypt_text(encrypted) == token


def test_conversation_encryption(crypto):
    conversation = [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "How can I help?"}
    ]

    encrypted = crypto.encrypt_text(conversation)

    assert crypto.decrypt_text(encrypted) == conversation


def test_state_encryption(crypto):
    state = {
        "github_repo": "example/repository",
        "tasks": ["Task 1", "Task 2"],
        "completed": False
    }

    encrypted = crypto.encrypt_text(state)

    assert crypto.decrypt_text(encrypted) == state


def test_ciphertext_uniqueness(crypto):
    data = "example_access_token"

    first = crypto.encrypt_text(data)
    second = crypto.encrypt_text(data)

    assert first != second


def test_modified_ciphertext(crypto):
    encrypted = crypto.encrypt_text("example_access_token")

    raw = bytearray(base64.b64decode(encrypted))
    raw[-1] ^= 1

    modified = base64.b64encode(raw).decode()

    with pytest.raises(InvalidTag):
        crypto.decrypt_text(modified)


def test_invalid_key(crypto, monkeypatch):
    encrypted = crypto.encrypt_text("example_access_token")

    wrong_key = AESGCM.generate_key(bit_length=256)
    monkeypatch.setattr(crypto, "SECRET_KEY", wrong_key)

    with pytest.raises(InvalidTag):
        crypto.decrypt_text(encrypted)