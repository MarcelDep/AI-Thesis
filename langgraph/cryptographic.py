import os
import base64
import json
from dotenv import load_dotenv
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

load_dotenv()

SECRET_KEY = bytes.fromhex(
    os.getenv("CREDENTIALS_ENCRYPTION_KEY")
)

def encrypt_text(data):
    data = json.dumps(data)
    print(len(SECRET_KEY))
    aesgcm = AESGCM(SECRET_KEY)
    nonce = os.urandom(12)
    ct = aesgcm.encrypt(nonce, data.encode(), None)
    return base64.b64encode(nonce + ct).decode()

def decrypt_text(data):
    aesgcm = AESGCM(SECRET_KEY)
    data = base64.b64decode(data)
    nonce = data[:12]
    ciphertext = data[12:]
    decrypted = aesgcm.decrypt(nonce, ciphertext, None).decode()
    result = json.loads(decrypted)
    return result